"""Tests for `body.ConsolePerceptionRunner` and the crew session's poll
loop/CLI wiring.

Uses fake `AircraftLayerClient`-shaped objects and fake `PerceptionSource`s
-- concrete tiers exist now (`HybridPerceptionSource`,
`NakedEyePerceptionSource`), but `ConsolePerceptionRunner` is tested
against a real `belief.contacts.ContactStore` (no fake needed -- it's
already pure/fixture-testable per `test_contacts.py`).
"""

from __future__ import annotations

import dataclasses
import io
import json
import logging
import math
import pathlib
import sqlite3
import sys
import threading
import time
import urllib.error
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from shipped_rules import install_rules

import body as body_module
from aircraft_client import AircraftLayerError
from audio_events_api import AudioEventInbox, LaunchAuthorizedEvent
from belief.ai_pilot_wheel import AiPilotGoalRequest, ParkedFlightState
from belief.atgm_run import AtgmRunState
from belief.attack_run import AttackRunState
from belief.attention import AttentionArea
from belief.audio_client import AudioAdapterError
from belief.brain_client import BrainLayerClient
from belief.contacts import ContactStore
from belief.crew_console import CONFIG_ERROR_LINE, CrewConsole
from belief.crew_state import CrewState
from belief.effector_engine import (
    EFFECTOR_SEQUENCE_STEP_DELAY_S,
    EffectorTrigger,
)
from belief.effector_registry import EffectorDef, PolledSet, RegistryError
from belief.effector_sequences import (
    EffectorTable,
    SwitchRow,
    WaitRow,
    make_effector_table,
)
from belief.mission_phase import (
    CompactRoutePoint,
    MissionPhaseTracker,
    MissionUnderstandingData,
)
from belief.mode1_switch_hold import hold_table_queued as mode1_hold_table_queued
from belief.optic_policy import BoundedSightLook
from belief.sight_effector import GuidanceUnitState
from belief.tasks import TaskStore
from body import (
    DEFAULT_SPEECH_LOG_PATH,
    LOOK_DIRECTION_FOV_HALF_DEG,
    MISSION_START_RESOLVE_FALLBACK_S,
    ConsolePerceptionRunner,
    _active_gaze,
    _apply_active_gaze,
    _build_sources,
    _commanded_or_default_sector,
    _log_live_los_coverage_summary,
    _parse_mission_clock_dict,
    _poll_transcripts,
    _render_eyesight_frame,
    _render_pov_frame,
    _resolve_active_gaze,
    _resolve_sector_scan,
    _resolve_speech_log_path,
    _resolve_sun_elevation_deg,
    _run_crew_text_poll_loop,
    _run_crew_text_repl,
    _search_sweep,
    _sight_in_regard_sweep,
    _sight_out_of_regard_sweep,
    _sight_point_sweep,
    _speech_log_sink,
    _split_sector_by_regard,
    _to_body_relative_steps,
    _warm_brain_when_due,
    _warn_live_los_coverage_gap_once,
    main,
)
from dcs_coords import dcs_to_wgs84
from mission_memory.admission import FiredOnTracker, LostContactTracker
from mission_memory.store import MissionMemory
from perception import association
from perception.forest import ForestOcclusion
from perception.gaze import (
    FREE_SCAN_PLAN,
    SIGHT_AHEAD_LEGS,
    SIGHT_AHEAD_WINDOW_DWELL_S,
    SIGHT_SECTOR_WEDGE_DEG,
    ScanPlan,
    gaze_at,
)
from perception.geometry import GeoPosition, body_relative_direction
from perception.hybrid_source import SOURCE_PETROVICH_DETECTION_ASSOCIATED
from perception.light_level import (
    MISSION_CLOCK_MAX_AGE_S,
    SIGHT_FULL_DARK_SUN_ELEV_DEG,
    sun_elevation_deg,
)
from perception.naked_eye_source import NakedEyePerceptionSource
from perception.optics import (
    BINOCULAR_OPTIC,
    SIGHT_NARROW_OPTIC,
    SIGHT_WIDE_OPTIC,
    UNAIDED_OPTIC,
    Optic,
)
from perception.source import (
    DerivedWorldPosition,
    Observation,
    OwnshipState,
    RelativeDirection,
)
from rules.actions import ACTION_NAMESPACES, ActionContext
from rules.engine import RuleSet, run_rule
from rules.loader import DEFAULT_RULES_DIR
from rules.sandbox import RuleSandbox
from store.writer import open_for_build

#: The aircraft the shipped sequences are written for (BL-18).
AIRCRAFT = "Mi-24P"


def _telemetry_dict() -> dict[str, Any]:
    return {
        "dcs_model_time_s": 200.0,
        "position_x_m": 5000.0,
        "position_y_m": 400.0,
        "position_z_m": 8000.0,
        "heading_true_rad": 0.0,
        "pitch_rad": 0.0,
        "bank_rad": 0.0,
        "altitude_msl_m": 350.0,
        "altitude_agl_m": 350.0,
        "aircraft_type": "Mi-24P",
    }


class FakeAircraftClient:
    def __init__(self, telemetry: dict[str, Any] | None) -> None:
        self._telemetry = telemetry
        #: Every `hour, fov_half_deg` pair `ConsolePerceptionRunner.run_once`
        #: has pushed, in order, for tests that want to assert on it.
        self.look_direction_pushes: list[tuple[int, int]] = []
        #: Every `(seq, points)` pair `_resolve_expected_area_checks` has
        #: pushed, in order; `None` means "no probe points command pushed
        #: yet".
        self.probe_points_pushes: list[tuple[int, list[list[int]]]] = []
        #: What `get_line_of_sight_latest` answers -- `None` (the
        #: default) until a test sets it directly.
        self.line_of_sight_latest: dict[str, Any] | None = None

    def get_telemetry_latest(self) -> dict[str, Any] | None:
        return self._telemetry

    def get_line_of_sight_latest(self) -> dict[str, Any] | None:
        return self.line_of_sight_latest

    def post_look_direction(self, hour: int, fov_half_deg: int) -> None:
        self.look_direction_pushes.append((hour, fov_half_deg))

    def post_probe_points(self, seq: int, points: list[tuple[int, int]]) -> None:
        self.probe_points_pushes.append((seq, [list(point) for point in points]))


class FakeSource:
    def __init__(self, observations: list[Observation]) -> None:
        self._observations = observations
        self.reset_count = 0

    def reset_for_new_mission(self) -> None:
        self.reset_count += 1

    def poll(self, now_sim: float, ownship_state: OwnshipState) -> list[Observation]:
        return self._observations


def _make_observation(
    ownship: OwnshipState,
    *,
    id: str = "OBS_1",
    source: str = "proxy_heuristic",
    classification_raw: str = "BMP",
    bearing_deg: float = 32.0,
    range_m: float = 3100.0,
    relative_direction: RelativeDirection | None = None,
) -> Observation:
    """`bearing_deg`/`range_m` default to one shared position -- a caller
    that needs a spatially *distinct* percept (not ambiguous against an
    existing contact's gate) can say so explicitly, rather than relying on
    every other observation in a test happening to share this fixture's
    one default position."""
    return Observation(
        id=id,
        contact_id=None,
        t_sim=ownship.t_sim,
        t_wall=0.0,
        source=source,
        classification_raw=classification_raw,
        bearing_deg=bearing_deg,
        range_m=range_m,
        ownship_at_observation=ownship,
        derived_world_position=None,
        provenance="test",
        relative_direction=relative_direction,
    )


def test_console_runner_returns_empty_when_no_telemetry_yet() -> None:
    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(None),  # type: ignore[arg-type]
        sources=[FakeSource([])],
    )

    assert runner.run_once() == []
    assert runner.store.contacts == []


def test_console_runner_ingests_observations_into_its_store() -> None:
    telemetry = _telemetry_dict()
    ownship = OwnshipState.from_telemetry_dict(telemetry)
    observations = [_make_observation(ownship)]

    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(telemetry),  # type: ignore[arg-type]
        sources=[FakeSource(observations)],
    )

    returned = runner.run_once()

    assert returned == observations
    assert len(runner.store.contacts) == 1
    assert len(runner.store.observations) == 1


def test_console_runner_ingests_nothing_while_on_the_ground() -> None:
    """No source is polled this tick, so nothing is ingested -- a source
    producing an observation this poll is simply never asked."""
    telemetry = {**_telemetry_dict(), "altitude_agl_m": 5.0}
    ownship = OwnshipState.from_telemetry_dict(telemetry)
    observations = [_make_observation(ownship)]

    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(telemetry),  # type: ignore[arg-type]
        sources=[FakeSource(observations)],
    )

    returned = runner.run_once()

    assert returned == []
    assert runner.store.contacts == []
    assert runner.store.observations == {}


def test_console_runner_existing_belief_decays_but_is_not_wiped_on_the_ground() -> None:
    """Existing belief is kept while on the ground -- `self.store.tick`
    still runs unconditionally (it is the mechanism that ages/decays a
    contact), only *new* observations stop. A contact already in the
    store before a ground poll is still there after it."""
    airborne_telemetry = _telemetry_dict()
    ownship = OwnshipState.from_telemetry_dict(airborne_telemetry)
    store = ContactStore()
    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(airborne_telemetry),  # type: ignore[arg-type]
        sources=[FakeSource([_make_observation(ownship)])],
        store=store,
    )
    runner.run_once()
    assert len(store.contacts) == 1

    ground_telemetry = {**_telemetry_dict(), "altitude_agl_m": 5.0}
    runner.aircraft_client._telemetry = ground_telemetry  # type: ignore[attr-defined]
    runner.sources = [FakeSource([])]
    runner.run_once()

    assert len(store.contacts) == 1


def test_console_runner_resumes_ingesting_once_above_the_ground_threshold() -> None:
    ground_telemetry = {**_telemetry_dict(), "altitude_agl_m": 5.0}
    airborne_telemetry = {**_telemetry_dict(), "altitude_agl_m": 500.0}
    ownship = OwnshipState.from_telemetry_dict(airborne_telemetry)
    source = FakeSource([_make_observation(ownship)])

    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(ground_telemetry),  # type: ignore[arg-type]
        sources=[source],
    )
    runner.run_once()
    assert runner.store.contacts == []

    runner.aircraft_client._telemetry = airborne_telemetry  # type: ignore[attr-defined]
    runner.run_once()

    assert len(runner.store.contacts) == 1


def test_console_runner_reuses_a_store_across_calls() -> None:
    # Mirrors how main() drives a fixed ContactStore across the whole poll
    # loop -- the same object accumulates contacts/observations poll over
    # poll, it is not rebuilt each run_once() call.
    telemetry = _telemetry_dict()
    ownship = OwnshipState.from_telemetry_dict(telemetry)
    store = ContactStore()
    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(telemetry),  # type: ignore[arg-type]
        sources=[FakeSource([_make_observation(ownship, id="OBS_1")])],
        store=store,
    )

    runner.run_once()
    runner.sources = [FakeSource([_make_observation(ownship, id="OBS_2")])]
    runner.run_once()

    assert len(store.observations) == 2


def test_console_runner_tracks_last_t_sim_for_the_repl() -> None:
    # main()'s REPL thread reads `last_t_sim` as `now_sim` for whatever
    # console command the operator just typed -- unset until the first
    # successful poll, then updated every poll after.
    telemetry = _telemetry_dict()
    ownship = OwnshipState.from_telemetry_dict(telemetry)

    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(None),  # type: ignore[arg-type]
        sources=[FakeSource([])],
    )
    assert runner.last_t_sim is None

    runner.aircraft_client = FakeAircraftClient(telemetry)  # type: ignore[assignment]
    runner.run_once()

    assert runner.last_t_sim == ownship.t_sim


def test_console_runner_group_trace_sink_defaults_to_none_and_is_a_true_noop() -> None:
    """`--group-trace`: `group_trace_sink` defaults to `None`, and
    `run_once` must not fail passing it straight through to
    `ContactStore.tick`."""
    telemetry = _telemetry_dict()
    ownship = OwnshipState.from_telemetry_dict(telemetry)

    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(telemetry),  # type: ignore[arg-type]
        sources=[FakeSource([_make_observation(ownship)])],
    )

    runner.run_once()

    assert runner.group_trace_sink is None


def test_console_runner_threads_group_trace_sink_into_store_tick() -> None:
    """`run_once` must pass its own `group_trace_sink` field to `self.
    store.tick`'s `group_trace_sink` keyword, not drop it on the floor --
    the one line this wiring actually adds. Spies on `ContactStore.tick`
    rather than engineering a real cluster-resolution scenario (`tests/
    test_groups.py` already owns that geometry), since what this module is
    responsible for is the plumbing, not `GroupStore.reconcile`'s own
    logic."""
    telemetry = _telemetry_dict()
    ownship = OwnshipState.from_telemetry_dict(telemetry)
    received: list[Any] = []

    def fake_sink(record: Any) -> None:
        received.append(record)

    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(telemetry),  # type: ignore[arg-type]
        sources=[FakeSource([_make_observation(ownship)])],
        group_trace_sink=fake_sink,
    )
    original_tick = runner.store.tick
    tick_kwargs: list[Any] = []

    def spying_tick(*args: Any, **kwargs: Any) -> None:
        tick_kwargs.append(kwargs.get("group_trace_sink"))
        original_tick(*args, **kwargs)

    runner.store.tick = spying_tick  # type: ignore[method-assign]

    runner.run_once()

    assert tick_kwargs == [fake_sink]


def test_console_runner_run_once_updates_scan_plan() -> None:
    telemetry = _telemetry_dict()
    ownship = OwnshipState.from_telemetry_dict(telemetry)
    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(telemetry),  # type: ignore[arg-type]
        sources=[FakeSource([])],
    )
    assert runner.scan_plan == FREE_SCAN_PLAN

    runner.tasks.create(
        "scan_area",
        AttentionArea(
            id="AREA_1",
            center=GeoPosition(x=0.0, z=0.0, alt_m=0.0),
            radius_m=None,
            level="watch",
            source="scan_area",
            relative_sector="right",
        ),
        created_sim=ownship.t_sim,
        deadline_sim=ownship.t_sim + 60.0,
        reason="test",
    )
    runner.run_once()

    assert runner.scan_plan == ScanPlan(
        commanded_sector="right", command_t_sim=ownship.t_sim
    )


def test_console_runner_prints_a_periodic_contact_count_line() -> None:
    telemetry = _telemetry_dict()
    ownship = OwnshipState.from_telemetry_dict(telemetry)
    output = io.StringIO()

    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(telemetry),  # type: ignore[arg-type]
        sources=[FakeSource([_make_observation(ownship)])],
        output=output,
    )

    runner.run_once()

    assert "contacts=1" in output.getvalue()
    assert "observations=1" in output.getvalue()


# --- mission_phase_tracker threading through run_once ------------------------


def test_console_runner_updates_mission_phase_tracker_on_the_poll_thread() -> None:
    """`run_once` calls `mission_phase_tracker.update()` with ownship's
    position on every poll, when a tracker is configured -- the only place
    this field is ever mutated. (Only the per-mission route/reading path
    builds one in production; this test constructs it directly.)"""
    telemetry = _telemetry_dict()  # position_x_m=5000.0, position_z_m=8000.0
    data = MissionUnderstandingData(
        phases=(),
        route=(
            CompactRoutePoint(
                index=0,
                x=5000.0,
                y=8000.0,
                place_name=None,
                epistemic_status="FACT",
                basis=(),
            ),
        ),
    )
    tracker = MissionPhaseTracker(data=data)
    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(telemetry),  # type: ignore[arg-type]
        sources=[FakeSource([])],
        mission_phase_tracker=tracker,
    )

    assert tracker.last_reached_waypoint_index == -1
    runner.run_once()
    assert tracker.last_reached_waypoint_index == 0


def test_console_runner_without_mission_phase_tracker_is_a_no_op() -> None:
    telemetry = _telemetry_dict()
    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(telemetry),  # type: ignore[arg-type]
        sources=[FakeSource([])],
    )
    assert runner.mission_phase_tracker is None
    runner.run_once()
    assert runner.mission_phase_tracker is None


# --- Real sqlite3.Connection across the crew-text poll thread boundary ------
#
# Every other test in this module (and in test_naked_eye_source.py /
# test_visibility.py) monkeypatches `visibility.line_of_sight_clear`, so
# `store.reader.sample_grid` is never actually called against a real
# connection -- so a thread-affinity bug (`sqlite3.ProgrammingError: SQLite
# objects created in a thread can only be used in that same thread`) would
# go uncaught. This section builds a real (empty-grid) world-model
# `.sqlite` with world-model's own `store.writer.open_for_build`, drives it
# through the actual `_run_crew_text_poll_loop` `main()` uses on a real
# background thread, and lets `NakedEyePerceptionSource` genuinely reach
# `line_of_sight_clear` -> `sample_grid` -> a real sqlite query on that
# thread. (`test_crew_text_poll_loop_logs_the_coverage_summary_in_its_
# finally_block` below drives the same real sqlite3.Connection/thread
# combination to completion.)


def _console_telemetry_dict() -> dict[str, Any]:
    return {
        "dcs_model_time_s": 200.0,
        "position_x_m": 0.0,
        "position_y_m": 500.0,
        "position_z_m": 0.0,
        "heading_true_rad": 0.0,
        "pitch_rad": 0.0,
        "bank_rad": 0.0,
        "altitude_msl_m": 500.0,
        "altitude_agl_m": 500.0,
        "aircraft_type": "Mi-24P",
    }


def _t72_world_object() -> dict[str, Any]:
    # association.wgs84_to_dcs is monkeypatched to identity below, so
    # lat_deg/lon_deg pass straight through as x/z (mirrors
    # test_naked_eye_source.py's own fixture posture) -- 500 m dead ahead of
    # the ownship above, well within a T-72's naked-eye range threshold
    # (~3500 m) and FOV. `unit_name` is the live-LOS join key -- it lets
    # `FakeConsoleAircraftClient.get_line_of_sight_latest` below mark it
    # clear so the fail-closed gate admits it.
    return {
        "object_id": 1,
        "object_type": "t-72",
        "coalition": 1.0,
        "lat_deg": 500.0,
        "lon_deg": 0.0,
        "altitude_m": 500.0,
        "heading_true_rad": 0.0,
        "is_ownship": False,
        "unit_name": "unit_1",
    }


def _t72_world_object_no_live_verdict() -> dict[str, Any]:
    """Same geometry as `_t72_world_object` but with no `unit_name` at
    all (`test_naked_eye_source.py`'s own `unit_name=None` escape hatch)
    -- `FakeConsoleAircraftClient.get_line_of_sight_latest` then has no
    join key for this object, so the candidate reaches gate 4 with
    `live_los_clear is None` and is rejected fail-closed, incrementing
    `LiveLosCoverage.no_verdict`. Exists for the coverage-logging tests
    below, which need a real poll to actually produce a coverage gap."""
    return {**_t72_world_object(), "unit_name": None}


class FakeConsoleAircraftClient:
    """Duck-typed `AircraftLayerClient` covering everything `_build_sources`'
    two concrete tiers call: telemetry (both tiers), world objects (both
    tiers), and Petrovich's HelperAI indication (Hybrid only -- returning
    `None` here means Hybrid stays silent, only NakedEye is exercised).

    `get_line_of_sight_latest` synthesizes a working live-LOS join by
    default (fail-closed LOS gate) -- see `test_naked_eye_source.py`'s
    `FakeAircraftClient` for the full reasoning (duplicated here rather
    than shared)."""

    def __init__(
        self, telemetry: dict[str, Any], world_objects: dict[str, Any]
    ) -> None:
        self._telemetry = telemetry
        self._world_objects = world_objects
        #: `None` (the default) means no `onSimulationStart` has fired, same
        #: "not an error" empty-cache posture as a real
        #: `MissionStartCache`. Tests that exercise `_check_for_new_mission`'s
        #: wiring mutate this directly between/before driving the poll loop.
        self.mission_start_sequence: int | None = None
        #: The `theatre` field of the next `get_mission_start_latest` event,
        #: `None` by default (for tests that do not care about theatre
        #: switching).
        self.mission_start_theatre: str | None = None
        #: Every `write_cockpit_switch` call this fake has recorded, oldest
        #: first.
        self.cockpit_switch_writes: list[tuple[int, int, float]] = []
        #: The single ground-truth store both read paths serve from,
        #: string-arg-keyed exactly as the real wire carries it
        #: (`{"960": 1.0}`, not a named `{"ready_lamp": True}`). `read_args`
        #: (the engine's one-shot read) filters this down to the requested
        #: args; `get_watched_args_latest` (the continuous feed) serves it
        #: whole, once `set_watch_args` has installed a `watch_id`. Starts
        #: empty -- the ordinary pre-first-sample state (an empty map means
        #: "every arg unknown" to every consumer here).
        self.raw_args: dict[str, float] = {}
        #: The fake mission clock (`get_firing_latest`); local noon, running.
        self.mission_clock_abs_time_s = 43200.0
        self.mission_clock_paused = False
        self.mission_clock_missing = False
        #: Every `set_watch_args` call's `(watch_id, args)`, oldest first;
        #: `_watch_id_installed` is the latest one, which
        #: `get_watched_args_latest` echoes back as confirmation.
        self.watch_args_calls: list[tuple[str, list[int]]] = []
        self._watch_id_installed: str | None = None
        #: Every `read_args` request's own `args` list, oldest first;
        #: `fail_read_args` makes the next (and every subsequent, until
        #: cleared) call raise `AircraftLayerError`, simulating a down
        #: aircraft layer for the engine's one-shot read.
        self.read_args_calls: list[list[int]] = []
        self.fail_read_args = False
        #: `[[BL-B80]]` -- every `write_sight_target` call this fake has
        #: recorded, oldest first.
        self.sight_target_writes: list[tuple[float, float, float, float, float]] = []
        #: `[[BL-B80]]` -- `None` (the default) means no `GET /
        #: sight_servo/latest` sample has arrived yet.
        self.sight_servo_state: dict[str, Any] | None = None
        #: `None` (the default) means no `GET /spu8/state` sample has
        #: arrived yet, same "not an error" posture as every other `get_*`
        #: default on this fake. A test exercising `drain_config_error`'s
        #: intercom gate drives this directly, the same way `raw_args` is
        #: driven.
        self.spu8_state: dict[str, Any] | None = None
        #: Mode 2 -- `None` (the default) means no `GET
        #: /ai_pilot_wheel/latest` sample has arrived yet, same "not an
        #: error" posture as `sight_servo_state` above.
        self.ai_pilot_wheel_state: dict[str, Any] | None = None
        #: Counts every `get_spu8_state_latest` call, so a test can assert
        #: the per-poll GET only fires while `config_error_pending` is
        #: actually set.
        self.spu8_state_requests = 0
        #: Mode 1 -- `None` (the default) means no `GET /
        #: flight_control/latest` sample has arrived yet, same "not an
        #: error" posture as `ai_pilot_wheel_state` above.
        self.flight_control_state: dict[str, Any] | None = None
        #: Every `write_flight_control` call this fake has recorded, oldest
        #: first, same shape as `sight_target_writes`.
        self.flight_control_writes: list[
            tuple[int, str, dict[str, float], dict[str, object] | None]
        ] = []
        #: `None` (the default) means no `GET /flight_desired/latest`
        #: sample has arrived yet, same "not an error" posture as
        #: `flight_control_state` above. `flight_lease_writes` is every
        #: `write_flight_lease` call this fake has recorded, oldest
        #: first, same shape as `flight_control_writes`.
        self.flight_desired_state: dict[str, Any] | None = None
        self.flight_lease_writes: list[tuple[int, dict[str, float]]] = []
        #: Every `write_reset` call this fake has recorded, oldest first.
        #: No test here exercises the reset-confirmation gate itself (that
        #: is `test_body_command_reset.py`'s own job) -- this fake's own
        #: `flight_control_state`/`ai_pilot_wheel_state` defaults mean
        #: `_resolve_command_reset` never confirms for any test that does
        #: not set either one, which is harmless here: no test in this file
        #: asserts on `flight_control_writes`/an AI-pilot-goal send having
        #: actually occurred through the real poll loop. The method must
        #: exist: the real poll loop calls `_resolve_command_reset`
        #: unconditionally, and an `AttributeError` would silently kill the
        #: poll-loop thread every test here drives.
        self.reset_writes: list[int] = []

    def get_telemetry_latest(self) -> dict[str, Any] | None:
        return self._telemetry

    def get_world_objects_latest(self) -> dict[str, Any] | None:
        if "dcs_model_time_s" in self._world_objects:
            return self._world_objects
        return {**self._world_objects, "dcs_model_time_s": 0.0}

    def get_unit_velocity_latest(self) -> dict[str, Any] | None:
        return None

    def get_line_of_sight_latest(self) -> dict[str, Any] | None:
        objects = self._world_objects.get("objects", [])
        verdicts: dict[str, Any] = {}
        for obj in objects:
            name = obj.get("unit_name")
            if isinstance(name, str):
                verdicts[name] = {"building_clear": True, "terrain_clear": True}
        return {
            "dcs_model_time_s": self._world_objects.get("dcs_model_time_s", 0.0),
            "hour_used": None,
            "fov_half_deg_used": None,
            "verdicts": verdicts,
        }

    def get_firing_latest(self) -> dict[str, Any]:
        # Nobody-firing default, same reasoning as
        # `test_naked_eye_source.py`'s `FakeAircraftClient.get_firing_latest`.
        #
        # `mission_clock` is a fixed, comfortably daylight local-noon sample
        # (2020-06-01, at `abs_time_s=43200.0`, noon) rather than absent: an
        # absent/unreadable mission clock forces every optic's light factor
        # to full dark (`body._resolve_sun_elevation_deg`), which would
        # silently blind every naked-eye test driven through the real poll
        # loop in this file -- none of them are about light level, so they
        # always get a readable, bright mission clock.
        #
        # The clock runs (0.1 s per read) unless `mission_clock_paused`:
        # `MISSION_START` waits for a running clock (BL-B184).
        if not self.mission_clock_paused:
            self.mission_clock_abs_time_s += 0.1
        firing: dict[str, Any] = {
            "dcs_model_time_s": self._world_objects.get("dcs_model_time_s", 0.0),
            "received_wall_clock_s": 0.0,
            "active": {},
            "mission_clock": {
                "abs_time_s": self.mission_clock_abs_time_s,
                "year": 2020,
                "month": 6,
                "day": 1,
            },
        }
        if self.mission_clock_missing:
            del firing["mission_clock"]
        return firing

    def post_look_direction(self, hour: int, fov_half_deg: int) -> None:
        pass

    def post_probe_points(self, seq: int, points: list[tuple[int, int]]) -> None:
        pass

    def get_mission_start_latest(self) -> dict[str, Any] | None:
        if self.mission_start_sequence is None:
            return None
        return {
            "sequence": self.mission_start_sequence,
            "theatre": self.mission_start_theatre,
            "received_wall_clock_s": 0.0,
        }

    def post_screen_message(self, text: str) -> None:
        pass

    def get_flight_roster_latest(self) -> dict[str, Any] | None:
        return None

    def get_petrovich_indication_latest(self) -> dict[str, Any] | None:
        return None

    def get_watched_args_latest(self) -> dict[str, Any] | None:
        # `None` until this fake's `set_watch_args` has been called at
        # least once (the real poll loop calls it on its own first poll,
        # same as production), same "not an error" startup posture as every
        # other `get_*` default on this fake.
        if self._watch_id_installed is None:
            return None
        return {
            "t": 0.0,
            "received_wall_clock_s": 0.0,
            "watch_id": self._watch_id_installed,
            "args": dict(self.raw_args),
        }

    def set_watch_args(self, watch_id: str, args: list[int]) -> None:
        self.watch_args_calls.append((watch_id, list(args)))
        self._watch_id_installed = watch_id

    def read_args(self, args: list[int]) -> dict[str, float]:
        self.read_args_calls.append(list(args))
        if self.fail_read_args:
            raise AircraftLayerError("simulated read_args failure")
        return {
            str(arg): self.raw_args[str(arg)]
            for arg in args
            if str(arg) in self.raw_args
        }

    def write_cockpit_switch(self, device: int, cmd: int, value: float) -> None:
        # Recorded rather than a true no-op, so a test can assert on the
        # guidance-unit power-up sequence's actual writes.
        self.cockpit_switch_writes.append((device, cmd, value))

    def write_sight_target(
        self,
        goal_az_deg: float,
        goal_el_deg: float,
        goal_rate_az_deg_s: float,
        goal_rate_el_deg_s: float,
        t_sim: float,
    ) -> None:
        # `[[BL-B80]]` -- recorded rather than a true no-op, same reason
        # as `write_cockpit_switch` above.
        self.sight_target_writes.append(
            (goal_az_deg, goal_el_deg, goal_rate_az_deg_s, goal_rate_el_deg_s, t_sim)
        )

    def get_sight_servo_latest(self) -> dict[str, Any] | None:
        return self.sight_servo_state

    def get_spu8_state_latest(self) -> dict[str, Any] | None:
        self.spu8_state_requests += 1
        return self.spu8_state

    def get_ai_pilot_wheel_latest(self) -> dict[str, Any] | None:
        return self.ai_pilot_wheel_state

    def get_flight_control_latest(self) -> dict[str, Any] | None:
        return self.flight_control_state

    def get_flight_desired_latest(self) -> dict[str, Any] | None:
        # `None` (the default) means no `GET /flight_desired/latest`
        # sample has arrived yet, same "not an error" posture as
        # `flight_control_state` above. No test in this file sets this
        # or asserts on `flight_lease_writes`.
        return self.flight_desired_state

    def get_payload_latest(self) -> dict[str, Any] | None:
        # Mode 2 -- `None` (the default) means no `GET /payload/latest`
        # sample has arrived yet, same "not an error" posture as
        # `ai_pilot_wheel_state`/`flight_control_state` above.
        return None

    def write_flight_control(
        self,
        seq: int,
        cmd: str,
        limits: dict[str, float],
        goal: dict[str, object] | None,
    ) -> None:
        self.flight_control_writes.append((seq, cmd, limits, goal))

    def write_flight_lease(self, epoch: int, limits: dict[str, float]) -> None:
        self.flight_lease_writes.append((epoch, limits))

    def write_reset(self, epoch: int) -> None:
        self.reset_writes.append(epoch)


_FIXTURE_CONFIG_DIR = Path(__file__).parent / "fixtures" / "effector_config"
PETROVICH_ROLE = "copilot"


def _fixture_effector_config() -> tuple[
    dict[tuple[str, str, str], EffectorTable], dict[str, EffectorDef]
]:
    """Frozen cockpit payloads keep loop tests independent of shipped rule edits."""
    registries, had_errors, _polled = body_module._load_effector_config(
        _FIXTURE_CONFIG_DIR
    )
    assert not had_errors, "the fixture effector config has load errors"
    registry = registries["mi-24p"]
    rows_by_binding = {
        ("Mi-24P", "copilot", "observ-off"): ([SwitchRow("observ", "off", "")], None),
        ("Mi-24P", "copilot", "observ-on"): ([SwitchRow("observ", "on", "")], None),
        ("Mi-24P", "copilot", "takeoff"): (
            [
                SwitchRow("missile_power", "on", ""),
                SwitchRow("cplr_distr", "on", ""),
                SwitchRow("sight_power", "on", ""),
                SwitchRow("scho_pwr_b1", "on", ""),
            ],
            None,
        ),
        ("Mi-24P", "copilot", "weapons-arm"): (
            [SwitchRow("weapon_safety", "armed", "")],
            None,
        ),
        ("Mi-24P", "copilot", "weapons-safe"): (
            [SwitchRow("weapon_safety", "safe", "")],
            None,
        ),
        ("Mi-24P", "copilot", "mission-start-in-air"): (
            [
                SwitchRow("rwr_signal", "off", ""),
                SwitchRow("sight_grid_brightness", "third", ""),
                SwitchRow("intercom_1", "on", ""),
                SwitchRow("intercom_2", "on", ""),
            ],
            None,
        ),
    }
    tables = {
        key: make_effector_table(rows, step, "fixture.lua", registry)
        for key, (rows, step) in rows_by_binding.items()
    }
    return tables, registry


def _bind_effector_tables(
    runner: ConsolePerceptionRunner,
    console: CrewConsole,
    tables: dict[tuple[str, str, str], EffectorTable],
) -> None:
    def dispatch(trigger: str, role: str) -> tuple[list[str], bool]:
        config = runner.aircraft_config
        if config is not None:
            table = tables.get((config.type_name, role, trigger))
            if table is not None:
                console.queue_effector_table(
                    replace(table, origin=EffectorTrigger(trigger))
                )
        return [], False

    console.trigger_rule_runner = dispatch


@pytest.fixture(autouse=True)
def _identity_wgs84_to_dcs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        association, "wgs84_to_dcs", lambda theatre, lat, lon: (lat, lon)
    )


def test_build_sources_wires_a_forest_occlusion_when_requested() -> None:
    """`forest_occlusion=True` constructs one `ForestOcclusion` against the
    same `world_model_conn`/`theatre` `_build_sources` already received,
    and wires it into `NakedEyePerceptionSource` only (the scope/hybrid
    channel has no geometric gate chain for it to join, same reasoning as
    `trace_sink`)."""
    aircraft_client = FakeConsoleAircraftClient({}, {})
    conn = sqlite3.connect(":memory:")

    sources = _build_sources(
        aircraft_client,
        "Syria",
        conn,
        emit_mode="on_change",
        forest_occlusion=True,
    )

    naked_eye = next(s for s in sources if isinstance(s, NakedEyePerceptionSource))
    assert isinstance(naked_eye.forest, ForestOcclusion)
    assert naked_eye.forest.conn is conn
    assert naked_eye.forest.theatre == "Syria"


def test_build_sources_forest_defaults_off() -> None:
    """Omitting `forest_occlusion` entirely (the default) must be a true
    no-op, same contract as every other additive flag in this module."""
    aircraft_client = FakeConsoleAircraftClient({}, {})
    conn = sqlite3.connect(":memory:")

    sources = _build_sources(aircraft_client, "Syria", conn, emit_mode="on_change")

    naked_eye = next(s for s in sources if isinstance(s, NakedEyePerceptionSource))
    assert naked_eye.forest is None


# --- The REPL thread must not read enrichment through the poll thread's
# `sqlite3.Connection` -------------------------------------------------------
#
# `ConsolePerceptionRunner.enrichment` is built on the poll thread and holds
# that thread's `world_model_conn`. A REPL that copied it straight into its
# own `enrichment` field would make any enrichment-aware command run from
# the REPL thread query the poll thread's connection and raise
# `sqlite3.ProgrammingError`. `_run_crew_text_repl` builds its own
# thread-local connection instead -- see its own docstring.


def test_crew_text_repl_thread_reading_enrichment_does_not_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    aircraft_client = FakeConsoleAircraftClient(
        _console_telemetry_dict(), {"objects": [_t72_world_object()]}
    )
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    output = io.StringIO()
    crew_console = CrewConsole(
        store=runner.store, output=output, aircraft_client=aircraft_client
    )
    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            10.0,
            stop_event,
        ),
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_ownship_state is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert runner.last_ownship_state is not None  # poll completed once

        # The real naked-eye pipeline's first-ever contact in a fresh store
        # is deterministically "CONTACT_1" (same numbering the mock-flight
        # fixture test relies on). `status`/`watch` are both enrichment-
        # reading report commands (`tests/test_crew_console.py` uses the
        # same two tokens for the same reason).
        monkeypatch.setattr(
            "sys.stdin", io.StringIO("status CONTACT_1\nwatch CONTACT_1\n")
        )

        # If this REPL thread ever reads the poll thread's connection
        # (the pre-fix `--console` bug class), this raises
        # sqlite3.ProgrammingError on a different thread than opened it.
        _run_crew_text_repl(runner, crew_console)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert output.getvalue().strip() != ""


def test_console_runner_reprojects_relative_areas_before_ingest() -> None:
    # `run_once` must re-project every ownship-anchored area onto *this*
    # tick's telemetry before ingesting/ticking contacts, so a scan area
    # actually tracks the nose rather than lagging one poll behind.
    telemetry = _telemetry_dict()  # heading_true_rad=0.0, x=5000.0, z=8000.0
    ownship = OwnshipState.from_telemetry_dict(telemetry)
    store = ContactStore()
    area = store.add_area(
        center=GeoPosition(x=0.0, z=0.0, alt_m=0.0),
        radius_m=5000.0,
        level="watch",
        source="scan_area",
        relative_sector="ahead",
    )
    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(telemetry),  # type: ignore[arg-type]
        sources=[FakeSource([_make_observation(ownship)])],
        store=store,
    )

    runner.run_once()

    projected = next(a for a in store.areas if a.id == area.id)
    assert projected.center == GeoPosition(
        x=ownship.x, z=ownship.z, alt_m=ownship.alt_m
    )
    assert projected.wedge_deg == (0.0, 30.0)


# -- _search_sweep / _split_sector_by_regard / _commanded_or_default_sector
# / _sight_in_regard_sweep / _sight_out_of_regard_sweep ---------------------


def _ownship_for_search(
    *,
    alt_agl_m: float = 120.0,
    pitch_deg: float = 0.0,
    bank_deg: float = 0.0,
    t_sim: float = 0.0,
) -> OwnshipState:
    return OwnshipState(
        t_sim=t_sim,
        x=0.0,
        z=0.0,
        alt_m=500.0,
        heading_true_deg=0.0,
        pitch_deg=pitch_deg,
        bank_deg=bank_deg,
        alt_agl_m=alt_agl_m,
    )


def test_search_sweep_is_empty_for_a_free_scan() -> None:
    assert _search_sweep(FREE_SCAN_PLAN, _ownship_for_search()) == []


def test_search_sweep_is_centred_on_the_commanded_sectors_own_centre() -> None:
    """Each sector sweeps around its own centre, not 0 deg (dead ahead):
    `search_pattern` takes the centre this function unpacks. `left`'s own
    centre is -60 deg (`SECTOR_WEDGE_DEG`)."""
    plan = ScanPlan(commanded_sector="left", command_t_sim=0.0)
    pattern = _search_sweep(plan, _ownship_for_search())
    azimuths = [azimuth for azimuth, _ in pattern]
    # Every step sits near -60 (the sector's own 15 deg half-width,
    # `MAX_SEARCH_SECTOR_HALF_WIDTH_DEG`), never near 0 (dead ahead) --
    # the defect this fix closes would have centred this sweep on 0.0.
    assert all(-75.0 <= azimuth <= -45.0 for azimuth in azimuths)
    assert all(azimuth < -10.0 for azimuth in azimuths)


def test_search_sweep_ahead_is_unchanged_by_the_centre_fix() -> None:
    """`ahead`'s own centre is 0 deg, so this is the one sector the
    pre-existing defect was harmless for -- the fix is a true no-op here."""
    plan = ScanPlan(commanded_sector="ahead", command_t_sim=0.0)
    pattern = _search_sweep(plan, _ownship_for_search())
    azimuths = [azimuth for azimuth, _ in pattern]
    assert all(-15.0 <= azimuth <= 15.0 for azimuth in azimuths)


class TestSplitSectorByRegard:
    """Pure geometry, worked against `SECTOR_WEDGE_DEG` and
    `regard_half_deg=60.0`."""

    def test_ahead_is_fully_inside_regard(self) -> None:
        in_span, out_spans = _split_sector_by_regard(0.0, 30.0, 60.0)
        assert in_span == (0.0, 30.0)
        assert out_spans == []

    def test_left_splits_into_one_in_span_and_one_out_span(self) -> None:
        in_span, out_spans = _split_sector_by_regard(-60.0, 30.0, 60.0)
        assert in_span == (-45.0, 15.0)
        assert out_spans == [(-75.0, 15.0)]

    def test_right_splits_into_one_in_span_and_one_out_span(self) -> None:
        in_span, out_spans = _split_sector_by_regard(60.0, 30.0, 60.0)
        assert in_span == (45.0, 15.0)
        assert out_spans == [(75.0, 15.0)]

    def test_full_splits_into_one_in_span_and_two_out_spans(self) -> None:
        in_span, out_spans = _split_sector_by_regard(0.0, 90.0, 60.0)
        assert in_span == (0.0, 60.0)
        assert out_spans == [(-75.0, 15.0), (75.0, 15.0)]

    def test_a_span_entirely_outside_regard_has_no_in_span(self) -> None:
        in_span, out_spans = _split_sector_by_regard(90.0, 10.0, 60.0)
        assert in_span is None
        assert out_spans == [(90.0, 10.0)]


class TestCommandedOrDefaultSector:
    def test_a_commanded_sector_is_respected_at_its_own_width(self) -> None:
        """`left`'s own 30 deg half-width (`SIGHT_SECTOR_WEDGE_DEG`, the
        sight's own table) is never widened to the sight's full regard --
        only the no-commanded-sector default does that."""
        plan = ScanPlan(commanded_sector="left", command_t_sim=0.0)
        assert _commanded_or_default_sector(plan, _ownship_for_search(), 60.0) == (
            -30.0,
            30.0,
        )

    def test_no_commanded_sector_defaults_to_the_full_regard_ahead(self) -> None:
        assert _commanded_or_default_sector(
            FREE_SCAN_PLAN, _ownship_for_search(), 60.0
        ) == (0.0, 60.0)

    def test_a_commanded_single_oclock_hour_resolves_to_its_own_30deg_wedge(
        self,
    ) -> None:
        """User: *"one o'clock sector such scan is comanded"* --
        `ScanPlan.commanded_legs` with exactly one hour resolves via
        `_gaze_for_clock_hour`'s own formula, same as a named sector
        would."""
        plan = ScanPlan(commanded_sector=None, commanded_legs=(2,), command_t_sim=0.0)
        assert _commanded_or_default_sector(plan, _ownship_for_search(), 60.0) == (
            60.0,
            15.0,
        )


class TestSightSectorWedge:
    """`SIGHT_SECTOR_WEDGE_DEG`/`SIGHT_AHEAD_LEGS` -- the user's spans:
    *"left scan -60 to 0 deg. right scan 0 to +60 deg"*."""

    def test_left_right_full_match_the_worked_spans(self) -> None:
        assert SIGHT_SECTOR_WEDGE_DEG["left"] == (-30.0, 30.0)  # [-60, 0]
        assert SIGHT_SECTOR_WEDGE_DEG["right"] == (30.0, 30.0)  # [0, 60]
        assert SIGHT_SECTOR_WEDGE_DEG["full"] == (0.0, 60.0)  # [-60, 60]

    def test_ahead_alternates_between_the_two_windows_over_time(self) -> None:
        """User: *"alternating sequence -30 to +10 deg and -10 to +30 deg"*
        -- toggled by `ownship.t_sim` on `SIGHT_AHEAD_WINDOW_DWELL_S`, so
        two `t_sim` values a dwell apart land on the two different windows
        ("across two laps")."""
        plan = ScanPlan(commanded_sector="ahead", command_t_sim=0.0)
        first = _commanded_or_default_sector(plan, _ownship_for_search(t_sim=0.0), 60.0)
        second = _commanded_or_default_sector(
            plan, _ownship_for_search(t_sim=SIGHT_AHEAD_WINDOW_DWELL_S), 60.0
        )
        assert first == (-10.0, 20.0)  # [-30, +10]
        assert second == (10.0, 20.0)  # [-10, +30]
        assert (first, second) == SIGHT_AHEAD_LEGS

    def test_every_named_sector_now_fits_inside_the_regard(self) -> None:
        """The sight's own sector widths are all [subset of] its own
        regard by construction -- `left`/`right` are exactly the
        regard's own left/right half, `full` is the regard itself, and
        `ahead`'s two windows are each well inside it."""
        regard = 60.0
        for center_deg, half_width_deg in (
            SIGHT_SECTOR_WEDGE_DEG["left"],
            SIGHT_SECTOR_WEDGE_DEG["right"],
            SIGHT_SECTOR_WEDGE_DEG["full"],
            *SIGHT_AHEAD_LEGS,
        ):
            in_span, out_spans = _split_sector_by_regard(
                center_deg, half_width_deg, regard
            )
            assert in_span is not None
            assert out_spans == []


class TestSightInRegardSweep:
    def test_default_sector_wide_sweep_spans_the_full_regard(self) -> None:
        """With nothing commanded, the wide leg's own sweep reaches out to
        the full +-60 deg regard -- "flight direction as normal default",
        "default search width ... is the full ±60° regard"."""
        pattern = _sight_in_regard_sweep(
            FREE_SCAN_PLAN,
            _ownship_for_search(),
            optic=SIGHT_WIDE_OPTIC,
            near_m=2_333.0,
            far_m=5_647.0,
        )
        azimuths = [azimuth for azimuth, _ in pattern]
        assert min(azimuths) < -50.0
        assert max(azimuths) > 50.0

    def test_left_sector_sweep_is_confined_to_its_own_in_regard_sub_span(
        self,
    ) -> None:
        """`left`'s own sector (`SIGHT_SECTOR_WEDGE_DEG["left"]`, the
        sight's own table) is `(-30, 30)`, i.e. the span `[-60, 0]` --
        exactly the regard's own left half, so it is fully in-regard by
        construction and every step stays inside it."""
        plan = ScanPlan(commanded_sector="left", command_t_sim=0.0)
        pattern = _sight_in_regard_sweep(
            plan,
            _ownship_for_search(),
            optic=SIGHT_NARROW_OPTIC,
            near_m=5_647.0,
            far_m=13_556.0,
        )
        azimuths = [azimuth for azimuth, _ in pattern]
        assert azimuths
        assert all(-60.0 <= azimuth <= 0.0 for azimuth in azimuths)


class TestSightPointSweep:
    """`_sight_point_sweep` -- `_sight_in_regard_sweep`'s sibling driven
    directly by a `BoundedSightLook` wedge/band rather than a commanded
    sector."""

    def test_none_is_empty(self) -> None:
        assert _sight_point_sweep(None, _ownship_for_search()) == []

    def test_a_forward_wedge_sweeps_within_it(self) -> None:
        bounded = BoundedSightLook(
            center_azimuth_deg=30.0,
            half_width_deg=15.0,
            near_m=1_500.0,
            far_m=8_000.0,
            label="two o'clock",
        )
        pattern = _sight_point_sweep(bounded, _ownship_for_search())
        azimuths = [azimuth for azimuth, _ in pattern]
        assert azimuths
        assert all(15.0 <= azimuth <= 45.0 for azimuth in azimuths)

    def test_a_wedge_wholly_outside_regard_is_empty(self) -> None:
        """A compass bearing straddling or outside the sight's own +-60
        deg field of regard yields no steps -- `_advance_bounded_look`'s
        own defensive empty-`steps` handling, not a crash."""
        bounded = BoundedSightLook(
            center_azimuth_deg=120.0,
            half_width_deg=15.0,
            near_m=1_500.0,
            far_m=8_000.0,
            label="south",
        )
        assert _sight_point_sweep(bounded, _ownship_for_search()) == []


class TestSightInRegardSweepElevation:
    """`search_pattern`'s elevation is pure range/altitude geometry
    (`atan2(altitude_agl_m, range_m)`) with no awareness of the sight's own
    `regard_elevation_down_deg=-15.0`. At a near edge of 2333 m that
    geometry reaches -23.2 deg at 1000 m AGL -- 8.2 deg past the limit,
    and an ordinary cruise/orbit altitude, not a stress case. The
    `within_field_of_regard` invariant tests (`TestSightingDwellCycle`'s
    idle-aim test, `TestIdleAimInvariant`) cannot catch this because they
    pass no `sight_*_search` sequences at all, which falls straight through
    to `_idle_sight_rest` and never calls `search_pattern` -- these drive
    the real, production near/far-edge wiring instead, at an altitude
    that fails unfiltered."""

    _ALT_AGL_M = 1000.0  # 8.2 deg past -15 deg down-regard at the near edge, unfiltered

    def _legs(
        self, alt_agl_m: float
    ) -> tuple[
        list[tuple[float, float]], list[tuple[float, float]], list[tuple[float, float]]
    ]:
        """The same three in-regard legs `body.py`'s poll loop builds
        (its `sight_wide_near_search=`/`sight_wide_far_search=`/
        `sight_narrow_far_sweep_search=` wiring) -- same near/far edges,
        so this exercises the real production geometry, not a synthetic
        stand-in."""
        from belief.optic_policy import (
            SIGHT_SEARCH_FAR_M,
            SIGHT_SEARCH_NEAR_M,
            SIGHT_SEARCH_WIDE_FAR_M,
            SIGHT_SEARCH_WIDE_MID_M,
        )

        ownship = _ownship_for_search(alt_agl_m=alt_agl_m)
        wide_near = _sight_in_regard_sweep(
            FREE_SCAN_PLAN,
            ownship,
            optic=SIGHT_WIDE_OPTIC,
            near_m=SIGHT_SEARCH_NEAR_M,
            far_m=SIGHT_SEARCH_WIDE_MID_M,
        )
        wide_far = _sight_in_regard_sweep(
            FREE_SCAN_PLAN,
            ownship,
            optic=SIGHT_WIDE_OPTIC,
            near_m=SIGHT_SEARCH_WIDE_MID_M,
            far_m=SIGHT_SEARCH_WIDE_FAR_M,
        )
        narrow_far_sweep = _sight_in_regard_sweep(
            FREE_SCAN_PLAN,
            ownship,
            optic=SIGHT_NARROW_OPTIC,
            near_m=SIGHT_SEARCH_WIDE_FAR_M,
            far_m=SIGHT_SEARCH_FAR_M,
        )
        return wide_near, wide_far, narrow_far_sweep

    def test_wide_near_leg_at_1000m_agl_stays_within_regard(self) -> None:
        from perception.optics import within_field_of_regard

        wide_near, _, _ = self._legs(self._ALT_AGL_M)
        assert wide_near  # the near edge is still reachable after filtering
        assert all(
            within_field_of_regard(SIGHT_WIDE_OPTIC, az, el) for az, el in wide_near
        )

    def test_wide_far_leg_at_1000m_agl_stays_within_regard(self) -> None:
        from perception.optics import within_field_of_regard

        _, wide_far, _ = self._legs(self._ALT_AGL_M)
        assert wide_far
        assert all(
            within_field_of_regard(SIGHT_WIDE_OPTIC, az, el) for az, el in wide_far
        )

    def test_narrow_far_sweep_leg_at_1000m_agl_stays_within_regard(self) -> None:
        from perception.optics import within_field_of_regard

        _, _, narrow_far_sweep = self._legs(self._ALT_AGL_M)
        assert narrow_far_sweep
        assert all(
            within_field_of_regard(SIGHT_NARROW_OPTIC, az, el)
            for az, el in narrow_far_sweep
        )

    def test_the_unfiltered_geometry_really_does_reach_past_the_down_limit(
        self,
    ) -> None:
        """Pins the premise the three tests above guard against, by calling
        `search_pattern` directly (the function `_sight_in_regard_sweep`
        wraps and filters) rather than `_sight_in_regard_sweep` itself --
        if this ever stops failing, the fix above has nothing left to do
        and should be revisited, not silently kept as dead code."""
        from belief.optic_policy import SIGHT_SEARCH_NEAR_M, search_pattern
        from belief.optic_policy import SIGHT_SEARCH_WIDE_FAR_M as _FAR_M
        from perception.optics import within_field_of_regard

        unfiltered = search_pattern(
            center_azimuth_deg=0.0,
            sector_half_width_deg=60.0,
            near_m=SIGHT_SEARCH_NEAR_M,
            far_m=_FAR_M,
            altitude_agl_m=self._ALT_AGL_M,
            fov_full_width_deg=(SIGHT_WIDE_OPTIC.fov_half_angle_deg or 0.0) * 2.0,
            max_half_width_deg=60.0,
        )
        assert any(
            not within_field_of_regard(SIGHT_WIDE_OPTIC, az, el)
            for az, el in unfiltered
        )

    @pytest.mark.parametrize("alt_agl_m", [120.0, 1000.0])
    def test_a_multi_poll_cycle_never_commits_an_out_of_regard_aim(
        self, alt_agl_m: float
    ) -> None:
        """End-to-end: the three real legs built the way `run_once` builds
        them, driven through `decide()` for several polls -- enough to
        cycle `wide_near -> wide_far -> narrow_far_sweep -> wide_near`
        more than once -- checking the *committed* `(azimuth, elevation)`
        on each returned `OpticDecision`, not just the raw pattern. 120 m
        AGL is this feature's own existing test default (comfortably
        under the ~625 m threshold, so this also pins "the fix is a no-op
        at the altitude every other test in this module already uses");
        1000 m AGL is the altitude the security review measured as
        failing unfiltered."""
        from belief.optic_policy import OpticPhase, OpticState, decide
        from perception.optics import within_field_of_regard

        wide_near, wide_far, narrow_far_sweep = self._legs(alt_agl_m)
        state = OpticState(
            phase=OpticPhase.SIGHTING,
            phase_started_sim=0.0,
            home_phase=OpticPhase.SIGHTING,
        )
        now_sim = 0.0
        for _ in range(12):
            state, decision = decide(
                state,
                now_sim=now_sim,
                scan_cycle_period_s=16.0,
                targets=[],
                steady=True,
                sight_wide_near_search=wide_near,
                sight_wide_far_search=wide_far,
                sight_narrow_far_sweep_search=narrow_far_sweep,
            )
            assert decision.look_azimuth_deg is not None
            assert decision.look_elevation_deg is not None
            assert within_field_of_regard(
                decision.optic,
                decision.look_azimuth_deg,
                decision.look_elevation_deg,
            )
            # Comfortably past SEARCH_STEP_S (0.8) each poll, same spacing
            # `TestSearchCycle` in test_optic_policy.py already uses, for
            # the same float-drift reason its own docstring gives.
            now_sim += 1.0


class TestSightInRegardSweepBoresightRelative:
    """The 9K113's `regard_*` limits are relative to the airframe's own
    boresight, not to the ground -- user: *"nose low position at high
    altitude would allow a near scan... it is not about distance, but
    angles relative to boresight."* `TestSightInRegardSweepElevation`
    above pins the *level-flight* case (an altitude threshold); these pin
    that the same geometry is actually pitch/bank-dependent, not
    altitude-dependent."""

    def test_nose_down_brings_the_1000m_near_band_back_into_regard(self) -> None:
        """The exact case `TestSightInRegardSweepElevation` pins as
        out-of-regard at level flight (-23.2 deg, 8.2 deg past the -15 deg
        down limit) -- 10 deg of nose-down pitch is enough to bring it back
        inside, the user's own worked example.

        **Synthetic `near_m`, not `SIGHT_SEARCH_NEAR_M`** -- that constant
        (1500 m) alone already sits past the down limit at 1000 m AGL
        (-33.7 deg) and does not recover with only 10 deg of nose-down.
        `2_333.0` lands the level-flight depression at the clean -23.2 deg
        this test demonstrates, same treatment as the nose-up case below's
        own synthetic `near_m`."""
        from belief.optic_policy import search_pattern
        from perception.optics import within_field_of_regard

        fov_full_width_deg = (SIGHT_WIDE_OPTIC.fov_half_angle_deg or 0.0) * 2.0
        # `sector_half_width_deg=1.0` is well under half the optic's own
        # field of view, so `search_pattern`'s own step-centring collapses
        # to a single azimuth-0 step (`_step_centres_deg`'s `steps_across
        # == 1` branch) -- and `near_m`/`far_m` one metre apart collapses
        # its elevation bands to one too, so this is a single, exactly-
        # known `(0.0, depression)` step, not an average over several.
        near_m = 2_333.0
        raw_steps = search_pattern(
            center_azimuth_deg=0.0,
            sector_half_width_deg=1.0,
            near_m=near_m,
            far_m=near_m + 1.0,
            altitude_agl_m=1000.0,
            fov_full_width_deg=fov_full_width_deg,
        )
        assert raw_steps == [(0.0, pytest.approx(-23.2, abs=0.1))]

        level = _to_body_relative_steps(
            raw_steps, _ownship_for_search(alt_agl_m=1000.0)
        )
        nose_down = _to_body_relative_steps(
            raw_steps, _ownship_for_search(alt_agl_m=1000.0, pitch_deg=-10.0)
        )

        assert not within_field_of_regard(SIGHT_WIDE_OPTIC, *level[0])
        assert within_field_of_regard(SIGHT_WIDE_OPTIC, *nose_down[0])
        assert nose_down[0][1] == pytest.approx(-13.2, abs=0.1)

    def test_nose_up_pushes_a_near_step_out_of_regard_at_low_altitude(self) -> None:
        """The other half of the same F5 example -- *"Nose high at low alt
        would limit near scan"*: a step well inside the down limit at level
        flight (-10 deg, comfortably clear of the -15 deg boundary) is
        pushed past it by 10 deg of nose-up pitch alone, altitude
        unchanged. Synthetic `near_m` (not `SIGHT_SEARCH_NEAR_M`) -- chosen
        only to land the level-flight depression at a clean -10 deg so the
        boundary crossing is unambiguous; the production near edge is
        shallow enough at 120 m AGL that no plausible pitch pushes it out,
        which is exactly why this is a synthetic case, not a repeat of the
        production one."""
        from belief.optic_policy import search_pattern
        from perception.optics import within_field_of_regard

        alt_agl_m = 120.0
        near_m = alt_agl_m / math.tan(math.radians(10.0))  # -10 deg depression, level
        fov_full_width_deg = (SIGHT_WIDE_OPTIC.fov_half_angle_deg or 0.0) * 2.0
        raw_steps = search_pattern(
            center_azimuth_deg=0.0,
            sector_half_width_deg=1.0,
            near_m=near_m,
            far_m=near_m + 1.0,
            altitude_agl_m=alt_agl_m,
            fov_full_width_deg=fov_full_width_deg,
        )
        assert raw_steps == [(0.0, pytest.approx(-10.0, abs=0.05))]

        level = _to_body_relative_steps(
            raw_steps, _ownship_for_search(alt_agl_m=alt_agl_m)
        )
        nose_up = _to_body_relative_steps(
            raw_steps, _ownship_for_search(alt_agl_m=alt_agl_m, pitch_deg=10.0)
        )

        assert within_field_of_regard(SIGHT_WIDE_OPTIC, *level[0])
        assert not within_field_of_regard(SIGHT_WIDE_OPTIC, *nose_up[0])
        assert nose_up[0][1] == pytest.approx(-20.0, abs=0.05)

    def test_bank_rotates_an_out_of_regard_step_back_into_regard(self) -> None:
        """A step 2 deg past the down limit at wings-level (-17 deg, azimuth
        0) is carried by 30 deg of bank into a direction that is both
        shallower and off to one side -- (az~8.7, el~-14.7) -- demonstrating
        that the limit check moves with the airframe's roll axis, not just
        its pitch axis."""
        from perception.optics import within_field_of_regard

        raw_steps = [(0.0, -17.0)]
        level = _to_body_relative_steps(raw_steps, _ownship_for_search())
        banked = _to_body_relative_steps(raw_steps, _ownship_for_search(bank_deg=30.0))

        assert not within_field_of_regard(SIGHT_WIDE_OPTIC, *level[0])
        assert within_field_of_regard(SIGHT_WIDE_OPTIC, *banked[0])
        assert banked[0][0] == pytest.approx(8.69, abs=0.05)
        assert banked[0][1] == pytest.approx(-14.67, abs=0.05)

    def test_level_flight_is_unchanged_by_the_conversion(self) -> None:
        """Pitch/bank both `0.0` (`_ownship_for_search`'s own default) must
        reproduce `search_pattern`'s raw output exactly -- the conversion
        introduced by this fix is a true no-op at wings-level, unbanked
        flight, which is what every pre-existing test in this module (all
        written before F5) already assumed."""
        from belief.optic_policy import SIGHT_SEARCH_NEAR_M, search_pattern
        from belief.optic_policy import SIGHT_SEARCH_WIDE_FAR_M as _FAR_M

        fov_full_width_deg = (SIGHT_WIDE_OPTIC.fov_half_angle_deg or 0.0) * 2.0
        raw_steps = search_pattern(
            center_azimuth_deg=0.0,
            sector_half_width_deg=60.0,
            near_m=SIGHT_SEARCH_NEAR_M,
            far_m=_FAR_M,
            altitude_agl_m=120.0,
            fov_full_width_deg=fov_full_width_deg,
            max_half_width_deg=60.0,
        )
        converted = _to_body_relative_steps(
            raw_steps, _ownship_for_search(alt_agl_m=120.0)
        )
        for (raw_az, raw_el), (conv_az, conv_el) in zip(
            raw_steps, converted, strict=True
        ):
            assert conv_az == pytest.approx(raw_az, abs=1e-6)
            assert conv_el == pytest.approx(raw_el, abs=1e-6)

    def test_sight_in_regard_sweep_itself_recovers_the_near_band_when_nose_down(
        self,
    ) -> None:
        """End-to-end through the real call site, not just the shared
        conversion helper: `_sight_in_regard_sweep`'s own `wide_near` leg
        (`SIGHT_SEARCH_NEAR_M`..`SIGHT_SEARCH_WIDE_FAR_M`, the same leg
        `run_once` builds) gains at least one more in-regard step with
        10 deg of nose-down pitch at 1000 m AGL than it has at level
        flight -- the comparative form of the same claim the pure-geometry
        test above pins exactly."""
        from belief.optic_policy import SIGHT_SEARCH_WIDE_FAR_M as _FAR_M

        level = _sight_in_regard_sweep(
            FREE_SCAN_PLAN,
            _ownship_for_search(alt_agl_m=1000.0),
            optic=SIGHT_WIDE_OPTIC,
            near_m=1_500.0,
            far_m=_FAR_M,
        )
        nose_down = _sight_in_regard_sweep(
            FREE_SCAN_PLAN,
            _ownship_for_search(alt_agl_m=1000.0, pitch_deg=-10.0),
            optic=SIGHT_WIDE_OPTIC,
            near_m=1_500.0,
            far_m=_FAR_M,
        )
        assert len(nose_down) > len(level)

    def test_search_sweep_binocular_aim_is_also_rotated(self) -> None:
        """`_search_sweep` (the binocular search band) has no field of
        regard to filter against, but its aim still has to agree with every
        other optic's body-relative convention -- F5's own "binoculars have
        no regard, so the conversion matters there only for pointing the
        right way." A banked aircraft's binocular sweep must differ from
        its level-flight one."""
        plan = ScanPlan(commanded_sector="ahead", command_t_sim=0.0)
        level = _search_sweep(plan, _ownship_for_search())
        banked = _search_sweep(plan, _ownship_for_search(bank_deg=30.0))
        assert level != banked

    def test_sight_out_of_regard_sweep_aim_is_also_rotated(self) -> None:
        """Same claim as `_search_sweep` above, for the commanded-sector
        remainder a narrow sight can't reach (`_sight_out_of_regard_sweep`).

        **A commanded clock hour, not `"full"`** -- every named sector fits
        inside the regard by construction, so `"full"` has no out-of-regard
        remainder to rotate at all; a straddling single o'clock hour
        (5 o'clock, 150 deg) is the one case that does
        (`TestSightOutOfRegardSweep`)."""
        plan = ScanPlan(commanded_sector=None, commanded_legs=(5,), command_t_sim=0.0)
        level = _sight_out_of_regard_sweep(plan, _ownship_for_search())
        banked = _sight_out_of_regard_sweep(plan, _ownship_for_search(bank_deg=30.0))
        assert level and banked
        assert level != banked

    def test_wide_near_leg_at_5deg_and_10deg_nose_up_within_50_to_800m_agl(
        self,
    ) -> None:
        """Nose-up *raises* the depression needed for a given range --
        the direction most likely to empty `wide_near`'s own near edge,
        the boresight-relative pitch correction read in reverse. Required
        coverage: nose-up, 50-800 m AGL.

        **Measured, not assumed.** The near edge stays reachable at
        100/300 m AGL (both pitches) and at 800 m with 5 deg, but
        genuinely empties at 800 m with 10 deg: `SIGHT_SEARCH_NEAR_M`'s
        own 1.5 km near edge needs -28.1 deg of depression there, which the
        +10 deg pitch correction only brings to -18.1 deg -- still past the
        mount's -15 deg down-regard limit. Not a defect:
        `_idle_sight_search`'s leg-skip fallback (`first_nonempty_leg`)
        handles an emptied leg without stalling (next test), and the
        geometry recovers the moment the nose comes back down, with no
        extra state to reset."""
        from belief.optic_policy import SIGHT_SEARCH_NEAR_M, SIGHT_SEARCH_WIDE_MID_M

        expect_nonempty = {
            (100.0, 5.0): True,
            (100.0, 10.0): True,
            (300.0, 5.0): True,
            (300.0, 10.0): True,
            (800.0, 5.0): True,
            (800.0, 10.0): False,
        }
        for (alt_agl_m, pitch_deg), nonempty in expect_nonempty.items():
            pattern = _sight_in_regard_sweep(
                FREE_SCAN_PLAN,
                _ownship_for_search(alt_agl_m=alt_agl_m, pitch_deg=pitch_deg),
                optic=SIGHT_WIDE_OPTIC,
                near_m=SIGHT_SEARCH_NEAR_M,
                far_m=SIGHT_SEARCH_WIDE_MID_M,
            )
            assert bool(pattern) == nonempty, (
                f"wide_near at {alt_agl_m} m AGL, {pitch_deg} deg nose-up: "
                f"expected nonempty={nonempty}, got {len(pattern)} steps"
            )

    def test_lap_mechanism_composes_correctly_when_wide_near_is_emptied_by_attitude(
        self,
    ) -> None:
        """800 m AGL, 10 deg nose-up -- the one combination above that
        empties `wide_near` -- still produces a valid aim on every
        `SIGHTING` poll, by skipping to `wide_far`/`narrow_far_sweep`
        instead of stalling (`_idle_sight_search`'s own `first_nonempty_
        leg`); no leg silently empties forever."""
        from belief.optic_policy import (
            SIGHT_SEARCH_FAR_M,
            SIGHT_SEARCH_NEAR_M,
            SIGHT_SEARCH_WIDE_FAR_M,
            SIGHT_SEARCH_WIDE_MID_M,
            OpticPhase,
            OpticState,
            decide,
        )

        ownship = _ownship_for_search(alt_agl_m=800.0, pitch_deg=10.0)
        wide_near = _sight_in_regard_sweep(
            FREE_SCAN_PLAN,
            ownship,
            optic=SIGHT_WIDE_OPTIC,
            near_m=SIGHT_SEARCH_NEAR_M,
            far_m=SIGHT_SEARCH_WIDE_MID_M,
        )
        wide_far = _sight_in_regard_sweep(
            FREE_SCAN_PLAN,
            ownship,
            optic=SIGHT_WIDE_OPTIC,
            near_m=SIGHT_SEARCH_WIDE_MID_M,
            far_m=SIGHT_SEARCH_WIDE_FAR_M,
        )
        narrow_far_sweep = _sight_in_regard_sweep(
            FREE_SCAN_PLAN,
            ownship,
            optic=SIGHT_NARROW_OPTIC,
            near_m=SIGHT_SEARCH_WIDE_FAR_M,
            far_m=SIGHT_SEARCH_FAR_M,
        )
        assert wide_near == []  # pins the premise this test exercises
        assert wide_far and narrow_far_sweep

        state = OpticState(
            phase=OpticPhase.SIGHTING,
            phase_started_sim=0.0,
            home_phase=OpticPhase.SIGHTING,
        )
        now_sim = 0.0
        saw_sighting = False
        for _ in range(6):
            state, decision = decide(
                state,
                now_sim=now_sim,
                scan_cycle_period_s=16.0,
                targets=[],
                steady=True,
                sight_wide_near_search=wide_near,
                sight_wide_far_search=wide_far,
                sight_narrow_far_sweep_search=narrow_far_sweep,
            )
            if state.phase is OpticPhase.SIGHTING:
                saw_sighting = True
                assert decision.look_azimuth_deg is not None
                assert decision.look_elevation_deg is not None
            now_sim += 1.0
        assert saw_sighting

    @pytest.mark.parametrize("pitch_deg", [0.0, -8.0])
    def test_the_1_to_2km_agl_band_is_rare_but_must_not_silently_empty(
        self, pitch_deg: float
    ) -> None:
        """1-2 km AGL is rare but must still work (user: *"1000 - 2000 m
        AGL being possible but rare"*) -- "work" means the mechanism keeps
        producing a valid aim, not that every leg individually has steps.

        **Measured, not assumed.** At 1500 m AGL dead level,
        `wide_near`/`wide_far` both empty -- the wide optic's -15 deg
        down-regard limit genuinely cannot reach a near-band target from
        that altitude without nose-down pitch -- and only
        `narrow_far_sweep` reaches. -8 deg of nose-down recovers all three
        legs. Neither is a defect: the altitude at which a band empties
        moves with pitch, and nose-up lowers it."""
        from belief.optic_policy import (
            SIGHT_SEARCH_FAR_M,
            SIGHT_SEARCH_NEAR_M,
            SIGHT_SEARCH_WIDE_FAR_M,
            SIGHT_SEARCH_WIDE_MID_M,
        )

        ownship = _ownship_for_search(alt_agl_m=1500.0, pitch_deg=pitch_deg)
        wide_near = _sight_in_regard_sweep(
            FREE_SCAN_PLAN,
            ownship,
            optic=SIGHT_WIDE_OPTIC,
            near_m=SIGHT_SEARCH_NEAR_M,
            far_m=SIGHT_SEARCH_WIDE_MID_M,
        )
        wide_far = _sight_in_regard_sweep(
            FREE_SCAN_PLAN,
            ownship,
            optic=SIGHT_WIDE_OPTIC,
            near_m=SIGHT_SEARCH_WIDE_MID_M,
            far_m=SIGHT_SEARCH_WIDE_FAR_M,
        )
        narrow_far_sweep = _sight_in_regard_sweep(
            FREE_SCAN_PLAN,
            ownship,
            optic=SIGHT_NARROW_OPTIC,
            near_m=SIGHT_SEARCH_WIDE_FAR_M,
            far_m=SIGHT_SEARCH_FAR_M,
        )
        assert narrow_far_sweep  # always reaches, at either attitude
        if pitch_deg <= -8.0:
            assert wide_near and wide_far
        else:
            assert not wide_near and not wide_far


class TestRunOncePassesTheThreeLegsOwnBandEdges:
    """The sight's band table -- pins the call-site wiring itself
    (`SIGHT_SEARCH_WIDE_MID_M`/`SIGHT_SEARCH_WIDE_FAR_M`), so a reviewer
    can check the wiring without reading `optic_policy.py`'s own tunable
    declarations."""

    def test_run_once_passes_the_three_legs_own_near_far_pairs(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Computed fresh every poll regardless of sight phase (the same
        posture `search`'s own unconditional computation already has), so
        no `SIGHTING` dwell needs to be set up to observe it -- a default
        runner's very first poll already makes the call."""
        from belief.optic_policy import (
            SIGHT_SEARCH_FAR_M,
            SIGHT_SEARCH_NEAR_M,
            SIGHT_SEARCH_WIDE_FAR_M,
            SIGHT_SEARCH_WIDE_MID_M,
        )

        real_sweep = body_module._sight_in_regard_sweep
        captured: list[tuple[float, float]] = []

        def spy(
            *args: object, optic: object, near_m: float, far_m: float, **kwargs: object
        ) -> list[tuple[float, float]]:
            captured.append((near_m, far_m))
            return real_sweep(  # type: ignore[arg-type]
                *args, optic=optic, near_m=near_m, far_m=far_m, **kwargs
            )

        monkeypatch.setattr(body_module, "_sight_in_regard_sweep", spy)

        runner = ConsolePerceptionRunner(
            aircraft_client=FakeAircraftClient(_telemetry_dict()),  # type: ignore[arg-type]
            sources=[],
        )
        runner.run_once()

        assert captured == [
            (SIGHT_SEARCH_NEAR_M, SIGHT_SEARCH_WIDE_MID_M),  # wide_near
            (SIGHT_SEARCH_WIDE_MID_M, SIGHT_SEARCH_WIDE_FAR_M),  # wide_far
            (SIGHT_SEARCH_WIDE_FAR_M, SIGHT_SEARCH_FAR_M),  # narrow_far_sweep
        ]


class TestSightOutOfRegardSweep:
    """With the sight's own sector table
    (`SIGHT_SECTOR_WEDGE_DEG`/`SIGHT_AHEAD_LEGS`), every named sector is
    [subset of] the regard by construction -- the out-of-regard binocular
    excursion is reachable only via a straddling single commanded o'clock
    hour (named sectors have no `left`/`full` remainder)."""

    def test_no_commanded_sector_never_has_an_out_of_regard_remainder(self) -> None:
        """The synthesized default sector is exactly the regard width, by
        construction -- it can never have anything left outside it."""
        assert _sight_out_of_regard_sweep(FREE_SCAN_PLAN, _ownship_for_search()) == []

    @pytest.mark.parametrize("sector", ["ahead", "left", "right", "full"])
    def test_every_named_sector_now_fits_inside_the_regard(self, sector: str) -> None:
        plan = ScanPlan(commanded_sector=sector, command_t_sim=0.0)  # type: ignore[arg-type]
        assert _sight_out_of_regard_sweep(plan, _ownship_for_search()) == []

    def test_a_commanded_clock_hour_outside_regard_sweeps_the_remainder(self) -> None:
        """The one case that still produces a binocular out-of-regard
        excursion, unchanged from today's commanded-sector behaviour --
        5 o'clock (150 deg) is fully outside the +-60 deg regard."""
        plan = ScanPlan(commanded_sector=None, commanded_legs=(5,), command_t_sim=0.0)
        pattern = _sight_out_of_regard_sweep(plan, _ownship_for_search())
        azimuths = [azimuth for azimuth, _ in pattern]
        assert azimuths
        assert all(azimuth > 60.0 for azimuth in azimuths)

    def test_the_same_clock_hour_yields_an_empty_in_regard_sweep(self) -> None:
        """The in-regard counterpart to the test above: "an hour fully
        outside ±60° yields an empty in-regard sweep and a non-empty
        out-of-regard one"."""
        plan = ScanPlan(commanded_sector=None, commanded_legs=(5,), command_t_sim=0.0)
        pattern = _sight_in_regard_sweep(
            plan,
            _ownship_for_search(),
            optic=SIGHT_WIDE_OPTIC,
            near_m=1_500.0,
            far_m=4_000.0,
        )
        assert pattern == []


# -- _active_gaze / _apply_active_gaze ---------------------------------------


def _relative_area(area_id: str, relative_sector: str) -> AttentionArea:
    return AttentionArea(
        id=area_id,
        center=GeoPosition(x=0.0, z=0.0, alt_m=0.0),
        radius_m=None,
        level="watch",
        source="scan_area",
        relative_sector=relative_sector,  # type: ignore[arg-type]
    )


class _NoWorldObjectsClient:
    """Duck-typed stand-in carrying only the one method
    `NakedEyePerceptionSource.poll` needs -- always reports no snapshot, so
    `poll()` returns `[]` without needing a real `AircraftLayerClient`."""

    def get_world_objects_latest(self) -> dict[str, Any] | None:
        return None


def _naked_eye_source() -> NakedEyePerceptionSource:
    return NakedEyePerceptionSource(
        aircraft_client=_NoWorldObjectsClient(),  # type: ignore[arg-type]
        theatre="Syria",
        world_model_conn=sqlite3.connect(":memory:"),
    )


def test_resolve_sector_scan_busy_multi_group_approach_stays_within_worst_revisit() -> (
    None
):
    """Scenario gate: no new-object churn on a flank object across a busy
    cycle. Drives the real `body._resolve_sector_scan` +
    `belief.optic_policy.decide` (not a reimplementation) over a straight
    approach at 28 m/s, 1 s polls, with a busy, multi-group scene matching
    the user's own stated design case (*"a handful of groups a few km
    apart"*): three groups first seen at 3.4-4.8 km, two of them on the
    flank (perpendicular offsets 1.2-1.3 km, so each enters its own
    naked-eye/binocular classification window at closest approach), one
    dead ahead.

    **What this measures, and what it does not.** The naked-eye
    acquisition debounce itself (`perception.gaze.WORST_REVISIT_S`) is
    unit-tested directly in `test_naked_eye_source.py` (32.1/32.3 s gaps)
    -- that is the actual mechanism "no new-object churn" is about. This
    test instead exercises the *sector/budget* mechanism those acquisition
    semantics depend on: that a busy, multi-group scene run through the
    real production wiring never leaves any one sector waiting longer than
    `WORST_REVISIT_S` (plus the poll-slack this test's own 1 s polling can
    add), and that every group worth a look actually gets one before the
    run ends (nothing silently starved). Measured, not guessed: the exact
    numbers below are this run's own output, printed via the assertion
    message if they ever change."""
    from belief.optic_policy import (
        OpticState,
        decide,
        look_target_for,
    )
    from perception.optics import BINOCULAR_OPTIC, UNAIDED_OPTIC

    groups = {
        "AHEAD": (4800.0, 0.0),
        "FLANK_LEFT": (3200.0, -1200.0),
        "FLANK_RIGHT": (3600.0, 1300.0),
    }
    speed_mps = 28.0
    poll_s = 1.0
    n_polls = 400

    optic_state = OpticState()
    scan_plan = FREE_SCAN_PLAN
    sector_indices: list[int] = []

    for i in range(n_polls):
        now_sim = i * poll_s
        observer = GeoPosition(x=speed_mps * now_sim, z=0.0, alt_m=500.0)
        targets = [
            look_target_for(
                name,
                observer=observer,
                target_position=GeoPosition(x=gx, z=gz, alt_m=500.0),
                heading_true_deg=0.0,
                object_type="T-72",
                current_level="presence",
            )
            for name, (gx, gz) in groups.items()
        ]

        scan_plan, sector_period_s, sector_wedge_deg, n_sectors = _resolve_sector_scan(
            scan_plan, optic_state, now_sim
        )
        sector_indices.append(optic_state.scan_sector_index)

        optic_state, decision = decide(
            optic_state,
            now_sim=now_sim,
            scan_cycle_period_s=sector_period_s,
            targets=targets,
            steady=True,
            sector_wedge_deg=sector_wedge_deg,
            n_sectors=n_sectors,
            glass_budget_per_cycle_s=12.0,
        )
        assert decision.optic in (UNAIDED_OPTIC, BINOCULAR_OPTIC)

    # Nothing worth a look was silently starved for the whole run.
    assert set(optic_state.attempted_at_range_m) == set(groups), (
        f"not every group was ever glassed: {optic_state.attempted_at_range_m}"
    )

    # Worst gap between consecutive visits to the same sector index.
    last_visit: dict[int, float] = {}
    worst_sector_revisit = 0.0
    for i, idx in enumerate(sector_indices):
        t = i * poll_s
        if idx in last_visit:
            worst_sector_revisit = max(worst_sector_revisit, t - last_visit[idx])
        last_visit[idx] = t

    # Measured (this exact scenario): 25.0 s, against WORST_REVISIT_S =
    # 32.0 s at defaults. Fenced with 2 s of poll-slack headroom (up to one
    # 1 s poll per glass step).
    assert worst_sector_revisit <= 34.0, (
        f"worst sector revisit {worst_sector_revisit:.1f}s exceeds "
        "WORST_REVISIT_S (32.0s) plus poll-slack headroom -- the busy "
        "multi-group scene is no longer bounded the way Stage 1's own "
        "gate requires"
    )


def test_active_gaze_is_free_scan_with_no_pending_scan_task() -> None:
    assert _active_gaze(TaskStore()) == FREE_SCAN_PLAN


def test_active_gaze_resolves_a_pending_relative_sector_task() -> None:
    tasks = TaskStore()
    tasks.create(
        "scan_area",
        _relative_area("AREA_1", "left"),
        created_sim=3.0,
        deadline_sim=60.0,
        reason="scan-area",
    )

    plan = _active_gaze(tasks)

    assert plan == ScanPlan(commanded_sector="left", command_t_sim=3.0)


def test_active_gaze_boresight_scan_gets_the_hud_search_box() -> None:
    """The eye and optics share the same bounded HUD rectangle."""
    from belief.boresight import hud_scan_box

    tasks = TaskStore()
    tasks.create(
        "scan_area",
        AttentionArea(
            "AREA_1",
            GeoPosition(0.0, 0.0, 500.0),
            None,
            "normal",
            "scan_area",
            scan_goal=hud_scan_box(),
        ),
        created_sim=3.0,
        deadline_sim=60.0,
        reason="scan area",
    )
    ownship = OwnshipState(t_sim=3.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0)

    plan = _active_gaze(tasks, 0.0, ownship=ownship)

    assert plan.fixed_look is not None
    assert plan.fixed_look.center_azimuth_deg == 0.0
    assert plan.angular_box == hud_scan_box()
    assert plan.fixed_look.elevation_limits_deg == (
        hud_scan_box().down_deg,
        hud_scan_box().up_deg,
    )
    assert plan.search_box is None


@pytest.mark.parametrize(("pitch", "bank"), [(0.0, 0.0), (23.0, -37.0)])
def test_boresight_sweeps_cover_hud_in_body_frame(pitch: float, bank: float) -> None:
    from belief.boresight import (
        BORESIGHT_AZ_HALF_DEG,
        BORESIGHT_EL_DOWN_DEG,
        BORESIGHT_EL_UP_DEG,
        hud_scan_box,
    )
    from perception.optics import (
        BINOCULAR_OPTIC,
        within_field_of_regard,
        within_optic_fov,
    )

    tasks = TaskStore()
    tasks.create(
        "scan_area",
        AttentionArea(
            "AREA_1",
            GeoPosition(0.0, 0.0, 500.0),
            None,
            "normal",
            "scan_area",
            scan_goal=hud_scan_box(),
        ),
        created_sim=3.0,
        deadline_sim=60.0,
        reason="scan area",
    )
    ownship = _ownship_for_search(alt_agl_m=500.0, pitch_deg=pitch, bank_deg=bank)
    plan = _active_gaze(tasks, 0.0, ownship=ownship)

    assert not _sight_out_of_regard_sweep(plan, ownship)
    for optic in (BINOCULAR_OPTIC, SIGHT_WIDE_OPTIC, SIGHT_NARROW_OPTIC):
        steps = (
            _search_sweep(plan, ownship)
            if optic is BINOCULAR_OPTIC
            else _sight_in_regard_sweep(
                plan, ownship, optic=optic, near_m=2333.0, far_m=5647.0
            )
        )
        assert steps
        for az, el in steps:
            assert abs(az) <= BORESIGHT_AZ_HALF_DEG
            assert BORESIGHT_EL_DOWN_DEG <= el <= BORESIGHT_EL_UP_DEG
            assert within_field_of_regard(optic, az, el)
        for x in (-BORESIGHT_AZ_HALF_DEG, 0.0, BORESIGHT_AZ_HALF_DEG):
            for y in (BORESIGHT_EL_DOWN_DEG, 0.0, BORESIGHT_EL_UP_DEG):
                assert any(within_optic_fov(optic, az, x, y, el) for az, el in steps)


def test_active_gaze_ignores_a_cancelled_task() -> None:
    tasks = TaskStore()
    task = tasks.create(
        "scan_area",
        _relative_area("AREA_1", "ahead"),
        created_sim=0.0,
        deadline_sim=60.0,
        reason="scan-area",
    )
    tasks.cancel(task.id)

    assert _active_gaze(tasks) == FREE_SCAN_PLAN


def test_active_gaze_keeps_steering_a_succeeded_scan_task() -> None:
    # Cones 2C sortie fix: tick() resolves a scan_area task to "succeeded"
    # the instant any contact is seen in its area -- a commanded scan must
    # keep steering the gaze after that, not silently revert to free scan
    # (the sortie's "commanded scan left, still got reports from 12
    # o'clock" finding).
    tasks = TaskStore()
    task = tasks.create(
        "scan_area",
        _relative_area("AREA_1", "left"),
        created_sim=3.0,
        deadline_sim=60.0,
        reason="scan-area",
    )
    # Direct assignment rather than a real tick()/contact: the point under
    # test is _active_gaze's own status filter, not tick's resolution logic
    # (covered by test_tasks.py).
    task.status = "succeeded"

    plan = _active_gaze(tasks)

    assert plan == ScanPlan(commanded_sector="left", command_t_sim=3.0)


def test_active_gaze_keeps_steering_a_failed_scan_task() -> None:
    # Same fix, the deadline-timeout path: "failed" must not silently
    # revert to free scan either -- only an explicit cancel (or a newer
    # scan command) may end the mode.
    tasks = TaskStore()
    task = tasks.create(
        "scan_area",
        _relative_area("AREA_1", "right"),
        created_sim=3.0,
        deadline_sim=60.0,
        reason="scan-area",
    )
    task.status = "failed"

    plan = _active_gaze(tasks)

    assert plan == ScanPlan(commanded_sector="right", command_t_sim=3.0)


def test_active_gaze_picks_the_most_recently_created_pending_task() -> None:
    tasks = TaskStore()
    tasks.create(
        "scan_area",
        _relative_area("AREA_1", "ahead"),
        created_sim=0.0,
        deadline_sim=60.0,
        reason="scan-area",
    )
    tasks.create(
        "scan_area",
        _relative_area("AREA_2", "right"),
        created_sim=1.0,
        deadline_sim=60.0,
        reason="scan-area",
    )

    plan = _active_gaze(tasks)

    assert plan == ScanPlan(commanded_sector="right", command_t_sim=1.0)


# -- Compass-sector and relative_clock_hour tasks, and the absolute->relative
# heading conversion. --------------------------------------------------------


def _sector_area(area_id: str, sector: str) -> AttentionArea:
    return AttentionArea(
        id=area_id,
        center=GeoPosition(x=0.0, z=0.0, alt_m=0.0),
        radius_m=None,
        level="watch",
        source="scan_area",
        sector=sector,  # type: ignore[arg-type]
    )


def _clock_area(area_id: str, clock_hour: int) -> AttentionArea:
    return AttentionArea(
        id=area_id,
        center=GeoPosition(x=0.0, z=0.0, alt_m=0.0),
        radius_m=None,
        level="watch",
        source="scan_area",
        relative_clock_hour=clock_hour,
    )


def test_active_gaze_resolves_a_relative_clock_hour_task() -> None:
    tasks = TaskStore()
    tasks.create(
        "scan_area",
        _clock_area("AREA_1", 1),
        created_sim=3.0,
        deadline_sim=60.0,
        reason="scan-area",
    )

    plan = _active_gaze(tasks)

    assert plan == ScanPlan(
        commanded_sector=None, command_t_sim=3.0, commanded_legs=(1,)
    )


def test_active_gaze_was_previously_silently_skipping_a_compass_only_task() -> None:
    # `_active_gaze` must read compass sectors too, not only
    # `task.area.relative_sector`: a compass-only task (`scan north`) must
    # not fall through this filter and return `FREE_SCAN_PLAN` while a scan
    # is commanded and still active.
    tasks = TaskStore()
    tasks.create(
        "scan_area",
        _sector_area("AREA_1", "N"),
        created_sim=3.0,
        deadline_sim=60.0,
        reason="scan-area",
    )

    plan = _active_gaze(tasks, heading_true_deg=0.0)

    assert plan != FREE_SCAN_PLAN
    assert plan.commanded_legs is not None


def test_active_gaze_converts_a_compass_sector_to_relative_legs_using_heading() -> None:
    # Nose pointed north (heading 0): "scan north" should resolve to legs
    # centered on dead ahead (12 o'clock) -- 11, 12, 1.
    tasks = TaskStore()
    tasks.create(
        "scan_area",
        _sector_area("AREA_1", "N"),
        created_sim=0.0,
        deadline_sim=60.0,
        reason="scan-area",
    )

    plan = _active_gaze(tasks, heading_true_deg=0.0)

    assert plan == ScanPlan(
        commanded_sector=None, command_t_sim=0.0, commanded_legs=(11, 12, 1)
    )


def test_active_gaze_compass_conversion_tracks_current_heading() -> None:
    # Same commanded "scan north" task, but the nose is now pointed east
    # (heading 90) -- north is 90 degrees to the left of the nose, so the
    # resolved legs must shift accordingly (resolved per tick, using the
    # current heading).
    tasks = TaskStore()
    tasks.create(
        "scan_area",
        _sector_area("AREA_1", "N"),
        created_sim=0.0,
        deadline_sim=60.0,
        reason="scan-area",
    )

    plan_heading_0 = _active_gaze(tasks, heading_true_deg=0.0)
    plan_heading_90 = _active_gaze(tasks, heading_true_deg=90.0)

    assert plan_heading_0 != plan_heading_90
    assert plan_heading_0.commanded_legs == (11, 12, 1)
    # Relative bearing of true north with the nose on 90: 0 - 90 = -90 ->
    # dead left (9 o'clock), so the admitted legs center on 9.
    assert plan_heading_90.commanded_legs == (8, 9, 10)


def test_active_gaze_compass_conversion_handles_the_360_0_wrap() -> None:
    # The 350/0/10 heading wrap: the compass tests above only cover heading
    # 0 and heading 90, neither of which crosses the 360/0 boundary the
    # modulo arithmetic exists to handle. A commanded "scan north" task
    # must resolve to the same (11, 12, 1) legs regardless of which side of
    # the wrap the nose sits on.
    tasks = TaskStore()
    tasks.create(
        "scan_area",
        _sector_area("AREA_1", "N"),
        created_sim=0.0,
        deadline_sim=60.0,
        reason="scan-area",
    )

    plan_350 = _active_gaze(tasks, heading_true_deg=350.0)
    plan_0 = _active_gaze(tasks, heading_true_deg=0.0)
    plan_10 = _active_gaze(tasks, heading_true_deg=10.0)

    assert plan_350.commanded_legs == (11, 12, 1)
    assert plan_0.commanded_legs == (11, 12, 1)
    assert plan_10.commanded_legs == (11, 12, 1)
    assert plan_350 == plan_0 == plan_10


# --- attack run claims the gaze --------------------------------------------


def _contact_at_bearing_range(
    store: ContactStore, bearing_deg: float, range_m: float
) -> str:
    """Ingests one contact whose `Contact.last_position` resolves to the
    given true bearing/range from `(0, 0)` ownship (`implied_position`'s
    own formula, `belief.association_over_time`) and returns its minted
    id. `_active_gaze`'s attack-run branch reads `Contact.last_position`
    directly, unlike `CrewConsole`'s enrichment-mediated facts -- no
    `EnrichmentContext` stub needed here."""
    store.ingest(
        [
            Observation(
                id=f"OBS_{bearing_deg}_{range_m}",
                contact_id=None,
                t_sim=0.0,
                t_wall=0.0,
                source=SOURCE_PETROVICH_DETECTION_ASSOCIATED,
                classification_raw="BMP-2",
                bearing_deg=bearing_deg,
                range_m=range_m,
                ownship_at_observation=OwnshipState(
                    t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0
                ),
                derived_world_position=DerivedWorldPosition(
                    x=99999.0, z=99999.0, confidence=0.9, method="bearing_range_terrain"
                ),
                provenance="test_fixture",
                classification_level=2,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    return store.contacts[-1].id


def test_active_gaze_claims_a_fixed_look_at_the_engaged_attack_run_target() -> None:
    """*"An attack run fixes the look on the target"*, checked **before**
    the `scan_area` loop: a standing `scan left` command (registered here
    specifically because `_SECTOR_LEGS["left"]` has no 12) must be
    overridden while the run is engaged."""
    store = ContactStore()
    contact_id = _contact_at_bearing_range(store, bearing_deg=0.0, range_m=1000.0)
    tasks = TaskStore()
    tasks.create(
        "attack_target",
        None,
        created_sim=0.0,
        deadline_sim=float("inf"),
        reason="attack_target",
        contact_id=contact_id,
    )
    tasks.create(
        "scan_area",
        _relative_area("AREA_1", "left"),
        created_sim=0.0,
        deadline_sim=600.0,
        reason="scan-area",
    )
    ownship = OwnshipState(t_sim=1.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0)

    plan = _active_gaze(
        tasks,
        ownship.heading_true_deg,
        store=store,
        ownship=ownship,
        attack_run_engaged=True,
    )

    assert plan == ScanPlan.fixed_look_at(azimuth_deg=0.0, elevation_deg=0.0)


def test_active_gaze_ignores_attack_run_when_not_engaged() -> None:
    """`attack_run_engaged=False` (selected but not `engage`d) must fall
    through to whatever is actually commanded -- the gaze claim tracks
    the run's *phase*, not the standing selection."""
    store = ContactStore()
    contact_id = _contact_at_bearing_range(store, bearing_deg=0.0, range_m=1000.0)
    tasks = TaskStore()
    tasks.create(
        "attack_target",
        None,
        created_sim=0.0,
        deadline_sim=float("inf"),
        reason="attack_target",
        contact_id=contact_id,
    )
    tasks.create(
        "scan_area",
        _relative_area("AREA_1", "left"),
        created_sim=0.0,
        deadline_sim=600.0,
        reason="scan-area",
    )
    ownship = OwnshipState(t_sim=1.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0)

    plan = _active_gaze(
        tasks,
        ownship.heading_true_deg,
        store=store,
        ownship=ownship,
        attack_run_engaged=False,
    )

    assert plan == ScanPlan(commanded_sector="left", command_t_sim=0.0)


def test_active_gaze_attack_run_branch_is_a_true_noop_without_store_or_ownship() -> (
    None
):
    """`store`/`ownship` default to `None` so every existing call site
    that does not know about attack runs keeps working unchanged --
    `attack_run_engaged=True` with either missing must not raise and
    must fall through to the ordinary scan resolution."""
    tasks = TaskStore()
    tasks.create(
        "scan_area",
        _relative_area("AREA_1", "left"),
        created_sim=0.0,
        deadline_sim=600.0,
        reason="scan-area",
    )

    plan = _active_gaze(tasks, 0.0, attack_run_engaged=True)

    assert plan == ScanPlan(commanded_sector="left", command_t_sim=0.0)


class _RecordingSpeechWriter:
    """A `BeliefTruthLogWriter` double that records every `write_speech`
    call's kwargs -- `_speech_log_sink` has no pre-existing test, so this
    also covers the generic gaze/optic-forwarding behaviour this change
    did not intend to touch, not only the new `attack_run_fields`
    threading."""

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def write_speech(self, **kwargs: object) -> None:
        self.calls.append(kwargs)


def test_speech_log_sink_forwards_attack_run_fields() -> None:
    writer = _RecordingSpeechWriter()
    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 5.0
    sink = _speech_log_sink(writer, runner)  # type: ignore[arg-type]

    sink(
        "Come left.",
        False,
        {
            "attack_run_target_contact_id": "CONTACT_1",
            "attack_run_tier": 1,
            "attack_run_azimuth_deg": -7.5,
            "attack_run_elevation_deg": 0.0,
        },
        None,
        None,
        None,
        None,
    )

    assert len(writer.calls) == 1
    call = writer.calls[0]
    assert call["text"] == "Come left."
    assert call["attack_run_target_contact_id"] == "CONTACT_1"
    assert call["attack_run_tier"] == 1
    assert call["attack_run_azimuth_deg"] == -7.5
    assert call["attack_run_elevation_deg"] == 0.0


def test_speech_log_sink_omits_attack_run_fields_for_an_ordinary_line() -> None:
    writer = _RecordingSpeechWriter()
    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 5.0
    sink = _speech_log_sink(writer, runner)  # type: ignore[arg-type]

    sink("Scanning right.", False, None, None, None, None, None)

    assert len(writer.calls) == 1
    call = writer.calls[0]
    assert call["text"] == "Scanning right."
    assert call["attack_run_target_contact_id"] is None
    assert call["attack_run_tier"] is None
    assert call["attack_run_azimuth_deg"] is None
    assert call["attack_run_elevation_deg"] is None


def test_speech_log_sink_forwards_ownship_attitude() -> None:
    """See `_speech_log_sink`'s own docstring. `runner.last_ownship_state`
    must be read at the moment of the call, the same live-read reasoning
    the gaze/optic fields already follow."""
    writer = _RecordingSpeechWriter()
    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 5.0
    runner.last_ownship_state = OwnshipState(
        t_sim=5.0,
        x=100.0,
        z=200.0,
        alt_m=450.0,
        heading_true_deg=270.0,
        pitch_deg=-3.5,
        bank_deg=12.0,
    )
    sink = _speech_log_sink(writer, runner)  # type: ignore[arg-type]

    sink("Lined up, obstructed.", False, None, None, None, None, None)

    assert len(writer.calls) == 1
    call = writer.calls[0]
    assert call["ownship_pitch_deg"] == -3.5
    assert call["ownship_bank_deg"] == 12.0
    assert call["ownship_heading_true_deg"] == 270.0
    assert call["ownship_alt_m"] == 450.0


def test_speech_log_sink_omits_ownship_attitude_before_first_poll() -> None:
    """`runner.last_ownship_state` is `None` until the first poll
    completes -- the same "nothing to report yet" case
    `_render_eyesight_frame` already guards against. Must come through
    as `None`, never a fabricated `0.0` that would read as "level,
    unbanked"."""
    writer = _RecordingSpeechWriter()
    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 5.0
    sink = _speech_log_sink(writer, runner)  # type: ignore[arg-type]

    sink("Scanning right.", False, None, None, None, None, None)

    assert len(writer.calls) == 1
    call = writer.calls[0]
    assert call["ownship_pitch_deg"] is None
    assert call["ownship_bank_deg"] is None
    assert call["ownship_heading_true_deg"] is None
    assert call["ownship_alt_m"] is None


def test_speech_log_sink_forwards_correlation_and_push_timing() -> None:
    """`_print`'s own four latest arguments relayed straight through to
    `write_speech`."""
    writer = _RecordingSpeechWriter()
    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 5.0
    sink = _speech_log_sink(writer, runner)  # type: ignore[arg-type]

    sink("Target, armour, 2 o'clock.", False, None, "corr-1", 100.0, 100.05, 0.05)

    assert len(writer.calls) == 1
    call = writer.calls[0]
    assert call["correlation_id"] == "corr-1"
    assert call["push_sent_wall"] == 100.0
    assert call["push_acked_wall"] == 100.05
    assert call["push_duration_s"] == 0.05


def test_speech_log_sink_omits_correlation_and_push_timing_when_absent() -> None:
    writer = _RecordingSpeechWriter()
    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 5.0
    sink = _speech_log_sink(writer, runner)  # type: ignore[arg-type]

    sink("Scanning right.", False, None, None, None, None, None)

    assert len(writer.calls) == 1
    call = writer.calls[0]
    assert call["correlation_id"] is None
    assert call["push_sent_wall"] is None
    assert call["push_acked_wall"] is None
    assert call["push_duration_s"] is None


def test_apply_active_gaze_sets_scan_plan_only_on_naked_eye_sources() -> None:
    tasks = TaskStore()
    tasks.create(
        "scan_area",
        _relative_area("AREA_1", "ahead"),
        created_sim=0.0,
        deadline_sim=60.0,
        reason="scan-area",
    )
    naked_eye = _naked_eye_source()
    fake = FakeSource([])
    sources = [fake, naked_eye]

    _apply_active_gaze(sources, tasks)

    assert naked_eye.scan_plan == ScanPlan(commanded_sector="ahead", command_t_sim=0.0)
    assert not hasattr(fake, "scan_plan")


def test_apply_active_gaze_sets_station_default_copilot() -> None:
    """`station` defaults to `STATION_CO_PILOT`, a true no-op for every
    caller that passes no opinion."""
    from perception.cockpit_mask import STATION_CO_PILOT

    naked_eye = _naked_eye_source()

    _apply_active_gaze([naked_eye], TaskStore())

    assert naked_eye.station == STATION_CO_PILOT


def test_apply_active_gaze_sets_station_from_argument() -> None:
    """Passing `station=STATION_PILOT` reaches the naked-eye source's own
    `station` field."""
    from perception.cockpit_mask import STATION_PILOT

    naked_eye = _naked_eye_source()

    _apply_active_gaze([naked_eye], TaskStore(), station=STATION_PILOT)

    assert naked_eye.station == STATION_PILOT


def test_apply_active_gaze_resets_to_free_scan_when_nothing_is_pending() -> None:
    naked_eye = _naked_eye_source()
    naked_eye.scan_plan = ScanPlan(commanded_sector="ahead", command_t_sim=0.0)

    _apply_active_gaze([naked_eye], TaskStore())

    assert naked_eye.scan_plan == FREE_SCAN_PLAN


# -- _apply_active_gaze's desired/actual aim split ----------------------------


def test_apply_active_gaze_builds_the_scan_plan_from_actual_aim() -> None:
    """With no prior `optic_state`, `advance_sight_aim`'s pass-through
    body makes actual equal desired instantly -- the `ScanPlan` the naked
    eye source receives must still come from the decision's own
    azimuth/elevation."""
    from belief.optic_policy import OpticDecision
    from perception.optics import BINOCULAR_OPTIC

    naked_eye = _naked_eye_source()
    decision = OpticDecision(
        optic=BINOCULAR_OPTIC, look_azimuth_deg=12.0, look_elevation_deg=-3.0
    )

    _apply_active_gaze([naked_eye], TaskStore(), decision=decision)

    assert naked_eye.scan_plan == ScanPlan.fixed_look_at(
        azimuth_deg=12.0, elevation_deg=-3.0
    )


def test_apply_active_gaze_returns_the_updated_optic_state_with_actual_aim_set() -> (
    None
):
    from belief.optic_policy import OpticDecision, OpticState
    from perception.optics import BINOCULAR_OPTIC

    naked_eye = _naked_eye_source()
    decision = OpticDecision(
        optic=BINOCULAR_OPTIC, look_azimuth_deg=12.0, look_elevation_deg=-3.0
    )

    updated_state = _apply_active_gaze(
        [naked_eye], TaskStore(), decision=decision, optic_state=OpticState()
    )

    assert updated_state is not None
    assert updated_state.actual_aim_azimuth_deg == 12.0
    assert updated_state.actual_aim_elevation_deg == -3.0


def test_apply_active_gaze_clears_actual_aim_when_no_look_is_commanded() -> None:
    """A stale actual aim from the last glass phase must not linger once
    `decide` has gone back to `SCANNING` (no fixed look, `OpticDecision`'s
    azimuth/elevation both `None`) -- mirrors `OpticState.look_azimuth_
    deg`'s own None-while-scanning contract."""
    from belief.optic_policy import OpticDecision, OpticState
    from perception.optics import UNAIDED_OPTIC

    naked_eye = _naked_eye_source()
    prior_state = OpticState(actual_aim_azimuth_deg=12.0, actual_aim_elevation_deg=-3.0)
    decision = OpticDecision(optic=UNAIDED_OPTIC)

    updated_state = _apply_active_gaze(
        [naked_eye], TaskStore(), decision=decision, optic_state=prior_state
    )

    assert updated_state is not None
    assert updated_state.actual_aim_azimuth_deg is None
    assert updated_state.actual_aim_elevation_deg is None


def test_apply_active_gaze_returns_none_when_optic_state_was_never_given() -> None:
    """Every pre-existing caller (including the two tests above this
    section) passes no `optic_state` at all -- the return value must stay
    `None` for them, not manufacture a state nobody asked for."""
    naked_eye = _naked_eye_source()

    updated_state = _apply_active_gaze([naked_eye], TaskStore())

    assert updated_state is None


# -- `_apply_active_gaze`'s `sight_cone`/`suppressed_until_sim` build -------


def test_apply_active_gaze_builds_a_sight_cone_from_the_heads_body_direction() -> None:
    """`[[BL-B80]]`: a sight-tier optic's actual aim comes only from
    `sight_head_body_az_deg`/`sight_head_body_el_deg` (the simulated
    head's own body direction) -- never from `decision.look_azimuth_deg`
    directly, which is belief's *desired* aim."""
    from belief.optic_policy import OpticDecision, OpticState
    from perception.optics import SIGHT_NARROW_OPTIC

    naked_eye = _naked_eye_source()
    decision = OpticDecision(
        optic=SIGHT_NARROW_OPTIC, look_azimuth_deg=12.0, look_elevation_deg=-3.0
    )

    _apply_active_gaze(
        [naked_eye],
        TaskStore(),
        decision=decision,
        optic_state=OpticState(),
        sight_head_body_az_deg=12.0,
        sight_head_body_el_deg=-3.0,
    )

    assert naked_eye.sight_cone is not None
    assert naked_eye.sight_cone.azimuth_deg == 12.0
    assert naked_eye.sight_cone.half_angle_deg == SIGHT_NARROW_OPTIC.fov_half_angle_deg
    assert naked_eye.sight_cone.depth_m == SIGHT_NARROW_OPTIC.range_cap_m


def test_apply_active_gaze_sight_tier_with_no_head_direction_builds_no_cone() -> None:
    """The head not yet `free` (`sight_head_body_*_deg is None`) -- no
    aim to perceive through, regardless of what belief desires."""
    from belief.optic_policy import OpticDecision, OpticState
    from perception.optics import SIGHT_NARROW_OPTIC

    naked_eye = _naked_eye_source()
    decision = OpticDecision(
        optic=SIGHT_NARROW_OPTIC, look_azimuth_deg=12.0, look_elevation_deg=-3.0
    )

    _apply_active_gaze(
        [naked_eye], TaskStore(), decision=decision, optic_state=OpticState()
    )

    assert naked_eye.sight_cone is None


def test_apply_active_gaze_builds_no_cone_for_a_non_sight_optic() -> None:
    """`Optic.regard_azimuth_half_deg is None` for `UNAIDED_OPTIC`/
    `BINOCULAR_OPTIC` -- neither is pointed/slewed, so neither gets a
    cone, even with a fixed look commanded (e.g. a binocular glass)."""
    from belief.optic_policy import OpticDecision, OpticState
    from perception.optics import BINOCULAR_OPTIC

    naked_eye = _naked_eye_source()
    decision = OpticDecision(
        optic=BINOCULAR_OPTIC, look_azimuth_deg=12.0, look_elevation_deg=-3.0
    )

    _apply_active_gaze(
        [naked_eye], TaskStore(), decision=decision, optic_state=OpticState()
    )

    assert naked_eye.sight_cone is None


def test_apply_active_gaze_builds_no_cone_while_sighting_is_idle() -> None:
    """No fixed look commanded (idle-wide sighting,
    `decision.look_azimuth_deg is None`) -- actual aim is cleared, so there
    is no committed direction to point a cone at. The cone only follows a
    *committed* aim, never a teleporting one."""
    from belief.optic_policy import OpticDecision, OpticState
    from perception.optics import SIGHT_WIDE_OPTIC

    naked_eye = _naked_eye_source()
    prior_state = OpticState(actual_aim_azimuth_deg=12.0, actual_aim_elevation_deg=-3.0)
    decision = OpticDecision(optic=SIGHT_WIDE_OPTIC)

    _apply_active_gaze(
        [naked_eye], TaskStore(), decision=decision, optic_state=prior_state
    )

    assert naked_eye.sight_cone is None


def test_apply_active_gaze_sets_suppressed_until_sim_from_optic_state() -> None:
    from belief.optic_policy import OpticState

    naked_eye = _naked_eye_source()

    _apply_active_gaze(
        [naked_eye],
        TaskStore(),
        optic_state=OpticState(hands_busy_until_sim=42.0),
    )

    assert naked_eye.suppressed_until_sim == 42.0


def test_apply_active_gaze_suppressed_until_sim_is_none_by_default() -> None:
    naked_eye = _naked_eye_source()

    _apply_active_gaze([naked_eye], TaskStore())

    assert naked_eye.suppressed_until_sim is None


def test_run_once_wires_the_active_gaze_onto_a_naked_eye_source() -> None:
    # End-to-end: a pending scan-left task registered on the store the
    # runner ticks must be visible to a real NakedEyePerceptionSource by
    # the time `run_once` polls it -- this is the wiring that makes an F10
    # "scan left" command change what Petrovich can actually see.
    telemetry = _telemetry_dict()
    store = ContactStore()
    tasks = TaskStore()
    tasks.create(
        "scan_area",
        _relative_area("AREA_1", "left"),
        created_sim=0.0,
        deadline_sim=600.0,
        reason="scan-area",
    )
    naked_eye = _naked_eye_source()
    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(telemetry),  # type: ignore[arg-type]
        sources=[naked_eye],
        store=store,
        tasks=tasks,
    )

    runner.run_once()

    assert naked_eye.scan_plan == ScanPlan(commanded_sector="left", command_t_sim=0.0)


def test_run_once_compass_scan_actually_changes_naked_eye_gaze() -> None:
    # A compass scan ("scan north") must change the gaze the naked-eye
    # source is actually handed, not merely register an
    # `AttentionArea`/`PendingIntent` and speak a readback while
    # `NakedEyePerceptionSource.scan_plan` stays `FREE_SCAN_PLAN` (the pilot
    # hearing "Scanning north" while Petrovich keeps free-scanning).
    telemetry = _telemetry_dict()  # heading_true_rad=0.0 -- nose points north
    store = ContactStore()
    tasks = TaskStore()
    tasks.create(
        "scan_area",
        _sector_area("AREA_1", "N"),
        created_sim=0.0,
        deadline_sim=600.0,
        reason="scan-area",
    )
    naked_eye = _naked_eye_source()
    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(telemetry),  # type: ignore[arg-type]
        sources=[naked_eye],
        store=store,
        tasks=tasks,
    )

    runner.run_once()

    # The scan plan actually assigned to the source is a real commanded
    # one, not free scan -- heading 0 puts north dead ahead, so the
    # resolved legs are dead-ahead-and-either-side (11, 12, 1).
    assert naked_eye.scan_plan == ScanPlan(
        commanded_sector=None, command_t_sim=0.0, commanded_legs=(11, 12, 1)
    )
    # And the gaze it resolves to genuinely differs from what free scan
    # would have produced at the same t_sim -- this is the property that
    # actually matters: Petrovich's eyes moved differently because of the
    # command, not merely that a differently-shaped object got assigned.
    commanded_gaze = gaze_at(3.0, naked_eye.scan_plan)
    free_scan_gaze = gaze_at(3.0, FREE_SCAN_PLAN)
    assert commanded_gaze != free_scan_gaze


def test_run_once_pushes_look_direction_on_change_only() -> None:
    """The look-direction command is pushed from the same `scan_plan` the
    naked-eye source is handed (one source of truth), and only when it
    changes -- a second poll with an unchanged gaze must not re-push."""
    telemetry = _telemetry_dict()
    store = ContactStore()
    tasks = TaskStore()
    naked_eye = _naked_eye_source()
    client = FakeAircraftClient(telemetry)
    runner = ConsolePerceptionRunner(
        aircraft_client=client,  # type: ignore[arg-type]
        sources=[naked_eye],
        store=store,
        tasks=tasks,
    )

    runner.run_once()

    assert len(client.look_direction_pushes) == 1
    hour, fov_half_deg = client.look_direction_pushes[0]
    assert 0 <= hour <= 11
    assert fov_half_deg == LOOK_DIRECTION_FOV_HALF_DEG

    # Same telemetry (same t_sim via FakeAircraftClient, same scan_plan) --
    # the resolved gaze is identical, so no second push.
    runner.run_once()
    assert len(client.look_direction_pushes) == 1


# -- _poll_transcripts --------------------------------------------------------


class FakeSpeechInputClient:
    """Stands in for `belief.audio_client.AudioAdapterClient` for
    `_poll_transcripts` -- returns a fixed list of transcript dicts once,
    then empty (mirroring `GET /transcripts/poll`'s real drain-on-GET
    behaviour), or raises `AudioAdapterError` if `should_fail` is set."""

    def __init__(
        self,
        transcripts: list[dict[str, object]] | None = None,
        should_fail: bool = False,
    ) -> None:
        self._transcripts = transcripts if transcripts is not None else []
        self.should_fail = should_fail
        self.poll_count = 0
        self.polled_modes: list[frozenset[str] | None] = []

    def get_transcripts(
        self, modes: frozenset[str] | None = None
    ) -> tuple[list[dict[str, object]], str | None]:
        self.poll_count += 1
        self.polled_modes.append(modes)
        if self.should_fail:
            raise AudioAdapterError("poll failed (test double)")
        drained = self._transcripts
        self._transcripts = []
        return drained, None


def test_poll_transcripts_dispatches_a_matched_command_through_handle_transcript() -> (
    None
):
    console = CrewConsole(store=ContactStore())
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "scan left",
                "confidence": 0.9,
                "token": "scan_left",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
                "t_wall": 100.0,
            }
        ]
    )
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert client.poll_count == 1


def test_poll_transcripts_reports_flying_exactly_while_he_has_controls() -> None:
    """[[BL-B175]]: every poll carries `active_modes`, so audio-adapter
    fits its whisper prompt to a handover within one poll."""
    console = CrewConsole(store=ContactStore())
    client = FakeSpeechInputClient()
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    console.flight_authority_state = replace(
        console.flight_authority_state, fd_mode="m1"
    )
    _poll_transcripts(client, console, now_sim=1.0)  # type: ignore[arg-type]
    assert [m is not None and "flying" in m for m in client.polled_modes] == [
        False,
        True,
    ]


def test_poll_transcripts_logs_each_utterance_to_the_normal_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Every incoming player utterance gets one INFO line on body's own
    logger, the one `_configure_logger_for_main` makes visible by default,
    whether or not `--speech-log` is set."""
    console = CrewConsole(store=ContactStore())
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "scan left",
                "confidence": 0.873,
                "token": "scan_left",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
            }
        ]
    )
    with caplog.at_level(logging.INFO, logger=body_module.__name__):
        _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    messages = [
        r.getMessage() for r in caplog.records if r.name == body_module.__name__
    ]
    assert '-> "scan left", confidence 0.87' in messages


def test_poll_transcripts_addressed_no_match_falls_through_to_the_brain() -> None:
    """A `token=None, verb_anchored=False` transcript (not a command
    attempt at all) must reach the ordinary typed-text path, exactly like
    `handle_transcript`'s fallthrough test -- and the wire's own
    `"addressed": True` field is what still routes it on to the brain from
    there, through `_poll_transcripts`' real field-by-field parse, not
    just at `CrewConsole`'s own level."""
    escalated: list[str] = []

    class _RecordingBrainClient:
        def handle(self, payload: object) -> None:
            escalated.append("sent")

        def awaiting_reply_id(self) -> str | None:
            return None

        def poll_replies(self) -> list[object]:
            return []

        def available(self) -> bool:
            return True

    console = CrewConsole(store=ContactStore(), brain_client=_RecordingBrainClient())  # type: ignore[arg-type]
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "Petrovich, the tanks are on the ridge",
                "confidence": 0.5,
                "token": None,
                "match_ratio": 0.0,
                "verb_anchored": False,
                "ambiguous": False,
                "t_wall": 100.0,
                "addressed": True,
            }
        ]
    )
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert escalated == ["sent"]


def test_poll_transcripts_unaddressed_no_match_never_reaches_the_brain() -> None:
    """The same transcript with no wake word -- and an item carrying no
    `"addressed"` key at all, the shape an older `audio-adapter` sends --
    is answered deterministically and never escalated. The absent-key case
    is this test's own point: additive means an old adapter's silence on
    the field must read as `False`, not get skipped as a malformed row."""
    escalated: list[str] = []

    class _RecordingBrainClient:
        def handle(self, payload: object) -> None:
            escalated.append("sent")

        def awaiting_reply_id(self) -> str | None:
            return None

        def poll_replies(self) -> list[object]:
            return []

        def available(self) -> bool:
            return True

    console = CrewConsole(store=ContactStore(), brain_client=_RecordingBrainClient())  # type: ignore[arg-type]
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "the tanks are on the ridge",
                "confidence": 0.5,
                "token": None,
                "match_ratio": 0.0,
                "verb_anchored": False,
                "ambiguous": False,
                "t_wall": 100.0,
            }
        ]
    )
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert escalated == []


def test_poll_transcripts_empty_queue_dispatches_nothing() -> None:
    console = CrewConsole(store=ContactStore())
    client = FakeSpeechInputClient(transcripts=[])
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert client.poll_count == 1


def test_poll_transcripts_failed_poll_degrades_without_raising() -> None:
    console = CrewConsole(store=ContactStore())
    client = FakeSpeechInputClient(should_fail=True)
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]


def test_poll_transcripts_reports_failure_and_recovery_through_the_shared_reporter(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """With a real `ConnectionReporter` wired (`main()`'s own posture, not
    the `None`-fallback the test above exercises), a failed poll reports
    through it -- once, on the transition -- instead of a full traceback,
    and a later successful poll announces recovery."""
    console = CrewConsole(store=ContactStore())
    console.audio_adapter_reporter = body_module.ConnectionReporter(
        body_module.logger, label="audio adapter"
    )
    client = FakeSpeechInputClient(should_fail=True)

    with caplog.at_level(logging.INFO, logger=body_module.__name__):
        _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
        _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
        client.should_fail = False
        _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]

    messages = [
        r.getMessage() for r in caplog.records if r.name == body_module.__name__
    ]
    assert messages == [
        "audio adapter disconnected (poll failed (test double))",
        "audio adapter connected",
    ], messages


def test_poll_transcripts_skips_malformed_items() -> None:
    console = CrewConsole(store=ContactStore())
    client = FakeSpeechInputClient(
        transcripts=[
            {"transcript": 123, "confidence": 0.9, "token": None},  # bad shape
            {
                "transcript": "scan left",
                "confidence": 0.9,
                "token": "scan_left",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
                "t_wall": 100.0,
            },
        ]
    )
    # Must not raise, and the well-formed second item must still dispatch.
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert client.poll_count == 1


class _RecordingCrewConsole:
    """Stands in for `CrewConsole` in `_poll_transcripts` -- records the
    exact arguments `handle_transcript` was called with, so a slots round
    trip through this function can be asserted without standing up a real
    `EnrichmentContext`/`TaskStore` (that belongs to `test_crew_console.
    py`'s own, deeper `handle_command`/`_handle_scan` tests)."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str | None, dict[str, int | str] | None]] = []
        #: `correlation_id` for every call, in order -- kept separate from
        #: `calls` so every existing assertion on that tuple (transcript/
        #: token/slots only) keeps working unchanged.
        self.correlation_ids: list[str | None] = []
        #: The resolved `ptt_release_wall` for every call, in order.
        self.ptt_release_walls: list[float | None] = []
        #: `_poll_transcripts` reads this field on both its success and
        #: failure paths -- `None` is the true-no-op fallback every test not
        #: exercising the reporter itself expects.
        self.audio_adapter_reporter: body_module.ConnectionReporter | None = None

    def current_crew_state(self) -> CrewState:
        """`[[BL-B175]]`: `_poll_transcripts` reads the modes off this."""
        return CrewConsole(store=ContactStore()).current_crew_state()

    def handle_transcript(
        self,
        transcript: str,
        confidence: float,
        token: str | None,
        match_ratio: float,
        verb_anchored: bool,
        ambiguous: bool,
        now_sim: float,
        slots: dict[str, int | str] | None = None,
        correlation_id: str | None = None,
        addressed: bool = False,
        ptt_release_wall: float | None = None,
    ) -> list[str]:
        self.calls.append((transcript, token, slots))
        self.correlation_ids.append(correlation_id)
        self.ptt_release_walls.append(ptt_release_wall)
        return []


def test_poll_transcripts_threads_slots_into_handle_transcript() -> None:
    """A parsed slot (including `bearing_degrees`, carried in `slots`) must
    survive the `TranscriptEvent` wire and reach `handle_transcript`."""
    console = _RecordingCrewConsole()
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "scan bearing three two zero",
                "confidence": 0.9,
                "token": "scan_bearing_deg",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
                "t_wall": 100.0,
                "slots": {"bearing_degrees": 320},
            }
        ]
    )
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert console.calls == [
        ("scan bearing three two zero", "scan_bearing_deg", {"bearing_degrees": 320})
    ]
    assert console.correlation_ids == [None]


def test_poll_transcripts_threads_correlation_id_into_handle_transcript() -> None:
    """The voice-latency correlation id is threaded through."""
    console = _RecordingCrewConsole()
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "scan left",
                "confidence": 0.9,
                "token": "scan_left",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
                "t_wall": 100.0,
                "correlation_id": "corr-abc123",
            }
        ]
    )
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert console.correlation_ids == ["corr-abc123"]


def test_poll_transcripts_uses_the_real_ptt_release_wall_when_carried() -> None:
    """The capture side's own `t_ptt_release_wall` wins when the clip
    carried one."""
    console = _RecordingCrewConsole()
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "mark here",
                "confidence": 0.9,
                "token": "mark_here",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
                "t_wall": 100.0,
                "t_ptt_release_wall": 97.5,
            }
        ]
    )
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert console.ptt_release_walls == [97.5]


def test_poll_transcripts_falls_back_to_t_wall_when_no_release_timestamp() -> None:
    """The "close enough" chain: no `t_ptt_release_wall` (an older capture
    process, or a direct `curl`) falls back to `t_wall`
    (recognition-receipt time), never straight to `None`/the live sample,
    for a real transcript."""
    console = _RecordingCrewConsole()
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "mark here",
                "confidence": 0.9,
                "token": "mark_here",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
                "t_wall": 100.0,
            }
        ]
    )
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert console.ptt_release_walls == [100.0]


def test_poll_transcripts_skips_items_with_a_non_finite_release_timestamp() -> None:
    console = _RecordingCrewConsole()
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "mark here",
                "confidence": 0.9,
                "token": "mark_here",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
                "t_wall": 100.0,
                "t_ptt_release_wall": math.nan,
            }
        ]
    )
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert console.calls == []


def test_poll_transcripts_skips_items_with_a_non_string_correlation_id() -> None:
    console = _RecordingCrewConsole()
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "scan left",
                "confidence": 0.9,
                "token": "scan_left",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
                "t_wall": 100.0,
                "correlation_id": 123,  # wrong type, must be skipped
            }
        ]
    )
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert console.calls == []


def test_poll_transcripts_skips_items_with_slots_that_are_not_a_dict() -> None:
    console = _RecordingCrewConsole()
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "scan bearing three two zero",
                "confidence": 0.9,
                "token": "scan_bearing_deg",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
                "t_wall": 100.0,
                "slots": "not-a-dict",  # wrong shape, must be skipped
            }
        ]
    )
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert console.calls == []


def test_poll_transcripts_skips_items_with_a_malformed_slot_value() -> None:
    """A `slots` value must be `int | str`, or a union slot's own bounded
    tagged table (`_is_bounded_slot_dict`) -- a `bool` (an `int` subtype
    in Python) or any other type must be rejected the same way every
    other field's `isinstance` check already excludes `bool` from
    `int`/`float` above."""
    console = _RecordingCrewConsole()
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "scan bearing three two zero",
                "confidence": 0.9,
                "token": "scan_bearing_deg",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
                "t_wall": 100.0,
                "slots": {"bearing_degrees": True},
            }
        ]
    )
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert console.calls == []


def test_poll_transcripts_threads_a_dict_valued_slot_into_handle_transcript() -> None:
    """The mirror of `test_poll_transcripts_threads_slots_into_handle_
    transcript` above, for a union slot's own tagged table (`set_speed`'s
    `speed_target`) rather than a plain scalar. The whole item must not be
    silently dropped (`console.calls == []`) -- "speed two hundred" would
    then do nothing and say nothing."""
    console = _RecordingCrewConsole()
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "speed two hundred",
                "confidence": 0.9,
                "token": "set_speed",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
                "t_wall": 100.0,
                "slots": {"speed_target": {"kind": "number", "value": 200}},
            }
        ]
    )
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert console.calls == [
        (
            "speed two hundred",
            "set_speed",
            {"speed_target": {"kind": "number", "value": 200}},
        )
    ]


def test_poll_transcripts_skips_items_with_an_oversized_slot_dict() -> None:
    """`_is_bounded_slot_dict`'s own key-count bound (`_MAX_SLOT_DICT_
    KEYS`) -- a dict value is admitted, but not an arbitrary one; one
    with more keys than any real tagged table ever carries is rejected
    exactly like a malformed scalar."""
    console = _RecordingCrewConsole()
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "speed two hundred",
                "confidence": 0.9,
                "token": "set_speed",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
                "t_wall": 100.0,
                "slots": {"speed_target": {"a": 1, "b": 2, "c": 3, "d": 4, "e": 5}},
            }
        ]
    )
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert console.calls == []


def test_poll_transcripts_skips_items_with_a_nested_slot_dict() -> None:
    """`_is_bounded_slot_dict` admits exactly one level of nesting -- a
    dict whose own value is itself a dict (two levels deep) is rejected,
    not recursively admitted; this is the depth bound the security
    finding asked for, since `sandbox.table_from` has no depth limit of
    its own to fall back on."""
    console = _RecordingCrewConsole()
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "speed two hundred",
                "confidence": 0.9,
                "token": "set_speed",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
                "t_wall": 100.0,
                "slots": {"speed_target": {"kind": "number", "value": {"nested": 1}}},
            }
        ]
    )
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert console.calls == []


def test_poll_transcripts_drives_a_real_speed_two_hundred_wire_item_to_set_speed() -> (
    None
):
    """End to end, real `rules.engine`/`rules.sandbox`/the shipped
    `flight.lua` -- not a double anywhere on the dispatch path -- because
    the gap Required Fix 1 closed was exactly this boundary: every other
    test either drives `_poll_transcripts` against a recording double
    (never reaching a real rule) or drives `handle_command`/`run_rule`
    directly (never crossing the wire filter this fix changed). Mirrors
    `test_rules_flight_actions.py`'s own `_dispatching_console` wiring,
    kept local rather than imported across test files (no existing
    precedent for that in this subproject)."""
    console = CrewConsole(store=ContactStore())
    console.parked_flight_state = replace(ParkedFlightState(), parked_active=True)
    # `flight_mode()`/`current_crew_state()` read `flight_authority_state`.
    console.flight_authority_state = replace(
        console.flight_authority_state, fd_mode="m2"
    )
    sandbox = RuleSandbox()
    ctx = ActionContext(console=console)
    rule_set = RuleSet.load(DEFAULT_RULES_DIR, sandbox, ACTION_NAMESPACES, ctx)

    def runner(
        token: str, slots: dict[str, int | str] | None
    ) -> tuple[list[str], bool]:
        outcome = run_rule(rule_set, token, slots, sandbox)
        return outcome.lines, outcome.error

    console.rule_runner = runner
    console.set_enabled_rule_ids(
        frozenset(rule_set.rules),
        {rid: r.category for rid, r in rule_set.rules.items()},
    )
    client = FakeSpeechInputClient(
        transcripts=[
            {
                "transcript": "speed two hundred",
                "confidence": 0.9,
                "token": "set_speed",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
                "t_wall": 100.0,
                "slots": {"speed_target": {"kind": "number", "value": 200}},
            }
        ]
    )
    _poll_transcripts(client, console, now_sim=0.0)  # type: ignore[arg-type]
    assert console.ai_pilot_goal_transition == AiPilotGoalRequest(
        param="speed", speed_kmh=200.0
    )


def test_a_player_command_lowers_the_binoculars() -> None:
    """User's rule: "not a special case per command... the pilot asking for
    something is itself evidence" -- wired through a counter rather than a callback:
    `_run_crew_text_poll_loop` asks "did the player ask for anything just
    now" by comparing `CrewConsole.commands_handled` across one poll
    iteration, then lowers the binoculars if it changed. Reproduces that
    exact conditional (see `body._run_crew_text_poll_loop`) rather than
    checking the counter and `lower_binoculars` as two unrelated facts:
    a resolvable F10 token would pass such a test whichever surface
    actually incremented the counter, hiding a free-form request that did
    not.

    **Drives the free-form typed path** (`handle_line`, not
    `handle_command`) and asserts the binoculars actually come down as a
    consequence, not merely that the counter moved."""
    from belief.crew_console import CrewConsole
    from belief.optic_policy import OpticPhase, OpticState, lower_binoculars

    store = ContactStore()
    store.ingest(
        [
            Observation(
                id="OBS_1",
                contact_id=None,
                t_sim=0.0,
                t_wall=0.0,
                source=SOURCE_PETROVICH_DETECTION_ASSOCIATED,
                classification_raw="BMP-2",
                bearing_deg=0.0,
                range_m=1000.0,
                ownship_at_observation=OwnshipState(
                    t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0
                ),
                derived_world_position=DerivedWorldPosition(
                    x=99999.0, z=99999.0, confidence=0.9, method="bearing_range_terrain"
                ),
                provenance="test_fixture",
                classification_level=2,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    contact_id = store.contacts[0].id

    console = CrewConsole(store=store)
    optic_state = OpticState(
        phase=OpticPhase.GLASSING,
        phase_started_sim=0.0,
        look_azimuth_deg=30.0,
        look_elevation_deg=-5.0,
    )

    commands_before = console.commands_handled
    readback_lines = console.handle_line(f"watch {contact_id}", now_sim=1.0)
    assert readback_lines == [f"Watching {contact_id}."]  # a real free-form request

    if console.commands_handled != commands_before:
        optic_state = lower_binoculars(optic_state, now_sim=1.0)

    assert optic_state.phase is OpticPhase.SCANNING
    assert optic_state.look_azimuth_deg is None


def test_follow_already_on_target_does_not_lower_the_binoculars() -> None:
    """The one carve-out to the rule above: `follow <target>` naming the
    contact already being glassed is a request to continue, not to stop --
    lowering and immediately re-pointing at the same target would be
    strictly worse than doing nothing. Reproduces
    `_run_crew_text_poll_loop`'s exact conditional (mirroring
    `test_a_player_command_lowers_the_binoculars`'s own reproduction
    above), extended with the carve-out, rather than checking
    `already_on_target`'s arithmetic and `lower_binoculars` as two
    unrelated facts."""
    from belief.optic_policy import OpticPhase, OpticState, lower_binoculars

    console = CrewConsole(store=ContactStore())
    optic_state = OpticState(
        phase=OpticPhase.GLASSING,
        phase_started_sim=0.0,
        look_azimuth_deg=30.0,
        look_elevation_deg=-5.0,
        look_contact_id="CONTACT_1",
    )

    commands_before = console.commands_handled
    console.commands_handled += 1  # simulate a dispatched "follow CONTACT_1"
    console.last_command_target_contact_id = "CONTACT_1"

    if console.commands_handled != commands_before:
        already_on_target = (
            console.last_command_target_contact_id is not None
            and optic_state.phase is OpticPhase.GLASSING
            and optic_state.look_contact_id == console.last_command_target_contact_id
        )
        if not already_on_target:
            optic_state = lower_binoculars(optic_state, now_sim=1.0)

    assert optic_state.phase is OpticPhase.GLASSING
    assert optic_state.look_azimuth_deg == 30.0


def test_follow_off_target_still_lowers_the_binoculars() -> None:
    """The other half of the `follow` rule: naming a contact *other* than
    the one currently being glassed lowers the binoculars (so the scan can
    re-point at the named target), just like every other dispatched
    command -- the carve-out is narrow, not a blanket exemption for
    `follow`."""
    from belief.optic_policy import OpticPhase, OpticState, lower_binoculars

    console = CrewConsole(store=ContactStore())
    optic_state = OpticState(
        phase=OpticPhase.GLASSING,
        phase_started_sim=0.0,
        look_azimuth_deg=30.0,
        look_elevation_deg=-5.0,
        look_contact_id="CONTACT_1",
    )

    commands_before = console.commands_handled
    console.commands_handled += 1  # simulate a dispatched "follow CONTACT_2"
    console.last_command_target_contact_id = "CONTACT_2"

    if console.commands_handled != commands_before:
        already_on_target = (
            console.last_command_target_contact_id is not None
            and optic_state.phase is OpticPhase.GLASSING
            and optic_state.look_contact_id == console.last_command_target_contact_id
        )
        if not already_on_target:
            optic_state = lower_binoculars(optic_state, now_sim=1.0)

    assert optic_state.phase is OpticPhase.SCANNING
    assert optic_state.look_azimuth_deg is None


def test_an_unknown_contact_sizes_its_window_from_a_default_profile() -> None:
    """The no-omniscience property of the binocular trigger: a
    presence-level contact has no believed type, so the window is sized
    from the object model's default profile. A Petrovich who sized it by
    what the thing really is would be deciding with knowledge he does not
    have."""
    from belief.optic_policy import improvement_window_m

    unknown_lower, unknown_upper = improvement_window_m(
        "OP_GROUPSOMETHING", current_level="presence"
    )
    assert unknown_upper > unknown_lower > 0.0

    known_lower, known_upper = improvement_window_m("T-72", current_level="presence")
    assert (unknown_lower, unknown_upper) != (known_lower, known_upper)


def test_observ_off_command_stops_the_sight_through_the_real_poll_loop() -> None:
    """Exercised through the actual command -> drain -> decide sequence,
    not just `optic_policy`'s own unit tests (same pattern
    `test_a_player_command_lowers_the_binoculars` uses for the binocular
    case) -- a gap here is invisible to tests that do not drive this path
    end to end.

    **Scope note (`[[BL-B80]]`):** the local snippet below reproduces only
    the hands-busy-suppression/cockpit-write half of the
    `observ_transition == "off"` drain block, which is what production
    code does on that command. It does **not** cover `home_phase`, which
    is derived every poll from the *observed* arg-886 edge in `run_once`,
    not from this command. `optic_state.home_phase` is set directly below
    rather than through any reproduced drain logic, purely so `decide`'s
    phase dispatch has a starting state to suppress from."""
    from dataclasses import replace as _replace

    from belief.crew_console import CrewConsole
    from belief.optic_policy import (
        HANDS_BUSY_DURATION_S,
        OpticPhase,
        OpticState,
        decide,
    )

    console = CrewConsole(store=ContactStore(), tasks=TaskStore())
    optic_state = OpticState(
        phase=OpticPhase.SIGHTING,
        phase_started_sim=0.0,
        home_phase=OpticPhase.SIGHTING,
        look_contact_id="CONTACT_1",
        look_started_sim=0.0,
    )

    # The real command surface: "Observ off" sets the transition
    # immediately -- the line itself is spoken by the engine when the
    # `observ-off` sequence row completes, not returned here.
    install_rules(console, aircraft_type="Mi-24P")
    lines = console.handle_command("observ_off", now_sim=1.0)
    assert lines == []
    assert console.observ_transition == "off"

    # ...and the poll loop's own drain block (body.py) is what actually
    # touches `optic_state` -- reproduced verbatim rather than invoking the
    # whole runner.
    if console.observ_transition == "off":
        optic_state = _replace(
            optic_state,
            home_phase=OpticPhase.SCANNING,
            hands_busy_until_sim=1.0 + HANDS_BUSY_DURATION_S,
        )
        console.observ_transition = None

    # While the 1 s hand movement is still running, decide() suppresses
    # every optic -- the sight already stops speaking for Petrovich, even
    # though `phase` has not yet formally left SIGHTING.
    optic_state, decision = decide(
        optic_state,
        now_sim=1.0,
        scan_cycle_period_s=10.0,
        targets=[],
        steady=True,
    )
    assert decision.suppressed is True

    # The very next poll after the hand movement elapses: phase leaves
    # SIGHTING immediately, not after SIGHT_MAX_DWELL_S.
    optic_state, decision = decide(
        optic_state,
        now_sim=1.0 + HANDS_BUSY_DURATION_S,
        scan_cycle_period_s=10.0,
        targets=[],
        steady=True,
    )
    assert optic_state.phase is OpticPhase.SCANNING
    assert optic_state.home_phase is OpticPhase.SCANNING
    assert optic_state.look_contact_id is None


def test_an_unrelated_superseding_command_does_not_abandon_a_running_look() -> None:
    """`review-stage2.md` Required Fix 1: `point_request_transition` is
    set to `"clear"` for *every* `_POINT_LOOK_SUPERSEDING_TOKENS` entry --
    not just `look`/`scan`, but `select_target`/`follow`/`engage`/... --
    regardless of whether a bounded look was ever running. Applying it
    unconditionally reset `OpticState.look_started_sim`, which is also the
    sight's own per-target look clock (`_decide_sighting`'s mid-look
    continuation check). That silently abandoned a real, in-progress
    contact look: `look_contact_id` was dropped and its `pending_
    attempted_at_range_m` entry was never committed or cleared, locking
    the contact out of every future look.

    Reproduced the way the poll loop actually drives it: a mid-look
    `OpticState` (as if the sight had already been dwelling on CONTACT_1
    for one poll), then the apply block for a superseding token that has
    nothing to do with any look (`"clear"`, same as `select_target`/
    `follow`/`engage`/... all set unconditionally), then `decide` for the
    next poll. The look must continue onto CONTACT_1, not fall back to
    picking a fresh target."""
    from belief.optic_policy import LookTarget, OpticPhase, OpticState, decide
    from perception.optics import SIGHT_NARROW_OPTIC

    target = LookTarget(
        contact_id="CONTACT_1",
        azimuth_deg=0.0,
        elevation_deg=0.0,
        range_m=5_000.0,
        object_type="T-72",
        current_level="presence",
    )

    # Poll 1: the sight picks CONTACT_1 for a real, in-progress look --
    # the same starting point as `TestFieldOfRegardEnforcement.test_the_
    # look_survives_past_the_poll_that_started_it`.
    state, decision = decide(
        OpticState(
            phase=OpticPhase.SIGHTING,
            phase_started_sim=0.0,
            home_phase=OpticPhase.SIGHTING,
        ),
        now_sim=0.5,
        scan_cycle_period_s=16.0,
        targets=[target],
        steady=True,
    )
    assert state.look_contact_id == "CONTACT_1"
    assert decision.optic is SIGHT_NARROW_OPTIC

    # Between poll 1 and poll 2, the pilot issues an unrelated command
    # (`select_target`/`follow`/`engage`/...) that has nothing to do with
    # any look -- `point_request_transition` is still set to `"clear"`
    # unconditionally for every one of those tokens, and the poll loop's
    # own apply block runs exactly as `_run_crew_text_poll_loop` runs it.
    state = body_module._apply_point_request_transition(state, "clear")

    # Poll 2: the look must continue onto CONTACT_1, not be silently
    # abandoned and re-picked from scratch (which would exclude it, since
    # it is already in `pending_attempted_at_range_m`, and lock it out of
    # every future look).
    state, decision = decide(
        state,
        now_sim=1.5,
        scan_cycle_period_s=16.0,
        targets=[target],
        steady=True,
    )
    assert state.look_contact_id == "CONTACT_1"
    assert decision.optic is SIGHT_NARROW_OPTIC


def test_run_once_caps_a_sight_tier_optic_until_the_head_is_free(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`[[BL-B80]]`: a `run_once`-level test that OBSERV on with the Л5
    gyro-alignment lamp (898, `align_observed`) still off never yields
    `SIGHT_WIDE_OPTIC`/`SIGHT_NARROW_OPTIC`, even when `decide_optic`
    would otherwise choose one -- and that the cap lifts the poll the lamp
    lights, with no special-casing needed (the cap and `SightHead.mode`
    are derived from the identical `align_observed`/`observ_observed`
    inputs, so they can never disagree)."""
    import body as body_module
    from belief.optic_policy import OpticDecision, OpticState
    from perception.optics import BINOCULAR_OPTIC

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0  # airborne
    sim_t = 100.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]

    # OBSERV on, but the gyro is not yet aligned (898 off).
    runner.guidance_unit_state = GuidanceUnitState(
        observ_observed=True, align_observed=False
    )

    def fake_decide_optic(
        state: OpticState, **_kwargs: object
    ) -> tuple[OpticState, OpticDecision]:
        return state, OpticDecision(
            optic=SIGHT_WIDE_OPTIC, look_azimuth_deg=12.0, look_elevation_deg=-3.0
        )

    monkeypatch.setattr(body_module, "decide_optic", fake_decide_optic)

    runner.run_once()

    # Not aligned: capped to BINOCULAR_OPTIC, never the sight-tier optic
    # `decide_optic` chose; the head itself is `caged`, not `free`.
    assert runner.optic is BINOCULAR_OPTIC
    assert runner.sight_head.mode == "caged"
    # The cap only affects the sight tier -- a (capped) binocular look
    # still gets its own pass-through actual aim.
    assert runner.optic_state.actual_aim_azimuth_deg == pytest.approx(12.0)
    assert runner.optic_state.actual_aim_elevation_deg == pytest.approx(-3.0)

    # The lamp lights: the cap lifts the very next poll, with no timer.
    runner.guidance_unit_state = replace(
        runner.guidance_unit_state, align_observed=True
    )
    sim_t += 1.0
    telemetry["dcs_model_time_s"] = sim_t
    runner.run_once()

    assert runner.optic is SIGHT_WIDE_OPTIC
    assert runner.sight_head.mode == "free"
    # One second at SLEW_AZ_DPS/SLEW_EL_DPS (20/10 deg/s) covers the full
    # 12/3 degree move from the caged boresight seed, so the head lands
    # exactly on `decide_optic`'s desired direction in this one poll.
    assert runner.optic_state.actual_aim_azimuth_deg == pytest.approx(12.0)
    assert runner.optic_state.actual_aim_elevation_deg == pytest.approx(-3.0)


def test_run_once_flying_clamps_the_optic_to_naked_eye(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """User's rule: "no optics while Petrovich flies", both modes --
    `run_once(flying=True)` must clamp whatever `decide_optic` chose down
    to `UNAIDED_OPTIC`, the same external-clamp shape the sight-not-ready
    test above pins for a different cap. `flying=False` (the default) must
    not clamp anything -- the companion negative case, so this is not a
    tautology ("show the red when your assertion is that nothing
    happens")."""
    import body as body_module
    from belief.optic_policy import OpticDecision, OpticState
    from perception.optics import BINOCULAR_OPTIC, UNAIDED_OPTIC

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0  # airborne
    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]

    runner.sources = [_naked_eye_source()]

    def fake_decide_optic(
        state: OpticState, **_kwargs: object
    ) -> tuple[OpticState, OpticDecision]:
        return state, OpticDecision(optic=BINOCULAR_OPTIC)

    monkeypatch.setattr(body_module, "decide_optic", fake_decide_optic)

    runner.run_once(flying=False)
    assert runner.optic is BINOCULAR_OPTIC
    assert runner.rule_look is not None
    assert runner.rule_look["optic"] == "binoculars"

    telemetry["dcs_model_time_s"] = 1.0
    runner.run_once(flying=True)
    assert runner.optic is UNAIDED_OPTIC
    gaze = gaze_at(1.0, runner.scan_plan)
    assert runner.rule_look == {
        "azimuth_deg": gaze.center_azimuth_deg,
        "elevation_deg": gaze.center_elevation_deg,
        "optic": "eye",
    }

    runner.optic_state = replace(runner.optic_state, hands_busy_until_sim=3.0)
    telemetry["dcs_model_time_s"] = 2.0
    runner.run_once()
    assert runner.rule_look is None

    telemetry["dcs_model_time_s"] = 3.0
    runner.run_once()
    assert runner.rule_look is not None

    telemetry["altitude_agl_m"] = 0.0
    runner.run_once()
    assert runner.rule_look is None

    telemetry["altitude_agl_m"] = 500.0
    runner.run_once()
    assert runner.rule_look is not None
    runner.reset_for_new_mission()
    assert runner.rule_look is None


def test_run_once_pilot_seat_caps_sight_to_binoculars_not_flying(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`run_once(flying=False, seat="pilot")` must cap a chosen sight-tier
    optic to `BINOCULAR_OPTIC`, the same cap value the sight-not-ready test
    above pins, never all the way down to `UNAIDED_OPTIC` -- binoculars
    stay available in the pilot seat while not flying."""
    import body as body_module
    from belief.optic_policy import OpticDecision, OpticState
    from perception.optics import BINOCULAR_OPTIC

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0  # airborne
    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    runner.guidance_unit_state = GuidanceUnitState(
        observ_observed=True, align_observed=True
    )

    def fake_decide_optic(
        state: OpticState, **_kwargs: object
    ) -> tuple[OpticState, OpticDecision]:
        return state, OpticDecision(optic=SIGHT_WIDE_OPTIC)

    monkeypatch.setattr(body_module, "decide_optic", fake_decide_optic)

    runner.run_once(flying=False, seat="pilot")

    assert runner.optic is BINOCULAR_OPTIC


def test_run_once_pilot_seat_flying_still_caps_to_naked_eye(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The flying clamp still runs after the seat cap: pilot seat AND
    flying together yield `UNAIDED_OPTIC`, never binoculars."""
    import body as body_module
    from belief.optic_policy import OpticDecision, OpticState
    from perception.optics import UNAIDED_OPTIC

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0  # airborne
    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    runner.guidance_unit_state = GuidanceUnitState(
        observ_observed=True, align_observed=True
    )

    def fake_decide_optic(
        state: OpticState, **_kwargs: object
    ) -> tuple[OpticState, OpticDecision]:
        return state, OpticDecision(optic=SIGHT_WIDE_OPTIC)

    monkeypatch.setattr(body_module, "decide_optic", fake_decide_optic)

    runner.run_once(flying=True, seat="pilot")

    assert runner.optic is UNAIDED_OPTIC


def test_run_once_copilot_seat_default_sight_unaffected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`seat` defaults to `"copilot"`, a true no-op: a ready head still
    reaches the sight tier."""
    import body as body_module
    from belief.optic_policy import OpticDecision, OpticState

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0  # airborne
    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    runner.guidance_unit_state = GuidanceUnitState(
        observ_observed=True, align_observed=True
    )

    def fake_decide_optic(
        state: OpticState, **_kwargs: object
    ) -> tuple[OpticState, OpticDecision]:
        return state, OpticDecision(optic=SIGHT_WIDE_OPTIC)

    monkeypatch.setattr(body_module, "decide_optic", fake_decide_optic)

    runner.run_once(flying=False)

    assert runner.optic is SIGHT_WIDE_OPTIC


def test_run_once_aircraft_without_9k113_caps_sight_to_binoculars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """BL-18: an aircraft without the 9K113 gets no sight-tier optic in
    detection, even in the copilot seat with a ready head -- binoculars
    remain the cap, never naked eye alone. The type comes through the real
    latch (`run_once` -> `latch_aircraft`); "UH-1H" has no config."""
    import body as body_module
    from belief.optic_policy import OpticDecision, OpticState
    from perception.optics import BINOCULAR_OPTIC

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0  # airborne
    telemetry["aircraft_type"] = "UH-1H"
    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    runner.guidance_unit_state = GuidanceUnitState(
        observ_observed=True, align_observed=True
    )

    def fake_decide_optic(
        state: OpticState, **_kwargs: object
    ) -> tuple[OpticState, OpticDecision]:
        return state, OpticDecision(optic=SIGHT_WIDE_OPTIC)

    monkeypatch.setattr(body_module, "decide_optic", fake_decide_optic)

    runner.run_once(flying=False, seat="copilot")

    assert runner.aircraft_config is not None
    assert runner.aircraft_config.type_name == "UH-1H"
    assert runner.optic is BINOCULAR_OPTIC


def test_run_once_resets_the_believed_sight_aim_to_boresight_on_observed_observ_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """User's rule: OBSERV on->off, whatever the cause, must reset the
    believed sight aim to boresight `(0, 0)`. `run_once` derives
    `home_phase` from the *observed* arg-886 edge (`[[BL-B80]]`), not only
    the pilot's own command, so this drives that observed edge directly --
    `guidance_unit_state.observ_observed` going `False` while
    `optic_state.home_phase` still reads `SIGHTING` from a prior poll --
    rather than going through `CrewConsole.handle_command`. `decide_optic`
    is faked to echo its input state unchanged, so any reset observed here
    is attributable to `run_once`'s own pre-`decide_optic`
    home_phase-transition handling, not to `decide_optic` happening to
    null it."""
    import body as body_module
    from belief.optic_policy import OpticDecision, OpticPhase, OpticState

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0  # airborne
    sim_t = 100.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    # A look already in progress, aim held well off boresight -- mirrors
    # what a real `SIGHTING` dwell leaves on `state` mid-look.
    runner.optic_state = OpticState(
        phase=OpticPhase.SIGHTING,
        phase_started_sim=sim_t,
        home_phase=OpticPhase.SIGHTING,
        look_azimuth_deg=35.0,
        look_elevation_deg=-4.0,
        look_contact_id="CONTACT_1",
        look_started_sim=sim_t,
    )
    # OBSERV reads off on this poll, no player command involved.
    runner.guidance_unit_state = GuidanceUnitState(
        observ_observed=False, align_observed=True
    )

    def fake_decide_optic(
        state: OpticState, **_kwargs: object
    ) -> tuple[OpticState, OpticDecision]:
        return state, OpticDecision(
            optic=SIGHT_WIDE_OPTIC,
            look_azimuth_deg=state.look_azimuth_deg,
            look_elevation_deg=state.look_elevation_deg,
        )

    monkeypatch.setattr(body_module, "decide_optic", fake_decide_optic)

    runner.run_once()

    assert runner.optic_state.home_phase is OpticPhase.SCANNING
    assert runner.optic_state.look_azimuth_deg is None
    assert runner.optic_state.look_elevation_deg is None


def test_run_once_perceives_through_the_world_stabilised_head_not_the_desired_aim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`[[BL-B80]]` `run_once` wiring: a sight-tier poll's actual aim --
    what perception looks through -- is the simulated head's own body
    direction, so it lags `decide_optic`'s desired direction by the slew
    rate and holds its world direction through a turn. Desired stays
    50 deg right of the nose throughout; the head starts at the boresight.
    Polls at 1 s: the first has no elapsed time, the second slews 20 deg,
    the third (ownship now heading 030) slews another 20 deg in world,
    which is only 10 deg right of the new nose."""
    from belief.optic_policy import OpticDecision, OpticState
    from belief.sight_head import SLEW_AZ_DPS, SightHead

    assert SLEW_AZ_DPS == pytest.approx(20.0), "the expected angles assume 20 deg/s"

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0
    sim_t = 100.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    runner.sources = [_naked_eye_source()]
    assert runner.rule_look is None
    runner.guidance_unit_state = GuidanceUnitState(
        observ_observed=True, align_observed=True
    )
    runner.sight_head = SightHead(mode="free", world_az_true_deg=0.0, world_el_deg=0.0)

    def fake_decide_optic(
        state: OpticState, **_kwargs: object
    ) -> tuple[OpticState, OpticDecision]:
        return state, OpticDecision(
            optic=SIGHT_WIDE_OPTIC, look_azimuth_deg=50.0, look_elevation_deg=0.0
        )

    monkeypatch.setattr(body_module, "decide_optic", fake_decide_optic)

    actual_az: list[float | None] = []
    for heading_deg in (0.0, 0.0, 30.0):
        telemetry["heading_true_rad"] = math.radians(heading_deg)
        telemetry["dcs_model_time_s"] = sim_t
        runner.run_once()
        actual_az.append(runner.optic_state.actual_aim_azimuth_deg)
        assert runner.rule_look == {
            "azimuth_deg": pytest.approx(actual_az[-1], abs=1e-9),
            "elevation_deg": pytest.approx(0.0),
            "optic": "9k113",
        }
        sim_t += 1.0

    assert actual_az == [
        pytest.approx(0.0, abs=1e-9),
        pytest.approx(20.0),
        pytest.approx(10.0),
    ]


def test_run_once_seen_look_moves_the_next_goal_onto_the_true_direction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`[[BL-B80]]` `run_once` wiring: a contact admitted through the sight
    with an exact `relative_direction` (dead ahead, 1000 m, level) on
    poll 1 moves poll 2's sight goal -- the value the crew-text loop writes
    to the wire as `sight_target` -- onto that true direction, away from
    belief's desired one (12 deg right, 3 deg down), while the contact's
    believed position is untouched by it."""
    from belief.attack_run import SEEN_AIM_HEIGHT_OFFSET_M
    from belief.optic_policy import OpticDecision, OpticState
    from belief.sight_head import SightHead

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0
    sim_t = 100.0
    telemetry["dcs_model_time_s"] = sim_t

    ownship = OwnshipState.from_telemetry_dict(telemetry)
    observation = _make_observation(
        ownship,
        relative_direction=RelativeDirection(forward_m=1000.0, right_m=0.0, up_m=0.0),
    )
    source = FakeSource([observation])
    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    runner = ConsolePerceptionRunner(
        aircraft_client=aircraft_client,  # type: ignore[arg-type]
        sources=[source],  # type: ignore[list-item]
    )
    runner.guidance_unit_state = GuidanceUnitState(
        observ_observed=True, align_observed=True
    )
    runner.sight_head = SightHead(mode="free", world_az_true_deg=0.0, world_el_deg=0.0)

    def fake_decide_optic(
        state: OpticState, **_kwargs: object
    ) -> tuple[OpticState, OpticDecision]:
        look = "CONTACT_1" if runner.store.contacts else None
        return replace(state, look_contact_id=look), OpticDecision(
            optic=SIGHT_WIDE_OPTIC, look_azimuth_deg=12.0, look_elevation_deg=-3.0
        )

    monkeypatch.setattr(body_module, "decide_optic", fake_decide_optic)

    runner.run_once()  # poll 1: admitted through the sight
    assert runner.sight_head.aim_source == "belief"
    (contact,) = runner.store.contacts
    believed = (contact.position.x, contact.position.z)

    source._observations = []
    sim_t += 1.0
    telemetry["dcs_model_time_s"] = sim_t
    runner.run_once()  # poll 2: looks at it

    head = runner.sight_head
    assert head.aim_source == "seen"
    assert head.goal_world_az_deg == pytest.approx(0.0, abs=1e-9)
    assert head.goal_world_el_deg == pytest.approx(
        math.degrees(math.atan2(SEEN_AIM_HEIGHT_OFFSET_M, 1000.0))
    )
    (contact,) = runner.store.contacts
    assert (contact.position.x, contact.position.z) == believed


@dataclass
class _F4Run:
    """One F4 scenario run's every observable sink, captured for diffing."""

    runner: ConsolePerceptionRunner
    #: `aim_source` after each poll -- the one thing F4 permits to differ.
    aim_sources: list[str]
    #: The head's world goal (az, el) after each poll -- also permitted to
    #: differ.
    goals: list[tuple[float | None, float | None]]
    #: Every line he spoke: command readbacks plus everything the poll's
    #: drains printed, in order.
    utterances: list[str]
    #: `MissionMemory.entries`, admission and commanded marks alike.
    memory_entries: list[object]
    #: Every `TOOL_SET` tool's result, by tool name, called after the polls.
    tool_results: dict[str, object]


def _f4_poll(
    runner: ConsolePerceptionRunner,
    crew_console: CrewConsole,
    memory: MissionMemory,
    fired_on_tracker: FiredOnTracker,
    lost_contact_tracker: LostContactTracker,
) -> None:
    """One poll of `_run_crew_text_poll_loop`'s belief-to-speech sinks, in
    that loop's own order, minus its cockpit writes (switches and the
    sight-target goal, which F4 permits to differ) and thread plumbing:
    `run_once` -> attack-run transition and guidance drain ->
    `_mission_memory_step` -> `drain_events` -> pending positional replies.
    Driven inline rather than through the threaded loop because a
    differential test needs both runs to see exactly the same polls."""
    runner.run_once()
    assert runner.last_t_sim is not None and runner.theatre is not None
    crew_console.enrichment = runner.enrichment
    crew_console.on_ground = False
    if crew_console.attack_run_transition == "engage":
        runner.attack_run_state = AttackRunState()
        crew_console.attack_run_transition = None
    runner.attack_run_state = crew_console.drain_attack_run(
        runner.attack_run_state,
        runner.last_t_sim,
        runner.last_ownship_state,
        resolving_optic=runner.optic,
    )
    body_module._mission_memory_step(
        memory,
        runner,
        runner.last_t_sim,
        runner.theatre,
        None,
        fired_on_tracker,
        lost_contact_tracker,
    )
    crew_console.drain_events(runner.last_t_sim)
    crew_console.drain_pending_positional_replies(runner.last_t_sim)


def _f4_tool_results(
    runner: ConsolePerceptionRunner, memory: MissionMemory, now_sim: float
) -> dict[str, object]:
    """Calls every `TOOL_SET` tool once. Keyed by tool name and checked
    against `TOOL_SET` itself, so a tool added later without a call here
    fails the test rather than silently escaping the fence."""
    from belief.tasks import PendingIntent
    from belief.tool_api import TOOL_SET

    tools = {spec.name: spec.fn for spec in TOOL_SET}
    store, tasks = runner.store, runner.tasks
    enrichment = runner.enrichment
    ownship = runner.last_ownship_state
    assert enrichment is not None and ownship is not None
    cid = "CONTACT_1"
    centre = GeoPosition(x=ownship.x, z=ownship.z, alt_m=0.0)
    results: dict[str, object] = {}
    # Read-only queries first, so the mutators below cannot shape them.
    results["get_contacts"] = tools["get_contacts"](store, now_sim, None, enrichment)
    results["describe_contact"] = tools["describe_contact"](
        store, cid, now_sim, enrichment
    )
    results["get_contact_history"] = tools["get_contact_history"](store, memory, cid)
    results["find_contact"] = tools["find_contact"](store, "BMP", now_sim, enrichment)
    results["get_attention_state"] = tools["get_attention_state"](store, cid)
    events = tools["poll_events"](store)
    results["poll_events"] = events
    results["find_place"] = tools["find_place"](enrichment, "a")
    results["get_situation"] = tools["get_situation"](store, now_sim, enrichment)
    results["describe_our_position"] = tools["describe_our_position"](enrichment)
    results["recall_memory"] = tools["recall_memory"](memory, include_struck=True)
    # Mutators: their results are what the brain would be told.
    results["remember_location"] = tools["remember_location"](
        memory,
        ownship,
        store,
        now_sim,
        anchor="target",
        contact_id=cid,
        theatre=runner.theatre,
        enrichment=enrichment,
    )
    results["set_attention"] = tools["set_attention"](store, cid, "watch")
    results["watch_area"] = tools["watch_area"](store, centre, 2000.0)
    assert isinstance(events, list)
    first_event_id = events[0]["id"] if events else "none"
    results["acknowledge_event"] = tools["acknowledge_event"](store, first_event_id)
    intent = tools["scan_area"](store, tasks, centre, 2000.0, "f4", now_sim)
    results["scan_area"] = intent
    assert isinstance(intent, PendingIntent)
    task_id = intent.id
    results["get_task_status"] = tools["get_task_status"](tasks, task_id)
    results["cancel_task"] = tools["cancel_task"](store, tasks, task_id)
    assert set(results) == set(tools), set(tools) ^ set(results)
    return results


def _f4_scenario(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, leak_seen_aim: bool
) -> _F4Run:
    """Shared scenario for the differential no-leak test below: a contact
    is admitted with an exact `relative_direction` on poll 1 (sight-tier,
    head free throughout), then looked at again on poll 2 -- `aim_source`
    resolves to `seen` on poll 2 unless `leak_seen_aim` is `False`, in
    which case `belief.sight_head.seen_world_direction` is monkeypatched
    to always return `None` (the differential construction). Polls 3-4
    carry the head through `held` while the pilot's `mark_target`/`engage`
    commands give memory and speech something to say about the contact.
    `decide_optic`'s desired body direction (12.0, -3.0 deg) is
    deliberately offset from the seen direction (the contact sits dead
    ahead, 0/0) -- belief's own systematic bias."""
    from belief.optic_policy import OpticDecision, OpticState
    from belief.sight_head import SightHead

    if not leak_seen_aim:
        import belief.sight_head as sight_head_module

        monkeypatch.setattr(
            sight_head_module,
            "seen_world_direction",
            lambda contact, *, single_unit=False: None,
        )

    # `Entry.t_wall` is the one field two runs differ in regardless of the
    # seen aim; pin it so the memory comparison is about content.
    import types

    import mission_memory.store as memory_store_module

    monkeypatch.setattr(
        memory_store_module, "time", types.SimpleNamespace(time=lambda: 0.0)
    )

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0
    sim_t = 100.0
    telemetry["dcs_model_time_s"] = sim_t

    ownship = OwnshipState.from_telemetry_dict(telemetry)
    observation = _make_observation(
        ownship,
        relative_direction=RelativeDirection(forward_m=1000.0, right_m=0.0, up_m=0.0),
    )
    source = FakeSource([observation])
    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    db_path = tmp_path / f"region-leak-{leak_seen_aim}.sqlite"
    open_for_build(db_path).close()
    world_model_conn = body_module.open_world_model(db_path)
    runner = ConsolePerceptionRunner(
        aircraft_client=aircraft_client,  # type: ignore[arg-type]
        sources=[source],  # type: ignore[list-item]
        world_model_conn=world_model_conn,
        theatre="Syria",
    )
    runner.guidance_unit_state = GuidanceUnitState(
        observ_observed=True, align_observed=True
    )
    runner.sight_head = SightHead(mode="free", world_az_true_deg=0.0, world_el_deg=0.0)

    memory = MissionMemory()
    fired_on_tracker = FiredOnTracker()
    lost_contact_tracker = LostContactTracker()
    crew_console = CrewConsole(
        store=runner.store,
        tasks=runner.tasks,
    )
    output = io.StringIO()
    crew_console.output = output

    call_count = 0

    def fake_decide_optic(
        state: OpticState, **_kwargs: object
    ) -> tuple[OpticState, OpticDecision]:
        nonlocal call_count
        call_count += 1
        new_state = state
        if call_count >= 2:
            new_state = replace(state, look_contact_id="CONTACT_1")
        return new_state, OpticDecision(
            optic=SIGHT_WIDE_OPTIC, look_azimuth_deg=12.0, look_elevation_deg=-3.0
        )

    monkeypatch.setattr(body_module, "decide_optic", fake_decide_optic)

    utterances: list[str] = []
    aim_sources: list[str] = []
    goals: list[tuple[float | None, float | None]] = []
    armour: dict[str, int | str] = {"descriptor": "armor"}
    install_rules(crew_console)
    commands_after_poll: dict[int, list[tuple[str, dict[str, int | str] | None]]] = {
        1: [("select_target", armour)],
        # After the seen poll, so both read belief while the head is seen.
        2: [("mark_target", None), ("engage", None)],
    }
    for poll in range(1, 5):
        _f4_poll(runner, crew_console, memory, fired_on_tracker, lost_contact_tracker)
        aim_sources.append(runner.sight_head.aim_source)
        goals.append(
            (runner.sight_head.goal_world_az_deg, runner.sight_head.goal_world_el_deg)
        )
        if poll == 1:
            # The look is not re-admitted by a new observation.
            source._observations = []
        for token, slots in commands_after_poll.get(poll, []):
            utterances.extend(
                crew_console.handle_command(token, now_sim=sim_t, slots=slots)
            )
        sim_t += 1.0
        telemetry["dcs_model_time_s"] = sim_t

    utterances.extend(output.getvalue().splitlines())
    memory_entries: list[object] = list(memory.entries)
    tool_results = _f4_tool_results(runner, memory, sim_t - 1.0)
    return _F4Run(
        runner=runner,
        aim_sources=aim_sources,
        goals=goals,
        utterances=utterances,
        memory_entries=memory_entries,
        tool_results=tool_results,
    )


class TestF4DifferentialNoLeak:
    """`[[BL-B80]]` fence on where the true direction may go: the same
    scenario run twice, once with `belief.sight_head.seen_world_direction`
    monkeypatched to `None`. `ContactStore` positions, `MissionMemory`
    entries, every utterance and every `TOOL_SET` result must be
    identical; only the head's own aim source and goal may differ. A
    behavioural check of the value's reach, independent of who imports
    what."""

    def test_contact_positions_are_identical_with_and_without_the_seen_aim(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        leaking = _f4_scenario(monkeypatch, tmp_path, leak_seen_aim=True)
        not_leaking = _f4_scenario(monkeypatch, tmp_path, leak_seen_aim=False)

        leaking_contacts = {c.id: c.position for c in leaking.runner.store.contacts}
        not_leaking_contacts = {
            c.id: c.position for c in not_leaking.runner.store.contacts
        }
        assert leaking_contacts == not_leaking_contacts
        assert leaking_contacts, "the scenario admitted no contact at all"

    def test_mission_memory_is_identical_with_and_without_the_seen_aim(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        leaking = _f4_scenario(monkeypatch, tmp_path, leak_seen_aim=True)
        not_leaking = _f4_scenario(monkeypatch, tmp_path, leak_seen_aim=False)

        assert leaking.memory_entries == not_leaking.memory_entries
        assert leaking.memory_entries, "the scenario wrote no memory entry at all"

    def test_utterances_are_identical_with_and_without_the_seen_aim(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        leaking = _f4_scenario(monkeypatch, tmp_path, leak_seen_aim=True)
        not_leaking = _f4_scenario(monkeypatch, tmp_path, leak_seen_aim=False)

        assert leaking.utterances == not_leaking.utterances
        assert leaking.utterances, "the scenario spoke nothing at all"

    def test_tool_set_results_are_identical_with_and_without_the_seen_aim(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        leaking = _f4_scenario(monkeypatch, tmp_path, leak_seen_aim=True)
        not_leaking = _f4_scenario(monkeypatch, tmp_path, leak_seen_aim=False)

        for name, result in leaking.tool_results.items():
            assert result == not_leaking.tool_results[name], name
        assert leaking.tool_results["describe_contact"] is not None

    def test_the_heads_own_aim_source_differs(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """The one thing F4 permits to differ -- proof the scenario
        actually exercises the seen path when it is not suppressed."""
        leaking = _f4_scenario(monkeypatch, tmp_path, leak_seen_aim=True)
        not_leaking = _f4_scenario(monkeypatch, tmp_path, leak_seen_aim=False)

        assert leaking.aim_sources[1] == "seen"
        assert "seen" not in not_leaking.aim_sources
        leaking_az = leaking.goals[1][0]
        not_leaking_az = not_leaking.goals[1][0]
        assert leaking_az is not None and not_leaking_az is not None
        assert leaking_az != pytest.approx(not_leaking_az)


# -- speech-log defaulting ("every not recognised command is appended to a
# log file, with timestamp" should not require the pilot to remember a
# flag) ----------------------------------------------------------------------


def test_speech_log_defaults_on_an_ordinary_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The crew session and speech input are both unconditional, so an
    ordinary run (no explicit `--speech-log`, no `--no-speech-log`) always
    gets the default."""
    monkeypatch.chdir(tmp_path)
    resolved = _resolve_speech_log_path(speech_log=None, no_speech_log=False)
    assert resolved == DEFAULT_SPEECH_LOG_PATH
    assert (tmp_path / DEFAULT_SPEECH_LOG_PATH.parent).is_dir()


def test_no_speech_log_suppresses_the_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    resolved = _resolve_speech_log_path(speech_log=None, no_speech_log=True)
    assert resolved is None
    assert not (tmp_path / DEFAULT_SPEECH_LOG_PATH.parent).exists()


def test_explicit_speech_log_wins_over_the_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    explicit = tmp_path / "elsewhere" / "speech.jsonl"
    resolved = _resolve_speech_log_path(speech_log=explicit, no_speech_log=False)
    assert resolved == explicit
    # No default-path directory creation happens on the explicit-path route.
    assert not (tmp_path / DEFAULT_SPEECH_LOG_PATH.parent).exists()


def test_speech_log_default_degrades_to_none_when_directory_is_unwritable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An unwritable default location must not stop the logger from
    starting -- it degrades to no log and says so on stderr, exactly the
    posture `CrewConsole._log_transcript`'s own per-write try/except
    already has."""
    monkeypatch.chdir(tmp_path)

    def _boom(self: Path, parents: bool = False, exist_ok: bool = False) -> None:
        raise OSError("permission denied")

    monkeypatch.setattr(Path, "mkdir", _boom)

    resolved = _resolve_speech_log_path(speech_log=None, no_speech_log=False)

    assert resolved is None
    assert "speech-log" in capsys.readouterr().err


def test_speech_log_cli_validation_rejects_speech_log_with_no_speech_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`--speech-log` and `--no-speech-log` together must be rejected by
    `main()`'s own argparse validation, the same posture as the other
    `parser.error` mutual-exclusivity checks in this file."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "logger",
            "--aircraft-layer-url",
            "http://127.0.0.1:7791",
            "--theatre",
            "Syria",
            "--world-model-db",
            str(tmp_path / "wm.sqlite"),
            "--audio-adapter-url",
            "http://127.0.0.1:7795",
            "--speech-log",
            str(tmp_path / "speech.jsonl"),
            "--no-speech-log",
        ],
    )

    with pytest.raises(SystemExit):
        main()


def test_main_print_tuning_works_without_aircraft_layer_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--print-tuning` is the one flag that must work standalone -- it is
    how a changed value is verified to have taken effect. `main()` must not
    reject it for lacking `--aircraft-layer-url`, and must exit cleanly (no
    `SystemExit`) after printing."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PETROBRAIN_TUNING", raising=False)
    monkeypatch.setattr(sys, "argv", ["logger", "--print-tuning"])

    main()

    out = capsys.readouterr().out
    assert "no override file (PETROBRAIN_TUNING unset)" in out
    assert "at default" in out


def test_main_rejects_missing_aircraft_layer_url_without_print_tuning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PETROBRAIN_TUNING", raising=False)
    monkeypatch.setattr(sys, "argv", ["logger"])

    with pytest.raises(SystemExit):
        main()


def test_main_rejects_neither_theatre_pair_nor_world_model_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With neither `--theatre`/`--world-model-db` nor
    `--world-model-dir` given, `main()` must reject rather than silently
    falling back to a default theatre."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "logger",
            "--aircraft-layer-url",
            "http://127.0.0.1:7791",
            "--audio-adapter-url",
            "http://127.0.0.1:7795",
        ],
    )

    with pytest.raises(SystemExit):
        main()


def test_main_rejects_world_model_dir_that_is_not_a_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--world-model-dir` alone defers the store to mission start, so a
    mistyped directory must fail at startup -- not surface mid-sortie as
    refusal mode."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "logger",
            "--aircraft-layer-url",
            "http://127.0.0.1:7791",
            "--audio-adapter-url",
            "http://127.0.0.1:7795",
            "--world-model-dir",
            str(tmp_path / "no-such-dir"),
        ],
    )

    with pytest.raises(SystemExit):
        main()
    assert "is not a directory" in capsys.readouterr().err


def test_main_rejects_world_model_db_theatre_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The mismatch guard: a `--world-model-db` built for a different
    theatre than the resolved `--theatre` must be rejected before the
    first poll, rather than silently applying the wrong projection to
    every contact."""
    from store.models import Region
    from store.writer import insert_region

    db_path = tmp_path / "afghanistan-full.sqlite"
    conn = open_for_build(db_path)
    insert_region(
        conn,
        Region(
            name="afghanistan-full",
            theatre="Afghanistan",
            centre_x=0.0,
            centre_z=0.0,
            half_extent_x_m=1000.0,
            half_extent_z_m=1000.0,
            built_at="2026-10-05T00:00:00+00:00",
        ),
    )
    conn.commit()
    conn.close()

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "logger",
            "--aircraft-layer-url",
            "http://127.0.0.1:7791",
            "--audio-adapter-url",
            "http://127.0.0.1:7795",
            "--theatre",
            "Syria",
            "--world-model-db",
            str(db_path),
        ],
    )

    with pytest.raises(SystemExit):
        main()


def test_main_gives_clean_error_for_unbuilt_theatre_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A validated, known theatre whose store has not been built yet must
    give a clean `parser.error` naming the expected path, not a raw
    `sqlite3` traceback -- the mismatch guard's
    `open_world_model`/`load_only_region` call is wrapped in
    `try/except (sqlite3.Error, OSError)`. `--theatre`/`--world-model-db`
    is the way to give a theatre whose store does not exist on disk."""
    monkeypatch.chdir(tmp_path)
    expected_store = tmp_path / "no-such-store.sqlite"
    assert not expected_store.exists()

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "logger",
            "--aircraft-layer-url",
            "http://127.0.0.1:7791",
            "--audio-adapter-url",
            "http://127.0.0.1:7795",
            "--theatre",
            "Syria",
            "--world-model-db",
            str(expected_store),
        ],
    )

    with pytest.raises(SystemExit):
        main()

    err = capsys.readouterr().err
    assert "world model" in err
    assert str(expected_store) in err


def test_say_again_disposition_reaches_the_speech_log_file_end_to_end(
    tmp_path: Path,
) -> None:
    """Not just a writer unit test: wires a real `SpeechLogWriter` through
    `CrewConsole.transcript_log` the same way `main()` does, then confirms
    a genuinely unrecognised (`say_again`) utterance lands in the file --
    the exact case the user wants to later mine for what gets garbled or
    mistranscribed."""
    from speech_log import SpeechLogWriter

    log_path = tmp_path / "speech.jsonl"
    writer = SpeechLogWriter(log_path)
    console = CrewConsole(store=ContactStore(), transcript_log=writer.write)

    # verb_anchored=True, token=None: heard as an attempted command but
    # nothing matched -- classify_response's say_again route.
    console.handle_transcript(
        transcript="scan uh the thing",
        confidence=0.9,
        token=None,
        match_ratio=0.0,
        verb_anchored=True,
        ambiguous=False,
        now_sim=10.0,
    )

    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    row = json.loads(lines[0])
    assert row["transcript"] == "scan uh the thing"
    assert row["disposition"] == "say_again"
    assert row["acted_token"] is None
    assert "t_wall" in row


def test_an_unwritable_speech_log_says_so_once_and_keeps_the_command_working(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`CrewConsole._log_transcript` swallows every exception so a logging
    failure never costs the player the command they just spoke -- which is
    right, but an unwritable path must still produce a symptom somewhere.
    Both halves are asserted: one report, and the dispatch still returns a
    spoken line."""
    from speech_log import SpeechLogWriter

    # A directory where the file should be: every `open("a")` raises.
    log_path = tmp_path / "speech.jsonl"
    log_path.mkdir()
    writer = SpeechLogWriter(log_path)
    console = CrewConsole(store=ContactStore(), transcript_log=writer.write)

    for _ in range(3):
        spoken = console.handle_transcript(
            transcript="scan uh the thing",
            confidence=0.9,
            token=None,
            match_ratio=0.0,
            verb_anchored=True,
            ambiguous=False,
            now_sim=10.0,
        )
        assert spoken, "a failing debug log must not cost the player a reply"

    assert capsys.readouterr().err.count("speech-log: write to") == 1


# --- the poll thread must survive a raising dispatch -----------------------


def test_crew_text_poll_loop_survives_a_raising_poll_and_keeps_going(
    tmp_path: pathlib.Path,
) -> None:
    """The poll loop runs on a *daemon* thread, so an exception escaping it
    kills the thread without killing the process: the REPL keeps accepting
    input, and perception/belief/speech
    are dead for the rest of the sortie with only a stderr traceback to say
    so. Nothing in the cockpit reports it.

    That cost -- a whole flight, silently -- is why the guard catches
    everything rather than an enumerated set. A skipped poll costs one
    cycle and the next one recovers.

    Unreachable through today's narrow wire path, which is exactly why it
    needs its own test.

    Drives the real `_run_crew_text_poll_loop` on a real thread, with a
    `run_once` that raises on its first call and succeeds afterwards, and
    asserts the second poll actually happened -- not merely that the thread
    is still alive, which a loop that had exited cleanly would also
    satisfy.
    """
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    aircraft_client = FakeConsoleAircraftClient(
        _console_telemetry_dict(), {"objects": [_t72_world_object()]}
    )
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    crew_console = CrewConsole(store=runner.store)

    real_run_once = runner.run_once
    calls: list[int] = []
    # Signalled by the *second* poll, so the test waits on the thing it is
    # asserting rather than on a deadline -- this runs a real thread, and a
    # poll-count spin loop is exactly the shape that goes flaky under load.
    recovered = threading.Event()
    stop_event = threading.Event()

    def flaky_run_once(flying: bool = False, seat: str = "copilot") -> None:
        calls.append(len(calls))
        if len(calls) == 1:
            raise RuntimeError("simulated dispatch failure inside the poll body")
        real_run_once()
        # Stop from inside the poll: under load a third poll could
        # otherwise run before the test thread sets the event.
        stop_event.set()
        recovered.set()

    runner.run_once = flaky_run_once  # type: ignore[method-assign]

    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
    )
    poll_thread.start()
    try:
        assert recovered.wait(timeout=10.0), (
            "the poll loop did not run a second cycle after the first raised "
            "-- the guard is missing and the thread died silently"
        )
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    # The first poll raised; the loop kept going and the second one ran to
    # completion, ingesting normally.
    assert len(calls) >= 2
    assert runner.last_t_sim == 200.0
    assert len(runner.store.observations) == 1


# --- the three trace consumers must all see the same poll's records --------


def test_all_three_trace_consumers_see_one_polls_records(
    tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--detection-trace`, `--eyesight-view` and `--belief-truth-log` share
    one `DetectionTraceCollector`, and exactly one consumer clears it. That
    ordering is the sharp edge of this wiring: reorder the branches so the
    clear runs first and the other two silently see nothing — no exception,
    no empty-file error, just two instruments that quietly stop reporting.

    Which is precisely the failure these instruments exist to catch. The
    87.5 km position defect they were built for had been in the trace data
    every poll for a whole sortie while nobody could see it.

    The module-level tests cover each consumer against fakes. This drives
    the real `_run_crew_text_poll_loop` on a real thread with all three
    enabled at once and asserts each one actually received the poll — the
    only arrangement that fails if the branches are reordered."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    trace_path = tmp_path / "trace.jsonl"
    belief_truth_path = tmp_path / "belief_truth.jsonl"

    aircraft_client = FakeConsoleAircraftClient(
        _console_telemetry_dict(), {"objects": [_t72_world_object()]}
    )
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    crew_console = CrewConsole(store=runner.store)
    stop_event = threading.Event()

    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            10.0,
            stop_event,
        ),
        kwargs={
            "detection_trace_path": trace_path,
            "eyesight_view": True,
            "belief_truth_log_path": belief_truth_path,
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert runner.last_t_sim == 200.0

    # 1. the detection trace, which is also the consumer that clears.
    assert trace_path.exists(), "detection trace never written"
    assert trace_path.read_text().strip(), "detection trace written but empty"

    # 2. the belief-truth log, which reads before the clear.
    assert belief_truth_path.exists(), "belief-truth log never written"
    assert belief_truth_path.read_text().strip(), (
        "belief-truth log written but empty -- it read after the collector "
        "was cleared, which is the reorder this test exists to catch"
    )

    # 3. the eyesight view, which renders to stdout from a copy.
    printed = capsys.readouterr().out
    assert printed.strip(), (
        "eyesight view printed nothing -- it rendered after the collector "
        "was cleared, which is the reorder this test exists to catch"
    )


# -- Live LOS coverage logging (with the user's end-of-run-summary design) ---


def _naked_eye_source_stub() -> NakedEyePerceptionSource:
    """A `NakedEyePerceptionSource` for exercising
    `_warn_live_los_coverage_gap_once`/`_log_live_los_coverage_summary` in
    isolation from a real poll -- `aircraft_client` is never called by
    either function under test, so `None` is enough (`live_los_coverage`
    itself is the only field either function reads)."""
    return NakedEyePerceptionSource(
        aircraft_client=None,  # type: ignore[arg-type]
        theatre="Syria",
        world_model_conn=sqlite3.connect(":memory:"),
    )


def test_warn_live_los_coverage_gap_once_fires_exactly_once_under_continuous_growth(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`no_verdict` growing every poll (a continuously dead feed) must not
    log on every one of these polls -- no flood. Driven over 10 polls.
    Asserts the record count is exactly 1, not `>= 1` -- `>= 1` is what a
    flood would also satisfy."""
    source = _naked_eye_source_stub()
    warned = False
    with caplog.at_level(logging.WARNING, logger=body_module.__name__):
        for no_verdict in range(1, 11):
            source.live_los_coverage.no_verdict = no_verdict
            warned = _warn_live_los_coverage_gap_once([source], warned)

    assert warned is True
    warnings = [r for r in caplog.records if "live LOS coverage gap" in r.getMessage()]
    assert len(warnings) == 1, warnings


def test_warn_live_los_coverage_gap_once_never_fires_while_no_verdict_stays_zero(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The healthy-sortie case: a live feed with no coverage gap at all
    must never log the transition warning, across many polls."""
    source = _naked_eye_source_stub()
    warned = False
    with caplog.at_level(logging.WARNING, logger=body_module.__name__):
        for _ in range(10):
            warned = _warn_live_los_coverage_gap_once([source], warned)

    assert warned is False
    assert caplog.records == []


def test_log_live_los_coverage_summary_logs_zero_over_evaluated_when_healthy(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The guard-visibly-passing case (user's own design call): a sortie
    with real gate-4 traffic but no coverage gap still gets an end-of-run
    line, reading `0/<evaluated>` rather than nothing at all."""
    source = _naked_eye_source_stub()
    source.live_los_coverage.evaluated = 7
    source.live_los_coverage.no_verdict = 0

    with caplog.at_level(logging.INFO, logger=body_module.__name__):
        _log_live_los_coverage_summary([source])

    messages = [r.getMessage() for r in caplog.records]
    assert messages == [
        "live LOS coverage: 0/7 gate-4 evaluations had no live verdict this sortie"
    ], messages


def test_crew_text_poll_loop_logs_the_coverage_summary_in_its_finally_block(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Proof for `_run_crew_text_poll_loop`'s own `finally:` -- drives a
    real poll with a candidate carrying no `unit_name` (no live-LOS join
    key), so gate 4 rejects it fail-closed and `no_verdict` becomes 1,
    then stops the loop and asserts the summary line landed with the real
    totals, proving it runs from `finally:` and not just when called
    directly."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    aircraft_client = FakeConsoleAircraftClient(
        _console_telemetry_dict(), {"objects": [_t72_world_object_no_live_verdict()]}
    )
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    crew_console = CrewConsole(store=runner.store)
    stop_event = threading.Event()

    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            10.0,
            stop_event,
        ),
    )
    with caplog.at_level(logging.INFO, logger=body_module.__name__):
        poll_thread.start()
        try:
            deadline = time.monotonic() + 5.0
            while runner.last_t_sim is None and time.monotonic() < deadline:
                time.sleep(0.02)
        finally:
            stop_event.set()
            poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    summaries = [
        r.getMessage() for r in caplog.records if "live LOS coverage:" in r.getMessage()
    ]
    assert summaries == [
        "live LOS coverage: 1/1 gate-4 evaluations had no live verdict this sortie"
    ], summaries


# -- User's rule: "actual behavior must measure by used optic" --
# `_run_crew_text_poll_loop` must pass `drain_attack_run` the optic that
# actually resolved this poll's look (`runner.optic`), not the guidance
# ladder's own grant (`runner.optic_state.guidance_optic`), which is `None`
# through ordinary glassing with no standing guidance request at all. -----


def test_crew_text_poll_loop_passes_the_used_optic_not_the_guidance_grant(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Drives the real `_run_crew_text_poll_loop` with `run_once` replaced
    by a no-op, so the loop body runs against hand-set `runner` state
    rather than a freshly recomputed one -- the only piece this test
    cares about is which field the loop's own `drain_attack_run` call
    site reads, not how `decide_optic` arrives at either value (that is
    `test_optic_policy.py`'s job).

    The scenario is the narrower case the review's divergence note
    named: ordinary glassing has `runner.optic` at `BINOCULAR_OPTIC`
    this poll (`OpticPhase.GLASSING`, continuing a steady look), while
    `runner.optic_state.guidance_optic` is `None` -- no attack-run
    guidance grant exists at all. `crew_console.drain_attack_run` is
    replaced with a spy (not a stub of `decide`'s own logic -- that is
    covered directly by `test_attack_run.py`'s `resolving_optic` tests)
    so this test asserts exactly one thing: the value crossing the
    `body.py`/`crew_console.py` boundary.

    Confirmed to fail for the stated reason: reverting the call site
    to `resolving_optic=runner.optic_state.guidance_optic` makes
    `captured["resolving_optic"]` come back `None` instead of
    `BINOCULAR_OPTIC` -- `UNAIDED_OPTIC` is what `_no_look_cause` would
    then test range against, misattributing a live binocular look as
    "too far." Restored afterward; `git diff --stat` empty."""
    from belief.attack_run import AttackRunState
    from belief.optic_policy import OpticPhase, OpticState
    from perception.optics import BINOCULAR_OPTIC

    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    aircraft_client = FakeConsoleAircraftClient(
        _console_telemetry_dict(), {"objects": []}
    )
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    crew_console = CrewConsole(store=runner.store)

    # Hand-set the state a completed poll would have left behind, rather
    # than letting a real `run_once()` compute it -- `decide_optic`'s own
    # GLASSING-continuation branch is exercised elsewhere
    # (`test_optic_policy.py`); this test only needs the two fields to
    # disagree the way the bug made them agree.
    runner.last_t_sim = 0.0
    runner.last_ownship_state = OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0
    )
    runner.optic = BINOCULAR_OPTIC
    runner.optic_state = OpticState(
        phase=OpticPhase.GLASSING, phase_started_sim=0.0, guidance_optic=None
    )
    runner.attack_run_state = AttackRunState()
    monkeypatch.setattr(runner, "run_once", lambda flying=False, seat="copilot": None)

    captured: dict[str, object] = {}
    done = threading.Event()

    def spy_drain_attack_run(
        state: AttackRunState | None,
        now_sim: float,
        ownship: OwnshipState,
        *,
        resolving_optic: object = None,
        vertical: bool = True,
        guidance_floor: object = None,
        sun_elevation_deg: object = None,
    ) -> AttackRunState | None:
        captured["resolving_optic"] = resolving_optic
        done.set()
        return state

    monkeypatch.setattr(crew_console, "drain_attack_run", spy_drain_attack_run)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            10.0,
            stop_event,
        ),
    )
    poll_thread.start()
    try:
        assert done.wait(timeout=5.0), (
            "drain_attack_run was never called -- the hand-set poll state "
            "did not reach the call site under test"
        )
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert captured["resolving_optic"] is BINOCULAR_OPTIC
    assert captured["resolving_optic"] is not runner.optic_state.guidance_optic


# -- `[[BL-B67]]` co-moving fields: the real engage-apply block's
# `atgm_run_state` lifecycle, driven through the real `_run_crew_text_
# poll_loop` (the same pattern the optic-divergence test above uses) --
# the state lives on `body.ConsolePerceptionRunner`, so only the real
# poll loop can exercise the construction/clearing sites under test. -----


def _atgm_poll_loop_fixture(
    tmp_path: Path,
) -> tuple[ConsolePerceptionRunner, CrewConsole, FakeConsoleAircraftClient, Path]:
    from belief.optic_policy import OpticPhase, OpticState

    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()
    aircraft_client = FakeConsoleAircraftClient(
        _console_telemetry_dict(), {"objects": []}
    )
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    crew_console = CrewConsole(store=runner.store)
    runner.last_t_sim = 0.0
    runner.last_ownship_state = OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0
    )
    runner.optic_state = OpticState(phase=OpticPhase.SCANNING, phase_started_sim=0.0)
    return runner, crew_console, aircraft_client, db_path


def _run_one_atgm_poll(
    runner: ConsolePerceptionRunner,
    crew_console: CrewConsole,
    aircraft_client: FakeConsoleAircraftClient,
    db_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    done: threading.Event,
) -> None:
    monkeypatch.setattr(runner, "run_once", lambda flying=False, seat="copilot": None)
    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            10.0,
            stop_event,
        ),
    )
    poll_thread.start()
    try:
        assert done.wait(timeout=5.0), (
            "the poll loop never reached the call site under test"
        )
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()


def test_engage_missiles_constructs_atgm_run_state_same_poll_as_attack_run_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Co-moving Fields: "engage missiles, no ATGM run" -- both fresh,
    `atgm.contact_id = target`."""
    runner, crew_console, aircraft_client, db_path = _atgm_poll_loop_fixture(tmp_path)
    crew_console.attack_run_transition = "engage"
    crew_console.attack_run_weapon = "missiles"

    done = threading.Event()

    def spy_drain_atgm_engage(now_sim: float, *, observ_is_on: bool) -> str | None:
        done.set()
        return "CONTACT_1"

    def passthrough_drain_attack_run(
        state: AttackRunState | None,
        now_sim: float,
        ownship: OwnshipState,
        *,
        resolving_optic: object = None,
        vertical: bool = True,
        guidance_floor: object = None,
        sun_elevation_deg: object = None,
    ) -> AttackRunState | None:
        # No real `attack_target` task exists in this fixture -- the real
        # `drain_attack_run` would read that absence as "selection gone"
        # and return `None`, which is a different Co-moving Fields row
        # (covered by `test_lost_contact_ends_the_atgm_run_alongside_the_
        # attack_run` below). Pass `state` through unchanged so this test
        # asserts only the engage-apply block's own construction.
        return state

    monkeypatch.setattr(crew_console, "drain_atgm_engage", spy_drain_atgm_engage)
    monkeypatch.setattr(crew_console, "drain_attack_run", passthrough_drain_attack_run)
    _run_one_atgm_poll(
        runner, crew_console, aircraft_client, db_path, monkeypatch, done
    )

    assert runner.attack_run_state is not None
    assert runner.atgm_run_state is not None
    assert runner.atgm_run_state.contact_id == "CONTACT_1"


def test_engage_without_missiles_ends_a_standing_atgm_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Co-moving fields: "engage without `missiles` while ATGM active" --
    `atgm_run_state is None`; `attack_run_state` fresh."""
    runner, crew_console, aircraft_client, db_path = _atgm_poll_loop_fixture(tmp_path)
    runner.atgm_run_state = AtgmRunState(contact_id="CONTACT_1")
    crew_console.attack_run_transition = "engage"
    crew_console.attack_run_weapon = "guns"

    done = threading.Event()

    def spy_drain_atgm_engage(now_sim: float, *, observ_is_on: bool) -> str | None:
        done.set()
        return None

    def passthrough_drain_attack_run(
        state: AttackRunState | None,
        now_sim: float,
        ownship: OwnshipState,
        *,
        resolving_optic: object = None,
        vertical: bool = True,
        guidance_floor: object = None,
        sun_elevation_deg: object = None,
    ) -> AttackRunState | None:
        # Same reason as the sibling test above: no real `attack_target`
        # task exists here, and this test is not about that row.
        return state

    monkeypatch.setattr(crew_console, "drain_atgm_engage", spy_drain_atgm_engage)
    monkeypatch.setattr(crew_console, "drain_attack_run", passthrough_drain_attack_run)
    _run_one_atgm_poll(
        runner, crew_console, aircraft_client, db_path, monkeypatch, done
    )

    assert runner.attack_run_state is not None
    assert runner.atgm_run_state is None


def test_disengage_ends_both_the_attack_run_and_the_atgm_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Co-moving Fields: "disengage ... drop target ... lost contact" --
    `atgm_run_state is None` in the same poll, same as `attack_run_
    state`."""
    runner, crew_console, aircraft_client, db_path = _atgm_poll_loop_fixture(tmp_path)
    runner.attack_run_state = AttackRunState()
    runner.atgm_run_state = AtgmRunState(contact_id="CONTACT_1")
    crew_console.attack_run_transition = "disengage"

    done = threading.Event()

    def spy_drain_atgm_engage(now_sim: float, *, observ_is_on: bool) -> str | None:
        # The `disengage` branch never calls this -- if it did, this
        # test's `done.wait` would hang and time out, catching the bug.
        raise AssertionError("drain_atgm_engage must not run on disengage")

    monkeypatch.setattr(crew_console, "drain_atgm_engage", spy_drain_atgm_engage)

    def spy_drain_attack_run(
        state: AttackRunState | None,
        now_sim: float,
        ownship: OwnshipState,
        *,
        resolving_optic: object = None,
        vertical: bool = True,
        guidance_floor: object = None,
        sun_elevation_deg: object = None,
    ) -> AttackRunState | None:
        done.set()
        return state

    monkeypatch.setattr(crew_console, "drain_attack_run", spy_drain_attack_run)
    _run_one_atgm_poll(
        runner, crew_console, aircraft_client, db_path, monkeypatch, done
    )

    assert runner.attack_run_state is None
    assert runner.atgm_run_state is None


def test_lost_contact_ends_the_atgm_run_alongside_the_attack_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`drain_attack_run` returning `None` (drop target/cancel/lost
    contact, all folded into that one return) ends the ATGM run the same
    poll -- there is nothing left to guide on either."""
    runner, crew_console, aircraft_client, db_path = _atgm_poll_loop_fixture(tmp_path)
    runner.attack_run_state = AttackRunState()
    runner.atgm_run_state = AtgmRunState(contact_id="CONTACT_1")

    done = threading.Event()

    def spy_drain_attack_run(
        state: AttackRunState | None,
        now_sim: float,
        ownship: OwnshipState,
        *,
        resolving_optic: object = None,
        vertical: bool = True,
        guidance_floor: object = None,
        sun_elevation_deg: object = None,
    ) -> AttackRunState | None:
        done.set()
        return None

    monkeypatch.setattr(crew_console, "drain_attack_run", spy_drain_attack_run)
    _run_one_atgm_poll(
        runner, crew_console, aircraft_client, db_path, monkeypatch, done
    )

    assert runner.attack_run_state is None
    assert runner.atgm_run_state is None


# -- "where is it?"'s poll-loop wiring: `drain_where_is_it` is called right
# beside `drain_attack_run`, consuming and clearing
# `crew_console.where_is_it_requested` so it does not re-fire on the next
# poll. ---------------------------------------------------------------------


def _where_is_it_wiring_runner_and_console(
    aircraft_client: FakeConsoleAircraftClient,
) -> tuple[ConsolePerceptionRunner, CrewConsole]:
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    crew_console = CrewConsole(store=runner.store)
    runner.last_t_sim = 0.0
    runner.last_ownship_state = OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0
    )
    return runner, crew_console


def _drive_where_is_it_spy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    runner: ConsolePerceptionRunner,
    crew_console: CrewConsole,
    aircraft_client: FakeConsoleAircraftClient,
) -> list[object]:
    """Drives the real `_run_crew_text_poll_loop` with `run_once` replaced
    by a no-op (same harness shape as `test_crew_text_poll_loop_passes_
    the_used_optic_not_the_guidance_grant` above), with `crew_console.
    drain_where_is_it` replaced by a spy that records the `state`
    argument it was called with. Returns the list of recorded states --
    length 1 if the call happened exactly once and the flag did not
    re-fire on a later poll."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    monkeypatch.setattr(runner, "run_once", lambda flying=False, seat="copilot": None)
    calls: list[object] = []
    done = threading.Event()

    def spy_drain_where_is_it(
        state: object,
        now_sim: float,
        ownship: OwnshipState,
        *,
        resolving_optic: object = None,
    ) -> list[str]:
        calls.append(state)
        done.set()
        return ["Lined up."]

    monkeypatch.setattr(crew_console, "drain_where_is_it", spy_drain_where_is_it)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            10.0,
            stop_event,
        ),
    )
    poll_thread.start()
    try:
        assert done.wait(timeout=5.0), (
            "drain_where_is_it was never called -- the hand-set poll "
            "state did not reach the call site under test"
        )
        # One more poll's worth of time, to prove the flag does not
        # re-fire once cleared.
        time.sleep(0.05)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    return calls


def test_crew_text_poll_loop_drains_where_is_it_with_an_engaged_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`runner.attack_run_state` set (a run is engaged): `drain_where_
    is_it` is called with that same state object -- the live, per-
    contact state, not a throwaway one -- and `where_is_it_requested`
    clears so it does not re-fire on the next poll."""
    from belief.attack_run import AttackRunState

    aircraft_client = FakeConsoleAircraftClient(
        _console_telemetry_dict(), {"objects": []}
    )
    runner, crew_console = _where_is_it_wiring_runner_and_console(aircraft_client)
    runner.attack_run_state = AttackRunState()
    crew_console.where_is_it_requested = True

    calls = _drive_where_is_it_spy(
        tmp_path, monkeypatch, runner, crew_console, aircraft_client
    )

    assert calls == [runner.attack_run_state]
    assert crew_console.where_is_it_requested is False


def test_crew_text_poll_loop_drains_where_is_it_with_no_engaged_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`runner.attack_run_state is None` (disengaged, or never engaged)
    must not stop the poll loop from calling `drain_where_is_it` at all --
    the gate is "is a target selected," which `drain_where_is_it` itself
    decides, not "is a run engaged." The loop always calls it whenever the
    flag is set, passing through whatever `runner.attack_run_state` happens
    to be, `None` included."""
    aircraft_client = FakeConsoleAircraftClient(
        _console_telemetry_dict(), {"objects": []}
    )
    runner, crew_console = _where_is_it_wiring_runner_and_console(aircraft_client)
    assert runner.attack_run_state is None
    crew_console.where_is_it_requested = True

    calls = _drive_where_is_it_spy(
        tmp_path, monkeypatch, runner, crew_console, aircraft_client
    )

    assert calls == [None]
    assert crew_console.where_is_it_requested is False


# -- `BL-15`: the real poll loop detects a genuine mission (re)start and
# resets belief/mission memory. The per-class completeness guarantee (every
# field not in a documented preserve-set resets to its constructor default)
# lives in `test_mission_start_reset.py`; this is the wiring-level proof
# that `_check_for_new_mission` is actually reached from
# `_run_crew_text_poll_loop`, once per poll, before `run_once()`. ---------


def test_crew_text_poll_loop_resets_belief_on_mission_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Drives the real `_run_crew_text_poll_loop` with `run_once` replaced
    by a no-op (same technique as the optic test above) -- this test only
    cares whether the loop's own `_check_for_new_mission` call site fires a
    reset when the aircraft layer reports a new `sequence`, not how
    `run_once` itself behaves."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    aircraft_client = FakeConsoleAircraftClient(
        _console_telemetry_dict(), {"objects": []}
    )
    # Simulate a process that has already seen sequence 1 (its own first
    # poll, already settled) -- the aircraft layer now reports sequence 2,
    # a genuine restart, from this poll loop's very first iteration.
    aircraft_client.mission_start_sequence = 2

    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    runner.last_mission_start_sequence = 1
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    crew_console.commands_handled = 5  # mission-scoped -- must reset

    runner.tasks.create(
        "scan_area",
        AttentionArea(
            id="AREA_1",
            center=GeoPosition(x=0.0, z=0.0, alt_m=0.0),
            radius_m=None,
            level="watch",
            source="scan_area",
            relative_sector="right",
        ),
        created_sim=0.0,
        deadline_sim=100.0,
        reason="test",
    )
    assert runner.tasks.tasks  # pre-condition: not already empty

    monkeypatch.setattr(runner, "run_once", lambda flying=False, seat="copilot": None)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            10.0,
            stop_event,
        ),
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_mission_start_sequence != 2 and time.monotonic() < deadline:
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert runner.last_mission_start_sequence == 2
    assert runner.tasks.tasks == []
    assert crew_console.commands_handled == 0


@pytest.mark.parametrize("mission_already_running", [False, True])
def test_crew_text_announces_each_mission_and_its_active_wingbrains(
    monkeypatch: pytest.MonkeyPatch, mission_already_running: bool
) -> None:
    aircraft = FakeConsoleAircraftClient(_console_telemetry_dict(), {"objects": []})
    runner = ConsolePerceptionRunner(aircraft_client=aircraft)  # type: ignore[arg-type]
    console = CrewConsole(store=runner.store, tasks=runner.tasks)
    messages: list[str] = []
    messages_by_poll: list[list[str]] = []
    roster: dict[str, Any] | None = None

    def flight_roster(sequence: int, *numbers: int) -> dict[str, Any]:
        return {
            "sequence": sequence,
            "phase": "roster",
            "members": [
                {
                    "unit_name": f"unit-{n}",
                    "unit_type": "Mi-24P",
                    "number": n,
                    "human": n == 1,
                }
                for n in numbers
            ],
        }

    states = [
        (1, None),
        (1, flight_roster(1, 4, 2, 1, 3)),
        (1, flight_roster(1, 4, 2, 1, 3)),
        (2, flight_roster(1, 4, 2, 1, 3)),  # stale roster from the old mission
        (2, flight_roster(2, 1)),  # solo flight has no Wingbrain notice
        (3, flight_roster(3, 1, 3)),
    ]
    expected = [
        ["Petrobrain active"],
        ["Wingbrain active for 2,3,4"],
        [],
        ["Petrobrain active"],
        [],
        ["Petrobrain active", "Wingbrain active for 3"],
    ]
    if not mission_already_running:
        states.insert(0, (None, None))
        expected.insert(0, [])

    polls = iter(states)
    aircraft.mission_start_sequence, roster = next(polls)

    def advance(stop_event: threading.Event, *_: object, **__: object) -> float:
        nonlocal roster
        messages_by_poll.append(messages.copy())
        messages.clear()
        following = next(polls, None)
        if following is None:
            stop_event.set()
        else:
            aircraft.mission_start_sequence, roster = following
        return 0.0

    monkeypatch.setattr(aircraft, "get_flight_roster_latest", lambda: roster)
    monkeypatch.setattr(aircraft, "post_screen_message", messages.append)
    monkeypatch.setattr(body_module, "_wait_for_next_tick", advance)

    _run_crew_text_poll_loop(
        runner,
        console,
        aircraft,
        None,
        None,
        1.0,
        threading.Event(),  # type: ignore[arg-type]
    )

    assert messages_by_poll == expected


def test_crew_text_poll_loop_switches_theatre_on_mission_restart(
    tmp_path: Path,
) -> None:
    """`BL-15` wiring-level proof: the real `_run_crew_text_poll_loop`
    passes `world_model_dir`/`trace_sink`/`forest_occlusion` through to
    `_check_for_new_mission` correctly, and an event naming a new theatre
    actually switches `runner.theatre`/`runner.world_model_conn` rather
    than the unit-level `_maybe_switch_theatre` tests
    (`test_mission_start_reset.py`) merely exercising the function in
    isolation."""
    from store.models import Region
    from store.writer import insert_region

    syria_path = tmp_path / "syria-full.sqlite"
    afghanistan_path = tmp_path / "afghanistan-full.sqlite"
    for path, theatre in ((syria_path, "Syria"), (afghanistan_path, "Afghanistan")):
        conn = open_for_build(path)
        insert_region(
            conn,
            Region(
                name=f"{theatre.lower()}-full",
                theatre=theatre,
                centre_x=0.0,
                centre_z=0.0,
                half_extent_x_m=1000.0,
                half_extent_z_m=1000.0,
                built_at="2026-10-19T00:00:00+00:00",
            ),
        )
        conn.commit()
        conn.close()

    aircraft_client = FakeConsoleAircraftClient(
        _console_telemetry_dict(), {"objects": []}
    )
    aircraft_client.mission_start_sequence = 2
    aircraft_client.mission_start_theatre = "Afghanistan"

    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    runner.last_mission_start_sequence = 1
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            syria_path,
            10.0,
            stop_event,
        ),
        kwargs={"world_model_dir": tmp_path},
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_mission_start_sequence != 2 and time.monotonic() < deadline:
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert runner.theatre == "Afghanistan"
    assert crew_console.refused is False


def test_crew_text_poll_loop_waits_for_dcs_to_name_the_theatre(
    tmp_path: Path,
) -> None:
    """`--world-model-dir` alone: the real poll loop starts with no store
    and refuses commands while polling telemetry normally, then loads the
    store for whatever theatre DCS's mission-start event names."""
    from store.models import Region
    from store.writer import insert_region

    syria_path = tmp_path / "syria-full.sqlite"
    conn = open_for_build(syria_path)
    insert_region(
        conn,
        Region(
            name="syria-full",
            theatre="Syria",
            centre_x=0.0,
            centre_z=0.0,
            half_extent_x_m=1000.0,
            half_extent_z_m=1000.0,
            built_at="2026-10-28T00:00:00+00:00",
        ),
    )
    conn.commit()
    conn.close()

    aircraft_client = FakeConsoleAircraftClient(
        _console_telemetry_dict(), {"objects": []}
    )
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(runner, crew_console, aircraft_client, None, None, 0.02, stop_event),
        kwargs={"world_model_dir": tmp_path},
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert runner.last_t_sim is not None  # telemetry polled with no store
        assert runner.theatre is None
        assert crew_console.refused is True

        aircraft_client.mission_start_sequence = 1
        aircraft_client.mission_start_theatre = "Syria"
        while runner.theatre is None and time.monotonic() < deadline:
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert runner.theatre == "Syria"
    assert runner.world_model_store == ("Syria", syria_path)
    assert crew_console.refused is False


def test_crew_text_poll_loop_refuses_commands_when_new_theatre_has_no_store(
    tmp_path: Path,
) -> None:
    """Same wiring, the degrade path: the mission's new theatre has no
    store at `world_model_dir`, so the real poll loop must enter refusal
    mode rather than crash or silently keep the old store running."""
    syria_path = tmp_path / "syria-full.sqlite"
    conn = open_for_build(syria_path)
    conn.close()

    aircraft_client = FakeConsoleAircraftClient(
        _console_telemetry_dict(), {"objects": []}
    )
    aircraft_client.mission_start_sequence = 2
    aircraft_client.mission_start_theatre = "Afghanistan"  # no store built for it

    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    runner.last_mission_start_sequence = 1
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            syria_path,
            10.0,
            stop_event,
        ),
        kwargs={"world_model_dir": tmp_path},
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while crew_console.refused is False and time.monotonic() < deadline:
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert crew_console.refused is True
    assert crew_console.handle_command("watch_nearest", now_sim=0.0) == [
        "system error, world model not loaded"
    ]


def test_connection_reporter_says_disconnected_once_then_connected_once(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """One line when the collector goes away, one when it returns, and
    nothing for the retries in between.

    The poll loop retries every `poll_interval_s`; a fresh traceback every
    second for as long as an aircraft layer stays down is noise. The pilot
    needs the state change, not the same fact once a second (user's rule).

    Asserts the actual emitted messages rather than call counts -- these
    are lines a person reads on a terminal while flying, so the test pins
    what they say.

    Filters `caplog.records` down to this module's own logger --
    `caplog.at_level(level, logger=name)` only scopes the *level* of the
    named logger; it does not limit which records land in
    `caplog.records`, since pytest's log-capture handler is attached to
    the *root* logger for every test regardless of the `logger=` passed
    to `at_level`. A `belief.brain_client.BrainLayerClient` pointed at an
    unreachable URL elsewhere in this suite starts a daemon `_poll_loop`
    thread that is never stopped (nothing stops a `daemon=True` thread)
    and retries forever, logging "background brain reply poll failed
    (retrying)" via its own `belief.brain_client` logger every ~1.0 s for
    the rest of the pytest session. That record propagates to root like
    any other and would land in this test's `caplog.records` whenever its
    brief assertion window coincides with one of those retries -- a timing
    coincidence `--randomly-seed` alone does not pin.
    """
    reporter = body_module.ConnectionReporter(body_module.logger)
    dead = AircraftLayerError("request to http://host/x failed: refused")

    with caplog.at_level(logging.INFO, logger=body_module.__name__):
        reporter.report_failure(dead)
        reporter.report_failure(dead)
        reporter.report_failure(dead)
        reporter.report_success()
        reporter.report_success()

    messages = [
        record.getMessage()
        for record in caplog.records
        if record.name == body_module.__name__
    ]
    assert messages == [
        "aircraft layer disconnected (request to http://host/x failed: refused)",
        "aircraft layer connected",
    ], messages


def test_connection_reporter_announces_the_first_connection(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A first successful poll says "connected" rather than staying silent.

    The state starts unknown rather than connected precisely so this
    happens -- "it is working" is worth one line at startup, and without
    it the pilot cannot tell a healthy run from one that has not reached
    the collector yet.

    Filters to this module's own logger -- see the sibling
    `test_connection_reporter_says_disconnected_once_then_connected_once`'s
    docstring for why an unfiltered `caplog.records` is order-dependent
    (a leaked `BrainLayerClient` daemon thread elsewhere in the suite
    logs via a different logger that also propagates to root).
    """
    reporter = body_module.ConnectionReporter(body_module.logger)

    with caplog.at_level(logging.INFO, logger=body_module.__name__):
        reporter.report_success()

    messages = [
        r.getMessage() for r in caplog.records if r.name == body_module.__name__
    ]
    assert messages == ["aircraft layer connected"], messages


def test_connection_reporter_reannounces_after_a_recovery_and_a_second_drop(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Each real transition gets its own line -- the suppression is of
    repeats, not of subsequent events.

    Filters to this module's own logger -- see
    `test_connection_reporter_says_disconnected_once_then_connected_once`'s
    docstring for why an unfiltered `caplog.records` is order-dependent."""
    reporter = body_module.ConnectionReporter(body_module.logger)
    dead = AircraftLayerError("request to http://host/x failed: refused")

    with caplog.at_level(logging.INFO, logger=body_module.__name__):
        reporter.report_failure(dead)
        reporter.report_success()
        reporter.report_failure(dead)
        reporter.report_failure(dead)
        reporter.report_success()

    messages = [
        r.getMessage() for r in caplog.records if r.name == body_module.__name__
    ]
    assert messages == [
        "aircraft layer disconnected (request to http://host/x failed: refused)",
        "aircraft layer connected",
        "aircraft layer disconnected (request to http://host/x failed: refused)",
        "aircraft layer connected",
    ]


def test_only_a_dead_socket_counts_as_connection_loss() -> None:
    """A defect in our own poll cycle still gets its traceback.

    `AircraftLayerError` is raised both for an unreachable collector and
    for a reply that is not valid JSON, so the cause chain is what
    separates them. Collapsing a real defect into a quiet "disconnected"
    line is the failure this distinction exists to prevent -- it would
    hide exactly the bug a flight is meant to surface.
    """
    refused = AircraftLayerError("unreachable")
    refused.__cause__ = urllib.error.URLError("connection refused")
    timed_out = AircraftLayerError("unreachable")
    timed_out.__cause__ = TimeoutError("timed out")
    bad_json = AircraftLayerError("invalid JSON from http://host/x: line 1")

    assert body_module._is_connection_loss(refused) is True
    assert body_module._is_connection_loss(timed_out) is True
    assert body_module._is_connection_loss(bad_json) is False
    assert body_module._is_connection_loss(ValueError("something else")) is False


# --- _wait_for_next_tick ---------------------------------------------------


def test_wait_for_next_tick_sleeps_only_the_remainder_of_the_interval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The defect this fixes: the loops used to wait the *whole* interval
    after the work, so a 1.0 s setting with 0.33 s of work realised 1.33 s.
    Sleeping to a deadline means the wait absorbs the work."""
    waits: list[float] = []
    monkeypatch.setattr(body_module.time, "monotonic", lambda: 100.33)
    stop_event = threading.Event()
    monkeypatch.setattr(stop_event, "wait", lambda timeout: waits.append(timeout))

    next_tick = body_module._wait_for_next_tick(stop_event, 101.0, 1.0)

    assert waits == [pytest.approx(0.67)]
    assert next_tick == pytest.approx(102.0)


def test_wait_for_next_tick_does_not_sleep_when_the_work_overran(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An overrunning poll gets no sleep at all -- it is already late."""
    waits: list[float] = []
    monkeypatch.setattr(body_module.time, "monotonic", lambda: 101.4)
    stop_event = threading.Event()
    monkeypatch.setattr(stop_event, "wait", lambda timeout: waits.append(timeout))

    next_tick = body_module._wait_for_next_tick(stop_event, 101.0, 1.0)

    assert waits == []
    assert next_tick == pytest.approx(102.4)


def test_wait_for_next_tick_drops_missed_ticks_rather_than_queueing_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The stated overrun policy (`_wait_for_next_tick`'s own docstring):
    a poll that overran by several intervals re-bases its next deadline on
    the clock now, so the debt is *dropped*. Advancing by one interval
    regardless would queue the missed ticks and make the loop run
    back-to-back with no sleep until it had repaid them -- on a thread that
    is already behind, and with nothing to catch up on, since every poll
    reads the latest telemetry rather than a backlog."""
    waits: list[float] = []
    # Four intervals past a 1.0 s deadline.
    monkeypatch.setattr(body_module.time, "monotonic", lambda: 105.0)
    stop_event = threading.Event()
    monkeypatch.setattr(stop_event, "wait", lambda timeout: waits.append(timeout))

    next_tick = body_module._wait_for_next_tick(stop_event, 101.0, 1.0)

    assert waits == []
    # 106.0, not 102.0: the three skipped ticks are gone, and the next poll
    # gets a full interval of sleep rather than none.
    assert next_tick == pytest.approx(106.0)


def test_wait_for_next_tick_returns_immediately_when_stopping() -> None:
    """A set `stop_event` must not hold the loop for a whole interval --
    `Event.wait` returns at once, which is what makes shutdown prompt."""
    stop_event = threading.Event()
    stop_event.set()

    started = time.monotonic()
    body_module._wait_for_next_tick(stop_event, started + 5.0, 5.0)

    assert time.monotonic() - started < 1.0


def test_no_stale_five_hertz_claims_remain_in_src() -> None:
    """Body-layer's poll interval is 1.0 s, never five hertz -- that is
    `Export.lua`'s producer rate. A docstring claiming otherwise misleads
    every reader about this loop's cadence, so a reappearance is worth
    failing a build over.

    `perception/motion.py` is deliberately exempt: its five-hertz claim is
    a *behavioural* assumption about object arrival rate, not a statement
    about this loop's own rate."""
    src = Path(body_module.__file__).parent
    offenders = sorted(
        str(path.relative_to(src))
        for path in src.rglob("*.py")
        if path.name != "motion.py"
        and any(claim in path.read_text(encoding="utf-8") for claim in ("5 Hz", "5Hz"))
    )

    assert offenders == []


# -- Live LOS coverage logging, real crew-text poll loop: the
# WARNING-transition half, driven directly against the real poll loop
# (`test_crew_text_poll_loop_logs_the_coverage_summary_in_its_finally_block`
# above covers the finally-block summary). ---------------------------------


def test_crew_text_poll_loop_warns_on_the_live_los_coverage_gap_once(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Security's advisory finding, ported to the real `_run_crew_text_
    poll_loop` (the plain-logger branch this was first written against is
    gone -- see the section comment above): drives two real polls against
    a single frame with no `"line_of_sight"` key at all (the feed-absent
    cause, `naked_eye_source._resolve_live_los_by_object_id`'s
    `line_of_sight is None` branch) and a world object with no
    `unit_name` either, so gate 4 rejects it fail-closed on both polls.
    The transition fires on poll 1 (`no_verdict` 0 -> 1) and must not fire
    again on poll 2 (`no_verdict` 1 -> 2, not a zero-to-nonzero
    transition) -- asserts exactly one record, not `>= 1`, the same
    distinction the pure-function test above makes for the same reason."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    aircraft_client = FakeConsoleAircraftClient(
        _console_telemetry_dict(), {"objects": [_t72_world_object_no_live_verdict()]}
    )
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    crew_console = CrewConsole(store=runner.store)

    real_run_once = runner.run_once
    calls: list[int] = []
    second_poll_done = threading.Event()

    def counting_run_once(
        flying: bool = False, seat: str = "copilot"
    ) -> list[Observation]:
        result = real_run_once()
        calls.append(len(calls))
        if len(calls) >= 2:
            second_poll_done.set()
        return result

    runner.run_once = counting_run_once  # type: ignore[method-assign]
    stop_event = threading.Event()

    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
    )
    with caplog.at_level(logging.WARNING, logger=body_module.__name__):
        poll_thread.start()
        try:
            assert second_poll_done.wait(timeout=10.0), (
                "the poll loop did not complete two cycles in time"
            )
        finally:
            stop_event.set()
            poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    warnings = [r for r in caplog.records if "live LOS coverage gap" in r.getMessage()]
    assert len(warnings) == 1, warnings


# -- Logging visibility under the real, unconfigured default: every test
# above this point proves the call fires, using `caplog.at_level(...)`,
# which forcibly lowers the effective level for its block -- and so can
# hide a line that is invisible in a real run. These two prove the two log
# lines are visible with *no* level override at all, i.e. under whatever
# `main()` itself configures (`_configure_logger_for_main`), the same way a
# real operator running `python -m body ...` would see them. ---------------


def test_log_live_los_coverage_summary_is_visible_under_default_logging_config(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """No `caplog.at_level` anywhere in this test -- `capsys` captures
    whatever actually lands on the real `sys.stderr` stream.

    `_configure_logger_for_main()` runs unconditionally at the top of
    `main()`, before `main()` builds anything else, so this calls it
    directly and then the real logging function, rather than driving a
    full `main()` CLI invocation: the crew-session path blocks on real
    `sys.stdin` inside `_run_crew_text_repl`, which a
    `KeyboardInterrupt` raised on the *background* poll thread cannot
    unblock; testing the two real functions this config call is actually
    for proves the same property."""
    source = _naked_eye_source_stub()
    source.live_los_coverage.evaluated = 2
    source.live_los_coverage.no_verdict = 2

    body_module._configure_logger_for_main()
    body_module._log_live_los_coverage_summary([source])

    stderr = capsys.readouterr().err
    assert (
        "live LOS coverage: 2/2 gate-4 evaluations had no live verdict this sortie"
        in stderr
    ), stderr


def test_live_los_coverage_gap_warning_is_visible_under_default_logging_config(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The transition warning's half of the same proof. `logging.
    lastResort`'s own `WARNING` threshold would show it without any
    configuration; this pins that it stays visible once
    `_configure_logger_for_main` manages this logger's level and handler
    explicitly. See the test above for why this calls
    `_configure_logger_for_main()` directly rather than driving a full
    `main()` CLI invocation."""
    source = _naked_eye_source_stub()
    source.live_los_coverage.no_verdict = 1  # 0 -> nonzero fires the warning

    body_module._configure_logger_for_main()
    body_module._warn_live_los_coverage_gap_once([source], False)

    stderr = capsys.readouterr().err
    assert "live LOS coverage gap" in stderr, stderr


# -- The `_run_crew_text_poll_loop` wiring for the guidance-unit power-up
# (takeoff detection -> sequencer advance -> `sight_ready` -> "Guidance
# unit ready" spoken exactly once) and the OBSERV/weapons-safety cockpit
# write-through, driven through the *real* poll loop -- `belief.
# sight_effector`'s own pure-function tests cannot catch a broken wiring
# (mutations such as forcing the takeoff rising-edge `if` to `False`, or
# removing the `announced` guard in `CrewConsole.drain_guidance_unit_ready`,
# leave them green). These tests drive `_run_crew_text_poll_loop` on a real
# thread, same technique as `test_crew_text_poll_loop_resets_belief_on_
# mission_restart` above, mutating the fake client's telemetry between
# polls the way a real sortie's clock would. --------------------------------


def test_takeoff_runs_the_guidance_unit_power_up_sequence_through_the_real_poll_loop(
    tmp_path: Path,
) -> None:
    """The full power-up sequence, through the real loop: no write while
    still on the ground; the four switches written in order on the
    takeoff rising edge. `[[BL-B80]]`: the sequence completing does not
    *declare* readiness itself -- `sight_ready` stays `False` until the
    real 960 lamp is observed lit, simulated here via the fake's
    `raw_args`; "Guidance unit ready."
    then speaks exactly once across several subsequent polls, not once
    per poll.

    A genuine cold start: the lamp is observed explicitly *unlit*
    (`ready_lamp: False`) for at least one poll before it lights, so the
    rise is a real observed off->on edge ("only on change") -- not merely
    the lamp's first-ever sample, which `test_guidance_unit_ready_is_
    silent_on_a_warm_air_start_through_the_real_poll_loop` below covers
    and which must *not* speak."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 5.0  # on the ground (<= the 10 m threshold)
    telemetry["dcs_model_time_s"] = 0.0

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    crew_console.output = io.StringIO()
    effector_sequences, effector_registry = _fixture_effector_config()
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None, "the first on-ground poll never landed"

        # No power-up while still on the ground.
        assert aircraft_client.cockpit_switch_writes == []
        assert crew_console.sight_ready is False

        # Takeoff: the rising edge. A genuine cold instrument reads every
        # switch explicitly *off* (known, not unknown) -- R12's implicit
        # self-check sees an immediate mismatch against each row's own
        # target and writes straight away, with no 5s "unknown readback"
        # wait tax (`EFFECTOR_CONDITION_READBACK_WAIT_S`) that an absent
        # reading would otherwise impose (see the "unknown" test below).
        telemetry["altitude_agl_m"] = 500.0
        sim_t = 1.0
        telemetry["dcs_model_time_s"] = sim_t
        aircraft_client.raw_args = {
            "773": 0.0,
            "761": 0.0,
            "885": 0.0,
            "955": 0.0,
        }

        deadline = time.monotonic() + 5.0
        while (
            len(aircraft_client.cockpit_switch_writes) < 4
            and time.monotonic() < deadline
        ):
            # `sight_ready` must not flip true before the fourth switch is
            # written -- checked every iteration a partial count is seen,
            # not only at the end, so a sequencer that readied early would
            # be caught even if the 4th write landed on the very next tick.
            seen = len(aircraft_client.cockpit_switch_writes)
            if 0 < seen < 4:
                assert crew_console.sight_ready is False, (
                    f"sight_ready went true after only {seen} of 4 switches"
                )
            # Each write is gated by `EFFECTOR_SEQUENCE_STEP_DELAY_S` of
            # *sim* time, not wall time -- advance the fake's own clock,
            # or the sequence stalls after the first switch.
            sim_t += EFFECTOR_SEQUENCE_STEP_DELAY_S + 0.1
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)

        assert aircraft_client.cockpit_switch_writes == [
            (6, 3028, 1.0),
            (16, 3015, 1.0),
            (7, 3001, 1.0),
            (6, 3030, 1.0),
        ], aircraft_client.cockpit_switch_writes

        # The sequence has completed but the real 960 lamp has not been
        # observed yet -- `[[BL-B80]]`'s own readiness source.
        assert crew_console.sight_ready is False

        # The lamp is observed explicitly unlit first -- a real cold
        # start, not merely an unobserved reading -- so the later rise is
        # a genuine off->on edge.
        aircraft_client.raw_args = {"960": 0.0}
        deadline = time.monotonic() + 5.0
        while (
            runner.guidance_unit_state.ready_observed is not False
            and time.monotonic() < deadline
        ):
            sim_t += 0.5
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
        assert runner.guidance_unit_state.ready_observed is False

        # The lamp lights.
        aircraft_client.raw_args = {"960": 1.0}

        # A few more polls, sim time still advancing -- "Guidance unit
        # ready." must stay spoken exactly once, not once per poll
        # (the reviewer's second mutation: removing the `announced` guard).
        for _ in range(6):
            sim_t += 0.5
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert crew_console.sight_ready is True
    assert runner.guidance_unit_state.ready_observed is True
    assert runner.guidance_unit_state.guidance_unit_ready_prev_observed is True
    assert isinstance(crew_console.output, io.StringIO)
    spoken = crew_console.output.getvalue()
    assert spoken.count("Guidance unit ready.") == 1, spoken


def test_guidance_unit_ready_is_silent_on_a_warm_air_start_through_the_real_poll_loop(
    tmp_path: Path,
) -> None:
    """Rule "only on change": a warm air start (already airborne, guidance unit
    already powered up before the first poll) has the 960 lamp reading lit
    on the very first cockpit-switch sample, with no prior `False`
    observation to rise from. That must stay silent -- a one-shot latch
    that spoke on any first-ever lit reading would wrongly speak here."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0  # already airborne
    sim_t = 100.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    # The lamp already reads lit on the very first poll -- no prior
    # `False` sample exists anywhere, matching a real warm air start.
    # The first airborne sample is still a takeoff edge (`on_ground`
    # defaults `True`), but every switch already reads *on* (the row's
    # implicit self-check), so it collapses to zero writes in one poll -- a
    # warm start finishing the power-up "on its own" by simply having
    # nothing left to do.
    aircraft_client.raw_args = {
        "960": 1.0,
        "773": 1.0,
        "761": 1.0,
        "885": 1.0,
        "955": 1.0,
    }
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    crew_console.output = io.StringIO()
    effector_sequences, effector_registry = _fixture_effector_config()
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while crew_console.sight_ready is not True and time.monotonic() < deadline:
            time.sleep(0.01)
        assert crew_console.sight_ready is True

        # A few more polls -- still never spoken.
        for _ in range(6):
            sim_t += 0.5
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert runner.guidance_unit_state.ready_observed is True
    # Air start with every switch already on: no writes (R4/R12).
    assert aircraft_client.cockpit_switch_writes == []
    assert isinstance(crew_console.output, io.StringIO)
    spoken = crew_console.output.getvalue()
    assert "Guidance unit ready." not in spoken, spoken


def test_guidance_unit_ready_speaks_again_after_a_power_cycle_through_the_real_poll_loop(
    tmp_path: Path,
) -> None:
    """Bug fix, same decision: a power cycle (lamp lit, then observed
    unlit, then lit again) must announce a second time -- the old
    one-shot `announced` latch never reset, so a real power-down/
    power-up during a sortie went silent forever after the first
    announcement. Starts from a state that has already observed the lamp
    unlit once (`ready_observed=False`, matching `guidance_unit_ready_
    prev_observed=False`) so the first rise in this test is itself a
    genuine edge, then drives the lamp off and on again to prove the
    second rise speaks too -- and that it does not speak a third time
    while staying lit afterwards."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0  # already airborne
    sim_t = 100.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    # Already warm (every switch on) -- the takeoff edge this airborne
    # first sample also triggers (`on_ground` defaults `True`) collapses
    # to zero writes via R12's self-check, same as the warm-air-start
    # test above; only the lamp-edge behaviour is under test here.
    aircraft_client.raw_args = {
        "960": 0.0,
        "773": 1.0,
        "761": 1.0,
        "885": 1.0,
        "955": 1.0,
    }
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    runner.guidance_unit_state = GuidanceUnitState(
        ready_observed=False,
        guidance_unit_ready_prev_observed=False,
    )
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    crew_console.output = io.StringIO()
    effector_sequences, effector_registry = _fixture_effector_config()
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None

        # First rise.
        aircraft_client.raw_args = {"960": 1.0}
        deadline = time.monotonic() + 5.0
        while crew_console.sight_ready is not True and time.monotonic() < deadline:
            sim_t += 0.5
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
        assert crew_console.sight_ready is True
        assert isinstance(crew_console.output, io.StringIO)
        assert crew_console.output.getvalue().count("Guidance unit ready.") == 1

        # Power down: the lamp is observed unlit again.
        aircraft_client.raw_args = {"960": 0.0}
        deadline = time.monotonic() + 5.0
        while crew_console.sight_ready is not False and time.monotonic() < deadline:
            sim_t += 0.5
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
        assert crew_console.sight_ready is False

        # Power up again: the second rise.
        aircraft_client.raw_args = {"960": 1.0}
        deadline = time.monotonic() + 5.0
        while crew_console.sight_ready is not True and time.monotonic() < deadline:
            sim_t += 0.5
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
        assert crew_console.sight_ready is True

        # Staying lit afterwards must not speak a third time.
        for _ in range(6):
            sim_t += 0.5
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert isinstance(crew_console.output, io.StringIO)
    spoken = crew_console.output.getvalue()
    assert spoken.count("Guidance unit ready.") == 2, spoken


def test_second_takeoff_in_the_same_mission_does_not_rerun_the_power_up(
    tmp_path: Path,
) -> None:
    """The takeoff trigger fires on **every** takeoff, no `takeoff_seen`
    latch -- it is the row-level implicit self-check (every switch already
    reads *on*) that makes a repeat takeoff a no-op, not a guard around
    firing the trigger at all. This test drives two takeoff edges (the
    first from the airborne first sample, `on_ground` defaulting `True`;
    the second a real landing-then-takeoff) and asserts zero writes across
    both."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0  # already airborne
    sim_t = 100.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    # Every switch already reads on -- both takeoff edges this test
    # drives must each collapse to zero writes via R12's self-check.
    aircraft_client.raw_args = {
        "773": 1.0,
        "761": 1.0,
        "885": 1.0,
        "955": 1.0,
    }
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    runner.guidance_unit_state = GuidanceUnitState(
        ready_observed=True,
        guidance_unit_ready_prev_observed=True,
    )
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    effector_sequences, effector_registry = _fixture_effector_config()
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None
        # The airborne first sample is itself a takeoff edge -- confirm it
        # already produced zero writes before driving the second one.
        time.sleep(0.1)
        assert aircraft_client.cockpit_switch_writes == []

        # Land, then take off again -- the second, genuine edge.
        telemetry["altitude_agl_m"] = 5.0
        sim_t += 1.0
        telemetry["dcs_model_time_s"] = sim_t
        deadline = time.monotonic() + 5.0
        while not crew_console.on_ground and time.monotonic() < deadline:
            time.sleep(0.01)
        assert crew_console.on_ground is True, "the landing was never observed"

        telemetry["altitude_agl_m"] = 500.0
        sim_t += 1.0
        telemetry["dcs_model_time_s"] = sim_t
        deadline = time.monotonic() + 5.0
        while crew_console.on_ground and time.monotonic() < deadline:
            time.sleep(0.01)
        assert crew_console.on_ground is False, "the second takeoff was never observed"

        # A few more polls to give a wrongly-re-armed sequencer a chance to
        # write again.
        for _ in range(5):
            sim_t += EFFECTOR_SEQUENCE_STEP_DELAY_S + 0.1
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == []


def test_observ_and_weapons_safety_write_through_the_real_poll_loop(
    tmp_path: Path,
) -> None:
    """Once `sight_ready`, "Observ on" writes arg 886 (device 7, cmd 3002,
    value 1.0); "weapons armed"/"weapons safe" write arg 673 (device 6,
    cmd 3020) -- all through the real `handle_command` ->
    `_run_crew_text_poll_loop` drain path, not just the handler setting
    the one-shot transition field. Also: "Observ on" *before* ready writes
    nothing and is refused (the Lua speech rule checks readiness synchronously,
    unit-tested in `test_crew_console.py`, but reproduced here against the
    real loop so a future change to the gate's wiring is caught here too).

    `handle_command` itself returns `[]` for every one of these three --
    `_fixture_effector_config`'s frozen fixture rows carry no
    `petrovich-says` text, so there is nothing for the engine to speak
    either; `test_weapons_armed_sequence_row_speaks_through_the_real_poll_
    loop` below is what exercises the engine's own spoken line with a
    sequence that does carry one."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    # On the ground, matching `CrewConsole.on_ground`'s own default
    # (`True`) -- so the first poll is *not* a takeoff rising edge, and
    # the power-up sequence genuinely has not started yet for the
    # pre-ready OBSERV-on refusal below.
    telemetry["altitude_agl_m"] = 5.0
    sim_t = 100.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    # Not yet ready -- the pre-ready OBSERV-on refusal is checked against
    # this state before the sequence is set up to complete.
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    effector_sequences, effector_registry = _fixture_effector_config()
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
            "polled_args": {"mi-24p": (886, 960)},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while crew_console.aircraft_config is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert crew_console.aircraft_config is not None
        assert crew_console.sight_ready is False

        # OBSERV on before ready: refused, no write.
        install_rules(crew_console)
        lines = crew_console.handle_command("observ_on", now_sim=sim_t)
        assert lines == ["Unable, guidance unit not ready."]
        time.sleep(0.1)
        assert aircraft_client.cockpit_switch_writes == []

        # Report the ready lamp without re-running takeoff detection.
        # Readback for "observ"/"weapon_safety"
        # (886/673) is seeded known-off, so each row's own implicit self-
        # check (R12) writes immediately rather than waiting on sim time
        # the test's polling loops below never advance.
        aircraft_client.raw_args = {"886": 0.0, "673": 0.0, "960": 1.0}
        deadline = time.monotonic() + 5.0
        while not crew_console.sight_ready and time.monotonic() < deadline:
            time.sleep(0.01)
        assert crew_console.sight_ready is True

        lines = crew_console.handle_command("observ_on", now_sim=sim_t)
        assert lines == []
        deadline = time.monotonic() + 5.0
        while (
            7,
            3002,
            1.0,
        ) not in aircraft_client.cockpit_switch_writes and time.monotonic() < deadline:
            time.sleep(0.01)
        assert (7, 3002, 1.0) in aircraft_client.cockpit_switch_writes

        lines = crew_console.handle_command("weapons_armed", now_sim=sim_t)
        assert lines == []
        deadline = time.monotonic() + 5.0
        while (
            6,
            3020,
            1.0,
        ) not in aircraft_client.cockpit_switch_writes and time.monotonic() < deadline:
            time.sleep(0.01)
        assert (6, 3020, 1.0) in aircraft_client.cockpit_switch_writes

        # The cockpit's own readback now reflects the just-armed switch --
        # without updating it, "weapons safe"'s own self-check would see
        # its target (0.0) already matching this stale 0.0 reading and
        # wrongly skip rather than write.
        aircraft_client.raw_args = {"886": 1.0, "673": 1.0}

        lines = crew_console.handle_command("weapons_safe", now_sim=sim_t)
        assert lines == []
        deadline = time.monotonic() + 5.0
        while (
            6,
            3020,
            0.0,
        ) not in aircraft_client.cockpit_switch_writes and time.monotonic() < deadline:
            time.sleep(0.01)
        assert (6, 3020, 0.0) in aircraft_client.cockpit_switch_writes
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert runner.effector_state.commanded_values["observ"] == "on"
    assert runner.effector_state.commanded_values["weapon_safety"] == "safe"


def _effector_config_with_speaking_weapons_arm() -> tuple[
    dict[tuple[str, str, str], EffectorTable], dict[str, EffectorDef]
]:
    """Isolate a speaking row from unrelated startup tables."""
    _tables, registry = _fixture_effector_config()
    merged = {}
    merged[(AIRCRAFT, PETROVICH_ROLE, EffectorTrigger.WEAPONS_ARM.value)] = (
        EffectorTable(
            rows=(
                SwitchRow(
                    effector="weapon_safety",
                    value="armed",
                    petrovich_says="weapons armed",
                ),
            ),
            read_args=frozenset({673}),
            step_delay_s=None,
            label="fake-weapons-arm.lua",
        )
    )
    return merged, registry


def test_weapons_armed_sequence_row_speaks_through_the_real_poll_loop(
    tmp_path: Path,
) -> None:
    """The "weapons armed" command drives the real `handle_command` ->
    poll loop -> `advance_effectors` -> `drain_effector_speech` path end
    to end, with a sequence row that actually carries a `petrovich-says`
    cell -- `handle_command` itself returns `[]` (checked by
    `test_observ_and_weapons_safety_write_through_the_real_poll_loop`
    above), the line comes from the engine. Spoken exactly once even after
    several more polls once the row has already completed -- the command
    fires the trigger once, the completed run leaves
    no pending table, and `advance` does not report its line again."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0  # airborne; no readiness gate to clear
    sim_t = 100.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    aircraft_client.raw_args = {"673": 0.0}
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    crew_console.output = io.StringIO()
    effector_sequences, effector_registry = _effector_config_with_speaking_weapons_arm()
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None

        install_rules(crew_console)
        lines = crew_console.handle_command("weapons_armed", now_sim=sim_t)
        assert lines == []
        deadline = time.monotonic() + 5.0
        while (
            6,
            3020,
            1.0,
        ) not in aircraft_client.cockpit_switch_writes and time.monotonic() < deadline:
            time.sleep(0.01)
        assert (6, 3020, 1.0) in aircraft_client.cockpit_switch_writes

        # The readback now reflects the just-armed switch, so a wrongly
        # re-armed sequencer would see its own self-check already
        # satisfied and have nothing further to write -- this is purely
        # to give any such bug a few more polls to speak again, not to
        # provoke a second write.
        aircraft_client.raw_args = {"673": 1.0}
        for _ in range(5):
            sim_t += EFFECTOR_SEQUENCE_STEP_DELAY_S + 0.1
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert isinstance(crew_console.output, io.StringIO)
    spoken = crew_console.output.getvalue()
    assert spoken.count("Weapons armed.") == 1, spoken


# -- Mission-start triggers -- `MISSION_START`/`MISSION_START_IN_AIR`,
# through the real poll loop, same technique as the takeoff tests above.
# No production sequence file ships for either trigger ("the user writes
# those"), so each test here supplies its own tiny synthetic one --
# `MISSION_START` writes `observ` (arg 886), `MISSION_START_IN_AIR` writes
# `weapon_safety` (arg 673), deliberately *not* any of `takeoff`'s own four
# switches (`missile_power`/`cplr_distr`/`sight_power`/`scho_pwr_b1`), so a
# write observed in `cockpit_switch_writes` unambiguously identifies which
# trigger produced it, including against a takeoff that fires for an
# unrelated reason (the airborne-first-sample edge every takeoff test
# exercises). Every test below settles on the ground first for exactly
# that reason: a process's very first ownship sample being airborne is
# *itself* a takeoff edge under `on_ground`'s `True` default, same as
# `test_second_takeoff_in_the_same_mission_does_not_rerun_the_power_up`
# relies on deliberately -- settling grounded keeps that behaviour from
# ever entering the picture here. -----------------------------------------


def _effector_config_with_mission_start_sequences() -> tuple[
    dict[tuple[str, str, str], EffectorTable], dict[str, EffectorDef]
]:
    """The real committed registry/takeoff/OBSERV/weapons files, plus one
    synthetic one-row sequence each for `MISSION_START` (writes `observ`)
    and `MISSION_START_IN_AIR` (writes `weapon_safety`) -- see the section
    banner above for why those two and not any of `takeoff`'s own four.
    A fresh dict copy of `_fixture_effector_config()`'s cached sequences --
    never mutates the module-level cache other tests share."""
    sequences, registry = _fixture_effector_config()
    merged = dict(sequences)
    merged[(AIRCRAFT, PETROVICH_ROLE, EffectorTrigger.MISSION_START.value)] = (
        EffectorTable(
            rows=(SwitchRow(effector="observ", value="on"),),
            read_args=frozenset({886}),
            step_delay_s=None,
            label="fake-mission-start.lua",
        )
    )
    merged[(AIRCRAFT, PETROVICH_ROLE, EffectorTrigger.MISSION_START_IN_AIR.value)] = (
        EffectorTable(
            rows=(SwitchRow(effector="weapon_safety", value="armed"),),
            read_args=frozenset({673}),
            step_delay_s=None,
            label="fake-mission-start-in-air.lua",
        )
    )
    return merged, registry


_MISSION_START_WRITE = (7, 3002, 1.0)  # observ on
_MISSION_START_IN_AIR_WRITE = (6, 3020, 1.0)  # weapon_safety armed
_TAKEOFF_WRITES = [(6, 3028, 1.0), (16, 3015, 1.0), (7, 3001, 1.0), (6, 3030, 1.0)]

#: Every readback this section's sequences, plus the real takeoff file,
#: could ever consult -- seeded known-off so each row's R12 implicit
#: self-check writes immediately rather than waiting out `EFFECTOR_
#: CONDITION_READBACK_WAIT_S` for an absent reading (same posture as the
#: takeoff cold-start test above).
_MISSION_START_RAW_ARGS = {
    "773": 0.0,
    "761": 0.0,
    "885": 0.0,
    "955": 0.0,
    "886": 0.0,
    "673": 0.0,
}


def _settled_mission_start_runner(
    aircraft_client: FakeConsoleAircraftClient,
) -> ConsolePerceptionRunner:
    """A runner that has already settled sequence 1 of its own mission
    start (the ordinary "process just started, nothing to reset yet"
    case, `_check_for_new_mission`'s own first-poll rule) -- every test
    below then moves `aircraft_client.mission_start_sequence` to 2 to
    produce a genuine, detectable restart from the poll loop's very next
    iteration, same setup `test_crew_text_poll_loop_resets_belief_on_
    mission_restart` already uses."""
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    runner.last_mission_start_sequence = 1
    return runner


def test_ground_mission_start_fires_mission_start_only(tmp_path: Path) -> None:
    """A mission (re)start whose first fresh sample is on the ground
    fires `MISSION_START` and nothing else -- not `MISSION_START_IN_AIR`,
    and not `TAKEOFF` (rule 3: an air start must never look like a
    takeoff, and neither must a ground start be mistaken for one just
    because `on_ground` was reset to its default `True`)."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 5.0  # on the ground throughout
    sim_t = 50.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    aircraft_client.raw_args = _MISSION_START_RAW_ARGS
    runner = _settled_mission_start_runner(aircraft_client)
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    effector_sequences, effector_registry = (
        _effector_config_with_mission_start_sequences()
    )
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        # Settle the first poll (sequence 1, no reset) before arming the
        # restart -- otherwise `last_mission_start_sequence` could still
        # be `None` when the fake first reports sequence 2, which the
        # first-poll rule would then treat as "nothing to reset" instead
        # of a genuine restart.
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None
        assert aircraft_client.cockpit_switch_writes == [], (
            "the settle phase itself must not write anything"
        )

        # The restart: a different `t_sim` (a fresh mission's own model
        # clock), still grounded.
        sim_t = 0.5
        telemetry["dcs_model_time_s"] = sim_t
        aircraft_client.mission_start_sequence = 2
        deadline = time.monotonic() + 5.0
        while (
            _MISSION_START_WRITE not in aircraft_client.cockpit_switch_writes
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
        assert _MISSION_START_WRITE in aircraft_client.cockpit_switch_writes

        # A few more polls to give a wrongly-fired MISSION_START_IN_AIR or
        # TAKEOFF a chance to show up.
        for _ in range(5):
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == [_MISSION_START_WRITE]
    assert runner.pending_mission_start_fire is False
    assert runner.pending_mission_start_in_air_check is False


def test_air_mission_start_fires_both_mission_start_triggers_not_takeoff(
    tmp_path: Path,
) -> None:
    """The air-start case (explore-notes, verbatim: "No, only real
    takeoffs"): `MISSION_START` and `MISSION_START_IN_AIR` both fire, in
    that order (`MISSION_START`'s write lands no later than `MISSION_
    START_IN_AIR`'s own, since both are evaluated in the same poll
    block), and `TAKEOFF` never fires even though `on_ground` transitions
    `True` (the grounded settle phase) `-> False` (the observed airborne
    restart sample) exactly the way a real takeoff edge looks."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 5.0  # settle grounded
    sim_t = 50.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    aircraft_client.raw_args = _MISSION_START_RAW_ARGS
    runner = _settled_mission_start_runner(aircraft_client)
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    effector_sequences, effector_registry = (
        _effector_config_with_mission_start_sequences()
    )
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None
        assert crew_console.on_ground is True

        # The restart: a different `t_sim`, air start.
        sim_t = 0.5
        telemetry["dcs_model_time_s"] = sim_t
        telemetry["altitude_agl_m"] = 500.0
        aircraft_client.mission_start_sequence = 2
        deadline = time.monotonic() + 5.0
        while (
            _MISSION_START_IN_AIR_WRITE not in aircraft_client.cockpit_switch_writes
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
        assert _MISSION_START_IN_AIR_WRITE in aircraft_client.cockpit_switch_writes

        for _ in range(5):
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert sorted(aircraft_client.cockpit_switch_writes) == sorted(
        [_MISSION_START_WRITE, _MISSION_START_IN_AIR_WRITE]
    )
    assert crew_console.on_ground is False


def test_air_start_then_land_then_takeoff_fires_takeoff_once(tmp_path: Path) -> None:
    """Rule 3's second half: once the air-start's initial on-ground state
    is established (no `TAKEOFF`), a *real* ground->air transition
    afterwards still fires `TAKEOFF`, exactly once -- unambiguous here
    because this section's own mission-start writes (`observ`/`weapon_
    safety`) never overlap with the real takeoff file's four switches."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 5.0  # settle grounded
    sim_t = 50.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    aircraft_client.raw_args = _MISSION_START_RAW_ARGS
    runner = _settled_mission_start_runner(aircraft_client)
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    effector_sequences, effector_registry = (
        _effector_config_with_mission_start_sequences()
    )
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None

        # The restart: air start.
        sim_t = 0.5
        telemetry["dcs_model_time_s"] = sim_t
        telemetry["altitude_agl_m"] = 500.0
        aircraft_client.mission_start_sequence = 2
        deadline = time.monotonic() + 5.0
        while (
            _MISSION_START_IN_AIR_WRITE not in aircraft_client.cockpit_switch_writes
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
        assert _MISSION_START_IN_AIR_WRITE in aircraft_client.cockpit_switch_writes
        assert aircraft_client.cockpit_switch_writes == [
            _MISSION_START_WRITE,
            _MISSION_START_IN_AIR_WRITE,
        ], "TAKEOFF must not have fired on the air-start resolving poll"

        # Land, then take off for real.
        telemetry["altitude_agl_m"] = 5.0
        sim_t += 1.0
        telemetry["dcs_model_time_s"] = sim_t
        deadline = time.monotonic() + 5.0
        while not crew_console.on_ground and time.monotonic() < deadline:
            time.sleep(0.01)
        assert crew_console.on_ground is True, "the landing was never observed"

        telemetry["altitude_agl_m"] = 500.0
        sim_t += 1.0
        telemetry["dcs_model_time_s"] = sim_t
        deadline = time.monotonic() + 5.0
        while (
            6,
            3030,
            1.0,
        ) not in aircraft_client.cockpit_switch_writes and time.monotonic() < deadline:
            sim_t += EFFECTOR_SEQUENCE_STEP_DELAY_S + 0.1
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
        assert (6, 3030, 1.0) in aircraft_client.cockpit_switch_writes

        # A few more polls, to catch a second, spurious TAKEOFF run.
        for _ in range(5):
            sim_t += EFFECTOR_SEQUENCE_STEP_DELAY_S + 0.1
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    # The real takeoff file's four writes landed exactly once.
    for write in _TAKEOFF_WRITES:
        assert aircraft_client.cockpit_switch_writes.count(write) == 1, (
            aircraft_client.cockpit_switch_writes
        )


def test_brain_warms_at_once_on_an_air_start_and_again_on_takeoff(
    tmp_path: Path,
) -> None:
    """U8 (user, 2026-12-22): *"air start - warm model right away"*. A real
    ground->air transition afterwards asks once more (D7)."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 5.0
    sim_t = 50.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    aircraft_client.raw_args = _MISSION_START_RAW_ARGS
    runner = _settled_mission_start_runner(aircraft_client)
    brain = BrainLayerClient(base_url="http://127.0.0.1:9")
    warmed: list[float] = []
    brain.warm_up = lambda payload: warmed.append(time.monotonic())  # type: ignore[method-assign]
    crew_console = CrewConsole(
        store=runner.store, tasks=runner.tasks, brain_client=brain
    )
    effector_sequences, effector_registry = (
        _effector_config_with_mission_start_sequences()
    )
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None

        # Air start: warm-up asked at once.
        sim_t = 0.5
        telemetry["dcs_model_time_s"] = sim_t
        telemetry["altitude_agl_m"] = 500.0
        aircraft_client.mission_start_sequence = 2
        deadline = time.monotonic() + 5.0
        while (
            _MISSION_START_IN_AIR_WRITE not in aircraft_client.cockpit_switch_writes
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
        assert _MISSION_START_IN_AIR_WRITE in aircraft_client.cockpit_switch_writes
        for _ in range(5):
            time.sleep(0.02)
        deadline = time.monotonic() + 5.0
        while not warmed and time.monotonic() < deadline:
            time.sleep(0.01)
        assert len(warmed) == 1, "an air start asks for the warm-up at once"

        # Land, then take off for real.
        telemetry["altitude_agl_m"] = 5.0
        sim_t += 1.0
        telemetry["dcs_model_time_s"] = sim_t
        deadline = time.monotonic() + 5.0
        while not crew_console.on_ground and time.monotonic() < deadline:
            time.sleep(0.01)
        assert crew_console.on_ground is True
        assert len(warmed) == 1

        telemetry["altitude_agl_m"] = 500.0
        sim_t += 1.0
        telemetry["dcs_model_time_s"] = sim_t
        deadline = time.monotonic() + 5.0
        while len(warmed) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        for _ in range(5):
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert len(warmed) == 2


class TestBrainWarmUpGate:
    """Plan D7/U7: the warm-up waits for both a take-off and the mission
    interpreter being done, whichever comes second, and is asked once."""

    def _setup(
        self,
    ) -> tuple[ConsolePerceptionRunner, CrewConsole, list[dict[str, object]]]:
        aircraft_client = FakeConsoleAircraftClient(
            _console_telemetry_dict(), {"objects": []}
        )
        runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
        brain = BrainLayerClient(base_url="http://127.0.0.1:9")
        sent: list[dict[str, object]] = []
        brain.warm_up = sent.append  # type: ignore[method-assign]
        crew_console = CrewConsole(
            store=runner.store, tasks=runner.tasks, brain_client=brain
        )
        return runner, crew_console, sent

    def test_take_off_first_waits_for_the_mission_interpreter(self) -> None:
        runner, crew_console, sent = self._setup()
        runner.briefing_state = dataclasses.replace(
            runner.briefing_state, phase="running"
        )
        runner.brain_warm_pending = True
        _warm_brain_when_due(runner, crew_console)
        assert sent == []
        runner.briefing_state = dataclasses.replace(
            runner.briefing_state, phase="ready"
        )
        _warm_brain_when_due(runner, crew_console)
        _warm_brain_when_due(runner, crew_console)
        assert len(sent) == 1

    def test_mission_interpreter_first_warms_at_take_off(self) -> None:
        runner, crew_console, sent = self._setup()
        runner.briefing_state = dataclasses.replace(
            runner.briefing_state, phase="ready"
        )
        _warm_brain_when_due(runner, crew_console)
        assert sent == []
        runner.brain_warm_pending = True
        _warm_brain_when_due(runner, crew_console)
        assert len(sent) == 1

    def test_lookup_still_counts_as_busy(self) -> None:
        runner, crew_console, sent = self._setup()
        runner.briefing_state = dataclasses.replace(
            runner.briefing_state, phase="lookup"
        )
        runner.brain_warm_pending = True
        _warm_brain_when_due(runner, crew_console)
        assert sent == []

    def test_duplicate_take_offs_before_the_warm_up_ask_once(self) -> None:
        runner, crew_console, sent = self._setup()
        runner.briefing_state = dataclasses.replace(
            runner.briefing_state, phase="running"
        )
        runner.brain_warm_pending = True
        _warm_brain_when_due(runner, crew_console)
        runner.brain_warm_pending = True
        runner.briefing_state = dataclasses.replace(
            runner.briefing_state, phase="failed"
        )
        _warm_brain_when_due(runner, crew_console)
        _warm_brain_when_due(runner, crew_console)
        assert len(sent) == 1

    def test_payload_is_the_turns_tools_and_catalogue(self) -> None:
        runner, crew_console, sent = self._setup()
        runner.brain_warm_pending = True
        _warm_brain_when_due(runner, crew_console)
        assert sent == [crew_console.brain_warm_up_payload()]
        assert set(sent[0]) == {"tools", "commands"}


def test_body_layer_start_mid_mission_fires_neither_mission_start_trigger(
    tmp_path: Path,
) -> None:
    """Rule 4: a body-layer process start (or restart) against an
    *already-running* mission is not a DCS mission (re)start --
    `_check_for_new_mission`'s own first-poll rule (`runner.last_mission_
    start_sequence is None` on the very first poll) already refuses to
    treat a sequence already present at startup as a reset; this test
    pins that `MISSION_START`/`MISSION_START_IN_AIR` specifically never
    fire from it, through the real poll loop with both triggers' sequence
    files loaded. Grounded throughout -- the pre-existing "airborne first
    sample looks like a takeoff" behaviour is a different, unrelated
    mechanism this test does not need to also exercise."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 5.0
    telemetry["dcs_model_time_s"] = 300.0

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    aircraft_client.raw_args = _MISSION_START_RAW_ARGS
    # The collector already holds a mission-start event from before this
    # body-layer process connected (e.g. a prior process on the same
    # mission) -- a fresh process's own `last_mission_start_sequence` is
    # `None`, not pre-settled to 1, unlike every test above.
    aircraft_client.mission_start_sequence = 7
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    effector_sequences, effector_registry = (
        _effector_config_with_mission_start_sequences()
    )
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None
        assert runner.last_mission_start_sequence == 7

        for _ in range(10):
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == []
    assert runner.pending_mission_start_fire is False
    assert runner.pending_mission_start_in_air_check is False


def test_second_mission_restart_fires_both_triggers_again(tmp_path: Path) -> None:
    """Rule "every mission (re)start gets its own run": a second restart within
    the same process fires `MISSION_START`/`MISSION_START_IN_AIR` a second
    time, for the new mission -- no latch surviving from the first."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 5.0  # settle grounded
    sim_t = 50.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    aircraft_client.raw_args = _MISSION_START_RAW_ARGS
    runner = _settled_mission_start_runner(aircraft_client)
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    effector_sequences, effector_registry = (
        _effector_config_with_mission_start_sequences()
    )
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None

        # First restart: air start.
        sim_t = 0.5
        telemetry["dcs_model_time_s"] = sim_t
        telemetry["altitude_agl_m"] = 500.0
        aircraft_client.mission_start_sequence = 2
        deadline = time.monotonic() + 5.0
        while (
            _MISSION_START_IN_AIR_WRITE not in aircraft_client.cockpit_switch_writes
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
        assert aircraft_client.cockpit_switch_writes.count(_MISSION_START_WRITE) == 1
        assert (
            aircraft_client.cockpit_switch_writes.count(_MISSION_START_IN_AIR_WRITE)
            == 1
        )

        # A second restart -- a different `t_sim` again, still airborne.
        sim_t = 0.8
        telemetry["dcs_model_time_s"] = sim_t
        aircraft_client.mission_start_sequence = 3
        deadline = time.monotonic() + 5.0
        while (
            aircraft_client.cockpit_switch_writes.count(_MISSION_START_IN_AIR_WRITE) < 2
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes.count(_MISSION_START_WRITE) == 2
    assert aircraft_client.cockpit_switch_writes.count(_MISSION_START_IN_AIR_WRITE) == 2


def test_stale_telemetry_at_mission_restart_does_not_decide_airborne(
    tmp_path: Path,
) -> None:
    """The hazard rule 2 names explicitly: the collector keeps serving
    the *previous* mission's last cached (airborne) telemetry for a few
    polls after the restart is detected, before `Export.lua` resumes
    sending real samples from the new (ground-spawn) mission. The engine
    must not decide `MISSION_START_IN_AIR`, and must not fire `TAKEOFF`,
    from any of those stale polls -- only the first sample whose `t_sim`
    actually differs from the pre-reset baseline may be trusted. The
    "old mission" here is a real, if brief, flight (settle grounded, take
    off for real -- unambiguous via `_TAKEOFF_WRITES`, distinct from this
    section's own `observ`/`weapon_safety` writes) so the stale cached
    sample genuinely reads airborne, not merely contrived to."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 5.0  # settle grounded
    sim_t = 50.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    aircraft_client.raw_args = _MISSION_START_RAW_ARGS
    runner = _settled_mission_start_runner(aircraft_client)
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    effector_sequences, effector_registry = (
        _effector_config_with_mission_start_sequences()
    )
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None

        # A real takeoff, mid-process, before any mission restart --
        # establishes the "old mission's last known state" as a genuine
        # airborne sample, not a contrived one. Sim time is advanced by
        # `EFFECTOR_SEQUENCE_STEP_DELAY_S` each iteration (same technique
        # as the takeoff tests above) so all four rows actually complete
        # before the restart below -- otherwise the mission-reset that
        # follows would drop the run mid-sequence and `_TAKEOFF_WRITES`
        # would never land in full.
        sim_t += 1.0
        telemetry["altitude_agl_m"] = 500.0
        telemetry["dcs_model_time_s"] = sim_t
        deadline = time.monotonic() + 5.0
        while (
            6,
            3030,
            1.0,
        ) not in aircraft_client.cockpit_switch_writes and time.monotonic() < deadline:
            sim_t += EFFECTOR_SEQUENCE_STEP_DELAY_S + 0.1
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
        assert (6, 3030, 1.0) in aircraft_client.cockpit_switch_writes
        # The telemetry dict's `dcs_model_time_s` is still `sim_t` (its
        # last assignment above, inside the loop body that produced the
        # fourth write) -- that is this test's "old mission's last known
        # state", the baseline the staleness check below compares against.
        stale_t_sim = sim_t
        time.sleep(0.1)  # let a poll settle `last_t_sim` at exactly that value
        assert runner.last_t_sim == stale_t_sim

        # Restart is detected, but the telemetry object is left completely
        # unchanged for several polls -- the exact "stale cache" shape:
        # same `t_sim`, still airborne.
        aircraft_client.mission_start_sequence = 2
        deadline = time.monotonic() + 5.0
        while (
            runner.pending_mission_start_in_air_check is not True
            or runner.mission_start_fresh_sample_baseline_t_sim != stale_t_sim
        ) and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.pending_mission_start_in_air_check is True
        assert runner.mission_start_fresh_sample_baseline_t_sim == stale_t_sim

        writes_before_stale_wait = list(aircraft_client.cockpit_switch_writes)
        # Several more polls of the exact same stale sample -- neither
        # new trigger may fire, and the pending flags must still be armed.
        for _ in range(10):
            time.sleep(0.02)
        assert aircraft_client.cockpit_switch_writes == writes_before_stale_wait
        assert runner.pending_mission_start_fire is True
        assert runner.pending_mission_start_in_air_check is True

        # The real new-mission sample finally lands: a *different* t_sim
        # (smaller, as a fresh mission's model clock would be), grounded.
        telemetry["dcs_model_time_s"] = 0.5
        telemetry["altitude_agl_m"] = 5.0
        deadline = time.monotonic() + 5.0
        while (
            _MISSION_START_WRITE not in aircraft_client.cockpit_switch_writes
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
        assert _MISSION_START_WRITE in aircraft_client.cockpit_switch_writes

        for _ in range(5):
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    # MISSION_START fired once the real sample arrived; MISSION_START_
    # IN_AIR never did (the real sample is grounded); TAKEOFF fired only
    # once, from the real pre-restart flight -- never a second time from
    # the stale/resolving window.
    assert aircraft_client.cockpit_switch_writes == [
        *_TAKEOFF_WRITES,
        _MISSION_START_WRITE,
    ]
    assert runner.pending_mission_start_fire is False
    assert runner.pending_mission_start_in_air_check is False


def test_baseline_collision_resolves_via_bounded_fallback(tmp_path: Path) -> None:
    """The optional-refinement case `review-mission-start.md` names: the
    first genuinely fresh post-restart sample happens to carry the exact
    same `t_sim` as the pre-reset baseline, so the `!=` freshness check
    can never trip on its own -- here reproduced by simply never changing
    the telemetry dict's `dcs_model_time_s` across the restart at all, the
    simplest case of "the new sample's own `t_sim` coincides with the old
    one's". Without `MISSION_START_RESOLVE_FALLBACK_S`'s bounded fallback,
    this hangs forever: `pending_mission_start_fire`/`pending_mission_
    start_in_air_check` would stay `True`, and `TAKEOFF` would stay
    suppressed, for the rest of the mission. The test proves the fallback
    by jumping `mission_start_resolving_since_wall` back past the
    threshold instead of sleeping for real -- `MISSION_START_RESOLVE_
    FALLBACK_S` defaults to 30 s, and this test must stay fast."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 5.0  # settle grounded
    sim_t = 50.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    aircraft_client.raw_args = _MISSION_START_RAW_ARGS
    runner = _settled_mission_start_runner(aircraft_client)
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    effector_sequences, effector_registry = (
        _effector_config_with_mission_start_sequences()
    )
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None
        assert runner.last_t_sim == sim_t

        # The restart: `dcs_model_time_s` is left completely unchanged --
        # the baseline (the settled `sim_t` above) and every "fresh"
        # sample from here on carry the exact same `t_sim`, the collision
        # this fallback exists for.
        aircraft_client.mission_start_sequence = 2
        deadline = time.monotonic() + 5.0
        while (
            runner.pending_mission_start_in_air_check is not True
            or runner.mission_start_fresh_sample_baseline_t_sim != sim_t
        ) and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.pending_mission_start_in_air_check is True
        assert runner.mission_start_fresh_sample_baseline_t_sim == sim_t

        # Several polls of the exact same (colliding) `t_sim` -- the `!=`
        # check alone can never resolve this; confirm it stays pending.
        for _ in range(10):
            time.sleep(0.02)
        assert runner.pending_mission_start_fire is True
        assert runner.pending_mission_start_in_air_check is True
        assert aircraft_client.cockpit_switch_writes == []

        # Fast-forward the fallback clock past its threshold rather than
        # sleeping `MISSION_START_RESOLVE_FALLBACK_S` for real.
        runner.mission_start_resolving_since_wall = time.monotonic() - (
            MISSION_START_RESOLVE_FALLBACK_S + 1.0
        )
        # BL-18: the window resolves, but MISSION_START waits for this
        # mission's aircraft, which only a fresh sample can latch (the stale
        # one is the previous mission's) -- late, never on the wrong aircraft.
        deadline = time.monotonic() + 5.0
        while not runner.mission_start_awaiting and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.mission_start_awaiting is True
        assert _MISSION_START_WRITE not in aircraft_client.cockpit_switch_writes
        telemetry["dcs_model_time_s"] = telemetry["dcs_model_time_s"] + 0.5
        deadline = time.monotonic() + 5.0
        while (
            _MISSION_START_WRITE not in aircraft_client.cockpit_switch_writes
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
        assert _MISSION_START_WRITE in aircraft_client.cockpit_switch_writes
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    # The fallback resolved both pending triggers together, same poll --
    # grounded throughout, so `MISSION_START_IN_AIR` never fires.
    assert aircraft_client.cockpit_switch_writes == [_MISSION_START_WRITE]
    assert runner.pending_mission_start_fire is False
    assert runner.pending_mission_start_in_air_check is False
    assert runner.mission_start_resolving_since_wall is None


def test_no_fresh_sample_fallback_fires_mission_start_only_then_real_takeoff(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """`review-mission-start.md`'s fix re-review: the case the previous
    bounded-fallback test does *not* cover, because that test never
    changes `altitude_agl_m` across the restart, so a stale, airborne
    `on_ground` reading never gets the chance to misfire `MISSION_START_
    IN_AIR`. Here the stale sample left over from a real pre-restart
    flight is airborne -- the exact shape that would wrongly classify
    `MISSION_START_IN_AIR` from the *previous* mission's state if the
    fallback still fired it. It must not: only `MISSION_START` fires
    (a one-shot setup hook that does not depend on air state), a warning
    is logged explaining why the air/ground check was dropped, and the
    takeoff-suppression window still ends cleanly -- the stale sample
    left in place afterward must not itself look like a takeoff. A later
    *real* takeoff (once a fresh sample finally arrives and the aircraft
    genuinely leaves the ground) still fires exactly once."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 5.0  # settle grounded
    sim_t = 50.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    aircraft_client.raw_args = _MISSION_START_RAW_ARGS
    runner = _settled_mission_start_runner(aircraft_client)
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    effector_sequences, effector_registry = (
        _effector_config_with_mission_start_sequences()
    )
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    with caplog.at_level(logging.WARNING, logger=body_module.__name__):
        poll_thread.start()
        try:
            deadline = time.monotonic() + 5.0
            while runner.last_t_sim is None and time.monotonic() < deadline:
                time.sleep(0.01)
            assert runner.last_t_sim is not None

            # A real takeoff, mid-process, before any mission restart --
            # the "old mission's last known state" this test stales into
            # the restart is a genuine airborne sample, not a contrived
            # one. Same technique as `test_stale_telemetry_at_mission_
            # restart_does_not_decide_airborne`.
            sim_t += 1.0
            telemetry["altitude_agl_m"] = 500.0
            telemetry["dcs_model_time_s"] = sim_t
            deadline = time.monotonic() + 5.0
            while (
                (
                    6,
                    3030,
                    1.0,
                )
                not in aircraft_client.cockpit_switch_writes
                and time.monotonic() < deadline
            ):
                sim_t += EFFECTOR_SEQUENCE_STEP_DELAY_S + 0.1
                telemetry["dcs_model_time_s"] = sim_t
                time.sleep(0.02)
            assert (6, 3030, 1.0) in aircraft_client.cockpit_switch_writes
            stale_t_sim = sim_t
            time.sleep(0.1)  # let a poll settle `last_t_sim` at exactly that value
            assert runner.last_t_sim == stale_t_sim
            writes_before_restart = list(aircraft_client.cockpit_switch_writes)

            # Restart is detected, but -- the case this test exists for --
            # *no* fresh sample ever arrives: the telemetry object is left
            # completely unchanged (same `t_sim`, still airborne) for the
            # rest of this test. A paused mission or a long load screen
            # looks exactly like this from body-layer's side.
            aircraft_client.mission_start_sequence = 2
            deadline = time.monotonic() + 5.0
            while (
                runner.pending_mission_start_in_air_check is not True
                or runner.mission_start_fresh_sample_baseline_t_sim != stale_t_sim
            ) and time.monotonic() < deadline:
                time.sleep(0.01)
            assert runner.pending_mission_start_in_air_check is True
            assert runner.mission_start_fresh_sample_baseline_t_sim == stale_t_sim

            for _ in range(10):
                time.sleep(0.02)
            assert aircraft_client.cockpit_switch_writes == writes_before_restart
            assert runner.pending_mission_start_fire is True
            assert runner.pending_mission_start_in_air_check is True

            # Force the fallback without ever supplying a fresh sample.
            runner.mission_start_resolving_since_wall = time.monotonic() - (
                MISSION_START_RESOLVE_FALLBACK_S + 1.0
            )
            # BL-18: the window resolves, but MISSION_START waits for this
            # mission's aircraft, which only a fresh sample can latch (the stale
            # one is the previous mission's) -- late, never on the wrong aircraft.
            deadline = time.monotonic() + 5.0
            while not runner.mission_start_awaiting and time.monotonic() < deadline:
                time.sleep(0.01)
            assert runner.mission_start_awaiting is True
            assert _MISSION_START_WRITE not in aircraft_client.cockpit_switch_writes
            telemetry["dcs_model_time_s"] = telemetry["dcs_model_time_s"] + 0.5
            deadline = time.monotonic() + 5.0
            while (
                _MISSION_START_WRITE not in aircraft_client.cockpit_switch_writes
                and time.monotonic() < deadline
            ):
                time.sleep(0.01)
            assert _MISSION_START_WRITE in aircraft_client.cockpit_switch_writes

            for _ in range(5):
                time.sleep(0.02)
        finally:
            stop_event.set()
            poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    # `MISSION_START` fired; `MISSION_START_IN_AIR` never did, even though
    # the stale sample the fallback had in hand reads airborne -- this is
    # the behaviour this fix is for.
    assert aircraft_client.cockpit_switch_writes == [
        *writes_before_restart,
        _MISSION_START_WRITE,
    ]
    assert runner.pending_mission_start_fire is False
    assert runner.pending_mission_start_in_air_check is False
    assert runner.mission_start_resolving_since_wall is None
    # The dropped check is observable, not silent.
    assert any(
        "dropping the MISSION_START_IN_AIR check" in r.getMessage()
        for r in caplog.records
    )


def test_takeoff_suppression_ends_cleanly_after_no_fresh_sample_fallback(
    tmp_path: Path,
) -> None:
    """Companion to the test above, isolating its two remaining claims:
    the stale sample left in place right after the fallback resolves must
    not itself be read as a takeoff edge (same rule normal -- fresh-sample
    -- resolution already follows), and once a genuinely fresh sample
    finally lands and the aircraft really leaves the ground, `TAKEOFF`
    fires, exactly once."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 5.0  # settle grounded
    sim_t = 50.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    aircraft_client.raw_args = _MISSION_START_RAW_ARGS
    runner = _settled_mission_start_runner(aircraft_client)
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    effector_sequences, effector_registry = (
        _effector_config_with_mission_start_sequences()
    )
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None

        # Real pre-restart takeoff, exactly as above, to leave a stale
        # *airborne* sample behind for the restart to inherit.
        sim_t += 1.0
        telemetry["altitude_agl_m"] = 500.0
        telemetry["dcs_model_time_s"] = sim_t
        deadline = time.monotonic() + 5.0
        while (
            6,
            3030,
            1.0,
        ) not in aircraft_client.cockpit_switch_writes and time.monotonic() < deadline:
            sim_t += EFFECTOR_SEQUENCE_STEP_DELAY_S + 0.1
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
        assert (6, 3030, 1.0) in aircraft_client.cockpit_switch_writes
        stale_t_sim = sim_t
        time.sleep(0.1)
        assert runner.last_t_sim == stale_t_sim

        aircraft_client.mission_start_sequence = 2
        deadline = time.monotonic() + 5.0
        while (
            runner.pending_mission_start_in_air_check is not True
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
        assert runner.pending_mission_start_in_air_check is True

        runner.mission_start_resolving_since_wall = time.monotonic() - (
            MISSION_START_RESOLVE_FALLBACK_S + 1.0
        )
        # BL-18: the window resolves, but MISSION_START waits for this
        # mission's aircraft, which only a fresh sample can latch (the stale
        # one is the previous mission's) -- late, never on the wrong aircraft.
        deadline = time.monotonic() + 5.0
        while not runner.mission_start_awaiting and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.mission_start_awaiting is True
        assert _MISSION_START_WRITE not in aircraft_client.cockpit_switch_writes
        telemetry["dcs_model_time_s"] = telemetry["dcs_model_time_s"] + 0.5
        deadline = time.monotonic() + 5.0
        while (
            _MISSION_START_WRITE not in aircraft_client.cockpit_switch_writes
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
        assert _MISSION_START_WRITE in aircraft_client.cockpit_switch_writes

        # The stale, still-airborne sample stays in place for several more
        # polls -- no spurious second TAKEOFF run from the resolving poll
        # re-establishing `on_ground`'s own baseline.
        writes_right_after_fallback = list(aircraft_client.cockpit_switch_writes)
        for _ in range(10):
            time.sleep(0.02)
        assert aircraft_client.cockpit_switch_writes == writes_right_after_fallback

        # Now a genuinely fresh sample arrives: land, then take off for
        # real.
        telemetry["altitude_agl_m"] = 5.0
        sim_t += 1.0
        telemetry["dcs_model_time_s"] = sim_t
        deadline = time.monotonic() + 5.0
        while not crew_console.on_ground and time.monotonic() < deadline:
            time.sleep(0.01)
        assert crew_console.on_ground is True, "the landing was never observed"

        telemetry["altitude_agl_m"] = 500.0
        sim_t += 1.0
        telemetry["dcs_model_time_s"] = sim_t
        deadline = time.monotonic() + 5.0
        while (
            aircraft_client.cockpit_switch_writes.count((6, 3030, 1.0)) < 2
            and time.monotonic() < deadline
        ):
            sim_t += EFFECTOR_SEQUENCE_STEP_DELAY_S + 0.1
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
        assert aircraft_client.cockpit_switch_writes.count((6, 3030, 1.0)) == 2

        for _ in range(5):
            sim_t += EFFECTOR_SEQUENCE_STEP_DELAY_S + 0.1
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    # Each of the real takeoff file's four writes landed exactly twice:
    # once from the genuine pre-restart flight, once from the genuine
    # post-fallback takeoff -- never a spurious third from the fallback
    # resolution itself.
    for write in _TAKEOFF_WRITES:
        assert aircraft_client.cockpit_switch_writes.count(write) == 2, (
            aircraft_client.cockpit_switch_writes
        )


# --- _load_effector_config ---------------------------------------------------


def test_shipped_effector_config_loads_without_errors() -> None:
    """The one test that reads the real, shipped `config/rules/` --
    it checks only that the files load, not what they contain, so editing
    a sequence or adding an effector does not break it; a malformed row
    or a misspelt effector name does, since in flight that drops the
    whole sequence file."""
    _registry, had_errors, _polled = body_module._load_effector_config()

    assert had_errors is False


# The shipped content checks for `controls-to-petrovich`/`controls-to-player`
# live in `test_shipped_switch_rules.py` with the tables themselves.


def test_shipped_sau_channel_on_registry_entries_carry_blind_write() -> None:
    """The real shipped `effectors.toml`: H/K/T channel-on (the hand-back
    momentary presses) carry `blind_write = true`, like the channel-off
    presses. `p_spuu_power` (the adjustable-stops toggle) stays a plain
    toggle, not `blind_write`, since blind-writing a 2-position switch
    could land it the wrong way, a risk a momentary press does not
    carry."""
    registries, had_errors, _polled = body_module._load_effector_config()
    assert had_errors is False
    registry = registries["mi-24p"]

    assert registry["p_sau_h_channel_on"].blind_write is True
    assert registry["p_sau_k_channel_on"].blind_write is True
    assert registry["p_sau_t_channel_on"].blind_write is True
    assert registry["p_spuu_power"].blind_write is False
    # The take-side channel-off presses keep their own `blind_write`.
    assert registry["p_sau_h_channel_off"].blind_write is True
    assert registry["p_sau_k_channel_off"].blind_write is True
    assert registry["p_sau_t_channel_off"].blind_write is True
    assert registry["p_sau_b_channel_off"].blind_write is True
    # `p_sau_b_channel_on` is out of scope for both fixes (the altitude
    # channel is deliberately left off at hand-back -- see the sequence
    # content test above).
    assert registry["p_sau_b_channel_on"].blind_write is False


def test_load_effector_config_round_trips_the_fixture_files() -> None:
    registries, had_errors, _polled = body_module._load_effector_config(
        _FIXTURE_CONFIG_DIR
    )
    registry = registries["mi-24p"]

    assert had_errors is False
    assert set(registry) == {
        "missile_power",
        "cplr_distr",
        "sight_power",
        "scho_pwr_b1",
        "observ",
        "weapon_safety",
        "rwr_signal",
        "sight_grid_brightness",
        "intercom_1",
        "intercom_2",
    }


def test_load_effector_config_logs_the_unverified_effector(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`EffectorDef.unverified` (`cplr_distr`) is surfaced as one startup
    `INFO` line."""
    with caplog.at_level(logging.INFO, logger="body"):
        registries, _had_errors, _polled = body_module._load_effector_config(
            _FIXTURE_CONFIG_DIR
        )
        registry = registries["mi-24p"]

    assert registry["cplr_distr"].unverified is True
    assert any(
        "unverified" in record.message and "cplr_distr" in record.message
        for record in caplog.records
    )


def test_load_effector_config_aggregates_errors_from_both_loaders(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Registry and polled-arg errors both reach the startup banner."""
    fake_registry = {
        "observ": EffectorDef(
            name="observ",
            source_element="OBSERVE-PTR",
            device=7,
            cmd=3002,
            arg=886,
            values={"on": 1.0, "off": 0.0},
            shape="default_2_position_tumb",
        )
    }
    fake_registries_by_aircraft = {
        "mi-24p": (
            fake_registry,
            [RegistryError(scope="entry", name="bad_one", reason="boom-registry")],
        ),
    }
    monkeypatch.setattr(
        body_module,
        "load_registries_by_aircraft",
        lambda *_args: fake_registries_by_aircraft,
    )
    monkeypatch.setattr(
        body_module,
        "load_polled_config",
        lambda *_args, **_kwargs: (
            PolledSet(args=(), names={}),
            [RegistryError(scope="entry", name="bad_one", reason="boom-polled")],
            [],
        ),
    )

    registries, had_errors, _polled = body_module._load_effector_config()

    assert had_errors is True
    assert registries == {"mi-24p": fake_registry}
    captured = capsys.readouterr()
    assert "EFFECTOR CONFIG ERROR" in captured.err
    assert "boom-registry" in captured.err
    assert "boom-polled" in captured.err


def test_load_effector_config_with_no_aircraft_directory_is_not_an_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """BL-18: an aircraft without a config directory is a valid state (no
    effectors), so an empty `config/rules/` is not an error."""
    monkeypatch.setattr(body_module, "load_registries_by_aircraft", lambda *_args: {})

    registries, had_errors, polled = body_module._load_effector_config()

    assert had_errors is False
    assert registries == {}
    assert polled == {}
    assert "EFFECTOR CONFIG ERROR" not in capsys.readouterr().err


# --- config_error_pending / drain_config_error ------------------------------


def test_config_error_held_while_silenced_and_intercom_closed_then_speaks_once(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0
    sim_t = 100.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    crew_console = CrewConsole(
        store=runner.store, tasks=runner.tasks, config_error_pending=True
    )
    crew_console.output = io.StringIO()
    crew_console.silenced = True
    effector_sequences, effector_registry = _fixture_effector_config()
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None

        # Intercom still closed (no SPU-8 sample at all): must not speak.
        time.sleep(0.1)
        assert crew_console.config_error_pending is True
        assert CONFIG_ERROR_LINE not in crew_console.output.getvalue()

        # Unsilenced, but intercom still closed: must still not speak. This
        # isolates the intercom gate itself -- the phase above also has
        # `silenced=True`, so it cannot tell the intercom gate's own
        # contribution apart from the silenced gate's.
        crew_console.silenced = False
        time.sleep(0.1)
        assert crew_console.config_error_pending is True
        assert CONFIG_ERROR_LINE not in crew_console.output.getvalue()
        crew_console.silenced = True

        # Intercom opens, but still silenced: must still not speak.
        aircraft_client.spu8_state = {"gate_open": True}
        time.sleep(0.1)
        assert crew_console.config_error_pending is True
        assert CONFIG_ERROR_LINE not in crew_console.output.getvalue()

        # Unsilenced: now it speaks, exactly once.
        crew_console.silenced = False
        deadline = time.monotonic() + 5.0
        while crew_console.config_error_pending and time.monotonic() < deadline:
            time.sleep(0.01)
        assert crew_console.config_error_pending is False
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    spoken = crew_console.output.getvalue()
    assert spoken.count(CONFIG_ERROR_LINE) == 1, spoken


def test_no_spu8_poll_when_config_error_not_pending(tmp_path: Path) -> None:
    """`GET /spu8/state` must not be requested on every poll -- only while
    `config_error_pending` is actually set. The ordinary sortie (no bad
    sequence/registry file) never sets the flag, so this fake never sees
    the call at all."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0
    telemetry["dcs_model_time_s"] = 100.0

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    crew_console.output = io.StringIO()
    assert crew_console.config_error_pending is False
    effector_sequences, effector_registry = _fixture_effector_config()
    _bind_effector_tables(runner, crew_console, effector_sequences)

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": effector_registry},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None

        # Let several polls run.
        time.sleep(0.3)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    assert aircraft_client.spu8_state_requests == 0


def test_config_error_pending_survives_a_mission_restart() -> None:
    """Rule "a mission restart does not clear it" -- it describes this process's
    own startup state, not per-mission state (unit-level check; the
    generic preserve-set test in `test_mission_start_reset.py` also covers
    this field, this is the behaviour-specific companion)."""
    crew_console = CrewConsole(store=ContactStore(), config_error_pending=True)

    crew_console.reset_for_new_mission()

    assert crew_console.config_error_pending is True


def test_slew_trace_is_written_from_the_real_poll_loop(tmp_path: Path) -> None:
    """`--slew-trace` is wired through a real `_run_crew_text_poll_loop`
    run, not only exercised against `SightTraceWriter`/`sight_effector` in
    isolation (a module's unit tests passing does not mean the poll loop
    actually calls it). Drives OBSERV on, the Л5 gyro-alignment lamp (898)
    arriving via the fake's `raw_args`, and OBSERV off again -- then
    asserts on the rows actually written to disk, in order."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()

    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 500.0
    sim_t = 100.0
    telemetry["dcs_model_time_s"] = sim_t

    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    runner = ConsolePerceptionRunner(aircraft_client=aircraft_client)  # type: ignore[arg-type]
    # The guidance unit is already powered, so the startup takeoff table
    # can self-check and clear ahead of the OBSERV request in the FIFO.
    aircraft_client.raw_args = {
        "886": 0.0,
        "773": 1.0,
        "761": 1.0,
        "885": 1.0,
        "955": 1.0,
        "960": 1.0,
    }
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    effector_sequences, effector_registry = _fixture_effector_config()
    _bind_effector_tables(runner, crew_console, effector_sequences)
    slew_trace_path = tmp_path / "slew.jsonl"

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "slew_trace_path": slew_trace_path,
            "effector_registry": {"mi-24p": effector_registry},
            "polled_args": {"mi-24p": (886, 898, 960)},
        },
    )
    poll_thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while runner.last_t_sim is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner.last_t_sim is not None
        # At least one row before OBSERV is ever touched -- the "every
        # poll, unconditionally" contract (unlike the Lua-side per-frame
        # log, which is OBSERV-gated).
        deadline = time.monotonic() + 5.0
        while not slew_trace_path.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert slew_trace_path.exists(), "no row was ever written"

        deadline = time.monotonic() + 5.0
        while not crew_console.sight_ready and time.monotonic() < deadline:
            time.sleep(0.01)
        assert crew_console.sight_ready

        install_rules(crew_console)
        lines = crew_console.handle_command("observ_on", now_sim=sim_t)
        assert lines == []
        deadline = time.monotonic() + 5.0
        while (
            7,
            3002,
            1.0,
        ) not in aircraft_client.cockpit_switch_writes and time.monotonic() < deadline:
            time.sleep(0.01)
        assert (7, 3002, 1.0) in aircraft_client.cockpit_switch_writes

        # The Л5 gyro-alignment lamp (898) lights -- the simulated head
        # goes `caged` -> `free` the next poll. `args["886"]` carries the
        # just-written OBSERV-on forward, so the upcoming "observ off"
        # command's own self-check sees a real mismatch rather than
        # "unknown" again.
        aircraft_client.raw_args = {"886": 1.0, "898": 1.0}
        deadline = time.monotonic() + 5.0
        while runner.sight_head.mode != "free" and time.monotonic() < deadline:
            sim_t += 0.5
            telemetry["dcs_model_time_s"] = sim_t
            time.sleep(0.02)
        assert runner.sight_head.mode == "free"
        # One more poll so the head's `free` state this test just reached
        # actually lands in a written row (the write happens with that
        # poll's own state, not retroactively).
        sim_t += 0.5
        telemetry["dcs_model_time_s"] = sim_t
        time.sleep(0.1)

        lines = crew_console.handle_command("observ_off", now_sim=sim_t)
        assert lines == []
        deadline = time.monotonic() + 5.0
        while (
            7,
            3002,
            0.0,
        ) not in aircraft_client.cockpit_switch_writes and time.monotonic() < deadline:
            time.sleep(0.01)
        assert (7, 3002, 0.0) in aircraft_client.cockpit_switch_writes
        time.sleep(0.1)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)

    assert not poll_thread.is_alive()
    rows = [
        json.loads(line)
        for line in slew_trace_path.read_text(encoding="utf-8").splitlines()
    ]
    assert len(rows) >= 2, "expected at least the pre- and post-alignment rows"
    assert any(row["observ_commanded"] is True for row in rows)
    free_rows = [row for row in rows if row["head_mode"] == "free"]
    assert free_rows, rows
    assert free_rows[-1]["head_world_azimuth_deg"] is not None


# --- _render_pov_frame -------------------------------------------------------


def test_render_pov_frame_none_before_first_poll() -> None:
    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    assert _render_pov_frame(runner, []) is None


def test_render_pov_frame_unaided_optic_uses_gaze_boresight() -> None:
    from perception.gaze import FULL_GAZE

    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 0.0
    runner.last_ownship_state = OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0
    )
    runner.scan_plan = ScanPlan(
        commanded_sector=None, command_t_sim=None, fixed_look=FULL_GAZE
    )

    frame = _render_pov_frame(runner, [])

    assert frame is not None
    assert "optic=unaided" in frame
    assert "boresight az=+0" in frame


def test_render_pov_frame_binocular_optic_uses_fixed_look_boresight() -> None:
    from perception.optics import BINOCULAR_OPTIC

    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 0.0
    runner.last_ownship_state = OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0
    )
    runner.optic = BINOCULAR_OPTIC
    runner.scan_plan = ScanPlan.fixed_look_at(azimuth_deg=12.0, elevation_deg=-7.0)

    frame = _render_pov_frame(runner, [])

    assert frame is not None
    assert "optic=binocular" in frame
    assert "boresight az=+12" in frame
    assert "el=-7" in frame


def test_render_pov_frame_sight_tier_uses_sight_head_world_direction() -> None:
    """The sight optics read the simulated head's own world-frame
    direction, converted to heading-relative azimuth -- never the gaze/
    `OpticState` fields the other two optics use."""
    from belief.sight_head import SightHead
    from perception.optics import SIGHT_WIDE_OPTIC

    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 0.0
    runner.last_ownship_state = OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=90.0
    )
    runner.optic = SIGHT_WIDE_OPTIC
    runner.sight_head = SightHead(
        mode="free", world_az_true_deg=100.0, world_el_deg=-5.0
    )

    frame = _render_pov_frame(runner, [])

    assert frame is not None
    assert "optic=sight_wide" in frame
    # world_az_true_deg=100, heading=90 -> heading-relative azimuth +10.
    assert "boresight az=+10" in frame
    assert "el=-5" in frame


def test_render_pov_frame_respects_max_lines() -> None:
    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 0.0
    runner.last_ownship_state = OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0
    )

    frame = _render_pov_frame(runner, [], max_lines=5)

    assert frame is not None
    assert len(frame.splitlines()) <= 5


# --- _resolve_active_gaze / --eyesight-view and --pov-view agreement (the
# two debug views must agree on where Petrovich is looking) -----------------


def test_resolve_active_gaze_binocular_fixed_look_uses_actual_aim_not_stale_scan_plan() -> (
    None
):
    """Reproduces the production wiring: `_apply_active_gaze` resolves a
    glass phase's fixed look onto the naked-eye source's own `scan_plan`
    and onto `OpticState.actual_aim_*`, but never back onto `runner.
    scan_plan` -- which is why `runner.scan_plan` here is left holding an
    unrelated, stale commanded sector while the fixed look is in force,
    exactly as it is after a real poll. The resolved gaze must come from
    `actual_aim_*`, not from the stale sector."""
    from belief.optic_policy import OpticState
    from perception.optics import BINOCULAR_OPTIC

    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 0.0
    runner.last_ownship_state = OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0
    )
    runner.optic = BINOCULAR_OPTIC
    runner.optic_state = OpticState(
        actual_aim_azimuth_deg=12.0, actual_aim_elevation_deg=-7.0
    )
    # The stale, pre-override commanded sector -- unrelated to the fixed
    # look above, the same way `self.scan_plan` is never touched by
    # `_apply_active_gaze` in production.
    runner.scan_plan = ScanPlan(commanded_sector="right", command_t_sim=0.0)

    gaze = _resolve_active_gaze(runner)

    assert gaze.center_azimuth_deg == 12.0
    assert gaze.center_elevation_deg == -7.0
    assert gaze.half_width_deg == BINOCULAR_OPTIC.fov_half_angle_deg
    assert gaze.label == "binocular"


def test_resolve_active_gaze_sight_tier_uses_sight_head_not_scan_plan() -> None:
    """Same reproduction for the 9K113 -- `runner.scan_plan` is left at
    whatever sector was last commanded before the sight took over; the
    resolved gaze must come from the simulated `SightHead`'s own
    world-true direction instead, converted to heading-relative
    azimuth."""
    from belief.sight_head import SightHead
    from perception.optics import SIGHT_WIDE_OPTIC

    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 0.0
    runner.last_ownship_state = OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=90.0
    )
    runner.optic = SIGHT_WIDE_OPTIC
    runner.sight_head = SightHead(
        mode="free", world_az_true_deg=100.0, world_el_deg=-5.0
    )
    runner.scan_plan = ScanPlan(commanded_sector="right", command_t_sim=0.0)

    gaze = _resolve_active_gaze(runner)

    # world_az_true_deg=100, heading=90 -> heading-relative azimuth +10.
    assert gaze.center_azimuth_deg == 10.0
    assert gaze.center_elevation_deg == -5.0
    assert gaze.label == "sight_wide"


def test_resolve_active_gaze_free_scan_still_reads_scan_plan() -> None:
    """No override in force (`OpticState.actual_aim_*` both `None`,
    `UNAIDED_OPTIC`) -- the commanded scan plan is the right answer."""
    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 0.0
    runner.last_ownship_state = OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0
    )
    runner.scan_plan = ScanPlan(commanded_sector="right", command_t_sim=0.0)

    gaze = _resolve_active_gaze(runner)

    assert gaze == gaze_at(0.0, runner.scan_plan)


def test_render_eyesight_frame_sight_tier_shows_sight_head_direction_not_scan_plan_label() -> (
    None
):
    """`--eyesight-view` while on the 9K113 must show the sight's real aim
    and label, not a stale naked-eye o'clock scan label left over from
    before the sight took over
    (`docs/acceptance/2026-10-26-sortie-feedback.md`'s screenshot --
    `gaze: 3_oclock centre=+90` while the POV view already read `az=+6`
    off the sight)."""
    from belief.sight_head import SightHead
    from perception.optics import SIGHT_WIDE_OPTIC

    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 0.0
    runner.last_ownship_state = OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=90.0
    )
    runner.optic = SIGHT_WIDE_OPTIC
    runner.sight_head = SightHead(
        mode="free", world_az_true_deg=100.0, world_el_deg=-5.0
    )
    # The stale commanded sector left in force before the sight took
    # over -- must not appear anywhere in the rendered frame.
    runner.scan_plan = ScanPlan(commanded_sector="right", command_t_sim=0.0)

    frame = _render_eyesight_frame(runner, [], radius_m=5000.0)

    assert frame is not None
    assert "gaze: sight_wide" in frame
    assert "centre=+10" in frame
    assert "3_oclock" not in frame
    assert "optic=sight_wide" in frame


def test_render_eyesight_frame_binocular_fixed_look_uses_actual_aim_not_stale_scan_plan() -> (
    None
):
    """Mirrors the sight-tier case above for a binocular glass phase."""
    from belief.optic_policy import OpticState
    from perception.optics import BINOCULAR_OPTIC

    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 0.0
    runner.last_ownship_state = OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0
    )
    runner.optic = BINOCULAR_OPTIC
    runner.optic_state = OpticState(
        actual_aim_azimuth_deg=12.0, actual_aim_elevation_deg=-7.0
    )
    runner.scan_plan = ScanPlan(commanded_sector="right", command_t_sim=0.0)

    frame = _render_eyesight_frame(runner, [], radius_m=5000.0)

    assert frame is not None
    assert "centre=+12" in frame
    assert "optic=binocular" in frame


def test_eyesight_and_pov_frames_agree_on_the_sight_boresight() -> None:
    """The two views must never disagree on where Petrovich is looking --
    same runner state, same resolved azimuth/elevation in both frames'
    headers."""
    from belief.sight_head import SightHead
    from perception.optics import SIGHT_WIDE_OPTIC

    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 0.0
    runner.last_ownship_state = OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=90.0
    )
    runner.optic = SIGHT_WIDE_OPTIC
    runner.sight_head = SightHead(
        mode="free", world_az_true_deg=100.0, world_el_deg=-5.0
    )
    runner.scan_plan = ScanPlan(commanded_sector="right", command_t_sim=0.0)

    eyesight_frame = _render_eyesight_frame(runner, [], radius_m=5000.0)
    pov_frame = _render_pov_frame(runner, [])

    assert eyesight_frame is not None
    assert pov_frame is not None
    assert "centre=+10" in eyesight_frame
    assert "boresight az=+10" in pov_frame
    assert "el=-5" in pov_frame


def test_speech_log_sink_sight_tier_uses_sight_head_not_stale_scan_plan() -> None:
    """Mirrors `test_render_eyesight_frame_sight_tier_shows_sight_head_
    direction_not_scan_plan_label` for `_speech_log_sink` -- the belief-
    truth log's own `gaze_label`/`gaze_center_deg` must come from the
    same `_resolve_active_gaze` the two debug views read, not from
    `gaze_at(now_sim, runner.scan_plan)`'s stale commanded sector (user:
    "I need to know where he is looking")."""
    from belief.sight_head import SightHead
    from perception.optics import SIGHT_WIDE_OPTIC

    writer = _RecordingSpeechWriter()
    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 0.0
    runner.last_ownship_state = OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=90.0
    )
    runner.optic = SIGHT_WIDE_OPTIC
    runner.sight_head = SightHead(
        mode="free", world_az_true_deg=100.0, world_el_deg=-5.0
    )
    # The stale commanded sector left in force before the sight took over --
    # must not leak into the log row.
    runner.scan_plan = ScanPlan(commanded_sector="right", command_t_sim=0.0)
    sink = _speech_log_sink(writer, runner)  # type: ignore[arg-type]

    sink("Target, armour, straight ahead.", False, None, None, None, None, None)

    assert len(writer.calls) == 1
    call = writer.calls[0]
    assert call["gaze_label"] == "sight_wide"
    assert call["gaze_center_deg"] == 10.0


def test_speech_log_sink_binocular_fixed_look_uses_actual_aim_not_stale_scan_plan() -> (
    None
):
    """Mirrors `test_render_eyesight_frame_binocular_fixed_look_uses_
    actual_aim_not_stale_scan_plan` for `_speech_log_sink`."""
    from belief.optic_policy import OpticState
    from perception.optics import BINOCULAR_OPTIC

    writer = _RecordingSpeechWriter()
    runner = ConsolePerceptionRunner(aircraft_client=None)  # type: ignore[arg-type]
    runner.last_t_sim = 0.0
    runner.last_ownship_state = OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0
    )
    runner.optic = BINOCULAR_OPTIC
    runner.optic_state = OpticState(
        actual_aim_azimuth_deg=12.0, actual_aim_elevation_deg=-7.0
    )
    runner.scan_plan = ScanPlan(commanded_sector="right", command_t_sim=0.0)
    sink = _speech_log_sink(writer, runner)  # type: ignore[arg-type]

    sink("Scanning right.", False, None, None, None, None, None)

    assert len(writer.calls) == 1
    call = writer.calls[0]
    assert call["gaze_label"] == "binocular"
    assert call["gaze_center_deg"] == 12.0


# --- `_look_target_position`/`_look_targets`: sight-pointing altitude -------


def _contact_with_one_tier_1_look(
    *,
    look_ownship_alt_m: float,
    up_m: float,
    bearing_deg: float = 90.0,
    range_m: float = 2000.0,
) -> tuple[ContactStore, str]:
    """One contact, founded by a single tier-1 (sight/naked-eye) look that
    carries a `relative_direction` -- the one case `remembered_target_alt_m`
    can reconstruct a real target altitude from. The look's own ownship sits
    at `(0, 0, look_ownship_alt_m)`, heading true north, so `up_m` is also
    the vertical component in the look's body frame (heading 0)."""
    store = ContactStore()
    store.ingest(
        [
            Observation(
                id="OBS_1",
                contact_id=None,
                t_sim=0.0,
                t_wall=0.0,
                source=SOURCE_PETROVICH_DETECTION_ASSOCIATED,
                classification_raw="BMP-2",
                bearing_deg=bearing_deg,
                range_m=range_m,
                ownship_at_observation=OwnshipState(
                    t_sim=0.0,
                    x=0.0,
                    z=0.0,
                    alt_m=look_ownship_alt_m,
                    heading_true_deg=0.0,
                ),
                derived_world_position=DerivedWorldPosition(
                    x=range_m, z=0.0, confidence=0.9, method="bearing_range_terrain"
                ),
                provenance="test_fixture",
                classification_level=2,
                relative_direction=RelativeDirection(
                    forward_m=0.0, right_m=range_m, up_m=up_m
                ),
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    return store, store.contacts[-1].id


def test_look_target_position_uses_remembered_altitude_not_ownship_altitude_at_look() -> (
    None
):
    """A contact seen once while the aircraft was at 1500 m, never
    re-observed, must not be aimed at as if it sat at 1500 m once the
    aircraft has since descended to 1200 m -- `Contact.last_alt_m` is
    exactly that stale, flat-projection number
    (`contact.last_position.alt_m`), while the real target (200 m below the
    look-time ownship, i.e. MSL 1300 m) stays where it was.
    `_look_target_position` must resolve to the remembered MSL altitude
    (1300 m), not the flat one (1500 m)."""
    store, contact_id = _contact_with_one_tier_1_look(
        look_ownship_alt_m=1500.0, up_m=-200.0
    )
    contact = store.contact(contact_id)
    assert contact is not None

    # The pre-existing flat-projection value this bug reads today.
    assert contact.last_position.alt_m == pytest.approx(1500.0)

    corrected = body_module._look_target_position(contact)
    assert corrected.alt_m == pytest.approx(1300.0)
    assert corrected.x == contact.last_position.x
    assert corrected.z == contact.last_position.z


def test_look_target_position_falls_back_to_last_position_without_a_tier_1_look() -> (
    None
):
    """No `relative_direction` was ever recorded (e.g. the contact came
    only from the scope/hybrid channel) -- `remembered_target_alt_m` has
    nothing to reconstruct from, so `_look_target_position` must return
    `contact.last_position` exactly as before: no worse than today, never
    a fabricated altitude."""
    store = ContactStore()
    store.ingest(
        [
            Observation(
                id="OBS_1",
                contact_id=None,
                t_sim=0.0,
                t_wall=0.0,
                source=SOURCE_PETROVICH_DETECTION_ASSOCIATED,
                classification_raw="BMP-2",
                bearing_deg=90.0,
                range_m=2000.0,
                ownship_at_observation=OwnshipState(
                    t_sim=0.0, x=0.0, z=0.0, alt_m=1500.0, heading_true_deg=0.0
                ),
                derived_world_position=DerivedWorldPosition(
                    x=2000.0, z=0.0, confidence=0.9, method="bearing_range_terrain"
                ),
                provenance="test_fixture",
                classification_level=2,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    contact = store.contacts[-1]

    corrected = body_module._look_target_position(contact)
    assert corrected == contact.last_position


def test_look_targets_elevation_does_not_run_away_after_the_aircraft_descends() -> None:
    """Integration-level regression for the ATGM-run sight-tracking bug:
    once the aircraft has descended well past the altitude it was at
    during a contact's one and only look, `_look_targets`' elevation for
    that contact must track the remembered real altitude, not balloon
    toward the flat-projection one -- `body_relative_direction` against the
    corrected altitude is the honest answer; against the stale flat one it
    is not."""
    store, contact_id = _contact_with_one_tier_1_look(
        look_ownship_alt_m=1500.0, up_m=-200.0
    )
    contact = store.contact(contact_id)
    assert contact is not None
    believed_x, believed_z = contact.last_position.x, contact.last_position.z
    later_ownship = OwnshipState(
        t_sim=60.0, x=0.0, z=0.0, alt_m=1200.0, heading_true_deg=0.0
    )

    targets = body_module._look_targets(store, later_ownship)
    (target,) = [t for t in targets if t.contact_id == contact_id]

    observer = GeoPosition(x=0.0, z=0.0, alt_m=1200.0)
    correct = body_relative_direction(
        observer,
        GeoPosition(x=believed_x, z=believed_z, alt_m=1300.0),
        heading_true_deg=0.0,
        pitch_deg=0.0,
        bank_deg=0.0,
    )
    stale = body_relative_direction(
        observer,
        GeoPosition(x=believed_x, z=believed_z, alt_m=1500.0),
        heading_true_deg=0.0,
        pitch_deg=0.0,
        bank_deg=0.0,
    )

    assert target.elevation_deg == pytest.approx(correct.elevation_deg)
    assert target.elevation_deg != pytest.approx(stale.elevation_deg)


class TestSightLockSeen:
    """`body._sight_lock_seen` -- the one boolean `run_once`'s
    `sight_lock_seen` keyword to `decide_optic` and the poll loop's own
    "Tracking." edge detector both read, so the two can never disagree
    about what "seen" means."""

    def test_false_when_no_atgm_run_is_engaged(self) -> None:
        from belief.sight_head import SightHead

        head = SightHead(aim_source="seen", seen_contact_id="CONTACT_1")
        assert body_module._sight_lock_seen(head, None) is False

    def test_false_when_the_sight_sees_a_different_contact(self) -> None:
        from belief.sight_head import SightHead

        head = SightHead(aim_source="seen", seen_contact_id="CONTACT_OTHER")
        state = AtgmRunState(contact_id="CONTACT_1")
        assert body_module._sight_lock_seen(head, state) is False

    def test_false_when_the_aim_source_is_held_or_belief(self) -> None:
        from belief.sight_head import SightHead

        state = AtgmRunState(contact_id="CONTACT_1")
        held = SightHead(aim_source="held", seen_contact_id="CONTACT_1")
        belief = SightHead(aim_source="belief", seen_contact_id=None)
        assert body_module._sight_lock_seen(held, state) is False
        assert body_module._sight_lock_seen(belief, state) is False

    def test_true_when_the_sight_sees_the_locked_contact(self) -> None:
        from belief.sight_head import SightHead

        head = SightHead(aim_source="seen", seen_contact_id="CONTACT_1")
        state = AtgmRunState(contact_id="CONTACT_1")
        assert body_module._sight_lock_seen(head, state) is True


class TestResolveExpectedAreaChecks:
    """`body._resolve_expected_area_checks`'s own probe push/clear and
    pilot-command pause, driven against a hand-opened `ExpectedAreaCheck`
    rather than the full trigger/`ingest` path (`test_contacts.py`'s own
    scope)."""

    def _runner_with_open_check(
        self,
    ) -> tuple[ConsolePerceptionRunner, OwnshipState, str, str]:
        from belief.expected_area import ExpectedAreaCheck

        store = ContactStore()
        a_id = _contact_at_bearing_range(store, bearing_deg=0.0, range_m=3000.0)
        a_snapshot = store.contact(a_id)
        assert a_snapshot is not None
        b_id = _contact_at_bearing_range(store, bearing_deg=0.0, range_m=3100.0)
        store.open_check(
            ExpectedAreaCheck(
                b_id=b_id,
                a_id=a_id,
                kind="fold",
                opened_sim=0.0,
                a_snapshot=a_snapshot,
            )
        )
        aircraft_client = FakeAircraftClient(_telemetry_dict())
        runner = ConsolePerceptionRunner(aircraft_client=aircraft_client, store=store)
        ownship = OwnshipState(
            t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0
        )
        return runner, ownship, a_id, b_id

    def test_pushes_probe_points_while_a_check_is_open(self) -> None:
        runner, ownship, _a_id, _b_id = self._runner_with_open_check()
        body_module._resolve_expected_area_checks(runner, ownship)

        client = runner.aircraft_client
        assert isinstance(client, FakeAircraftClient)
        assert len(client.probe_points_pushes) == 1
        seq, points = client.probe_points_pushes[0]
        assert seq == 1
        assert len(points) == 3  # centre + the two along-line +-2 sigma points

    def test_clears_probe_points_once_the_check_closes(self) -> None:
        runner, ownship, _a_id, b_id = self._runner_with_open_check()
        body_module._resolve_expected_area_checks(runner, ownship)
        runner.store.close_check(b_id)

        body_module._resolve_expected_area_checks(runner, ownship)

        client = runner.aircraft_client
        assert isinstance(client, FakeAircraftClient)
        assert len(client.probe_points_pushes) == 2
        seq, points = client.probe_points_pushes[1]
        assert seq == 2
        assert points == []

    def test_an_engaged_attack_run_resolves_every_open_check_as_cannot_look(
        self,
    ) -> None:
        """Rule "every open check resolves 'cannot look' at once" while an ATGM
        run or attack-run grant stands -- the diverged-state case: evidence
        never assembled (no world model, no probe answer), yet the pilot
        command alone is enough to close the hold rather than leave it
        `still_open` forever."""
        runner, ownship, _a_id, b_id = self._runner_with_open_check()
        runner.attack_run_state = AttackRunState()

        body_module._resolve_expected_area_checks(runner, ownship)

        assert runner.store.check_for(b_id) is None
        assert not runner.store.callout_held(b_id)

    def test_expected_area_log_sink_receives_an_open_row(self) -> None:
        """`runner.expected_area_log_sink`, read fresh each poll (same
        plain-field shape as `group_trace_sink`), gets one `"open"` row per
        poll a check stays open."""
        runner, ownship, a_id, b_id = self._runner_with_open_check()
        rows: list[dict[str, object]] = []
        runner.expected_area_log_sink = rows.append

        body_module._resolve_expected_area_checks(runner, ownship)

        opens = [r for r in rows if r.get("event") == "open"]
        assert len(opens) == 1
        assert opens[0]["b_id"] == b_id
        assert opens[0]["a_id"] == a_id
        assert opens[0]["kind"] == "fold"

    def test_expected_area_log_sink_receives_a_verdict_row_with_cause(self) -> None:
        """The paused-resolution path (previous test) also reaches a
        verdict this same poll -- the sink's `"verdict"` row carries
        `cannot_look_cause`, not just the bare verdict string."""
        runner, ownship, _a_id, b_id = self._runner_with_open_check()
        runner.attack_run_state = AttackRunState()
        rows: list[dict[str, object]] = []
        runner.expected_area_log_sink = rows.append

        body_module._resolve_expected_area_checks(runner, ownship)

        verdicts = [r for r in rows if r.get("event") == "verdict"]
        assert len(verdicts) == 1
        assert verdicts[0]["b_id"] == b_id
        assert verdicts[0]["verdict"] == "cannot_look"
        assert verdicts[0]["paused"] is True
        assert verdicts[0]["cannot_look_cause"] is not None

    def test_no_sink_is_a_true_no_op(self) -> None:
        """`expected_area_log_sink`'s own default (`None`) must not be
        exercised -- the existing Pass 2 tests above already run with it
        unset; this just states that explicitly as its own case."""
        runner, ownship, _a_id, _b_id = self._runner_with_open_check()
        assert runner.expected_area_log_sink is None

        body_module._resolve_expected_area_checks(runner, ownship)  # does not raise


# -- Seat-change triggers (user: "Add effector sequence triggers for when
# Player changes to pilot seat / copilot seat") -- through the real poll
# loop. Synthetic one-row sequences, same two switches as the mission-start
# section above: `SEAT_COPILOT` writes `observ`, `SEAT_PILOT` writes
# `weapon_safety`.
#
# Each fixture file's own `petrovich_role` matches the role Petrovich
# actually has when its trigger fires: `SEAT_PILOT` (player moves into the
# rear/pilot seat) means Petrovich becomes copilot, so that file is role
# `"copilot"` (matching every real shipped `seat-pilot.md`);
# `SEAT_COPILOT` (player moves to the front seat) means Petrovich becomes
# pilot, so that file is role `"pilot"` -- unlike every real shipped file
# (no `seat-copilot.md` exists yet), but this fixture's whole point is
# proving the trigger-dispatch mechanism works for *some* role, not
# standing in for production content. --------------------------------------


def _effector_config_with_seat_sequences() -> tuple[
    dict[tuple[str, str, str], EffectorTable], dict[str, EffectorDef]
]:
    sequences, registry = _fixture_effector_config()
    merged = dict(sequences)
    for trigger, role, effector, value, arg in (
        (EffectorTrigger.SEAT_COPILOT, "pilot", "observ", "on", 886),
        (EffectorTrigger.SEAT_PILOT, PETROVICH_ROLE, "weapon_safety", "armed", 673),
    ):
        merged[(AIRCRAFT, role, trigger.value)] = EffectorTable(
            rows=(SwitchRow(effector=effector, value=value),),
            read_args=frozenset({arg}),
            step_delay_s=None,
            label=f"fake-{trigger.value}.lua",
        )
    return merged, registry


_SEAT_COPILOT_WRITE = (7, 3002, 1.0)  # observ on
_SEAT_PILOT_WRITE = (6, 3020, 1.0)  # weapon_safety armed


def _seat_sample(seat: str | None) -> dict[str, Any]:
    return {
        "t": 1.0,
        "received_wall_clock_s": 1.0,
        "apw_parked_active": False,
        "apw_seat": seat,
    }


def _wait_for(predicate: Callable[[], bool], timeout_s: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while not predicate() and time.monotonic() < deadline:
        time.sleep(0.01)
    return predicate()


def _start_seat_poll_loop(
    tmp_path: Path,
    aircraft_type: str = "Mi-24P",
) -> tuple[
    FakeConsoleAircraftClient,
    ConsolePerceptionRunner,
    threading.Event,
    threading.Thread,
]:
    aircraft_client, runner, _console, stop_event, poll_thread = (
        _start_effector_poll_loop(
            tmp_path, _effector_config_with_seat_sequences(), aircraft_type
        )
    )
    return aircraft_client, runner, stop_event, poll_thread


def _start_effector_poll_loop(
    tmp_path: Path,
    effector_config: tuple[
        dict[tuple[str, str, str], EffectorTable], dict[str, EffectorDef]
    ],
    aircraft_type: str = "Mi-24P",
    *,
    setup_rules: Callable[
        [ConsolePerceptionRunner, CrewConsole], body_module.RuleRuntime
    ]
    | None = None,
) -> tuple[
    FakeConsoleAircraftClient,
    ConsolePerceptionRunner,
    CrewConsole,
    threading.Event,
    threading.Thread,
]:
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()
    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 5.0  # grounded: no takeoff edge
    telemetry["dcs_model_time_s"] = 50.0
    telemetry["aircraft_type"] = aircraft_type
    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    aircraft_client.raw_args = _MISSION_START_RAW_ARGS
    aircraft_client.ai_pilot_wheel_state = _seat_sample("pilot")
    runner = _settled_mission_start_runner(aircraft_client)
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    sequences, registry = effector_config
    _bind_effector_tables(runner, crew_console, sequences)
    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "rule_runtime": setup_rules(runner, crew_console) if setup_rules else None,
            "effector_registry": {"mi-24p": registry},
        },
    )
    poll_thread.start()
    # The latch (and, with the AI-pilot wheel, the starting seat) settles
    # before the caller acts; on failure the thread is stopped, not leaked.
    settled = _wait_for(
        lambda: (
            runner.last_t_sim is not None
            and runner.aircraft_config is not None
            and (
                runner.parked_flight_state.player_seat == "pilot"
                or not runner.aircraft_config.has("ai_pilot_wheel")
            )
        )
    )
    if not settled:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert settled
    return aircraft_client, runner, crew_console, stop_event, poll_thread


def test_seat_changes_fire_seat_copilot_then_seat_pilot(tmp_path: Path) -> None:
    """Starting in the pilot seat fires nothing; moving to the copilot
    seat fires `SEAT_COPILOT`; moving back fires `SEAT_PILOT`."""
    aircraft_client, _runner, stop_event, poll_thread = _start_seat_poll_loop(tmp_path)
    try:
        time.sleep(0.05)
        assert aircraft_client.cockpit_switch_writes == [], (
            "the starting seat is not a seat change"
        )
        aircraft_client.ai_pilot_wheel_state = _seat_sample("operator")
        assert _wait_for(
            lambda: _SEAT_COPILOT_WRITE in aircraft_client.cockpit_switch_writes
        )
        aircraft_client.ai_pilot_wheel_state = _seat_sample("pilot")
        assert _wait_for(
            lambda: _SEAT_PILOT_WRITE in aircraft_client.cockpit_switch_writes
        )
        time.sleep(0.05)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == [
        _SEAT_COPILOT_WRITE,
        _SEAT_PILOT_WRITE,
    ]


def test_another_aircraft_runs_none_of_the_mi_24p_sequences(tmp_path: Path) -> None:
    """BL-18: the Mi-24P's sequences and registry are its own, and the seat
    is read only through the AI-pilot wheel: on another aircraft the same
    seat change is not read and writes nothing."""
    aircraft_client, runner, stop_event, poll_thread = _start_seat_poll_loop(
        tmp_path, aircraft_type="UH-1H"
    )
    try:
        aircraft_client.ai_pilot_wheel_state = _seat_sample("operator")
        time.sleep(0.2)
        # No AI-pilot wheel, so no seat reading either (Stage 3c).
        assert runner.parked_flight_state.player_seat is None
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert runner.aircraft_config is not None
    assert runner.aircraft_config.type_name == "UH-1H"
    assert aircraft_client.cockpit_switch_writes == []


def test_a_seat_read_across_a_mission_restart_fires_nothing(tmp_path: Path) -> None:
    """A mission (re)start resets the seat belief, and while it resolves the
    feed may still carry the old mission's seat (`"operator"`) before the
    new one's (`"pilot"`) -- that is where the new mission starts, not a
    seat change, so neither seat trigger fires."""
    aircraft_client, runner, stop_event, poll_thread = _start_seat_poll_loop(tmp_path)
    try:
        aircraft_client.ai_pilot_wheel_state = _seat_sample("operator")
        assert _wait_for(
            lambda: _SEAT_COPILOT_WRITE in aircraft_client.cockpit_switch_writes
        )
        writes_before = list(aircraft_client.cockpit_switch_writes)
        # Restart: the feed still holds the old mission's "operator", the
        # model clock has not moved yet (stale sample).
        aircraft_client.mission_start_sequence = 2
        assert _wait_for(lambda: runner.last_mission_start_sequence == 2)
        aircraft_client.ai_pilot_wheel_state = _seat_sample("pilot")
        # Now the fresh mission's first sample arrives.
        aircraft_client._telemetry["dcs_model_time_s"] = 0.5
        assert _wait_for(lambda: runner.pending_mission_start_fire is False)
        time.sleep(0.1)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == writes_before


# -- Controls-to-player trigger (SAU in mode 1) -- through the real poll
# loop. `controls_to_player_edge` itself is a pure function, tested
# directly in `test_flight_authority.py`; this just confirms `body.py`
# actually fires `EffectorTrigger.CONTROLS_TO_PLAYER` off it, for a cause
# `decide_flight_speech` would stay silent on (the urgent line is a
# separate, independently-tested concern). Synthetic one-row sequence,
# same pattern as the seat triggers above. --------------------------------


def _effector_config_with_controls_to_player_sequence() -> tuple[
    dict[tuple[str, str, str], EffectorTable], dict[str, EffectorDef]
]:
    sequences, registry = _fixture_effector_config()
    merged = dict(sequences)
    merged[(AIRCRAFT, PETROVICH_ROLE, EffectorTrigger.CONTROLS_TO_PLAYER.value)] = (
        EffectorTable(
            rows=(SwitchRow(effector="observ", value="on"),),
            read_args=frozenset({886}),
            step_delay_s=None,
            label="fake-controls-to-player.lua",
        )
    )
    return merged, registry


_CONTROLS_TO_PLAYER_WRITE = (7, 3002, 1.0)  # observ on


def _flight_desired_sample(
    fd_mode: str, mode_n: int, cause: str | None
) -> dict[str, Any]:
    return {"fd_mode": fd_mode, "fd_mode_n": mode_n, "fd_mode_cause": cause}


def test_a_silent_cause_release_into_off_still_fires_the_sau_handover(
    tmp_path: Path,
) -> None:
    """`"release"` is in `_SILENT_OFF_CAUSES` -- `decide_flight_speech`
    says nothing -- but the SAU channels still need to go on for the
    player, for *any* cause."""
    aircraft_client, _runner, console, stop_event, poll_thread = (
        _start_effector_poll_loop(
            tmp_path, _effector_config_with_controls_to_player_sequence()
        )
    )
    try:
        aircraft_client.flight_desired_state = _flight_desired_sample("m1", 1, None)
        assert _wait_for(lambda: console.flight_authority_state.mode_n == 1)
        aircraft_client.flight_desired_state = _flight_desired_sample(
            "off", 2, "release"
        )
        assert _wait_for(
            lambda: _CONTROLS_TO_PLAYER_WRITE in aircraft_client.cockpit_switch_writes
        )
        time.sleep(0.05)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == [_CONTROLS_TO_PLAYER_WRITE]


def test_a_take_edge_does_not_fire_the_sau_handover(tmp_path: Path) -> None:
    """`"off"` -> `"taking"` is the opposite direction (the player taking
    the controls, not giving them up) and must not fire it."""
    aircraft_client, _runner, _console, stop_event, poll_thread = (
        _start_effector_poll_loop(
            tmp_path, _effector_config_with_controls_to_player_sequence()
        )
    )
    try:
        aircraft_client.flight_desired_state = _flight_desired_sample(
            "taking", 1, "take"
        )
        time.sleep(0.1)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == []


# -- The hand-back channel-ON presses (`controls-to-player.md`'s H/K/T)
# carry `blind_write = true`, like the channel-OFF presses -- a
# stale/unknown readback must never leave a channel off at hand-back.
# `p_spuu_power` (the adjustable-stops toggle) stays a plain 2-position
# toggle (`absolute_write` shape), not `blind_write` -- a toggle still
# self-checks, since blind-writing it could land it the wrong way, unlike
# a momentary press which has no "lands the wrong way" risk to protect
# against. Real device/cmd/arg values below are copied from the shipped
# raw dump (`config/effectors-raw/mi-24p.toml`,
# `SAU-H-ON-PTR`/`SAU-K-ON-PTR`/`SAU-T-ON-PTR`), same technique
# `_effector_config_with_momentary_controls_to_petrovich_sequence` uses
# for the channel-off side. ------------------------------------------------


def _effector_config_with_controls_to_player_sau_on_sequence() -> tuple[
    dict[tuple[str, str, str], EffectorTable], dict[str, EffectorDef]
]:
    sequences, registry = _fixture_effector_config()
    merged_registry = dict(registry)
    merged_registry["sau_h_on_momentary"] = EffectorDef(
        name="sau_h_on_momentary",
        source_element="SAU-H-ON-PTR",
        device=10,
        cmd=3005,
        arg=237,
        values={"on": 1.0, "off": 0.0},
        shape="default_square_button",
        blind_write=True,
    )
    merged_registry["sau_k_on_momentary"] = EffectorDef(
        name="sau_k_on_momentary",
        source_element="SAU-K-ON-PTR",
        device=10,
        cmd=3001,
        arg=243,
        values={"on": 1.0, "off": 0.0},
        shape="default_button",
        blind_write=True,
    )
    merged_registry["sau_t_on_momentary"] = EffectorDef(
        name="sau_t_on_momentary",
        source_element="SAU-T-ON-PTR",
        device=10,
        cmd=3009,
        arg=249,
        values={"on": 1.0, "off": 0.0},
        shape="default_square_button",
        blind_write=True,
    )
    merged_sequences = dict(sequences)
    merged_sequences[
        (AIRCRAFT, PETROVICH_ROLE, EffectorTrigger.CONTROLS_TO_PLAYER.value)
    ] = EffectorTable(
        rows=(
            SwitchRow(effector="sau_h_on_momentary", value="on"),
            SwitchRow(effector="sau_k_on_momentary", value="on"),
            SwitchRow(effector="sau_t_on_momentary", value="on"),
        ),
        read_args=frozenset({237, 243, 249}),
        step_delay_s=0.0,
        label="fake-controls-to-player-sau-on.lua",
    )
    return merged_sequences, merged_registry


_SAU_H_ON_WRITE = (10, 3005, 1.0)
_SAU_K_ON_WRITE = (10, 3001, 1.0)
_SAU_T_ON_WRITE = (10, 3009, 1.0)


def test_hand_back_presses_sau_on_through_a_readback_timeout(tmp_path: Path) -> None:
    """A persistently-failing `read_args` must never skip any of the three
    hand-back SAU-on presses now that they carry `blind_write`.

    A `blind_write` row with no `condition` does not wait on `read_args`
    *at all*: a sim-time give-up clock would freeze right along with
    telemetry during exactly the connectivity gap this test's
    `fail_read_args` stands in for (SAU stalled after a mission restart).
    So this test pins that the writes land with zero `read_args` calls
    ever made, without advancing sim time past
    `EFFECTOR_CONDITION_READBACK_WAIT_S`."""
    aircraft_client, _runner, console, stop_event, poll_thread = (
        _start_effector_poll_loop(
            tmp_path, _effector_config_with_controls_to_player_sau_on_sequence()
        )
    )
    try:
        aircraft_client.fail_read_args = True
        aircraft_client.flight_desired_state = _flight_desired_sample("m1", 1, None)
        assert _wait_for(lambda: console.flight_authority_state.mode_n == 1)
        aircraft_client.flight_desired_state = _flight_desired_sample(
            "off", 2, "release"
        )
        assert _wait_for(
            lambda: _SAU_H_ON_WRITE in aircraft_client.cockpit_switch_writes
        )
        assert _wait_for(
            lambda: _SAU_K_ON_WRITE in aircraft_client.cockpit_switch_writes
        )
        assert _wait_for(
            lambda: _SAU_T_ON_WRITE in aircraft_client.cockpit_switch_writes
        )
        time.sleep(0.05)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert set(aircraft_client.cockpit_switch_writes) == {
        _SAU_H_ON_WRITE,
        _SAU_K_ON_WRITE,
        _SAU_T_ON_WRITE,
    }
    assert aircraft_client.read_args_calls == []


# -- Controls-to-petrovich trigger -- the twin of the controls-to-player
# trigger above, through the real poll loop. `controls_to_petrovich_edge`
# itself is tested directly in `test_flight_authority.py`; this just
# confirms `body.py` fires `EffectorTrigger.CONTROLS_TO_PETROVICH` off
# it. --------------------------------------------------------------------


def _effector_config_with_controls_to_petrovich_sequence() -> tuple[
    dict[tuple[str, str, str], EffectorTable], dict[str, EffectorDef]
]:
    sequences, registry = _fixture_effector_config()
    merged = dict(sequences)
    merged[(AIRCRAFT, PETROVICH_ROLE, EffectorTrigger.CONTROLS_TO_PETROVICH.value)] = (
        EffectorTable(
            rows=(SwitchRow(effector="observ", value="on"),),
            read_args=frozenset({886}),
            step_delay_s=None,
            label="fake-controls-to-petrovich.lua",
        )
    )
    return merged, registry


_CONTROLS_TO_PETROVICH_WRITE = (7, 3002, 1.0)  # observ on


def _effector_config_with_momentary_controls_to_petrovich_sequence() -> tuple[
    dict[tuple[str, str, str], EffectorTable], dict[str, EffectorDef]
]:
    """Same shape as `_effector_config_with_controls_to_petrovich_sequence`
    above, but the stand-in effector is a *momentary* button
    (`default_square_button`, `blind_write=True`) matching the real SAU
    OFF buttons (`effectors.toml`'s `p_sau_h_channel_off` etc.).

    A press row, a `wait_s(0.5)` row and a release row -- the same shape
    the shipped `controls-to-petrovich.md` carries, so the engine releases
    the button. `blind_write=True` so a failed/stale readback never blocks
    either the press or the release, same reasoning as the real
    entries."""
    sequences, registry = _fixture_effector_config()
    merged_registry = dict(registry)
    merged_registry["sau_off_momentary"] = EffectorDef(
        name="sau_off_momentary",
        source_element="SAU-H-OFF-PTR",
        device=10,
        cmd=3007,
        arg=236,
        values={"on": 1.0, "off": 0.0},
        shape="default_square_button",
        blind_write=True,
    )
    merged_sequences = dict(sequences)
    merged_sequences[
        (AIRCRAFT, PETROVICH_ROLE, EffectorTrigger.CONTROLS_TO_PETROVICH.value)
    ] = EffectorTable(
        rows=(
            SwitchRow(effector="sau_off_momentary", value="on"),
            WaitRow(wait_s=0.5),
            SwitchRow(effector="sau_off_momentary", value="off"),
        ),
        read_args=frozenset({236}),
        step_delay_s=0.0,
        label=str(Path("fake-controls-to-petrovich-momentary.md")).replace(
            ".md", ".lua"
        ),
    )
    return merged_sequences, merged_registry


_MOMENTARY_SAU_WRITE = (10, 3007, 1.0)  # sau_off_momentary "on" (press)
_MOMENTARY_SAU_RELEASE = (10, 3007, 0.0)  # sau_off_momentary "off" (release)


def test_momentary_sau_button_is_pressed_then_released_once_no_repeats(
    tmp_path: Path,
) -> None:
    """A take fires the press immediately, the release only after the
    `wait_s(0.5)` row's own hold has elapsed (sim time, not wall time --
    `WaitRow` gates on `now_sim`), and never repeats either write on later
    polls once the run has completed (a re-fire would restart the whole
    run and press again)."""
    aircraft_client, runner, console, stop_event, poll_thread = (
        _start_effector_poll_loop(
            tmp_path, _effector_config_with_momentary_controls_to_petrovich_sequence()
        )
    )
    try:
        aircraft_client.flight_desired_state = _flight_desired_sample(
            "taking", 1, "take"
        )
        assert _wait_for(lambda: console.flight_authority_state.mode_n == 1)
        aircraft_client.flight_desired_state = _flight_desired_sample("m1", 2, "take")
        assert _wait_for(
            lambda: _MOMENTARY_SAU_WRITE in aircraft_client.cockpit_switch_writes
        )
        # The release must not have landed yet -- the hold is still in
        # progress (sim time has not advanced past the 0.5 s wait).
        time.sleep(0.05)
        assert _MOMENTARY_SAU_RELEASE not in aircraft_client.cockpit_switch_writes

        # Advance sim time past the 0.5 s hold -- the release lands.
        assert runner.last_t_sim is not None
        aircraft_client._telemetry["dcs_model_time_s"] = runner.last_t_sim + 0.6
        assert _wait_for(
            lambda: _MOMENTARY_SAU_RELEASE in aircraft_client.cockpit_switch_writes
        )
        time.sleep(0.1)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    # Exactly one press, one release -- no repeats, even though the
    # loop kept polling for another 0.1 s after the run completed.
    assert aircraft_client.cockpit_switch_writes == [
        _MOMENTARY_SAU_WRITE,
        _MOMENTARY_SAU_RELEASE,
    ]


def test_a_voice_take_into_m1_fires_controls_to_petrovich(tmp_path: Path) -> None:
    aircraft_client, _runner, console, stop_event, poll_thread = (
        _start_effector_poll_loop(
            tmp_path, _effector_config_with_controls_to_petrovich_sequence()
        )
    )
    try:
        aircraft_client.flight_desired_state = _flight_desired_sample(
            "taking", 1, "take"
        )
        assert _wait_for(lambda: console.flight_authority_state.mode_n == 1)
        aircraft_client.flight_desired_state = _flight_desired_sample("m1", 2, "take")
        assert _wait_for(
            lambda: (
                _CONTROLS_TO_PETROVICH_WRITE in aircraft_client.cockpit_switch_writes
            )
        )
        time.sleep(0.05)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == [_CONTROLS_TO_PETROVICH_WRITE]


# -- Launch-authorized trigger: the collector's pushed lamp event, through
# the real poll loop. `launch_authorized_fires` itself is tested in
# `test_sight_effector.py`; this confirms `body.py` drains the inbox and
# fires `EffectorTrigger.LAUNCH_AUTHORIZED`. ------------------------------------


def _effector_config_with_launch_authorized_sequence() -> tuple[
    dict[tuple[str, str, str], EffectorTable], dict[str, EffectorDef]
]:
    sequences, registry = _fixture_effector_config()
    merged = dict(sequences)
    merged[(AIRCRAFT, PETROVICH_ROLE, EffectorTrigger.LAUNCH_AUTHORIZED.value)] = (
        EffectorTable(
            rows=(SwitchRow(effector="observ", value="on"),),
            read_args=frozenset({886}),
            step_delay_s=None,
            label="fake-launch-authorized.lua",
        )
    )
    return merged, registry


_LAUNCH_AUTHORIZED_WRITE = (7, 3002, 1.0)  # observ on


def test_a_pushed_launch_authorized_event_fires_the_trigger_once(
    tmp_path: Path,
) -> None:
    aircraft_client, runner, console, stop_event, poll_thread = (
        _start_effector_poll_loop(
            tmp_path, _effector_config_with_launch_authorized_sequence()
        )
    )
    inbox = AudioEventInbox()
    console.audio_events = inbox
    try:
        assert runner.last_t_sim is not None
        t = runner.last_t_sim
        inbox.put_launch_authorized(LaunchAuthorizedEvent(t=t, lit_since=t - 1.0))
        assert _wait_for(
            lambda: _LAUNCH_AUTHORIZED_WRITE in aircraft_client.cockpit_switch_writes
        )
        # The same interval pushed again (a duplicate) fires nothing more.
        inbox.put_launch_authorized(LaunchAuthorizedEvent(t=t, lit_since=t - 1.0))
        assert _wait_for(lambda: not inbox.wake.is_set())
        time.sleep(0.1)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == [_LAUNCH_AUTHORIZED_WRITE]
    assert inbox.drain_launch_authorized() == []


def test_a_pushed_launch_authorized_event_without_the_9k113_is_drained_unfired(
    tmp_path: Path,
) -> None:
    aircraft_client, runner, console, stop_event, poll_thread = (
        _start_effector_poll_loop(
            tmp_path,
            _effector_config_with_launch_authorized_sequence(),
            aircraft_type="UH-1H",
        )
    )
    inbox = AudioEventInbox()
    console.audio_events = inbox
    try:
        assert runner.last_t_sim is not None
        t = runner.last_t_sim
        inbox.put_launch_authorized(LaunchAuthorizedEvent(t=t, lit_since=t - 1.0))
        assert _wait_for(lambda: not inbox.wake.is_set())
        time.sleep(0.1)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert runner.aircraft_config is not None
    assert runner.aircraft_config.type_name == "UH-1H"
    assert runner.guidance_unit_state.launch_authorized_lit_since is None
    assert inbox.drain_launch_authorized() == []
    assert aircraft_client.cockpit_switch_writes == []


def test_an_unpark_into_m1_fires_controls_to_petrovich(tmp_path: Path) -> None:
    """The unpark mode 2 -> mode 1 take fires the same trigger as a
    voice take -- "whichever path got him there"."""
    aircraft_client, _runner, console, stop_event, poll_thread = (
        _start_effector_poll_loop(
            tmp_path, _effector_config_with_controls_to_petrovich_sequence()
        )
    )
    try:
        aircraft_client.flight_desired_state = _flight_desired_sample("m2", 1, None)
        assert _wait_for(lambda: console.flight_authority_state.mode_n == 1)
        aircraft_client.flight_desired_state = _flight_desired_sample("m1", 2, "unpark")
        assert _wait_for(
            lambda: (
                _CONTROLS_TO_PETROVICH_WRITE in aircraft_client.cockpit_switch_writes
            )
        )
        time.sleep(0.05)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == [_CONTROLS_TO_PETROVICH_WRITE]


def test_an_unpark_into_m2_does_not_fire_controls_to_petrovich(
    tmp_path: Path,
) -> None:
    """Entering mode 2 (parked) must never fire the mode-1 trigger."""
    aircraft_client, _runner, _console, stop_event, poll_thread = (
        _start_effector_poll_loop(
            tmp_path, _effector_config_with_controls_to_petrovich_sequence()
        )
    )
    try:
        aircraft_client.flight_desired_state = _flight_desired_sample("m2", 1, "park")
        time.sleep(0.1)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == []


# -- Attack-run triggers (user: "add the attack-run-* triggers"). The edge
# logic is a pure function; one test runs it through the real poll loop. --


def test_engage_with_no_run_active_fires_attack_run_start() -> None:
    assert body_module.attack_run_trigger_edges(
        active_before=False,
        engaged_missiles=False,
        active_after_command=True,
        active_after_drain=True,
    ) == (EffectorTrigger.ATTACK_RUN_START,)


def test_engage_missiles_fires_only_the_missiles_start() -> None:
    assert body_module.attack_run_trigger_edges(
        active_before=False,
        engaged_missiles=True,
        active_after_command=True,
        active_after_drain=True,
    ) == (EffectorTrigger.ATTACK_RUN_START_MISSILES,)


def test_re_engaging_during_a_run_fires_nothing() -> None:
    for missiles in (False, True):
        assert (
            body_module.attack_run_trigger_edges(
                active_before=True,
                engaged_missiles=missiles,
                active_after_command=True,
                active_after_drain=True,
            )
            == ()
        )


def test_disengage_during_a_run_fires_attack_run_stop() -> None:
    assert body_module.attack_run_trigger_edges(
        active_before=True,
        engaged_missiles=None,
        active_after_command=False,
        active_after_drain=False,
    ) == (EffectorTrigger.ATTACK_RUN_STOP,)


def test_a_run_ending_in_drain_fires_attack_run_stop() -> None:
    """Drop target, cancel or a lost contact: `drain_attack_run` returns
    `None` with no command this poll."""
    assert body_module.attack_run_trigger_edges(
        active_before=True,
        engaged_missiles=None,
        active_after_command=True,
        active_after_drain=False,
    ) == (EffectorTrigger.ATTACK_RUN_STOP,)


def test_disengage_with_no_run_and_a_quiet_poll_fire_nothing() -> None:
    assert (
        body_module.attack_run_trigger_edges(
            active_before=False,
            engaged_missiles=None,
            active_after_command=False,
            active_after_drain=False,
        )
        == ()
    )
    assert (
        body_module.attack_run_trigger_edges(
            active_before=True,
            engaged_missiles=None,
            active_after_command=True,
            active_after_drain=True,
        )
        == ()
    )


def test_a_run_that_starts_and_ends_in_one_poll_fires_start_then_stop() -> None:
    assert body_module.attack_run_trigger_edges(
        active_before=False,
        engaged_missiles=False,
        active_after_command=True,
        active_after_drain=False,
    ) == (EffectorTrigger.ATTACK_RUN_START, EffectorTrigger.ATTACK_RUN_STOP)


def _effector_config_with_attack_run_sequences() -> tuple[
    dict[tuple[str, str, str], EffectorTable], dict[str, EffectorDef]
]:
    sequences, registry = _fixture_effector_config()
    merged = dict(sequences)
    for trigger, effector, value, arg in (
        (EffectorTrigger.ATTACK_RUN_START, "observ", "on", 886),
        (EffectorTrigger.ATTACK_RUN_STOP, "weapon_safety", "armed", 673),
    ):
        merged[(AIRCRAFT, PETROVICH_ROLE, trigger.value)] = EffectorTable(
            rows=(SwitchRow(effector=effector, value=value),),
            read_args=frozenset({arg}),
            step_delay_s=None,
            label=f"fake-{trigger.value}.lua",
        )
    return merged, registry


def test_engage_with_no_target_fires_start_then_stop_through_the_poll_loop(
    tmp_path: Path,
) -> None:
    """An engage with no attack-target task: the poll's command block
    starts a run and `drain_attack_run` ends it at once, so the real poll
    loop fires `ATTACK_RUN_START` and then `ATTACK_RUN_STOP`."""
    aircraft_client, _runner, crew_console, stop_event, poll_thread = (
        _start_effector_poll_loop(
            tmp_path, _effector_config_with_attack_run_sequences()
        )
    )
    try:
        time.sleep(0.05)
        assert aircraft_client.cockpit_switch_writes == []
        crew_console.attack_run_transition = "engage"
        assert _wait_for(
            lambda: _SEAT_PILOT_WRITE in aircraft_client.cockpit_switch_writes
        )
        time.sleep(0.05)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == [
        _SEAT_COPILOT_WRITE,  # attack-run-start: observ on
        _SEAT_PILOT_WRITE,  # attack-run-stop: weapon_safety armed
    ]


# --- `_resolve_sun_elevation_deg` -------------------------------------------


def _light_level_runner(theatre: str | None) -> ConsolePerceptionRunner:
    """A minimal `ConsolePerceptionRunner` for `_resolve_sun_elevation_deg`
    tests -- the function reads only `theatre` and the four `light_level_*`
    fields, so no real `aircraft_client`/`sources` are needed."""
    return ConsolePerceptionRunner(
        aircraft_client=object(),  # type: ignore[arg-type]
        theatre=theatre,
    )


def _ownship_at(t_sim: float) -> OwnshipState:
    return OwnshipState(t_sim=t_sim, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0)


_MISSION_CLOCK_NOON: dict[str, Any] = {
    "abs_time_s": 43200.0,
    "year": 2020,
    "month": 6,
    "day": 1,
}


class TestResolveSunElevationDeg:
    def test_no_theatre_is_none(self) -> None:
        """The loud-refusal/not-yet-started state -- no source is polled
        either, so there is nothing for a light factor to matter to."""
        runner = _light_level_runner(None)
        assert (
            _resolve_sun_elevation_deg(
                runner, _ownship_at(0.0), {"mission_clock": _MISSION_CLOCK_NOON}
            )
            is None
        )

    def test_only_a_clock_reading_counts_as_from_clock(self) -> None:
        """BL-B184: `param.light()` reads only an elevation computed from a
        mission-clock reading, never the full-dark placeholder."""
        runner = _light_level_runner("Syria")
        _resolve_sun_elevation_deg(runner, _ownship_at(0.0), None)
        assert runner.light_level_from_clock is False
        _resolve_sun_elevation_deg(
            runner, _ownship_at(0.0), {"mission_clock": _MISSION_CLOCK_NOON}
        )
        assert runner.light_level_from_clock is True
        assert runner.light_level_clock_readings == 1

    def test_the_previous_missions_reading_is_not_this_missions(self) -> None:
        """BL-B184: after a restart the collector can still serve the old
        reading; it is not counted, so it can never start the mission."""
        runner = _light_level_runner("Syria")
        runner.mission_start_clock_baseline = (43200.0, 2020, 6, 1)
        _resolve_sun_elevation_deg(
            runner, _ownship_at(0.0), {"mission_clock": _MISSION_CLOCK_NOON}
        )
        assert runner.light_level_clock_readings == 0
        assert runner.light_level_from_clock is False

    def test_fresh_clock_matches_a_direct_sun_elevation_deg_call(self) -> None:
        """A fresh, readable `mission_clock` resolves to the *same* value
        `perception.light_level.sun_elevation_deg` would compute directly
        from it and the ownship position -- proving the plumbing (parse ->
        cache -> `dcs_to_wgs84` -> `sun_elevation_deg`) does not corrupt
        the inputs along the way."""
        runner = _light_level_runner("Syria")
        ownship = _ownship_at(0.0)
        resolved = _resolve_sun_elevation_deg(
            runner, ownship, {"mission_clock": _MISSION_CLOCK_NOON}
        )
        assert resolved is not None
        assert runner.theatre is not None
        lat_deg, lon_deg = dcs_to_wgs84(runner.theatre, ownship.x, ownship.z)
        expected = sun_elevation_deg(
            year=2020,
            month=6,
            day=1,
            abs_time_s=43200.0,
            lat_deg=lat_deg,
            lon_deg=lon_deg,
        )
        assert resolved == pytest.approx(expected)
        assert runner.light_level_last_clock == (43200.0, 2020, 6, 1)
        assert runner.light_level_unavailable_since_wall is None
        assert runner.light_level_error_logged is False

    def test_extrapolates_between_samples_via_model_time_delta(self) -> None:
        """One fresh sample at `t_sim=0.0`, then a poll 10 s of model time
        later with no fresh sample (the ordinary "between 1 Hz Hook
        polls" case, not a failure) -- `abs_time_s` advances by the same
        10 s, matching a direct `sun_elevation_deg` call at that later
        time exactly (within floating-point noise), and no error is
        logged (comfortably inside `MISSION_CLOCK_MAX_AGE_S`)."""
        runner = _light_level_runner("Syria")
        _resolve_sun_elevation_deg(
            runner, _ownship_at(0.0), {"mission_clock": _MISSION_CLOCK_NOON}
        )
        resolved = _resolve_sun_elevation_deg(runner, _ownship_at(10.0), None)
        assert resolved is not None
        lat_deg, lon_deg = dcs_to_wgs84("Syria", 0.0, 0.0)
        expected = sun_elevation_deg(
            year=2020,
            month=6,
            day=1,
            abs_time_s=43210.0,
            lat_deg=lat_deg,
            lon_deg=lon_deg,
        )
        assert resolved == pytest.approx(expected, abs=1e-9)
        assert runner.light_level_error_logged is False

    def test_never_had_a_sample_within_grace_is_dark_but_not_yet_an_error(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The first poll(s) of a mission, before the firing-events Hook's
        own 1 Hz poll has ever landed a `mission_clock` sample -- the
        "first second after load" case. Forced full dark (never the
        daylight no-op -- user's rule), but **not yet** logged as an error:
        the unavailable timer only just started."""
        runner = _light_level_runner("Syria")
        with caplog.at_level("ERROR"):
            resolved = _resolve_sun_elevation_deg(runner, _ownship_at(0.0), None)
        assert resolved == SIGHT_FULL_DARK_SUN_ELEV_DEG
        assert runner.light_level_unavailable_since_wall is not None
        assert runner.light_level_error_logged is False
        assert "BL-B124" not in caplog.text

    def test_unreadable_past_the_grace_window_is_a_logged_error(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Once the clock has been unreadable for longer than
        `MISSION_CLOCK_MAX_AGE_S` -- a genuinely dead Hook/collector feed,
        not an ordinary single dropped poll -- this is the user's "error if
        not": one `ERROR` log line, and the light factor stays forced to
        full dark (not daylight)."""
        runner = _light_level_runner("Syria")
        runner.light_level_unavailable_since_wall = time.monotonic() - (
            MISSION_CLOCK_MAX_AGE_S + 1.0
        )
        with caplog.at_level("ERROR"):
            resolved = _resolve_sun_elevation_deg(runner, _ownship_at(0.0), None)
        assert resolved == SIGHT_FULL_DARK_SUN_ELEV_DEG
        assert runner.light_level_error_logged is True
        assert "BL-B124" in caplog.text

    def test_error_is_logged_once_per_mission_not_every_poll(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The one-shot latch (`light_level_error_logged`) -- a dead feed
        does not spam one `ERROR` line per poll for the rest of the
        sortie."""
        runner = _light_level_runner("Syria")
        runner.light_level_unavailable_since_wall = time.monotonic() - (
            MISSION_CLOCK_MAX_AGE_S + 1.0
        )
        with caplog.at_level("ERROR"):
            _resolve_sun_elevation_deg(runner, _ownship_at(0.0), None)
            caplog.clear()
            _resolve_sun_elevation_deg(runner, _ownship_at(1.0), None)
        assert "BL-B124" not in caplog.text

    def test_a_fresh_sample_recovers_from_the_error_state(self) -> None:
        """Once the Hook's feed comes back, the next poll with a real
        sample clears both the unavailable timer and the error latch --
        a later, *new* failure gets its own fresh `ERROR` line rather
        than staying silent forever because of the first one."""
        runner = _light_level_runner("Syria")
        runner.light_level_unavailable_since_wall = time.monotonic() - (
            MISSION_CLOCK_MAX_AGE_S + 1.0
        )
        runner.light_level_error_logged = True
        _resolve_sun_elevation_deg(
            runner, _ownship_at(0.0), {"mission_clock": _MISSION_CLOCK_NOON}
        )
        assert runner.light_level_unavailable_since_wall is None
        assert runner.light_level_error_logged is False

    def test_a_frozen_feed_serving_the_same_dict_forces_dark_and_logs(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A collector/Hook feed that dies but keeps serving the exact same
        cached `mission_clock` dict every poll must not read as fresh
        forever. Feeding the *same* dict repeatedly across ownship samples
        spanning ~57 minutes of advancing `t_sim` must still end in forced
        full dark and a logged error once the wall-clock grace window has
        elapsed -- the same outcome an absent sample produces -- not a
        frozen sun elevation with `light_level_error_logged` staying
        `False` forever."""
        runner = _light_level_runner("Syria")
        # First poll: a genuinely new sample -- establishes the baseline,
        # clears both timers, exactly like any other fresh read.
        first = _resolve_sun_elevation_deg(
            runner, _ownship_at(0.0), {"mission_clock": _MISSION_CLOCK_NOON}
        )
        assert first is not None
        assert runner.light_level_unavailable_since_wall is None
        assert runner.light_level_error_logged is False

        # The feed is now dead, but `GET /firing/latest` keeps parsing --
        # it just keeps returning the identical cached dict, across
        # ownship samples spanning ~57 minutes of advancing model time
        # (the review's own reproduction window). Each repeat must mark
        # the clock unavailable, never fresh.
        for minute in range(1, 58):
            resolved = _resolve_sun_elevation_deg(
                runner,
                _ownship_at(minute * 60.0),
                {"mission_clock": _MISSION_CLOCK_NOON},
            )
            assert resolved is not None
            assert runner.light_level_unavailable_since_wall is not None

        # Push the (real, wall-clock) unavailable-since timestamp back
        # past the grace window -- same technique the pre-existing
        # "unreadable past the grace window" test uses -- and confirm the
        # one-shot ERROR fires and the resolved elevation is forced dark.
        runner.light_level_unavailable_since_wall = time.monotonic() - (
            MISSION_CLOCK_MAX_AGE_S + 1.0
        )
        with caplog.at_level("ERROR"):
            last_resolved = _resolve_sun_elevation_deg(
                runner, _ownship_at(58 * 60.0), {"mission_clock": _MISSION_CLOCK_NOON}
            )
        assert last_resolved == SIGHT_FULL_DARK_SUN_ELEV_DEG
        assert runner.light_level_error_logged is True
        assert "BL-B124" in caplog.text

    def test_repeated_identical_sample_does_not_reset_the_unavailable_timer(
        self,
    ) -> None:
        """The narrower claim the fix actually makes: once a sample
        repeats verbatim, `light_level_unavailable_since_wall` starts
        counting and does **not** get cleared back to `None` by the next
        repeat of that same dict -- only a sample that genuinely differs
        from `light_level_last_clock` may clear it. This is the
        mutation-sensitive half of the fix: reverting the `fresh !=
        runner.light_level_last_clock` guard back to a bare `fresh is not
        None` check makes this assertion fail, because every repeat would
        then re-clear the timer forever."""
        runner = _light_level_runner("Syria")
        _resolve_sun_elevation_deg(
            runner, _ownship_at(0.0), {"mission_clock": _MISSION_CLOCK_NOON}
        )
        assert runner.light_level_unavailable_since_wall is None

        _resolve_sun_elevation_deg(
            runner, _ownship_at(10.0), {"mission_clock": _MISSION_CLOCK_NOON}
        )
        first_unavailable_since = runner.light_level_unavailable_since_wall
        assert first_unavailable_since is not None

        _resolve_sun_elevation_deg(
            runner, _ownship_at(20.0), {"mission_clock": _MISSION_CLOCK_NOON}
        )
        assert runner.light_level_unavailable_since_wall == first_unavailable_since

    def test_extrapolation_keeps_advancing_through_a_run_of_repeated_samples(
        self,
    ) -> None:
        """Within the grace window, a run of repeated dicts must still
        extrapolate `abs_time_s` forward from the *last genuinely new*
        sample's capture time -- not freeze at the value the frozen
        repeat happens to carry. Reverting the equality guard makes every
        repeat re-anchor `light_level_last_clock_model_time_s` to the
        current `t_sim`, which zeroes the extrapolation delta and freezes
        the resolved elevation; this test catches exactly that."""
        runner = _light_level_runner("Syria")
        _resolve_sun_elevation_deg(
            runner, _ownship_at(0.0), {"mission_clock": _MISSION_CLOCK_NOON}
        )
        # One repeat of the identical dict, then a real 10s-later poll
        # with no sample at all -- extrapolation must still be anchored
        # at t_sim=0.0 (the last genuinely new sample), not t_sim=5.0
        # (where the repeat would have wrongly re-anchored it).
        _resolve_sun_elevation_deg(
            runner, _ownship_at(5.0), {"mission_clock": _MISSION_CLOCK_NOON}
        )
        resolved = _resolve_sun_elevation_deg(runner, _ownship_at(10.0), None)
        assert resolved is not None
        lat_deg, lon_deg = dcs_to_wgs84("Syria", 0.0, 0.0)
        expected = sun_elevation_deg(
            year=2020,
            month=6,
            day=1,
            abs_time_s=43210.0,
            lat_deg=lat_deg,
            lon_deg=lon_deg,
        )
        assert resolved == pytest.approx(expected, abs=1e-9)

    def test_non_finite_mission_clock_never_resolves_to_daylight(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """End to end: a NaN/Infinity `abs_time_s` on the wire must never
        force full daylight (the forbidden fallback) --
        `_parse_mission_clock_dict` rejects it, so this reads exactly like
        "never had a sample", not like a fresh reading of noon."""
        runner = _light_level_runner("Syria")
        bad_clock: dict[str, Any] = dict(_MISSION_CLOCK_NOON, abs_time_s=float("nan"))
        with caplog.at_level("ERROR"):
            resolved = _resolve_sun_elevation_deg(
                runner, _ownship_at(0.0), {"mission_clock": bad_clock}
            )
        assert resolved == SIGHT_FULL_DARK_SUN_ELEV_DEG
        assert resolved != 90.0
        assert runner.light_level_last_clock is None
        assert "BL-B124" not in caplog.text  # still within grace, not yet an error

    def test_a_corrupted_stored_clock_falls_back_to_dark_not_daylight(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Defence in depth one level deeper: even if a non-finite
        `abs_time_s` somehow reached `runner.light_level_last_clock`
        (bypassing `_parse_mission_clock_dict`'s own guard --
        constructed directly here to isolate this exact layer), the
        `try`/`except ValueError` this fix added around
        `_compute_sun_elevation_deg`'s call must catch
        `sun_elevation_deg`'s own `ValueError` and fall through to the
        beyond-grace path (surfaced as the usual one-shot `ERROR`, same
        as the pre-existing coordinate-projection-failure case), never
        returning the raised exception's value or a silently-resolved
        daylight figure. Mutation-sensitive: deleting that
        `try`/`except` makes this raise `ValueError` instead of
        returning a forced-dark/error result."""
        runner = _light_level_runner("Syria")
        runner.light_level_last_clock = (float("nan"), 2020, 6, 1)
        runner.light_level_last_clock_model_time_s = 0.0
        with caplog.at_level("ERROR"):
            resolved = _resolve_sun_elevation_deg(runner, _ownship_at(0.0), None)
        assert resolved == SIGHT_FULL_DARK_SUN_ELEV_DEG
        assert resolved != 90.0
        assert runner.light_level_error_logged is True
        assert "BL-B124" in caplog.text


class TestParseMissionClockDict:
    def test_absent_key_is_none(self) -> None:
        assert _parse_mission_clock_dict(None) is None

    def test_well_formed_dict_parses(self) -> None:
        assert _parse_mission_clock_dict(_MISSION_CLOCK_NOON) == (
            43200.0,
            2020,
            6,
            1,
        )

    def test_wrong_typed_field_is_none(self) -> None:
        bad = dict(_MISSION_CLOCK_NOON)
        bad["year"] = "2020"
        assert _parse_mission_clock_dict(bad) is None

    def test_bool_is_rejected_even_though_it_is_an_int_subclass(self) -> None:
        bad = dict(_MISSION_CLOCK_NOON)
        bad["day"] = True
        assert _parse_mission_clock_dict(bad) is None

    @pytest.mark.parametrize("abs_time_s", [float("nan"), float("inf"), float("-inf")])
    def test_non_finite_abs_time_s_is_rejected(self, abs_time_s: float) -> None:
        """A second, independent guard against the same gap
        `schema.firing.MissionClockSample.from_wire` closes at the wire:
        this dict comes from `GET /firing/latest`'s JSON body, a boundary a
        stale/unpatched aircraft-layer collector could still cross. Passes
        the `isinstance(x, (int, float))` check either way -- the point of
        this test is that it must not stop there."""
        bad = dict(_MISSION_CLOCK_NOON, abs_time_s=abs_time_s)
        assert _parse_mission_clock_dict(bad) is None


# -- scan_point: look at one fixed world location. DCS x is north, z east. --


def _scan_point_plan(
    tasks: TaskStore, heading_true_deg: float = 0.0, alt_m: float = 500.0
) -> ScanPlan:
    ownship = OwnshipState(
        t_sim=1.0, x=0.0, z=0.0, alt_m=alt_m, heading_true_deg=heading_true_deg
    )
    return _active_gaze(tasks, heading_true_deg, ownship=ownship)


def test_active_gaze_scan_point_fixes_the_look_on_the_point() -> None:
    from belief.tools import scan_point_task

    tasks = TaskStore()
    scan_point_task(
        tasks, GeoPosition(x=0.0, z=1000.0, alt_m=500.0), radius_m=500.0, now_sim=0.0
    )

    look = _scan_point_plan(tasks).fixed_look

    assert look is not None
    assert look.center_azimuth_deg == pytest.approx(90.0)
    assert look.center_elevation_deg == pytest.approx(0.0)


def test_active_gaze_scan_point_tracks_heading() -> None:
    from belief.tools import scan_point_task

    tasks = TaskStore()
    scan_point_task(
        tasks, GeoPosition(x=0.0, z=1000.0, alt_m=500.0), radius_m=500.0, now_sim=0.0
    )

    look = _scan_point_plan(tasks, heading_true_deg=90.0).fixed_look

    assert look is not None
    assert look.center_azimuth_deg == pytest.approx(0.0, abs=1e-9)


def test_active_gaze_scan_point_looks_down_at_a_ground_point() -> None:
    from belief.tools import scan_point_task

    tasks = TaskStore()
    scan_point_task(
        tasks, GeoPosition(x=500.0, z=0.0, alt_m=0.0), radius_m=500.0, now_sim=0.0
    )

    look = _scan_point_plan(tasks, alt_m=500.0).fixed_look

    assert look is not None
    assert look.center_azimuth_deg == pytest.approx(0.0, abs=1e-9)
    assert look.center_elevation_deg == pytest.approx(-45.0)


def test_active_gaze_newer_scan_command_wins_between_point_and_area() -> None:
    from belief.tools import scan_point_task

    tasks = TaskStore()
    scan_point_task(
        tasks, GeoPosition(x=0.0, z=1000.0, alt_m=500.0), radius_m=500.0, now_sim=0.0
    )
    tasks.create(
        "scan_area",
        _relative_area("AREA_1", "left"),
        created_sim=1.0,
        deadline_sim=60.0,
        reason="scan-area",
    )
    assert _scan_point_plan(tasks) == ScanPlan(
        commanded_sector="left", command_t_sim=1.0
    )

    scan_point_task(
        tasks, GeoPosition(x=0.0, z=1000.0, alt_m=500.0), radius_m=500.0, now_sim=2.0
    )
    assert _scan_point_plan(tasks).fixed_look is not None


def test_active_gaze_scan_point_without_ownship_or_after_cancel_is_free_scan() -> None:
    from belief.tools import scan_point_task

    tasks = TaskStore()
    task = scan_point_task(
        tasks, GeoPosition(x=0.0, z=1000.0, alt_m=500.0), radius_m=500.0, now_sim=0.0
    )
    assert _active_gaze(tasks) == FREE_SCAN_PLAN

    tasks.cancel(task.id)
    assert _scan_point_plan(tasks) == FREE_SCAN_PLAN


def test_scan_point_box_is_point_plus_minus_radius_in_azimuth_and_distance() -> None:
    from belief.tools import scan_point_task

    tasks = TaskStore()
    scan_point_task(
        tasks, GeoPosition(x=4000.0, z=0.0, alt_m=0.0), radius_m=1000.0, now_sim=0.0
    )

    box = _scan_point_plan(tasks, alt_m=500.0).search_box

    assert box is not None
    assert box.center_azimuth_deg == pytest.approx(0.0, abs=1e-9)
    assert box.half_width_deg == pytest.approx(math.degrees(math.atan2(1000.0, 4000.0)))
    assert (box.near_m, box.far_m) == pytest.approx((3000.0, 5000.0))
    assert box.height_m == pytest.approx(500.0)


def test_scan_point_box_floors_near_at_zero_over_the_point() -> None:
    from belief.tools import scan_point_task

    tasks = TaskStore()
    scan_point_task(
        tasks, GeoPosition(x=300.0, z=0.0, alt_m=0.0), radius_m=1000.0, now_sim=0.0
    )

    box = _scan_point_plan(tasks).search_box

    assert box is not None
    assert box.near_m == 0.0
    assert box.far_m == pytest.approx(1300.0)


def test_search_sweep_covers_the_scan_point_box() -> None:
    from belief.tools import scan_point_task

    tasks = TaskStore()
    scan_point_task(
        tasks, GeoPosition(x=4000.0, z=0.0, alt_m=0.0), radius_m=1000.0, now_sim=0.0
    )
    ownship = OwnshipState(t_sim=1.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0)
    plan = _active_gaze(tasks, 0.0, ownship=ownship)

    steps = body_module._search_sweep(plan, ownship)

    half = math.degrees(math.atan2(1000.0, 4000.0))
    near_el = -math.degrees(math.atan2(500.0, 3000.0))
    far_el = -math.degrees(math.atan2(500.0, 5000.0))
    assert steps
    for azimuth, elevation in steps:
        assert -half <= azimuth <= half
        assert near_el - 1e-6 <= elevation <= far_el + 1e-6


def test_resolve_sector_scan_limits_glass_targets_to_the_scan_point_box() -> None:
    from belief.tools import scan_point_task

    tasks = TaskStore()
    scan_point_task(
        tasks, GeoPosition(x=0.0, z=4000.0, alt_m=0.0), radius_m=1000.0, now_sim=0.0
    )
    plan = _scan_point_plan(tasks)
    from belief.optic_policy import OpticState

    _, _, wedge, _ = body_module._resolve_sector_scan(plan, OpticState(), 1.0)

    assert wedge is not None
    lo, hi = wedge
    assert lo < 90.0 < hi
    assert lo > 0.0


def test_scan_point_task_rejects_a_non_positive_radius() -> None:
    from belief.tools import scan_point_task

    for bad in (0.0, -1.0, math.nan, math.inf):
        with pytest.raises(ValueError):
            scan_point_task(
                TaskStore(), GeoPosition(x=0.0, z=0.0, alt_m=0.0), bad, now_sim=0.0
            )


# -- line scan (plan brain-tool-calls D13): a scan_point task holding a line.


def _line_ownship(x: float = 0.0) -> OwnshipState:
    return OwnshipState(
        t_sim=1.0, x=x, z=0.0, alt_m=500.0, heading_true_deg=0.0, alt_agl_m=500.0
    )


def test_active_gaze_line_scan_eyes_on_midpoint_box_spans_both_ends() -> None:
    from belief.tools import scan_line_task

    tasks = TaskStore()
    scan_line_task(
        tasks,
        GeoPosition(x=4000.0, z=-2000.0, alt_m=0.0),
        GeoPosition(x=4000.0, z=2000.0, alt_m=0.0),
        half_width_m=500.0,
        now_sim=0.0,
    )

    plan = _active_gaze(tasks, 0.0, ownship=_line_ownship())

    assert plan.fixed_look is not None
    assert plan.fixed_look.center_azimuth_deg == pytest.approx(0.0, abs=1e-9)
    assert plan.fixed_look.center_elevation_deg == pytest.approx(
        -math.degrees(math.atan2(500.0, 4000.0))
    )
    box = plan.search_box
    assert box is not None
    end_range = math.hypot(4000.0, 2000.0)
    assert box.center_azimuth_deg == pytest.approx(0.0, abs=1e-9)
    assert box.half_width_deg == pytest.approx(
        math.degrees(math.atan2(2000.0, 4000.0))
        + math.degrees(math.atan2(500.0, end_range))
    )
    assert (box.near_m, box.far_m) == pytest.approx((3500.0, end_range + 500.0))
    assert box.height_m == pytest.approx(500.0)


def test_active_gaze_line_scan_from_here_moves_with_ownship() -> None:
    from belief.tools import scan_line_task

    tasks = TaskStore()
    task = scan_line_task(
        tasks, None, GeoPosition(x=4000.0, z=0.0, alt_m=0.0), 1000.0, now_sim=0.0
    )
    assert task.line_from_ownship and task.line_start is None

    for x in (0.0, 2000.0):
        plan = _active_gaze(tasks, 0.0, ownship=_line_ownship(x))
        remaining = 4000.0 - x
        assert plan.fixed_look is not None
        # Eyes on the midpoint of what is left, at ground level.
        assert plan.fixed_look.center_elevation_deg == pytest.approx(
            -math.degrees(math.atan2(500.0, remaining / 2.0))
        )
        box = plan.search_box
        assert box is not None
        # The ownship end adds no azimuth: the wedge toward the point.
        assert box.half_width_deg == pytest.approx(
            math.degrees(math.atan2(1000.0, remaining))
        )
        assert (box.near_m, box.far_m) == pytest.approx((0.0, remaining + 1000.0))


def test_scan_line_box_around_ownship_is_the_whole_circle() -> None:
    from perception.gaze import scan_line_box

    box = scan_line_box(
        GeoPosition(x=0.0, z=0.0, alt_m=500.0),
        GeoPosition(x=-100.0, z=0.0, alt_m=0.0),
        GeoPosition(x=100.0, z=0.0, alt_m=0.0),
        half_width_m=500.0,
        heading_true_deg=0.0,
    )

    assert box.half_width_deg == 180.0
    assert box.near_m == 0.0


def test_scan_line_task_rejects_a_bad_width_or_point() -> None:
    from belief.tools import scan_line_task

    good = GeoPosition(x=0.0, z=0.0, alt_m=0.0)
    for bad in (0.0, -1.0, math.nan, math.inf):
        with pytest.raises(ValueError):
            scan_line_task(TaskStore(), None, good, bad, now_sim=0.0)
    with pytest.raises(ValueError):
        scan_line_task(
            TaskStore(), GeoPosition(x=math.nan, z=0.0, alt_m=0.0), good, 500.0, 0.0
        )


def test_sight_point_sweep_ground_point_box_tracks_the_live_pose() -> None:
    """A `BoundedSightLook` with the ground-point option sweeps the box
    rebuilt from this poll's pose, not its request-time fixed fields
    (here deliberately set outside the sight's regard)."""
    bounded = BoundedSightLook(
        center_azimuth_deg=120.0,
        half_width_deg=15.0,
        near_m=1_500.0,
        far_m=8_000.0,
        label="point",
        point=GeoPosition(x=4000.0, z=0.0, alt_m=0.0),
        radius_m=1000.0,
    )
    half = math.degrees(math.atan2(1000.0, 4000.0))
    near_el = -math.degrees(math.atan2(500.0, 3000.0))
    far_el = -math.degrees(math.atan2(500.0, 5000.0))

    level = OwnshipState(t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0)
    steps = _sight_point_sweep(bounded, level)
    assert steps
    for azimuth, elevation in steps:
        assert -half - 1e-6 <= azimuth <= half + 1e-6
        assert near_el - 1e-6 <= elevation <= far_el + 1e-6

    turned = OwnshipState(t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=30.0)
    turned_steps = _sight_point_sweep(bounded, turned)
    assert turned_steps
    for azimuth, _ in turned_steps:
        assert -30.0 - half - 1e-6 <= azimuth <= -30.0 + half + 1e-6


def test_scan_point_poll_loop_binoculars_search_the_box() -> None:
    """End to end through `ConsolePerceptionRunner.run_once`: with a
    `scan_point` task and nothing worth a closer look, the optic cycle
    enters `SEARCHING` within one scan cycle, and every binocular search
    step lies inside the point's box. Ownship (5000, 8000) at 350 m,
    heading north; point 4 km north at sea level, radius 1 km."""
    from belief.optic_policy import OpticPhase
    from belief.tools import scan_point_task

    telemetry = _telemetry_dict()
    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(telemetry),  # type: ignore[arg-type]
        sources=[FakeSource([])],
    )
    scan_point_task(
        runner.tasks,
        GeoPosition(x=9000.0, z=8000.0, alt_m=0.0),
        1000.0,
        now_sim=200.0,
    )
    half = math.degrees(math.atan2(1000.0, 4000.0))
    near_el = -math.degrees(math.atan2(350.0, 3000.0))
    far_el = -math.degrees(math.atan2(350.0, 5000.0))

    searched_steps: list[tuple[float, float]] = []
    for poll in range(30):
        telemetry["dcs_model_time_s"] = 200.0 + poll
        runner.run_once()
        assert runner.scan_plan.search_box is not None
        if runner.optic_state.phase is OpticPhase.SEARCHING:
            searched_steps.extend(runner.optic_state.search_pattern_steps or ())

    assert searched_steps, "binoculars never searched the box"
    for azimuth, elevation in searched_steps:
        assert -half - 1e-6 <= azimuth <= half + 1e-6
        assert near_el - 1e-6 <= elevation <= far_el + 1e-6


# --- pushed commands wake the poll loop ([[AA-B10]]) ------------------------


def test_wait_for_next_tick_ends_early_on_wake_and_rebases() -> None:
    stop_event = threading.Event()
    wake = threading.Event()
    start = time.monotonic()
    threading.Timer(0.05, wake.set).start()

    next_tick = body_module._wait_for_next_tick(stop_event, start + 5.0, 1.0, wake=wake)

    woke_after = time.monotonic() - start
    assert woke_after < 1.0
    assert not wake.is_set()  # cleared, so a failed poll cannot spin the loop
    assert next_tick == pytest.approx(time.monotonic() + 1.0, abs=0.05)


def test_wait_for_next_tick_with_an_idle_wake_keeps_the_deadline() -> None:
    stop_event = threading.Event()
    wake = threading.Event()
    deadline = time.monotonic() + 0.05

    next_tick = body_module._wait_for_next_tick(stop_event, deadline, 1.0, wake=wake)

    assert next_tick == pytest.approx(deadline + 1.0)


def test_dispatch_transcripts_handles_a_pushed_command() -> None:
    console = CrewConsole(store=ContactStore())
    before = console.commands_handled
    body_module._dispatch_transcripts(
        [
            {
                "transcript": "scan left",
                "confidence": 0.9,
                "token": "scan_left",
                "match_ratio": 1.0,
                "verb_anchored": True,
                "ambiguous": False,
                "t_wall": 100.0,
                "correlation_id": "c1",
            },
            {"transcript": "malformed"},
        ],
        console,
        now_sim=0.0,
    )
    assert console.commands_handled == before + 1


class TestSightLockEyeSeen:
    """`body._sight_lock_eye_seen` (`[[BL-B181]]`): the locked contact was
    admitted on the previous poll through the naked eye or binoculars --
    the cue that hands the ATGM run's look back to the 9K113."""

    def _store_with_one_contact(self) -> tuple[ContactStore, str, float]:
        ownship = OwnshipState.from_telemetry_dict(_telemetry_dict())
        store = ContactStore()
        store.ingest([_make_observation(ownship)], now_sim=ownship.t_sim)
        (contact,) = store.contacts
        return store, contact.id, contact.last_seen_sim

    @pytest.mark.parametrize("optic", [UNAIDED_OPTIC, BINOCULAR_OPTIC])
    def test_true_when_the_eyes_saw_the_locked_contact_last_poll(
        self, optic: Optic
    ) -> None:
        store, contact_id, seen_sim = self._store_with_one_contact()
        state = AtgmRunState(contact_id=contact_id)
        assert body_module._sight_lock_eye_seen(store, state, optic, seen_sim) is True

    def test_false_when_the_sight_saw_it(self) -> None:
        store, contact_id, seen_sim = self._store_with_one_contact()
        state = AtgmRunState(contact_id=contact_id)
        assert (
            body_module._sight_lock_eye_seen(store, state, SIGHT_WIDE_OPTIC, seen_sim)
            is False
        )

    def test_false_when_the_look_is_older_than_the_last_poll(self) -> None:
        store, contact_id, seen_sim = self._store_with_one_contact()
        state = AtgmRunState(contact_id=contact_id)
        assert (
            body_module._sight_lock_eye_seen(
                store, state, BINOCULAR_OPTIC, seen_sim + 1.0
            )
            is False
        )

    def test_false_without_a_run_or_for_another_contact(self) -> None:
        store, _contact_id, seen_sim = self._store_with_one_contact()
        assert (
            body_module._sight_lock_eye_seen(store, None, BINOCULAR_OPTIC, seen_sim)
            is False
        )
        other = AtgmRunState(contact_id="CONTACT_OTHER")
        assert (
            body_module._sight_lock_eye_seen(store, other, BINOCULAR_OPTIC, seen_sim)
            is False
        )


# -- BL-B183: mode 1 holds SAU, stops and dampers OFF; handover turns them ON
# once. Through the real poll loop with the shipped Mi-24P registry. -----------

_HOLD_H_OFF_PRESS = (10, 3007, 1.0)  # p_sau_h_channel_off pressed
_HOLD_H_ON_PRESS = (10, 3005, 1.0)  # p_sau_h_channel_on pressed
_HOLD_STOPS_OFF = (19, 3010, 0.0)  # p_spuu_power off
_HOLD_OP_DAMPER_OFF = (4, 3009, 0.0)  # p_pedal_damper_op off
_HOLD_OP_DAMPER_ON = (4, 3009, 1.0)  # p_pedal_damper_op on

#: Everything ON as the feed shows it: SAU lamps lit, stops and dampers on, covers closed.
_HOLD_ALL_ON_ARGS = {
    "279": 1.0,
    "281": 1.0,
    "294": 1.0,
    "296": 1.0,
    "270": 1.0,
    "290": 1.0,
    "289": 0.0,
    "667": 1.0,
    "666": 0.0,
}


def _shipped_mi24p_effector_config() -> tuple[
    dict[tuple[str, str, str], EffectorTable], dict[str, EffectorDef]
]:
    registries, had_errors, _polled = body_module._load_effector_config()
    assert had_errors is False
    return {}, dict(registries["mi-24p"])


def _advance_sim_until(
    aircraft_client: FakeConsoleAircraftClient,
    runner: ConsolePerceptionRunner,
    predicate: Callable[[], bool],
) -> bool:
    """Steps sim time 0.3 s at a time (each step after the loop has seen the last) until
    `predicate` holds, so `WaitRow`s and the retry gap can elapse."""
    for _ in range(60):
        if predicate():
            return True
        assert runner.last_t_sim is not None
        aircraft_client._telemetry["dcs_model_time_s"] = runner.last_t_sim + 0.3
        seen = runner.last_t_sim + 0.3
        _wait_for(
            lambda seen=seen: (
                runner.last_t_sim is not None and runner.last_t_sim >= seen
            )
        )
    return predicate()


def test_mode1_entry_turns_everything_off_and_corrects_what_stays_on(
    tmp_path: Path,
) -> None:
    aircraft_client, runner, console, stop_event, poll_thread = (
        _start_effector_poll_loop(tmp_path, _shipped_mi24p_effector_config())
    )
    try:
        aircraft_client.raw_args = dict(_HOLD_ALL_ON_ARGS)
        aircraft_client.flight_desired_state = _flight_desired_sample(
            "taking", 1, "take"
        )
        assert _wait_for(lambda: console.flight_authority_state.mode_n == 1)
        time.sleep(0.05)
        assert aircraft_client.cockpit_switch_writes == [], "nothing before mode 1"
        aircraft_client.flight_desired_state = _flight_desired_sample("m1", 2, "take")
        assert _wait_for(
            lambda: _HOLD_H_OFF_PRESS in aircraft_client.cockpit_switch_writes
        )
        assert _advance_sim_until(
            aircraft_client,
            runner,
            lambda: _HOLD_OP_DAMPER_OFF in aircraft_client.cockpit_switch_writes,
        )
        # The feed still shows everything on (the fake never changes it), so once the
        # retry gap after the entry table has passed, a correction presses again.
        assert _advance_sim_until(
            aircraft_client,
            runner,
            lambda: aircraft_client.cockpit_switch_writes.count(_HOLD_H_OFF_PRESS) >= 2,
        )
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert _HOLD_STOPS_OFF in aircraft_client.cockpit_switch_writes


def test_mode1_with_everything_off_is_not_corrected(tmp_path: Path) -> None:
    aircraft_client, runner, console, stop_event, poll_thread = (
        _start_effector_poll_loop(tmp_path, _shipped_mi24p_effector_config())
    )
    try:
        aircraft_client.raw_args = {key: 0.0 for key in _HOLD_ALL_ON_ARGS}
        aircraft_client.raw_args["289"] = 1.0  # covers open
        aircraft_client.raw_args["666"] = 1.0
        aircraft_client.flight_desired_state = _flight_desired_sample("m1", 1, "take")
        assert _wait_for(lambda: console.flight_authority_state.mode_n == 1)
        assert _wait_for(
            lambda: _HOLD_H_OFF_PRESS in aircraft_client.cockpit_switch_writes
        )
        start = runner.last_t_sim
        assert start is not None
        assert _advance_sim_until(
            aircraft_client,
            runner,
            lambda: runner.last_t_sim is not None and runner.last_t_sim > start + 8.0,
        )
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes.count(_HOLD_H_OFF_PRESS) == 1


def test_handover_turns_everything_on_once_but_sau_b(tmp_path: Path) -> None:
    aircraft_client, runner, console, stop_event, poll_thread = (
        _start_effector_poll_loop(tmp_path, _shipped_mi24p_effector_config())
    )
    try:
        aircraft_client.raw_args = {key: 0.0 for key in _HOLD_ALL_ON_ARGS}
        aircraft_client.raw_args["289"] = 1.0
        aircraft_client.raw_args["666"] = 1.0
        aircraft_client.flight_desired_state = _flight_desired_sample("m1", 1, "take")
        assert _wait_for(
            lambda: _HOLD_H_OFF_PRESS in aircraft_client.cockpit_switch_writes
        )
        # Already off: the entry table's switch rows read so and write nothing.
        assert _advance_sim_until(
            aircraft_client,
            runner,
            lambda: not mode1_hold_table_queued(runner.effector_state),
        )
        aircraft_client.cockpit_switch_writes.clear()
        aircraft_client.flight_desired_state = _flight_desired_sample(
            "off", 2, "release"
        )
        assert _wait_for(lambda: console.flight_authority_state.fd_mode == "off")
        assert _advance_sim_until(
            aircraft_client,
            runner,
            lambda: _HOLD_OP_DAMPER_ON in aircraft_client.cockpit_switch_writes,
        )
        # Not monitored after the handover: nothing more, however long it runs.
        writes = list(aircraft_client.cockpit_switch_writes)
        start = runner.last_t_sim
        assert start is not None
        assert _advance_sim_until(
            aircraft_client,
            runner,
            lambda: runner.last_t_sim is not None and runner.last_t_sim > start + 5.0,
        )
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == writes
    assert writes.count(_HOLD_H_ON_PRESS) == 1
    assert all(write[1] != 3013 for write in writes), "SAU B stays off"


def test_a_registry_without_the_hold_switches_gets_no_hold(tmp_path: Path) -> None:
    aircraft_client, _runner, console, stop_event, poll_thread = (
        _start_effector_poll_loop(tmp_path, _fixture_effector_config())
    )
    try:
        aircraft_client.raw_args = dict(_HOLD_ALL_ON_ARGS)
        aircraft_client.flight_desired_state = _flight_desired_sample("m1", 1, "take")
        assert _wait_for(lambda: console.flight_authority_state.mode_n == 1)
        time.sleep(0.1)
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == []


# -- BL-B184: MISSION_START waits for the mission clock to run. DCS starts a
# mission paused on its briefing screen, possibly for minutes. ---------------


def _start_mission_restart_loop(
    tmp_path: Path,
) -> tuple[
    FakeConsoleAircraftClient,
    ConsolePerceptionRunner,
    dict[str, Any],
    threading.Event,
    threading.Thread,
]:
    """A settled grounded runner on `_effector_config_with_mission_start_
    sequences`; the caller sets the clock up, then restarts the mission."""
    db_path = tmp_path / "region.sqlite"
    conn = open_for_build(db_path)
    conn.close()
    telemetry = _console_telemetry_dict()
    telemetry["altitude_agl_m"] = 5.0
    telemetry["dcs_model_time_s"] = 50.0
    aircraft_client = FakeConsoleAircraftClient(telemetry, {"objects": []})
    aircraft_client.raw_args = _MISSION_START_RAW_ARGS
    runner = _settled_mission_start_runner(aircraft_client)
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    sequences, registry = _effector_config_with_mission_start_sequences()
    _bind_effector_tables(runner, crew_console, sequences)
    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            runner,
            crew_console,
            aircraft_client,
            "Syria",
            db_path,
            0.01,
            stop_event,
        ),
        kwargs={
            "effector_registry": {"mi-24p": registry},
        },
    )
    poll_thread.start()
    if not _wait_for(lambda: runner.last_t_sim is not None):
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert runner.last_t_sim is not None
    return aircraft_client, runner, telemetry, stop_event, poll_thread


def _restart_mission(
    aircraft_client: FakeConsoleAircraftClient, telemetry: dict[str, Any]
) -> None:
    telemetry["dcs_model_time_s"] = 0.5
    aircraft_client.mission_start_sequence = 2


def test_mission_start_waits_while_the_mission_is_paused(tmp_path: Path) -> None:
    aircraft_client, runner, telemetry, stop_event, poll_thread = (
        _start_mission_restart_loop(tmp_path)
    )
    try:
        # Paused on the briefing screen: the old mission's reading, then the
        # new mission's first one, frozen. Sim time frozen too.
        aircraft_client.mission_clock_paused = True
        assert _wait_for(
            lambda: (
                runner.light_level_last_clock is not None
                and runner.light_level_last_clock[0]
                == aircraft_client.mission_clock_abs_time_s
            )
        )
        _restart_mission(aircraft_client, telemetry)
        assert _wait_for(lambda: runner.mission_start_awaiting)
        time.sleep(0.1)
        assert runner.light_level_clock_readings == 0
        aircraft_client.mission_clock_abs_time_s = 30000.0
        assert _wait_for(lambda: runner.light_level_clock_readings == 1)
        time.sleep(0.1)
        assert aircraft_client.cockpit_switch_writes == []
        # The player starts the mission: the clock runs.
        aircraft_client.mission_clock_paused = False
        assert _wait_for(
            lambda: _MISSION_START_WRITE in aircraft_client.cockpit_switch_writes
        )
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == [_MISSION_START_WRITE]
    assert runner.mission_start_awaiting is False


def test_mission_start_without_a_clock_fires_after_sim_time(tmp_path: Path) -> None:
    aircraft_client, runner, telemetry, stop_event, poll_thread = (
        _start_mission_restart_loop(tmp_path)
    )
    try:
        aircraft_client.mission_clock_missing = True
        _restart_mission(aircraft_client, telemetry)
        assert _wait_for(lambda: runner.mission_start_awaiting)
        time.sleep(0.1)
        assert aircraft_client.cockpit_switch_writes == [], "a pause does not count"
        telemetry["dcs_model_time_s"] = (
            0.5 + body_module.MISSION_START_CLOCK_WAIT_S - 1.0
        )
        time.sleep(0.1)
        assert aircraft_client.cockpit_switch_writes == []
        telemetry["dcs_model_time_s"] = 0.5 + body_module.MISSION_START_CLOCK_WAIT_S
        assert _wait_for(
            lambda: _MISSION_START_WRITE in aircraft_client.cockpit_switch_writes
        )
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == [_MISSION_START_WRITE]


def test_run_once_publishes_unit_sight_until_ground_or_mission_reset() -> None:
    class SightFeeds(FakeConsoleAircraftClient):
        def get_unit_velocity_latest(self) -> dict[str, Any]:
            return {
                "dcs_model_time_s": self._world_objects["dcs_model_time_s"],
                "received_wall_clock_s": 200.0,
                "unit_ids": {"unit_1": 817},
            }

        def get_line_of_sight_latest(self) -> dict[str, Any]:
            result = super().get_line_of_sight_latest()
            assert result is not None
            return {**result, "received_wall_clock_s": 200.0}

    telemetry = _console_telemetry_dict()
    feeds = SightFeeds(
        telemetry,
        {
            "dcs_model_time_s": telemetry["dcs_model_time_s"],
            "received_wall_clock_s": 200.0,
            "objects": [_t72_world_object()],
        },
    )
    runner = ConsolePerceptionRunner(
        aircraft_client=feeds, last_mission_start_receipt=199.0
    )  # type: ignore[arg-type]
    with sqlite3.connect(":memory:") as conn:
        runner.sources = _build_sources(feeds, "Syria", conn, emit_mode="on_change")
        runner.run_once()
        assert runner.player_unit_sight().visible == {817}

        telemetry["altitude_agl_m"] = 0.0
        runner.run_once()
        assert not runner.player_unit_sight().visible
        assert not runner.player_unit_sight().detected

        telemetry["altitude_agl_m"] = 500.0
        runner.run_once()
        assert runner.player_unit_sight().visible == {817}
        runner.reset_for_new_mission()
        assert not runner.player_unit_sight().visible
