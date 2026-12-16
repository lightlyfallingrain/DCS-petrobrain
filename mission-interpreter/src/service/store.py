"""The per-mission-key readings store (`plans/bl15-mission-start/
plan-stage2.md` Implementation Plan Stage 1) -- one directory per mission
key under a `--readings-dir` the service owns, **outside the repo**
(`run-mission-interpreter.sh`'s default is beside world-model's own
theatre-stores directory, third-party mission content never near version
control, same posture as `world-model/data/`).

Each key's directory holds the received `.miz` (`mission.miz`),
`route.json` (Stage 1's model-free route read), `reading.json` (the
compact `RuntimeMissionUnderstanding`) + `understanding.json` (the full
`MissionUnderstanding`, kept opaque for the later walk-through -- nothing
in this service reads it back as anything but bytes), and `meta.json`
(key, source path, size, received wall time, this build's
`schema.understanding.SCHEMA_VERSION`, the Ollama model used, and whether
MI-5's questions were answered or skipped). Every write is atomic
(temp file + `os.replace`, same directory so the rename is same-filesystem)
-- a reader never observes a half-written file.

**Loads return plain JSON-shaped dicts, never reconstructed dataclasses.**
Nothing in this service (Stage 2's `GET /readings/{key}`) needs anything
more than what it already wrote and can forward verbatim -- re-typing a
`MissionUnderstanding`/`RuntimeMissionUnderstanding` back out of its own
`dataclasses.asdict()` JSON would be a second, parallel deserializer this
module has no reader that needs. `service.briefing_text.render_pilot_
briefing` (Stage 7, `plans/mi-briefing-reading/plan.md`) is one exception:
it reads `understanding.json`'s `briefing_facts`/`narrative` keys back as
plain dicts (still not reconstructed dataclasses) to print the reused-
reading brief -- the rest of `understanding.json` stays opaque to every
reader in this service, as before.

**A stored reading whose own `schema_version` differs from this build's
`schema.understanding.SCHEMA_VERSION` is not current** (plan Stage 1) --
`load_reading` returns `None` for it, the same signal as "nothing stored
at all"; the caller (Stage 2's service) treats that as "run again," never
as a parse failure. `has_reading` shares this guarantee (it is defined in
terms of `load_reading`, review fix, `plans/mi-briefing-reading/
review-stages5-7.md`) -- a bare `Path.exists()` check here would have let
`RunManager.state_of`/`request_full` report a stale reading as "done"
forever.

**The pilot's brief and Navigation-plan edits live here too** (MI-10,
`plans/kneeboard-sync/plan.md` Stage 5 and its amendments U1/U3/A1/A2/A7):
`brief-edits.json` and `nav-edits.json`, one each per mission key (not per
run), each `{"revision": n, "edits": ...}`. Every device showing the
mission's brief reads and writes them, so a change made on the desktop
shows on the tablet. `revision` goes up on every write, including a reset
(`edits: null`), so a polling device can tell "changed" from "unchanged"
without the whole document. Unlike everything else here they survive
`clear` (`--rebuild`): the plan belongs to the mission, not to one reading.

**Key format is validated before it ever names a directory** -- every
public method routes through `_key_dir`, which raises `ValueError` on
anything that is not 64 lowercase hex characters (`miz.mission_key.
mission_key`'s own output shape), so a malformed key from an untrusted
caller can never be used to build a path outside `root`."""

from __future__ import annotations

import dataclasses
import json
import logging
import os
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Literal

from runtime.compact import RuntimeMissionUnderstanding
from runtime.route_read import RouteRead
from schema.understanding import SCHEMA_VERSION, MissionUnderstanding

logger = logging.getLogger(__name__)

#: `miz.mission_key.mission_key`'s own output shape -- 64 lowercase hex
#: characters (one SHA-256 digest).
_KEY_PATTERN = re.compile(r"^[0-9a-f]{64}$")

_MISSION_FILE = "mission.miz"
_ROUTE_FILE = "route.json"
_READING_FILE = "reading.json"
_UNDERSTANDING_FILE = "understanding.json"
_META_FILE = "meta.json"
#: `plans/mi-brief-prose/plan.md` Stage 6 -- the own side's briefing-
#: image filenames (`runtime.route_read.read_briefing_images`), written
#: once per key at `PUT /missions/{key}` time, same as `route.json`.
#: Images are not FACT data the model touches, so they are never added
#: to `BriefingFacts`/`understanding.json` -- this is their one home.
_IMAGES_FILE = "images.json"

QuestionsOutcome = Literal["answered", "skipped", "none"]

#: MI-10: the shared edit documents and their files (module docstring).
#: `areas` is BL-B12's questions box (`service.areas`): the pilot's typed
#: front and areas as sent, with what they compiled to.
EditDoc = Literal["brief", "nav", "areas"]
_EDIT_FILES: dict[str, str] = {
    "brief": "brief-edits.json",
    "nav": "nav-edits.json",
    "areas": "areas-edits.json",
}

#: A brief section id as `static/index.html` names them (`"mission"`,
#: `"threat"`, `"comms"`, ...). Short lowercase words only: the id is a key
#: in a stored JSON map, never a path, but there is no reason to accept more.
_SECTION_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")

#: Caps how many sections one mission's brief edits can hold. The page has
#: eight editable sections; a protocol bound against a caller inventing
#: ids, not a behaviour constant.
MAX_BRIEF_SECTIONS = 64


def is_valid_key(key: str) -> bool:
    """Whether `key` is a well-formed mission key (64 lowercase hex chars)
    -- the one check every path-building method in this module runs
    before `key` ever reaches a filesystem path."""
    return bool(_KEY_PATTERN.match(key))


def is_valid_section_id(section_id: str) -> bool:
    return _SECTION_ID_PATTERN.fullmatch(section_id) is not None


class EditsFileError(Exception):
    """A stored edit document that cannot be read back (not JSON, or no
    valid `revision`) -- the service's own fault, not the caller's, so it
    is kept apart from the `ValueError`s a bad request raises."""


class ReadingStore:
    """Owns one on-disk directory tree (`root`), one subdirectory per
    mission key, created lazily on first write."""

    def __init__(self, root: Path) -> None:
        self._root = root
        # Keys already warned about an old-schema reading. `load_reading`
        # runs twice per status poll, so without this one stale reading
        # flooded the console at 1 line/s and buried the run's own
        # output (2026-12-07, live).
        self._stale_warned: set[str] = set()
        # Guards each edit document's read-bump-write of `revision`: the
        # service is a `ThreadingHTTPServer`, and two devices' writes must
        # never both read revision n and both write n+1.
        self._edits_lock = threading.Lock()

    def _key_dir(self, key: str) -> Path:
        if not is_valid_key(key):
            raise ValueError(f"not a valid mission key: {key!r}")
        return self._root / key

    def has_route(self, key: str) -> bool:
        return (self._key_dir(key) / _ROUTE_FILE).exists()

    def has_reading(self, key: str) -> bool:
        """Whether a *current* reading is stored -- `load_reading(key) is
        not None`, not a bare file-existence check, so a reading stored
        under an older `schema.understanding.SCHEMA_VERSION` is treated as
        absent here too, the same signal `load_reading` already gives its
        own callers (module docstring). Every caller of this method
        (`RunManager.state_of`/`request_full`/`announce_mission_start`)
        decides "is this key already done" from it, so a version-unaware
        check here would report a stale reading as done forever and never
        queue a fresh run."""
        return self.load_reading(key) is not None

    def clear(self, key: str) -> bool:
        """Deletes everything stored for `key` -- `.miz`, route, images,
        reading, understanding, meta -- so the next `PUT /missions/{key}`
        starts from nothing (`--rebuild`, user 2026-12-09). The pilot's
        edit documents stay (module docstring). `True` if there was
        anything to delete."""
        key_dir = self._key_dir(key)
        self._stale_warned.discard(key)
        if not key_dir.exists():
            return False
        kept = set(_EDIT_FILES.values())
        cleared = False
        for entry in key_dir.iterdir():
            if entry.name in kept:
                continue
            if entry.is_dir():
                shutil.rmtree(entry)
            else:
                entry.unlink()
            cleared = True
        if not any(key_dir.iterdir()):
            key_dir.rmdir()
        return cleared

    # -- shared edit documents (MI-10) ----------------------------------

    def load_edits(self, key: str, doc: EditDoc) -> tuple[int, Any]:
        """`(revision, edits)`; `(0, None)` when nothing was ever written
        for `key` -- and nothing is written by asking."""
        with self._edits_lock:
            return self._read_edits(key, doc)

    def save_edits(self, key: str, doc: EditDoc, edits: Any) -> int:
        """Replaces the whole document (`None` resets it) and returns the
        new revision."""
        with self._edits_lock:
            revision, _ = self._read_edits(key, doc)
            return self._write_edits(key, doc, revision + 1, edits)

    def save_brief_section(self, key: str, section_id: str, value: Any) -> int:
        """Sets one brief section's edit (`None` removes it), leaving every
        other section as stored -- per-section last-writer-wins (U3), so a
        device that has not seen another's newer edit to a different
        section cannot undo it. Returns the new revision. `ValueError` on a
        malformed id, or a new section past `MAX_BRIEF_SECTIONS`."""
        if not is_valid_section_id(section_id):
            raise ValueError(f"not a valid brief section id: {section_id!r}")
        with self._edits_lock:
            revision, edits = self._read_edits(key, "brief")
            sections: dict[str, Any] = dict(edits) if isinstance(edits, dict) else {}
            if value is None:
                sections.pop(section_id, None)
            else:
                if section_id not in sections and len(sections) >= MAX_BRIEF_SECTIONS:
                    raise ValueError(
                        f"brief edits already hold {len(sections)} sections, "
                        f"the most a brief can have ({MAX_BRIEF_SECTIONS})"
                    )
                sections[section_id] = value
            return self._write_edits(key, "brief", revision + 1, sections)

    def _read_edits(self, key: str, doc: EditDoc) -> tuple[int, Any]:
        path = self._key_dir(key) / _EDIT_FILES[doc]
        try:
            data = _read_json(path)
        except (ValueError, TypeError) as exc:  # JSONDecodeError is a ValueError
            raise EditsFileError(f"{path.name} for {key} unreadable: {exc}") from exc
        if data is None:
            return 0, None
        revision = data.get("revision")
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
            raise EditsFileError(f"{path.name} for {key}: bad revision {revision!r}")
        return revision, data.get("edits")

    def _write_edits(self, key: str, doc: EditDoc, revision: int, edits: Any) -> int:
        _atomic_write_json(
            self._key_dir(key) / _EDIT_FILES[doc],
            {"revision": revision, "edits": edits},
        )
        return revision

    # -- .miz bytes ---------------------------------------------------

    def save_miz(
        self,
        key: str,
        data: bytes,
        *,
        source_path: str | None = None,
        received_wall_time: float | None = None,
    ) -> None:
        """Stores the received `.miz` bytes and the first half of
        `meta.json` (route/reading-independent fields) -- `save_reading`
        fills in the rest once a full run completes. `source_path` is
        `None` when the caller genuinely has no path to report -- Stage 2's
        `PUT /missions/{key}` receives only bytes over HTTP, never a
        Windows-side path (that is the collector's own, Stage 4 concern)."""
        key_dir = self._key_dir(key)
        _atomic_write_bytes(key_dir / _MISSION_FILE, data)
        meta = _read_json(key_dir / _META_FILE) or {}
        meta.update(
            {
                "key": key,
                "source_path": source_path,
                "size_bytes": len(data),
                "received_wall_time": (
                    received_wall_time
                    if received_wall_time is not None
                    else time.time()
                ),
                "schema_version": SCHEMA_VERSION,
            }
        )
        _atomic_write_json(key_dir / _META_FILE, meta)

    def load_miz(self, key: str) -> bytes | None:
        path = self._key_dir(key) / _MISSION_FILE
        try:
            return path.read_bytes()
        except FileNotFoundError:
            return None

    def miz_path(self, key: str) -> Path:
        """The on-disk path of the stored `.miz`, for a caller (Stage 2's
        `RunManager`) that needs a real filesystem path rather than bytes
        in memory (`miz.reader.read_miz` takes a path). Does not check
        that anything has actually been saved there yet -- `has_route`'s
        own file-existence check (via `save_miz` always preceding a full
        run, `server.py`'s `PUT`-before-`POST /full` ordering) is what
        this module relies on for that."""
        return self._key_dir(key) / _MISSION_FILE

    # -- briefing images (Stage 6 of `plans/mi-brief-prose/plan.md`) --

    def save_images(self, key: str, images: tuple[str, ...]) -> None:
        _atomic_write_json(self._key_dir(key) / _IMAGES_FILE, {"images": list(images)})

    def load_images(self, key: str) -> tuple[str, ...]:
        """`()` when nothing was ever saved for `key` (a key stored
        before this field existed, or a mission with no briefing
        images) -- never a missing-file error."""
        data = _read_json(self._key_dir(key) / _IMAGES_FILE)
        images = data.get("images") if data is not None else None
        if not isinstance(images, list):
            return ()
        return tuple(name for name in images if isinstance(name, str))

    # -- route (Stage 1's model-free read) -----------------------------

    def save_route(self, key: str, route: RouteRead) -> None:
        _atomic_write_json(self._key_dir(key) / _ROUTE_FILE, dataclasses.asdict(route))

    def load_route(self, key: str) -> dict[str, Any] | None:
        return _read_json(self._key_dir(key) / _ROUTE_FILE)

    # -- full reading (Stage 2's full run) -----------------------------

    def save_reading(
        self,
        key: str,
        *,
        compact: RuntimeMissionUnderstanding,
        full: MissionUnderstanding,
        model: str,
        questions: QuestionsOutcome,
    ) -> None:
        if not self.has_route(key):
            raise ValueError(f"no stored route for key {key!r} -- save_route first")
        key_dir = self._key_dir(key)
        _atomic_write_json(key_dir / _READING_FILE, dataclasses.asdict(compact))
        _atomic_write_json(key_dir / _UNDERSTANDING_FILE, dataclasses.asdict(full))
        meta = _read_json(key_dir / _META_FILE) or {"key": key}
        meta.update({"model": model, "questions": questions})
        _atomic_write_json(key_dir / _META_FILE, meta)

    def load_reading(self, key: str) -> dict[str, Any] | None:
        """`None` when nothing is stored, or the stored reading's own
        `schema_version` no longer matches this build's
        `schema.understanding.SCHEMA_VERSION` -- "not current," the exact
        same signal a missing reading gives (module docstring)."""
        data = _read_json(self._key_dir(key) / _READING_FILE)
        if data is None:
            return None
        if data.get("schema_version") != SCHEMA_VERSION:
            if key in self._stale_warned:
                return None
            self._stale_warned.add(key)
            logger.warning(
                "stored reading for key %s has schema_version %r, this build "
                "is %d -- treating as not current",
                key,
                data.get("schema_version"),
                SCHEMA_VERSION,
            )
            return None
        return data

    def load_understanding(self, key: str) -> dict[str, Any] | None:
        """The full, opaque `MissionUnderstanding` -- kept for the later
        walk-through; nothing in this service reads it back as anything
        structured, see module docstring."""
        return _read_json(self._key_dir(key) / _UNDERSTANDING_FILE)

    def load_meta(self, key: str) -> dict[str, Any] | None:
        return _read_json(self._key_dir(key) / _META_FILE)


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None
    result = json.loads(raw)
    if not isinstance(result, dict):
        raise TypeError(f"{path}: expected a JSON object, got {type(result).__name__}")
    return result


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.remove(tmp_name)
        except OSError:
            pass
        raise


def _atomic_write_json(path: Path, obj: Any) -> None:
    # `allow_nan=False` (BL-15 Stage 2 review fix): a backstop, not the
    # primary guard -- `runtime.route_read.read_route` already rejects a
    # non-finite route point before it reaches here, so this only fires if
    # some future caller writes a non-finite float through this function
    # another way; raising loudly here is strictly better than emitting
    # the non-standard `NaN`/`Infinity` JSON tokens into a stored file.
    _atomic_write_bytes(path, json.dumps(obj, allow_nan=False).encode("utf-8"))
