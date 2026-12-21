"""Playback-ended events, pushed from the collector to audio-adapter.

The collector is the only process that knows when a spoken line actually
stopped. `AudioPlaybackSender` reports each line that carried a
`correlation_id` once, when it ended, through `PlaybackEventSender.emit`.
audio-adapter relays the event to body-layer, which paces Petrovich's speech on it
(`plans/ac-b6-playback-stopped/plan.md`).

**Never blocks playback.** `emit` only enqueues. One daemon thread POSTs in
order, so a line the worker cleared before an urgent line is always reported
before the urgent line itself, and body-layer relies on that order. The
queue is bounded and drops its oldest entry on overflow. A failed POST is
dropped and logged once per outage: body-layer times out a missing event and
falls back to its estimate.
"""

from __future__ import annotations

import json
import logging
import queue
import threading
import urllib.error
import urllib.request
from typing import Final, Literal

logger = logging.getLogger(__name__)

PlaybackOutcome = Literal["finished", "interrupted", "dropped"]

#: The wire contract shared with audio-adapter's `POST /playback/events`
#: validator: an outcome and the reasons allowed with it.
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

PLAYBACK_EVENTS_PATH: Final = "/playback/events"

#: Short: a stuck POST delays every later event behind it, and body-layer
#: times out a missing event anyway.
_POST_TIMEOUT_S: Final = 1.0

#: Insurance against a dead peer, not a rate limit: one event per spoken line.
_MAX_QUEUE_LEN: Final = 64


class PlaybackEventSender:
    """Background POSTer of playback-ended events to `url`
    (`http://<audio-adapter>:7795/playback/events`)."""

    def __init__(self, url: str, timeout_s: float = _POST_TIMEOUT_S) -> None:
        self._url = url
        self._timeout_s = timeout_s
        self._queue: queue.Queue[dict[str, str] | None] = queue.Queue(
            maxsize=_MAX_QUEUE_LEN
        )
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

    def emit(self, correlation_id: str, outcome: PlaybackOutcome, reason: str) -> None:
        """Queue one event. Never raises, never blocks."""
        self._put(
            {"correlation_id": correlation_id, "outcome": outcome, "reason": reason}
        )

    def _put(self, item: dict[str, str] | None) -> None:
        while True:
            try:
                self._queue.put_nowait(item)
                return
            except queue.Full:
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    continue
                logger.warning("playback event queue full -- dropping oldest event")

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                return
            self._post(item)

    def _post(self, event: dict[str, str]) -> None:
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
                logger.warning("playback event push to %s failed: %s", self._url, exc)
            return
        if self._failing:
            self._failing = False
            logger.info("playback event push to %s recovered", self._url)
