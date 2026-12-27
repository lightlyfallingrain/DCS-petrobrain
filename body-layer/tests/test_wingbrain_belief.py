"""Wingbrain-owned estimates through the real mission poll."""

from __future__ import annotations

import random
from dataclasses import replace
from typing import Any

import pytest
from test_wingbrain_lifecycle import FakeFeeds, _roster

from belief.contacts import ContactStore
from belief.percept import percept_of
from dcs_coords import dcs_to_wgs84, wgs84_to_dcs
from perception.association import WorldObjectCandidate
from perception.object_model import DEFAULT_OP_CLASS
from perception.source import SOURCE_WINGMAN_VISUAL, OwnshipState
from perception.wingman_source import WingmanPerception, _type_thresholds
from wingbrain.manager import WINGBRAIN_TICK_S, WingbrainManager

THEATRE = "Caucasus"


class VisionFeeds(FakeFeeds):
    def get_world_objects_latest(self) -> dict[str, Any]:
        snapshot = super().get_world_objects_latest()
        assert snapshot is not None
        x, z = wgs84_to_dcs(THEATRE, 42.0, 41.0)
        positions = {
            "Two": (x, z),
            "Three": (x, z - 20_000),
            "Contact": (x, z + 250),
        }
        for obj in snapshot["objects"]:
            obj["lat_deg"], obj["lon_deg"] = dcs_to_wgs84(
                THEATRE, *positions[obj["unit_name"]]
            )
            if obj["unit_name"] == "Contact":
                obj.update(object_type="T-72B", category=2)
        return snapshot


def test_wingmen_build_separate_estimates_from_one_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    feeds = VisionFeeds()
    manager = WingbrainManager(feeds, theatre=lambda: THEATRE)
    feeds.roster = _roster(1, ("Two", "Mi-24P", False), ("Three", "Mi-24P", False))
    feeds.units = {"Two": (10, 40.0), "Three": (11, 40.0), "Contact": (12, 50.0)}
    player = ContactStore()
    manager.poll(1, 0.0, now_sim=0.0)
    two, three = manager.wingbrains
    two.perception = WingmanPerception(random.Random(1))
    three.perception = WingmanPerception(random.Random(1))
    assert two.belief is not three.belief
    assert [entry["belief_contacts"] for entry in manager.view] == [0, 0]

    original = WorldObjectCandidate.from_dict
    decoded: list[int] = []

    def decode(obj: dict[str, Any], *, theatre: str) -> WorldObjectCandidate:
        decoded.append(obj["object_id"])
        return original(obj, theatre=theatre)

    monkeypatch.setattr(WorldObjectCandidate, "from_dict", staticmethod(decode))
    manager.poll(1, WINGBRAIN_TICK_S, now_sim=feeds.t_sim)
    assert decoded == [10, 11, 12]
    assert [entry["belief_contacts"] for entry in manager.view] == [1, 0]
    [contact] = two.belief.contacts
    [observation] = two.belief.observations.values()
    assert not player.contacts
    assert observation.source == SOURCE_WINGMAN_VISUAL
    assert observation.position_uncertainty is not None
    assert observation.derived_world_position is None
    assert observation.range_m != pytest.approx(250)
    assert two.target_objects(contact.id) == {12}
    assert three.target_objects(contact.id) == set()

    manager.poll(1, 2 * WINGBRAIN_TICK_S, now_sim=feeds.t_sim)
    assert decoded == [10, 11, 12]
    assert list(two.belief.observations) == [observation.id]

    feeds.roster = _roster(2, ("Two", "Mi-24P", False), ("Three", "Mi-24P", False))
    feeds.roster["received_wall_clock_s"] = 1.0
    manager.poll(2, 3 * WINGBRAIN_TICK_S, now_sim=feeds.t_sim)
    replacement, _ = manager.wingbrains
    assert replacement is not two
    assert not replacement.belief.contacts
    assert decoded == [10, 11, 12]


class CertainDetection(random.Random):
    def random(self) -> float:
        return 0.0

    def gauss(self, mu: float = 0.0, sigma: float = 1.0) -> float:
        return mu + sigma


def test_wingman_scan_preserves_opaque_continuity_and_tier_limits() -> None:
    source = WingmanPerception(CertainDetection())
    ownship = OwnshipState(t_sim=10.0, x=0.0, z=0.0, alt_m=0.0, heading_true_deg=0.0)
    presence, class_range, _, _ = _type_thresholds("T-72B")
    candidate = WorldObjectCandidate(
        object_id=345678,
        object_type="T-72B",
        x=(presence + class_range) / 2,
        z=0.0,
        alt_m=0.0,
        is_ownship=False,
    )
    [first] = source.scan(ownship, 8, (candidate,), wall_time=1000.0)
    assert first.classification_raw == DEFAULT_OP_CLASS
    assert first.classification_level == 1
    assert str(candidate.object_id) not in first.id
    assert first.derived_world_position is None
    assert first.relative_direction is None
    assert first.surface_alt_m is None
    assert percept_of(first).position_uncertainty is not None
    assert not source.scan(ownship, 8, (candidate,), wall_time=1001.0)
    assert not source.scan(replace(ownship, t_sim=9.0), 8, (candidate,), 1002.0)

    [second] = source.scan(replace(ownship, t_sim=11.0), 8, (candidate,), 1003.0)
    assert second.continues_observation_id == first.id
    assert source.object_ids_for([second.id]) == {candidate.object_id}
    assert source.object_ids_for([first.id]) == set()
    store = ContactStore()
    [initial] = store.ingest([first], first.t_sim)
    [updated] = store.ingest([second], second.t_sim)
    assert initial.id == updated.id


def test_off_axis_glance_has_shorter_presence_range() -> None:
    ownship = OwnshipState(t_sim=10.0, x=0.0, z=0.0, alt_m=0.0, heading_true_deg=0.0)
    presence, _, _, _ = _type_thresholds("T-72B")
    far = WorldObjectCandidate(
        object_id=12,
        object_type="T-72B",
        x=presence * 0.9,
        z=0.0,
        alt_m=0.0,
        is_ownship=False,
    )
    off_axis = replace(ownship, heading_true_deg=-30.0)
    near = replace(far, x=presence * 0.5)
    assert WingmanPerception(CertainDetection()).scan(ownship, 8, (far,), 1000.0)
    assert not WingmanPerception(CertainDetection()).scan(off_axis, 8, (far,), 1000.0)
    assert WingmanPerception(CertainDetection()).scan(off_axis, 8, (near,), 1000.0)
