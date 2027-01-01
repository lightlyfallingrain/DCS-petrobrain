"""Actor-scoped unit sight queries through real Lua dispatch."""

from pathlib import Path

from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from perception.unit_sight import UnitSight, mission_ids_by_object
from rules.actions import ACTION_NAMESPACES, ActionContext
from rules.engine import RuleSet, run_rule
from rules.sandbox import RuleSandbox


def test_lua_unit_sight_uses_the_current_actor_and_fails_closed(tmp_path: Path) -> None:
    player = UnitSight(visible=frozenset({17}), detected=frozenset({17}))
    wingman = UnitSight(visible=frozenset({17}))
    ctx = ActionContext(
        console=CrewConsole(store=ContactStore()),
        player_unit_sight=lambda: player,
        wingman_unit_sight=lambda number: wingman if number == 2 else UnitSight(),
    )
    sandbox = RuleSandbox()
    (tmp_path / "r.lua").write_text(
        """
        when.speech("probe", "x", "always", function(s)
            for i = 1, 2 do
                say(tostring(can_see_unit(17)))
                say(tostring(is_detected(17.0)))
                say(tostring(is_deteceted(17)))
            end
            say(tostring(can_see_unit("17")))
            say(tostring(can_see_unit(17, 18)))
            say(tostring(is_detected()))
            say(tostring(is_detected(0/0)))
            say(tostring(is_detected(2 ^ 53)))
            say(tostring(is_detected(16.5)))
            say(tostring(is_detected({})))
        end)
        """,
        encoding="utf-8",
    )
    rules = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx)
    assert rules.failures == ()

    def read(role: str = "copilot") -> list[str]:
        outcome = run_rule(rules, "probe", None, sandbox, role=role)
        assert not outcome.error
        assert outcome.lines[6:] == ["false"] * 7
        return outcome.lines[:6]

    assert read() == ["true", "true", "true"] * 2
    assert read("wingman") == ["false"] * 6
    ctx.wingman_scope.begin(2)
    assert read("wingman") == ["true", "false", "false"] * 2
    ctx.wingman_scope.begin(2, lost=True)
    assert read("wingman") == ["false"] * 6
    ctx.wingman_scope.end()
    assert read() == ["true", "true", "true"] * 2


def test_mission_id_join_rejects_ambiguous_names_keys_and_ids() -> None:
    world = {
        "dcs_model_time_s": 15,
        "received_wall_clock_s": 25,
        "objects": [
            {"object_id": 1, "unit_name": "A"},
            {"object_id": 2, "unit_name": "B"},
            {"object_id": 3, "unit_name": "B"},
            {"object_id": 4, "unit_name": "C"},
            {"object_id": 4, "unit_name": "X"},
            {"object_id": 9, "unit_name": "D"},
            {"object_id": 8, "unit_name": "E"},
            {"object_id": 7, "unit_name": "F"},
        ],
    }
    velocity = {
        "dcs_model_time_s": 15,
        "received_wall_clock_s": 25,
        "unit_ids": {"A": 9, "B": 6, "C": 11, "E": 10, "F": 10},
    }
    assert mission_ids_by_object(world, velocity, 20.0, 15.0, 3.0, 3.0) == {1: 9}
    assert mission_ids_by_object(world, velocity, 26.0, 15.0, 3.0, 3.0) == {}
    assert mission_ids_by_object(world, velocity, 20.0, 19.0, 3.0, 3.0) == {}
    velocity["dcs_model_time_s"] = 10
    assert mission_ids_by_object(world, velocity, 20.0, 15.0, 3.0, 3.0) == {}
