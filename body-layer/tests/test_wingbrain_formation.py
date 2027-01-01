"""Formation selection and paired steering through the shipped radio rules."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import pytest
from test_wingbrain_lifecycle import _roster, _stop
from test_wingbrain_radio import _M_PER_DEG_LAT, PlayerFeeds, Radio, _manager, _poll

from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from rules.actions import ACTION_NAMESPACES, ActionContext
from rules.engine import RuleSet, run_trigger_handlers
from rules.loader import DEFAULT_RULES_DIR
from rules.sandbox import RuleSandbox
from wingbrain.commands import WingmanCommand
from wingbrain.formation import follow_goal, supports_shape
from wingbrain.manager import WINGBRAIN_TICK_S, WingbrainManager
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
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 1)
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

    heading_reply = flight.said.copy()
    for addressee in (None, 2):
        flight.radio.receive(
            RadioCommand(
                "formation wedge spread",
                "wingman_formation",
                {"formation": "wedge:spread"},
                frozenset({2, 4}),
                addressee=addressee,
            )
        )
    now = _poll(manager, now)
    assert two.goal_id == two_id
    assert four.goal_id == four_id
    assert flight.said == heading_reply

    flight.radio.receive(
        RadioCommand(
            "Flight, formation wedge spread",
            "wingman_formation",
            {"formation": "wedge:spread"},
            frozenset({2, 4}),
            addressee="flight",
        )
    )
    now = _poll(manager, now)
    assert _lua_do(tmp_path, manager, "say(wingman.get_formation().spacing)") == [
        "normal"
    ]
    assert _lua_do(
        tmp_path, manager, "for n = 2, 4 do say(wingman.get_position(n).right_m) end"
    ) == ["600", "-300", "600"]
    assert two.goal is not None and two.goal.right_m == 600
    assert four.goal is not None and four.goal.right_m == 600
    assert four.goal.lead_slot == 3
    assert four.goal_id != four_id
    assert three.goal is not None and three.goal.kind == "fly"
    assert flight.said[-2:] == [
        "Two, Requested wedge formation, spread spacing.",
        "Four.",
    ]
    spread_id = four.goal_id
    assert not manager.request_formation("finger four")
    now = _poll(manager, now)
    assert four.goal_id == spread_id

    _rejoin(flight)
    now = _poll(manager, now)
    assert three.goal is not None and three.goal.leader == 1
    assert four.goal is not None and four.goal.lead_slot == 3
    assert four.goal_id == spread_id

    # Starting another paired goal uses Four's received offset immediately.
    _heading(flight)
    _poll(manager, now)
    assert four.goal_id == spread_id


def test_native_comparison_sends_steering_only_to_three(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 2)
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
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 1)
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


def _lua_do(
    root: Path,
    manager: WingbrainManager,
    script: str,
    *,
    sequence: int = 1,
    recipients: frozenset[int] | None = None,
) -> list[str]:
    path = root / "formation.lua"
    path.write_text(f'when.trigger("takeoff", "any", function()\n{script}\nend)')
    sandbox = RuleSandbox()
    ctx = ActionContext(
        console=CrewConsole(store=ContactStore()),
        wingman_command=lambda data: manager.submit_rule(data, sequence),
        wingman_radio_command=lambda data, eligible, four_heard: manager.submit_rule(
            data, sequence, eligible, four_heard
        ),
        wingman_formation=lambda action, args, eligible: manager.formation_rule(
            action, args, sequence, 100.0, eligible
        ),
    )
    ctx.wingman_scope.begin(recipients=recipients)
    rules = RuleSet.load(root, sandbox, ACTION_NAMESPACES, ctx)
    assert rules.failures == ()
    result = run_trigger_handlers(rules, "takeoff", "pilot", sandbox)
    assert not result.error
    return result.lines


def test_native_lua_preset_sends_only_latest_request_on_poll(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 2)
    feeds = PlayerFeeds()
    manager = _manager(feeds, "Two", "Three")
    assert _lua_do(
        tmp_path,
        manager,
        """
        wingman.set_formation("wedge")
        say(wingman.get_formation().shape)
        wingman.set_formation("echelon left", nil, "queued")
        say(wingman.get_formation().shape)
        wingman.set_formation("echelon right")
        say(wingman.get_formation().shape)
        """,
    ) == ["wedge", "echelon left", "echelon right"]
    assert feeds.sent == []
    now = _poll(manager, 0)
    _poll(manager, now)
    assert feeds.sent == [
        {"kind": "formation", "sequence": 1, "formation": "echelon right"}
    ]


@pytest.mark.parametrize("change", ["mission", "roster", "link", "stop"])
def test_pending_lua_preset_respects_flight_scope(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 0)
    feeds = PlayerFeeds()
    manager = _manager(feeds, "Two", "Three")
    script = 'wingman.set_formation("wedge"); say("accepted")'
    assert _lua_do(tmp_path, manager, script, recipients=frozenset({2})) != ["accepted"]
    assert _lua_do(tmp_path, manager, script, sequence=2) != ["accepted"]
    now = _poll(manager, 0)
    assert feeds.sent == []
    assert _lua_do(tmp_path, manager, script, recipients=frozenset({2, 3})) == [
        "accepted"
    ]
    assert feeds.sent == []

    assert feeds.roster is not None
    if change == "mission":
        feeds.roster = {**feeds.roster, "sequence": 2}
        manager.poll(2, now + 1)
    elif change == "roster":
        feeds.roster = _roster(1, ("Two", "Mi-24P", False))
        _poll(manager, now)
    elif change == "link":
        feeds.down = True
        now = _poll(manager, now)
        feeds.down = False
        _poll(manager, now)
    else:
        feeds.roster = _stop(1)
        _poll(manager, now)
    assert feeds.sent == []


@pytest.mark.parametrize("radio_delivered", [True, False])
def test_radio_preset_supersedes_an_older_lua_request_on_delivery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    radio_delivered: bool,
) -> None:
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 2)
    feeds = PlayerFeeds()
    manager = _manager(feeds, "Two", "Three")
    radio = Radio(DEFAULT_RULES_DIR, manager)
    assert _lua_do(tmp_path, manager, 'wingman.set_formation("echelon right")') == []
    feeds.down = not radio_delivered
    radio.radio.receive(
        RadioCommand(
            "Flight, formation wedge",
            "wingman_formation",
            {"formation": "wedge"},
            frozenset({2, 3}),
            addressee="flight",
        )
    )
    feeds.down = False
    expected_shape = "wedge" if radio_delivered else "echelon right"
    assert radio.said == [
        "Two, Requested wedge formation."
        if radio_delivered
        else "Two, Unable to send formation request.",
        "Three.",
    ]
    assert _lua_do(tmp_path, manager, "say(wingman.get_formation().shape)") == [
        expected_shape
    ]
    _poll(manager, 0)
    assert feeds.sent == [
        {"kind": "formation", "sequence": 1, "formation": expected_shape}
    ]


def test_lua_preset_can_change_while_radio_transport_is_in_progress(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 2)
    feeds = PlayerFeeds()
    manager = _manager(feeds, "Two", "Three")
    sending = Event()
    release = Event()
    post = feeds.post_wingman_goal

    def send(message: dict[str, object]) -> None:
        if message["formation"] == "wedge":
            sending.set()
            assert release.wait(5)
        post(message)

    monkeypatch.setattr(feeds, "post_wingman_goal", send)
    with ThreadPoolExecutor(max_workers=2) as workers:
        radio_result = workers.submit(manager.request_formation, "wedge")
        try:
            assert sending.wait(2)
            lua_result = workers.submit(
                _lua_do,
                tmp_path,
                manager,
                'wingman.set_formation("echelon left"); say(wingman.get_formation().shape)',
            )
            assert lua_result.result(timeout=2) == ["echelon left"]
            assert feeds.sent == []
        finally:
            release.set()
        assert radio_result.result(timeout=2)

    assert _lua_do(tmp_path, manager, "say(wingman.get_formation().shape)") == [
        "echelon left"
    ]
    _poll(manager, 0)
    assert feeds.sent == [
        {"kind": "formation", "sequence": 1, "formation": "wedge"},
        {"kind": "formation", "sequence": 1, "formation": "echelon left"},
    ]


def test_lua_formation_round_trip_detach_and_rejoin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 0)
    feeds = PlayerFeeds()
    manager = _manager(feeds, "Two")
    now = _poll(manager, 0)
    assert _lua_do(
        tmp_path,
        manager,
        """
        local preset = wingman.get_formation()
        if preset.shape == nil then say("unknown preset") end
        wingman.set_formation("echelon left")
        preset = wingman.get_formation()
        say(preset.shape .. " " .. preset.spacing)
        wingman.set_lead(2, "unit_id", 9007199254740991)
        wingman.set_position(2, -120, 45, 80)
        local lead = wingman.get_lead(2)
        local position = wingman.get_position(2)
        if lead.flight_number == nil then say(string.format("%d", lead.unit_id)) end
        say(string.format("%d/%d/%d", position.forward_m, position.right_m, position.up_m))
        position.right_m = 999
        say(tostring(wingman.get_position(2).right_m))
        """,
    ) == [
        "unknown preset",
        "echelon left normal",
        "9007199254740991",
        "-120/45/80",
        "45",
    ]
    now = _poll(manager, now)
    follows = [message for message in feeds.sent if message["kind"] == "follow"]
    assert follows[-1] == {
        "sequence": 1,
        "number": 2,
        "goal_id": manager.wingbrains[0].goal_id,
        "kind": "follow",
        "lead_unit_id": 9007199254740991,
        "forward_m": -120,
        "right_m": 45,
        "up_m": 80,
    }

    assert _lua_do(tmp_path, manager, 'wingman.detach(); say("detached")') == [
        "detached"
    ]
    now = _poll(manager, now, ticks=2)
    assert feeds.sent[-1]["kind"] == "fly"
    assert feeds.sent[-1]["speed_kmh"] == 180
    assert feeds.sent[-1]["altitude_m"] == 300
    assert _lua_do(
        tmp_path, manager, 'wingman.rejoin(2); say("rejoining")', sequence=2
    ) != ["rejoining"]
    now = _poll(manager, now)
    assert feeds.sent[-1]["kind"] == "fly"
    assert _lua_do(tmp_path, manager, 'wingman.rejoin(2); say("rejoining")') == [
        "rejoining"
    ]
    now = _poll(manager, now)
    assert feeds.sent[-1]["kind"] == "follow"
    assert feeds.sent[-1]["lead_unit_id"] == 9007199254740991

    feeds.roster = _roster(2, ("Two", "Mi-24P", False))
    manager.poll(2, now + 1)
    assert _lua_do(
        tmp_path,
        manager,
        'if wingman.get_position(2).forward_m == nil then say("default") end',
        sequence=2,
    ) == ["default"]
    assert manager.wingbrains[0].goal is None


def test_lua_flight_lead_identity_cycle_and_recipient_scope(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 0)
    feeds = PlayerFeeds()
    roster = _roster(
        1,
        ("Two", "Mi-24P", False),
        ("Three", "Mi-24P", True),
        ("Four", "Mi-24P", False),
    )
    roster["player_unit_id"] = 101
    for row in roster["members"]:
        row["unit_id"] = 100 + row["number"]
    feeds.roster = roster
    feeds.units = {"Two": (12, 40.0), "Four": (14, 40.0)}
    manager = WingbrainManager(feeds, theatre=lambda: "Caucasus", visual_rejoin=False)
    now = _poll(manager, 0, ticks=2)
    assert _lua_do(
        tmp_path,
        manager,
        """
        wingman.set_lead(2, "flight_number", 3)
        local lead = wingman.get_lead(2)
        say(string.format("%d/%d", lead.flight_number, lead.unit_id))
        wingman.set_lead(2, "unit_id", 104)
        lead = wingman.get_lead(2)
        say(string.format("%d/%d", lead.flight_number, lead.unit_id))
        """,
        recipients=frozenset({2}),
    ) == ["3/103", "4/104"]
    assert _lua_do(
        tmp_path,
        manager,
        'wingman.set_lead(4, "flight_number", 2); say("cycle accepted")',
    ) != ["cycle accepted"]
    assert _lua_do(
        tmp_path,
        manager,
        'wingman.set_lead(2, "unit_id", 102); say("self accepted")',
    ) != ["self accepted"]
    assert _lua_do(
        tmp_path,
        manager,
        'wingman.set_position(4, -10, 20); say("wrong recipient accepted")',
        recipients=frozenset({2}),
    ) != ["wrong recipient accepted"]
    assert _lua_do(
        tmp_path,
        manager,
        'wingman.set_position(3, -10, 20); say("human accepted")',
    ) != ["human accepted"]
    now = _poll(manager, now)
    assert [message["number"] for message in feeds.sent] == [2, 2]

    assert (
        _lua_do(
            tmp_path,
            manager,
            'wingman.set_lead(2, "flight_number", 3); wingman.set_position(4, -10, 20)',
        )
        == []
    )
    now = _poll(manager, now)
    assert manager.wingbrains[1].goal is not None
    assert manager.wingbrains[1].goal.kind == "follow"
    assert _lua_do(tmp_path, manager, 'wingman.set_formation("wedge")') == []
    _poll(manager, now)
    two, four = manager.wingbrains
    assert two.goal is not None and two.goal.lead_slot == 3
    assert four.goal is not None and four.goal.kind == "rejoin"


def test_detach_keeps_independent_task_until_completion(tmp_path: Path) -> None:
    feeds = PlayerFeeds()
    manager = _manager(feeds, "Two")
    now = _poll(manager, 0)
    assert _lua_do(tmp_path, manager, "wingman.fly_to(100000, 100000)") == []
    now = _poll(manager, now)
    wingman = manager.wingbrains[0]
    assert wingman.goal is not None and wingman.goal.kind == "fly_to"
    goal = wingman.goal
    assert _lua_do(tmp_path, manager, "wingman.detach(2)") == []
    now = _poll(manager, now)
    assert wingman.goal is goal

    # An arrival/engagement end requests the usual fallback. Detach replaces
    # it with independent flight using the current aircraft state.
    wingman.command(WingmanCommand(kind="rejoin"))
    _poll(manager, now)
    assert wingman.goal is not None and wingman.goal.kind == "fly"
    assert feeds.sent[-1]["kind"] == "fly"


def test_custom_position_cannot_activate_a_default_lead_cycle(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 0)
    manager = _manager(PlayerFeeds(), "Two", "Three", "Four")
    assert _lua_do(tmp_path, manager, 'wingman.set_lead(3, "flight_number", 4)') == []
    assert _lua_do(
        tmp_path, manager, 'wingman.set_position(4, -10, 20); say("cycle accepted")'
    ) != ["cycle accepted"]
    _poll(manager, 0, ticks=2)
    assert manager.wingbrains[1].goal is not None
    assert manager.wingbrains[1].goal.lead_slot == 4
    assert manager.wingbrains[2].goal is None
