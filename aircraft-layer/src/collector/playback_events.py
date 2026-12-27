"""Playback-ended events, pushed from the collector to audio-adapter.

The collector is the only process that knows when a spoken line actually
stopped. `AudioPlaybackSender` reports each line that carried a
`correlation_id` once, when it ended, through `PlaybackEventSender.emit`.
audio-adapter relays the event to body-layer, which paces Petrovich's speech on it
(`plans/ac-b6-playback-stopped/plan.md`).

**Never blocks playback.** `emit` only enqueues (`JsonEventSender`). Its
one worker POSTs in order, so a line the worker cleared before an urgent
line is always reported before the urgent line itself, and body-layer
relies on that order. A failed POST is dropped: body-layer times out a
missing event and falls back to its estimate.
"""

from __future__ import annotations

from typing import Final, Literal

from collector.json_event_sender import JsonEventSender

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


class PlaybackEventSender(JsonEventSender):
    """Background POSTer of playback-ended events to `url`
    (`http://<audio-adapter>:7795/playback/events`)."""

    def __init__(self, url: str, timeout_s: float = 1.0) -> None:
        super().__init__(url, "playback event", timeout_s=timeout_s)

    def emit(self, correlation_id: str, outcome: PlaybackOutcome, reason: str) -> None:
        """Queue one event. Never raises, never blocks."""
        self.send(
            {"correlation_id": correlation_id, "outcome": outcome, "reason": reason}
        )
