"""Simulated wingman optics through statistical scanning and WB-11 sightlines."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

import pytest
from test_wingbrain_belief import THEATRE, CertainDetection
from test_wingbrain_lifecycle import _roster
from test_wingbrain_sightlines import _SightlineFlight, _start, _tick

from dcs_coords import dcs_to_wgs84, wgs84_to_dcs
from perception.association import WorldObjectCandidate
from perception.estimation import look_sigma_m
from perception.geometry import world_direction_from_body
from perception.optics import BINOCULAR_OPTIC, SIGHT_NARROW_OPTIC
from perception.source import OwnshipState
from perception.wingman_source import BROAD_LOOKS, Sightline, WingmanPerception
from wingbrain.manager import WingbrainManager
from wingbrain.wingbrain import Wingbrain


class _Centered(CertainDetection):
    def gauss(self, mu: float = 0.0, sigma: float = 1.0) -> float:
        return mu


def _target(
    range_m: float, azimuth_deg: float = 0.0, elevation_deg: float = 0.0
) -> WorldObjectCandidate:
    azimuth = math.radians(azimuth_deg)
    return WorldObjectCandidate(
        object_id=12,
        object_type="T-72B",
        x=range_m * math.cos(azimuth),
        z=range_m * math.sin(azimuth),
        alt_m=range_m * math.tan(math.radians(elevation_deg)),
        is_ownship=False,
    )


def _ownship() -> OwnshipState:
    return OwnshipState(
        t_sim=0.0, x=0.0, z=0.0, alt_m=0.0, heading_true_deg=0.0, aircraft_type="Mi-24P"
    )


@pytest.mark.parametrize("reverse", [False, True])
def test_blind_binocular_search_discovers_beyond_unaided_reach(reverse: bool) -> None:
    source = WingmanPerception(_Centered())
    within, outside = _target(3200.0), _target(3200.0, azimuth_deg=24.0)
    outside = replace(outside, object_id=13)
    candidates = (outside, within) if reverse else (within, outside)
    ownship = _ownship()
    for tick in range(BROAD_LOOKS):
        assert not source.scan(replace(ownship, t_sim=tick), 8, candidates, tick)
    [observation] = source.scan(
        replace(ownship, t_sim=BROAD_LOOKS), 8, candidates, BROAD_LOOKS
    )
    assert source.object_ids_for([observation.id]) == {within.object_id}
    assert observation.classification_level == 1
    assert observation.position_uncertainty is not None
    assert observation.position_uncertainty.sigma_cross_m == pytest.approx(
        look_sigma_m(3200.0, BINOCULAR_OPTIC)[0]
    )


@pytest.mark.parametrize("change_azimuth_deg", [0.0, 6.0])
def test_binocular_closer_look_uses_prior_estimate(change_azimuth_deg: float) -> None:
    source = WingmanPerception(_Centered())
    ownship = _ownship()
    for tick in range(BROAD_LOOKS):
        [unaided] = source.scan(
            replace(ownship, t_sim=tick), 8, (_target(1500.0, 24.0),), tick
        )
        assert unaided.classification_level == 1
    tick = BROAD_LOOKS
    candidate = _target(1500.0, 24.0 + change_azimuth_deg)
    assert not source.scan(replace(ownship, t_sim=tick), 8, (candidate,), tick)
    tick += 1
    observed = source.scan(replace(ownship, t_sim=tick), 8, (candidate,), tick)
    if change_azimuth_deg:
        assert not observed
    else:
        [closer] = observed
        assert closer.classification_level == 2
        assert closer.continues_observation_id == unaided.id


def test_sight_search_reaches_farther_inside_its_cone() -> None:
    source = WingmanPerception(_Centered())
    ownship = _ownship()
    known = _target(3200.0)
    distant = replace(_target(8000.0), object_id=13)
    off_axis = replace(_target(8000.0, azimuth_deg=3.5), object_id=14)
    candidates = (known, distant, off_axis)
    for tick in range(BROAD_LOOKS):
        assert not source.scan(replace(ownship, t_sim=tick), 8, candidates, tick)
    tick = BROAD_LOOKS
    [binocular] = source.scan(replace(ownship, t_sim=tick), 8, candidates, tick)
    assert source.object_ids_for([binocular.id]) == {known.object_id}
    tick += 1
    observations = source.scan(
        replace(ownship, t_sim=tick), 8, candidates, tick, sight_stable=True
    )
    assert [observation.classification_level for observation in observations] == [3, 1]
    assert source.object_ids_for([observation.id for observation in observations]) == {
        known.object_id,
        distant.object_id,
    }


@pytest.mark.parametrize(
    ("body_azimuth", "body_elevation", "allowed"),
    [
        (60.0, -15.0, True),
        (-60.0, 20.0, True),
        (60.01, 0.0, False),
        (0.0, -15.01, False),
        (0.0, 20.01, False),
    ],
)
def test_sight_regard_is_in_present_pitched_and_banked_frame(
    body_azimuth: float, body_elevation: float, allowed: bool
) -> None:
    source = WingmanPerception(_Centered())
    ownship = _ownship()
    candidate = _target(3200.0)
    for tick in range(BROAD_LOOKS + 1):
        source.scan(replace(ownship, t_sim=tick), 8, (candidate,), tick)

    # Move the observer so the previously seen point lies at the requested
    # angle, while the aircraft's current axes differ from the search frame.
    azimuth, elevation = world_direction_from_body(
        body_azimuth,
        body_elevation,
        heading_true_deg=30.0,
        pitch_deg=8.0,
        bank_deg=-12.0,
    )
    offset = _target(3200.0, azimuth, elevation)
    now = replace(
        ownship,
        x=candidate.x - offset.x,
        z=candidate.z - offset.z,
        alt_m=candidate.alt_m - offset.alt_m,
        heading_true_deg=30.0,
        pitch_deg=8.0,
        bank_deg=-12.0,
        t_sim=BROAD_LOOKS + 1,
    )
    observations = source.scan(now, 8, (candidate,), 1.0, sight_stable=True)
    assert (
        any(observation.classification_level == 3 for observation in observations)
        is allowed
    )


@pytest.mark.parametrize("lost_gate", ["target regard", "aim regard", "stability"])
def test_sight_revalidates_current_gates_while_waiting(lost_gate: str) -> None:
    source = WingmanPerception(_Centered())
    ownship = _ownship()
    target = _target(3200.0)
    for tick in range(BROAD_LOOKS + 1):
        source.scan(replace(ownship, t_sim=tick), 8, (target,), tick)
    now = replace(ownship, t_sim=BROAD_LOOKS + 1)
    assert not source.scan(
        now, 8, (target,), 1.0, lambda *_: Sightline.WAITING, sight_stable=True
    )
    # The next poll precedes the next scheduled statistical draw.
    current = replace(now, t_sim=now.t_sim + 0.25)
    current_target = target
    if lost_gate == "target regard":
        current_target = _target(3200.0, 65.0)
    elif lost_gate == "aim regard":
        current = replace(current, heading_true_deg=-62.0)
        current_target = _target(3200.0, -4.0)
    assert not source.scan(
        current,
        8,
        (current_target,),
        2.0,
        lambda *_: Sightline.CLEAR,
        sight_stable=lost_gate != "stability",
    )
    assert not source.scan(
        replace(now, t_sim=now.t_sim + 0.5),
        8,
        (target,),
        3.0,
        lambda *_: Sightline.CLEAR,
        sight_stable=True,
    )


class _OpticsFlight(_SightlineFlight):
    def __init__(self) -> None:
        super().__init__()
        self.lead_altitude = 900.0
        self.bank = 0.0
        self.heading_change_rad = 0.0
        self.vy = 0.0
        self.attitude_sequence = 1
        self.missing_velocity = False

    def get_world_objects_latest(self) -> dict[str, Any]:
        snapshot = super().get_world_objects_latest()
        x, z = wgs84_to_dcs(THEATRE, 42.0, 41.0)
        for obj in snapshot["objects"]:
            if obj["unit_name"] == "Contact":
                obj["lat_deg"], obj["lon_deg"] = dcs_to_wgs84(THEATRE, x, z + 3200)
            elif obj["unit_name"] == "Two":
                xn, zn = wgs84_to_dcs(THEATRE, 42.01, 41.0)
                obj["heading_true_rad"] = (
                    math.pi / 2 - math.atan2(zn - z, xn - x) + self.heading_change_rad
                )
        return snapshot

    def get_unit_velocity_latest(self) -> dict[str, Any]:
        snapshot = super().get_unit_velocity_latest()
        assert snapshot is not None
        snapshot["wingman_attitude"] = {
            "sequence": self.attitude_sequence,
            "wingmen": {"Two": {"pitch_rad": 0.0, "bank_rad": self.bank}},
        }
        if self.missing_velocity:
            snapshot["samples"]["Two"].pop("vy")
        else:
            snapshot["samples"]["Two"]["vy"] = self.vy
        return snapshot


def _advance_to_sight_look(feeds: _OpticsFlight) -> tuple[WingbrainManager, int]:
    manager = _start(feeds)
    brain = manager.wingbrains[0]
    brain.perception = WingmanPerception(_Centered())
    for tick in range(1, BROAD_LOOKS + 2):
        _tick(manager, feeds, tick)
    [(binocular_request, _)] = feeds.requests
    release_tick = BROAD_LOOKS + 2
    feeds.answer(result=(binocular_request, [True]), t_sim=100.0 + release_tick)
    _tick(manager, feeds, release_tick)
    [binocular] = brain.belief.observations.values()
    assert binocular.classification_level == 1
    sight_tick = release_tick * 2
    for tick in range(release_tick + 1, sight_tick):
        _tick(manager, feeds, tick)

    return manager, sight_tick


@pytest.mark.parametrize(
    ("aircraft", "bank_deg", "vy", "sequence", "missing_velocity", "clear", "allowed"),
    [
        ("Mi-24P", 20.0, 1.0, 1, False, True, True),
        ("Mi-24V", -20.0, -1.0, 1, False, True, True),
        ("Mi-24P", 20.01, 0.0, 1, False, True, False),
        ("Mi-24P", 0.0, 10.0, 1, False, True, False),
        ("Mi-24P", 0.0, 0.0, 2, False, True, False),
        ("Mi-24P", 0.0, 0.0, 1, True, True, False),
        ("Mi-8MT", 0.0, 0.0, 1, False, True, False),
        ("Mi-24P", 0.0, 0.0, 1, False, False, True),
    ],
)
def test_manager_admits_sight_observations_only_with_live_gates(
    aircraft: str,
    bank_deg: float,
    vy: float,
    sequence: int,
    missing_velocity: bool,
    clear: bool,
    allowed: bool,
) -> None:
    feeds = _OpticsFlight()
    feeds.roster = _roster(1, ("Two", aircraft, False))
    manager, sight_tick = _advance_to_sight_look(feeds)
    brain = manager.wingbrains[0]

    feeds.bank = math.radians(bank_deg)
    feeds.vy = vy
    feeds.attitude_sequence = sequence
    feeds.missing_velocity = missing_velocity
    _tick(manager, feeds, sight_tick)
    assert len(feeds.requests) == (2 if allowed else 1)
    if allowed:
        sight_request, _ = feeds.requests[-1]
        feeds.answer(result=(sight_request, [clear]), t_sim=101.0 + sight_tick)
        _tick(manager, feeds, sight_tick + 1)
    identified = [
        observation
        for observation in brain.belief.observations.values()
        if observation.classification_level == 3
    ]
    assert bool(identified) is (allowed and clear)
    if identified:
        [observation] = identified
        assert observation.t_sim == 100.0 + sight_tick
        assert observation.position_uncertainty is not None
        assert observation.position_uncertainty.sigma_down_m == pytest.approx(
            look_sigma_m(3200.0, SIGHT_NARROW_OPTIC)[1], rel=1e-4
        )


@pytest.mark.parametrize("heading_step_deg", [5.0, 45.0])
@pytest.mark.parametrize("turn_during_los", [False, True])
def test_manager_measures_abrupt_and_gentle_turns_at_both_sight_gates(
    heading_step_deg: float, turn_during_los: bool
) -> None:
    feeds = _OpticsFlight()
    manager, sight_tick = _advance_to_sight_look(feeds)
    brain = manager.wingbrains[0]
    gentle = heading_step_deg == 5.0
    if not turn_during_los:
        feeds.heading_change_rad = math.radians(heading_step_deg)
    _tick(manager, feeds, sight_tick)

    if gentle or turn_during_los:
        assert len(feeds.requests) == 2
        sight_request, _ = feeds.requests[-1]
        if turn_during_los:
            feeds.heading_change_rad = math.radians(heading_step_deg)
        release_tick = sight_tick + 1
        if not gentle:
            # First learn of the abrupt turn with no reply. A reply received
            # while the simulator clock is still on that frame must stay out.
            _tick(manager, feeds, release_tick)
            feeds.answer(result=(sight_request, [True]), t_sim=feeds.t_sim)
            manager.poll(1, float(release_tick + 1), now_sim=feeds.t_sim)
        else:
            feeds.answer(result=(sight_request, [True]), t_sim=100.0 + release_tick)
            _tick(manager, feeds, release_tick)
    else:
        assert len(feeds.requests) == 1

    assert (
        any(
            observation.classification_level == 3
            for observation in brain.belief.observations.values()
        )
        is gentle
    )


def test_duplicate_attitude_timestamp_retains_last_measured_rate() -> None:
    brain = Wingbrain("Two", "Mi-24P", number=2, next_tick_at=0.0)
    initial = _ownship()
    abrupt_turn = replace(initial, t_sim=1.0, heading_true_deg=45.0)
    gentle_turn = replace(initial, t_sim=2.0, heading_true_deg=50.0)
    assert brain._sight_attitude_is_steady(initial)
    assert not brain._sight_attitude_is_steady(abrupt_turn)
    assert not brain._sight_attitude_is_steady(abrupt_turn)
    assert brain._sight_attitude_is_steady(gentle_turn)
