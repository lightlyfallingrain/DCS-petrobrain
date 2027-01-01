"""Lua contact views through real rule dispatch and the Wingbrain lifecycle."""

from __future__ import annotations

import math
import random
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Event

import pytest
from test_wingbrain_belief import CertainDetection
from test_wingbrain_lifecycle import FakeFeeds, _roster

import wingbrain.manager as manager_module
from belief.contacts import Contact, ContactStore
from belief.crew_console import CrewConsole
from belief.decay import LOST_THRESHOLD_S
from belief.expected_area import ExpectedAreaCheck
from belief.iff import IffBelief
from belief.percept import percept_of
from perception.association import WorldObjectCandidate
from perception.estimation import look_sigma_m
from perception.object_model import DEFAULT_OP_CLASS
from perception.optics import UNAIDED_OPTIC
from perception.radio_report import TargetReport
from perception.source import (
    SOURCE_WINGMAN_VISUAL,
    Observation,
    OwnshipState,
    PositionUncertainty,
)
from perception.wingman_source import WingmanPerception
from rules.actions import ACTION_NAMESPACES, ActionContext
from rules.engine import RuleSet, run_trigger_handlers
from rules.sandbox import RuleSandbox
from wingbrain.manager import WingbrainManager
from wingbrain.radio import WingmanRadio
from wingbrain.triggers import WINGMAN_LOST, WINGMAN_START
from wingbrain.wingbrain import Wingbrain


def _observation(
    key: str,
    x: float,
    *,
    label: str = "OP_TRUCK",
    level: int = 2,
    altitude: float | None = None,
) -> Observation:
    observer = OwnshipState(
        t_sim=100.0, x=0.0, z=0.0, alt_m=300.0, heading_true_deg=0.0
    )
    return Observation(
        id=key,
        contact_id=None,
        t_sim=observer.t_sim,
        t_wall=0.0,
        source=SOURCE_WINGMAN_VISUAL,
        classification_raw=label,
        bearing_deg=0.0,
        range_m=x,
        ownship_at_observation=observer,
        derived_world_position=None,
        provenance=SOURCE_WINGMAN_VISUAL,
        classification_level=level,
        position_uncertainty=PositionUncertainty(sigma_cross_m=2.0, sigma_down_m=2.0),
        estimated_altitude_m=altitude,
    )


class Flight:
    def __init__(self) -> None:
        self.feeds = FakeFeeds()
        self.feeds.units = {"Two": (12, 40.0), "Three": (13, 40.0)}
        self.feeds.roster = _roster(
            1, ("Two", "Mi-24P", False), ("Three", "Mi-24P", False)
        )
        self.feeds.roster["received_wall_clock_s"] = 1.0
        self.manager = WingbrainManager(self.feeds, visual_rejoin=False)
        self.receipt = 1.0
        self.sandbox = RuleSandbox()
        self.ctx = ActionContext(
            console=CrewConsole(store=ContactStore()),
            wingman_contacts=lambda number: self.manager.rule_contacts(
                number, 1, self.receipt, self.feeds.t_sim
            ),
        )
        self.poll(0.0)
        self.poll(1.0)

    def poll(self, now: float) -> None:
        self.manager.poll(1, now, self.feeds.t_sim, mission_receipt=self.receipt)
        for brain in self.manager.wingbrains:
            if brain.state is not None:
                brain.state = replace(brain.state, x_m=0.0, z_m=0.0)

    def load(self, path: Path, source: str) -> RuleSet:
        (path / "contacts.lua").write_text(source)
        rules = RuleSet.load(path, self.sandbox, ACTION_NAMESPACES, self.ctx)
        assert not rules.failures
        return rules

    def select(self, brain: Wingbrain, contact: Contact) -> None:
        assert contact.last_percept is not None
        brain.radio_objects.bind(contact.last_percept.observation_id, frozenset({99}))
        assert self.manager.submit_rule(
            {"kind": "set_target", "number": brain.number, "contact": contact.id}, 1
        )["ok"]


def test_lua_contacts_use_local_belief_and_copy_whole_groups(tmp_path: Path) -> None:
    flight = Flight()
    two, three = flight.manager.wingbrains
    inside, outside, singleton, distant, distant_member = two.belief.ingest(
        [
            _observation(
                "inside", 5_000.0, label="Ural-4320", level=3, altitude=9_000.0
            ),
            _observation("outside", 5_010.0),
            _observation("singleton", 3_000.0, label=DEFAULT_OP_CLASS, level=1),
            _observation("distant", 10_000.0),
            _observation("distant member", 10_010.0),
        ],
        100.0,
    )
    [other] = three.belief.ingest([_observation("other", 2_000.0)], 100.0)
    assert inside.id == other.id
    two.belief.held_iff[inside.id] = IffBelief("enemy", "suspected", "type")
    two.belief.pilot_iff[inside.id] = "friendly"
    two.belief.tick(100.0)
    assert two.belief.group_for_contact(inside.id) is not None
    flight.select(two, distant)
    queued = flight.ctx.wingman_contacts(2)
    assert queued is not None and queued["selected_targets"] == []
    flight.poll(1.1)
    flight.select(three, other)
    flight.poll(1.2)
    rules = flight.load(
        tmp_path,
        f"""
        when.trigger("seat-pilot", "pilot", function()
          local two = wingman.get_contacts(2)
          local three = wingman.get_contacts(3)
          local group = two.groups[1]
          local unit = group[1]
          local single = two.groups[2][1]
          if #two.selected_targets ~= 1 or two.selected_targets[1].belief_id ~= "{distant.id}"
              or #two.selected_targets[1].group ~= 2 or two.selected_targets[1].unit.x ~= 10000
              or two.selected_targets[1].group[2].belief_id ~= "{distant_member.id}"
              or #two.groups ~= 2 or #group ~= 2 or #two.groups[2] ~= 1
              or unit.belief_id ~= "{inside.id}" or unit.x ~= 5000 or unit.z ~= 0
              or group[2].belief_id ~= "{outside.id}" or group[2].x ~= 5010
              or group[2].unit_class ~= "OP_TRUCK" or group[2].unit_type ~= nil
              or unit.altitude_m ~= 9000 or unit.iff ~= "friendly"
              or unit.unit_class ~= "OP_TRUCK" or unit.unit_type ~= "Ural-4320"
              or unit.destroyed ~= nil or single.belief_id ~= "{singleton.id}"
              or single.unit_class ~= nil or single.unit_type ~= nil or single.iff ~= nil
              or single.altitude_m ~= nil or three.selected_targets[1].unit.belief_id ~= unit.belief_id
              or three.selected_targets[1].unit.x ~= 2000 then
            say("unexpected contact data")
            return
          end
          unit.x = -1
          two.selected_targets[1].unit.x = -1
          local again = wingman.get_contacts(2)
          if again.groups[1][1].x == 5000 and again.selected_targets[1].unit.x == 10000 then
            say("contacts read")
          end
        end)
        """,
    )
    outcome = run_trigger_handlers(rules, "seat-pilot", "pilot", flight.sandbox)
    assert not outcome.error
    assert outcome.lines == ["contacts read"]
    assert flight.ctx.wingman_scope.addressed == []


def test_lua_contact_scope_and_current_mission_gate(tmp_path: Path) -> None:
    flight = Flight()
    rules = flight.load(
        tmp_path,
        """
        local function available(number)
          return wingman.get_contacts(number).selected_targets ~= nil
        end
        -- An unknown trigger errors even when the query produces no radio recipients.
        when.speech("wingman_set_target", {"set target"}, "wingman", function()
          if not available(nil) or not available(2) or available(3) then
            trigger.fire("wrong-actor-contact-read")
          end
        end)
        when.speech("contact_query", {"contact query"}, "wingman", function()
          if available(nil) or available(2) or available(3) then
            trigger.fire("recipient-only-contact-read")
          end
        end)
        when.trigger("wingman-start", "wingman", function()
          if available(nil) and available(2) and not available(3) then say("own") end
        end)
        when.trigger("wingman-lost", "wingman", function()
          if not available(nil) and not available(2) then say("lost") end
        end)
        when.trigger("seat-pilot", "pilot", function()
          if not available(nil) and available(2) and available(3) then say("crew") end
        end)
        """,
    )
    spoken = []
    radio = WingmanRadio(
        lambda: rules,
        flight.sandbox,
        flight.ctx.wingman_scope,
        lambda number, text, kind: spoken.append((number, text, kind)),
    )
    assert radio.trigger(WINGMAN_START, 2) == ([], False)
    assert [row[0] for row in spoken] == [2]
    assert spoken[0][1].endswith("own")
    assert radio.trigger(WINGMAN_LOST, 2) == (["lost"], False)

    def crew_read() -> list[str]:
        outcome = run_trigger_handlers(rules, "seat-pilot", "pilot", flight.sandbox)
        assert not outcome.error
        return outcome.lines

    assert crew_read() == ["crew"]
    assert not radio.command(
        "set target", "wingman_set_target", False, None, frozenset({2})
    ), "actor-scoped radio rule failed"
    assert not radio.command(
        "contact query", "contact_query", False, None, frozenset({2, 3})
    ), "recipient-only radio rule failed"
    assert spoken[-1][1].endswith("own")
    assert len(spoken) == 1
    assert flight.ctx.wingman_scope.addressed == []
    flight.receipt = 2.0
    assert crew_read() == []
    flight.poll(2.0)
    assert flight.ctx.wingman_contacts(2) is None
    assert flight.feeds.roster is not None
    flight.feeds.roster["received_wall_clock_s"] = 2.0
    flight.poll(3.0)
    assert crew_read() == ["crew"]
    flight.feeds.roster["members"].pop()
    flight.poll(4.0)
    assert flight.ctx.wingman_contacts(2) is not None
    assert flight.ctx.wingman_contacts(3) is None
    flight.feeds.down = True
    flight.poll(4.1)
    assert flight.ctx.wingman_contacts(2) is None


def test_unresolved_selection_and_radio_altitude_without_a_fresh_origin() -> None:
    flight = Flight()
    two = flight.manager.wingbrains[0]
    observer = _observation("observer", 0).ownship_at_observation
    aggregate = two.belief.ingest_radio_report(
        TargetReport(
            "aggregate", 10_000.0, 0.0, 650.0, 2.0, 100.0, "OP_TRUCK", 2, False, True
        ),
        observer,
        100.0,
    )
    assert aggregate is not None
    flight.select(two, aggregate)
    flight.poll(1.1)
    result = flight.ctx.wingman_contacts(2)
    assert result == {
        "selected_targets": [{"belief_id": aggregate.id, "group": []}],
        "groups": [],
    }

    ground = two.belief.ingest_radio_report(
        TargetReport(
            "ground", 3_000.0, 0.0, 621.0, 2.0, 100.0, "OP_TRUCK", 2, True, False
        ),
        observer,
        100.0,
    )
    airborne = two.belief.ingest_radio_report(
        TargetReport("air", 2_000.0, 0.0, 300.0, 2.0, 100.0, "Mi-24P", 3, False, False),
        observer,
        100.0,
    )
    assert ground is not None and airborne is not None
    two.belief.held_iff[ground.id] = IffBelief("friendly", "suspected", "type")
    flight.select(two, ground)
    flight.poll(1.2)
    result = flight.ctx.wingman_contacts(2)
    assert result is not None
    assert result["selected_targets"][0]["unit"]["altitude_m"] == 621.0
    assert result["selected_targets"][0]["unit"]["iff"] == "friendly"
    assert result["groups"][1][0]["belief_id"] == airborne.id
    assert "altitude_m" not in result["groups"][1][0]

    two.belief.open_check(
        ExpectedAreaCheck(airborne.id, ground.id, "fold", 100.0, ground)
    )
    checked = flight.ctx.wingman_contacts(2)
    assert checked is not None and len(checked["groups"]) == 1
    flight.feeds.t_sim += 4.0
    stale = flight.ctx.wingman_contacts(2)
    assert stale is not None and "groups" not in stale and stale["selected_targets"]
    flight.feeds.t_sim += LOST_THRESHOLD_S
    assert flight.ctx.wingman_contacts(2) == {"selected_targets": []}


def test_contact_read_racing_actor_retirement_returns_no_stale_belief(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flight = Flight()
    started, release = Event(), Event()
    project = manager_module.contact_view

    def pause(*args, **kwargs):
        started.set()
        assert release.wait(5)
        return project(*args, **kwargs)

    monkeypatch.setattr(manager_module, "contact_view", pause)
    with ThreadPoolExecutor(max_workers=1) as pool:
        query = pool.submit(flight.ctx.wingman_contacts, 2)
        try:
            assert started.wait(5)
            flight.manager.stop_all("test mission stop")
        finally:
            release.set()
        assert query.result(timeout=5) is None


def test_visual_altitude_survives_lua_projection_and_preserves_optic_draws(
    tmp_path: Path,
) -> None:
    draws: list[tuple[float, float]] = []

    class RecordingDetection(CertainDetection):
        def gauss(self, mu: float = 0.0, sigma: float = 1.0) -> float:
            draws.append((mu, sigma))
            return super().gauss(mu, sigma)

    sensor = WingmanPerception(RecordingDetection())
    sensor._altitude_rng = random.Random(18)
    reference = random.Random(18)
    observer = OwnshipState(
        t_sim=100.0, x=0.0, z=0.0, alt_m=300.0, heading_true_deg=0.0
    )
    candidate = WorldObjectCandidate(
        object_id=12,
        object_type="T-72B",
        x=1_000.0,
        z=0.0,
        alt_m=260.0,
        is_ownship=False,
    )
    [observation] = sensor.scan(observer, 8, (candidate,), wall_time=1000.0)
    cross, down = look_sigma_m(1_000.0, UNAIDED_OPTIC)
    assert observation.range_m == 1_000.0 + down
    assert observation.bearing_deg == pytest.approx(math.degrees(cross / 1_000.0))
    assert draws == [
        (1_000.0, down),
        (0.0, math.degrees(cross / 1_000.0)),
        (260.0, cross),
    ]
    altitude = reference.gauss(260.0, cross)
    assert altitude != candidate.alt_m
    assert percept_of(observation).estimated_altitude_m == altitude
    assert (
        percept_of(
            replace(observation, estimated_altitude_m=float("inf"))
        ).estimated_altitude_m
        is None
    )

    flight = Flight()
    flight.manager.wingbrains[0].belief.ingest([observation], 100.0)
    rules = flight.load(
        tmp_path,
        f"""
        when.trigger("seat-pilot", "pilot", function()
          local unit = wingman.get_contacts(2).groups[1][1]
          if unit.altitude_m == {altitude!r} then say("estimated") end
        end)
        """,
    )
    outcome = run_trigger_handlers(rules, "seat-pilot", "pilot", flight.sandbox)
    assert not outcome.error
    assert outcome.lines == ["estimated"]
