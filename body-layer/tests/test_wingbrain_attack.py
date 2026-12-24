"""WB-6 wingman attack control in body-layer (`plans/wb-6-attack/plan.md`),
DCS World video game add-on: the `attack` command through
`WingbrainManager.submit`, the goal message, the weapon order and the end of
an attack when the target burns, dies or disappears -- never on time."""

from __future__ import annotations

from typing import Any

import pytest
from test_wingbrain_flight_control import _manager, _tick
from test_wingbrain_lifecycle import FakeFeeds

from perception.emitters import FIRE_LIFE_FRACTION_MAX
from wingbrain.commands import DEFAULT_WEAPON_ORDER, WingmanCommandError
from wingbrain.manager import WingbrainManager
from wingbrain.wingbrain import WINGMAN_GONE_AFTER_S


@pytest.fixture
def feeds() -> FakeFeeds:
    return FakeFeeds()


def _attacking(feeds: FakeFeeds, **command: Any) -> WingbrainManager:
    manager = _manager(feeds, "Two")
    feeds.units["Tank"] = (50, 50.0)
    manager.submit({"kind": "attack", "target": "Tank", **command})
    manager.poll(1, 0.1)
    return manager


class TestCommand:
    def test_named_weapon_is_the_only_one_sent(self, feeds: FakeFeeds) -> None:
        _attacking(feeds, weapon="cannon", number=2)
        assert feeds.sent == [
            {
                "sequence": 1,
                "number": 2,
                "goal_id": feeds.sent[0]["goal_id"],
                "kind": "attack",
                "target": "Tank",
                "weapons": ["cannon"],
            }
        ]

    def test_without_weapon_sends_the_default_order(self, feeds: FakeFeeds) -> None:
        _attacking(feeds)
        assert feeds.sent[0]["weapons"] == list(DEFAULT_WEAPON_ORDER)
        assert DEFAULT_WEAPON_ORDER == ("atgm", "cannon", "rockets")

    def test_goal_resent_each_tick_with_one_id(self, feeds: FakeFeeds) -> None:
        manager = _attacking(feeds, weapon="atgm")
        _tick(manager, ticks=3)
        assert [m["kind"] for m in feeds.sent] == ["attack"] * 4
        assert len({m["goal_id"] for m in feeds.sent}) == 1

    def test_view_shows_target_and_weapons(self, feeds: FakeFeeds) -> None:
        manager = _attacking(feeds, weapon="rockets")
        assert manager.view[0]["goal"] == {
            "kind": "attack",
            "target": "Tank",
            "weapons": ["rockets"],
        }

    @pytest.mark.parametrize(
        "data",
        [
            {"kind": "attack"},
            {"kind": "attack", "target": None},
            {"kind": "attack", "target": 50},
            {"kind": "attack", "target": ""},
            {"kind": "attack", "target": "Ta\nnk"},
            {"kind": "attack", "target": "a" * 129},
            {"kind": "attack", "target": "Ж" * 65},
            {"kind": "attack", "target": "Tank", "weapon": "bombs"},
            {"kind": "attack", "target": "Tank", "weapons": ["atgm"]},
            {"kind": "attack", "target": "Tank", "x": 1},
            {"kind": "fly", "target": "Tank"},
        ],
    )
    def test_malformed_raises(self, feeds: FakeFeeds, data: dict[str, Any]) -> None:
        manager = _manager(feeds, "Two")
        with pytest.raises(WingmanCommandError):
            manager.submit(data)

    def test_new_goal_replaces_the_attack(self, feeds: FakeFeeds) -> None:
        manager = _attacking(feeds)
        manager.submit({"kind": "hold"})
        manager.poll(1, 0.2)
        assert [m["kind"] for m in feeds.sent] == ["attack", "hold"]


class TestEnd:
    def test_target_destroyed_rejoins(self, feeds: FakeFeeds) -> None:
        manager = _attacking(feeds)
        feeds.units["Tank"] = (50, 0.0)
        _tick(manager)
        assert [m["kind"] for m in feeds.sent] == ["attack", "rejoin"]

    def test_target_burning_rejoins(self, feeds: FakeFeeds) -> None:
        # FakeFeeds reports life0 50; at the burning fraction it burns.
        manager = _attacking(feeds)
        feeds.units["Tank"] = (50, 50.0 * FIRE_LIFE_FRACTION_MAX)
        _tick(manager)
        assert [m["kind"] for m in feeds.sent] == ["attack", "rejoin"]

    def test_damaged_but_not_burning_keeps_attacking(self, feeds: FakeFeeds) -> None:
        manager = _attacking(feeds)
        feeds.units["Tank"] = (50, 50.0 * FIRE_LIFE_FRACTION_MAX + 1.0)
        _tick(manager, ticks=3)
        assert {m["kind"] for m in feeds.sent} == {"attack"}

    def test_target_gone_rejoins_after_the_gone_window(self, feeds: FakeFeeds) -> None:
        manager = _attacking(feeds)
        del feeds.units["Tank"]
        ticks = int(WINGMAN_GONE_AFTER_S)
        now = _tick(manager, ticks=ticks)
        assert {m["kind"] for m in feeds.sent} == {"attack"}
        _tick(manager, start=now)
        assert feeds.sent[-1]["kind"] == "rejoin"

    def test_target_back_within_the_window_keeps_attacking(
        self, feeds: FakeFeeds
    ) -> None:
        manager = _attacking(feeds)
        del feeds.units["Tank"]
        now = _tick(manager, ticks=2)
        feeds.units["Tank"] = (50, 50.0)
        now = _tick(manager, start=now)
        del feeds.units["Tank"]
        _tick(manager, ticks=int(WINGMAN_GONE_AFTER_S) - 1, start=now)
        assert {m["kind"] for m in feeds.sent} == {"attack"}

    def test_no_time_limit(self, feeds: FakeFeeds) -> None:
        manager = _attacking(feeds)
        for _ in range(600):
            feeds.t_sim += 1.0
            _tick(manager, start=feeds.t_sim)
        assert {m["kind"] for m in feeds.sent} == {"attack"}

    def test_unavailable_feed_proves_nothing(self, feeds: FakeFeeds) -> None:
        manager = _attacking(feeds)
        feeds.get_unit_velocity_latest = lambda: None  # type: ignore[method-assign]
        del feeds.units["Tank"]
        _tick(manager, ticks=int(WINGMAN_GONE_AFTER_S) + 2)
        assert {m["kind"] for m in feeds.sent} == {"attack"}

    def test_unknown_life_keeps_attacking(self, feeds: FakeFeeds) -> None:
        manager = _attacking(feeds)
        real = feeds.get_unit_velocity_latest

        def no_life() -> dict[str, Any] | None:
            snapshot = real()
            assert snapshot is not None
            snapshot["samples"]["Tank"]["life"] = None
            return snapshot

        feeds.get_unit_velocity_latest = no_life  # type: ignore[method-assign]
        _tick(manager, ticks=3)
        assert {m["kind"] for m in feeds.sent} == {"attack"}
