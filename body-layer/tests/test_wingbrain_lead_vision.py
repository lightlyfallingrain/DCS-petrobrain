"""Observer-local aircraft association and signal flare perception."""

from __future__ import annotations

from dataclasses import replace

import pytest
from test_wingbrain_optics import _Centered, _ownship
from test_wingbrain_sightlines import _SightlineFlight

from perception.association import WorldObjectCandidate
from perception.geometry import GeoPosition
from perception.optics import SIGHT_NARROW_OPTIC
from perception.wingman_source import (
    FLARE_LIFETIME_S,
    LEAD_SIGHT_MAX_AGE_S,
    ModeledFlare,
    Sightline,
    WingmanPerception,
    _Look,
)
from wingbrain.lead_vision import LeadVision
from wingbrain.sightlines import MAX_RAYS, WingmanSightlines


def _aircraft(
    object_id: int = 20, x: float = 300.0, *, player: bool = True
) -> WorldObjectCandidate:
    return WorldObjectCandidate(
        object_id=object_id,
        object_type="Mi-24P",
        x=x,
        z=0.0,
        alt_m=0.0,
        is_ownship=player,
        is_surface=False,
    )


def test_player_lead_needs_scoped_independent_look_and_stays_out_of_belief() -> None:
    sensor = WingmanPerception(_Centered())
    observer, player = _ownship(), _aircraft()
    assignment = frozenset({player.object_id})
    assert sensor.scan(observer, 8, (player,), 0.0) == []
    assert (
        sensor.scan(
            replace(observer, t_sim=1),
            8,
            (player,),
            1.0,
            lambda *_: Sightline.CLEAR,
            lead_ids=assignment,
        )
        == []
    )
    assert sensor.lead_sighting(player.object_id, 1) is None

    rays: list[float | None] = []

    def independent(*args: object) -> Sightline:
        timestamp = args[-1]
        assert timestamp is None or isinstance(timestamp, float | int)
        rays.append(timestamp)
        return Sightline.WAITING if timestamp is None else Sightline.CLEAR

    assert (
        sensor.scan(
            replace(observer, t_sim=2),
            8,
            (player,),
            2.0,
            lead_ids=assignment,
            lead_sightline=independent,
        )
        == []
    )
    assert sensor.lead_sighting(player.object_id, 2) is None
    assert (
        sensor.scan(
            replace(observer, t_sim=2.2),
            8,
            (player,),
            2.2,
            lead_ids=assignment,
            lead_sightline=independent,
        )
        == []
    )
    result = LeadVision().update(sensor, player.object_id, 2.2)
    assert result is not None
    assert (result.x, result.z, result.t_sim) == pytest.approx((300, 0, 2))
    assert rays == [None, 2]
    assert sensor.lead_sighting(player.object_id, 3 + LEAD_SIGHT_MAX_AGE_S) is None


def test_unique_perceived_track_needed_before_private_identity_match() -> None:
    sensor = WingmanPerception(_Centered())
    observer, player = _ownship(), _aircraft()
    distractor = _aircraft(21, 850.0, player=False)
    sensor.scan(
        observer,
        8,
        (player, distractor),
        0.0,
        lambda *_: Sightline.CLEAR,
        lead_ids=frozenset({player.object_id}),
        lead_sightline=lambda *_: Sightline.CLEAR,
    )
    tracker = LeadVision()
    assert tracker.update(sensor, player.object_id, 0.0) is None
    assert tracker.update(sensor, player.object_id, 0.0, expected=(850, 0)) is None
    result = tracker.update(sensor, player.object_id, 0.0, expected=(300, 0))
    assert result is not None and result.optic == "unaided"
    # A missing snapshot ends the sighting before another ID may reuse it.
    sensor.invalidate_lead_sightings()
    assert tracker.update(sensor, player.object_id, 0.1) is None


def test_specialized_sight_cannot_establish_lead_visual(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sensor = WingmanPerception(_Centered())
    aircraft = _aircraft(player=False)
    monkeypatch.setattr(sensor, "_next_look", lambda *_: _Look(SIGHT_NARROW_OPTIC))
    assert sensor.scan(
        _ownship(),
        8,
        (aircraft,),
        0.0,
        lambda *_: Sightline.CLEAR,
        lead_ids=frozenset({aircraft.object_id}),
        lead_sightline=lambda *_: Sightline.CLEAR,
    )
    assert sensor.lead_sighting(aircraft.object_id, 0.0) is None


def test_same_type_id_reuse_does_not_keep_old_sighting() -> None:
    sensor = WingmanPerception(_Centered())
    observer, player = _ownship(), replace(_aircraft(), unit_name="Original")
    lead = frozenset({player.object_id})
    sensor.scan(
        observer,
        8,
        (player,),
        0.0,
        lead_ids=lead,
        lead_sightline=lambda *_: Sightline.CLEAR,
    )
    assert sensor.lead_sighting(player.object_id, 0.0) is not None
    sensor.scan(
        replace(observer, t_sim=0.1),
        8,
        (replace(player, unit_name="Replacement"),),
        0.1,
        lead_ids=lead,
        lead_sightline=lambda *_: Sightline.CLEAR,
    )
    assert sensor.lead_sighting(player.object_id, 0.1) is None


@pytest.mark.parametrize(
    ("verdict", "weather", "x", "seen"),
    [
        (Sightline.CLEAR, 500.0, 300.0, True),
        (Sightline.BLOCKED, 500.0, 300.0, False),
        (Sightline.UNKNOWN, 500.0, 300.0, False),
        (Sightline.CLEAR, 100.0, 300.0, False),
        (Sightline.CLEAR, 500.0, -300.0, False),
    ],
)
def test_modeled_flare_requires_observer_look_weather_and_los(
    verdict: Sightline, weather: float, x: float, seen: bool
) -> None:
    sensor = WingmanPerception(_Centered())
    observer = _ownship()
    flare = ModeledFlare(1, "green", x, 0, 0, 0)
    assert (
        sensor.scan(
            observer,
            8,
            (),
            0.0,
            flares=(flare,),
            point_sightline=lambda *_: verdict,
            flare_visibility_m=weather,
        )
        == []
    )
    assert (sensor.flare_sighting(0.0, "green") is not None) is seen
    assert sensor.flare_sighting(0.0, "red") is None
    assert LeadVision().update(sensor, 20, 0.0) is None
    assert sensor.flare_sighting(FLARE_LIFETIME_S + 1, "green") is None


def test_matching_color_is_ambiguous_with_two_current_sightings() -> None:
    sensor = WingmanPerception(_Centered())
    a = ModeledFlare(1, "green", 300, 0, 0, 0)
    b = ModeledFlare(2, "green", 300, 100, 0, 0)
    sensor.scan(
        _ownship(),
        8,
        (),
        0.0,
        flares=(a, b),
        point_sightline=lambda *_: Sightline.CLEAR,
    )
    assert sensor.flare_sighting(0.0, "green") is None


def test_flare_point_rays_share_regular_budget_and_receive_deferred_answer() -> None:
    feeds = _SightlineFlight()
    service = WingmanSightlines(feeds)
    observer = object()
    ownship = _ownship()
    own_candidate, player = _aircraft(8, 0.0, player=False), _aircraft()
    candidates = (own_candidate, player)
    world = {"objects": [{"object_id": 8, "unit_name": "Two"}]}
    service.begin(world, candidates, 0.0, None, (observer,), (observer,))
    assert (
        service.check(observer, ownship, 8, player, None, independent=True)
        is Sightline.WAITING
    )
    point = GeoPosition(300.0, 0.0, 10.0)
    for key in range(MAX_RAYS - 1):
        assert (
            service.check_point(observer, ownship, 8, key, point, None)
            is Sightline.WAITING
        )
    assert (
        service.check_point(observer, ownship, 8, MAX_RAYS, point, None)
        is Sightline.UNKNOWN
    )
    service.send()
    [(request_id, rays)] = feeds.requests
    assert len(rays) == MAX_RAYS
    feeds.answer(result=(request_id, [True] * MAX_RAYS), t_sim=1.0)
    service.begin(world, candidates, 1.0, None, (observer,), (observer,))
    assert (
        service.check_point(observer, replace(ownship, t_sim=1.0), 8, 0, point, 0.0)
        is Sightline.CLEAR
    )
