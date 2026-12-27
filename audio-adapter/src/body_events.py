"""Events audio-adapter pushes to body-layer's `POST /audio/events`.

Two types. `playback` is the end of one spoken line
(`plans/ac-b6-playback-stopped/plan.md`). `transcript` is one recognised
command (`[[AA-B10]]`), pushed so body-layer acts on it at once instead of
at its next poll; a transcript whose push fails goes back to the poll queue
(`TranscriptQueue`), so it is never lost. Under `--target aircraft-layer`
the collector reports it to `POST /playback/events` and this module relays
it; under `--target local` the local sink reports it itself. Body-layer sees
one source either way.

**Never blocks the caller, keeps order.** `push_playback` only enqueues; one
daemon thread POSTs in order. Body-layer relies on that order: lines cleared
by an urgent push are reported before the urgent line ends. The queue is
bounded and drops its oldest entry on overflow. A failed POST is dropped and
logged once per outage, because body-layer times out a missing event.
"""

from __future__ import annotations

import json
import logging
import queue
import threading
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any, Final

logger = logging.getLogger(__name__)

#: Outcome -> reasons allowed with it. Own copy of the collector's
#: `collector.playback_events.OUTCOME_REASONS` (module independence): the
#: `POST /playback/events` validator and the local sinks both use it.
OUTCOME_REASONS: Final[dict[str, frozenset[str]]] = {
    "finished": frozenset({"played"}),
    "interrupted": frozenset({"cut"}),
    "dropped": frozenset(
        {
            "preempted",
            "stopped",
            "gate_closed",
            "queue_overflow",
            "play_failed",
            "write_failed",
        }
    ),
}

BODY_EVENTS_PATH: Final = "/audio/events"

#: Loopback hop on the Mac; a stuck POST would delay every later event.
_POST_TIMEOUT_S: Final = 1.0

#: Insurance against a dead peer: one event per spoken line.
_MAX_QUEUE_LEN: Final = 64


def validate_playback_event(data: object) -> tuple[dict[str, str] | None, str | None]:
    """`(event, error)`, exactly one `None`. Accepts
    `{"correlation_id": str<=128, "outcome": ..., "reason": ...}` with the
    reason one allowed for that outcome; extra keys are refused."""
    if not isinstance(data, dict):
        return None, "body must be a JSON object"
    if set(data) != {"correlation_id", "outcome", "reason"}:
        return None, "body must have exactly 'correlation_id', 'outcome', 'reason'"
    correlation_id = data["correlation_id"]
    if not isinstance(correlation_id, str) or not 0 < len(correlation_id) <= 128:
        return None, "'correlation_id' must be a string of 1 to 128 characters"
    outcome, reason = data["outcome"], data["reason"]
    if not isinstance(outcome, str) or outcome not in OUTCOME_REASONS:
        return None, f"unknown 'outcome': {outcome!r}"
    if not isinstance(reason, str) or reason not in OUTCOME_REASONS[outcome]:
        return None, f"'reason' {reason!r} not allowed with outcome {outcome!r}"
    return {
        "correlation_id": correlation_id,
        "outcome": outcome,
        "reason": reason,
    }, None


_Item = tuple[dict[str, Any], Callable[[], None] | None]


class BodyEventPusher:
    """Background POSTer to body-layer's `POST /audio/events`.
    `base_url` has no trailing slash, e.g. `http://127.0.0.1:7806`."""

    def __init__(self, base_url: str, timeout_s: float = _POST_TIMEOUT_S) -> None:
        self._url = f"{base_url}{BODY_EVENTS_PATH}"
        self._timeout_s = timeout_s
        #: `(event, on_failure)`; `on_failure` runs when the event cannot
        #: be delivered (POST failed, or dropped on overflow).
        self._queue: queue.Queue[_Item | None] = queue.Queue(maxsize=_MAX_QUEUE_LEN)
        self._worker: threading.Thread | None = None
        self._failing = False

    def open(self) -> None:
        self._worker = threading.Thread(target=self._run, daemon=True)
        self._worker.start()

    def close(self) -> None:
        self._put(None)
        if self._worker is not None:
            self._worker.join(timeout=5)
            self._worker = None

    def push_playback(self, correlation_id: str, outcome: str, reason: str) -> None:
        """Queue one playback event. Never raises, never blocks."""
        self._put(
            (
                {
                    "type": "playback",
                    "correlation_id": correlation_id,
                    "outcome": outcome,
                    "reason": reason,
                },
                None,
            )
        )

    def push_transcript(
        self, row: dict[str, Any], on_failure: Callable[[], None]
    ) -> None:
        """Queue one recognised command (`TranscriptEvent.to_dict()`).
        `on_failure` runs on this pusher's thread if it cannot be
        delivered. Never raises, never blocks."""
        self._put(({"type": "transcript", **row}, on_failure))

    def _put(self, item: _Item | None) -> None:
        while True:
            try:
                self._queue.put_nowait(item)
                return
            except queue.Full:
                try:
                    stale = self._queue.get_nowait()
                except queue.Empty:
                    continue
                logger.warning("body event queue full -- dropping oldest event")
                if stale is not None:
                    _fail(stale)

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                return
            if not self._post(item[0]):
                _fail(item)

    def _post(self, event: dict[str, Any]) -> bool:
        request = urllib.request.Request(
            self._url,
            data=json.dumps(event).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_s) as response:
                response.read()
        except (urllib.error.URLError, OSError) as exc:
            if not self._failing:
                self._failing = True
                logger.warning("event push to %s failed: %s", self._url, exc)
            return False
        if self._failing:
            self._failing = False
            logger.info("event push to %s recovered", self._url)
        return True


def _fail(item: _Item) -> None:
    on_failure = item[1]
    if on_failure is None:
        return
    try:
        on_failure()
    except Exception:
        logger.warning("event failure fallback raised", exc_info=True)
