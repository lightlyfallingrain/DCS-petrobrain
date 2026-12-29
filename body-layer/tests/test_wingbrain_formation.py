"""Formation selection and paired steering through the shipped radio rules."""

from __future__ import annotations

import pytest
from test_wingbrain_radio import _M_PER_DEG_LAT, PlayerFeeds, Radio, _manager, _poll

from rules.loader import DEFAULT_RULES_DIR
from wingbrain.formation import follow_goal, supports_shape
from wingbrain.manager import WINGBRAIN_TICK_S
from wingbrain.radio_client import RadioCommand
from wingbrain.triggers import WINGMAN_SEPARATED
from wingbrain.wingbrain import SEPARATED_M


def _heading(flight: Radio) -> None:
    flight.radio.receive(
        RadioCommand(
            "Three, heading 320",
            "wingman_heading",
            {"heading_deg": 320},
            frozenset({3}),
            addressee=3,
            four_heard=True,
        )
    )


def _rejoin(flight: Radio) -> None:
    flight.radio.receive(
        RadioCommand(
            "Three, rejoin formation",
            "wingman_rejoin",
            None,
            frozenset({3}),
            addressee=3,
            four_heard=True,
        )
    )


def test_wingbrain_formation_keeps_four_with_three(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 2)
    feeds = PlayerFeeds()
    manager = _manager(feeds, "Two", "Three", "Four")
    flight = Radio(DEFAULT_RULES_DIR, manager)
    assert feeds.roster is not None
    feeds.roster["category"] = "helicopter"
    now = _poll(manager, 0.0, ticks=2)
    two, three, four = manager.wingbrains
    assert two.goal is not None and two.goal.leader == 1
    assert three.goal is not None and three.goal.leader == 1
    assert four.goal is not None and four.goal.leader == 3
    two_id, four_id = two.goal_id, four.goal_id

    _heading(flight)
    now = _poll(manager, now)
    assert three.goal is not None and three.goal.kind == "fly"
    assert four.goal_id == four_id
    assert two.goal_id == two_id

    flight.radio.receive(
        RadioCommand(
            "Flight, formation wedge spread",
            "wingman_formation",
            {"formation": "wedge:spread"},
            frozenset({2, 3, 4}),
            addressee="flight",
        )
    )
    now = _poll(manager, now)
    assert four.goal is not None and four.goal.right_m == 600
    assert four.goal_id != four_id
    assert three.goal is not None and three.goal.kind == "fly"
    assert any(
        "Requested wedge formation, spread spacing." in line for line in flight.said
    )
    spread_id = four.goal_id
    assert not manager.request_formation("finger four")
    now = _poll(manager, now)
    assert four.goal_id == spread_id

    _rejoin(flight)
    _poll(manager, now)
    assert three.goal is not None and three.goal.leader == 1
    assert four.goal is not None and four.goal.leader == 3
    assert four.goal_id == spread_id


def test_native_comparison_sends_steering_only_to_three(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 1)
    feeds = PlayerFeeds()
    manager = _manager(feeds, "Two", "Three", "Four")
    flight = Radio(DEFAULT_RULES_DIR, manager)
    now = _poll(manager, 0.0)
    _heading(flight)
    _poll(manager, now + WINGBRAIN_TICK_S)
    assert {(message["number"], message["kind"]) for message in feeds.sent} == {
        (3, "fly")
    }


@pytest.mark.parametrize(
    ("category", "shapes"),
    [
        (
            "airplane",
            (
                "line abreast",
                "trail",
                "wedge",
                "echelon right",
                "echelon left",
                "finger four",
                "spread four",
            ),
        ),
        (
            "helicopter",
            (
                "wedge",
                "echelon right",
                "echelon left",
                "front right",
                "front left",
                "column",
            ),
        ),
    ],
)
def test_supported_shapes_have_separate_slots_at_all_spacings(
    category: str, shapes: tuple[str, ...]
) -> None:
    for shape in shapes:
        assert supports_shape(category, shape)
        previous = 0
        for spacing in ("tight", "normal", "spread"):
            second, third, fourth = (follow_goal(n, shape, spacing) for n in (2, 3, 4))
            assert all(
                goal.forward_m is not None and goal.right_m is not None
                for goal in (second, third, fourth)
            )
            first_slot = (0, 0)
            second_slot = (second.forward_m or 0, second.right_m or 0)
            third_slot = (third.forward_m or 0, third.right_m or 0)
            fourth_slot = (
                third_slot[0] + (fourth.forward_m or 0),
                third_slot[1] + (fourth.right_m or 0),
            )
            assert len({first_slot, second_slot, third_slot, fourth_slot}) == 4
            displacement = abs(fourth.forward_m or 0) + abs(fourth.right_m or 0)
            assert displacement > previous
            previous = displacement


def test_formation_warns_and_rearms_except_for_detached_four(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 2)
    feeds = PlayerFeeds()
    manager = _manager(feeds, "Two", "Three", "Four")
    flight = Radio(DEFAULT_RULES_DIR, manager)
    now = _poll(manager, 0.0, ticks=2)
    manager.take_triggers()

    distant_lat = 42.0 + (SEPARATED_M + 200) / _M_PER_DEG_LAT
    feeds.player_lat = distant_lat
    now = _poll(manager, now, ticks=2)
    assert manager.take_triggers() == [(WINGMAN_SEPARATED, n) for n in (2, 3, 4)]
    now = _poll(manager, now, ticks=2)
    assert manager.take_triggers() == []

    feeds.player_lat = 42.0
    now = _poll(manager, now, ticks=2)
    feeds.player_lat = distant_lat
    now = _poll(manager, now, ticks=2)
    assert manager.take_triggers() == [(WINGMAN_SEPARATED, n) for n in (2, 3, 4)]

    feeds.player_lat = 42.0
    now = _poll(manager, now, ticks=2)
    _heading(flight)
    feeds.player_lat = distant_lat
    now = _poll(manager, now, ticks=2)
    assert manager.take_triggers() == [(WINGMAN_SEPARATED, 2)]

    _rejoin(flight)
    _poll(manager, now, ticks=2)
    assert manager.take_triggers() == [(WINGMAN_SEPARATED, n) for n in (3, 4)]
