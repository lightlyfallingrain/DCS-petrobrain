"""The press-to-talk loop's edge handling, with every collaborator faked.

No microphone, no joystick, no network. That is the point of
`CaptureLoop` being its own class: the sequencing bugs it can have --
starting a clip twice, a release that never stops the recorder, a failure
that takes the process down -- are all reproducible here in milliseconds.
"""

from __future__ import annotations

import pytest

from audio_capture import Clip, ClipGate
from capture_loop import CaptureLoop


class FakePTT:
    """A scripted PTT: `down` is set by the test between ticks."""

    def __init__(self) -> None:
        self.down = False

    def is_down(self) -> bool:
        return self.down


class FakeRecorder:
    def __init__(self, clip: Clip | None = None) -> None:
        self.clip = clip or Clip(wav=b"RIFFfake", duration_s=1.2, peak=0.4)
        self.starts = 0
        self.stops = 0
        self.start_error: Exception | None = None
        self.stop_error: Exception | None = None

    def start(self) -> None:
        if self.start_error is not None:
            raise self.start_error
        self.starts += 1

    def stop(self) -> Clip:
        self.stops += 1
        if self.stop_error is not None:
            raise self.stop_error
        return self.clip

    def abort(self) -> None:
        self.stops += 1


class FakeSink:
    def __init__(self) -> None:
        self.sent: list[bytes] = []
        #: `(correlation_id, t_ptt_release_wall)` for every call -- a
        #: separate list rather than widening `sent`'s own tuples, so every
        #: existing assertion on `sent == [...]` (bytes only) keeps working
        #: unchanged.
        self.correlation_ids: list[tuple[str, float]] = []
        self.channels: list[str] = []
        self.error: Exception | None = None

    def __call__(
        self,
        wav: bytes,
        correlation_id: str,
        t_ptt_release_wall: float,
        channel: str = "ics",
    ) -> None:
        if self.error is not None:
            raise self.error
        self.sent.append(wav)
        self.correlation_ids.append((correlation_id, t_ptt_release_wall))
        self.channels.append(channel)


def build(
    recorder: FakeRecorder | None = None,
    sink: FakeSink | None = None,
    gate: ClipGate | None = None,
) -> tuple[CaptureLoop, FakePTT, FakeRecorder, FakeSink, list[float]]:
    ptt = FakePTT()
    rec = recorder or FakeRecorder()
    snk = sink or FakeSink()
    slept: list[float] = []
    loop = CaptureLoop(
        ptt=ptt,
        recorder=rec,
        gate=gate or ClipGate(),
        sink=snk,
        tail_s=0.4,
        sleep=slept.append,
    )
    return loop, ptt, rec, snk, slept


def test_press_starts_recording_once_and_release_sends() -> None:
    loop, ptt, rec, sink, _ = build()

    ptt.down = True
    assert [event.kind for event in loop.tick()] == ["press"]
    assert loop.recording

    # Held across several polls: exactly one start, nothing sent yet.
    assert loop.tick() == []
    assert loop.tick() == []
    assert rec.starts == 1
    assert sink.sent == []

    ptt.down = False
    events = loop.tick()
    assert [event.kind for event in events] == ["sent"]
    assert sink.sent == [b"RIFFfake"]
    assert not loop.recording


def test_idle_polls_do_nothing() -> None:
    loop, _, rec, sink, _ = build()
    for _ in range(5):
        assert loop.tick() == []
    assert rec.starts == 0
    assert sink.sent == []


def test_tail_is_slept_before_stopping() -> None:
    """The tail exists to keep the last syllable -- so it must happen
    before the recorder is stopped, not after."""
    loop, ptt, _, _, slept = build()
    ptt.down = True
    loop.tick()
    ptt.down = False
    loop.tick()
    assert slept == [0.4]


def test_short_clip_is_dropped_with_a_reason() -> None:
    recorder = FakeRecorder(Clip(wav=b"x", duration_s=0.1, peak=0.5))
    loop, ptt, _, sink, _ = build(recorder=recorder)
    ptt.down = True
    loop.tick()
    ptt.down = False
    events = loop.tick()
    assert [event.kind for event in events] == ["dropped"]
    assert "too short" in events[0].detail
    assert sink.sent == []


def test_quiet_clip_is_dropped_and_names_the_input_device() -> None:
    """A silent clip is a wrong-microphone symptom, and saying so is the
    whole reason the gate returns a reason rather than a bool -- it would
    otherwise be diagnosed as a recognition failure."""
    recorder = FakeRecorder(Clip(wav=b"x", duration_s=2.0, peak=0.001))
    loop, ptt, _, sink, _ = build(recorder=recorder)
    ptt.down = True
    loop.tick()
    ptt.down = False
    events = loop.tick()
    assert [event.kind for event in events] == ["dropped"]
    assert "too quiet" in events[0].detail
    assert "input device" in events[0].detail
    assert sink.sent == []


def test_send_failure_is_reported_not_raised() -> None:
    sink = FakeSink()
    sink.error = RuntimeError("adapter unreachable")
    loop, ptt, _, _, _ = build(sink=sink)
    ptt.down = True
    loop.tick()
    ptt.down = False
    events = loop.tick()
    assert [event.kind for event in events] == ["error"]
    assert "adapter unreachable" in events[0].detail
    # And the loop is still usable afterwards: one lost command must not
    # cost the process.
    assert not loop.recording
    ptt.down = True
    assert [event.kind for event in loop.tick()] == ["press"]


def test_capture_failure_is_reported_and_clears_recording_state() -> None:
    recorder = FakeRecorder()
    recorder.stop_error = RuntimeError("sox produced nothing")
    loop, ptt, _, _, _ = build(recorder=recorder)
    ptt.down = True
    loop.tick()
    ptt.down = False
    events = loop.tick()
    assert [event.kind for event in events] == ["error"]
    assert not loop.recording


def test_start_failure_leaves_the_loop_idle() -> None:
    recorder = FakeRecorder()
    recorder.start_error = RuntimeError("no such device")
    loop, ptt, _, _, _ = build(recorder=recorder)
    ptt.down = True
    events = loop.tick()
    assert [event.kind for event in events] == ["error"]
    assert not loop.recording
    # Still down on the next poll: it retries rather than latching off.
    assert [event.kind for event in loop.tick()] == ["error"]


def test_shutdown_stops_an_in_flight_recording() -> None:
    loop, ptt, rec, sink, _ = build()
    ptt.down = True
    loop.tick()
    loop.shutdown()
    assert rec.stops == 1
    assert sink.sent == []
    assert not loop.recording


def test_shutdown_is_a_no_op_when_idle() -> None:
    loop, _, rec, _, _ = build()
    loop.shutdown()
    assert rec.stops == 0


def test_shutdown_swallows_a_recorder_failure() -> None:
    recorder = FakeRecorder()
    recorder.stop_error = RuntimeError("already gone")
    loop, ptt, _, _, _ = build(recorder=recorder)
    ptt.down = True
    loop.tick()
    loop.shutdown()  # must not raise on the way out


def test_ptt_failure_propagates() -> None:
    """A PTT that cannot be read at all is not an ordinary bad clip --
    the talk control is gone, and silently polling a dead device would
    look identical to nobody speaking."""

    class DeadPTT:
        def is_down(self) -> bool:
            raise RuntimeError("unplugged")

    loop = CaptureLoop(
        ptt=DeadPTT(),
        recorder=FakeRecorder(),
        gate=ClipGate(),
        sink=FakeSink(),
    )
    with pytest.raises(RuntimeError, match="unplugged"):
        loop.tick()


class _Channel:
    """A `channel_of` hook the test drives directly."""

    def __init__(self, value: str = "ics") -> None:
        self.value = value
        self.calls = 0

    def __call__(self) -> str:
        self.calls += 1
        return self.value


def test_a_radio_press_is_sent_on_the_radio_channel() -> None:
    """WB-4: a press that reached the radio stop is a transmission to the
    wingmen -- sent, tagged radio, not dropped."""
    sink = FakeSink()
    loop, ptt, _, _, _ = build(sink=sink)
    loop._channel_of = _Channel("radio")

    ptt.down = True
    loop.tick()
    ptt.down = False
    events = loop.tick()

    assert [event.kind for event in events] == ["sent"]
    assert events[0].detail.endswith(", radio")
    assert sink.sent == [b"RIFFfake"]
    assert sink.channels == ["radio"]


def test_the_channel_hook_is_asked_once_per_release() -> None:
    """It consumes a latch on the `DcsPTT` side, so asking twice would
    throw one away."""
    loop, ptt, _, _, _ = build()
    channel = _Channel()
    loop._channel_of = channel

    ptt.down = True
    loop.tick()
    loop.tick()  # still held: nothing to ask about yet
    assert channel.calls == 0

    ptt.down = False
    loop.tick()
    assert channel.calls == 1


def test_the_channel_is_asked_even_when_the_gate_drops_the_clip() -> None:
    """Otherwise a dropped radio clip would leave the latch set and tag the
    next intercom press as radio."""
    loop, ptt, _, sink, _ = build(gate=ClipGate(min_duration_s=5.0))
    channel = _Channel("radio")
    loop._channel_of = channel

    ptt.down = True
    loop.tick()
    ptt.down = False
    assert [event.kind for event in loop.tick()] == ["dropped"]
    assert channel.calls == 1
    assert sink.sent == []


def test_no_hook_means_the_intercom() -> None:
    """The joystick and keyboard sources have one channel, the intercom."""
    loop, ptt, _, sink, _ = build()
    ptt.down = True
    loop.tick()
    ptt.down = False
    assert [event.kind for event in loop.tick()] == ["sent"]
    assert sink.sent == [b"RIFFfake"]
    assert sink.channels == ["ics"]


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _build_with_clock(
    max_hold_s: float,
) -> tuple[CaptureLoop, FakePTT, FakeRecorder, FakeSink, _Clock]:
    ptt = FakePTT()
    recorder = FakeRecorder()
    sink = FakeSink()
    clock = _Clock()
    loop = CaptureLoop(
        ptt=ptt,
        recorder=recorder,
        gate=ClipGate(),
        sink=sink,
        tail_s=0.4,
        sleep=lambda _s: None,
        max_hold_s=max_hold_s,
        monotonic=clock,
    )
    return loop, ptt, recorder, sink, clock


def test_a_release_that_never_arrives_is_abandoned() -> None:
    """User requirement, 2026-09-23: the device must not be left open when
    the stop signal never fires -- a DCS crash mid-press, a wedged feed, a
    trigger that sticks. sox stops itself at its own clip limit, so the
    audio device is safe either way; what this prevents is the loop
    believing it is still recording and then posting whatever sox left
    behind as if the player had finished speaking."""
    loop, ptt, recorder, sink, clock = _build_with_clock(max_hold_s=15.0)

    ptt.down = True
    assert [event.kind for event in loop.tick()] == ["press"]

    clock.now = 14.0
    assert loop.tick() == []  # still inside the ceiling
    assert loop.recording

    clock.now = 15.0
    events = loop.tick()

    assert [event.kind for event in events] == ["error"]
    assert "no release" in events[0].detail
    assert not loop.recording
    assert recorder.stops == 1  # aborted, not left running
    assert sink.sent == []


def test_the_abandoned_clip_is_never_posted() -> None:
    """It is discarded rather than sent: nobody said anything that ended."""
    loop, ptt, _, sink, clock = _build_with_clock(max_hold_s=5.0)
    ptt.down = True
    loop.tick()
    clock.now = 99.0
    loop.tick()
    assert sink.sent == []


def test_the_loop_recovers_after_abandoning_one() -> None:
    """A stuck trigger that later releases and is pressed again must work
    normally -- the ceiling ends one clip, not the session."""
    loop, ptt, _, sink, clock = _build_with_clock(max_hold_s=5.0)
    ptt.down = True
    loop.tick()
    clock.now = 5.0
    loop.tick()

    ptt.down = False
    assert loop.tick() == []  # nothing in flight to release

    ptt.down = True
    assert [event.kind for event in loop.tick()] == ["press"]
    ptt.down = False
    assert [event.kind for event in loop.tick()] == ["sent"]
    assert sink.sent == [b"RIFFfake"]


def test_an_ordinary_long_press_is_not_abandoned() -> None:
    """The ceiling sits above the recorder's own clip limit on purpose: a
    genuinely long utterance ends at sox's limit, and only a missing
    *release* should trip this."""
    loop, ptt, _, _sink, clock = _build_with_clock(max_hold_s=15.0)
    ptt.down = True
    loop.tick()
    clock.now = 11.0
    assert loop.tick() == []
    ptt.down = False
    assert [event.kind for event in loop.tick()] == ["sent"]


def test_sent_event_carries_correlation_id_and_durations() -> None:
    """`plans/voice-latency-instrumentation/plan.md` Stage 1 -- a sent clip
    is traceable: a correlation id, the PTT-release wall stamp, the clip's
    own recorded duration, and the post-to-adapter call's own monotonic
    duration."""
    loop, ptt, _, sink, _ = build()
    ptt.down = True
    loop.tick()
    ptt.down = False
    events = loop.tick()
    assert [event.kind for event in events] == ["sent"]
    event = events[0]
    assert event.correlation_id is not None
    assert len(event.correlation_id) > 0
    assert event.t_ptt_release_wall is not None
    assert event.clip_duration_s == pytest.approx(1.2)
    assert event.post_duration_s is not None
    assert event.post_duration_s >= 0.0
    # The sink itself received the same id/stamp this event carries.
    assert len(sink.correlation_ids) == 1
    sent_id, sent_wall = sink.correlation_ids[0]
    assert sent_id == event.correlation_id
    assert sent_wall == event.t_ptt_release_wall


def test_dropped_and_error_events_still_carry_a_correlation_id() -> None:
    """Minted before the gate even runs -- a clip the gate drops is just as
    traceable in `--latency-log` as one that reaches the adapter."""
    recorder = FakeRecorder(Clip(wav=b"x", duration_s=0.1, peak=0.5))
    loop, ptt, _, _, _ = build(recorder=recorder)
    ptt.down = True
    loop.tick()
    ptt.down = False
    events = loop.tick()
    assert [event.kind for event in events] == ["dropped"]
    assert events[0].correlation_id is not None
    assert events[0].t_ptt_release_wall is not None
    assert events[0].post_duration_s is None


def test_each_release_mints_a_distinct_correlation_id() -> None:
    loop, ptt, _, sink, _ = build()
    ptt.down = True
    loop.tick()
    ptt.down = False
    loop.tick()
    ptt.down = True
    loop.tick()
    ptt.down = False
    loop.tick()
    ids = [cid for cid, _wall in sink.correlation_ids]
    assert len(ids) == 2
    assert ids[0] != ids[1]
