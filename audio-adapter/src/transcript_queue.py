"""The inbound-speech counterpart to `server.py`'s outbound `/speak` path
(`plans/inbound-speech/plan.md`) -- a **bounded FIFO event queue**,
not a "latest" cache, mirroring `aircraft-layer/src/collector/cache.py`'s
`F10CommandQueue` shape and its own reasoning almost exactly: two spoken
transmissions landing inside one body-layer poll interval must both
survive, and a single-slot cache would silently collapse them into one --
a real behavioral loss for discrete commands in the same way it would be
for F10 selections.

`POST /transcribe` (`server.py`) pushes one `TranscriptEvent` per
recognised clip. With a `pusher` (`[[AA-B10]]`, `BodyEventPusher.
push_transcript`) it is first sent straight to body-layer, and reaches this
queue only if that push fails; the poll stays the fallback.
Otherwise it is queued here; `GET /transcripts/poll` drains all of them, oldest first,
mutating this queue's state on every call (drain-on-GET, at-most-once
delivery, same contract as `F10CommandQueue.drain_all`/`GET /f10_commands/
poll`) -- body-layer is the only poller of this endpoint, so the
single-poller caveat holds here too.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from command_matcher import SlotValue

#: Bounded so a pathological flood of transcribed clips (or a stuck
#: poller) cannot grow this queue unboundedly -- same generous-relative-to-
#: plausible-rate reasoning as `F10CommandQueue`'s own bound: a player can
#: only press PTT so many times per second.
_MAX_QUEUE_LEN = 64


@dataclass(frozen=True)
class TranscriptEvent:
    """One recognised-and-matched transcript (`plans/inbound-speech/
    plan.md` Decision 6's `GET /transcripts/poll` row) -- text and match
    metadata only, **never** audio bytes, a WAV path, or
    which engine ran (the plan's "body-layer never sees audio" invariant).
    `token`/`match_ratio`/`verb_anchored`/`ambiguous`/`slots` are
    `command_matcher.MatchResult`'s own fields, carried through unchanged
    -- see that dataclass's docstring for why `token`/`match_ratio`/
    `verb_anchored`/`ambiguous` are all required rather than `token`/
    `match_ratio` alone: `token=None` cannot by itself distinguish "not a
    command attempt" from "verb-anchored but unresolved" from "ambiguous",
    three behaviourally distinct outcomes. `slots` (`plans/
    watch-reporting/plan.md` Decision 2b-i) is one dict for every parsed
    slot, not a mutually-exclusive optional field per slot type. `t_wall` is
    `time.time()` at the moment `POST /transcribe` recognised the clip,
    not when body-layer eventually polls it."""

    transcript: str
    confidence: float
    token: str | None
    match_ratio: float
    verb_anchored: bool
    ambiguous: bool
    t_wall: float
    #: `Mapping`, not `dict` -- see `command_matcher.MatchResult.slots`'s
    #: own comment on why (covariance; this field is assigned straight
    #: from that one in `server.py`).
    slots: Mapping[str, SlotValue] | None = None
    #: The capture-side correlation id (`plans/voice-latency-instrumentation/
    #: plan.md`), carried through from `POST /transcribe`'s own
    #: optional body field when the capture process supplied one. `None`
    #: for a clip posted with no id (e.g. a direct `curl`) -- joining on `None` is meaningless, so the reducer
    #: (`tools/join_voice_latency.py`) simply has nothing to join that row
    #: against, not an error.
    correlation_id: str | None = None
    #: `plans/brain-tool-calls/plan.md` D4's wire note -- `command_matcher.
    #: MatchResult.addressed`, carried through unchanged. Body-layer reads
    #: an absent key as `False` (`body._poll_transcripts`'s own
    #: `item.get("addressed", False)`).
    addressed: bool = False
    #: The capture side's own `t_ptt_release_wall` (`server.py`'s parsed
    #: body field, `plans/voice-latency-instrumentation/plan.md`) -- a mark
    #: command needs the real PTT-release wall-clock time to look up
    #: ownship's position *at that moment* (`body.ownship_at_or_before`,
    #: `plans/set-mark/plan.md`), not the recognition-receipt time `t_wall`
    #: above carries. `None` for a clip posted with no release timestamp
    #: (e.g. a direct `curl`) -- the caller then falls back to a
    #: `now_sim`-derived wall time, same posture as `correlation_id`.
    t_ptt_release_wall: float | None = None
    #: `command_matcher.MatchResult.partial`/`.continuations`,
    #: carried through. Additive: absent keys read as none.
    partial: Mapping[str, object] | None = None
    continuations: tuple[Mapping[str, object], ...] = ()
    #: `command_matcher.MatchResult.match_step`/
    #: `.alternatives`; absent on the wire when unset.
    match_step: str | None = None
    alternatives: tuple[Mapping[str, object], ...] = ()
    #: `command_matcher.MatchResult.pick_candidates`.
    pick_candidates: tuple[Mapping[str, object], ...] = ()
    #: The talk channel the clip came on (`[[WB-4]]`): `"ics"` (Petrovich)
    #: or `"radio"` (the wingmen). Matched against that channel's rules only.
    channel: str = "ics"
    radio_addressee: int | Literal["flight"] | None = None

    def to_dict(self) -> dict[str, Any]:
        row = self._base_dict()
        # Sent only when they carry something: an ordinary command's row is
        # unchanged on the wire.
        if self.partial is not None:
            row["partial"] = self.partial
        if self.continuations:
            row["continuations"] = list(self.continuations)
        if self.match_step is not None:
            row["match_step"] = self.match_step
        if self.alternatives:
            row["alternatives"] = list(self.alternatives)
        if self.pick_candidates:
            row["pick_candidates"] = list(self.pick_candidates)
        if self.radio_addressee is not None:
            row["radio_addressee"] = self.radio_addressee
        return row

    def _base_dict(self) -> dict[str, Any]:
        return {
            "transcript": self.transcript,
            "confidence": self.confidence,
            "token": self.token,
            "match_ratio": self.match_ratio,
            "verb_anchored": self.verb_anchored,
            "ambiguous": self.ambiguous,
            "t_wall": self.t_wall,
            "slots": self.slots,
            "correlation_id": self.correlation_id,
            "addressed": self.addressed,
            "t_ptt_release_wall": self.t_ptt_release_wall,
            "channel": self.channel,
        }


#: `BodyEventPusher.push_transcript`'s shape: the event's wire row, and what
#: to do if it cannot be delivered.
TranscriptPusher = Callable[[dict[str, Any], Callable[[], None]], None]


class TranscriptQueue:
    """Holds pending recognised transcripts -- `push`/`drain_all`, the same
    two-method shape as `F10CommandQueue` (see this module's own docstring
    for why a FIFO rather than a latest-value cache)."""

    def __init__(
        self,
        maxlen: int = _MAX_QUEUE_LEN,
        pusher: TranscriptPusher | None = None,
    ) -> None:
        self._queue: deque[TranscriptEvent] = deque(maxlen=maxlen)
        self._pusher = pusher

    def push(self, event: TranscriptEvent) -> None:
        """Deliver one newly-recognised transcript: through `pusher` when
        set, falling back to this queue if that fails; otherwise straight
        into the queue. If the queue is already at `maxlen`, the oldest
        pending event is silently dropped (deque's own overflow behavior)
        -- an accepted, at-most-once-class loss, only reachable at a
        pathological transcription rate."""
        if self._pusher is not None:
            self._pusher(event.to_dict(), lambda: self._queue.append(event))
            return
        self._queue.append(event)

    def drain_all(self) -> list[TranscriptEvent]:
        """Remove and return every currently-queued event, oldest first.
        Uses repeated `popleft()` rather than a snapshot-then-clear so a
        `push` racing this call is never silently dropped by a `clear()`
        that fires after the snapshot was taken -- each `popleft()` is
        itself atomic under the GIL (same reasoning as `F10CommandQueue.
        drain_all`)."""
        drained: list[TranscriptEvent] = []
        while True:
            try:
                drained.append(self._queue.popleft())
            except IndexError:
                return drained
