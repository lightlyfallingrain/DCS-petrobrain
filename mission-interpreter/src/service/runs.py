"""The MI service's one-worker-thread, FIFO run queue -- at most one full
interpretation runs at a time, one run per mission key.

**Idempotent by key**: an existing run or reading for the key is returned,
never a second run. `request_full` checks `ReadingStore.
has_reading` and this manager's own in-memory record before ever queuing
anything new.

**A cancel is honoured when the run ends** (the in-flight model call
completes and is thrown away): there is no cooperative cancellation
point inside a blocking Ollama/world-model HTTP call, so `_run_one` checks
`cancel_requested` immediately before publishing a result, mirroring
`brain-layer/src/server.py`'s `JobSlot.is_current` check at the one point
that matters.

**No questions console** (all interaction is via the brief page): a run
never pauses for answers; the pilot's areas arrive through the brief
page's questions box (`service.areas`).

**Failure reasons are a closed set**: `ollama_unavailable`,
`model_not_pulled`, `world_model_unavailable`, `bad_mission_file`,
`internal_error` -- `_reason_for` is the one place that maps an exception
to one of these; the exception's own text goes to the log only, never to
a caller (this process has no reason to echo a stack trace over HTTP)."""

from __future__ import annotations

import dataclasses
import logging
import queue
import sys
import threading
import urllib.error
import zipfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal, TextIO
from uuid import uuid4

from miz.reader import MizParseError
from player_intent.main import DEFAULT_OLLAMA_URL, interpret
from runtime.compile import compile_current_mission
from service.areas import FreeTextRead
from service.briefing_text import answers_from_understanding, render_briefing_report
from service.store import ReadingStore
from synth.free_text_areas import read_free_text
from synth.ollama_client import (
    OllamaClient,
    OllamaClientError,
    OllamaModelNotPulledError,
    OllamaUnavailableError,
)
from world_enrich.world_model_client import WorldModelClientError

logger = logging.getLogger(__name__)


def _timed_out(exc: Exception) -> bool:
    """`OllamaClient` maps a timeout to `OllamaUnavailableError` (a
    `TimeoutError` is an `OSError`); the cause tells them apart -- raised
    on read directly, or inside a `URLError` on connect."""
    cause = exc.__cause__
    if isinstance(cause, urllib.error.URLError):
        cause = cause.reason  # type: ignore[assignment]
    return isinstance(cause, TimeoutError)


def _free_text_reason(exc: Exception) -> str:
    if isinstance(exc, OllamaUnavailableError) and _timed_out(exc):
        return "the model took too long (it may be busy with the reading)"
    if isinstance(exc, OllamaUnavailableError):
        return "the model is not running"
    if isinstance(exc, OllamaModelNotPulledError):
        return "the model is not installed"
    return "the model's answer was unusable"


RunState = Literal[
    "route_ready",
    "queued",
    "running",
    "done",
    "failed",
    "cancelled",
]

FailureReason = Literal[
    "ollama_unavailable",
    "model_not_pulled",
    "world_model_unavailable",
    "bad_mission_file",
    "internal_error",
]

BAD_MISSION_FILE_EXCEPTIONS: tuple[type[Exception], ...] = (
    MizParseError,
    zipfile.BadZipFile,
    KeyError,
    UnicodeDecodeError,
    FileNotFoundError,
)


def _reason_for(exc: Exception) -> FailureReason:
    if isinstance(exc, OllamaUnavailableError):
        return "ollama_unavailable"
    if isinstance(exc, OllamaModelNotPulledError):
        return "model_not_pulled"
    if isinstance(exc, WorldModelClientError):
        return "world_model_unavailable"
    if isinstance(exc, BAD_MISSION_FILE_EXCEPTIONS):
        return "bad_mission_file"
    return "internal_error"


@dataclass
class _RunRecord:
    key: str
    state: RunState = "queued"
    reason: FailureReason | None = None
    cancel_requested: bool = False


class RunManager:
    """Owns every key's `_RunRecord` plus the single FIFO worker thread
    that actually calls `interpret(...)`. Constructed once per service
    process; `world_model_url`/`ollama_model`/`ollama_url` are fixed for
    the process's lifetime. `store` is also consulted directly by
    `state_of` -- a completed reading (`ReadingStore.has_reading`)
    survives a service restart even though this manager's own in-memory
    records do not."""

    def __init__(
        self,
        store: ReadingStore,
        *,
        world_model_url: str,
        ollama_model: str,
        ollama_url: str = DEFAULT_OLLAMA_URL,
        console_output: TextIO | None = None,
        rebuild: bool = False,
    ) -> None:
        self._store = store
        # `--rebuild` forces rebuilding the mission understanding, clearing
        # the old one first: the first mission start of each key in this
        # process wipes its stored reading.
        # Once per key per process, so a restarted mission reuses the
        # reading this process just built.
        self._rebuild = rebuild
        self._rebuilt: set[str] = set()
        self._rebuild_lock = threading.Lock()
        # The service terminal's stream (`sys.stdout` unless a test passes
        # one) -- where mission starts, runs and reused readings are
        # announced, so the person at this terminal sees every reading
        # Petrovich is given.
        self._out = console_output
        self._world_model_url = world_model_url
        self._ollama_model = ollama_model
        self._ollama_url = ollama_url
        self._records: dict[str, _RunRecord] = {}
        self._records_lock = threading.Lock()
        # `GET /brief/current` -- the most-recently-started mission key,
        # in-memory, lost on a service restart (same posture `RunManager`'s
        # own in-flight records accept: the pilot sees a 404 until the next
        # mission start).
        self._current_key: str | None = None
        # Bumped on every mission start (`POST .../start` or
        # `PUT /missions/{key}`; same event as `_current_key` above, same
        # lock). The page uses it only to clear its old `localStorage`
        # edit entries, keyed by `(mission_key, run_id)`.
        self._run_seq = 0
        self._start_ticket = 0
        self._active_start_ticket = 0
        self._run_token: str | None = None
        self._bingo_kg: int | None = None
        self._bingo_revision = 0
        # WP0's resolved MGRS string, cached per mission key: WP0 is
        # immutable for the life of a run, so resolving it fresh on every
        # `/nav-recompute` call would waste a ~140-500 ms
        # `describe_position` round trip per request. Popped on the key's
        # own next `activate_mission` (a new run, even of the same
        # mission key), same invalidation event as `_run_seq`/`_current_key`.
        self._wp0_mgrs_cache: dict[str, str | None] = {}
        self._queue: queue.Queue[str] = queue.Queue()
        self._worker = threading.Thread(
            target=self._run_loop, daemon=True, name="mi-run-worker"
        )
        self._worker.start()

    @property
    def world_model_url(self) -> str:
        """This process's own bound world-model base URL -- `service.
        server`'s `POST /missions/{key}/nav-recompute` handler builds its
        own `WorldModelClient` per request from this (the mission's own
        theatre varies per key; the world-model base URL does not), so
        it reuses this manager's existing constructor arg rather than a
        second copy threaded through `MissionInterpreterServer`."""
        return self._world_model_url

    def state_of(self, key: str) -> RunState | None:
        """The key's lifecycle, combining the store (ground truth for
        `done`, survives a restart) with this process's own in-memory
        record (`queued`/`running`/`failed`/
        `cancelled`, lost on restart -- runs in flight at a service
        restart are lost). `None` means nothing is known
        for this key at all -- never `PUT`."""
        if self._store.has_reading(key):
            return "done"
        record = self._records.get(key)
        if record is not None:
            return record.state
        if self._store.has_route(key):
            return "route_ready"
        return None

    def reason_of(self, key: str) -> FailureReason | None:
        record = self._records.get(key)
        return record.reason if record is not None else None

    def request_full(self, key: str) -> RunState:
        """Queues a full run for `key` unless one is already stored or in
        flight -- idempotent, see module docstring. Raises `ValueError`
        (the server turns this into a `400`) if no route was ever stored
        for `key` -- `PUT /missions/{key}` must precede this call."""
        if self._store.has_reading(key):
            self._print_saved_reading(key)
            return "done"
        if not self._store.has_route(key):
            raise ValueError(
                f"no stored route for key {key!r} -- PUT /missions/{key} first"
            )
        with self._records_lock:
            existing = self._records.get(key)
            if existing is not None:
                return existing.state
            self._records[key] = _RunRecord(key=key)
        logger.info(
            "MI run: key %s... queued (%d run(s) ahead)", key[:12], self._queue.qsize()
        )
        self._queue.put(key)
        return "queued"

    def clear_for_rebuild(self, key: str) -> None:
        """Called first thing on every `POST /missions/{key}/start` and
        `PUT /missions/{key}`. With
        `--rebuild`, deletes the key's stored reading the first time this
        process sees the key, so the PUT re-reads the route and the full
        run builds a new understanding. No-op otherwise."""
        if not self._rebuild:
            return
        with self._rebuild_lock:
            if key in self._rebuilt:
                return
            self._rebuilt.add(key)
            cleared = self._store.clear(key)
        if cleared:
            logger.info("MI --rebuild: cleared stored reading for key %s...", key[:12])
            print(
                f"--rebuild: old reading cleared for mission {key[:12]}..., "
                "building a new one",
                file=self._output(),
                flush=True,
            )

    def current_key(self) -> str | None:
        """The most-recently-started mission key (`GET /brief/current`), or
        `None` if no mission has started this process."""
        with self._records_lock:
            return self._current_key

    def current_run_seq(self) -> int:
        """The current key's own run counter -- `0` before any `PUT /missions/{key}`
        has ever been seen, incremented on every call to
        `activate_mission` thereafter (same lock as
        `_records_lock`, since both are touched from the HTTP handler
        thread)."""
        with self._records_lock:
            return self._run_seq

    def wp0_mgrs(self, key: str, resolver: Callable[[], str | None]) -> str | None:
        """The key's WP0 MGRS string, resolved once per key and reused
        across every `/nav-recompute` call until the key's next `PUT`
        (see `_wp0_mgrs_cache`'s own docstring above). `resolver` is
        called -- and may raise -- outside the lock, since it makes a
        blocking world-model HTTP call; two near-simultaneous cache
        misses for the same key may both call it once (idempotent,
        acceptable given how rarely two edits race on a fresh key)."""
        with self._records_lock:
            if key in self._wp0_mgrs_cache:
                return self._wp0_mgrs_cache[key]
        value = resolver()
        with self._records_lock:
            self._wp0_mgrs_cache[key] = value
        return value

    def current_briefing_run(
        self,
    ) -> tuple[str | None, int, str | None, int | None, int]:
        """Snapshot the page identity and live setting under the same lock."""
        with self._records_lock:
            return (
                self._current_key,
                self._run_seq,
                self._run_token,
                self._bingo_kg,
                self._bingo_revision,
            )

    def bingo_setting(
        self, key: str, token: str, *, write: tuple[int, int] | None = None
    ) -> tuple[bool, dict[str, int | None]] | None:
        """Read or compare-and-set bingo fuel. None means a stale run."""
        with self._records_lock:
            if key != self._current_key or token != self._run_token:
                return None
            accepted = write is None or write[0] == self._bingo_revision
            if accepted and write is not None:
                self._bingo_kg = write[1]
                self._bingo_revision += 1
            return accepted, {
                "bingo_fuel_kg": self._bingo_kg,
                "bingo_revision": self._bingo_revision,
            }

    def reserve_mission_start(self) -> int:
        """Order valid start requests before they enter the storage path."""
        with self._records_lock:
            self._start_ticket += 1
            return self._start_ticket

    def activate_mission(self, key: str, ticket: int) -> str | None:
        """Publish the run if no newer request has successfully started one."""
        with self._records_lock:
            if ticket <= self._active_start_ticket:
                return None
            self._active_start_ticket = ticket
            self._current_key = key
            self._run_seq += 1
            self._run_token = uuid4().hex
            self._bingo_kg = None
            self._bingo_revision = 0
            self._wp0_mgrs_cache.pop(key, None)
            return self._run_token

    def announce_mission_start(self, key: str) -> None:
        """Write the mission start line to the service console."""
        route = self._store.load_route(key) or {}
        start_kind = route.get("start_kind", "unknown")
        saved = (
            "saved reading on file"
            if self._store.has_reading(key)
            else "no saved reading"
        )
        out = self._output()
        out.write(
            f"--- mission start: key {key[:12]}..., {start_kind} start, {saved} ---\n"
        )
        out.flush()

    def _print_saved_reading(self, key: str) -> None:
        # Reads the full, stored `understanding.json` (not the compact
        # `reading.json`) -- the fixed template needs `briefing_
        # facts`/`narrative`, which only the full `MissionUnderstanding`
        # carries structured (see `service.briefing_text`'s own module
        # docstring on why this renderer works off plain JSON dicts).
        understanding = self._store.load_understanding(key)
        if understanding is None:
            return
        out = self._output()
        out.write(
            render_briefing_report(
                _tagged_value(understanding.get("briefing_facts")) or {},
                _tagged_value(understanding.get("narrative")),
                answers_from_understanding(understanding),
                title=f"using saved reading, key {key[:12]}...",
            )
        )
        out.flush()

    def _output(self) -> TextIO:
        return self._out if self._out is not None else sys.stdout

    def read_free_text(self, text: str) -> FreeTextRead:
        """The brief page's free-text box, read by the same
        model the reading uses (`synth.free_text_areas`). A model that
        cannot answer gives `"not_read"`, never an error: the typed boxes
        still count."""
        if not text.strip():
            return FreeTextRead("empty", {}, [])
        client = OllamaClient(model=self._ollama_model, base_url=self._ollama_url)
        try:
            entries, refusals = read_free_text(text, client)
        except OllamaClientError as exc:
            logger.warning("free text not read: %s", exc)
            return FreeTextRead("not_read", {}, [], reason=_free_text_reason(exc))
        return FreeTextRead("read", entries, refusals)

    def cancel(self, key: str) -> None:
        record = self._records.get(key)
        if record is not None:
            record.cancel_requested = True

    def _run_loop(self) -> None:
        while True:
            key = self._queue.get()
            try:
                self._run_one(key)
            except Exception:
                logger.exception("mi-run-worker: unhandled error running %s", key)

    def _run_one(self, key: str) -> None:
        record = self._records[key]
        if record.cancel_requested:
            record.state = "cancelled"
            return

        miz_path = self._store.miz_path(key)
        record.state = "running"
        logger.info("MI run: key %s... started", key[:12])
        out = self._output()
        out.write(f"--- {miz_path.name} (key {key[:12]}...) ---\n")
        out.flush()

        try:
            understanding = interpret(
                miz_path,
                world_model_url=self._world_model_url,
                ollama_model=self._ollama_model,
                ollama_url=self._ollama_url,
            )
        except Exception as exc:
            reason = _reason_for(exc)
            logger.exception("mi-run-worker: run for %s failed (%s)", key, reason)
            record.state = "failed"
            record.reason = reason
            return

        if record.cancel_requested:
            record.state = "cancelled"
            return

        compact = compile_current_mission(understanding)
        self._store.save_reading(
            key,
            compact=compact,
            full=understanding,
            model=self._ollama_model,
            questions="none",
        )
        record.state = "done"
        logger.info("MI run: key %s... done, reading saved", key[:12])
        facts_dict = (
            dataclasses.asdict(understanding.briefing_facts.value)
            if understanding.briefing_facts is not None
            else {}
        )
        narrative_dict = (
            dataclasses.asdict(understanding.narrative.value)
            if understanding.narrative is not None
            else None
        )
        out.write(
            render_briefing_report(
                facts_dict, narrative_dict, [], title="done: reading saved"
            )
        )
        out.flush()


def _tagged_value(tagged: Any) -> Mapping[str, Any] | None:
    """Unwraps a stored `Tagged[...]`'s own JSON shape (`{"value": ...,
    "epistemic_status": ..., ...}`) down to its `value` -- `None` if
    `tagged` isn't a `Tagged`-shaped mapping, or its `value` isn't itself
    a mapping (e.g. the field was never populated,
    `Tagged(value=None, ...)`)."""
    if isinstance(tagged, Mapping):
        value = tagged.get("value")
        if isinstance(value, Mapping):
            return value
    return None
