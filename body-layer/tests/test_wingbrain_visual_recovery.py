"""Formation admission through real manager polling and the checked radio-rule seam."""

from __future__ import annotations

from collections.abc import Sequence

import pytest
from test_wingbrain_lifecycle import FakeFeeds, _roster

from perception.wingman_source import VisualSighting, _AircraftSighting
from wingbrain.commands import WingmanCommand
from wingbrain.formation_recovery import CAPTURE_DWELL_S, SlotCapture, grid_offset
from wingbrain.lead_vision import LeadVision
from wingbrain.manager import WingbrainManager, _absolute_slot
from wingbrain.triggers import WINGMAN_NO_VISUAL, WINGMAN_RECOVERY_UPDATE

_Ray = tuple[float, float, float, float, float, float]


class RecoveryFlight(FakeFeeds):
    def __init__(self) -> None:
        super().__init__()
        roster = _roster(
            11,
            ("Two", "Mi-24P", False),
            ("Three", "Mi-24P", False),
            ("Four", "Mi-24P", False),
        )
        self.units = {
            "Lead": (1, 50.0),
            "Two": (2, 50.0),
            "Three": (3, 50.0),
            "Four": (4, 50.0),
        }
        for member in roster["members"]:
            member["unit_id"] = member["number"]
        roster.update(player_unit_id=1, category="helicopter")
        self.roster = roster

    def get_wingman_sightlines_latest(self) -> None:
        return None

    def post_wingman_sightlines(self, request_id: int, rays: Sequence[_Ray]) -> None:
        return None


@pytest.fixture
def flight(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[RecoveryFlight, WingbrainManager, set[int]]:
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 1)
    feeds = RecoveryFlight()
    manager = WingbrainManager(feeds, theatre=lambda: "Caucasus", sightline_feeds=feeds)
    identified: set[int] = set()

    def update(
        self: LeadVision,
        perception: object,
        lead_id: int,
        now_sim: float,
        **kwargs: object,
    ) -> VisualSighting | None:
        if lead_id not in identified:
            return None
        return VisualSighting(
            t_sim=now_sim, x=2000.0, z=1000.0, alt_m=300.0, sigma_m=10.0, optic="eye"
        )

    monkeypatch.setattr(LeadVision, "update", update)
    return feeds, manager, identified


def _poll(feeds: RecoveryFlight, manager: WingbrainManager) -> list[tuple[str, int]]:
    feeds.t_sim += 1.0
    manager.poll(11, feeds.t_sim, now_sim=feeds.t_sim)
    return manager.take_triggers()


def test_follow_is_never_sent_until_own_visual(
    flight: tuple[RecoveryFlight, WingbrainManager, set[int]],
) -> None:
    feeds, manager, identified = flight
    initial = _poll(feeds, manager) + _poll(feeds, manager)
    assert sorted(
        number for trigger, number in initial if trigger == WINGMAN_NO_VISUAL
    ) == [2, 3, 4]
    assert all(row["kind"] == "recover_to" for row in feeds.sent)
    assert all(trigger != WINGMAN_NO_VISUAL for trigger, _ in _poll(feeds, manager))
    before = len(feeds.sent)
    assert manager.submit({"kind": "rejoin", "number": 2})["ok"]
    _poll(feeds, manager)
    assert all(row["kind"] not in ("rejoin", "follow") for row in feeds.sent[before:])
    identified.add(1)
    _poll(feeds, manager)
    assert any(
        row["number"] == 2
        and row["kind"] == "follow"
        and row["visual_required"] is True
        for row in feeds.sent[before:]
    )
    before = len(feeds.sent)
    identified.clear()
    assert (WINGMAN_NO_VISUAL, 2) in _poll(feeds, manager)
    assert all(row["kind"] != "follow" for row in feeds.sent[before:])
    manager.shutdown()
    assert any(row["kind"] == "rejoin" for row in feeds.sent[before:])


def test_four_handoff_respects_settled_formation(
    flight: tuple[RecoveryFlight, WingbrainManager, set[int]],
) -> None:
    feeds, manager, identified = flight
    _poll(feeds, manager)
    _poll(feeds, manager)
    episode = manager.recovery_status(4, feeds.t_sim)["episode"]
    assert isinstance(episode, int)
    assert manager.recovery_action(4, "fallback", feeds.t_sim, episode=episode)
    identified.update({1, 3})
    assert (WINGMAN_RECOVERY_UPDATE, 4) in _poll(feeds, manager)
    assert not manager.recovery_action(4, "handoff", feeds.t_sim, episode=episode)
    four = manager.wingbrains[2]
    recovery = manager._recovery[four]
    recovery.own_capture.established = True
    assert not manager.recovery_action(
        4, "handoff", feeds.t_sim, episode=recovery.episode
    )
    recovery.three_capture.established = True
    assert manager.recovery_action(4, "handoff", feeds.t_sim, episode=recovery.episode)
    _poll(feeds, manager)
    assert (
        four.goal is not None and four.goal.kind == "follow" and four.goal.leader == 3
    )


@pytest.mark.parametrize("temporary_lead", [1, 2])
@pytest.mark.parametrize("established", [False, True])
def test_four_associates_three_without_losing_handoff_wait(
    monkeypatch: pytest.MonkeyPatch, established: bool, temporary_lead: int
) -> None:
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 1)
    feeds = RecoveryFlight()
    manager = WingbrainManager(feeds, theatre=lambda: "Caucasus", sightline_feeds=feeds)
    _poll(feeds, manager)
    _poll(feeds, manager)
    four = manager.wingbrains[2]
    state = four.state
    assert state is not None and state.x_m is not None and state.z_m is not None
    heading = state.heading_true_rad + (state.grid_north_rad or 0.0)
    lead_slot = _absolute_slot(temporary_lead, manager._formation)
    offset = grid_offset(
        _absolute_slot(4, manager._formation), heading, origin=lead_slot
    )
    lead_position = (state.x_m - offset[0], state.z_m - offset[1])
    three_offset = grid_offset(
        _absolute_slot(3, manager._formation), heading, origin=lead_slot
    )
    settled = (lead_position[0] + three_offset[0], lead_position[1] + three_offset[1])
    approaching = (settled[0] + 240.0, settled[1])

    # Inject independently acquired looks at the perception boundary while
    # retaining real sight freshness, identity association and manager polling.
    monkeypatch.setattr(four.perception, "scan", lambda *args, **kwargs: [])

    def observe(*looks: tuple[int, tuple[float, float]]) -> list[tuple[str, int]]:
        four.perception._aircraft = {
            unit: _AircraftSighting(
                (str(unit), "Mi-24P", unit == 1),
                VisualSighting(feeds.t_sim + 1.0, *point, 300.0, 10.0, "unaided"),
                True,
            )
            for unit, point in looks
        }
        return _poll(feeds, manager)

    if established:
        observe((3, approaching))
        assert manager.recovery_status(4, feeds.t_sim)["visual"] is True
        observe()
    prior = manager._recovery[four].vision
    operation = "fallback" if temporary_lead == 1 else "fallback_two"
    assert manager.recovery_action(4, operation, feeds.t_sim)
    assert manager._recovery[four].lead == (temporary_lead, temporary_lead)
    assert manager._recovery[four].three_vision is prior
    observe((temporary_lead, lead_position))

    if established:
        for _ in range(int(CAPTURE_DWELL_S) + 1):
            observe((temporary_lead, lead_position))
    assert manager.recovery_status(4, feeds.t_sim)["established"] is established
    observe((temporary_lead, lead_position), (3, approaching), (99, approaching))
    assert manager.recovery_status(4, feeds.t_sim)["three_visual"] is False
    events = observe((temporary_lead, lead_position), (3, approaching))
    assert manager.recovery_status(4, feeds.t_sim)["three_visual"] is True
    if established:
        assert (WINGMAN_RECOVERY_UPDATE, 4) not in events
        assert not manager.recovery_action(4, "handoff", feeds.t_sim)
        observe((3, approaching))
        assert manager.recovery_status(4, feeds.t_sim)["established"] is True
        assert not manager.recovery_action(4, "handoff", feeds.t_sim)
        for index in range(1, 5):
            observe(
                (temporary_lead, lead_position),
                (3, (approaching[0] - 60.0 * index, settled[1])),
            )
        for _ in range(int(CAPTURE_DWELL_S) + 2):
            observe((temporary_lead, lead_position), (3, settled))
        assert manager.recovery_status(4, feeds.t_sim)["three_established"] is True
    else:
        assert (WINGMAN_RECOVERY_UPDATE, 4) in events

    tracker = manager._recovery[four].three_vision
    assert manager.recovery_action(4, "handoff", feeds.t_sim)
    assert manager._recovery[four].vision is tracker
    observe(
        (temporary_lead, lead_position), (3, settled if established else approaching)
    )
    assert (
        four.goal is not None and four.goal.kind == "follow" and four.goal.leader == 3
    )


def test_rendezvous_is_held_until_visual_at_point_or_recall(
    flight: tuple[RecoveryFlight, WingbrainManager, set[int]],
) -> None:
    feeds, manager, identified = flight
    _poll(feeds, manager)
    _poll(feeds, manager)
    assert not any(row["kind"] == "rendezvous" for row in feeds.sent)
    assert manager.recovery_action(2, "rendezvous", feeds.t_sim, x=1000, z=2000)
    identified.add(1)
    _poll(feeds, manager)
    two = manager.wingbrains[0]
    assert two.goal is not None and two.goal.kind == "rendezvous"
    assert manager.recovery_action(2, "recall", feeds.t_sim, x=2000, z=1000)
    _poll(feeds, manager)
    assert two.goal is not None and two.goal.kind == "follow"


def test_shutdown_releases_guidance_even_with_pending_guarded_rejoin(
    flight: tuple[RecoveryFlight, WingbrainManager, set[int]],
) -> None:
    feeds, manager, identified = flight
    identified.add(1)
    _poll(feeds, manager)
    _poll(feeds, manager)
    brain = manager.wingbrains[0]
    assert brain.goal is not None and brain.goal.kind == "follow"
    assert brain.command(WingmanCommand(kind="rejoin"), feeds.t_sim)
    before = len(feeds.sent)
    manager.shutdown()
    assert any(
        item["kind"] == "rejoin" and item["number"] == 2 for item in feeds.sent[before:]
    )


def test_missing_sightline_transport_keeps_gate_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 1)
    feeds = RecoveryFlight()
    manager = WingbrainManager(feeds, theatre=lambda: "Caucasus")
    _poll(feeds, manager)
    _poll(feeds, manager)
    assert feeds.sent
    assert {row["kind"] for row in feeds.sent} == {"recover_to"}
    assert manager.recovery_status(2, feeds.t_sim)["visual"] is False


def test_slot_capture_needs_stable_distinct_observations() -> None:
    capture = SlotCapture()
    slot = (0.0, 100.0)
    assert not capture.observe(100.0, slot, slot)
    assert not capture.observe(101.0, slot, slot)
    assert not capture.observe(101.0, slot, slot)
    assert capture.observe(101.0 + CAPTURE_DWELL_S, slot, slot)
    assert not capture.observe(102.0 + CAPTURE_DWELL_S, (1000.0, 0.0), slot)


def test_temporary_two_requires_live_two_and_explicit_two_stays_assigned(
    flight: tuple[RecoveryFlight, WingbrainManager, set[int]],
) -> None:
    feeds, manager, identified = flight
    _poll(feeds, manager)
    _poll(feeds, manager)
    two, _, four = manager.wingbrains
    two.gone = True
    assert not manager.recovery_action(4, "fallback_two", feeds.t_sim)
    two.gone = False
    assignment = {"wingman": 4, "kind": "flight_number", "id": 2}
    assert manager.formation_rule(
        "set_lead", assignment, 11, feeds.t_sim, frozenset({4})
    )["ok"]
    identified.update({2, 3})
    _poll(feeds, manager)
    assert manager._recovery[four].temporary_lead is None
    assert not manager.recovery_action(4, "handoff", feeds.t_sim)
    assert (
        four.goal is not None
        and four.goal.kind == "follow"
        and four.goal.lead_slot == 2
    )
