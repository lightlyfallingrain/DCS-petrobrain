"""The shipped zigzag rule through wingman actor scoping and simulation timers."""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from test_wingbrain_lifecycle import FakeFeeds, _roster

from aircraft_client import AircraftLayerError
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from dcs_coords import wgs84_to_dcs
from perception.source import OwnshipState
from rules.actions import ACTION_NAMESPACES, ActionContext
from rules.engine import RuleSet
from rules.loader import DEFAULT_RULES_DIR
from rules.sandbox import RuleSandbox
from wingbrain.manager import WingbrainManager
from wingbrain.radio import WingmanRadio


class ZigzagFeeds(FakeFeeds):
    roster_down = False

    def get_flight_roster_latest(self) -> dict[str, Any] | None:
        if self.roster_down:
            raise AircraftLayerError("roster down")
        return super().get_flight_roster_latest()

    def get_world_objects_latest(self) -> dict[str, Any]:
        world = super().get_world_objects_latest()
        for row in world["objects"]:
            row["heading_true_rad"] = math.radians(
                350 if row["unit_name"] == "Two" else 10
            )
        return world

    def get_unit_velocity_latest(self) -> dict[str, Any]:
        snapshot = super().get_unit_velocity_latest()
        for sample in snapshot["samples"].values():
            sample["vy"] = 25.0
        snapshot["samples"]["Lead"] = {"vx": 24.0, "vy": 50.0, "vz": 32.0}
        return snapshot


class Flight:
    def __init__(self, path: Path, *, start_rule_first: bool = False) -> None:
        self.feeds = ZigzagFeeds()
        self.feeds.roster = _roster(
            1, ("Two", "Mi-24P", False), ("Three", "Mi-24P", False)
        )
        self.feeds.units = {"Two": (12, 40.0), "Three": (13, 40.0)}
        self.manager = WingbrainManager(
            self.feeds, theatre=lambda: "Caucasus", visual_rejoin=False
        )
        x, z = wgs84_to_dcs("Caucasus", 42.0, 40.99)
        self.player: OwnshipState | None = OwnshipState(100.0, x, z, 350.0, 180.0)
        self.orders: list[dict[str, object]] = []
        self.sandbox = RuleSandbox()
        self.ctx = ActionContext(
            console=CrewConsole(store=ContactStore()),
            now_sim=lambda: self.feeds.t_sim,
            wingman_command=self.command,
            wingman_formation=self.formation,
            wingman_flight=self.read,
        )
        (path / "wingman.lua").write_bytes(
            (DEFAULT_RULES_DIR / "wingman.lua").read_bytes()
        )
        start_rule = "start_test.lua" if start_rule_first else "zigzag_test.lua"
        (path / start_rule).write_text(
            'when.trigger("wingman-start", "wingman", function() trigger.fire("fly-zigzag") end)\n'
        )
        self.rules = RuleSet.load(path, self.sandbox, ACTION_NAMESPACES, self.ctx)
        assert self.rules.failures == ()
        self.radio = WingmanRadio(
            lambda: self.rules, self.sandbox, self.ctx.wingman_scope, None
        )
        self.tick(100.0)
        self.tick(101.0)

    def command(self, data: dict[str, object]) -> dict[str, object]:
        self.orders.append(data)
        return self.manager.submit_rule(data, 1)

    def formation(
        self, name: str, args: dict[str, object], eligible: frozenset[int] | None = None
    ) -> dict[str, object]:
        if name == "detach":
            self.orders.append({"kind": name, "number": args["wingman"]})
        return self.manager.formation_rule(name, args, 1, self.feeds.t_sim, eligible)

    def read(self, number: int) -> dict[str, int | float] | None:
        return self.manager.rule_flight(number, 1, self.feeds.t_sim, self.player)

    def position(self, number: int, right_m: int) -> None:
        assert self.formation(
            "set_position",
            {"wingman": number, "forward_m": 0, "right_m": right_m, "up_m": 0},
        )["ok"]

    def start(self, number: int) -> None:
        assert self.radio.trigger("wingman-start", number) == ([], False)

    def tick(self, t: float, heading: float = 180, altitude: float = 350) -> None:
        self.feeds.t_sim = t
        if self.player is not None:
            self.player = replace(
                self.player, t_sim=t, heading_true_deg=heading, alt_m=altitude
            )
        self.manager.poll(1, t, t)
        result = self.rules.advance_delayed_triggers(t, self.sandbox, None)
        assert not result.error and not result.lines


def _fly(number: int, heading: int, altitude: int) -> dict[str, object]:
    return {
        "kind": "fly",
        "number": number,
        "heading_deg": heading,
        "altitude_m": altitude,
        "ref": "msl",
    }


@pytest.mark.parametrize("start_rule_first", [False, True])
def test_zigzag_timing_bounds_speed_and_independent_wingmen(
    tmp_path: Path, start_rule_first: bool
) -> None:
    flight = Flight(tmp_path, start_rule_first=start_rule_first)
    flight.position(2, 60)
    flight.position(3, 0)
    flight.start(2)
    flight.start(3)
    flight.start(2)
    assert flight.orders == [
        {"kind": "detach", "number": 2},
        _fly(2, 10, 320),
        {"kind": "detach", "number": 3},
        _fly(3, 350, 320),
    ]
    flight.tick(103.9, 19, 215)
    assert len(flight.orders) == 4
    flight.tick(104, 20, 200)
    assert flight.orders[-2:] == [_fly(2, 20, 190), _fly(3, 20, 190)]
    flight.tick(107)
    assert flight.orders[-2:] == [_fly(2, 10, 320), _fly(3, 350, 320)]
    flight.tick(110, 30, 45)
    assert flight.orders[-2:] == [_fly(2, 30, 50), _fly(3, 30, 50)]
    flight.tick(113)
    assert flight.orders[-2:] == [_fly(2, 10, 320), _fly(3, 350, 320)]
    flight.tick(116, 40, 260)
    assert flight.orders[-4:] == [
        _fly(2, 40, 250),
        {"kind": "rejoin", "number": 2},
        _fly(3, 40, 250),
        {"kind": "rejoin", "number": 3},
    ]
    flight.tick(119)
    assert len(flight.orders) == 16
    assert all(
        brain.goal is not None and brain.goal.kind == "follow"
        for brain in flight.manager.wingbrains
    )


def test_scoped_live_flight_readings_and_native_formation_side(tmp_path: Path) -> None:
    flight = Flight(tmp_path)
    snapshot = flight.read(2)
    assert snapshot is not None
    assert snapshot["right_m"] < 0  # East of a southbound lead.
    assert snapshot["ground_speed_kmh"] == pytest.approx(180)
    assert snapshot["lead_ground_speed_kmh"] == pytest.approx(144)
    assert snapshot["heading_deg"] == pytest.approx(350)
    assert snapshot["lead_altitude_m"] == pytest.approx(350)
    assert flight.manager.rule_flight(2, 13, 101, flight.player) is None
    assert flight.manager.rule_flight(2, 1, 200, flight.player) == {
        "actor_generation": snapshot["actor_generation"]
    }

    # The accepted slot-1 AI is the lead when the player occupies slot 2.
    assert flight.feeds.roster is not None
    flight.feeds.roster["members"][0]["number"] = 1
    flight.tick(102)
    snapshot = flight.read(3)
    assert snapshot is not None
    assert snapshot["lead_heading_deg"] == pytest.approx(350)
    assert snapshot["lead_ground_speed_kmh"] == pytest.approx(180)


def test_missing_telemetry_rejoins_current_actor_but_spares_replacement(
    tmp_path: Path,
) -> None:
    flight = Flight(tmp_path)
    flight.start(2)
    flight.start(3)
    assert flight.orders[1] == _fly(2, 330, 320)
    assert flight.feeds.roster is not None
    flight.feeds.roster["members"][1]["unit_name"] = "Replacement"
    flight.feeds.units["Replacement"] = (14, 40.0)
    flight.tick(102)
    flight.start(3)  # The old actor still has a scheduled event for slot 3.
    assert len(flight.orders) == 4
    flight.player = None
    flight.tick(104)
    assert flight.orders[4:] == [{"kind": "rejoin", "number": 2}]
    flight.start(2)  # No lead reading to start a new round.
    assert len(flight.orders) == 5


def test_zigzag_resumes_same_leg_after_brief_roster_outage(tmp_path: Path) -> None:
    flight = Flight(tmp_path)
    flight.start(2)
    flight.tick(102)
    actor = flight.manager.wingbrains[0]
    flight.feeds.roster_down = True
    flight.tick(104)
    assert len(flight.orders) == 2
    assert flight.read(2) == {
        "actor_generation": actor.rule_generation,
        "roster_pending": True,
    }
    assert flight.manager.rule_flight(2, 13, 104, flight.player) is None
    flight.feeds.roster_down = False
    flight.tick(105)
    assert flight.manager.wingbrains[0] is actor
    flight.tick(107, 40, 260)
    assert flight.orders[2:] == [_fly(2, 40, 250)]
    for t in (110, 113, 116, 119):
        flight.tick(t)
    assert len(flight.orders) == 8
    assert flight.orders[-1] == {"kind": "rejoin", "number": 2}


def test_zigzag_ends_when_roster_outage_exhausts_actor_grace(tmp_path: Path) -> None:
    flight = Flight(tmp_path)
    flight.start(2)
    flight.tick(102)
    actor = flight.manager.wingbrains[0]
    flight.feeds.roster_down = True
    for t in (104, 107, 110):
        flight.tick(t)
    assert flight.manager.wingbrains == ()
    flight.feeds.roster_down = False
    flight.tick(111)
    flight.tick(113)
    assert flight.manager.wingbrains[0] is not actor
    assert len(flight.orders) == 2
    flight.start(2)
    assert len(flight.orders) == 4
