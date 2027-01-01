"""WB-4 wingmen on the radio (`plans/wb-4-radio-commands/plan.md`), DCS
World video game add-on: radio commands through `wingman`-category rules,
the wingmen's readbacks, the wingman triggers and their `wingman`-role rules,
and the seams to Petrovich, audio-adapter and the speech worker."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

import pytest
from test_wingbrain_lifecycle import FakeFeeds, _roster, _stop

from aircraft_client import AircraftLayerError
from belief.audio_client import AudioAdapterClient
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from body import _dispatch_transcripts
from rules.actions import ACTION_NAMESPACES, ActionContext
from rules.engine import RuleSet, run_trigger_handlers
from rules.gates import rule_channel
from rules.loader import DEFAULT_RULES_DIR
from rules.sandbox import RuleSandbox
from wingbrain.manager import WINGBRAIN_TICK_S, WingbrainManager
from wingbrain.radio import WingmanRadio, WingmanSpeech, readback
from wingbrain.radio_client import (
    RADIO_CHECK_IN,
    RadioAddressee,
    RadioClient,
    RadioCommand,
)
from wingbrain.triggers import (
    WINGMAN_ARRIVED,
    WINGMAN_DAMAGED,
    WINGMAN_LOST,
    WINGMAN_SEPARATED,
    WINGMAN_START,
)
from wingbrain.wingbrain import (
    DAMAGED_COOLDOWN_S,
    REJOINED_M,
    SEPARATED_M,
    WINGMAN_GONE_AFTER_S,
)

#: Metres per degree of latitude, for placing the player north of a wingman.
_M_PER_DEG_LAT = 111_195.0


class PlayerFeeds(FakeFeeds):
    """`FakeFeeds` with the player's aircraft in the world objects."""

    def __init__(self) -> None:
        super().__init__()
        self.player_lat: float | None = 42.0

    def get_world_objects_latest(self) -> dict[str, Any] | None:
        snapshot = super().get_world_objects_latest()
        assert snapshot is not None
        if self.player_lat is not None:
            snapshot["objects"].append(
                {
                    "object_id": 1,
                    "lat_deg": self.player_lat,
                    "lon_deg": 41.0,
                    "altitude_m": 300.0,
                    "heading_true_rad": 0.0,
                    "is_ownship": True,
                    "unit_name": "Lead",
                }
            )
        return snapshot


def _manager(feeds: FakeFeeds, *names: str) -> WingbrainManager:
    feeds.roster = _roster(1, *((name, "Mi-24P", False) for name in names))
    feeds.units = {name: (index + 10, 40.0) for index, name in enumerate(names)}
    manager = WingbrainManager(feeds, theatre=lambda: "Caucasus", visual_rejoin=False)
    manager.poll(1, 0.0)
    return manager


def _poll(manager: WingbrainManager, start: float, ticks: int = 1) -> float:
    now = start
    for _ in range(ticks):
        now += WINGBRAIN_TICK_S
        manager.poll(1, now)
    return now


class Radio:
    """A radio over real rules, a real manager and recorded speech."""

    def __init__(self, rules_dir: Path, manager: WingbrainManager) -> None:
        self.manager = manager
        self.said: list[str] = []
        self.sandbox = RuleSandbox()
        self.ctx = ActionContext(
            console=CrewConsole(store=ContactStore()),
            wingman_command=manager.submit,
            wingman_radio_command=manager.submit_radio,
            wingman_view=manager.rule_view,
            wingman_belief=manager.belief,
            wingman_has_target=manager.has_target,
            wingman_formation=lambda action, args, eligible: manager.formation_rule(
                action, args, 1, None, eligible
            ),
        )
        self.rule_set = RuleSet.load(
            rules_dir, self.sandbox, ACTION_NAMESPACES, self.ctx
        )
        assert self.rule_set.failures == ()
        self.radio = WingmanRadio(
            lambda: self.rule_set,
            self.sandbox,
            self.ctx.wingman_scope,
            lambda _number, text, _kind: self.said.append(text),
            flight_numbers=lambda: (brain.number for brain in manager.wingbrains),
            request_formation=manager.request_formation,
            wingman_type=manager.aircraft_type,
        )

    def queued(self) -> list[dict[str, object]]:
        """The commands the manager hands its wingbrains next poll."""
        out = []
        while self.manager._commands:
            command = self.manager._commands.popleft().command
            out.append({"kind": command.kind, "number": command.number})
        return out


@pytest.fixture
def feeds() -> PlayerFeeds:
    return PlayerFeeds()


@pytest.fixture
def shipped(feeds: PlayerFeeds) -> Radio:
    return Radio(DEFAULT_RULES_DIR, _manager(feeds, "Two", "Three"))


def _rules(tmp_path: Path, lua: str) -> Path:
    (tmp_path / "wingman.lua").write_text(lua)
    return tmp_path


class TestSecondElement:
    @pytest.fixture
    def flight(self, feeds: PlayerFeeds) -> Radio:
        radio = Radio(DEFAULT_RULES_DIR, _manager(feeds, "Two", "Three", "Four"))
        _poll(radio.manager, 0.0)
        return radio

    def _heading(self, radio: Radio, *, four_heard: bool = True) -> None:
        radio.radio.receive(
            RadioCommand(
                "Three, heading 320",
                "wingman_heading",
                {"heading_deg": 320},
                frozenset({3}),
                addressee=3,
                four_heard=four_heard,
            )
        )

    def test_three_leads_shared_steering_and_both_rejoin(
        self, flight: Radio, feeds: PlayerFeeds
    ) -> None:
        # Four has a different prior goal. The pair must fill gaps from Three.
        flight.manager.submit(
            {
                "kind": "fly",
                "number": 4,
                "speed_kmh": 300,
                "altitude_m": 800,
                "ref": "msl",
            }
        )
        _poll(flight.manager, WINGBRAIN_TICK_S)
        feeds.sent.clear()

        self._heading(flight)
        assert flight.said == ["Three, Heading 3 2 0."]
        now = _poll(flight.manager, 2 * WINGBRAIN_TICK_S)
        two, three, four = flight.manager.wingbrains
        assert two.goal is None
        assert three.goal is four.goal
        assert three.goal is not None
        assert three.goal.heading_deg == 320
        assert three.goal.speed_kmh == 180
        assert three.goal.altitude_m == 300
        assert {message["number"] for message in feeds.sent} == {3, 4}
        assert len({message["goal_id"] for message in feeds.sent}) == 2

        flight.radio.receive(
            RadioCommand(
                "Three, speed 200",
                "wingman_speed",
                {"speed_kmh": 200},
                frozenset({3}),
                addressee=3,
                four_heard=True,
            )
        )
        now = _poll(flight.manager, now)
        assert three.goal is four.goal
        assert three.goal is not None
        assert three.goal.heading_deg == 320
        assert three.goal.speed_kmh == 200
        assert three.goal.altitude_m == 300

        feeds.sent.clear()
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
        _poll(flight.manager, now)
        assert flight.said[-1] == "Three, Rejoin requested."
        assert {(message["number"], message["kind"]) for message in feeds.sent} == {
            (3, "rejoin"),
            (4, "rejoin"),
        }

    def test_unheard_or_unready_four_refuses_whole_order(
        self, flight: Radio, feeds: PlayerFeeds
    ) -> None:
        self._heading(flight, four_heard=False)
        flight.manager.wingbrains[-1].state = None
        self._heading(flight)
        _poll(flight.manager, WINGBRAIN_TICK_S)
        assert flight.said == []
        assert feeds.sent == []

    def test_stale_pair_state_drops_both_goals(
        self, flight: Radio, feeds: PlayerFeeds
    ) -> None:
        self._heading(flight)
        flight.manager.poll(1, 2 * WINGBRAIN_TICK_S, now_sim=120)
        assert feeds.sent == []
        assert all(brain.goal is None for brain in flight.manager.wingbrains)

    def test_outside_four_ship_three_keeps_individual_address(
        self, shipped: Radio, feeds: PlayerFeeds
    ) -> None:
        now = _poll(shipped.manager, 0.0)
        self._heading(shipped, four_heard=False)
        _poll(shipped.manager, now)
        assert {message["number"] for message in feeds.sent} == {3}
        assert shipped.said == ["Three, Heading 3 2 0."]

    def test_player_in_two_keeps_threes_individual_address(
        self, flight: Radio, feeds: PlayerFeeds
    ) -> None:
        assert feeds.roster is not None
        feeds.roster["members"][0]["number"] = 1
        now = _poll(flight.manager, WINGBRAIN_TICK_S)
        self._heading(flight)
        _poll(flight.manager, now)
        assert {message["number"] for message in feeds.sent} == {3}

    def test_abort_addressed_to_three_stays_an_individual_order(
        self, flight: Radio, feeds: PlayerFeeds
    ) -> None:
        flight.radio.receive(
            RadioCommand(
                "Three, abort",
                "wingman_disengage",
                None,
                frozenset({3}),
                addressee=3,
                four_heard=True,
            )
        )
        _poll(flight.manager, WINGBRAIN_TICK_S)
        assert {(message["number"], message["kind"]) for message in feeds.sent} == {
            (3, "rejoin"),
        }

    def test_direct_four_order_preserves_threes_paired_goal(
        self, flight: Radio, feeds: PlayerFeeds
    ) -> None:
        self._heading(flight)
        now = _poll(flight.manager, WINGBRAIN_TICK_S)
        feeds.sent.clear()
        flight.radio.receive(
            RadioCommand(
                "Four, heading 90",
                "wingman_heading",
                {"heading_deg": 90},
                frozenset({4}),
                addressee=4,
            )
        )
        _poll(flight.manager, now)
        assert {(message["number"], message["kind"]) for message in feeds.sent} == {
            (3, "fly"),
            (4, "fly"),
        }
        assert flight.said[-1] == "Four, Heading 9 0."

    def test_direct_three_disengage_preserves_fours_follow_goal(
        self, flight: Radio, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr("wingbrain.manager.CONTROLLER", 1)
        self._heading(flight)
        now = _poll(flight.manager, WINGBRAIN_TICK_S)
        four = flight.manager.wingbrains[-1]
        follow = four.goal
        assert follow is not None and follow.kind == "follow"
        flight.radio.receive(
            RadioCommand(
                "Three, disengage",
                "wingman_disengage",
                None,
                frozenset({3}),
                addressee=3,
            )
        )
        _poll(flight.manager, now)
        assert four.goal is follow

    def test_flight_wide_order_replaces_both_without_old_goal_retry(
        self, flight: Radio, feeds: PlayerFeeds
    ) -> None:
        self._heading(flight)
        now = _poll(flight.manager, WINGBRAIN_TICK_S)
        old_ids = {message["goal_id"] for message in feeds.sent}
        feeds.sent.clear()
        flight.radio.receive(
            RadioCommand(
                "Flight, heading 90",
                "wingman_heading",
                {"heading_deg": 90},
                frozenset({2, 3, 4}),
                addressee="flight",
            )
        )
        _poll(flight.manager, now)
        assert {message["number"] for message in feeds.sent} == {2, 3, 4}
        assert all(message["kind"] == "fly" for message in feeds.sent)
        assert not {message["goal_id"] for message in feeds.sent} & old_ids
        # The recurring tick may resend, but each recipient has one new goal ID.
        assert len({message["goal_id"] for message in feeds.sent}) == 3

    def test_roster_loss_releases_survivor_and_drops_queued_update(
        self, flight: Radio, feeds: PlayerFeeds
    ) -> None:
        self._heading(flight)
        now = _poll(flight.manager, WINGBRAIN_TICK_S)
        self._heading(flight)
        feeds.sent.clear()
        feeds.roster = _roster(1, ("Two", "Mi-24P", False), ("Three", "Mi-24P", False))
        _poll(flight.manager, now)
        assert {(message["number"], message["kind"]) for message in feeds.sent} == {
            (3, "rejoin"),
        }

    def test_mission_change_drops_queued_pair_with_same_names(
        self, flight: Radio, feeds: PlayerFeeds
    ) -> None:
        self._heading(flight)
        assert feeds.roster is not None
        feeds.roster = {**feeds.roster, "sequence": 2}
        flight.manager.poll(2, 2 * WINGBRAIN_TICK_S)
        assert feeds.sent == []
        assert all(brain.goal is None for brain in flight.manager.wingbrains)

    def test_partial_delivery_retries_committed_pair(
        self, flight: Radio, feeds: PlayerFeeds, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        send = feeds.post_wingman_goal

        def fail_four(message: dict[str, object]) -> None:
            if message["number"] == 4:
                raise AircraftLayerError("Four unavailable")
            assert flight.manager.wingbrains[-1].goal is not None
            send(message)

        monkeypatch.setattr(feeds, "post_wingman_goal", fail_four)
        self._heading(flight)
        now = _poll(flight.manager, WINGBRAIN_TICK_S)
        assert {message["number"] for message in feeds.sent} == {3}

        monkeypatch.setattr(feeds, "post_wingman_goal", send)
        feeds.sent.clear()
        _poll(flight.manager, now)
        assert {message["number"] for message in feeds.sent} == {3, 4}
        assert all(message["kind"] == "fly" for message in feeds.sent)


class TestFormation:
    def test_handler_can_decline_formation(
        self, tmp_path: Path, feeds: PlayerFeeds
    ) -> None:
        rules = _rules(
            tmp_path,
            """
when.speech("wingman_formation", "formation <formation:formation>", "wingman",
    function() end)
""",
        )
        radio = Radio(rules, _manager(feeds, "Two", "Three"))
        assert not radio.radio.receive(
            RadioCommand(
                "Flight, formation wedge",
                "wingman_formation",
                {"formation": "wedge"},
                frozenset({2, 3}),
                addressee="flight",
            )
        )
        assert feeds.sent == []
        assert radio.said == []

    def test_custom_rule_requests_one_formation(
        self, tmp_path: Path, feeds: PlayerFeeds
    ) -> None:
        rules = _rules(
            tmp_path,
            """
when.speech("gather", "gather", "wingman", function()
    if wingman.set_formation("wedge", nil, "immediate").requested then say("Gathering.") end
    if wingman.set_formation("column", nil, "immediate").requested then say("Forming column.") end
end)
""",
        )
        radio = Radio(rules, _manager(feeds, "Two", "Three"))
        assert not radio.radio.receive(
            RadioCommand("Flight, gather", "gather", None, frozenset({2, 3}), "flight")
        )
        assert feeds.sent == [
            {"kind": "formation", "sequence": 1, "formation": "wedge"}
        ]
        assert radio.said == ["Two, Gathering.", "Three."]

    @pytest.mark.parametrize("addressee", [None, "flight"])
    def test_whole_flight_requests_one_option(
        self, shipped: Radio, feeds: PlayerFeeds, addressee: RadioAddressee
    ) -> None:
        shipped.radio.receive(
            RadioCommand(
                "formation echelon left",
                "wingman_formation",
                {"formation": "echelon left"},
                frozenset({2, 3}),
                addressee=addressee,
            )
        )
        assert feeds.sent == [
            {"kind": "formation", "sequence": 1, "formation": "echelon left"}
        ]
        assert shipped.said == ["Two, Requested echelon left formation.", "Three."]

    @pytest.mark.parametrize(
        ("addressee", "recipients", "formation", "line"),
        [
            ("flight", {2}, "wedge", "Call the whole flight for formation."),
            (2, {2}, "wedge", "Call the whole flight for formation."),
            ("flight", {2, 3}, "foo", "Say again formation."),
            ("flight", set(), "wedge", ""),
        ],
    )
    def test_refused_requests_do_not_reach_dcs(
        self,
        shipped: Radio,
        feeds: PlayerFeeds,
        addressee: RadioAddressee,
        recipients: set[int],
        formation: str,
        line: str,
    ) -> None:
        shipped.radio.receive(
            RadioCommand(
                "formation " + formation,
                "wingman_formation",
                {"formation": formation},
                frozenset(recipients),
                addressee=addressee,
            )
        )
        assert feeds.sent == []
        assert shipped.said == (
            [f"Two, {line}"] + (["Three."] if 3 in recipients else []) if line else []
        )

    def test_numbered_call_cannot_scope_a_single_wingman_flight(
        self, feeds: PlayerFeeds
    ) -> None:
        radio = Radio(DEFAULT_RULES_DIR, _manager(feeds, "Two"))
        radio.radio.receive(
            RadioCommand(
                "formation wedge",
                "wingman_formation",
                {"formation": "wedge"},
                frozenset({2}),
                addressee=2,
            )
        )
        assert feeds.sent == []
        assert radio.said == ["Two, Call the whole flight for formation."]

    def test_failed_transport_answers_unable(
        self, shipped: Radio, feeds: PlayerFeeds
    ) -> None:
        feeds.down = True
        shipped.radio.receive(
            RadioCommand(
                "formation wedge",
                "wingman_formation",
                {"formation": "wedge"},
                frozenset({2, 3}),
                addressee="flight",
            )
        )
        assert feeds.sent == []
        assert shipped.said == ["Two, Unable to send formation request.", "Three."]


class TestCoverMe:
    @pytest.mark.parametrize(
        ("addressee", "recipients", "expected_readbacks"),
        [
            (2, {2}, ["Two, Unable to send cover request."]),
            ("flight", {2, 3}, ["Two, Requested cover from the flight.", "Three."]),
            (2, set(), []),
            (4, {4}, []),
        ],
    )
    def test_requests_cover_once_for_eligible_recipients(
        self,
        shipped: Radio,
        monkeypatch: pytest.MonkeyPatch,
        addressee: RadioAddressee,
        recipients: set[int],
        expected_readbacks: list[str],
    ) -> None:
        requests: list[None] = []
        monkeypatch.setattr(
            shipped.radio, "_request_cover_me", lambda: requests.append(None)
        )
        shipped.radio.receive(
            RadioCommand(
                "cover me",
                "wingman_cover_me",
                {},
                frozenset(recipients),
                addressee=addressee,
            )
        )
        assert requests == ([None] if recipients == {2, 3} else [])
        assert shipped.said == expected_readbacks
        assert shipped.queued() == []

    def test_failed_transport_answers_unable(
        self, shipped: Radio, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def fail() -> None:
            raise AircraftLayerError("simulated failure")

        monkeypatch.setattr(shipped.radio, "_request_cover_me", fail)
        shipped.radio.receive(
            RadioCommand(
                "cover me", "wingman_cover_me", {}, frozenset({2}), addressee=2
            )
        )
        assert shipped.said == ["Two, Unable to send cover request."]


class TestReadback:
    def test_first_reads_back_others_answer_with_their_number(self) -> None:
        assert readback([2, 3, 4], ["Heading three two zero."]) == [
            "Two, Heading three two zero.",
            "Three.",
            "Four.",
        ]

    def test_no_lines_is_the_number_alone(self) -> None:
        assert readback([2], []) == ["Two."]

    def test_nobody_reached_says_nothing(self) -> None:
        assert readback([], ["Speed two zero zero."]) == []


class TestRadioCommands:
    def test_check_in_replies_in_order_without_flight_actions(
        self, shipped: Radio
    ) -> None:
        shipped.radio.command("Flight", RADIO_CHECK_IN, False, None, frozenset({3, 2}))
        assert shipped.said == ["Two.", "Three."]
        assert shipped.queued() == []

    def test_speed_goes_to_every_wingman_and_both_answer(self, shipped: Radio) -> None:
        error = shipped.radio.command(
            "speed 200", "wingman_speed", False, {"speed_kmh": 200}
        )
        assert error is False
        assert shipped.said == ["Two, Speed 2 0 0.", "Three."]
        assert shipped.queued() == [{"kind": "fly", "number": None}]

    @pytest.mark.parametrize(
        ("phrase", "addressee", "heard", "expected"),
        [
            ("hold position", 2, {2}, {2}),
            ("hold position circle", "flight", {2, 3}, {2, 3}),
        ],
    )
    def test_hold_position_sends_a_fieldless_goal_to_addressed_wingmen(
        self,
        shipped: Radio,
        feeds: PlayerFeeds,
        phrase: str,
        addressee: RadioAddressee,
        heard: set[int],
        expected: set[int],
    ) -> None:
        shipped.radio.receive(
            RadioCommand(
                phrase,
                "wingman_hold_position",
                None,
                frozenset(heard),
                addressee=addressee,
            )
        )
        _poll(shipped.manager, 0.0)
        assert shipped.said[0] == "Two, Circle requested."
        assert {message["number"] for message in feeds.sent} == expected
        assert all(
            message["kind"] == "hold_position"
            and set(message) == {"kind", "number", "sequence", "goal_id"}
            for message in feeds.sent
        )

    def test_broadcast_is_limited_to_radio_recipients(self, shipped: Radio) -> None:
        shipped.radio.command(
            "speed 200", "wingman_speed", False, {"speed_kmh": 200}, frozenset({3})
        )
        assert shipped.said == ["Three, Speed 2 0 0."]
        assert shipped.queued() == [{"kind": "fly", "number": 3}]

    @pytest.mark.parametrize(
        ("direction", "addressee", "recipients", "numbers", "said"),
        [
            ("left", 2, {2}, {2}, ["Two, Break left requested."]),
            (
                "right",
                "flight",
                {2, 3},
                {2, 3},
                ["Two, Break right requested.", "Three."],
            ),
            ("left", 3, set(), set(), []),
        ],
    )
    def test_break_reaches_addressed_wingmen(
        self,
        shipped: Radio,
        feeds: PlayerFeeds,
        direction: str,
        addressee: RadioAddressee,
        recipients: set[int],
        numbers: set[int],
        said: list[str],
    ) -> None:
        now = _poll(shipped.manager, 0.0)
        shipped.radio.receive(
            RadioCommand(
                f"break {direction}",
                "wingman_break",
                {"direction": direction},
                frozenset(recipients),
                addressee=addressee,
            )
        )
        assert shipped.said == said
        entries = list(shipped.manager._commands)
        assert {
            brain.number for entry in entries for brain in entry.recipients
        } == numbers
        assert all(
            entry.command.kind == "break_turn" and entry.command.direction == direction
            for entry in entries
        )

        _poll(shipped.manager, now)

        assert {message["number"] for message in feeds.sent} == numbers
        assert all(message["kind"] == "fly_to" for message in feeds.sent)

    def test_heading(self, shipped: Radio) -> None:
        shipped.radio.command(
            "heading 320", "wingman_heading", False, {"heading_deg": 320}
        )
        assert shipped.said[0] == "Two, Heading 3 2 0."

    @pytest.mark.parametrize(
        ("slots", "said"),
        [
            ({"altitude_m": 300}, "Two, 300 meters."),
            ({"altitude_m": 800}, "Two, 800 meters barometric."),
            (
                {"altitude_m": 300, "reference": "barometric"},
                "Two, 300 meters barometric.",
            ),
        ],
    )
    def test_altitude_reference_as_petrovich(
        self, shipped: Radio, slots: dict[str, int | str], said: str
    ) -> None:
        shipped.radio.command("altitude", "wingman_altitude", False, slots)
        assert shipped.said[0] == said

    def test_altitude_default_reference_reaches_the_command(
        self, feeds: PlayerFeeds
    ) -> None:
        manager = _manager(feeds, "Two")
        radio = Radio(DEFAULT_RULES_DIR, manager)
        radio.radio.command(
            "altitude 300", "wingman_altitude", False, {"altitude_m": 300}
        )
        command = manager._commands.popleft().command
        assert (command.altitude_m, command.ref) == (300, "agl")

    def test_out_of_range_speed_reaches_nobody(self, shipped: Radio) -> None:
        shipped.radio.command("speed 5000", "wingman_speed", False, {"speed_kmh": 5000})
        assert shipped.said == []
        assert shipped.queued() == []

    @pytest.mark.parametrize(
        ("token", "ambiguous"),
        [(None, False), ("wingman_speed", True), ("set_speed", False), ("nope", False)],
    )
    def test_not_understood_is_dropped(
        self, shipped: Radio, token: str | None, ambiguous: bool
    ) -> None:
        """A miss, a tie or one of Petrovich's commands on the radio."""
        error = shipped.radio.command("speed 200", token, ambiguous, {"speed_kmh": 200})
        assert error is False
        assert shipped.said == []
        assert shipped.queued() == []

    def test_no_wingman_means_no_answer(self, feeds: PlayerFeeds) -> None:
        radio = Radio(DEFAULT_RULES_DIR, WingbrainManager(feeds))
        radio.radio.command("speed 200", "wingman_speed", False, {"speed_kmh": 200})
        assert radio.said == []

    def test_a_failing_rule_is_reported(
        self, tmp_path: Path, feeds: PlayerFeeds
    ) -> None:
        rules = _rules(
            tmp_path,
            'when.speech("wingman_boom", "boom", "wingman", function(s)\n'
            "  local x = nil + 1\nend)\n",
        )
        radio = Radio(rules, _manager(feeds, "Two"))
        assert radio.radio.command("boom", "wingman_boom", False, None) is True
        assert radio.said == []

    @pytest.mark.parametrize("delay", [0, 2])
    def test_speech_can_fire_a_custom_trigger_in_the_radio_scope(
        self, tmp_path: Path, feeds: PlayerFeeds, delay: int
    ) -> None:
        rules = _rules(
            tmp_path,
            f"""
trigger.register("check-internal")
when.speech("wingman_check_custom", "check", "wingman", function()
    trigger.fire("check-internal", {delay})
end)
when.trigger("check-internal", "any", function() say("crew only") end)
when.trigger("check-internal", "wingman", function()
    wingman.hold()
    say("Holding.")
end)
""",
        )
        radio = Radio(rules, _manager(feeds, "Two", "Three"))
        error = radio.radio.command(
            "check", "wingman_check_custom", False, None, frozenset({3})
        )
        assert not error
        if delay:
            assert radio.said == []
            assert radio.queued() == []
            radio.rule_set.advance_delayed_triggers(100.0, radio.sandbox, None)
            assert radio.said == []
            radio.rule_set.advance_delayed_triggers(102.0, radio.sandbox, None)
        assert radio.said == ["Three, Holding."]
        assert radio.queued() == [{"kind": "hold", "number": 3}]


class TestWingmanTriggers:
    LUA = (
        'when.trigger("wingman-arrived", "wingman", function()\n'
        "  wingman.hold()\n"
        '  say("At the point, number " .. param.wingman() .. ".")\n'
        "end)\n"
        'when.trigger("wingman-lost", "wingman", function()\n'
        "  wingman.rejoin()\n"
        '  say("Number " .. param.wingman() .. " is down.")\n'
        "end)\n"
    )

    def test_runs_for_its_wingman_who_speaks(
        self, tmp_path: Path, feeds: PlayerFeeds
    ) -> None:
        radio = Radio(_rules(tmp_path, self.LUA), _manager(feeds, "Two", "Three"))
        lines, error = radio.radio.trigger(WINGMAN_ARRIVED, 3)
        assert (lines, error) == ([], False)
        assert radio.said == ["Three, At the point, number 3."]
        assert radio.queued() == [{"kind": "hold", "number": 3}]

    def test_lost_is_spoken_by_petrovich_and_addresses_the_rest(
        self, tmp_path: Path, feeds: PlayerFeeds
    ) -> None:
        radio = Radio(_rules(tmp_path, self.LUA), _manager(feeds, "Two", "Three"))
        lines, error = radio.radio.trigger(WINGMAN_LOST, 2)
        assert (lines, error) == (["Number 2 is down."], False)
        assert radio.said == []
        assert radio.queued() == [{"kind": "rejoin", "number": None}]

    def test_scope_is_cleared_after_a_trigger(
        self, tmp_path: Path, feeds: PlayerFeeds
    ) -> None:
        radio = Radio(_rules(tmp_path, self.LUA), _manager(feeds, "Two"))
        radio.radio.trigger(WINGMAN_ARRIVED, 2)
        assert radio.ctx.wingman_scope.number is None
        assert radio.ctx.wingman_scope.addressed == []

    @pytest.mark.parametrize(
        ("trigger", "role"),
        [("wingman-arrived", "any"), ("takeoff", "wingman"), ("wingman-lost", "pilot")],
    )
    def test_role_and_trigger_must_pair(
        self, tmp_path: Path, trigger: str, role: str
    ) -> None:
        lua = f'when.trigger("{trigger}", "{role}", function() end)\n'
        sandbox = RuleSandbox()
        ctx = ActionContext(console=CrewConsole(store=ContactStore()))
        rule_set = RuleSet.load(_rules(tmp_path, lua), sandbox, ACTION_NAMESPACES, ctx)
        assert len(rule_set.failures) == 1
        assert "role wingman" in rule_set.failures[0].reason

    def test_an_any_binding_never_runs_for_a_wingman(self, tmp_path: Path) -> None:
        lua = 'when.trigger("takeoff", "any", function() say("Petrovich.") end)\n'
        sandbox = RuleSandbox()
        ctx = ActionContext(console=CrewConsole(store=ContactStore()))
        rule_set = RuleSet.load(_rules(tmp_path, lua), sandbox, ACTION_NAMESPACES, ctx)
        assert run_trigger_handlers(rule_set, "takeoff", "wingman", sandbox).lines == []
        assert run_trigger_handlers(rule_set, "takeoff", "pilot", sandbox).lines == [
            "Petrovich."
        ]

    def test_param_wingman_is_nil_outside(self, tmp_path: Path) -> None:
        lua = (
            'when.trigger("takeoff", "any", function()\n'
            '  if param.wingman() == nil then say("none") end\nend)\n'
        )
        sandbox = RuleSandbox()
        ctx = ActionContext(console=CrewConsole(store=ContactStore()))
        rule_set = RuleSet.load(_rules(tmp_path, lua), sandbox, ACTION_NAMESPACES, ctx)
        assert run_trigger_handlers(rule_set, "takeoff", "pilot", sandbox).lines == [
            "none"
        ]


def test_lua_reads_current_mission_unit_ids(tmp_path: Path, feeds: PlayerFeeds) -> None:
    lua = """
when.trigger("takeoff", "any", function()
    local ids = param.wingbrain_unit_ids()
    if type(ids) ~= "table" then return end
    local count = 0
    for _ in pairs(ids) do count = count + 1 end
    say(string.format("%s/%s/%s/%s/%d",
        tostring(param.player_unit_id()), tostring(ids[2]), tostring(ids[3]),
        tostring(ids[4]), count))
    ids[4] = "changed"
    if param.wingbrain_unit_ids()[4] == "changed" then say("mutation leaked") end
end)
"""
    roster = _roster(
        1,
        ("Two", "Mi-24P", False),
        ("Three", "Mi-24P", True),
        ("Four", "Mi-24P", False),
        ("Five", "Mi-24P", False),
    )
    roster["player_unit_id"] = 101
    roster["members"][0]["unit_id"] = 309
    roster["members"][1]["unit_id"] = 555
    roster["members"][2]["unit_id"] = 912
    feeds.roster = roster
    feeds.units = {"Two": (12, 40.0), "Four": (14, 40.0), "Five": (15, 40.0)}
    manager = WingbrainManager(feeds, theatre=lambda: "Caucasus", visual_rejoin=False)
    mission_sequence = 1
    ctx = ActionContext(
        console=CrewConsole(store=ContactStore()),
        flight_unit_ids=lambda: manager.rule_unit_ids(mission_sequence),
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(_rules(tmp_path, lua), sandbox, ACTION_NAMESPACES, ctx)
    assert rule_set.failures == ()

    def read() -> str:
        result = run_trigger_handlers(rule_set, "takeoff", "pilot", sandbox)
        assert not result.error
        [line] = result.lines
        return line

    assert read() == "nil/nil/nil/nil/0"
    manager.poll(1, 0.0)
    assert read() == "101/309/nil/912/2"
    assert [member.number for member in manager.wingbrains] == [2, 4, 5]

    roster["members"].pop(0)
    manager.poll(1, 1.0)
    assert read() == "101/nil/nil/912/1"

    feeds.down = True
    manager.poll(1, 2.0)
    assert read() == "nil/nil/nil/nil/0"
    assert [member.number for member in manager.wingbrains] == [4, 5]
    feeds.down = False
    manager.poll(1, 3.0)
    assert read() == "101/nil/nil/912/1"

    mission_sequence = 2
    assert read() == "nil/nil/nil/nil/0"
    manager.poll(2, 4.0)
    assert read() == "nil/nil/nil/nil/0"
    feeds.roster = {**_roster(2), "player_unit_id": 402}
    manager.poll(2, 5.0)
    assert read() == "402/nil/nil/nil/0"
    feeds.roster = _stop(2)
    manager.poll(2, 6.0)
    assert read() == "nil/nil/nil/nil/0"


class TestTriggerEvents:
    def test_start_on_creation(self, feeds: PlayerFeeds) -> None:
        manager = _manager(feeds, "Two", "Three")
        assert manager.take_triggers() == [(WINGMAN_START, 2), (WINGMAN_START, 3)]
        assert manager.take_triggers() == []

    def test_damaged_once_per_drop_not_on_first_reading(
        self, feeds: PlayerFeeds
    ) -> None:
        manager = _manager(feeds, "Two")
        now = _poll(manager, 0.0, 2)
        manager.take_triggers()
        feeds.units["Two"] = (10, 30.0)
        now = _poll(manager, now, 2)
        assert manager.take_triggers() == [(WINGMAN_DAMAGED, 2)]

    def test_damaged_again_only_after_the_cooldown(self, feeds: PlayerFeeds) -> None:
        manager = _manager(feeds, "Two")
        now = _poll(manager, 0.0, 2)
        manager.take_triggers()
        life = 30.0
        burning_ticks = int(DAMAGED_COOLDOWN_S / WINGBRAIN_TICK_S)
        fired = []
        for _ in range(burning_ticks + 1):
            life -= 0.1
            feeds.units["Two"] = (10, life)
            now = _poll(manager, now)
            fired.append(manager.take_triggers())
        assert fired[0] == [(WINGMAN_DAMAGED, 2)]
        assert fired[1:-1] == [[]] * (burning_ticks - 1)
        assert fired[-1] == [(WINGMAN_DAMAGED, 2)]

    def test_lost_when_gone(self, feeds: PlayerFeeds) -> None:
        manager = _manager(feeds, "Two")
        now = _poll(manager, 0.0)
        manager.take_triggers()
        del feeds.units["Two"]
        _poll(manager, now, int(WINGMAN_GONE_AFTER_S / WINGBRAIN_TICK_S) + 2)
        assert manager.take_triggers() == [(WINGMAN_LOST, 2)]

    def test_no_lost_on_mission_stop(self, feeds: PlayerFeeds) -> None:
        manager = _manager(feeds, "Two")
        manager.take_triggers()
        feeds.roster = None
        manager.poll(1, 1.0)
        assert manager.take_triggers() == []

    def test_arrived(self, feeds: PlayerFeeds) -> None:
        manager = _manager(feeds, "Two")
        now = _poll(manager, 0.0)
        brain = manager.wingbrains[0]
        assert brain.state is not None and brain.state.x_m is not None
        manager.submit(
            {"kind": "fly_to", "x": round(brain.state.x_m), "z": round(brain.state.z_m)}
        )
        manager.take_triggers()
        _poll(manager, now, 2)
        assert (WINGMAN_ARRIVED, 2) in manager.take_triggers()

    def test_separated_once_and_rearms_within_rejoined(
        self, feeds: PlayerFeeds
    ) -> None:
        manager = _manager(feeds, "Two")
        manager.take_triggers()
        feeds.player_lat = 42.0 + (SEPARATED_M + 200.0) / _M_PER_DEG_LAT
        now = _poll(manager, 0.0, 3)
        assert manager.take_triggers() == [(WINGMAN_SEPARATED, 2)]
        feeds.player_lat = 42.0 + (REJOINED_M + 200.0) / _M_PER_DEG_LAT
        now = _poll(manager, now, 2)
        feeds.player_lat = 42.0 + (SEPARATED_M + 200.0) / _M_PER_DEG_LAT
        now = _poll(manager, now, 2)
        assert manager.take_triggers() == []  # never came within REJOINED_M
        feeds.player_lat = 42.0
        now = _poll(manager, now, 2)
        feeds.player_lat = 42.0 + (SEPARATED_M + 200.0) / _M_PER_DEG_LAT
        _poll(manager, now, 2)
        assert manager.take_triggers() == [(WINGMAN_SEPARATED, 2)]

    def test_no_separation_while_commanded_away(self, feeds: PlayerFeeds) -> None:
        manager = _manager(feeds, "Two")
        now = _poll(manager, 0.0)
        manager.submit({"kind": "hold"})
        manager.take_triggers()
        feeds.player_lat = 42.0 + (SEPARATED_M + 200.0) / _M_PER_DEG_LAT
        _poll(manager, now, 3)
        assert manager.take_triggers() == []

    def test_no_separation_without_the_player(self, feeds: PlayerFeeds) -> None:
        manager = _manager(feeds, "Two")
        manager.take_triggers()
        feeds.player_lat = None
        _poll(manager, 0.0, 3)
        assert manager.take_triggers() == []


class TestSeams:
    def test_petrovich_never_enables_a_wingman_rule(self) -> None:
        console = CrewConsole(store=ContactStore())
        console.set_enabled_rule_ids(
            frozenset({"wingman_speed", "set_speed"}),
            {"wingman_speed": "wingman", "set_speed": "flight_control"},
        )
        assert console.enabled_rule_ids == frozenset({"set_speed"})

    def test_rule_channel(self) -> None:
        assert rule_channel("wingman") == "radio"
        assert rule_channel("always") == "ics"

    def _item(self, channel: str | None) -> dict[str, Any]:
        item: dict[str, Any] = {
            "transcript": "speed 200",
            "confidence": 0.9,
            "token": "wingman_speed",
            "match_ratio": 1.0,
            "verb_anchored": True,
            "ambiguous": False,
            "slots": {"speed_kmh": 200},
            "t_wall": 1.0,
        }
        if channel is not None:
            item["channel"] = channel
        return item

    def test_a_radio_transcript_goes_to_the_wingmen_only(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        console = CrewConsole(store=ContactStore())
        calls: list[tuple[object, ...]] = []
        console.radio_rule_runner = lambda *args: calls.append(args) or True
        monkeypatch.setattr(
            console,
            "handle_transcript",
            lambda *a, **k: pytest.fail("Petrovich ran it"),
        )
        item = self._item("radio")
        for addressee in (True, 17, "two", {}):
            _dispatch_transcripts(
                [{**item, "radio_addressee": addressee}], console, 0.0
            )
        _dispatch_transcripts([item, {**item, "radio_addressee": 2}], console, 0.0)
        assert calls == [
            ("speed 200", "wingman_speed", False, {"speed_kmh": 200}, None),
            ("speed 200", "wingman_speed", False, {"speed_kmh": 200}, 2),
        ]
        assert console.action_file_error_pending is True

    def test_an_intercom_transcript_is_petrovichs(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        console = CrewConsole(store=ContactStore())
        console.radio_rule_runner = lambda *args: pytest.fail("wingmen ran it")
        handled: list[str] = []
        monkeypatch.setattr(
            console, "handle_transcript", lambda text, *a, **k: handled.append(text)
        )
        _dispatch_transcripts([self._item(None), self._item("ics")], console, 0.0)
        assert handled == ["speed 200", "speed 200"]


class _Recorder(BaseHTTPRequestHandler):
    recorded = threading.Event()
    bodies: ClassVar[list[tuple[str, dict[str, Any]]]] = []

    def _record(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        self.bodies.append((self.path, json.loads(self.rfile.read(length) or b"{}")))
        self.recorded.set()
        payload = b'{"version": "v", "accepted": [], "rejected": []}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_POST = _record
    do_PUT = _record

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture
def adapter() -> Iterator[str]:
    _Recorder.bodies = []
    _Recorder.recorded.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Recorder)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        thread.join(timeout=5)


class TestAudioAdapterSeam:
    def test_wingman_speech_uses_the_radio_service(self, adapter: str) -> None:
        speech = WingmanSpeech(RadioClient(adapter))
        speech.open()
        try:
            speech.say(2, "Two, Heading three two zero.", "readback")
            assert _Recorder.recorded.wait(2)
        finally:
            speech.close()
        ((path, body),) = _Recorder.bodies
        assert path == "/transmit"
        assert body["from"] == "wingman-2"
        assert body["speech"] == "Two, Heading three two zero."
        assert body["data"] == {"kind": "readback"}

    def test_wingman_rules_are_pushed_on_the_radio(self, adapter: str) -> None:
        AudioAdapterClient(base_url=adapter).put_rules(
            "v", [("wingman_speed", ("speed <speed_kmh:quantity>",), "wingman")]
        )
        ((path, body),) = _Recorder.bodies
        assert path == "/rules"
        assert body["rules"][0]["channel"] == "radio"
