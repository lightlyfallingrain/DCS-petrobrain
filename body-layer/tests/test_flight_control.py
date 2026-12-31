"""Tests for `belief.flight_control` -- mode 1. `advance_flight_control_
state` is exercised against a real loopback `http.server` instance via a
real `AircraftLayerClient`, same posture as `test_ai_pilot_wheel.py`'s own
convention (the project's "no mocked `urllib`" rule) -- not a mocked
client double. `take_controls`/`release_controls`/the clamp helpers are
pure, so they are exercised directly, no server needed.

The mode authority and the voice-take confirm/timeout handshake live in
`belief.flight_authority` (`FlightAuthorityState`/`PendingTake`/
`resolve_pending_take`), tested in `test_flight_authority.py`; the
break-seed logic is `Export.lua`'s own `build_take_seed`, carrying
`desired` verbatim into an unpark."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from aircraft_client import AircraftLayerClient
from belief.flight_control import (
    FLOOR_AGL_M,
    MAX_IAS_KMH,
    MAX_IAS_KMH_BY_TYPE,
    MAX_TURN_BANK_DEG,
    RETREATING_BLADE_STALL_IAS_KMH,
    VRS_MAX_DESCENT_MPS,
    VRS_TIGHT_MAX_DESCENT_MPS,
    FlightControlGoalRequest,
    FlightControlState,
    advance_flight_control_state,
    clamp_altitude,
    clamp_speed,
    flight_control_limits,
    goal_request_fields,
    max_ias_kmh_for,
    release_controls,
    take_controls,
)


def _make_handler(body: object) -> type[BaseHTTPRequestHandler]:
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/flight_control/latest":
                self._respond(200, body)
            else:
                self._respond(404, {"error": "not found"})

        def _respond(self, status: int, payload_obj: object) -> None:
            import json

            payload = json.dumps(payload_obj).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            pass

    return _Handler


def _server(body: object) -> Iterator[str]:
    httpd = HTTPServer(("127.0.0.1", 0), _make_handler(body))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


@pytest.fixture
def server_with_sample() -> Iterator[str]:
    body: dict[str, Any] = {
        "t": 123.5,
        "received_wall_clock_s": 1000.0,
        "fc_mode": "active",
        "fc_take_origin": "voice",
        "fc_takeover_mode": "heading",
        "fc_measured_heading": 91.0,
        "fc_measured_altitude": 200.0,
        "fc_measured_speed": 150.0,
        "fc_est_v_g": 10.0,
        "fc_release_reason": None,
        "fc_refuse_cause": None,
        "fc_in_band_heading": True,
        "fc_in_band_altitude": False,
        "fc_in_band_speed": None,
        "fc_axes_pitch": True,
        "fc_axes_roll": True,
        "fc_axes_pedal": True,
        "fc_axes_collective": False,
        "fc_slip_ball_pilot_raw": 0.125,
        "fc_slip_ball_operator_raw": -0.25,
        "fc_slip_ball_lo_api": None,
        "fc_pedal_binding": True,
    }
    yield from _server(body)


@pytest.fixture
def server_with_null() -> Iterator[str]:
    yield from _server(None)


@pytest.fixture
def server_without_pedal_binding() -> Iterator[str]:
    """A sample with no `fc_pedal_binding` field at all -- the old-
    `Export.lua` case, same optional posture `in_band_altitude` already
    has."""
    body: dict[str, Any] = {
        "t": 1.0,
        "received_wall_clock_s": 1.0,
        "fc_mode": "off",
        "fc_axes_pitch": False,
        "fc_axes_roll": False,
        "fc_axes_pedal": False,
        "fc_axes_collective": False,
    }
    yield from _server(body)


class TestAdvanceFlightControlState:
    def test_a_sample_is_parsed_into_the_mirrors(self, server_with_sample: str) -> None:
        client = AircraftLayerClient(base_url=server_with_sample)
        state = advance_flight_control_state(FlightControlState(), client)

        assert state.lua_mode == "active"
        assert state.lua_take_origin == "voice"
        assert state.lua_takeover_mode == "heading"
        assert state.measured_heading == pytest.approx(91.0)
        assert state.measured_altitude == pytest.approx(200.0)
        assert state.measured_speed == pytest.approx(150.0)
        # `fc_est_v_g` is m/s, this mirror is km/h: 10.0 * 3.6 = 36.0.
        assert state.measured_ground_speed == pytest.approx(36.0)
        assert state.lua_release_reason is None
        assert state.lua_refuse_cause is None
        assert state.in_band_heading is True
        assert state.in_band_altitude is False
        assert state.in_band_speed is None
        assert state.slip_ball_pilot_raw == pytest.approx(0.125)
        assert state.slip_ball_operator_raw == pytest.approx(-0.25)
        assert state.slip_ball_lo_api is None
        assert state.pedal_binding is True

    def test_pedal_binding_absent_parses_as_none(
        self, server_without_pedal_binding: str
    ) -> None:
        """Low-speed yaw authority -- same optional posture as
        `in_band_altitude`."""
        client = AircraftLayerClient(base_url=server_without_pedal_binding)
        state = advance_flight_control_state(FlightControlState(), client)
        assert state.pedal_binding is None

    def test_a_null_sample_leaves_state_unchanged(self, server_with_null: str) -> None:
        client = AircraftLayerClient(base_url=server_with_null)
        previous = FlightControlState(lua_mode="active")
        state = advance_flight_control_state(previous, client)
        assert state is previous


class TestAdvanceFlightControlStateGroundSpeedFinite:
    """`fc_est_v_g` is a wire float like any other, and root `CLAUDE.md`'s
    standing rule applies: `NaN`/`Infinity`/`-Infinity` must degrade to
    `None` ("nothing received yet this part"), never reach
    `decide_pedal_binding_speech`'s comparison as a value that happens to
    compare `False` against every finite threshold (`nan >= x` is always
    `False` in Python, which would silently read as "fast, stay silent"
    for a value that is actually unknown)."""

    @pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), float("-inf")])
    def test_non_finite_ground_speed_degrades_to_none(self, bad_value: float) -> None:
        import json
        import math

        if math.isnan(bad_value):
            raw_value = "NaN"
        elif bad_value > 0:
            raw_value = "Infinity"
        else:
            raw_value = "-Infinity"
        body: dict[str, Any] = {
            "t": 1.0,
            "received_wall_clock_s": 1.0,
            "fc_mode": "active",
            "fc_axes_pitch": True,
            "fc_axes_roll": True,
            "fc_axes_pedal": True,
            "fc_axes_collective": True,
        }
        # `json.dumps` cannot encode `NaN`/`Infinity` as standard JSON, but Python's own
        # decoder (`allow_nan` default) accepts the bare tokens -- this mirrors a real
        # non-finite wire value exactly the way the standing rule's own boundary tests do
        # elsewhere in this codebase, rather than asserting on a value `json.dumps` cannot
        # even produce.
        payload = json.dumps(body)
        payload = payload[:-1] + f', "fc_est_v_g": {raw_value}}}'

        class _Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                encoded = payload.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)

            def log_message(self, format: str, *args: object) -> None:
                pass

        httpd = HTTPServer(("127.0.0.1", 0), _Handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            client = AircraftLayerClient(
                base_url=f"http://127.0.0.1:{httpd.server_port}"
            )
            state = advance_flight_control_state(FlightControlState(), client)
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=5)
        assert state.measured_ground_speed is None


class TestAdvanceFlightControlStateResetEpoch:
    """`lua_reset_epoch` mirrors `Export.lua`'s own `fc_reset_epoch` echo
    verbatim, same "mirror only" posture every other `lua_*` field
    already has."""

    def test_mirrors_the_echoed_epoch(self) -> None:
        body: dict[str, Any] = {
            "t": 1.0,
            "fc_mode": "off",
            "fc_reset_epoch": 1234,
            "fc_axes_pitch": False,
            "fc_axes_roll": False,
            "fc_axes_pedal": False,
            "fc_axes_collective": False,
        }
        for url in _server(body):
            client = AircraftLayerClient(base_url=url)
            state = advance_flight_control_state(FlightControlState(), client)
            assert state.lua_reset_epoch == 1234

    def test_absent_field_mirrors_as_none(self, server_with_sample: str) -> None:
        """`server_with_sample`'s own fixture body predates this field."""
        client = AircraftLayerClient(base_url=server_with_sample)
        state = advance_flight_control_state(FlightControlState(), client)
        assert state.lua_reset_epoch is None


class TestTakeControls:
    """`take_controls` is a pure request builder with no
    `FlightControlState` parameter at all; it returns only the
    `{"ok", "acted"|"reason"}` result."""

    def test_overlay_flying_is_a_silent_no_op(self) -> None:
        result = take_controls(
            overlay_flying=True,
            on_ground=False,
            attack_run_engaged=False,
        )
        assert result == {"ok": True, "acted": False}

    def test_on_ground_refuses(self) -> None:
        result = take_controls(
            overlay_flying=False,
            on_ground=True,
            attack_run_engaged=False,
        )
        assert result == {"ok": False, "reason": "ON_GROUND"}

    def test_attack_run_engaged_refuses(self) -> None:
        result = take_controls(
            overlay_flying=False,
            on_ground=False,
            attack_run_engaged=True,
        )
        assert result == {"ok": False, "reason": "ATTACK_RUN_ENGAGED"}

    def test_refusal_order_is_ground_then_attack_run(self) -> None:
        """Both refusals true at once -- `ON_GROUND` wins, pinning the
        check order."""
        result = take_controls(
            overlay_flying=False,
            on_ground=True,
            attack_run_engaged=True,
        )
        assert result == {"ok": False, "reason": "ON_GROUND"}

    def test_a_clean_take_succeeds(self) -> None:
        result = take_controls(
            overlay_flying=False,
            on_ground=False,
            attack_run_engaged=False,
        )
        assert result == {"ok": True, "acted": True}


class TestReleaseControls:
    """`release_controls` takes `flying_axes` (the caller's own
    `flight_authority_state.fd_mode in ("taking", "m1")`)."""

    def test_overlay_flying_is_unable(self) -> None:
        result = release_controls(overlay_flying=True, flying_axes=False)
        assert result == {"ok": False, "reason": "AI_OVERLAY"}

    def test_flying_axes_acts(self) -> None:
        result = release_controls(overlay_flying=False, flying_axes=True)
        assert result == {"ok": True, "acted": True}

    def test_not_flying_axes_is_a_silent_no_op(self) -> None:
        result = release_controls(overlay_flying=False, flying_axes=False)
        assert result == {"ok": True, "acted": False}


class TestClampHelpers:
    def test_clamp_altitude_agl_has_no_floor_only_a_non_negative_bound(self) -> None:
        """No AGL floor clamp -- "allow player to command any altitude and
        then accept it." `FLOOR_AGL_M` is applied inside `Export.lua`'s
        law (against the goal, as `F_eff`), never here; this clamp only
        rejects a negative height."""
        assert clamp_altitude(FLOOR_AGL_M - 10.0, "agl") == FLOOR_AGL_M - 10.0
        assert clamp_altitude(FLOOR_AGL_M + 10.0, "agl") == FLOOR_AGL_M + 10.0
        assert clamp_altitude(-5.0, "agl") == 0.0
        assert clamp_altitude(0.0, "agl") == 0.0

    def test_clamp_altitude_baro_passes_through_unclamped(self) -> None:
        assert clamp_altitude(0.0, "baro") == 0.0
        assert clamp_altitude(-50.0, "baro") == -50.0

    def test_clamp_speed_has_no_floor_only_a_ceiling(self) -> None:
        """No lower bound -- `clamp_speed` only ever ceils. No aircraft
        type given -- the Mi-24P's own bound, `MAX_IAS_KMH` unchanged."""
        assert clamp_speed(-10.0) == 0.0
        assert clamp_speed(0.0) == 0.0
        assert clamp_speed(MAX_IAS_KMH + 10.0) == MAX_IAS_KMH
        assert clamp_speed(150.0) == 150.0

    def test_clamp_speed_ceils_to_the_given_aircraft_types_own_bound(self) -> None:
        """Review, BL-21 stage 3: `clamp_speed` must ceil to the LATCHED
        aircraft's own `MAX_IAS_KMH_BY_TYPE` entry, not the type-agnostic
        `MAX_IAS_KMH` -- a Mi-8 goal of 235 must clamp to 220, not 280."""
        assert clamp_speed(235.0, "Mi-8MT") == MAX_IAS_KMH_BY_TYPE["Mi-8MT"]
        assert clamp_speed(235.0, "Mi-8MT") == 220.0
        assert clamp_speed(150.0, "Mi-8MT") == 150.0
        # Mi-24P and an unrecognised/unlatched type keep the old bound.
        assert clamp_speed(MAX_IAS_KMH + 10.0, "Mi-24P") == MAX_IAS_KMH
        assert clamp_speed(MAX_IAS_KMH + 10.0, "Some-Other-Type") == MAX_IAS_KMH
        assert clamp_speed(MAX_IAS_KMH + 10.0, None) == MAX_IAS_KMH

    def test_max_ias_kmh_for_resolves_the_same_table_clamp_speed_uses(self) -> None:
        assert max_ias_kmh_for("Mi-8MT") == 220.0
        assert max_ias_kmh_for("Mi-24P") == MAX_IAS_KMH
        assert max_ias_kmh_for(None) == MAX_IAS_KMH


class TestWireHelpers:
    def test_flight_control_limits_carries_the_given_on_ground_threshold(self) -> None:
        limits = flight_control_limits(12.5)
        assert limits["on_ground_agl_threshold_m"] == 12.5
        assert "min_ias_kmh" not in limits
        assert limits["max_ias_kmh"] == MAX_IAS_KMH

    def test_flight_control_limits_carries_m2s_shaper_limits_and_bands(self) -> None:
        """The wire `limits` bundle carries the turn's bank limit
        (`max_turn_bank_deg`) and the tolerance bands, so `Export.lua`'s
        control law has one source of truth for behaviour. **No
        `max_climb_vs_mps`** -- "no number limit, limit comes from
        available power"; a power governor inside `Export.lua`'s law
        limits the climb."""
        limits = flight_control_limits(12.5)
        for key in (
            "max_turn_bank_deg",
            "speed_band_frac",
            "alt_band_frac",
            "alt_band_min_m",
            "turn_rate_band_frac",
            "heading_band_deg",
        ):
            assert key in limits
            assert isinstance(limits[key], float)
        assert "max_climb_vs_mps" not in limits

    def test_goal_request_fields_omits_none_and_false_fields(self) -> None:
        assert goal_request_fields(FlightControlGoalRequest()) == {}
        assert goal_request_fields(FlightControlGoalRequest(heading_deg=90.0)) == {
            "heading_deg": 90.0
        }
        assert goal_request_fields(FlightControlGoalRequest(turn=0)) == {"turn": 0}
        assert goal_request_fields(FlightControlGoalRequest(level_off=True)) == {
            "level_off": True
        }
        assert goal_request_fields(
            FlightControlGoalRequest(altitude_m=200.0, altitude_ref="agl")
        ) == {"alt_m": 200.0, "alt_ref": "agl"}
        assert goal_request_fields(FlightControlGoalRequest(ias_kmh=150.0)) == {
            "ias_kmh": 150.0
        }

    def test_goal_request_fields_carries_the_break_rate_override(self) -> None:
        """`turn_rate_deg_s` rides the wire only when a command actually
        set it (e.g. `axes_break_turn`), never for an ordinary heading
        command."""
        assert goal_request_fields(
            FlightControlGoalRequest(heading_deg=90.0, turn_rate_deg_s=-40.0)
        ) == {"heading_deg": 90.0, "turn_rate_deg_s": -40.0}
        assert "turn_rate_deg_s" not in goal_request_fields(
            FlightControlGoalRequest(heading_deg=90.0)
        )

    def test_flight_control_limits_has_no_max_bank_deg_and_carries_the_rotor_envelope(
        self,
    ) -> None:
        """User's rule: "remove the 30 degree limit. Set no limit for now"
        -- `max_bank_deg` is absent from the wire, not widened. The wire
        carries the retreating-blade-stall IAS and the VRS descent cap; it
        has no break height budget (a break is level), no rotor-RPM floor,
        no acceleration ceiling and no VRS inner speed."""
        limits = flight_control_limits(12.5)
        for gone in (
            "max_bank_deg",
            "break_max_height_loss_m",
            "max_accel_mps2",
            "rotor_rpm_floor_pct",
            "vrs_tight_ias_kmh",
        ):
            assert gone not in limits
        for key in (
            "retreating_blade_stall_ias_kmh",
            "vrs_ias_threshold_kmh",
            "vrs_max_descent_mps",
            "vrs_tight_max_descent_mps",
        ):
            assert key in limits
            assert isinstance(limits[key], float)


class TestPerAircraftLimits:
    """BL-21 stage 3, point 5/6: the limits a type can override (top
    speed, blade stall, VRS sink, tight-sink, and the turn bank limit)
    are `tuning.table`-keyed by `aircraft_type`; any type outside the
    table -- including a type this build has never heard of, or `None`,
    not yet latched -- gets the Mi-24P's own values, never a guessed-at
    number. Stage 2f review added the Mi-8MT's own entry (plan.md's
    Limits table); a synthetic, never-real type now exercises the
    "still unrecognised" fallback."""

    def test_no_type_given_is_the_mi24p_s_values_unchanged(self) -> None:
        limits = flight_control_limits(12.5)
        assert limits["max_ias_kmh"] == MAX_IAS_KMH
        assert (
            limits["retreating_blade_stall_ias_kmh"] == RETREATING_BLADE_STALL_IAS_KMH
        )
        assert limits["vrs_max_descent_mps"] == VRS_MAX_DESCENT_MPS
        assert limits["vrs_tight_max_descent_mps"] == VRS_TIGHT_MAX_DESCENT_MPS
        assert limits["max_turn_bank_deg"] == MAX_TURN_BANK_DEG

    def test_the_mi24p_s_own_type_name_is_the_same_as_no_type(self) -> None:
        assert flight_control_limits(12.5, "Mi-24P") == flight_control_limits(
            12.5, None
        )

    def test_an_unrecognised_type_falls_back_to_the_mi24p_s_values(self) -> None:
        """A type nobody has ever given this table an entry for is never a
        guessed-at number, only the Mi-24P's own."""
        assert flight_control_limits(12.5, "nonexistent-type") == flight_control_limits(
            12.5, None
        )

    def test_mi8mt_gets_its_own_measured_limits(self) -> None:
        """Stage 2f review point 5: plan.md's own Limits table -- 250 km/h
        blade stall, 3.0/1.5 m/s VRS sink -- not the Mi-24P's wider
        numbers. Stage 3 point 6: a 22 deg turn bank (lowered from the
        first flown 30 once the owner flew it and chose 20-25 deg for
        normal turns), not the Mi-24P's 20. Stage 3 review point 2: the
        *flown* ceiling (`max_ias_kmh`) is 220, not the manual's own 250
        top speed -- a goal at or above the blade-stall line (230)
        pulled the collective down without end on the bench."""
        limits = flight_control_limits(12.5, "Mi-8MT")
        assert limits["max_ias_kmh"] == 220.0
        assert limits["retreating_blade_stall_ias_kmh"] == 250.0
        assert limits["vrs_max_descent_mps"] == 3.0
        assert limits["vrs_tight_max_descent_mps"] == 1.5
        assert limits["max_turn_bank_deg"] == 22.0

    def test_by_type_resolves_a_real_entry_once_one_exists(self) -> None:
        """`_by_type` itself, isolated from any real table -- the
        mechanism `flight_control_limits` leans on differentiates a
        type that does have its own entry, not only the fallback."""
        from belief.flight_control import _by_type

        table = {"Mi-24P": 280.0, "Mi-8MT": 250.0}
        assert _by_type(table, "Mi-8MT") == 250.0
        assert _by_type(table, "Mi-24P") == 280.0
        assert _by_type(table, None) == 280.0
        assert _by_type(table, "unknown") == 280.0
