"""The poll loop's half of the Lua trigger rules: a trigger fired in the
real poll loop runs the rules bound to it, a table a rule executes is
enqueued, and the engine writes it. Reuses `test_body.py`'s seat-change
poll-loop harness."""

from __future__ import annotations

from pathlib import Path
from threading import Event

import pytest
from test_body import (
    _SEAT_COPILOT_WRITE,
    _SEAT_PILOT_WRITE,
    _fixture_effector_config,
    _seat_sample,
    _start_effector_poll_loop,
    _wait_for,
)

from belief.crew_console import CrewConsole
from belief.effector_sequences import EffectorTrigger
from body import (
    ConsolePerceptionRunner,
    RuleRuntime,
    _load_effector_config,
    _make_rule_effector_table,
)
from rules.actions import ACTION_NAMESPACES, ActionContext, TableRowSpec
from rules.engine import RuleSet, run_trigger_handlers
from rules.loader import DEFAULT_RULES_DIR
from rules.sandbox import RuleSandbox


@pytest.mark.parametrize("delay", [0, 2])
def test_a_fired_trigger_runs_its_rule_and_the_rules_table_is_written(
    tmp_path: Path,
    delay: int,
) -> None:
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir()
    (rules_dir / "seat.lua").write_text(
        'trigger.register("seat-check")\n'
        'when.trigger("seat-copilot", "any", function()\n'
        f'  trigger.fire("seat-check", {delay})\n'
        "end)\n"
        'when.trigger("seat-check", "pilot", function()\n'
        "  local t = effector.sequence()\n"
        "  t.wait(1)\n"
        '  t.row("observ", "on")\n'
        "  effector.execute(t)\n"
        "end)\n"
        'when.trigger("seat-pilot", "copilot", function()\n'
        "  local t = effector.sequence()\n"
        '  t.row("weapon_safety", "armed")\n'
        "  effector.execute(t)\n"
        "end)\n"
        'when.trigger("seat-copilot", "any", function() error("rule failed") end)\n',
        encoding="utf-8",
    )
    _sequences, registry = _fixture_effector_config()
    queued_origins: list[EffectorTrigger | None] = []

    def setup(
        runner: ConsolePerceptionRunner, crew_console: CrewConsole
    ) -> RuleRuntime:
        def request(
            specs: list[TableRowSpec], step: float | None, label: str
        ) -> str | None:
            table = _make_rule_effector_table(specs, step, label, registry)
            queued_origins.append(table.origin)
            crew_console.queue_effector_table(table)
            return None

        ctx = ActionContext(
            console=crew_console,
            validate_effector_row=lambda _n, _v: None,
            request_effector_table=request,
            now_sim=lambda: runner.last_t_sim,
        )
        sandbox = RuleSandbox()
        rule_set = RuleSet.load(rules_dir, sandbox, ACTION_NAMESPACES, ctx)
        assert rule_set.failures == ()

        def run(trigger: str, role: str) -> tuple[list[str], bool]:
            config = runner.aircraft_config
            outcome = run_trigger_handlers(
                rule_set, trigger, role, sandbox, config.type_name if config else None
            )
            if trigger == "seat-copilot":
                seat_trigger_ran.set()
            return outcome.lines, outcome.error

        crew_console.trigger_rule_runner = run
        return RuleRuntime(sandbox, ctx, rules_dir, rule_set)

    seat_trigger_ran = Event()
    aircraft_client, runner, _crew_console, stop_event, poll_thread = (
        _start_effector_poll_loop(tmp_path, ({}, registry), setup_rules=setup)
    )
    try:
        aircraft_client.ai_pilot_wheel_state = _seat_sample("operator")
        assert seat_trigger_ran.wait(timeout=5.0)
        if delay:
            aircraft_client._telemetry["dcs_model_time_s"] = 51.0
            assert _wait_for(lambda: runner.last_t_sim == 51.0)
            assert aircraft_client.cockpit_switch_writes == []
            aircraft_client._telemetry["dcs_model_time_s"] = 52.0
        assert _wait_for(lambda: bool(runner.effector_state.table_queue))
        # The table has already been accepted for the pilot role. It should
        # complete after the seat changes, ahead of the newly queued table.
        aircraft_client.ai_pilot_wheel_state = _seat_sample("pilot")
        assert _wait_for(lambda: len(queued_origins) == 2)
        assert aircraft_client.cockpit_switch_writes == []
        aircraft_client._telemetry["dcs_model_time_s"] = 53.0
        assert _wait_for(
            lambda: _SEAT_PILOT_WRITE in aircraft_client.cockpit_switch_writes
        )
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
    assert aircraft_client.cockpit_switch_writes == [
        _SEAT_COPILOT_WRITE,
        _SEAT_PILOT_WRITE,
    ]
    assert queued_origins == [
        None if delay else EffectorTrigger.SEAT_COPILOT,
        EffectorTrigger.SEAT_PILOT,
    ]


@pytest.mark.parametrize("airborne", [False, True])
def test_shipped_cockpit_start_rules_still_dispatch_after_mission_restart(
    tmp_path: Path, airborne: bool
) -> None:
    registries, config_error, _polled = _load_effector_config()
    assert not config_error
    registry = registries["mi-24p"]
    queued: list[tuple[EffectorTrigger | None, str]] = []

    def setup(
        runner: ConsolePerceptionRunner, crew_console: CrewConsole
    ) -> RuleRuntime:
        def make_table(
            specs: list[TableRowSpec], step: float | None, label: str
        ) -> str | None:
            table = _make_rule_effector_table(specs, step, label, registry)
            queued.append((table.origin, Path(label).name))
            crew_console.queue_effector_table(table)
            return None

        context = ActionContext(
            console=crew_console,
            request_effector_table=make_table,
            validate_effector_row=lambda _name, _value: None,
            sun_elevation_deg=lambda: -30.0,
        )
        sandbox = RuleSandbox()
        rules = RuleSet.load(DEFAULT_RULES_DIR, sandbox, ACTION_NAMESPACES, context)
        runtime = RuleRuntime(sandbox, context, DEFAULT_RULES_DIR, rules)
        assert not rules.failures

        def dispatch(trigger: str, role: str) -> tuple[list[str], bool]:
            aircraft = runner.aircraft_config
            result = run_trigger_handlers(
                runtime.rule_set,
                trigger,
                role,
                sandbox,
                aircraft.type_name if aircraft is not None else None,
            )
            return result.lines, result.error

        crew_console.trigger_rule_runner = dispatch
        old_table = _make_rule_effector_table(
            [60.0, ("o_cabin_light", "white", "")], None, "old.lua", registry
        )
        crew_console.queue_effector_table(old_table)
        return runtime

    aircraft_client, runner, _crew_console, stop_event, poll_thread = (
        _start_effector_poll_loop(tmp_path, ({}, registry), setup_rules=setup)
    )
    cabin_light = registry["o_cabin_light"]
    aircraft_client.raw_args = {
        **aircraft_client.raw_args,
        str(cabin_light.arg): cabin_light.values["off"],
    }
    try:
        assert _wait_for(lambda: bool(runner.effector_state.table_queue))
        telemetry = aircraft_client._telemetry
        # Keep the new clock at the old baseline until the reset has landed.
        aircraft_client.mission_start_sequence = 2
        assert _wait_for(lambda: runner.last_mission_start_sequence == 2)
        if airborne:
            telemetry["altitude_agl_m"] = 500.0
        telemetry["dcs_model_time_s"] = 0.5
        assert _wait_for(lambda: len(queued) == (3 if airborne else 2))
        expected = [
            (EffectorTrigger.MISSION_START, "lights.lua"),
            (EffectorTrigger.MISSION_START, "switches.lua"),
        ]
        if airborne:
            expected.append((EffectorTrigger.MISSION_START_IN_AIR, "switches.lua"))
        assert queued == expected
        # The old mission's 60-second wait must not block fresh work.
        assert _wait_for(
            lambda: (
                runner.effector_state.commanded_values.get("o_cabin_light") == "white"
            )
        )
    finally:
        stop_event.set()
        poll_thread.join(timeout=5.0)
    assert not poll_thread.is_alive()
