"""`DcsPTT` -- the aircraft's own intercom trigger as a talk control.

Against a real loopback `http.server`, matching this subproject's posture
for anything that is fundamentally a wire contract. The two behaviours
worth the most attention are the two that came from measurement rather
than design: a full press *transits* the intercom stop for 19-32 ms on its
way to the radio stop, so the stop must be debounced; and a slow full press
dwells past the debounce, so reaching the radio stop latches the radio
channel for the whole press (WB-4). Both are in
`aircraft-layer/research/2026-09-19-ptt-gate-feasibility.md`'s third
addendum.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from ptt_source import INTERCOM_DEBOUNCE_S, DcsPTT, PTTError


class _State:
    """The payload the fake collector currently serves."""

    def __init__(self) -> None:
        self.payload: object = None
        self.status = 200
        self.reads = 0


def _make_handler(state: _State) -> type[BaseHTTPRequestHandler]:
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path != "/ptt/state":
                self.send_response(404)
                self.end_headers()
                return
            state.reads += 1
            body = json.dumps(state.payload).encode("utf-8")
            self.send_response(state.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass

    return _Handler


@pytest.fixture
def collector() -> Iterator[tuple[str, _State]]:
    state = _State()
    httpd = HTTPServer(("127.0.0.1", 0), _make_handler(state))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}", state
    finally:
        httpd.shutdown()
        thread.join(timeout=5)
        httpd.server_close()


class _Clock:
    """A hand-advanced monotonic clock, so debounce timing is exact rather
    than slept through."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _released() -> dict[str, object]:
    return {"t": 1.0, "raw": 0.0, "intercom": False, "radio": False}


def _intercom() -> dict[str, object]:
    return {"t": 1.0, "raw": 0.5, "intercom": True, "radio": False}


def _radio() -> dict[str, object]:
    return {"t": 1.0, "raw": 1.0, "intercom": False, "radio": True}


def test_untouched_trigger_reads_as_not_pressed(
    collector: tuple[str, _State],
) -> None:
    """`null` is the ordinary startup state -- Export.lua sends a line only
    on change, so a trigger nobody has touched produces nothing. It must
    not look like a failure."""
    url, state = collector
    state.payload = None
    assert DcsPTT(url).is_down() is False


def test_released_trigger_is_not_down(collector: tuple[str, _State]) -> None:
    url, state = collector
    state.payload = _released()
    assert DcsPTT(url).is_down() is False


def test_intercom_stop_is_down_only_after_the_debounce(
    collector: tuple[str, _State],
) -> None:
    url, state = collector
    clock = _Clock()
    ptt = DcsPTT(url, monotonic=clock)
    state.payload = _intercom()

    assert ptt.is_down() is False  # first sight of it: not yet settled
    clock.now += INTERCOM_DEBOUNCE_S / 2
    assert ptt.is_down() is False
    clock.now += INTERCOM_DEBOUNCE_S
    assert ptt.is_down() is True


def test_a_transit_through_the_intercom_stop_never_reads_as_down(
    collector: tuple[str, _State],
) -> None:
    """The measured failure this debounce exists for: a full press passes
    through 0.5 for 19-32 ms. Without the debounce every radio call would
    open an intercom capture first."""
    url, state = collector
    clock = _Clock()
    ptt = DcsPTT(url, monotonic=clock)

    state.payload = _intercom()
    assert ptt.is_down() is False
    clock.now += 0.032  # the worst transit actually observed
    state.payload = _radio()
    assert ptt.is_down() is True  # the radio stop records at once (WB-4)
    clock.now += 1.0
    state.payload = _released()
    assert ptt.is_down() is False
    assert ptt.take_channel() == "radio"


def test_the_debounce_restarts_after_a_release(
    collector: tuple[str, _State],
) -> None:
    """Otherwise a brief touch would leave the timer running and the *next*
    transit would be admitted instantly."""
    url, state = collector
    clock = _Clock()
    ptt = DcsPTT(url, monotonic=clock)

    state.payload = _intercom()
    ptt.is_down()
    state.payload = _released()
    assert ptt.is_down() is False

    clock.now += 10.0
    state.payload = _intercom()
    assert ptt.is_down() is False  # timer restarted, not carried over


def test_radio_latches_the_radio_channel_and_the_latch_is_consumed_once(
    collector: tuple[str, _State],
) -> None:
    """A press that reaches the radio stop is a radio transmission (WB-4);
    the capture loop reads the channel once, at release."""
    url, state = collector
    ptt = DcsPTT(url)

    state.payload = _radio()
    assert ptt.is_down() is True

    assert ptt.take_channel() == "radio"
    assert ptt.take_channel() == "ics"  # consumed by reading


def test_a_slow_press_that_began_on_the_intercom_is_still_radio(
    collector: tuple[str, _State],
) -> None:
    """Dwelling past the debounce starts the clip as intercom; reaching the
    radio stop afterwards makes the whole press a radio call."""
    url, state = collector
    clock = _Clock()
    ptt = DcsPTT(url, monotonic=clock)
    state.payload = _intercom()
    ptt.is_down()
    clock.now += 0.5
    assert ptt.is_down() is True
    state.payload = _radio()
    assert ptt.is_down() is True
    state.payload = _released()
    assert ptt.is_down() is False

    assert ptt.take_channel() == "radio"


def test_an_ordinary_intercom_press_is_the_intercom_channel(
    collector: tuple[str, _State],
) -> None:
    url, state = collector
    clock = _Clock()
    ptt = DcsPTT(url, monotonic=clock)
    state.payload = _intercom()
    ptt.is_down()
    clock.now += 1.0
    assert ptt.is_down() is True
    state.payload = _released()
    ptt.is_down()

    assert ptt.take_channel() == "ics"


def test_an_unreachable_collector_raises_rather_than_reading_released() -> None:
    """A dead collector and a released trigger must not look the same --
    silently reporting "not pressed" forever is a talk control that never
    fires and never explains itself."""
    ptt = DcsPTT("http://127.0.0.1:1", timeout_s=0.5)
    with pytest.raises(PTTError):
        ptt.is_down()


def _gazelle(capture_id: str, channel: str | None = None) -> dict[str, object]:
    return {
        "capture_id": capture_id,
        "intercom": channel == "ics",
        "radio": channel == "radio",
    }


@pytest.mark.parametrize(
    "interruption",
    [None, _gazelle("new"), _gazelle("new", "radio"), _gazelle("old", "radio")],
    ids=["no-seat", "focus-loss", "new-seat-already-held", "switch-between-polls"],
)
def test_gazelle_interruption_discards_whole_clip_and_next_call_routes(
    collector: tuple[str, _State], interruption: dict[str, object] | None
) -> None:
    from test_capture_loop import FakeRecorder, FakeSink

    from audio_capture import ClipGate
    from capture_loop import CaptureLoop

    url, state = collector
    ptt = DcsPTT(url)
    recorder, sink = FakeRecorder(), FakeSink()
    tails: list[float] = []
    loop = CaptureLoop(
        ptt=ptt,
        recorder=recorder,
        gate=ClipGate(),
        sink=sink,
        sleep=tails.append,
        channel_of=ptt.take_channel,
        discard_if=ptt.take_interruption,
        release_is_current=ptt.release_is_current,
    )
    state.payload = _gazelle("old", "ics")
    assert loop.tick()[0].kind == "press"
    state.payload = interruption
    assert loop.tick()[0].kind == "dropped"
    assert recorder.stops == 1 and not loop.recording and not tails and not sink.sent
    assert loop.tick() == []

    state.payload = _gazelle("new")
    assert loop.tick() == []
    state.payload = _gazelle("new", "radio")
    assert loop.tick()[0].kind == "press"
    state.payload = _gazelle("new")
    assert loop.tick()[0].kind == "sent"
    assert sink.channels == ["radio"]


@pytest.mark.parametrize(
    ("pressed", "released", "during_tail", "expected", "reads"),
    [
        (_gazelle("old", "radio"), _gazelle("old"), None, None, 2),
        (_gazelle("old", "radio"), _gazelle("old"), _gazelle("new"), None, 2),
        (_gazelle("old", "ics"), _gazelle("old"), _gazelle("new", "radio"), None, 2),
        (_gazelle("old", "radio"), _gazelle("old"), _gazelle("old"), "radio", 2),
        (_radio(), _released(), _intercom(), "radio", 1),
    ],
    ids=["seat-loss", "continuity-change", "next-press", "latched-channel", "legacy"],
)
def test_release_tail_rechecks_gazelle_continuity_without_repolling_legacy(
    collector: tuple[str, _State],
    pressed: dict[str, object],
    released: dict[str, object],
    during_tail: dict[str, object] | None,
    expected: str | None,
    reads: int,
) -> None:
    from test_capture_loop import FakeRecorder, FakeSink

    from audio_capture import ClipGate
    from capture_loop import CaptureLoop

    url, state = collector
    recorder, sink = FakeRecorder(), FakeSink()
    ptt = DcsPTT(url)

    def tail(_seconds: float) -> None:
        assert recorder.stops == 0
        state.payload = during_tail

    loop = CaptureLoop(
        ptt=ptt,
        recorder=recorder,
        gate=ClipGate(),
        sink=sink,
        sleep=tail,
        channel_of=ptt.take_channel,
        discard_if=ptt.take_interruption,
        release_is_current=ptt.release_is_current,
    )
    state.payload = pressed
    assert loop.tick()[0].kind == "press"
    state.payload = released
    before = state.reads
    event = loop.tick()[0]
    assert event.kind == ("sent" if expected else "dropped")
    assert sink.channels == ([expected] if expected else [])
    assert state.reads - before == reads
