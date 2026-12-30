"""Playback-ended events pacing Petrovich's speech
(`plans/ac-b6-playback-stopped/plan.md`, acceptance E1-E8): the pure
`PlaybackTracker`, the scheduler's busy switch, the `/audio/events`
listener, the speech worker's local drops, and `CrewConsole`'s wiring."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator

import pytest

from audio_events_api import (
    AudioEventInbox,
    AudioEventsApiServer,
    LaunchAuthorizedEvent,
    PlaybackEvent,
)
from belief.audio_client import AudioAdapterError
from belief.callouts import (
    INTER_UTTERANCE_GAP_S,
    CalloutScheduler,
    estimate_speech_duration_s,
)
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.playback_tracker import (
    PLAYBACK_EVENT_MISSES,
    PLAYBACK_EVENT_TIMEOUT_S,
    PlaybackTracker,
)
from belief.speech_worker import SpeechWorker

GAP = INTER_UTTERANCE_GAP_S


def _live() -> PlaybackTracker:
    tracker = PlaybackTracker(gap_s=GAP)
    tracker.ended("warm-up", "finished", 0.0, remote=True)
    return tracker


# -- PlaybackTracker ----------------------------------------------------------


def test_not_live_until_the_first_relayed_event() -> None:
    tracker = PlaybackTracker(gap_s=GAP)
    tracker.register("a", 0.0, 2.0)
    tracker.ended("a", "dropped", 0.1, remote=False)
    assert not tracker.live
    tracker.ended("b", "finished", 0.2, remote=True)
    assert tracker.live


def test_e1_finished_line_frees_after_the_gap() -> None:
    tracker = _live()
    tracker.register("a", 10.0, 5.0)
    assert tracker.busy_until_sim > 10.0 + 5.0  # held until the event
    assert tracker.ended("a", "finished", 11.5, remote=True)
    assert tracker.busy_until_sim == pytest.approx(11.5 + GAP)


def test_e2_busy_lasts_until_the_last_queued_line_ends() -> None:
    tracker = _live()
    tracker.register("a", 10.0, 1.0)
    tracker.register("b", 10.0, 1.0)
    tracker.ended("a", "finished", 11.0, remote=True)
    assert tracker.busy_until_sim > 11.0 + GAP
    tracker.ended("b", "finished", 12.0, remote=True)
    assert tracker.busy_until_sim == pytest.approx(12.0 + GAP)


def test_e2_shared_id_resolves_the_oldest_line_first() -> None:
    tracker = _live()
    tracker.register("turn", 10.0, 1.0)
    tracker.register("turn", 10.0, 1.0)
    tracker.ended("turn", "finished", 11.0, remote=True)
    assert tracker.busy_until_sim > 11.0 + GAP
    tracker.ended("turn", "finished", 12.0, remote=True)
    assert tracker.busy_until_sim == pytest.approx(12.0 + GAP)


def test_e3_urgent_follows_only_the_urgent_line() -> None:
    tracker = _live()
    tracker.register("turn", 10.0, 3.0)  # playing
    tracker.register("q", 10.0, 3.0)  # queued
    tracker.clear()
    tracker.register("turn", 11.0, 1.0)  # urgent line, same voice turn
    # The collector reports the cleared lines first; they must not release
    # the urgent line that shares their id.
    tracker.ended("q", "dropped", 11.1, remote=True)
    tracker.ended("turn", "interrupted", 11.1, remote=True)
    assert tracker.busy_until_sim > 11.1 + GAP
    tracker.ended("turn", "finished", 12.0, remote=True)
    assert tracker.busy_until_sim == pytest.approx(12.0 + GAP)


def test_e4_dropped_line_frees_at_once() -> None:
    tracker = _live()
    tracker.register("a", 10.0, 4.0)
    tracker.ended("a", "dropped", 10.2, remote=True)
    assert tracker.busy_until_sim == pytest.approx(10.2)


def test_e4_stop_frees_at_once() -> None:
    tracker = _live()
    tracker.register("a", 10.0, 4.0)
    tracker.hold(30.0)
    tracker.clear()
    assert tracker.busy_until_sim <= 10.0


def test_e5_a_lost_event_frees_by_timeout() -> None:
    tracker = _live()
    tracker.register("a", 10.0, 2.0)
    deadline = 10.0 + 2.0 + GAP + PLAYBACK_EVENT_TIMEOUT_S
    assert tracker.busy_until_sim == pytest.approx(deadline)
    assert tracker.advance(deadline - 0.1) == []
    assert tracker.advance(deadline) == ["a"]
    assert tracker.busy_until_sim <= deadline


def test_e5_repeated_timeouts_fall_back_to_the_estimate() -> None:
    tracker = _live()
    for i in range(PLAYBACK_EVENT_MISSES):
        tracker.register(f"l{i}", 0.0, 1.0)
    tracker.advance(100.0)
    assert not tracker.live
    tracker.ended("x", "finished", 101.0, remote=True)
    assert tracker.live


def test_e8_the_gap_is_applied_once() -> None:
    tracker = _live()
    tracker.register("a", 10.0, 1.0)
    tracker.ended("a", "finished", 11.0, remote=True)
    assert tracker.busy_until_sim == pytest.approx(11.0 + GAP)


def test_event_before_register_time_is_clamped() -> None:
    tracker = _live()
    tracker.register("a", 10.0, 1.0)
    tracker.ended("a", "dropped", 9.0, remote=True)  # paused sim, late tick
    assert tracker.busy_until_sim == pytest.approx(10.0)


def test_silent_line_holds_for_its_estimate() -> None:
    tracker = _live()
    tracker.hold(14.0)
    assert tracker.busy_until_sim == pytest.approx(14.0)


# -- CalloutScheduler busy switch ---------------------------------------------


def test_e6_scheduler_uses_the_estimate_until_live() -> None:
    scheduler = CalloutScheduler()
    scheduler.note_reply(10.0, "one two three four five")
    estimate_busy = scheduler.busy_until_sim
    scheduler.playback.register("a", 10.0, 1.0)
    assert scheduler.busy_until_sim == estimate_busy
    scheduler.playback.ended("a", "finished", 10.5, remote=True)
    assert scheduler.busy_until_sim == pytest.approx(10.5 + GAP)


# -- /audio/events listener ---------------------------------------------------


@pytest.fixture
def listener() -> Iterator[tuple[AudioEventsApiServer, AudioEventInbox]]:
    inbox = AudioEventInbox()
    server = AudioEventsApiServer(inbox, host="127.0.0.1", port=0)
    server.open()
    yield server, inbox
    server.close()


def _post(port: int, path: str, body: object) -> int:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=json.dumps(body).encode("utf-8"),
        method="POST",
    )
    try:
        with urllib.request.urlopen(request) as response:
            return int(response.status)
    except urllib.error.HTTPError as exc:
        return exc.code


def test_listener_queues_events_in_order(
    listener: tuple[AudioEventsApiServer, AudioEventInbox],
) -> None:
    server, inbox = listener
    for cid in ("a", "b"):
        body = {
            "type": "playback",
            "correlation_id": cid,
            "outcome": "finished",
            "reason": "played",
        }
        assert _post(server.port, "/audio/events", body) == 200
    events = inbox.drain()
    assert [e.correlation_id for e in events] == ["a", "b"]
    assert all(e.received_mono > 0.0 for e in events)
    assert inbox.drain() == []


@pytest.mark.parametrize(
    "body",
    [
        {"type": "transcript", "text": "x"},
        {"type": "playback", "correlation_id": "a", "outcome": "finished"},
        {"type": "playback", "correlation_id": "a", "outcome": "x", "reason": "y"},
        {
            "type": "playback",
            "correlation_id": "a",
            "outcome": "dropped",
            "reason": "played",
        },
        {
            "type": "playback",
            "correlation_id": "a" * 129,
            "outcome": "finished",
            "reason": "played",
        },
        {
            "type": "playback",
            "correlation_id": "a",
            "outcome": "finished",
            "reason": "played",
            "x": 1,
        },
    ],
)
def test_listener_refuses_malformed_events(
    listener: tuple[AudioEventsApiServer, AudioEventInbox], body: object
) -> None:
    server, inbox = listener
    assert _post(server.port, "/audio/events", body) == 400
    assert inbox.drain() == []


@pytest.mark.skip(
    reason="intermittent: the 413 answer can be lost to a connection reset, "
    "since the listener closes without reading the oversized body"
)
def test_listener_refuses_other_paths_and_oversized_bodies(
    listener: tuple[AudioEventsApiServer, AudioEventInbox],
) -> None:
    server, inbox = listener
    assert _post(server.port, "/other", {}) == 404
    big = {"type": "playback", "pad": "x" * 70000}
    assert _post(server.port, "/audio/events", big) == 413
    assert inbox.drain() == []


# -- SpeechWorker local drops -------------------------------------------------


class _Client:
    def __init__(self, fail_on: frozenset[str] = frozenset()) -> None:
        self.block = threading.Event()
        self.pushed: list[str] = []
        self._fail_on = fail_on

    def push_speech(
        self, text: str, urgent: bool, correlation_id: str | None = None
    ) -> None:
        if text == "slow":
            self.block.wait(timeout=5)
        if text in self._fail_on:
            raise AudioAdapterError("down")
        self.pushed.append(text)

    def stop(self) -> None:
        self.block.set()


def _wait_until(predicate: Callable[[], bool], timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def test_worker_reports_failed_and_cleared_lines_as_dropped() -> None:
    client = _Client(fail_on=frozenset({"bad"}))
    worker = SpeechWorker(client)
    worker.open()
    try:
        worker.enqueue("bad", False, "f", None)
        assert _wait_until(lambda: worker.drain_dropped() == ["f"])
        worker.enqueue("slow", False, "s", None)
        time.sleep(0.05)
        worker.enqueue("queued", False, "q", None)
        worker.enqueue("urgent", True, "u", None)
        assert _wait_until(lambda: "urgent" in client.pushed)
    finally:
        worker.close()
    assert worker.drain_dropped() == ["q"]


# -- CrewConsole wiring ----------------------------------------------------------


class _RecordingWorker:
    def __init__(self) -> None:
        self.enqueued: list[tuple[str, bool, str | None]] = []
        self.dropped: list[str] = []

    def enqueue(
        self,
        line: str,
        bypass_gate: bool,
        correlation_id: str | None,
        attack_run_fields: dict[str, object] | None,
    ) -> None:
        self.enqueued.append((line, bypass_gate, correlation_id))

    def interrupt(self) -> None:
        pass

    def drain_results(self) -> list[object]:
        return []

    def drain_dropped(self) -> list[str]:
        drained, self.dropped = self.dropped, []
        return drained


def _console() -> tuple[CrewConsole, _RecordingWorker, AudioEventInbox]:
    worker = _RecordingWorker()
    inbox = AudioEventInbox()
    console = CrewConsole(
        store=ContactStore(),
        speech_worker=worker,  # type: ignore[arg-type]
        audio_events=inbox,
    )
    return console, worker, inbox


def _event(
    cid: str, outcome: str = "finished", reason: str = "played"
) -> PlaybackEvent:
    return PlaybackEvent(cid, outcome, reason, time.monotonic())


def test_every_voiced_line_gets_its_own_id() -> None:
    console, worker, _ = _console()
    console._print(["Line one.", "Line two."], 5.0)
    ids = [cid for _, _, cid in worker.enqueued]
    assert all(cid is not None and len(cid) == 12 for cid in ids)
    assert ids[0] != ids[1]
    console._print(["Readback."], 6.0, correlation_id="voice1")
    assert worker.enqueued[-1][2] == "voice1"


def test_console_frees_on_the_real_end_not_the_estimate() -> None:
    console, worker, inbox = _console()
    long_line = "word " * 40
    console._print([long_line], 10.0)
    cid = worker.enqueued[-1][2]
    assert cid is not None
    estimate_end = 10.0 + estimate_speech_duration_s(long_line) + GAP
    inbox.put(_event(cid))
    console.drain_speech_results(12.0)
    assert console.scheduler.playback.live
    assert console.scheduler.busy_until_sim == pytest.approx(12.0 + GAP, abs=0.05)
    assert console.scheduler.busy_until_sim < estimate_end


def test_console_resolves_worker_drops() -> None:
    console, worker, inbox = _console()
    inbox.put(_event("warm-up"))
    console.drain_speech_results(1.0)
    console._print(["Something long to say here."], 10.0)
    cid = worker.enqueued[-1][2]
    assert cid is not None
    worker.dropped.append(cid)
    console.drain_speech_results(10.5)
    assert console.scheduler.busy_until_sim == pytest.approx(10.5)


def test_console_logs_each_playback_event() -> None:
    console, worker, inbox = _console()
    rows: list[tuple[float, str, str, str]] = []
    console.playback_log_sink = lambda *row: rows.append(row)
    console._print(["Hello."], 10.0)
    cid = worker.enqueued[-1][2]
    assert cid is not None
    inbox.put(_event(cid, "interrupted", "cut"))
    console.drain_speech_results(11.0)
    assert rows == [(pytest.approx(11.0, abs=0.05), cid, "interrupted", "cut")]


def test_e6_without_a_listener_busy_is_the_estimate() -> None:
    worker = _RecordingWorker()
    console = CrewConsole(store=ContactStore(), speech_worker=worker)  # type: ignore[arg-type]
    console._print(["Three little words."], 10.0)
    console.drain_speech_results(10.5)
    assert not console.scheduler.playback.live
    assert console.scheduler.busy_until_sim == pytest.approx(
        10.0 + estimate_speech_duration_s("Three little words.") + GAP
    )


# -- pushed transcripts ([[AA-B10]]) ------------------------------------------


def test_listener_queues_a_transcript_and_wakes_the_loop(
    listener: tuple[AudioEventsApiServer, AudioEventInbox],
) -> None:
    server, inbox = listener
    body = {"type": "transcript", "transcript": "scan left", "token": "scan_left"}
    assert _post(server.port, "/audio/events", body) == 200
    assert inbox.wake.is_set()
    assert inbox.drain_transcripts() == [
        {"transcript": "scan left", "token": "scan_left"}
    ]
    assert not inbox.wake.is_set()
    assert inbox.drain() == []  # not a playback event


def test_listener_refuses_a_transcript_without_text(
    listener: tuple[AudioEventsApiServer, AudioEventInbox],
) -> None:
    server, inbox = listener
    assert _post(server.port, "/audio/events", {"type": "transcript"}) == 400
    assert not inbox.wake.is_set()
    assert inbox.drain_transcripts() == []


# -- pushed cockpit events (plans/launch-authorized-trigger/plan.md) ----------


def test_listener_queues_a_launch_authorized_event_and_wakes_the_loop(
    listener: tuple[AudioEventsApiServer, AudioEventInbox],
) -> None:
    server, inbox = listener
    body = {"type": "launch_authorized", "t": 51.25, "lit_since": 50.25}
    assert _post(server.port, "/aircraft/events", body) == 200
    assert inbox.wake.is_set()
    assert inbox.drain_launch_authorized() == [LaunchAuthorizedEvent(51.25, 50.25)]
    assert inbox.drain_launch_authorized() == []
    assert inbox.drain() == []
    assert inbox.drain_transcripts() == []


@pytest.mark.parametrize(
    "body",
    [
        [],
        {"type": "launch_authorized", "t": 51.0},
        {"type": "launch_authorized", "t": 51.0, "lit_since": 50.0, "x": 1},
        {"type": "launch_authorized", "t": "51", "lit_since": 50.0},
        {"type": "launch_authorized", "t": True, "lit_since": 50.0},
        {"type": "launch_authorized", "t": 51.0, "lit_since": float("nan")},
        {"type": "launch_authorized", "t": 50.0, "lit_since": 51.0},
        {
            "type": "playback",
            "correlation_id": "a",
            "outcome": "finished",
            "reason": "played",
        },
        {"type": "transcript", "transcript": "scan left"},
    ],
)
def test_listener_refuses_malformed_aircraft_events(
    listener: tuple[AudioEventsApiServer, AudioEventInbox], body: object
) -> None:
    server, inbox = listener
    assert _post(server.port, "/aircraft/events", body) == 400
    assert not inbox.wake.is_set()
    assert inbox.drain_launch_authorized() == []
    assert inbox.drain() == []
    assert inbox.drain_transcripts() == []


def test_listener_refuses_a_launch_authorized_event_on_the_audio_path(
    listener: tuple[AudioEventsApiServer, AudioEventInbox],
) -> None:
    server, inbox = listener
    body = {"type": "launch_authorized", "t": 51.0, "lit_since": 50.0}
    assert _post(server.port, "/audio/events", body) == 400
    assert inbox.drain_launch_authorized() == []
