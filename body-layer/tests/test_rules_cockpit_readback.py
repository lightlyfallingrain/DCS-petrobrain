"""Named cockpit observations through the live rule binding and Lua sandbox."""

from __future__ import annotations

from pathlib import Path

import pytest

from belief.aircraft_config import AircraftConfig, load_aircraft_config
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.effector_registry import EffectorDef, load_polled_config
from body import _bind_rule_cockpit_reads
from rules.actions import ACTION_NAMESPACES, ActionContext
from rules.engine import RuleOutcome, RuleSet, run_rule
from rules.sandbox import RuleSandbox

_SWITCH = EffectorDef(
    name="test_switch",
    source_element="TEST",
    device=1,
    cmd=1,
    arg=100,
    values={"off": 0.0, "on": 1.0, "enabled": 1.0},
    shape="default_2_position_tumb",
)


def _rule(
    path: Path, lua: str, aircraft: AircraftConfig | None
) -> tuple[CrewConsole, RuleSet, RuleSandbox]:
    config = path / "polled.toml"
    config.write_text(
        'effectors = ["test_switch"]\n'
        '[indicators.test_lamp]\narg = 101\nkind = "lamp"\n'
        "[indicators.test_gauge]\narg = 102\n",
        encoding="utf-8",
    )
    registry = {"test_switch": _SWITCH}
    polled, errors, _ = load_polled_config(config, registry, {})
    assert errors == []
    (path / "probe.lua").write_text(
        f'when.speech("probe", "test cockpit", "always", function()\n{lua}\nend)\n',
        encoding="utf-8",
    )
    console = CrewConsole(store=ContactStore(), aircraft_config=aircraft)
    ctx = ActionContext(console=console)
    _bind_rule_cockpit_reads(ctx, {"mi-24p": registry}, {"mi-24p": polled})
    sandbox = RuleSandbox()
    rules = RuleSet.load(path, sandbox, ACTION_NAMESPACES, ctx)
    assert rules.failures == ()
    return console, rules, sandbox


def _run(console: CrewConsole, rules: RuleSet, sandbox: RuleSandbox) -> RuleOutcome:
    config = console.aircraft_config
    return run_rule(rules, "probe", None, sandbox, config.type_name if config else None)


def test_lua_reads_confirmed_positions_and_typed_indicators(tmp_path: Path) -> None:
    aircraft = load_aircraft_config("Mi-24P")
    # A rule file can replace its own reader. It cannot change another file's.
    (tmp_path / "other.lua").write_text(
        "indicator.read = function() return true end\n", encoding="utf-8"
    )
    console, rules, sandbox = _rule(
        tmp_path,
        'say(tostring(effector.read("test_switch")))\n'
        'say(tostring(indicator.read("test_lamp")))\n'
        'say(tostring(indicator.read("test_gauge")))',
        aircraft,
    )

    assert _run(console, rules, sandbox).lines == ["nil", "nil", "nil"]
    console.cockpit_readback = console.cockpit_readback.update(
        aircraft, (100, 101, 102), {"100": 0.98, "101": 0, "102": -0.75, "103": 1}
    )
    console.queue_effector_write("pending", "test_switch", "off", None)
    assert _run(console, rules, sandbox).lines == ["on", "false", "-0.75"]
    assert 103 not in console.cockpit_readback.values

    console.cockpit_readback = console.cockpit_readback.update(
        aircraft, (100, 101, 102), {"100": 0.5, "101": 0.5, "102": 10**400}
    )
    assert _run(console, rules, sandbox).lines == ["nil", "true", "-0.75"]
    console.cockpit_readback = console.cockpit_readback.update(
        aircraft, (100, 101, 102), None
    )
    assert _run(console, rules, sandbox).lines == ["nil", "true", "-0.75"]

    console.reset_for_new_mission()
    console.aircraft_config = load_aircraft_config("Mi-24P")
    assert _run(console, rules, sandbox).lines == ["nil", "nil", "nil"]


@pytest.mark.parametrize("aircraft_type", [None, "Mi-8MT"])
@pytest.mark.parametrize(
    "lua",
    [
        'say(effector.read("test_switch"))',
        'say(tostring(indicator.read("test_lamp")))',
        "say(param.observ())",
        "crew.observ_on()",
        "crew.observ_off()",
    ],
)
def test_unfiltered_rules_fail_on_unsupported_aircraft(
    tmp_path: Path, aircraft_type: str | None, lua: str
) -> None:
    aircraft = load_aircraft_config(aircraft_type) if aircraft_type else None
    console, rules, sandbox = _rule(tmp_path, lua, aircraft)
    outcome = _run(console, rules, sandbox)
    assert outcome.error and not outcome.lines
    assert console.observ_transition is None
    assert console.pending_effector_writes == []


@pytest.mark.parametrize(
    "lua",
    [
        'effector.read("misspelled")',
        'indicator.read("misspelled")',
        "effector.read()",
        "indicator.read(101)",
    ],
)
def test_bad_names_and_arguments_are_rule_errors(tmp_path: Path, lua: str) -> None:
    console, rules, sandbox = _rule(tmp_path, lua, load_aircraft_config("Mi-24P"))
    assert _run(console, rules, sandbox).error
