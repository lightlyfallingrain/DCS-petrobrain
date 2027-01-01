"""Simulation sightline admission through the normal wingbrain manager poll."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pytest
from test_wingbrain_belief import THEATRE, CertainDetection
from test_wingbrain_lifecycle import FakeFeeds, _roster

from dcs_coords import dcs_to_wgs84, wgs84_to_dcs
from perception.cockpit_mask import COCKPIT_MASKS, OcclusionMask, cockpit_station
from perception.wingman_source import WingmanPerception
from wingbrain.manager import WingbrainManager

_Ray = tuple[float, float, float, float, float, float]


class _SightlineFlight(FakeFeeds):
    def __init__(self) -> None:
        super().__init__()
        self.roster = _roster(1, ("Two", "Mi-24P", False))
        self.units = {"Two": (10, 40.0), "Contact": (12, 50.0), "Lead": (20, 50.0)}
        self.sightlines: dict[str, Any] | None = None
        self.requests: list[tuple[int, Sequence[_Ray]]] = []
        self.lead_altitude = 800.0
        self.contact_altitude = 300.0
        self.received_wall_clock_s = 0.0

    def get_world_objects_latest(self) -> dict[str, Any]:
        snapshot = super().get_world_objects_latest()
        assert snapshot is not None
        snapshot["received_wall_clock_s"] = self.received_wall_clock_s
        x, z = wgs84_to_dcs(THEATRE, 42.0, 41.0)
        for obj in snapshot["objects"]:
            if obj["unit_name"] == "Contact":
                obj["lat_deg"], obj["lon_deg"] = dcs_to_wgs84(THEATRE, x, z + 250)
                obj.update(
                    object_type="T-72B", category=2, altitude_m=self.contact_altitude
                )
            elif obj["unit_name"] == "Lead":
                obj.update(is_ownship=True, altitude_m=self.lead_altitude)
        return snapshot

    def get_wingman_sightlines_latest(self) -> dict[str, Any] | None:
        return self.sightlines

    def post_wingman_sightlines(self, request_id: int, rays: Sequence[_Ray]) -> None:
        self.requests.append((request_id, rays))

    def answer(
        self,
        *,
        player_clear: bool | None = None,
        result: tuple[int, list[bool | None]] | None = None,
        t_sim: float | None = None,
    ) -> None:
        self.sightlines = {
            "dcs_model_time_s": self.t_sim if t_sim is None else t_sim,
            "received_wall_clock_s": self.received_wall_clock_s,
            "verdicts": {
                "Contact": {"terrain_clear": player_clear, "building_clear": True}
            },
        }
        if result is not None:
            self.sightlines["wingman_sightlines"] = {
                "request_id": result[0],
                "clear": result[1],
                "dcs_model_time_s": self.t_sim if t_sim is None else t_sim,
                "received_wall_clock_s": self.received_wall_clock_s,
            }


class _Miss(CertainDetection):
    def random(self) -> float:
        return 1.0


def _start(feeds: _SightlineFlight) -> WingbrainManager:
    manager = WingbrainManager(feeds, theatre=lambda: THEATRE, sightline_feeds=feeds)
    # Start the wingbrain without making an initial statistical draw.
    manager.poll(1, 0.0, now_sim=feeds.t_sim - 100)
    manager.wingbrains[0].perception = WingmanPerception(CertainDetection())
    return manager


def _tick(
    manager: WingbrainManager, feeds: _SightlineFlight, tick: int, mission: int = 1
) -> None:
    feeds.t_sim = 100.0 + tick
    manager.poll(mission, float(tick), now_sim=feeds.t_sim)


@pytest.mark.parametrize(("player_clear", "observations"), [(True, 1), (False, 0)])
def test_fresh_shared_los_at_radius_needs_no_independent_ray(
    player_clear: bool, observations: int
) -> None:
    feeds = _SightlineFlight()
    manager = _start(feeds)
    feeds.answer(player_clear=player_clear)
    _tick(manager, feeds, 1)
    assert not feeds.requests
    assert len(manager.wingbrains[0].belief.observations) == observations


@pytest.mark.parametrize("lead_altitude", [800.0, 800.1])
@pytest.mark.parametrize("answer", [True, False])
def test_defers_until_independent_answer_and_reuses_it_until_expiry(
    lead_altitude: float, answer: bool
) -> None:
    feeds = _SightlineFlight()
    feeds.lead_altitude = lead_altitude
    manager = _start(feeds)
    brain = manager.wingbrains[0]
    # Near: a stale player verdict cannot clear the shot. Far: a fresh player
    # verdict cannot block the independent answer.
    feeds.answer(player_clear=False, t_sim=97.0 if lead_altitude == 800.0 else 101.0)
    _tick(manager, feeds, 1)
    [(request_id, rays)] = feeds.requests
    [ray] = rays
    assert ray[:3] == pytest.approx((ray[3], ray[4] - 250, ray[5]))
    assert not brain.belief.observations
    feeds.answer(result=(request_id, [answer]), t_sim=102.0)
    brain.perception._rng = _Miss()
    _tick(manager, feeds, 2)
    if answer:
        [deferred] = brain.belief.observations.values()
        assert deferred.t_sim == 101.0
    else:
        assert not brain.belief.observations

    brain.perception._rng = CertainDetection()
    _tick(manager, feeds, 3)
    assert len(brain.belief.observations) == (2 if answer else 0)
    assert len(feeds.requests) == 1
    _tick(manager, feeds, 4)
    assert len(feeds.requests) == 2


def test_flare_fog_cap_uses_only_a_current_matched_sightline_batch() -> None:
    feeds = _SightlineFlight()
    feeds.lead_altitude = 900.0
    manager = _start(feeds)
    _tick(manager, feeds, 1)
    [(request_id, rays)] = feeds.requests
    feeds.answer(result=(request_id, [True] * len(rays)), t_sim=102.0)
    assert feeds.sightlines is not None
    feeds.sightlines["wingman_sightlines"]["fog_visibility_m"] = 230.0
    _tick(manager, feeds, 2)
    assert manager._sightlines is not None
    assert manager._sightlines.flare_visibility(102.0) == 230.0
    assert manager._sightlines.flare_visibility(120.0) is None


def test_statistical_miss_never_requests_los() -> None:
    feeds = _SightlineFlight()
    manager = _start(feeds)
    manager.wingbrains[0].perception = WingmanPerception(_Miss())
    _tick(manager, feeds, 1)
    assert not feeds.requests


@pytest.mark.parametrize(
    ("aircraft_type", "contact_altitude", "visible"),
    [
        ("Mi-24P", 150.0, False),
        ("unprofiled", 150.0, False),
        ("unprofiled", 250.0, True),
        ("profiled", 150.0, True),
    ],
)
def test_wingman_cockpit_mask_gates_sightlines_by_aircraft_type(
    monkeypatch: pytest.MonkeyPatch,
    aircraft_type: str,
    contact_altitude: float,
    visible: bool,
) -> None:
    monkeypatch.setitem(
        COCKPIT_MASKS,
        cockpit_station("profiled", "copilot"),
        OcclusionMask(breakpoints=((0.0, 45.0),), rear_cutoff_deg=100.0),
    )
    feeds = _SightlineFlight()
    feeds.roster = _roster(1, ("Two", aircraft_type, False))
    feeds.contact_altitude = contact_altitude
    manager = _start(feeds)
    _tick(manager, feeds, 1)
    assert not manager.wingbrains[0].belief.observations
    if visible:
        [(request, rays)] = feeds.requests
        assert len(rays) == 1
        feeds.answer(result=(request, [True]), t_sim=102.0)
        _tick(manager, feeds, 2)
        assert manager.wingbrains[0].belief.observations
    else:
        assert not feeds.requests


@pytest.mark.parametrize(
    ("sequence", "skew", "angles", "visible"),
    [
        (1, 0.0, (-0.35, 0.0), True),
        (1, 0.0, (0.0, 1.57), True),
        (2, 0.0, (-0.35, 0.0), False),
        (1, 3.0, (-0.35, 0.0), False),
        (1, 0.0, (-0.35, float("nan")), False),
    ],
)
def test_wingman_cockpit_mask_uses_only_current_valid_attitude(
    sequence: int, skew: float, angles: tuple[float, float], visible: bool
) -> None:
    class AttitudeFlight(_SightlineFlight):
        def get_unit_velocity_latest(self) -> dict[str, Any]:
            snapshot = super().get_unit_velocity_latest()
            assert snapshot is not None
            snapshot["dcs_model_time_s"] -= skew
            snapshot["wingman_attitude"] = {
                "sequence": sequence,
                "wingmen": {"Two": {"pitch_rad": angles[0], "bank_rad": angles[1]}},
            }
            return snapshot

    feeds = AttitudeFlight()
    feeds.contact_altitude = 150.0
    manager = _start(feeds)
    _tick(manager, feeds, 1)
    assert bool(feeds.requests) is visible


def test_mismatched_unknown_and_stale_answers_never_clear_a_draw() -> None:
    feeds = _SightlineFlight()
    manager = _start(feeds)
    _tick(manager, feeds, 1)
    request_id, _ = feeds.requests[0]
    feeds.answer(result=(request_id + 1, [True]), t_sim=102.0)
    _tick(manager, feeds, 2)
    assert len(feeds.requests) == 1
    feeds.answer(result=(request_id, [None]), t_sim=103.0)
    _tick(manager, feeds, 3)
    second, _ = feeds.requests[1]
    feeds.answer(result=(second, [True]), t_sim=107.0)
    _tick(manager, feeds, 7)
    assert len(feeds.requests) == 3
    assert not manager.wingbrains[0].belief.observations


def test_removed_target_and_new_mission_reject_old_answers() -> None:
    feeds = _SightlineFlight()
    manager = _start(feeds)
    _tick(manager, feeds, 1)
    request, _ = feeds.requests[0]
    feeds.units.pop("Contact")
    _tick(manager, feeds, 2)
    feeds.units["Contact"] = (12, 50.0)
    feeds.answer(result=(request, [True]), t_sim=103.0)
    _tick(manager, feeds, 3)
    assert not manager.wingbrains[0].belief.observations
    second, _ = feeds.requests[1]
    feeds.roster = _roster(2, ("Two", "Mi-24P", False))
    feeds.answer(result=(second, [True]), t_sim=104.0)
    _tick(manager, feeds, 4, mission=2)
    assert not manager.wingbrains[0].belief.observations


def test_fresh_player_block_overrides_pending_independent_clear() -> None:
    feeds = _SightlineFlight()
    manager = _start(feeds)
    _tick(manager, feeds, 1)
    request, _ = feeds.requests[0]
    feeds.answer(player_clear=False, result=(request, [True]), t_sim=102.0)
    _tick(manager, feeds, 2)
    assert not manager.wingbrains[0].belief.observations
    assert len(feeds.requests) == 1


class _ManyTargets(_SightlineFlight):
    def get_world_objects_latest(self) -> dict[str, Any]:
        snapshot = super().get_world_objects_latest()
        template = next(
            obj for obj in snapshot["objects"] if obj["unit_name"] == "Contact"
        )
        x, z = wgs84_to_dcs(THEATRE, template["lat_deg"], template["lon_deg"])
        for index in range(1, 21):
            lat, lon = dcs_to_wgs84(THEATRE, x + index * 10, z)
            snapshot["objects"].append(
                {
                    **template,
                    "object_id": 100 + index,
                    "unit_name": f"Target {index}",
                    "lat_deg": lat,
                    "lon_deg": lon,
                }
            )
        return snapshot


def test_each_observer_gets_its_own_budget_and_verdicts() -> None:
    feeds = _ManyTargets()
    feeds.roster = _roster(1, ("Two", "Mi-24P", False), ("Three", "Mi-24P", False))
    feeds.units["Three"] = (11, 40.0)
    manager = _start(feeds)
    two, three = manager.wingbrains
    three.perception = WingmanPerception(CertainDetection())
    _tick(manager, feeds, 1)
    [(request_id, rays)] = feeds.requests
    assert len(rays) == 12
    assert rays[:6] == rays[6:]
    feeds.answer(result=(request_id, [True] * 6 + [False] * 6), t_sim=102.0)
    _tick(manager, feeds, 2)
    assert len(two.belief.observations) == 6
    assert not three.belief.observations


@pytest.mark.parametrize("ambiguity", ["player position", "unit name"])
def test_ambiguous_snapshot_uses_independent_sightline(ambiguity: str) -> None:
    class AmbiguousVision(_SightlineFlight):
        def get_world_objects_latest(self) -> dict[str, Any]:
            snapshot = super().get_world_objects_latest()
            name = "Lead" if ambiguity == "player position" else "Contact"
            duplicate = next(
                obj for obj in snapshot["objects"] if obj["unit_name"] == name
            )
            snapshot["objects"].append(
                {**duplicate, "object_id": 999, "lat_deg": 45.0, "lon_deg": 40.0}
            )
            return snapshot

    feeds = AmbiguousVision()
    manager = _start(feeds)
    feeds.answer(player_clear=True)
    _tick(manager, feeds, 1)
    assert not manager.wingbrains[0].belief.observations
    [(_, rays)] = feeds.requests
    assert len(rays) == 1


def test_saturated_unknown_batches_rotate_through_all_candidates() -> None:
    feeds = _ManyTargets()
    manager = _start(feeds)
    _tick(manager, feeds, 1)
    first, first_rays = feeds.requests[0]
    feeds.answer(result=(first, [None] * 12), t_sim=102.0)
    _tick(manager, feeds, 2)
    second, second_rays = feeds.requests[1]
    feeds.answer(result=(second, [None] * 12), t_sim=103.0)
    _tick(manager, feeds, 3)
    assert all(len(rays) == 12 for _, rays in feeds.requests)
    assert len(set(first_rays) | set(second_rays)) == 21
    assert not manager.wingbrains[0].belief.observations


@pytest.mark.parametrize("reply_in_current_mission", [True, False])
def test_retained_reply_uses_its_own_timestamps(reply_in_current_mission: bool) -> None:
    feeds = _SightlineFlight()
    assert feeds.roster is not None
    feeds.roster["received_wall_clock_s"] = 5.0
    feeds.received_wall_clock_s = 10.0
    manager = _start(feeds)
    _tick(manager, feeds, 1)
    [(request_id, _)] = feeds.requests
    feeds.answer(result=(request_id, [True]), t_sim=102.0)
    assert feeds.sightlines is not None
    feeds.sightlines["dcs_model_time_s"] = 104.0
    if not reply_in_current_mission:
        feeds.sightlines["wingman_sightlines"]["received_wall_clock_s"] = 4.0
    _tick(manager, feeds, 3)
    observations = manager.wingbrains[0].belief.observations
    assert [item.t_sim for item in observations.values()] == (
        [101.0] if reply_in_current_mission else []
    )
