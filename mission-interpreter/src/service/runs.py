"""The MI service's one-worker-thread, FIFO run queue (`plans/
bl15-mission-start/plan-stage2.md` Implementation Plan Stage 2) -- at most
one full interpretation runs at a time, one run per mission key.

**Idempotent by key** (plan: "an existing run or reading for the key is
returned, never a second run"). `request_full` checks `ReadingStore.
has_reading` and this manager's own in-memory record before ever queuing
anything new.

**Cancel/finish-without-answers are honoured at the next stage boundary**
(plan: "the in-flight model call completes and is thrown away"): both set
the run's `threading.Event`, which `player_intent.console.
PlayerIntentConsole.run` already checks before/during each question
(`console.py`'s own "stop signal" docstring) -- there is no cooperative
cancellation point inside a blocking Ollama/world-model HTTP call, so a
cancel requested mid-model-call still lets that one call finish before the
worker notices; `_run_one` checks `cancel_requested` again immediately
before publishing a result, mirroring `brain-layer/src/server.py`'s
`JobSlot.is_current` check at the one point that matters.

**Failure reasons are a closed set** (plan): `ollama_unavailable`,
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
import zipfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, TextIO

from miz.reader import MizParseError
from player_intent.console import PlayerIntentConsole
from player_intent.main import DEFAULT_OLLAMA_URL, interpret
from runtime.compile import compile_current_mission
from service.briefing_text import answers_from_understanding, render_briefing_report
from service.store import QuestionsOutcome, ReadingStore
from synth.ollama_client import (
    OllamaModelNotPulledError,
    OllamaUnavailableError,
)
from world_enrich.world_model_client import WorldModelClientError

logger = logging.getLogger(__name__)

RunState = Literal[
    "route_ready",
    "queued",
    "running",
    "awaiting_answers",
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
    pending_questions: int = 0
    stop_event: threading.Event = field(default_factory=threading.Event)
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
        ask_questions: bool = True,
        rebuild: bool = False,
    ) -> None:
        self._store = store
        # `--rebuild` (user, 2026-12-09: "forces rebuilding the mission
        # understanding, clears the old one first"): the first mission
        # start of each key in this process wipes its stored reading.
        # Once per key per process, so a restarted mission reuses the
        # reading this process just built.
        self._rebuild = rebuild
        self._rebuilt: set[str] = set()
        self._rebuild_lock = threading.Lock()
        # `--no-questions` (MI-B7, user 2026-12-08): skip the player
        # questions -- nothing downstream consumes the answers yet.
        self._ask_questions = ask_questions
        # The questions console's own stream (`sys.stdout` unless a test
        # passes one) -- also where mission starts and reused readings are
        # announced, so the person at this terminal sees every reading
        # Petrovich is given (user, 2026-12-07).
        self._out = console_output
        self._world_model_url = world_model_url
        self._ollama_model = ollama_model
        self._ollama_url = ollama_url
        self._records: dict[str, _RunRecord] = {}
        self._records_lock = threading.Lock()
        # `plans/mi-brief-prose/plan.md` Stage 6, `GET /brief/current` --
        # the most-recently-started mission key, in-memory, lost on a
        # service restart (same posture `RunManager`'s own in-flight
        # records already accept -- the plan's Risks section: "the pilot
        # would see a 404 until the next PUT /missions/{key}").
        self._current_key: str | None = None
        # `plans/mi-brief-nav-edit/plan.md`, Decision U1 -- bumped on
        # every `PUT /missions/{key}` (same event as `_current_key`
        # above, same lock), so the page's own `localStorage` edit
        # entries can be keyed by `(mission_key, run_id)`: a re-run of
        # the *same* `.miz` still clears the pilot's page edits (the
        # user's own "New run of MI - no" answer), even though the
        # mission key itself is unchanged.
        self._run_seq = 0
        # WP0's resolved MGRS string, cached per mission key
        # (`plans/mi-brief-nav-edit/performance-review.md`, finding 1):
        # WP0 is immutable for the life of a run, so `/nav-recompute`
        # resolving it fresh on every call was a wholly wasted
        # ~140-500 ms `describe_position` round trip per request. Popped
        # on the key's own next `announce_mission_start` (a new `PUT` --
        # a new run, per Decision U1 above -- even of the same mission
        # key), same invalidation event as `_run_seq`/`_current_key`.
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
        record (`queued`/`running`/`awaiting_answers`/`failed`/
        `cancelled`, lost on restart -- "runs in flight at a service
        restart are lost," plan Stage 2). `None` means nothing is known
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
        """Called first thing on every `PUT /missions/{key}`. With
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
        """The most-recently-started mission key (`GET /brief/current`,
        plan Stage 6), or `None` if no mission has started this process."""
        return self._current_key

    def current_run_seq(self) -> int:
        """The current key's own run counter (`plans/mi-brief-nav-edit/
        plan.md`, Decision U1) -- `0` before any `PUT /missions/{key}`
        has ever been seen, incremented on every call to
        `announce_mission_start` thereafter (same lock as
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

    def announce_mission_start(self, key: str) -> None:
        """One line per `PUT /missions/{key}` -- every DCS mission start
        body-layer hands over, reused or new, hot or cold. Also the one
        place `current_key()`/`current_run_seq()` are updated -- "always
        show the current active mission" (explore notes, 2026-12-08),
        and "a new MI run of the same file also wipes the edits"
        (goal-check answer 1 / Decision U1)."""
        self._current_key = key
        with self._records_lock:
            self._run_seq += 1
            self._wp0_mgrs_cache.pop(key, None)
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
        # `reading.json`) -- Stage 7's fixed template needs `briefing_
        # facts`/`narrative`, which only the full `MissionUnderstanding`
        # carries structured (see `service.briefing_text`'s own module
        # docstring on why this renderer works off plain JSON dicts).
        understanding = self._store.load_understanding(key)
        if understanding is None:
            return
        meta = self._store.load_meta(key) or {}
        out = self._output()
        out.write(
            render_briefing_report(
                _tagged_value(understanding.get("briefing_facts")) or {},
                _tagged_value(understanding.get("narrative")),
                answers_from_understanding(understanding),
                title=(
                    f"using saved reading, key {key[:12]}... "
                    f"(questions: {meta.get('questions', 'unknown')})"
                ),
            )
        )
        out.flush()

    def _output(self) -> TextIO:
        return self._out if self._out is not None else sys.stdout

    def finish_without_answers(self, key: str) -> None:
        record = self._records.get(key)
        if record is not None:
            record.stop_event.set()

    def cancel(self, key: str) -> None:
        record = self._records.get(key)
        if record is not None:
            record.cancel_requested = True
            record.stop_event.set()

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
        console = PlayerIntentConsole(
            input_=sys.stdin,
            output=self._output(),
            discard_pending=_discard_typed_ahead,
        )
        self._print_run_header(console, key, miz_path)

        def _on_question_count(count: int) -> None:
            record.pending_questions = count
            if count > 0 and not record.cancel_requested:
                record.state = "awaiting_answers"

        try:
            understanding = interpret(
                miz_path,
                world_model_url=self._world_model_url,
                ollama_model=self._ollama_model,
                console=console,
                ollama_url=self._ollama_url,
                ask_questions=self._ask_questions,
                stop_event=record.stop_event,
                on_question_count=_on_question_count,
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

        questions: QuestionsOutcome
        if record.pending_questions == 0:
            questions = "none"
        elif len(understanding.player_intent) >= record.pending_questions:
            questions = "answered"
        else:
            questions = "skipped"
        compact = compile_current_mission(understanding)
        self._store.save_reading(
            key,
            compact=compact,
            full=understanding,
            model=self._ollama_model,
            questions=questions,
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
        console.output.write(
            render_briefing_report(
                facts_dict,
                narrative_dict,
                [
                    (tagged.value.question_text, tagged.value.parsed)
                    for tagged in understanding.player_intent
                ],
                title=f"done: reading saved (questions: {questions})",
            )
        )
        console.output.flush()

    def _print_run_header(
        self, console: PlayerIntentConsole, key: str, miz_path: Path
    ) -> None:
        # The console prints a header naming the mission file before its
        # first question (plan Stage 2) -- written directly to the
        # console's own output stream rather than a second console
        # wrapper, since nothing else about `PlayerIntentConsole` needs
        # changing for this.
        console.output.write(f"--- {miz_path.name} (key {key[:12]}...) ---\n")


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


def _discard_typed_ahead() -> None:
    """Drop whatever was typed into the terminal before a question appeared
    (`player_intent.console`'s own docstring): `TCIFLUSH` discards the
    tty's pending input. A no-op when stdin is not a terminal (tests, a
    pipe) or `termios` is unavailable -- never fails a run over this."""
    try:
        import termios

        if sys.stdin.isatty():
            termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    except (ImportError, OSError, ValueError):
        pass
