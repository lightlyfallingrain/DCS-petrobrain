"""`[[BL-B169]]` Stage 1 -- one scan, all optics (`plans/bl-b169-sight-on-mark/
plan.md` D10-D12).

The 9K113 serves the commanded scan only once its gyros have aligned, and
only where it can reach the commanded area; otherwise eyes and binoculars
work the scan. A scan-mark box is a commanded area for the sight too.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; the 9K113 is a simulated sight.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

import body as body_module
from belief.optic_policy import (
    SIGHT_GLANCE_AWAY_S,
    OpticPhase,
    OpticState,
    decide,
)
from belief.tasks import TaskStore
from belief.tools import scan_point_task
from body import (
    ConsolePerceptionRunner,
    _scan_is_commanded,
    _sight_commanded_sector,
    _sight_in_regard_sweep,
    _sight_out_of_regard_sweep,
)
from perception.gaze import FREE_SCAN_PLAN, ScanPlan, scan_point_box
from perception.geometry import GeoPosition
from perception.optics import (
    BINOCULAR_OPTIC,
    SIGHT_NARROW_OPTIC,
    SIGHT_WIDE_OPTIC,
    UNAIDED_OPTIC,
)
from perception.source import OwnshipState

_SIGHT_OPTICS = (SIGHT_WIDE_OPTIC, SIGHT_NARROW_OPTIC)


def _ownship(*, heading_true_deg: float = 0.0) -> OwnshipState:
    return OwnshipState(
        t_sim=0.0,
        x=0.0,
        z=0.0,
        alt_m=500.0,
        heading_true_deg=heading_true_deg,
        pitch_deg=0.0,
        bank_deg=0.0,
        alt_agl_m=120.0,
    )


def _mark_plan(point: GeoPosition, radius_m: float = 1000.0) -> ScanPlan:
    """What `body._active_gaze` builds for a standing `scan_point` task."""
    observer = GeoPosition(x=0.0, z=0.0, alt_m=500.0)
    box = scan_point_box(observer, point, radius_m, 0.0)
    plan = ScanPlan.fixed_look_at(azimuth_deg=box.center_azimuth_deg, elevation_deg=0.0)
    return replace(plan, search_box=box)


#: DCS x is north, z is east: 5 km ahead, and 5 km behind.
_MARK_AHEAD = GeoPosition(x=5000.0, z=0.0, alt_m=380.0)
_MARK_BEHIND = GeoPosition(x=-5000.0, z=0.0, alt_m=380.0)


def _legs(plan: ScanPlan) -> list[list[tuple[float, float]]]:
    own = _ownship()
    return [
        _sight_in_regard_sweep(
            plan, own, optic=SIGHT_WIDE_OPTIC, near_m=1500.0, far_m=4000.0
        ),
        _sight_in_regard_sweep(
            plan, own, optic=SIGHT_WIDE_OPTIC, near_m=4000.0, far_m=8000.0
        ),
        _sight_in_regard_sweep(
            plan, own, optic=SIGHT_NARROW_OPTIC, near_m=8000.0, far_m=13556.0
        ),
    ]


class TestSightLegsCoverTheMark:
    def test_mark_ahead_is_swept_by_the_leg_whose_band_holds_it(self) -> None:
        near, mid, far = _legs(_mark_plan(_MARK_AHEAD))
        # Box spans 4-6 km: only the 4-8 km wide leg reaches it.
        assert near == []
        assert far == []
        assert mid
        assert all(abs(az) < 20.0 for az, _ in mid)

    def test_mark_ahead_sweep_aims_down_at_the_marks_ground(self) -> None:
        _, mid, _ = _legs(_mark_plan(_MARK_AHEAD))
        # 120 m above the mark at 4-6 km: about -1.1 .. -1.7 deg.
        assert all(-2.5 < el < -0.5 for _, el in mid)

    def test_mark_behind_gives_the_sight_nothing(self) -> None:
        assert all(leg == [] for leg in _legs(_mark_plan(_MARK_BEHIND)))

    def test_mark_behind_goes_to_the_binoculars(self) -> None:
        assert _sight_out_of_regard_sweep(_mark_plan(_MARK_BEHIND), _ownship())

    def test_mark_ahead_leaves_the_binoculars_no_remainder(self) -> None:
        assert _sight_out_of_regard_sweep(_mark_plan(_MARK_AHEAD), _ownship()) == []

    def test_free_scan_still_uses_the_full_regard(self) -> None:
        near, _, _ = _legs(FREE_SCAN_PLAN)
        azimuths = [az for az, _ in near]
        assert min(azimuths) < -50.0
        assert max(azimuths) > 50.0


class TestCommandedArea:
    def test_free_scan_is_not_commanded(self) -> None:
        assert not _scan_is_commanded(FREE_SCAN_PLAN)

    def test_sector_and_mark_are_commanded(self) -> None:
        assert _scan_is_commanded(ScanPlan(commanded_sector="left", command_t_sim=0.0))
        assert _scan_is_commanded(_mark_plan(_MARK_AHEAD))

    def test_compass_scan_spans_its_legs_instead_of_the_default(self) -> None:
        plan = ScanPlan(
            commanded_sector=None, commanded_legs=(2, 3, 4), command_t_sim=0.0
        )
        sector = _sight_commanded_sector(plan, _ownship())
        assert sector is not None
        center_deg, half_width_deg = sector
        # 2-4 o'clock: 45 deg .. 135 deg.
        assert center_deg == pytest.approx(90.0)
        assert half_width_deg == pytest.approx(45.0)

    def test_compass_scan_behind_wraps_across_six_oclock(self) -> None:
        plan = ScanPlan(
            commanded_sector=None, commanded_legs=(5, 6, 7), command_t_sim=0.0
        )
        sector = _sight_commanded_sector(plan, _ownship())
        assert sector is not None
        center_deg, half_width_deg = sector
        assert abs(center_deg) == pytest.approx(180.0)
        assert half_width_deg == pytest.approx(45.0)


def _step(state: OpticState, now_sim: float, *, usable: bool, **kw: object) -> tuple:  # type: ignore[type-arg]
    return decide(
        state,
        now_sim=now_sim,
        scan_cycle_period_s=4.0,
        targets=[],
        steady=True,
        sight_wide_near_search=[(0.0, -2.0), (10.0, -2.0)],
        sight_usable=usable,
        **kw,  # type: ignore[arg-type]
    )


class TestEyesUntilTheSightCanServe:
    def test_observ_just_on_and_aligning_stays_on_eyes_and_binoculars(self) -> None:
        # "observ on" -> home SIGHTING, phase still SCANNING.
        state = OpticState(phase_started_sim=0.0, home_phase=OpticPhase.SIGHTING)
        for t in range(1, 15):
            state, decision = _step(state, float(t), usable=False)
            assert decision.optic not in _SIGHT_OPTICS
            assert state.phase is not OpticPhase.SIGHTING
            assert state.home_phase is OpticPhase.SIGHTING

    def test_sight_taken_up_once_usable(self) -> None:
        state = OpticState(phase_started_sim=0.0, home_phase=OpticPhase.SIGHTING)
        state, _ = _step(state, 1.0, usable=False)
        state, decision = _step(state, 1.0 + SIGHT_GLANCE_AWAY_S + 1.0, usable=True)
        state, decision = _step(state, 2.0 + SIGHT_GLANCE_AWAY_S + 1.0, usable=True)
        assert state.phase is OpticPhase.SIGHTING
        assert decision.optic in _SIGHT_OPTICS

    def test_sighting_left_when_the_area_leaves_the_gimbal(self) -> None:
        state = OpticState(
            phase=OpticPhase.SIGHTING,
            phase_started_sim=0.0,
            home_phase=OpticPhase.SIGHTING,
        )
        state, decision = _step(state, 1.0, usable=False)
        assert state.phase is not OpticPhase.SIGHTING
        assert decision.optic in (UNAIDED_OPTIC, BINOCULAR_OPTIC)
        assert state.home_phase is OpticPhase.SIGHTING

    def test_default_is_todays_behaviour(self) -> None:
        state = OpticState(
            phase=OpticPhase.SIGHTING,
            phase_started_sim=0.0,
            home_phase=OpticPhase.SIGHTING,
        )
        state, decision = _step(state, 1.0, usable=True)
        assert state.phase is OpticPhase.SIGHTING
        assert decision.optic in _SIGHT_OPTICS

    def test_atgm_sight_lock_keeps_the_sight(self) -> None:
        state = OpticState(
            phase=OpticPhase.SIGHTING,
            phase_started_sim=0.0,
            home_phase=OpticPhase.SIGHTING,
        )
        state, _ = _step(state, 1.0, usable=False, sight_lock_contact_id="C1")
        assert state.phase is OpticPhase.SIGHTING


# -- run_once wiring (review R1) ---------------------------------------------


class _Client:
    """Telemetry only: ownship at DCS (5000, 8000), heading north, 350 m."""

    def __init__(self) -> None:
        self.look_direction_pushes: list[tuple[int, int]] = []
        self.probe_points_pushes: list[tuple[int, list[list[int]]]] = []

    def get_telemetry_latest(self) -> dict[str, Any]:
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
        }

    def get_line_of_sight_latest(self) -> None:
        return None

    def post_look_direction(self, hour: int, fov_half_deg: int) -> None:
        self.look_direction_pushes.append((hour, fov_half_deg))

    def post_probe_points(self, seq: int, points: list[tuple[int, int]]) -> None:
        pass


def _usable_seen(
    monkeypatch: pytest.MonkeyPatch,
    *,
    observ: bool,
    aligned: bool,
    mark_x: float | None,
) -> bool:
    seen: list[bool] = []
    real = body_module.decide_optic

    def spy(*args: Any, **kwargs: Any) -> Any:
        seen.append(kwargs["sight_usable"])
        return real(*args, **kwargs)

    monkeypatch.setattr(body_module, "decide_optic", spy)
    runner = ConsolePerceptionRunner(aircraft_client=_Client(), sources=[])  # type: ignore[arg-type]
    runner.guidance_unit_state = replace(
        runner.guidance_unit_state, observ_observed=observ, align_observed=aligned
    )
    if mark_x is not None:
        assert isinstance(runner.tasks, TaskStore)
        scan_point_task(
            runner.tasks, GeoPosition(x=mark_x, z=8000.0, alt_m=0.0), 1000.0, 190.0
        )
    runner.run_once()
    assert seen
    return seen[-1]


def test_run_once_sight_not_usable_while_the_gyros_align(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert not _usable_seen(monkeypatch, observ=True, aligned=False, mark_x=None)


def test_run_once_sight_usable_once_aligned_on_the_full_scan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _usable_seen(monkeypatch, observ=True, aligned=True, mark_x=None)


def test_run_once_sight_usable_for_a_mark_ahead(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _usable_seen(monkeypatch, observ=True, aligned=True, mark_x=10000.0)


def test_run_once_sight_not_usable_for_a_mark_behind(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert not _usable_seen(monkeypatch, observ=True, aligned=True, mark_x=0.0)
