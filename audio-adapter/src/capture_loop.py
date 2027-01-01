"""The press-to-talk loop: edges in, clips out.

`plans/inbound-speech/plan.md`. Everything this module does is
edge detection and sequencing, which is exactly why it is its own class
rather than a `while True` in the entrypoint: the sequencing is where the
bugs are (a clip started twice, a release that never stops the recorder,
a tail that swallows the next press), and none of it needs a microphone,
a joystick or a network to test.

The collaborators are all injected and all have fakes in the tests: a
`PTTSource`, a recorder, a `ClipGate`, and something that ships the WAV.
The loop itself never imports sox, winmm or `urllib`.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from audio_capture import DEFAULT_MAX_CLIP_S, DEFAULT_TAIL_S, Clip, ClipGate
from ptt_source import PTTSource


class Recorder(Protocol):
    """What the loop needs from a recorder. `SoxRecorder` satisfies it."""

    def start(self) -> None: ...

    def stop(self) -> Clip: ...

    def abort(self) -> None: ...


class ClipSink(Protocol):
    """Where an accepted clip goes. `TranscribeClient.transcribe` fits.

    Also carries (`plans/voice-latency-instrumentation/plan.md`) the
    correlation id minted for this clip and the PTT-release
    wall-clock stamp, so the whole round trip can be joined back to one
    utterance across every process it crosses."""

    def __call__(
        self,
        wav: bytes,
        correlation_id: str,
        t_ptt_release_wall: float,
        channel: str = "ics",
    ) -> None: ...


@dataclass(frozen=True)
class CaptureEvent:
    """One thing that happened, for the entrypoint to print.

    The loop reports rather than prints, so the tests can assert on what
    happened without capturing stdout, and so a future caller (a GUI, a
    log file) is not forced through a console.

    `correlation_id`/`t_ptt_release_wall`/`post_duration_s`/`clip_duration_s`
    (`plans/voice-latency-instrumentation/plan.md`) are set for
    every event this loop produces on a PTT release (`sent`/`dropped`/
    `error` alike -- the id is minted before the gate even runs, so a
    dropped or failed clip is just as traceable as a sent one);
    `post_duration_s` is only ever set for `sent` (the only outcome that
    actually calls `sink`). `None` for `press`, which has no clip yet.
    `audio_adapter.capture`'s entrypoint is what turns these into a
    `--latency-log` row -- this class only carries the numbers, it does
    not write anywhere.
    """

    kind: str  # "press" | "sent" | "dropped" | "error"
    detail: str = ""
    correlation_id: str | None = None
    t_ptt_release_wall: float | None = None
    post_duration_s: float | None = None
    clip_duration_s: float | None = None


class CaptureLoop:
    """Turns PTT edges into posted clips.

    **The tail is the one piece of real timing knowledge here.** Recording
    continues briefly past the release because a speaker lets go as the
    final syllable ends, not after it -- and the final word is usually the
    one carrying the meaning ("scan EAST"). Its cost is that a very fast
    second press lands inside the previous clip's tail; at 0.4 s that is
    not a gesture anyone makes deliberately, and the alternative -- losing
    the last word of every command -- is far worse.

    **A failure to send is reported, never raised.** A clip that cannot
    reach the adapter must not take the capture process down with it: the
    player is flying, and the recovery for one lost command is to say it
    again, not to alt-tab and restart a process.
    """

    def __init__(
        self,
        ptt: PTTSource,
        recorder: Recorder,
        gate: ClipGate,
        sink: ClipSink,
        tail_s: float = DEFAULT_TAIL_S,
        sleep: Callable[[float], None] = time.sleep,
        channel_of: Callable[[], str] | None = None,
        discard_if: Callable[[], bool] | None = None,
        max_hold_s: float = DEFAULT_MAX_CLIP_S + 3.0,
        monotonic: Callable[[], float] = time.monotonic,
        release_is_current: Callable[[], bool] | None = None,
    ) -> None:
        self._ptt = ptt
        self._recorder = recorder
        self._gate = gate
        self._sink = sink
        self._tail_s = tail_s
        self._sleep = sleep
        # Asked once, at release: which talk channel was this press on?
        # Only `DcsPTT` supplies it (`take_channel`): its trigger has an
        # intercom stop (Petrovich) and a radio stop (the wingmen). It is a
        # separate hook rather than part of `PTTSource` because the joystick
        # and keyboard sources have one channel, the intercom, and widening
        # the protocol for one implementation would make both carry a method
        # that always answers "ics".
        self._channel_of = channel_of
        self._discard_if = discard_if
        self._release_is_current = release_is_current
        # The guard for a release that never arrives (user).
        # sox stops itself at `max_clip_s` via its own `trim`, so the audio
        # device is never held open forever -- but this loop would still
        # believe it was recording, and would then post whatever sox left
        # behind as if the player had finished speaking. A wedged PTT feed,
        # a DCS crash mid-press, or a trigger that sticks all produce
        # exactly that. The ceiling sits above `max_clip_s` deliberately:
        # the ordinary end of a long press is sox's own limit, and this
        # only fires when the *release* is what went missing.
        self._max_hold_s = max_hold_s
        self._monotonic = monotonic
        self._started_at: float | None = None
        self._recording = False

    @property
    def recording(self) -> bool:
        return self._recording

    def tick(self) -> list[CaptureEvent]:
        """Poll the PTT once and act on any edge. Never raises for an
        ordinary failure -- capture failures and send failures both come
        back as `error` events, so one bad clip costs one command."""
        events: list[CaptureEvent] = []
        down = self._ptt.is_down()
        if self._discard_if is not None and self._discard_if():
            if self._recording:
                self.shutdown()
                return [
                    CaptureEvent("dropped", "talk control changed during recording")
                ]
            return []

        if down and not self._recording:
            try:
                self._recorder.start()
            except Exception as exc:  # noqa: BLE001 -- see class docstring
                return [CaptureEvent("error", f"could not start recording: {exc}")]
            self._recording = True
            self._started_at = self._monotonic()
            return [CaptureEvent("press", "recording")]

        if down and self._recording and self._started_at is not None:
            held = self._monotonic() - self._started_at
            if held >= self._max_hold_s:
                self._recording = False
                self._started_at = None
                self._recorder.abort()
                return [
                    CaptureEvent(
                        "error",
                        f"held {held:.0f}s with no release -- clip discarded, "
                        "talk control may be stuck",
                    )
                ]
            return []

        if not down and self._recording:
            # Minted here, before the tail sleep and before the gate even
            # runs -- so a clip the gate drops or that fails to send is just as
            # traceable in `--latency-log` as one that reaches the adapter.
            correlation_id = uuid.uuid4().hex[:12]
            t_ptt_release_wall = time.time()
            # The tail runs before the stop, inside the loop's own tick,
            # so nothing else can start a new clip during it.
            self._sleep(self._tail_s)
            self._recording = False
            self._started_at = None
            try:
                clip = self._recorder.stop()
            except Exception as exc:  # noqa: BLE001 -- see class docstring
                return [
                    CaptureEvent(
                        "error",
                        f"capture failed: {exc}",
                        correlation_id=correlation_id,
                        t_ptt_release_wall=t_ptt_release_wall,
                    )
                ]
            channel = self._channel_of() if self._channel_of is not None else "ics"
            verdict = self._gate.assess(clip)
            if not verdict.accepted:
                return [
                    CaptureEvent(
                        "dropped",
                        verdict.reason or "rejected",
                        correlation_id=correlation_id,
                        t_ptt_release_wall=t_ptt_release_wall,
                    )
                ]
            if self._release_is_current is not None and not self._release_is_current():
                return [
                    CaptureEvent(
                        "dropped",
                        "talk control changed during recording",
                        correlation_id=correlation_id,
                        t_ptt_release_wall=t_ptt_release_wall,
                    )
                ]
            post_start = self._monotonic()
            try:
                self._sink(clip.wav, correlation_id, t_ptt_release_wall, channel)
            except Exception as exc:  # noqa: BLE001 -- see class docstring
                return [
                    CaptureEvent(
                        "error",
                        f"send failed: {exc}",
                        correlation_id=correlation_id,
                        t_ptt_release_wall=t_ptt_release_wall,
                        post_duration_s=self._monotonic() - post_start,
                        clip_duration_s=clip.duration_s,
                    )
                ]
            events.append(
                CaptureEvent(
                    "sent",
                    f"{clip.duration_s:.2f}s, peak {clip.peak:.2f}"
                    + (f", +{clip.gain_db:.0f} dB" if clip.gain_db > 0.0 else "")
                    + (", radio" if channel == "radio" else ""),
                    correlation_id=correlation_id,
                    t_ptt_release_wall=t_ptt_release_wall,
                    post_duration_s=self._monotonic() - post_start,
                    clip_duration_s=clip.duration_s,
                )
            )

        return events

    def shutdown(self) -> None:
        """Stop any in-flight recording and discard it. Called on exit --
        a clip the player never finished is not a command."""
        if not self._recording:
            return
        self._recording = False
        self._started_at = None
        try:
            self._recorder.stop()
        except Exception:  # noqa: BLE001 -- nothing useful to do while exiting
            return
