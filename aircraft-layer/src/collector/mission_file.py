"""Collector-side mission file read/validate/key logic -- `plans/
bl15-mission-start/plan-stage2.md` (BL-15 Stage 2, Stage 4; U1 REVISED).

On each `MissionStartEvent`, `compute_mission_file_result` is called with
the two best-effort paths the Hook script reported (`mission_path`, the
original the player edits; `temp_mission_path`, the file DCS actually
flies from, per the Stage 0 probe). It reads and validates the **temp
copy** immediately -- this is the "content" every later consumer wants
(route, start kind, briefing) and the bytes `GET /mission_start/miz`
serves -- then computes the **reuse key** from the **original**'s
`mission`/`l10n/DEFAULT/dictionary`/`l10n/DEFAULT/mapResource` zip
entries, falling back to the already-read temp copy's own entries only
when the original's path is missing, unreadable, not a valid zip, or not
actually decompressable -- a zip whose `mission` entry has an unsupported
compression method or is password-protected opens and lists cleanly, and
only fails once something reads its content; see `_DECOMPRESSION_ERRORS`
(the plan's own wording for the fallback trigger covered only "missing,
unreadable, or not a valid zip" -- Stage 4 review broadened it to this
same decompression-time case the review reproduced live). **Never
raises** -- every failure becomes a `MissionFileResult.error` string
instead, same defensive posture as
`MissionStartReceiver._handle_datagram`; this now also covers the case
where even the temp copy's own entries can't be hashed, with no further
fallback available.

**Module independence (root `CLAUDE.md`)**: this is an independent
implementation of the same SHA-256-over-three-entries algorithm
`mission-interpreter/src/miz/mission_key.py` declares, not an import of
it -- each subproject carries its own few lines. Both sides' tests pin
the identical expected hex value for the same synthetic fixture bytes
(`mission-interpreter/tests/test_miz_mission_key.py`'s own docstring), so
a drift in either implementation fails both.

**Content validation (temp copy) is stricter than key validation
(original)**: the temp copy must be a `.miz`-suffixed, regular file,
under the size cap, a valid zip, carrying a `mission` entry -- this is
what the plan's Stage 4 bullet calls "a zip with a mission entry," since
this layer is about to hand these exact bytes to MI as *the* mission file.
The original only needs to be readable and open as a zip at all for its
hash to mean anything; `mission_key_from_bytes` itself already tolerates
any of the three hashed entries being absent (unchanged mission ->
unchanged hash is the whole point), so a missing entry in the original is
not a reason to fall back to the temp copy -- only missing/unreadable/
not-a-valid-zip are (plan wording, Stage 4)."""

from __future__ import annotations

import hashlib
import io
import logging
import os
import stat
import zipfile
import zlib
from dataclasses import dataclass

logger = logging.getLogger(__name__)

#: 6x the one measured 16 MB sample (`Mission 02-Bagram.miz`) -- a first
#: cut, same cap mission-interpreter's own service declares independently
#: (module independence: no shared tuning loader outside body-layer, root
#: `CLAUDE.md`).
MAX_MISSION_FILE_SIZE_BYTES = 100 * 1024 * 1024

#: Fixed order, mirrors `miz.mission_key._HASH_MEMBERS` exactly -- see
#: module docstring on why this is a parallel implementation, not an
#: import.
_MISSION_MEMBER = "mission"
_DICTIONARY_MEMBER = "l10n/DEFAULT/dictionary"
_MAP_RESOURCE_MEMBER = "l10n/DEFAULT/mapResource"
_HASH_MEMBERS = (_MISSION_MEMBER, _DICTIONARY_MEMBER, _MAP_RESOURCE_MEMBER)


class MissionFileError(ValueError):
    """Raised internally by this module's own read/validate helpers;
    never escapes `compute_mission_file_result`, which catches it and
    every other failure mode into `MissionFileResult.error`."""


#: Every exception `mission_key_from_bytes` can raise on a malformed,
#: exotic, or protected zip -- not just `zipfile.BadZipFile` (open/list
#: time), but also what `archive.read(member)` itself can raise once it
#: actually decompresses an entry: `NotImplementedError` (unsupported
#: compression method), `RuntimeError` (password-protected, no password
#: given), `EOFError` (truncated member), `zlib.error` (corrupt deflate
#: stream). Reviewer-reproduced (`plans/bl15-mission-start/
#: review-stage2-stage4.md`): a zip whose `mission` entry's compression-
#: method byte is patched to an unsupported value opens and lists
#: cleanly -- `namelist()` never decompresses anything -- and only raises
#: once something reads that member's content.
_DECOMPRESSION_ERRORS: tuple[type[Exception], ...] = (
    zipfile.BadZipFile,
    NotImplementedError,
    RuntimeError,
    EOFError,
    zlib.error,
)


def mission_key_from_bytes(data: bytes) -> str:
    """64-character lowercase hex SHA-256 over the uncompressed bytes of
    `_HASH_MEMBERS`, in that fixed order, any entry missing from the
    archive simply skipped. Raises `zipfile.BadZipFile` if `data` is not a
    valid zip at all, or any of `_DECOMPRESSION_ERRORS`'s other members if
    `data` opens as a zip but a hashed member can't actually be
    decompressed -- callers that need a safe path use
    `_mission_key_from_bytes_safe` instead."""
    digest = hashlib.sha256()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = set(archive.namelist())
        for member in _HASH_MEMBERS:
            if member in names:
                digest.update(archive.read(member))
    return digest.hexdigest()


def _mission_key_from_bytes_safe(data: bytes) -> str | None:
    """`mission_key_from_bytes`, but every failure mode in
    `_DECOMPRESSION_ERRORS` becomes `None` instead of propagating --
    `compute_mission_file_result`'s "never raises" posture depends on
    every call site that hashes a zip's content going through this, not
    `mission_key_from_bytes` directly."""
    try:
        return mission_key_from_bytes(data)
    except _DECOMPRESSION_ERRORS as exc:
        logger.debug("mission key hash failed (%s: %s)", type(exc).__name__, exc)
        return None


def _read_file_bytes_capped(path: str, max_size: int) -> bytes:
    """Read a regular file's whole contents, raising `MissionFileError`
    before reading more than `max_size` bytes of a file that exceeds it,
    and on anything else that makes `path` unusable (missing, a directory,
    a permission error, ...). `os.stat`/`open` failures (`OSError`) are
    wrapped so every caller has one exception type to catch."""
    try:
        st = os.stat(path)
    except OSError as exc:
        raise MissionFileError(f"cannot stat {path!r}: {exc}") from exc
    if not stat.S_ISREG(st.st_mode):
        raise MissionFileError(f"not a regular file: {path!r}")
    if st.st_size > max_size:
        raise MissionFileError(
            f"{path!r} is {st.st_size} bytes, over the {max_size}-byte cap"
        )
    try:
        with open(path, "rb") as handle:
            data = handle.read(max_size + 1)
    except OSError as exc:
        raise MissionFileError(f"cannot read {path!r}: {exc}") from exc
    if len(data) > max_size:
        raise MissionFileError(
            f"{path!r} is over the {max_size}-byte cap (read exceeded it)"
        )
    return data


def _validate_as_mission_zip(data: bytes, *, path_for_error: str) -> None:
    """The content-use validation the plan's Stage 4 bullet calls "a zip
    with a mission entry" -- raises `MissionFileError` unless `data` opens
    as a zip archive carrying a `mission` entry. Used for the temp copy
    only (see module docstring); the original's key computation is more
    lenient."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = set(archive.namelist())
    except zipfile.BadZipFile as exc:
        raise MissionFileError(f"not a valid zip: {path_for_error!r}") from exc
    if _MISSION_MEMBER not in names:
        raise MissionFileError(f"no 'mission' entry in zip: {path_for_error!r}")


@dataclass(frozen=True, slots=True)
class MissionFileResult:
    """The outcome of reading one mission-start event's file(s).
    `key`/`data`/`size_bytes` are all `None` together whenever `error` is
    set -- there is no "key without content" or "content without key"
    state (module docstring: the key always falls back to the content's
    own entries when the original is unusable, so a readable temp copy
    always yields a key)."""

    key: str | None
    size_bytes: int | None
    data: bytes | None
    error: str | None


def compute_mission_file_result(
    mission_path: str | None,
    temp_mission_path: str | None,
    *,
    max_size: int = MAX_MISSION_FILE_SIZE_BYTES,
) -> MissionFileResult:
    """Never raises. `mission_path`/`temp_mission_path` are the Hook
    script's own best-effort fields (`schema.MissionStartEvent`) -- either
    may be `None` if the Hook could not resolve it this firing."""
    if temp_mission_path is None:
        return MissionFileResult(None, None, None, "no temp_mission_path from Hook")
    if not temp_mission_path.lower().endswith(".miz"):
        return MissionFileResult(
            None, None, None, f"temp_mission_path not a .miz: {temp_mission_path!r}"
        )

    try:
        temp_bytes = _read_file_bytes_capped(temp_mission_path, max_size)
        _validate_as_mission_zip(temp_bytes, path_for_error=temp_mission_path)
    except MissionFileError as exc:
        return MissionFileResult(None, None, None, f"temp mission file invalid: {exc}")

    key = _key_from_original_or_fallback(mission_path, temp_bytes, max_size)
    if key is None:
        # The original was unusable (or absent) *and* the temp copy itself
        # couldn't be hashed either -- `_validate_as_mission_zip` only
        # checked `namelist()`/member-presence, which doesn't decompress
        # anything, so a temp copy with an unreadable `mission` entry
        # passes that check and only fails here. There is no further
        # fallback once the temp copy can't be hashed, so this becomes the
        # same `MissionFileResult.error` outcome every other temp-copy
        # failure above does, keeping the key/data/size_bytes invariant.
        return MissionFileResult(
            None,
            None,
            None,
            f"could not compute mission key from temp copy {temp_mission_path!r}",
        )
    return MissionFileResult(
        key=key, size_bytes=len(temp_bytes), data=temp_bytes, error=None
    )


def _key_from_original_or_fallback(
    mission_path: str | None, temp_bytes: bytes, max_size: int
) -> str | None:
    """U1 REVISED: key from the original's three entries; fall back to
    the already-validated temp copy's own entries when the original's
    path is missing, unreadable, not a valid zip, or not actually
    decompressable (plan wording, broadened by the Stage 4 review fix --
    see `_DECOMPRESSION_ERRORS`). The original is not required to carry a
    `mission` entry of its own -- `mission_key_from_bytes` tolerates
    absence, see module docstring. Returns `None`, not a raised
    exception, when even the temp copy's own entries can't be hashed --
    `compute_mission_file_result` turns that into a `MissionFileResult.
    error`."""
    if mission_path is None:
        logger.debug("no mission_path from Hook, keying from temp copy")
        return _mission_key_from_bytes_safe(temp_bytes)
    try:
        original_bytes = _read_file_bytes_capped(mission_path, max_size)
    except MissionFileError as exc:
        logger.debug(
            "original mission file %r unreadable (%s), falling back to temp copy",
            mission_path,
            exc,
        )
        return _mission_key_from_bytes_safe(temp_bytes)
    key = _mission_key_from_bytes_safe(original_bytes)
    if key is None:
        logger.debug(
            "original mission file %r could not be hashed, falling back to temp copy",
            mission_path,
        )
        return _mission_key_from_bytes_safe(temp_bytes)
    return key


class MissionFileCache:
    """Holds the latest `MissionFileResult` -- same "latest of one" shape
    as `MissionStartCache`, serving `GET /mission_start/miz`. A fresh
    event always overwrites the previous result, including with an error
    result, so a stale file is never served after a newer event fails to
    produce one (the `409`/`404` split in `api.server`'s own handler is
    what tells a late requester the cache has moved on)."""

    def __init__(self) -> None:
        self._latest: MissionFileResult | None = None

    def push(self, result: MissionFileResult) -> None:
        self._latest = result

    def latest(self) -> MissionFileResult | None:
        return self._latest
