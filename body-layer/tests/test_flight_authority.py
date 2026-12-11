"""Tests for `belief.flight_authority` -- BL-16 (`plans/
flight-desired-state/plan.md`, Stages 1-3). `advance_flight_authority`
is exercised against a real loopback `http.server` instance via a real
`AircraftLayerClient`, same posture as `test_flight_control.py`'s own
convention (the project's "no mocked `urllib`" rule). `decide_flight_
speech`/`parse_acks`/`resolve_pending_take` are pure, so they are
exercised directly against `FlightAuthorityState`/`PendingTake` values,
no server needed."""

from __future__ import annotations

import json
import math
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from aircraft_client import AircraftLayerClient, AircraftLayerError
from belief.flight_authority import (
    FLIGHT_REQUEST_ACCEPT_WINDOW_S,
    PEDAL_BINDING_SPEECH_MAX_KMH,
    TAKE_OVER_CAP_SAID_KMH,
    FlightAuthorityDecision,
    FlightAuthorityState,
    PendingFlightReadback,
    PendingTake,
    advance_flight_authority,
    controls_to_petrovich_edge,
    controls_to_player_edge,
    decide_carried_value_speech,
    decide_flight_speech,
    decide_pedal_binding_speech,
    parse_acks,
    resolve_pending_flight_readbacks,
    resolve_pending_take,
)
from belief.flight_control import (
    FLOOR_AGL_M,
    HANDOVER_ACK_TIMEOUT_S,
    MAX_IAS_KMH,
    FlightControlState,
)


class _Handler(BaseHTTPRequestHandler):
    sample: dict[str, Any] | None = None

    def do_GET(self) -> None:
        body = json.dumps(self.sample).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def server_with_sample() -> Iterator[str]:
    _Handler.sample = {
        "t": 12.5,
        "fd_mode": "m1",
        "fd_mode_cause": "take",
        "fd_mode_n": 3,
        "fd_has_m2": True,
        "fd_hdg_mode": "heading",
        "fd_heading": 90.0,
        "fd_hdg_ref": "true",
        "fd_turn_dir": None,
        "fd_turn_rate": None,
        "fd_turn_style": "normal",
        "fd_alt": 300.0,
        "fd_alt_ref": "agl",
        "fd_ias": 150.0,
        "fd_manoeuvre": "none",
        "fd_manoeuvre_seq": 0,
        "fd_stamp_hdg": 1,
        "fd_stamp_alt": 1,
        "fd_stamp_spd": 1,
        "fd_hdg_true_deg": 90.5,
        "fd_hdg_mag_deg": 97.8,
        "fd_measured_agl": 300.0,
        "fd_measured_msl": 350.0,
        "fd_measured_ias": 150.0,
        "fd_overlay_course": 71.0,
        "fd_reset_epoch": 42,
    }
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()


@pytest.fixture
def server_with_null() -> Iterator[str]:
    _Handler.sample = None
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()


class TestAdvanceFlightAuthority:
    def test_a_sample_is_parsed_into_the_mirror(self, server_with_sample: str) -> None:
        client = AircraftLayerClient(base_url=server_with_sample)
        state = advance_flight_authority(FlightAuthorityState(), client)
        assert state.fd_mode == "m1"
        assert state.mode_cause == "take"
        assert state.mode_n == 3
        assert state.has_m2 is True
        assert state.hdg_mode == "heading"
        assert state.heading_deg == pytest.approx(90.0)
        assert state.hdg_ref == "true"
        assert state.alt_m == pytest.approx(300.0)
        assert state.alt_ref == "agl"
        assert state.ias_kmh == pytest.approx(150.0)
        assert state.hdg_true_deg == pytest.approx(90.5)
        assert state.hdg_mag_deg == pytest.approx(97.8)
        assert state.overlay_course_deg == pytest.approx(71.0)
        assert state.reset_epoch == 42

    def test_a_null_sample_leaves_state_unchanged(self, server_with_null: str) -> None:
        client = AircraftLayerClient(base_url=server_with_null)
        original = FlightAuthorityState(fd_mode="m2", mode_n=7)
        state = advance_flight_authority(original, client)
        assert state == original

    def test_a_negative_heading_degree_wraps_into_0_360(
        self, server_with_sample: str
    ) -> None:
        """`Export.lua`'s `flight_desired.lua` now converts
        `LoGetMagneticYaw`'s own radians via `math.deg` and wraps before
        the wire -- this mirror wraps again defensively at its own
        boundary (`_as_optional_degrees_0_360`'s own docstring), so a
        value that arrives negative (a hair of float rounding, or an
        older/un-fixed `Export.lua`) still reads as this project's
        canonical `[0, 360)` compass range rather than a bare negative
        degree."""
        _Handler.sample = dict(_Handler.sample or {})
        _Handler.sample["fd_hdg_true_deg"] = -5.0
        _Handler.sample["fd_hdg_mag_deg"] = -0.06788
        client = AircraftLayerClient(base_url=server_with_sample)
        state = advance_flight_authority(FlightAuthorityState(), client)
        assert state.hdg_true_deg == pytest.approx(355.0)
        assert state.hdg_mag_deg == pytest.approx(359.93212)

    @pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
    @pytest.mark.parametrize(
        "field", ["fd_alt", "fd_ias", "fd_heading", "fd_turn_rate"]
    )
    def test_a_non_finite_wire_value_degrades_to_none(
        self, server_with_sample: str, field: str, bad: float
    ) -> None:
        """Security review, `plans/flight-lift-vector/security.md`
        Required Fix 1: a LAN peer answering `GET /flight_desired/
        latest` with a non-standard `NaN`/`Infinity` literal (which
        Python's `json.loads` accepts by default) must not reach belief
        state as a value -- it degrades to `None`, the same "nothing
        received yet" state a missing field already gets, rather than
        carrying a non-finite float into a later `clamp_*`/`int()`
        call."""
        _Handler.sample = dict(_Handler.sample or {})
        _Handler.sample[field] = bad
        client = AircraftLayerClient(base_url=server_with_sample)
        state = advance_flight_authority(FlightAuthorityState(), client)
        attr = {
            "fd_alt": "alt_m",
            "fd_ias": "ias_kmh",
            "fd_heading": "heading_deg",
            "fd_turn_rate": "turn_rate_deg_s",
        }[field]
        assert getattr(state, attr) is None

    @pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
    @pytest.mark.parametrize("field", ["fd_hdg_true_deg", "fd_hdg_mag_deg"])
    def test_a_non_finite_degree_field_degrades_to_none(
        self, server_with_sample: str, field: str, bad: float
    ) -> None:
        """Same guard, for the `_as_optional_degrees_0_360` wrapper --
        `NaN % 360.0`/`inf % 360.0` are themselves non-finite (`NaN`),
        so without the guard this field would carry a `NaN` degree
        forward into belief state; it must degrade to `None` same as
        the plain float fields above."""
        _Handler.sample = dict(_Handler.sample or {})
        _Handler.sample[field] = bad
        client = AircraftLayerClient(base_url=server_with_sample)
        state = advance_flight_authority(FlightAuthorityState(), client)
        attr = {
            "fd_hdg_true_deg": "hdg_true_deg",
            "fd_hdg_mag_deg": "hdg_mag_deg",
        }[field]
        assert getattr(state, attr) is None


class TestDecideFlightSpeech:
    def test_no_mode_n_on_either_side_is_a_no_op(self) -> None:
        assert (
            decide_flight_speech(FlightAuthorityState(), FlightAuthorityState()) is None
        )

    def test_an_unchanged_mode_n_is_a_no_op(self) -> None:
        prev = FlightAuthorityState(fd_mode="m1", mode_n=1)
        new = FlightAuthorityState(fd_mode="m1", mode_n=1)
        assert decide_flight_speech(prev, new) is None

    def test_a_take_edge_is_silent(self) -> None:
        prev = FlightAuthorityState(fd_mode="off", mode_n=1)
        new = FlightAuthorityState(fd_mode="m1", mode_n=2, mode_cause="take")
        assert decide_flight_speech(prev, new) is None

    def test_a_park_edge_is_silent(self) -> None:
        prev = FlightAuthorityState(fd_mode="m1", mode_n=2)
        new = FlightAuthorityState(fd_mode="m2", mode_n=3, mode_cause="park")
        assert decide_flight_speech(prev, new) is None

    def test_a_successful_unpark_is_silent(self) -> None:
        prev = FlightAuthorityState(fd_mode="m2", mode_n=3)
        new = FlightAuthorityState(fd_mode="m1", mode_n=4, mode_cause="unpark")
        assert decide_flight_speech(prev, new) is None

    def test_a_player_release_into_off_is_silent(self) -> None:
        prev = FlightAuthorityState(fd_mode="m1", mode_n=2)
        new = FlightAuthorityState(fd_mode="off", mode_n=3, mode_cause="release")
        assert decide_flight_speech(prev, new) is None

    def test_a_mission_stop_into_off_is_silent(self) -> None:
        prev = FlightAuthorityState(fd_mode="m2", mode_n=3)
        new = FlightAuthorityState(fd_mode="off", mode_n=4, mode_cause="stop")
        assert decide_flight_speech(prev, new) is None

    def test_a_body_layer_reset_into_off_is_silent(self) -> None:
        prev = FlightAuthorityState(fd_mode="m1", mode_n=2)
        new = FlightAuthorityState(fd_mode="off", mode_n=3, mode_cause="reset")
        assert decide_flight_speech(prev, new) is None

    @pytest.mark.parametrize(
        "cause", ["unpark_refused", "unpark_unarmed", "envelope", "nan", "dead"]
    )
    def test_a_forced_handover_into_off_is_urgent(self, cause: str) -> None:
        prev = FlightAuthorityState(fd_mode="m1", mode_n=2)
        new = FlightAuthorityState(fd_mode="off", mode_n=3, mode_cause=cause)
        decision = decide_flight_speech(prev, new)
        assert decision is not None
        assert decision.says == "You have controls!"
        assert decision.urgent is True


class TestDecidePedalBindingSpeech:
    """Low-speed yaw authority amendment (2026-11-28,
    `plans/flight-lift-vector/plan.md`, section E) -- mirrors `TestDecide
    FlightSpeech`'s own edge-watch shape, on `FlightControlState.pedal_
    binding` rather than `FlightAuthorityState.mode_n`."""

    def test_no_sample_on_either_side_is_a_no_op(self) -> None:
        assert (
            decide_pedal_binding_speech(FlightControlState(), FlightControlState())
            is None
        )

    def test_a_none_to_true_first_sample_is_not_a_rising_edge(self) -> None:
        """`prev.pedal_binding is None` (no sample yet) must never read
        as a `False -> True` edge -- `bool(None) is False` would
        otherwise speak on the very first sample ever received."""
        prev = FlightControlState(pedal_binding=None)
        new = FlightControlState(pedal_binding=True)
        assert decide_pedal_binding_speech(prev, new) is None

    def test_staying_false_is_silent(self) -> None:
        prev = FlightControlState(pedal_binding=False)
        new = FlightControlState(pedal_binding=False)
        assert decide_pedal_binding_speech(prev, new) is None

    def test_staying_true_speaks_only_once_not_every_poll(self) -> None:
        prev = FlightControlState(pedal_binding=True)
        new = FlightControlState(pedal_binding=True)
        assert decide_pedal_binding_speech(prev, new) is None

    def test_the_falling_edge_is_silent(self) -> None:
        prev = FlightControlState(pedal_binding=True)
        new = FlightControlState(pedal_binding=False)
        assert decide_pedal_binding_speech(prev, new) is None

    def test_a_rising_edge_speaks_the_line_not_urgent(self) -> None:
        prev = FlightControlState(pedal_binding=False, measured_ground_speed=20.0)
        new = FlightControlState(pedal_binding=True, measured_ground_speed=20.0)
        decision = decide_pedal_binding_speech(prev, new)
        assert decision is not None
        assert decision.says == "Unable to maintain hover."
        assert decision.urgent is False

    def test_a_rising_edge_at_cruise_speed_is_silent(self) -> None:
        """Debug 2026-11-29 (`plans/flight-lift-vector/debug-2026-11-
        29.md`, defect 3): the sortie spoke this line twice at
        ~188 km/h cruise -- the user's own answer was "nothing"."""
        prev = FlightControlState(pedal_binding=False, measured_ground_speed=188.0)
        new = FlightControlState(pedal_binding=True, measured_ground_speed=188.0)
        assert decide_pedal_binding_speech(prev, new) is None

    def test_a_rising_edge_with_no_measured_ground_speed_is_silent(self) -> None:
        """Unknown ground speed is the safe default -- silence, not a
        guess at whether this is the low-speed regime the line is
        scoped to."""
        prev = FlightControlState(pedal_binding=False, measured_ground_speed=None)
        new = FlightControlState(pedal_binding=True, measured_ground_speed=None)
        assert decide_pedal_binding_speech(prev, new) is None

    def test_a_rising_edge_right_at_the_threshold_is_silent(self) -> None:
        """`>=` excludes the boundary itself -- `PEDAL_BINDING_SPEECH_
        MAX_KMH` is where the low-speed regime ENDS, not a value still
        inside it."""
        prev = FlightControlState(
            pedal_binding=False, measured_ground_speed=PEDAL_BINDING_SPEECH_MAX_KMH
        )
        new = FlightControlState(
            pedal_binding=True, measured_ground_speed=PEDAL_BINDING_SPEECH_MAX_KMH
        )
        assert decide_pedal_binding_speech(prev, new) is None

    def test_a_rising_edge_with_high_ias_but_low_ground_speed_still_speaks(
        self,
    ) -> None:
        """Review 2026-11-29 required fix 1b: a hover with a meaningful
        headwind reads a materially higher IAS than ground speed --
        gating on `measured_speed` (IAS) at a threshold this tight
        against the hover boundary would wrongly stay silent here, the
        exact gap the fix closes. Ground speed (20 km/h, inside the
        hover regime) is what must decide it, not IAS (60 km/h, which
        would already be above the old 80 km/h cutoff and is still
        comfortably inside this one too -- picked well above `PEDAL_
        BINDING_SPEECH_MAX_KMH` so a regression back to comparing
        `measured_speed` would make this test fail by going silent)."""
        prev = FlightControlState(
            pedal_binding=False, measured_speed=140.0, measured_ground_speed=20.0
        )
        new = FlightControlState(
            pedal_binding=True, measured_speed=140.0, measured_ground_speed=20.0
        )
        decision = decide_pedal_binding_speech(prev, new)
        assert decision is not None
        assert decision.says == "Unable to maintain hover."


class TestControlsToPlayerEdge:
    """`controls_to_player_edge` -- the SAU-handover trigger's own "when"
    (`plans/flight-lift-vector/explore-notes.md`, "SAU in mode 1"): fires
    on an `fd_mode` edge from `"m1"`/`"m2"`/`"taking"` into `"off"`, for
    *every* cause -- unlike `decide_flight_speech`, which stays silent on
    the causes in `_SILENT_OFF_CAUSES`."""

    @pytest.mark.parametrize("prior_mode", ["m1", "m2", "taking"])
    @pytest.mark.parametrize(
        "cause",
        ["release", "stop", "reset", "unpark_refused", "envelope", "nan", "dead"],
    )
    def test_fires_on_every_kind_of_edge_into_off(
        self, prior_mode: str, cause: str
    ) -> None:
        prev = FlightAuthorityState(fd_mode=prior_mode)
        new = FlightAuthorityState(fd_mode="off", mode_cause=cause)
        assert controls_to_player_edge(prev, new) is True

    def test_does_not_fire_on_a_take_edge(self) -> None:
        prev = FlightAuthorityState(fd_mode="off")
        new = FlightAuthorityState(fd_mode="taking", mode_cause="take")
        assert controls_to_player_edge(prev, new) is False

    def test_does_not_fire_on_a_park_edge(self) -> None:
        prev = FlightAuthorityState(fd_mode="m1")
        new = FlightAuthorityState(fd_mode="m2", mode_cause="park")
        assert controls_to_player_edge(prev, new) is False

    def test_does_not_fire_on_a_successful_unpark_edge(self) -> None:
        prev = FlightAuthorityState(fd_mode="m2")
        new = FlightAuthorityState(fd_mode="m1", mode_cause="unpark")
        assert controls_to_player_edge(prev, new) is False

    def test_does_not_fire_when_already_off(self) -> None:
        prev = FlightAuthorityState(fd_mode="off")
        new = FlightAuthorityState(fd_mode="off")
        assert controls_to_player_edge(prev, new) is False

    def test_does_not_fire_on_the_default_no_sample_state(self) -> None:
        assert (
            controls_to_player_edge(FlightAuthorityState(), FlightAuthorityState())
            is False
        )


class TestControlsToPetrovichEdge:
    """`controls_to_petrovich_edge` -- the twin of `TestControlsToPlayerEdge`
    above, the other direction: fires on an `fd_mode` edge into `"m1"`
    from anything else (`plans/flight-lift-vector/explore-notes.md`, "M4
    SAU explore (2026-11-28)")."""

    @pytest.mark.parametrize("prior_mode", ["off", "taking", "m2"])
    def test_fires_entering_m1_from_any_other_mode(self, prior_mode: str) -> None:
        prev = FlightAuthorityState(fd_mode=prior_mode)
        new = FlightAuthorityState(fd_mode="m1")
        assert controls_to_petrovich_edge(prev, new) is True

    def test_does_not_fire_when_already_in_m1(self) -> None:
        prev = FlightAuthorityState(fd_mode="m1")
        new = FlightAuthorityState(fd_mode="m1")
        assert controls_to_petrovich_edge(prev, new) is False

    def test_does_not_fire_on_an_edge_into_m2(self) -> None:
        prev = FlightAuthorityState(fd_mode="off")
        new = FlightAuthorityState(fd_mode="m2", mode_cause="park")
        assert controls_to_petrovich_edge(prev, new) is False

    def test_does_not_fire_on_an_edge_into_off(self) -> None:
        prev = FlightAuthorityState(fd_mode="m1")
        new = FlightAuthorityState(fd_mode="off", mode_cause="release")
        assert controls_to_petrovich_edge(prev, new) is False

    def test_does_not_fire_on_the_default_no_sample_state(self) -> None:
        assert (
            controls_to_petrovich_edge(FlightAuthorityState(), FlightAuthorityState())
            is False
        )

    def test_fires_once_on_a_retake_cycle(self) -> None:
        """m1 -> off -> taking -> m1 fires exactly once, on the poll
        that lands back in m1 -- not on the intermediate edges."""
        m1 = FlightAuthorityState(fd_mode="m1")
        off = FlightAuthorityState(fd_mode="off", mode_cause="release")
        taking = FlightAuthorityState(fd_mode="taking", mode_cause="take")
        m1_again = FlightAuthorityState(fd_mode="m1")
        assert controls_to_petrovich_edge(m1, off) is False
        assert controls_to_petrovich_edge(off, taking) is False
        assert controls_to_petrovich_edge(taking, m1_again) is True


class TestDecideCarriedValueSpeech:
    """Review-fix round (`plans/flight-desired-state/review-s3.md`
    Required Fix 1): U2's "a carried value the new mode cannot fly
    exactly is announced once, not urgent" line, the m2->m1 half."""

    def test_no_mode_n_on_either_side_is_a_no_op(self) -> None:
        assert (
            decide_carried_value_speech(FlightAuthorityState(), FlightAuthorityState())
            == []
        )

    def test_an_unchanged_mode_n_is_a_no_op(self) -> None:
        prev = FlightAuthorityState(fd_mode="m1", mode_n=1)
        new = FlightAuthorityState(fd_mode="m1", mode_n=1)
        assert decide_carried_value_speech(prev, new) == []

    def test_a_park_edge_says_nothing(self) -> None:
        prev = FlightAuthorityState(fd_mode="m1", mode_n=2)
        new = FlightAuthorityState(fd_mode="m2", mode_n=3, mode_cause="park")
        assert decide_carried_value_speech(prev, new) == []

    def test_an_unpark_whose_values_fit_says_nothing(self) -> None:
        prev = FlightAuthorityState(fd_mode="m2", mode_n=3)
        new = FlightAuthorityState(
            fd_mode="m1",
            mode_n=4,
            mode_cause="unpark",
            ias_kmh=150.0,
            alt_m=300.0,
            alt_ref="agl",
        )
        assert decide_carried_value_speech(prev, new) == []

    def test_a_carried_speed_of_0_is_flown_exactly_no_floor_no_announcement(
        self,
    ) -> None:
        """BL-16 lift-vector law, Stage LV-1 (U8, "no floor"): the
        plan's own worked example used to say mode 1 could not fly
        0 km/h and announced its own minimum instead -- that floor
        (`MIN_IAS_KMH`) is gone entirely now, so "speed 0" in mode 2,
        then unpark, is flown exactly as commanded and says nothing new
        (`clamp_speed(0.0) == 0.0`, matching the carried value exactly)."""
        prev = FlightAuthorityState(fd_mode="m2", mode_n=3)
        new = FlightAuthorityState(
            fd_mode="m1", mode_n=4, mode_cause="unpark", ias_kmh=0.0
        )
        assert decide_carried_value_speech(prev, new) == []

    def test_a_carried_speed_above_the_ceiling_is_clamped_down(self) -> None:
        prev = FlightAuthorityState(fd_mode="m2", mode_n=3)
        new = FlightAuthorityState(
            fd_mode="m1",
            mode_n=4,
            mode_cause="unpark",
            ias_kmh=MAX_IAS_KMH + 100.0,
        )
        decisions = decide_carried_value_speech(prev, new)
        assert len(decisions) == 1
        digits = " ".join(str(int(MAX_IAS_KMH)))
        assert decisions[0].says == f"Speed {digits}."

    def test_a_carried_agl_altitude_below_the_old_floor_is_flown_exactly_no_floor_no_announcement(
        self,
    ) -> None:
        """BL-16 M3 (`plans/flight-lift-vector/plan.md`, section A, E10):
        `clamp_altitude`'s own AGL floor is gone -- "allow player to
        command any altitude and then accept it," so a carried low AGL
        height is flown exactly as carried, not clamped up to `FLOOR_
        AGL_M`, and says nothing new (no jump at the unpark)."""
        prev = FlightAuthorityState(fd_mode="m2", mode_n=3)
        new = FlightAuthorityState(
            fd_mode="m1",
            mode_n=4,
            mode_cause="unpark",
            alt_m=FLOOR_AGL_M - 10.0,
            alt_ref="agl",
        )
        assert decide_carried_value_speech(prev, new) == []

    def test_a_carried_negative_agl_altitude_is_clamped_to_zero_and_announced(
        self,
    ) -> None:
        """The one clamp branch `clamp_altitude`'s AGL side still has
        after M3 (section A): `>= 0` (a negative height is not an
        altitude) -- a carried negative value is the one case this
        announcement still fires for."""
        prev = FlightAuthorityState(fd_mode="m2", mode_n=3)
        new = FlightAuthorityState(
            fd_mode="m1",
            mode_n=4,
            mode_cause="unpark",
            alt_m=-5.0,
            alt_ref="agl",
        )
        decisions = decide_carried_value_speech(prev, new)
        assert len(decisions) == 1
        assert decisions[0].says == "0 meters."
        assert decisions[0].urgent is False

    def test_a_carried_baro_altitude_is_never_floored(self) -> None:
        """`clamp_altitude`'s own "agl floor only" rule -- a barometric
        carry, however low, is never clamped or announced here."""
        prev = FlightAuthorityState(fd_mode="m2", mode_n=3)
        new = FlightAuthorityState(
            fd_mode="m1",
            mode_n=4,
            mode_cause="unpark",
            alt_m=FLOOR_AGL_M - 10.0,
            alt_ref="baro",
        )
        assert decide_carried_value_speech(prev, new) == []

    def test_neither_part_floors_any_more_zero_speed_and_zero_altitude_say_nothing(
        self,
    ) -> None:
        """BL-16 lift-vector law, Stage LV-1 (U8, "no floor") removed
        the speed floor; BL-16 M3 (section A) removed the altitude
        floor too -- `ias_kmh = 0.0`/`alt_m = 0.0` are both flown
        exactly as carried now, so this says nothing at all."""
        prev = FlightAuthorityState(fd_mode="m2", mode_n=3)
        new = FlightAuthorityState(
            fd_mode="m1",
            mode_n=4,
            mode_cause="unpark",
            ias_kmh=0.0,
            alt_m=0.0,
            alt_ref="agl",
        )
        assert decide_carried_value_speech(prev, new) == []

    def test_a_voice_take_edge_is_never_this_announcement(self) -> None:
        """`mode_cause == "take"` (a voice take) never carries anything
        from mode 2 -- only `"unpark"` does. (Its one line, amendment 13's
        D13-3 take over the bound, needs a measured speed; none here.)"""
        prev = FlightAuthorityState(fd_mode="off", mode_n=1)
        new = FlightAuthorityState(
            fd_mode="m1", mode_n=2, mode_cause="take", ias_kmh=0.0
        )
        assert decide_carried_value_speech(prev, new) == []


def _take_edge(
    measured_ias_kmh: float | None, ias_kmh: float | None
) -> tuple[FlightAuthorityState, FlightAuthorityState]:
    """The edge into mode 1 by a voice take, as `fd_*` mirrors it."""
    prev = FlightAuthorityState(fd_mode="taking", mode_n=1, mode_cause="take")
    new = FlightAuthorityState(
        fd_mode="m1",
        mode_n=2,
        mode_cause="take",
        ias_kmh=ias_kmh,
        measured_ias_kmh=measured_ias_kmh,
    )
    return prev, new


class TestTakeOverCapSpeech:
    """(cj), BL-B154 amendment 13 (`plans/flight-law-one-law/plan.md`
    1.23 (3), D13-3; U103 answered yes 2026-12-11): on a take more than
    `TAKE_OVER_CAP_SAID_KMH` above `MAX_IAS_KMH` he says the speed he
    will hold, once, not urgent."""

    _LINE = f"Speed {' '.join(str(int(MAX_IAS_KMH)))}."

    def test_a_take_at_290_says_the_bound_once(self) -> None:
        prev, new = _take_edge(290.0, 290.0)
        decisions = decide_carried_value_speech(prev, new)
        assert decisions == [FlightAuthorityDecision(says=self._LINE, urgent=False)]
        assert decisions[0].says == "Speed 2 8 0."
        # Once: the next poll, still in m1 on the same mode_n, says nothing.
        assert decide_carried_value_speech(new, new) == []

    def test_a_take_at_283_says_nothing(self) -> None:
        assert MAX_IAS_KMH + TAKE_OVER_CAP_SAID_KMH > 283.0
        prev, new = _take_edge(283.0, 283.0)
        assert decide_carried_value_speech(prev, new) == []

    def test_the_threshold_is_more_than_not_at(self) -> None:
        at = MAX_IAS_KMH + TAKE_OVER_CAP_SAID_KMH
        assert decide_carried_value_speech(*_take_edge(at, at)) == []
        assert len(decide_carried_value_speech(*_take_edge(at + 0.1, at + 0.1))) == 1

    def test_a_take_with_a_speed_commanded_after_it_says_nothing(self) -> None:
        """A speed spoken with the take (stamped after it) is carried in
        `fd_ias`, always at or under the bound (`clamp_speed`)."""
        prev, new = _take_edge(290.0, 250.0)
        assert decide_carried_value_speech(prev, new) == []
        prev, new = _take_edge(290.0, MAX_IAS_KMH)
        assert decide_carried_value_speech(prev, new) == []

    def test_an_unpark_keeps_its_own_line_and_says_it_once(self) -> None:
        prev = FlightAuthorityState(fd_mode="m2", mode_n=3)
        new = FlightAuthorityState(
            fd_mode="m1",
            mode_n=4,
            mode_cause="unpark",
            ias_kmh=290.0,
            measured_ias_kmh=290.0,
        )
        assert decide_carried_value_speech(prev, new) == [
            FlightAuthorityDecision(says=self._LINE, urgent=False)
        ]

    def test_an_unpark_flown_above_the_bound_with_a_carried_speed_under_it(
        self,
    ) -> None:
        """The take's line is not the unpark's: a carried 250 km/h says
        nothing even while flying 290 km/h."""
        prev = FlightAuthorityState(fd_mode="m2", mode_n=3)
        new = FlightAuthorityState(
            fd_mode="m1",
            mode_n=4,
            mode_cause="unpark",
            ias_kmh=250.0,
            measured_ias_kmh=290.0,
        )
        assert decide_carried_value_speech(prev, new) == []

    @pytest.mark.parametrize("measured", [None, math.nan, math.inf, -math.inf])
    def test_a_missing_or_non_finite_measured_speed_says_nothing(
        self, measured: float | None
    ) -> None:
        prev, new = _take_edge(measured, 290.0)
        assert decide_carried_value_speech(prev, new) == []

    @pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
    def test_a_non_finite_measured_speed_on_the_wire_says_nothing(
        self, server_with_sample: str, bad: float
    ) -> None:
        """`fd_measured_ias` as `NaN`/`Infinity` on the wire, through
        `advance_flight_authority`, on a take's edge with `fd_ias` at
        290 km/h: no line (and 290 km/h measured says it, the control)."""
        assert _Handler.sample is not None
        client = AircraftLayerClient(base_url=server_with_sample)
        prev = FlightAuthorityState(fd_mode="taking", mode_n=2, mode_cause="take")
        _Handler.sample = {**_Handler.sample, "fd_ias": 290.0, "fd_measured_ias": bad}
        new = advance_flight_authority(prev, client)
        assert new.measured_ias_kmh is None
        assert decide_carried_value_speech(prev, new) == []
        _Handler.sample = {**_Handler.sample, "fd_measured_ias": 290.0}
        new = advance_flight_authority(prev, client)
        assert len(decide_carried_value_speech(prev, new)) == 1


class TestParseAcks:
    """BL-16 Stage 3 (`plans/flight-desired-state/plan.md`, section 5) --
    `parse_acks` reads `Export.lua`'s own semicolon-joined `fd_acks` ring
    string."""

    def test_none_is_empty(self) -> None:
        assert parse_acks(None) == []

    def test_empty_string_is_empty(self) -> None:
        assert parse_acks("") == []

    def test_a_single_accept(self) -> None:
        assert parse_acks("1:a:m1") == [(1, "a", "m1")]

    def test_several_entries_in_order(self) -> None:
        assert parse_acks("1:a:m1;2:r:wrong_mode;3:a:m2") == [
            (1, "a", "m1"),
            (2, "r", "wrong_mode"),
            (3, "a", "m2"),
        ]

    def test_a_malformed_entry_is_skipped_not_raised(self) -> None:
        assert parse_acks("1:a:m1;garbage;2:a:m2") == [
            (1, "a", "m1"),
            (2, "a", "m2"),
        ]


class TestResolvePendingTake:
    """BL-16 Stage 3, section 3a -- the voice-take confirm/timeout
    handshake, driven by `fd_acks` instead of `decide_flight_control`'s
    own (deleted) `fc_take_seq`/`fc_mode` polling."""

    def test_no_pending_take_is_a_no_op(self) -> None:
        pending, decision = resolve_pending_take(None, "1:a:m1", 10.0)
        assert pending is None
        assert decision is None

    def test_still_waiting_with_no_matching_ack_and_no_timeout(self) -> None:
        pending = PendingTake(seq=1, says="I have controls.", sent_at_sim=0.0)
        new_pending, decision = resolve_pending_take(pending, None, 0.5)
        assert new_pending is pending
        assert decision is None

    def test_accepted_speaks_the_recorded_says_urgently_and_clears(self) -> None:
        pending = PendingTake(seq=1, says="I have controls.", sent_at_sim=0.0)
        new_pending, decision = resolve_pending_take(pending, "1:a:m1", 0.5)
        assert new_pending is None
        assert decision is not None
        assert decision.says == "I have controls."
        assert decision.urgent is True

    def test_an_ack_for_a_different_seq_is_ignored(self) -> None:
        pending = PendingTake(seq=2, says="I have controls.", sent_at_sim=0.0)
        new_pending, decision = resolve_pending_take(pending, "1:a:m1", 0.5)
        assert new_pending is pending
        assert decision is None

    def test_refused_speaks_unable_not_ready_non_urgently_and_clears(self) -> None:
        pending = PendingTake(seq=1, says="I have controls.", sent_at_sim=0.0)
        new_pending, decision = resolve_pending_take(pending, "1:r:precondition", 0.5)
        assert new_pending is None
        assert decision is not None
        assert decision.says == "Unable, not ready."
        assert decision.urgent is False

    def test_timeout_with_no_ack_speaks_unable_not_ready_and_clears(self) -> None:
        pending = PendingTake(seq=1, says="I have controls.", sent_at_sim=0.0)
        new_pending, decision = resolve_pending_take(
            pending, None, HANDOVER_ACK_TIMEOUT_S
        )
        assert new_pending is None
        assert decision is not None
        assert decision.says == "Unable, not ready."
        assert decision.urgent is False

    def test_an_ack_and_a_timeout_in_the_same_tick_resolve_as_the_ack(self) -> None:
        """Section 3a: "an ack and a deadline in the same tick resolve
        as the ack" -- `resolve_pending_take` checks `acks` before the
        timeout, so an accept landing exactly at (or after) the timeout
        instant still wins over it."""
        pending = PendingTake(seq=1, says="I have controls.", sent_at_sim=0.0)
        new_pending, decision = resolve_pending_take(
            pending, "1:a:m1", HANDOVER_ACK_TIMEOUT_S
        )
        assert new_pending is None
        assert decision is not None
        assert decision.says == "I have controls."
        assert decision.urgent is True


class TestResolvePendingFlightReadbacks:
    """BL-16 Stage 3b (`plans/flight-desired-state/plan.md`, section 3a)
    -- `resolve_pending_flight_readbacks`, generalising `resolve_pending_
    take`'s own ack-driven wait to every ordinary flight-channel
    command's readback (U1: "Readback on acting on command -> wait for
    lua")."""

    def test_no_pending_entries_is_a_no_op(self) -> None:
        remaining, decisions = resolve_pending_flight_readbacks([], "1:a:m1", 10.0)
        assert remaining == []
        assert decisions == []

    def test_accepted_speaks_every_line_non_urgently_and_clears(self) -> None:
        pending = [
            PendingFlightReadback(seq=1, lines=("Heading 090.",), sent_at_sim=0.0)
        ]
        remaining, decisions = resolve_pending_flight_readbacks(pending, "1:a:m1", 0.5)
        assert remaining == []
        assert [d.says for d in decisions] == ["Heading 090."]
        assert all(d.urgent is False for d in decisions)

    def test_accepted_speaks_every_line_in_order_for_one_seq(self) -> None:
        """`level_flight`'s own handler calls `say` more than once --
        every line a single accepted `seq` carries speaks, in order."""
        pending = [
            PendingFlightReadback(
                seq=1,
                lines=("Heading 090.", "300 meters.", "Speed 150."),
                sent_at_sim=0.0,
            )
        ]
        remaining, decisions = resolve_pending_flight_readbacks(pending, "1:a:m2", 0.5)
        assert remaining == []
        assert [d.says for d in decisions] == [
            "Heading 090.",
            "300 meters.",
            "Speed 150.",
        ]

    def test_refused_speaks_the_mapped_unable_token(self) -> None:
        pending = [
            PendingFlightReadback(seq=1, lines=("Heading 090.",), sent_at_sim=0.0)
        ]
        remaining, decisions = resolve_pending_flight_readbacks(
            pending, "1:r:wrong_mode", 0.5
        )
        assert remaining == []
        assert [d.says for d in decisions] == ["Unable, AI overlay."]

    def test_an_unmapped_refusal_reason_falls_back_to_not_ready(self) -> None:
        pending = [
            PendingFlightReadback(seq=1, lines=("Heading 090.",), sent_at_sim=0.0)
        ]
        remaining, decisions = resolve_pending_flight_readbacks(
            pending, "1:r:stale", 0.5
        )
        assert remaining == []
        assert [d.says for d in decisions] == ["Unable, not ready."]

    def test_timeout_with_no_ack_speaks_unable_not_ready_and_clears(self) -> None:
        pending = [
            PendingFlightReadback(seq=1, lines=("Heading 090.",), sent_at_sim=0.0)
        ]
        remaining, decisions = resolve_pending_flight_readbacks(
            pending, None, HANDOVER_ACK_TIMEOUT_S
        )
        assert remaining == []
        assert [d.says for d in decisions] == ["Unable, not ready."]

    def test_still_waiting_leaves_the_entry_untouched(self) -> None:
        pending = [
            PendingFlightReadback(seq=1, lines=("Heading 090.",), sent_at_sim=0.0)
        ]
        remaining, decisions = resolve_pending_flight_readbacks(pending, None, 0.5)
        assert remaining == pending
        assert decisions == []

    def test_an_unresolved_front_holds_a_resolved_later_entry(self) -> None:
        """3a: "ack outcomes in seq order, never arrival order" -- `seq`
        2's own accept arrives first, but `seq` 1 is still unresolved and
        not yet timed out, so neither speaks this call."""
        pending = [
            PendingFlightReadback(seq=1, lines=("Heading 090.",), sent_at_sim=0.0),
            PendingFlightReadback(seq=2, lines=("Speed 200.",), sent_at_sim=0.0),
        ]
        remaining, decisions = resolve_pending_flight_readbacks(pending, "2:a:m1", 0.5)
        assert remaining == pending
        assert decisions == []

    def test_two_accepted_entries_speak_in_seq_order(self) -> None:
        """3a's own card example: "climb 50, climb 50" in one breath --
        two readbacks, in the order spoken, not the order the acks
        happen to arrive."""
        pending = [
            PendingFlightReadback(seq=1, lines=("350 meters.",), sent_at_sim=0.0),
            PendingFlightReadback(seq=2, lines=("400 meters.",), sent_at_sim=0.0),
        ]
        remaining, decisions = resolve_pending_flight_readbacks(
            pending, "2:a:m1;1:a:m1", 0.5
        )
        assert remaining == []
        assert [d.says for d in decisions] == ["350 meters.", "400 meters."]

    def test_suppress_accepted_still_consumes_the_ack_but_speaks_nothing(self) -> None:
        """3a: "a change into off in the same read suppresses the
        readbacks of requests accepted in that read" -- the entry is
        still resolved (removed from the queue), it just yields no
        decision."""
        pending = [
            PendingFlightReadback(seq=1, lines=("Heading 090.",), sent_at_sim=0.0)
        ]
        remaining, decisions = resolve_pending_flight_readbacks(
            pending, "1:a:m1", 0.5, suppress_accepted=True
        )
        assert remaining == []
        assert decisions == []

    def test_suppress_accepted_never_suppresses_a_refusal_or_timeout(self) -> None:
        pending = [
            PendingFlightReadback(seq=1, lines=("Heading 090.",), sent_at_sim=0.0),
            PendingFlightReadback(seq=2, lines=("Speed 200.",), sent_at_sim=0.0),
        ]
        remaining, decisions = resolve_pending_flight_readbacks(
            pending,
            "1:r:precondition",
            HANDOVER_ACK_TIMEOUT_S,
            suppress_accepted=True,
        )
        # `seq` 1 refused, `seq` 2 times out -- neither is the accepted
        # case `suppress_accepted` guards, so both still speak.
        assert remaining == []
        assert [d.says for d in decisions] == [
            "Unable, not ready.",
            "Unable, not ready.",
        ]


def test_handover_ack_timeout_exceeds_accept_window_with_margin() -> None:
    """Section 3a: `HANDOVER_ACK_TIMEOUT_S` must exceed `FLIGHT_REQUEST_
    ACCEPT_WINDOW_S` by at least one body-layer poll (1.0 s) plus
    `Export.lua`'s own push cadence (0.2 s) -- tuning one constant must
    not silently break the other."""
    assert HANDOVER_ACK_TIMEOUT_S >= FLIGHT_REQUEST_ACCEPT_WINDOW_S + 1.0 + 0.2


class TestSpeedUpForControlSpeech:
    """BL-B154 amendment 14 (`plans/flight-law-one-law/plan.md` 1.25 D14-8, U104, test (cv)):
    with the one law the `pedal_binding` rising edge is the speed-up for control, said once
    with the speed it now flies; today's law keeps its line and its silence above the hover
    boundary."""

    @staticmethod
    def _pair(
        ground: float | None, law_kind: str | None = "one"
    ) -> tuple[FlightControlState, FlightControlState]:
        return (
            FlightControlState(
                pedal_binding=False, measured_ground_speed=ground, law_kind=law_kind
            ),
            FlightControlState(
                pedal_binding=True, measured_ground_speed=ground, law_kind=law_kind
            ),
        )

    def test_in_the_hover_it_says_the_hover_line_with_the_speed(self) -> None:
        prev, new = self._pair(10.0)
        decision = decide_pedal_binding_speech(prev, new, 60.0)
        assert decision == FlightAuthorityDecision(
            says="Unable to maintain hover. Speed 6 0.", urgent=False
        )

    def test_above_the_hover_boundary_it_says_unable_with_the_speed(self) -> None:
        prev, new = self._pair(PEDAL_BINDING_SPEECH_MAX_KMH)
        decision = decide_pedal_binding_speech(prev, new, 60.0)
        assert decision == FlightAuthorityDecision(
            says="Unable. Speed 6 0.", urgent=False
        )

    def test_only_on_the_rising_edge(self) -> None:
        prev, new = self._pair(10.0)
        assert decide_pedal_binding_speech(new, new, 60.0) is None
        assert decide_pedal_binding_speech(new, prev, 60.0) is None

    @pytest.mark.parametrize("ground", [None, float("nan"), float("inf")])
    def test_a_missing_ground_speed_says_nothing(self, ground: float | None) -> None:
        prev, new = self._pair(ground)
        assert decide_pedal_binding_speech(prev, new, 60.0) is None

    @pytest.mark.parametrize("goal", [None, float("nan"), float("-inf")])
    def test_a_missing_speed_goal_says_the_first_sentence_alone(
        self, goal: float | None
    ) -> None:
        prev, new = self._pair(10.0)
        decision = decide_pedal_binding_speech(prev, new, goal)
        assert decision is not None
        assert decision.says == "Unable to maintain hover."

    def test_todays_law_keeps_its_line_and_its_silence(self) -> None:
        for kind in ("rules", None):
            prev, new = self._pair(10.0, kind)
            decision = decide_pedal_binding_speech(prev, new, 60.0)
            assert decision is not None and decision.says == "Unable to maintain hover."
            prev, new = self._pair(188.0, kind)
            assert decide_pedal_binding_speech(prev, new, 60.0) is None


class _GapClient:
    """A stand-in for `AircraftLayerClient.get_flight_desired_latest`: each call takes the
    next item, raising an `AircraftLayerError` for `None` (a failed poll)."""

    def __init__(self, samples: list[dict[str, Any] | None]) -> None:
        self.samples = samples

    def get_flight_desired_latest(self) -> dict[str, Any] | None:
        sample = self.samples.pop(0)
        if sample is None:
            raise AircraftLayerError("link down")
        return sample


class TestStopsAcrossALinkGap:
    """BL-B154 amendment 14 (1.25 D14-10, test (cw)): the adjustable pedal stops' two sequences
    fire on the mode's edges, the controls-to-player one once when the law handed back alone
    with the link down and the `off` is first seen after a gap of failed polls. The loop below
    is `body.py`'s: capture the previous mirror, advance it (a failed poll keeps it), compare."""

    @staticmethod
    def _edges(
        start: str, samples: list[dict[str, Any] | None]
    ) -> list[tuple[bool, bool]]:
        client = _GapClient(samples)
        state = FlightAuthorityState(fd_mode=start)
        out = []
        for _ in range(len(client.samples)):
            previous = state
            try:
                state = advance_flight_authority(state, client)  # type: ignore[arg-type]
            except AircraftLayerError:
                pass
            out.append(
                (
                    controls_to_player_edge(previous, state),
                    controls_to_petrovich_edge(previous, state),
                )
            )
        return out

    def test_m1_to_off_across_failed_polls_fires_controls_to_player_once(self) -> None:
        off = {"fd_mode": "off", "fd_mode_cause": "release", "fd_mode_n": 5}
        edges = self._edges("m1", [None, None, None, off, off])
        assert [e[0] for e in edges] == [False, False, False, True, False]
        assert not any(e[1] for e in edges)

    def test_m2_to_m1_fires_controls_to_petrovich_and_m1_to_m2_neither(self) -> None:
        m1 = {"fd_mode": "m1", "fd_mode_cause": "unpark", "fd_mode_n": 6}
        m2 = {"fd_mode": "m2", "fd_mode_cause": "park", "fd_mode_n": 7}
        assert self._edges("m2", [m1]) == [(False, True)]
        assert self._edges("m1", [m2]) == [(False, False)]
