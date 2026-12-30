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
from belief.effector_sequences import Row, SwitchRow, WaitRow, make_effector_table
from body import ConsolePerceptionRunner, RuleRuntime
from rules.actions import ACTION_NAMESPACES, ActionContext, TableRowSpec
from rules.engine import RuleSet, run_trigger_handlers
from rules.sandbox import RuleSandbox


@pytest.mark.parametrize("delay", [0, 2])
def test_a_fired_trigger_runs_its_rule_and_the_rules_table_is_written(
    tmp_path: Path,
    delay: int,
) -> None:
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir()
    # No `.md` sequences at all: every write below comes from the rules.
    (rules_dir / "seat.lua").write_text(
        'trigger.register("seat-check")\n'
        'when.trigger("seat-copilot", "any", function()\n'
        f'  trigger.fire("seat-check", {delay})\n'
        "end)\n"
        'when.trigger("seat-check", "pilot", function()\n'
        "  local t = effector.sequence()\n"
        '  t.row("observ", "on")\n'
        "  effector.execute(t)\n"
        "end)\n"
        'when.trigger("seat-pilot", "copilot", function()\n'
        "  local t = effector.sequence()\n"
        '  t.row("weapon_safety", "armed")\n'
        "  effector.execute(t)\n"
        "end)\n",
        encoding="utf-8",
    )
    _sequences, registry = _fixture_effector_config()

    def setup(
        runner: ConsolePerceptionRunner, crew_console: CrewConsole
    ) -> RuleRuntime:
        def request(
            specs: list[TableRowSpec], step: float | None, label: str
        ) -> str | None:
            rows: list[Row] = [
                WaitRow(wait_s=spec)
                if isinstance(spec, float)
                else SwitchRow(None, spec[0], spec[1], spec[2], "")
                for spec in specs
            ]
            crew_console.queue_effector_table(
                make_effector_table(rows, step, label, registry)
            )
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
        assert _wait_for(
            lambda: _SEAT_COPILOT_WRITE in aircraft_client.cockpit_switch_writes
        )
        aircraft_client.ai_pilot_wheel_state = _seat_sample("pilot")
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
