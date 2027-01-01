"""The push-to-talk feed: schema, cache, line routing, and the endpoint.

Arg 738 is a two-stage trigger -- 1.0 radio, 0.5 intercom, 0.0 released --
and this layer's job is to carry the number, not to decide what it means.
The one piece of interpretation that lives here is the pair of predicates,
and the interesting one is `intercom`: it is deliberately *not* DCS-SRS's
`raw >= 0.1`, which would treat a radio transmission as speech aimed at
the crew.
"""

from __future__ import annotations

import json
import socket
import threading
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path
from time import monotonic, sleep

import pytest

from api.server import TelemetryAPIServer
from collector.audio_sender import AudioPlaybackSender
from collector.cache import (
    PetrovichIndicationCache,
    PetrovichWheelCache,
    PttCache,
    Spu8Cache,
    TelemetryCache,
    WorldObjectsCache,
    intercom_gate_state,
)
from collector.radio_cache import RadioCache
from collector.server import EXPECTED_EXPORT_VERSION, CollectorServer
from schema import PttParseError, PttSample, Spu8Sample


class TestPttSample:
    def test_parses_a_line(self) -> None:
        sample = PttSample.from_json_line(
            '{"t":11.423,"ptt":0.500}', received_wall_clock_s=99.0
        )
        assert sample.dcs_model_time_s == pytest.approx(11.423)
        assert sample.received_wall_clock_s == 99.0
        assert sample.raw == pytest.approx(0.5)

    def test_the_intercom_stop_is_the_half_press(self) -> None:
        assert PttSample(1.0, 2.0, 0.5).intercom is True
        assert PttSample(1.0, 2.0, 0.0).intercom is False

    def test_a_full_press_is_the_radio_and_not_the_intercom(self) -> None:
        """The distinction the whole gate rests on: SRS gates on `>= 0.1`
        and would call this speech aimed at the crew. It is the player
        talking to someone else."""
        full = PttSample(1.0, 2.0, 1.0)
        assert full.radio is True
        assert full.intercom is False

    def test_a_released_trigger_is_neither(self) -> None:
        released = PttSample(1.0, 2.0, 0.0)
        assert released.radio is False
        assert released.intercom is False

    def test_the_stops_have_tolerance(self) -> None:
        """The argument is graduated and reported to three decimals; there
        is no guarantee a stop reads as exactly its declared value."""
        assert PttSample(1.0, 2.0, 0.497).intercom is True
        assert PttSample(1.0, 2.0, 0.981).radio is True

    def test_a_missing_value_is_a_parse_error(self) -> None:
        with pytest.raises(PttParseError):
            PttSample.from_dict({"t": 1.0}, received_wall_clock_s=2.0)

    def test_a_non_numeric_value_is_a_parse_error(self) -> None:
        with pytest.raises(PttParseError):
            PttSample.from_dict({"t": 1.0, "ptt": "0.5"}, received_wall_clock_s=2.0)

    def test_a_boolean_is_not_a_number(self) -> None:
        """`True` is an `int` in Python and would otherwise parse as 1.0 --
        a released trigger reported as a full press."""
        with pytest.raises(PttParseError):
            PttSample.from_dict({"t": 1.0, "ptt": True}, received_wall_clock_s=2.0)

    def test_an_old_format_line_without_ptt_op_still_parses(self) -> None:
        """Stage P-ICS: `raw_operator` defaults to `0.0` when `"ptt_op"` is
        absent -- a deployed `Export.lua` predating this change keeps
        working, same additive posture as every other feed here."""
        sample = PttSample.from_json_line(
            '{"t":11.423,"ptt":0.500}', received_wall_clock_s=99.0
        )
        assert sample.raw_operator == 0.0
        assert sample.aircraft == "Mi-24P"
        assert sample.intercom is True

    @pytest.mark.parametrize(
        "fields",
        [
            {"ptt_aircraft": "UH-1H", "ptt_op": 0.0},
            {"ptt_aircraft": "Mi-8MT"},
            {"ptt_aircraft": "Mi-8MT", "ptt_op": float("nan")},
        ],
    )
    def test_incomplete_or_unknown_observations_cannot_enable_mi8_audio(
        self, fields: dict[str, object]
    ) -> None:
        with pytest.raises(PttParseError):
            PttSample.from_dict(
                {"t": 1.0, "ptt": 0.0, **fields}, received_wall_clock_s=2.0
            )

    def test_ptt_op_boolean_is_not_a_number(self) -> None:
        with pytest.raises(PttParseError):
            PttSample.from_dict(
                {"t": 1.0, "ptt": 0.0, "ptt_op": True}, received_wall_clock_s=2.0
            )

    def test_intercom_truth_table_across_both_seats(self) -> None:
        """Stage P-ICS: `intercom` is an OR across both raw values --
        "treat them equally" (user, verbatim)."""
        released = 0.0
        at_stop = 0.5
        neither = PttSample(1.0, 2.0, released, released)
        pilot_only = PttSample(1.0, 2.0, at_stop, released)
        operator_only = PttSample(1.0, 2.0, released, at_stop)
        both = PttSample(1.0, 2.0, at_stop, at_stop)
        assert neither.intercom is False
        assert pilot_only.intercom is True
        assert operator_only.intercom is True
        assert both.intercom is True

    def test_operator_only_moved_opens_capture(self) -> None:
        """The pilot's trigger never moved this frame; the operator's did
        -- per Stage P-ICS, that alone must open the crew channel."""
        sample = PttSample.from_json_line(
            '{"t":1.0,"ptt":0.0,"ptt_op":0.5}', received_wall_clock_s=2.0
        )
        assert sample.intercom is True
        assert sample.radio is False

    def test_both_seats_moved_on_the_same_frame(self) -> None:
        sample = PttSample.from_json_line(
            '{"t":1.0,"ptt":1.0,"ptt_op":0.5}', received_wall_clock_s=2.0
        )
        assert sample.radio is True  # pilot's full press
        assert sample.intercom is True  # operator's half stop

    def test_last_seat_names_whichever_seat_fired(self) -> None:
        assert PttSample(1.0, 2.0, 0.5, 0.0)._last_seat() == "pilot"
        assert PttSample(1.0, 2.0, 0.0, 0.5)._last_seat() == "operator"
        assert PttSample(1.0, 2.0, 0.5, 0.5)._last_seat() == "both"
        assert PttSample(1.0, 2.0, 0.0, 0.0)._last_seat() is None


class TestPttCache:
    def test_empty_until_the_trigger_moves(self) -> None:
        assert PttCache().latest() is None

    def test_keeps_only_the_latest(self) -> None:
        """The trigger is a state, not an event stream -- history is
        exactly what nobody wants here."""
        cache = PttCache()
        cache.push(PttSample(1.0, 2.0, 0.5))
        cache.push(PttSample(2.0, 3.0, 0.0))
        latest = cache.latest()
        assert latest is not None
        assert latest.raw == 0.0


class TestCollectorRouting:
    def _collector(self, ptt_cache: PttCache) -> CollectorServer:
        return CollectorServer(
            TelemetryCache(),
            WorldObjectsCache(),
            PetrovichIndicationCache(),
            PetrovichWheelCache(),
            ptt_cache=ptt_cache,
        )

    def test_a_ptt_line_reaches_the_cache(self) -> None:
        cache = PttCache()
        self._collector(cache)._handle_line('{"t":1.0,"ptt":0.5}')
        latest = cache.latest()
        assert latest is not None
        assert latest.intercom is True

    def test_a_ptt_line_is_never_parsed_as_telemetry(self) -> None:
        """It routes ahead of the telemetry fallthrough; reaching that
        would log every press as a malformed sample."""
        telemetry = TelemetryCache()
        cache = PttCache()
        collector = CollectorServer(
            telemetry,
            WorldObjectsCache(),
            PetrovichIndicationCache(),
            PetrovichWheelCache(),
            ptt_cache=cache,
        )
        collector._handle_line('{"t":1.0,"ptt":0.5}')
        assert telemetry.latest() is None
        assert cache.latest() is not None

    def test_a_collector_with_no_ptt_cache_drops_the_line(self) -> None:
        """Correct behaviour rather than an error: nothing downstream is
        listening, and every pre-existing construction site passes no
        cache."""
        collector = CollectorServer(
            TelemetryCache(),
            WorldObjectsCache(),
            PetrovichIndicationCache(),
            PetrovichWheelCache(),
        )
        collector._handle_line('{"t":1.0,"ptt":0.5}')  # must not raise

    def test_a_malformed_ptt_line_is_dropped_not_raised(self) -> None:
        cache = PttCache()
        self._collector(cache)._handle_line('{"t":1.0,"ptt":"nope"}')
        assert cache.latest() is None


class TestPttEndpoint:
    @pytest.fixture
    def server(self) -> Iterator[tuple[str, PttCache, Spu8Cache]]:
        cache = PttCache()
        spu8_cache = Spu8Cache()
        api = TelemetryAPIServer(
            TelemetryCache(),
            host="127.0.0.1",
            port=0,
            ptt_cache=cache,
            spu8_cache=spu8_cache,
        )
        api.open()
        thread = threading.Thread(target=api.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{api.port}", cache, spu8_cache
        finally:
            api.close()
            thread.join(timeout=5)

    def _get(self, base_url: str) -> object:
        with urllib.request.urlopen(f"{base_url}/ptt/state", timeout=5) as response:
            return json.loads(response.read())

    def test_null_before_the_trigger_has_moved(
        self, server: tuple[str, PttCache, Spu8Cache]
    ) -> None:
        base_url, _, _ = server
        assert self._get(base_url) is None

    def test_intercom_is_gated_closed_with_no_spu8_data(
        self, server: tuple[str, PttCache, Spu8Cache]
    ) -> None:
        """Plan Decision 3, fail-safe-closed: an unknown SPU-8 state must
        not let capture through even though the raw trigger reading is at
        the intercom stop -- `test_serves_the_raw_value_and_both_
        predicates` below is the open-gate counterpart of this case
        (`plans/spu8-intercom/plan.md` Stage 2's risk note)."""
        base_url, cache, _ = server
        cache.push(PttSample(11.423, 99.0, 0.5))
        payload = self._get(base_url)
        assert isinstance(payload, dict)
        assert payload["intercom"] is False

    def test_serves_the_raw_value_and_both_predicates(
        self, server: tuple[str, PttCache, Spu8Cache]
    ) -> None:
        """Both, deliberately: the raw value is the ground truth a consumer
        may want to debounce itself, and the booleans save every consumer
        re-deriving the same two thresholds. The SPU-8 gate is open here
        (both switches on) so `"intercom"` reflects the trigger reading
        alone -- `plans/spu8-intercom/plan.md` Stage 2."""
        base_url, cache, spu8_cache = server
        spu8_cache.push(Spu8Sample(11.0, 98.0, net1=1.0, ics_power=1.0, vol=1.0))
        cache.push(PttSample(11.423, 99.0, 0.5))
        payload = self._get(base_url)
        assert payload == {
            "t": pytest.approx(11.423),
            "received_wall_clock_s": pytest.approx(99.0),
            "raw": pytest.approx(0.5),
            "intercom": True,
            "radio": False,
            # Stage P-ICS: diagnostic-only field added to `to_api_dict`,
            # not read by any gating logic -- see `PttSample._last_seat`.
            "last_seat": "pilot",
        }

    def test_intercom_is_gated_closed_when_either_spu8_switch_is_off(
        self, server: tuple[str, PttCache, Spu8Cache]
    ) -> None:
        base_url, cache, spu8_cache = server
        spu8_cache.push(Spu8Sample(11.0, 98.0, net1=0.0, ics_power=1.0, vol=1.0))
        cache.push(PttSample(11.423, 99.0, 0.5))
        payload = self._get(base_url)
        assert isinstance(payload, dict)
        assert payload["intercom"] is False
        # "radio" is untouched by the SPU-8 gate either way (plan Stage 2).
        assert payload["radio"] is False

    def test_radio_is_not_gated_by_spu8(
        self, server: tuple[str, PttCache, Spu8Cache]
    ) -> None:
        """A full press is talking to ATC/another player, independent of
        the SPU-8 gate (plan Stage 2)."""
        base_url, cache, spu8_cache = server
        spu8_cache.push(Spu8Sample(11.0, 98.0, net1=0.0, ics_power=0.0, vol=1.0))
        cache.push(PttSample(11.423, 99.0, 1.0))
        payload = self._get(base_url)
        assert isinstance(payload, dict)
        assert payload["radio"] is True
        assert payload["intercom"] is False


def _wait_for(read: Callable[[], bool]) -> None:
    deadline = monotonic() + 2
    while not read():
        assert monotonic() < deadline
        sleep(0.01)


def test_mi8_loopback_speech_paths_and_export_session_reset() -> None:
    ptt, spu8, radio = PttCache(), Spu8Cache(), RadioCache()
    collector = CollectorServer(
        TelemetryCache(),
        WorldObjectsCache(),
        PetrovichIndicationCache(),
        PetrovichWheelCache(),
        ptt_cache=ptt,
        spu8_cache=spu8,
        radio_cache=radio,
        port=0,
    )
    api = TelemetryAPIServer(
        TelemetryCache(),
        host="127.0.0.1",
        port=0,
        ptt_cache=ptt,
        spu8_cache=spu8,
        radio_cache=radio,
    )
    played: list[bytes] = []

    class Player:
        def play(self, path: str) -> None:
            played.append(Path(path).read_bytes())

        def stop(self) -> None:
            pass

    sender = AudioPlaybackSender(
        player=Player(),
        gate_state=lambda: intercom_gate_state(ptt.latest(), spu8),
        radio_gate_state=lambda hz: radio.gate_state(hz, ptt.latest()),
    )
    collector.open()
    api.open()
    assert collector._socket is not None
    port = collector._socket.getsockname()[1]
    collector_thread = threading.Thread(target=collector.serve_forever, daemon=True)
    api_thread = threading.Thread(target=api.serve_forever, daemon=True)
    collector_thread.start()
    api_thread.start()

    def read(path: str) -> object:
        request = f"http://127.0.0.1:{api.port}{path}"
        with urllib.request.urlopen(request, timeout=2) as response:
            return json.loads(response.read())

    def trigger_is(intercom: bool, radio_down: bool) -> bool:
        sample = read("/ptt/state")
        return isinstance(sample, dict) and (sample["intercom"], sample["radio"]) == (
            intercom,
            radio_down,
        )

    def has_simulated_flight() -> bool:
        state = read("/radio/state")
        return isinstance(state, dict) and state["transmit"] is not None

    version = json.dumps({"export_version": EXPECTED_EXPORT_VERSION}).encode() + b"\n"
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2) as export:
            export.sendall(version)
            export.sendall(b'{"t":1,"ptt":0,"ptt_op":0,"ptt_aircraft":"Mi-8MT"}\n')
            _wait_for(lambda: trigger_is(False, False))
            state = read("/radio/state")
            assert isinstance(state, dict)
            tx, rx = state["transmit"], state["receive"]
            assert tx["radio"] == "Mi-8MT simulated flight"
            frequency_hz = tx["frequency_hz"]
            assert rx == {**tx, "gain": 1.0}
            assert read("/spu8/state") is None

            sender.open()
            try:
                sender.play_audio(b"crew reply", False)
                sender.play_audio(b"flight reply", False, frequency_hz=frequency_hz)
                sender.play_audio(
                    b"other channel", False, frequency_hz=frequency_hz + 2_000
                )
            finally:
                sender.close()
            assert played == [b"crew reply", b"flight reply"]

            export.sendall(b'{"t":2,"ptt":0.5,"ptt_op":0,"ptt_aircraft":"Mi-8MT"}\n')
            _wait_for(lambda: trigger_is(True, False))
            export.sendall(b'{"t":3,"ptt":0,"ptt_op":1,"ptt_aircraft":"Mi-8MT"}\n')
            _wait_for(lambda: trigger_is(False, True))
            export.sendall(b'{"ptt":null,"ptt_aircraft":"Mi-8MT"}\n')
            _wait_for(lambda: read("/ptt/state") is None)
            assert not has_simulated_flight()
            assert not intercom_gate_state(ptt.latest(), spu8).gate_open
            export.sendall(b'{"t":4,"ptt":0,"ptt_op":1,"ptt_aircraft":"Mi-8MT"}\n')
            _wait_for(lambda: trigger_is(False, True))
        _wait_for(lambda: read("/ptt/state") is None)
        assert not has_simulated_flight()
        assert not radio.gate_state(frequency_hz, ptt.latest()).gate_open

        with socket.create_connection(("127.0.0.1", port), timeout=2) as export:
            export.sendall(version + b'{"t":1,"ptt":0.5}\n')
            _wait_for(lambda: trigger_is(False, False))
            export.sendall(b'{"t":1,"net1":1,"ics_power":1,"vol":0.5}\n')
            _wait_for(lambda: trigger_is(True, False))
            assert intercom_gate_state(ptt.latest(), spu8) == (True, 0.5)
            assert not has_simulated_flight()
            export.sendall(version)
            _wait_for(lambda: read("/ptt/state") is None)
            assert read("/spu8/state") is None
    finally:
        collector.close()
        api.close()
        collector_thread.join(2)
        api_thread.join(2)
