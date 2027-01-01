"""`when.trigger`, `effector.sequence`/`effector.execute` and `param.*`
through the real sandbox. Synthetic rule files in `tmp_path`;
`config/rules/` is not read."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest

from belief.ai_pilot_wheel import ParkedFlightState
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.effector_sequences import EffectorTable
from belief.flight_authority import FlightAuthorityState
from perception.light_level import (
    EYE_FULL_DAYLIGHT_SUN_ELEV_DEG,
    SIGHT_FULL_DARK_SUN_ELEV_DEG,
)
from rules.actions import ACTION_NAMESPACES, ActionContext, TableRowSpec
from rules.engine import RuleSet, run_rule, run_trigger_handlers
from rules.sandbox import RuleSandbox

_EFFECTORS = {"stops": {"on", "off"}, "sau_h": {"on", "off"}}


@dataclass
class _Tables:
    queued: list[tuple[list[TableRowSpec], float | None, str]] = field(
        default_factory=list
    )
    refuse: str | None = None

    def request(
        self, rows: list[TableRowSpec], step: float | None, label: str
    ) -> str | None:
        if self.refuse is not None:
            return self.refuse
        self.queued.append((rows, step, label))
        return None


def _validate(name: str, value: str) -> str | None:
    if name not in _EFFECTORS:
        return f"unknown effector {name!r}"
    if value not in _EFFECTORS[name]:
        return f"effector {name!r} has no value {value!r}"
    return None


def _load(
    tmp_path: Path,
    files: dict[str, str],
    console: CrewConsole | None = None,
    known_aircraft: frozenset[str] | None = None,
    *,
    now_sim: Callable[[], float | None] | None = None,
    debug_log: bool = False,
) -> tuple[RuleSet, RuleSandbox, _Tables, CrewConsole]:
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    console = console or CrewConsole(store=ContactStore())
    tables = _Tables()
    ctx = ActionContext(
        console=console,
        validate_effector_row=_validate,
        request_effector_table=tables.request,
        now_sim=now_sim,
    )
    sandbox = RuleSandbox()
    return (
        RuleSet.load(
            tmp_path,
            sandbox,
            ACTION_NAMESPACES,
            ctx,
            known_aircraft,
            debug_log=debug_log,
        ),
        sandbox,
        tables,
        console,
    )


# --- binding ---------------------------------------------------------------


@pytest.mark.parametrize("debug_log", [False, True])
def test_debug_log_traces_dispatch_to_stdout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], debug_log: bool
) -> None:
    rule_set, sandbox, *_ = _load(
        tmp_path,
        {
            "a.lua": """
                trigger.register("immediate")
                trigger.register("later")
                when.speech("run-check", "check status", "always", function()
                    trigger.fire("immediate")
                    trigger.fire("later", 2)
                end)
                when.speech("other-aircraft", "check aircraft", "always",
                    function() end, { aircraft = "Mi-24P" })
                when.trigger("later", "any", function() say("ready") end)
            """,
        },
        now_sim=lambda: 10.0,
        debug_log=debug_log,
    )
    assert not rule_set.failures
    run_trigger_handlers(rule_set, "unknown-trigger", "pilot", sandbox)
    run_trigger_handlers(rule_set, "firing-events", "pilot", sandbox)
    run_trigger_handlers(rule_set, "seat-pilot", "pilot", sandbox)
    run_rule(rule_set, "missing-rule", None, sandbox)
    run_rule(rule_set, "other-aircraft", None, sandbox)
    assert not run_rule(rule_set, "run-check", None, sandbox).error
    assert rule_set.advance_delayed_triggers(11.0, sandbox, None).lines == []
    assert capsys.readouterr().out.splitlines() == (
        [
            "Trigger fired: 'seat-pilot'",
            "Running rule: 'run-check'",
            "Trigger fired: 'immediate'",
        ]
        if debug_log
        else []
    )

    assert rule_set.advance_delayed_triggers(12.0, sandbox, None).lines == ["ready"]
    captured = capsys.readouterr()
    assert captured.out.splitlines() == (
        ["Trigger fired: 'later'"] if debug_log else []
    )
    assert not captured.err


@pytest.mark.parametrize(
    ("call", "reason"),
    [
        ('when.trigger("no-such-trigger", "any", function() end)', "unknown trigger"),
        ('when.trigger("seat-pilot", "gunner", function() end)', "role must be"),
        ('when.trigger("seat-pilot", "any", 5)', "handler must be a function"),
        ('when.trigger("seat-pilot", function() end)', "expected 3 arguments"),
    ],
)
def test_bad_binding_is_a_load_error_for_that_binding_only(
    tmp_path: Path, call: str, reason: str
) -> None:
    rule_set, *_ = _load(
        tmp_path,
        {
            "a.lua": call + '\nwhen.trigger("seat-pilot", "any", function() end)\n',
        },
    )
    assert len(rule_set.failures) == 1
    assert reason in rule_set.failures[0].reason
    assert len(rule_set.trigger_handlers) == 1


def test_a_file_that_fails_to_load_drops_its_bindings(tmp_path: Path) -> None:
    rule_set, *_ = _load(
        tmp_path,
        {"a.lua": 'when.trigger("seat-pilot", "any", function() end)\nerror("x")\n'},
    )
    assert rule_set.trigger_handlers == ()
    assert len(rule_set.failures) == 1


def test_bindings_keep_load_order_file_then_declaration(tmp_path: Path) -> None:
    rule_set, sandbox, *_ = _load(
        tmp_path,
        {
            "b.lua": 'when.trigger("seat-pilot", "any", function() say("b1") end)\n',
            "a.lua": (
                'when.trigger("seat-pilot", "any", function() say("a1") end)\n'
                'when.trigger("seat-pilot", "any", function() say("a2") end)\n'
            ),
        },
    )
    outcome = run_trigger_handlers(rule_set, "seat-pilot", "copilot", sandbox)
    assert outcome.lines == ["a1", "a2", "b1"]
    assert not outcome.error


@pytest.mark.parametrize(
    ("role", "expected"),
    [("copilot", ["copilot", "any"]), ("pilot", ["pilot", "any"])],
)
def test_role_filters_handlers(tmp_path: Path, role: str, expected: list[str]) -> None:
    rule_set, sandbox, *_ = _load(
        tmp_path,
        {
            "a.lua": (
                'when.trigger("seat-pilot", "pilot", function() say("pilot") end)\n'
                'when.trigger("seat-pilot", "copilot", function() say("copilot") end)\n'
                'when.trigger("seat-pilot", "any", function() say("any") end)\n'
                'when.trigger("seat-copilot", "any", function() say("other") end)\n'
            )
        },
    )
    assert run_trigger_handlers(rule_set, "seat-pilot", role, sandbox).lines == expected


def test_failing_handler_does_not_stop_the_next(tmp_path: Path) -> None:
    rule_set, sandbox, tables, _ = _load(
        tmp_path,
        {
            "a.lua": (
                'when.trigger("seat-pilot", "any", function()\n'
                "  local t = effector.sequence()\n"
                '  t.row("stops", "on")\n'
                "  effector.execute(t)\n"
                '  say("lost")\n'
                "  local x = nil + 1\n"
                "end)\n"
                'when.trigger("seat-pilot", "any", function() say("second") end)\n'
            )
        },
    )
    outcome = run_trigger_handlers(rule_set, "seat-pilot", "copilot", sandbox)
    assert outcome.error
    assert outcome.lines == ["second"]
    # No rollback: the table executed before the error stays queued.
    assert len(tables.queued) == 1


def test_unable_ends_the_handler_with_an_unable_line(tmp_path: Path) -> None:
    rule_set, sandbox, *_ = _load(
        tmp_path,
        {
            "a.lua": (
                'when.trigger("seat-pilot", "any", function()\n'
                '  effector.write("stops", "on")\n'
                '  say("not reached")\n'
                "end)\n"
            )
        },
    )
    outcome = run_trigger_handlers(rule_set, "seat-pilot", "copilot", sandbox)
    assert not outcome.error
    assert len(outcome.lines) == 1 and outcome.lines[0] != "not reached"


# --- effector.sequence / execute --------------------------------------------


def test_handler_builds_and_executes_a_table(tmp_path: Path) -> None:
    rule_set, sandbox, tables, _ = _load(
        tmp_path,
        {
            "switches.lua": (
                'when.trigger("controls-to-petrovich", "any", function()\n'
                "  local t = effector.sequence{step_delay_s = 0}\n"
                '  for _, ch in ipairs({"sau_h"}) do\n'
                '    t.row(ch, "on")\n'
                "    t.wait(0.5)\n"
                '    t.row(ch, "off")\n'
                "  end\n"
                '  t.row("stops", "off", "stops off")\n'
                "  effector.execute(t)\n"
                "end)\n"
            )
        },
    )
    outcome = run_trigger_handlers(
        rule_set, "controls-to-petrovich", "copilot", sandbox
    )
    assert not outcome.error
    assert tables.queued == [
        (
            [
                ("sau_h", "on", ""),
                0.5,
                ("sau_h", "off", ""),
                ("stops", "off", "stops off"),
            ],
            0.0,
            "switches.lua",
        )
    ]


def test_several_executes_queue_in_call_order_and_default_step(tmp_path: Path) -> None:
    rule_set, sandbox, tables, _ = _load(
        tmp_path,
        {
            "a.lua": (
                'when.trigger("seat-pilot", "any", function()\n'
                "  local a = effector.sequence()\n"
                '  a.row("stops", "on")\n'
                "  local b = effector.sequence()\n"
                '  b.row("sau_h", "on")\n'
                "  effector.execute(b)\n"
                "  effector.execute(a)\n"
                "end)\n"
            )
        },
    )
    run_trigger_handlers(rule_set, "seat-pilot", "copilot", sandbox)
    assert [rows for rows, _, _ in tables.queued] == [
        [("sau_h", "on", "")],
        [("stops", "on", "")],
    ]
    assert [step for _, step, _ in tables.queued] == [None, None]


def test_empty_table_is_a_no_op(tmp_path: Path) -> None:
    rule_set, sandbox, tables, _ = _load(
        tmp_path,
        {
            "a.lua": (
                'when.trigger("seat-pilot", "any", function()\n'
                "  effector.execute(effector.sequence())\n"
                "end)\n"
            )
        },
    )
    assert not run_trigger_handlers(rule_set, "seat-pilot", "copilot", sandbox).error
    assert tables.queued == []


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ('t.row("nope", "on")', "unknown effector"),
        ('t.row("stops", "maybe")', "has no value"),
        ('t.row("stops", "on", 5)', "says must be a string"),
        ("t.wait(-1)", "seconds must be a number"),
        ("t.wait(0/0)", "seconds must be a number"),
        ("t.wait(61)", "seconds must be a number"),
        ("t.wait(1/0)", "seconds must be a number"),
        ("effector.execute({})", "needs a table from effector.sequence()"),
    ],
)
def test_bad_row_is_an_error_at_the_rule_files_line(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, body: str, message: str
) -> None:
    rule_set, sandbox, tables, _ = _load(
        tmp_path,
        {
            "a.lua": (
                'when.trigger("seat-pilot", "any", function()\n'
                "  local t = effector.sequence()\n"
                f"  {body}\n"
                "end)\n"
            )
        },
    )
    outcome = run_trigger_handlers(rule_set, "seat-pilot", "copilot", sandbox)
    assert outcome.error
    assert tables.queued == []
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert message in logged
    assert '"a.lua"]:3:' in logged


def test_bad_step_delay_is_an_error(tmp_path: Path) -> None:
    rule_set, sandbox, *_ = _load(
        tmp_path,
        {
            "a.lua": (
                'when.trigger("seat-pilot", "any", function()\n'
                "  effector.sequence{step_delay_s = 11}\n"
                "end)\n"
            )
        },
    )
    assert run_trigger_handlers(rule_set, "seat-pilot", "copilot", sandbox).error


def test_refused_table_is_an_error(tmp_path: Path) -> None:
    rule_set, sandbox, tables, _ = _load(
        tmp_path,
        {
            "a.lua": (
                'when.trigger("seat-pilot", "any", function()\n'
                "  local t = effector.sequence()\n"
                '  t.row("stops", "on")\n'
                "  effector.execute(t)\n"
                "end)\n"
            )
        },
    )
    tables.refuse = "too many switches"
    assert run_trigger_handlers(rule_set, "seat-pilot", "copilot", sandbox).error


def test_execute_works_from_a_speech_rule(tmp_path: Path) -> None:
    rule_set, sandbox, tables, _ = _load(
        tmp_path,
        {
            "a.lua": (
                'when.speech("stops_on", "stops on", "always", function(s)\n'
                "  local t = effector.sequence()\n"
                '  t.row("stops", "on")\n'
                "  effector.execute(t)\n"
                "end)\n"
            )
        },
    )
    outcome = run_rule(rule_set, "stops_on", None, sandbox)
    assert not outcome.error
    assert len(tables.queued) == 1


# --- param ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("fd_mode", "seat", "expected"),
    [
        ("off", None, "player nil pilot"),
        ("taking", "pilot", "player nil pilot"),
        ("m1", "operator", "petrovich 1 operator"),
        ("m2", "pilot", "petrovich 2 pilot"),
    ],
)
def test_params_read_who_flies_and_where_the_player_sits(
    tmp_path: Path, fd_mode: str, seat: str | None, expected: str
) -> None:
    console = CrewConsole(store=ContactStore())
    console.flight_authority_state = replace(FlightAuthorityState(), fd_mode=fd_mode)
    console.parked_flight_state = ParkedFlightState(player_seat=seat)  # type: ignore[arg-type]
    rule_set, sandbox, *_ = _load(
        tmp_path,
        {
            "a.lua": (
                'when.trigger("seat-pilot", "any", function()\n'
                "  say(param.flying() .. ' ' .. tostring(param.flight_mode())"
                " .. ' ' .. param.player_seat())\n"
                "end)\n"
            )
        },
        console,
    )
    outcome = run_trigger_handlers(rule_set, "seat-pilot", "copilot", sandbox)
    assert outcome.lines == [expected]


@pytest.mark.parametrize(
    ("elevation", "expected"),
    [
        (None, "nil"),
        (30.0, "day"),
        (EYE_FULL_DAYLIGHT_SUN_ELEV_DEG, "day"),
        (EYE_FULL_DAYLIGHT_SUN_ELEV_DEG - 0.1, "dusk"),
        (-3.0, "dusk"),
        (SIGHT_FULL_DARK_SUN_ELEV_DEG + 0.1, "dusk"),
        (SIGHT_FULL_DARK_SUN_ELEV_DEG, "night"),
        (-40.0, "night"),
    ],
)
def test_param_light_is_day_dusk_or_night(
    tmp_path: Path, elevation: float | None, expected: str
) -> None:
    # BL-B184: the optics' own two thresholds, nil before a theatre.
    (tmp_path / "a.lua").write_text(
        'when.trigger("seat-pilot", "any", function()\n'
        "  say(tostring(param.light()))\n"
        "end)\n",
        encoding="utf-8",
    )
    ctx = ActionContext(
        console=CrewConsole(store=ContactStore()),
        sun_elevation_deg=lambda: elevation,
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx, None)
    outcome = run_trigger_handlers(rule_set, "seat-pilot", "copilot", sandbox)
    assert outcome.lines == [expected]


def test_param_light_without_a_source_is_nil(tmp_path: Path) -> None:
    rule_set, sandbox, *_ = _load(
        tmp_path,
        {
            "a.lua": (
                'when.trigger("seat-pilot", "any", function()\n'
                "  say(tostring(param.light()))\n"
                "end)\n"
            )
        },
    )
    assert run_trigger_handlers(rule_set, "seat-pilot", "copilot", sandbox).lines == [
        "nil"
    ]


def test_param_look_returns_a_fresh_snapshot_or_nil(tmp_path: Path) -> None:
    (tmp_path / "look.lua").write_text(
        """
        when.trigger("seat-pilot", "any", function()
          local look = param.look()
          if look == nil then
            say("nil")
            return
          end
          say(string.format("%s %.1f %.1f", look.optic, look.azimuth_deg, look.elevation_deg))
          look.optic = "changed"
          say(param.look().optic)
        end)
        """,
        encoding="utf-8",
    )
    ctx = ActionContext(console=CrewConsole(store=ContactStore()))
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx, None)
    assert run_trigger_handlers(rule_set, "seat-pilot", "copilot", sandbox).lines == [
        "nil"
    ]

    snapshot: dict[str, str | float] = {
        "optic": "binoculars",
        "azimuth_deg": 24.5,
        "elevation_deg": -3.0,
    }
    ctx.look = lambda: snapshot
    assert run_trigger_handlers(rule_set, "seat-pilot", "copilot", sandbox).lines == [
        "binoculars 24.5 -3.0",
        "binoculars",
    ]


def test_param_with_an_argument_is_an_error(tmp_path: Path) -> None:
    rule_set, sandbox, *_ = _load(
        tmp_path,
        {
            "a.lua": 'when.trigger("seat-pilot", "any", function() param.flying(1) end)\n'
        },
    )
    assert run_trigger_handlers(rule_set, "seat-pilot", "copilot", sandbox).error


def test_speech_rule_table_commits_only_when_the_rule_succeeds(tmp_path: Path) -> None:
    # Same buffer-then-commit path as `effector.write`: a speech rule that
    # errors after `execute` queues nothing.
    for name, text in {
        "a.lua": (
            'when.speech("good", "good", "always", function(s)\n'
            "  local t = effector.sequence()\n"
            '  t.row("stops", "on")\n'
            "  effector.execute(t)\n"
            "end)\n"
            'when.speech("bad", "bad", "always", function(s)\n'
            "  local t = effector.sequence()\n"
            '  t.row("stops", "on")\n'
            "  effector.execute(t)\n"
            "  local x = nil + 1\n"
            "end)\n"
        )
    }.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    console = CrewConsole(store=ContactStore())

    def request(rows: list[TableRowSpec], step: float | None, label: str) -> str | None:
        console.queue_effector_table(
            EffectorTable(
                rows=(), read_args=frozenset(), step_delay_s=step, label=label
            )
        )
        return None

    ctx = ActionContext(
        console=console,
        validate_effector_row=_validate,
        request_effector_table=request,
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx)

    def runner(
        rule_id: str, slots: dict[str, int | str] | None
    ) -> tuple[list[str], bool]:
        outcome = run_rule(rule_set, rule_id, slots, sandbox)
        return outcome.lines, outcome.error

    console.rule_runner = runner
    console._dispatch_rule("bad", None)
    assert console.pending_effector_writes == []
    console._dispatch_rule("good", None)
    assert len(console.pending_effector_writes) == 1
    assert isinstance(console.pending_effector_writes[0], EffectorTable)


# --- aircraft option (BL-18) -------------------------------------------------

_KNOWN = frozenset({"Mi-24P", "Mi-8MT"})
_FILTERED = """
when.trigger("seat-pilot", "any", function() say("mi") end,
  { aircraft = { "Mi-24P", "Mi-8MT" } })
when.trigger("seat-pilot", "any", function() say("all") end)
when.speech("only_mi", "only mi", "always", function() say("done") end,
  { aircraft = { "Mi-24P" } })
"""


@pytest.mark.parametrize(
    ("aircraft_type", "expected"),
    [
        ("Mi-24P", ["mi", "all"]),
        ("Mi-8MT", ["mi", "all"]),
        ("UH-1H", ["all"]),
        (None, ["all"]),
    ],
)
def test_a_filtered_trigger_runs_only_on_its_aircraft(
    tmp_path: Path, aircraft_type: str | None, expected: list[str]
) -> None:
    rule_set, sandbox, _t, _c = _load(tmp_path, {"a.lua": _FILTERED}, None, _KNOWN)
    assert rule_set.failures == ()
    outcome = run_trigger_handlers(
        rule_set, "seat-pilot", "copilot", sandbox, aircraft_type
    )
    assert outcome.lines == expected


def test_a_filtered_speech_rule_answers_unable_elsewhere(tmp_path: Path) -> None:
    rule_set, sandbox, _t, _c = _load(tmp_path, {"a.lua": _FILTERED}, None, _KNOWN)
    assert run_rule(rule_set, "only_mi", None, sandbox, "Mi-24P").lines == ["done"]
    other = run_rule(rule_set, "only_mi", None, sandbox, "UH-1H")
    assert other.lines == ["Unable."]
    assert not other.error


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ('{ aircraft = { "Mi24P" } }', "unknown aircraft Mi24P"),
        ("{ aircraft = 5 }", "non-empty list"),
        ("{ aircraft = {} }", "non-empty list"),
        ('{ "Mi-24P" }', "unknown option(s) 1"),
        ('{ aircraft = { "Mi-24P" }, seat = "pilot" }', "unknown option(s) seat"),
        ('"Mi-24P"', "options must be a table"),
    ],
)
def test_a_bad_aircraft_option_is_a_load_error_for_that_rule(
    tmp_path: Path, options: str, message: str
) -> None:
    files = {
        "a.lua": (
            f'when.trigger("seat-pilot", "any", function() end, {options})\n'
            f'when.speech("r", "r", "always", function() end, {options})\n'
            'when.speech("ok", "ok", "always", function() end)\n'
        )
    }
    rule_set, _s, _t, _c = _load(tmp_path, files, None, _KNOWN)
    assert len(rule_set.failures) == 2
    assert all(message in f.reason for f in rule_set.failures)
    assert set(rule_set.rules) == {"ok"}
    assert rule_set.trigger_handlers == ()


def test_custom_triggers_resolve_across_files_and_keep_context(tmp_path: Path) -> None:
    rule_set, sandbox, *_ = _load(
        tmp_path,
        {
            "a-listeners.lua": """
when.trigger("foo-bar", "pilot", function() say("pilot") end,
    {aircraft = {"Mi-24P"}})
when.trigger("foo-bar", "any", function()
    say("any")
    trigger.fire("next")
end)
when.trigger("foo-bar", "wingman", function() say("wingman") end)
when.trigger("next", "any", function() say("chained") end)
when.trigger("tail", "any", function() say("tail") end)
""",
            "b-source.lua": """
when.trigger("foo-bar", "any", function() say("same file") end)
trigger.register("foo-bar")
trigger.register("foo-bar")
trigger.register("next")
trigger.register("tail")
when.speech("probe", "probe", "always", function(s)
    say("before")
    trigger.fire("foo-bar")
    trigger.fire("tail")
    say("after")
end)
when.trigger("seat-pilot", "any", function() trigger.fire("foo-bar") end)
when.trigger("wingman-start", "wingman", function() trigger.fire("foo-bar") end)
""",
        },
    )
    assert rule_set.failures == ()
    assert run_rule(rule_set, "probe", None, sandbox, "Mi-24P", role="pilot").lines == [
        "before",
        "after",
        "pilot",
        "any",
        "same file",
        "tail",
        "chained",
    ]
    assert run_trigger_handlers(
        rule_set, "seat-pilot", "pilot", sandbox, "UH-1H"
    ).lines == ["any", "same file", "chained"]
    assert run_trigger_handlers(
        rule_set, "wingman-start", "wingman", sandbox, "Mi-24P"
    ).lines == ["wingman"]


def test_custom_trigger_load_diagnostics_are_isolated(tmp_path: Path) -> None:
    rule_set, sandbox, *_ = _load(
        tmp_path,
        {
            "a.lua": """
trigger.register("discarded")
error("discard the file")
""",
            "b.lua": """
trigger.register("seat-pilot")
trigger.register("")
trigger.register("valid")
trigger.fire("valid")
when.trigger("discarded", "any", function() end)
when.trigger("valid", "any", function() say("valid") end)
when.trigger("seat-pilot", "any", function() trigger.fire("valid") end)
""",
        },
    )
    assert {failure.reason.splitlines()[0] for failure in rule_set.failures} >= {
        "trigger.register: reserved name 'seat-pilot'",
        "trigger.register: expected one nonempty trigger name",
        "trigger.fire: only allowed inside handlers",
        "when.trigger: unknown trigger 'discarded'",
    }
    assert len(rule_set.failures) == 5
    assert run_trigger_handlers(rule_set, "seat-pilot", "pilot", sandbox).lines == [
        "valid"
    ]


def test_a_reload_drops_old_custom_trigger_declarations(tmp_path: Path) -> None:
    lua = tmp_path / "a.lua"
    sandbox = RuleSandbox()
    ctx = ActionContext(console=CrewConsole(store=ContactStore()))
    lua.write_text(
        'trigger.register("old")\nwhen.trigger("old", "any", function() end)\n',
        encoding="utf-8",
    )
    assert RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx).failures == ()

    lua.write_text(
        'when.trigger("old", "any", function() end)\n',
        encoding="utf-8",
    )
    reloaded = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx)
    assert reloaded.trigger_handlers == ()
    assert [failure.reason for failure in reloaded.failures] == [
        "when.trigger: unknown trigger 'old'"
    ]


@pytest.mark.parametrize(
    "invalid",
    [
        'trigger.fire("unknown")',
        'trigger.fire("seat-pilot")',
        "trigger.fire(12)",
        'trigger.fire("valid", -1)',
        'trigger.fire("valid", "2")',
        'trigger.fire("valid", true)',
        'trigger.fire("valid", 0 / 0)',
        'trigger.fire("valid", 1 / 0)',
        'trigger.fire("valid", 1, 2)',
        'trigger.register("too-late")',
    ],
)
def test_invalid_trigger_calls_discard_origin_emissions(
    tmp_path: Path, invalid: str
) -> None:
    rule_set, sandbox, *_ = _load(
        tmp_path,
        {
            "a.lua": f"""
trigger.register("valid")
when.trigger("valid", "any", function() say("must not run") end)
when.speech("probe", "probe", "always", function(s)
    trigger.fire("valid", 0)
    trigger.fire("valid", 2)
    say("must be discarded")
    {invalid}
end)
when.trigger("seat-pilot", "any", function() say("fresh dispatch") end)
""",
        },
    )
    assert rule_set.failures == ()
    result = run_rule(rule_set, "probe", None, sandbox)
    assert result.error and result.lines == []
    assert rule_set.advance_delayed_triggers(100.0, sandbox, None).lines == []
    assert rule_set.advance_delayed_triggers(103.0, sandbox, None).lines == []
    assert run_trigger_handlers(rule_set, "seat-pilot", "pilot", sandbox).lines == [
        "fresh dispatch"
    ]


def test_a_failed_custom_listener_preserves_root_and_sibling_lines(
    tmp_path: Path,
) -> None:
    rule_set, sandbox, *_ = _load(
        tmp_path,
        {
            "a.lua": """
trigger.register("first")
trigger.register("dropped")
when.trigger("first", "any", function()
    trigger.fire("dropped")
    say("bad")
    error("listener failed")
end)
when.trigger("first", "any", function() say("sibling") end)
when.trigger("dropped", "any", function() say("must not run") end)
when.speech("probe", "probe", "always", function(s)
    trigger.fire("first")
    say("root")
end)
when.trigger("seat-pilot", "any", function()
    trigger.fire("first")
    say("built-in")
end)
""",
        },
    )
    speech = run_rule(rule_set, "probe", None, sandbox)
    assert not speech.error
    assert speech.lines == ["root", "sibling", "Action file error."]
    builtin = run_trigger_handlers(rule_set, "seat-pilot", "pilot", sandbox)
    assert builtin.error
    assert builtin.lines == ["built-in", "sibling"]


def test_custom_trigger_cycles_share_one_work_limit(tmp_path: Path) -> None:
    rule_set, sandbox, *_ = _load(
        tmp_path,
        {
            "a.lua": """
trigger.register("loop")
when.trigger("seat-pilot", "any", function() trigger.fire("loop") end)
when.trigger("loop", "any", function()
    say("iteration")
    trigger.fire("loop")
end)
when.trigger("seat-pilot", "any", function() say("built-in sibling") end)
when.trigger("seat-copilot", "any", function() say("next dispatch") end)
""",
        },
    )
    outcome = run_trigger_handlers(rule_set, "seat-pilot", "pilot", sandbox)
    assert outcome.error
    assert outcome.lines == ["iteration"] * 31 + ["built-in sibling"]
    assert run_trigger_handlers(rule_set, "seat-copilot", "copilot", sandbox).lines == [
        "next dispatch"
    ]


def test_delayed_triggers_run_once_at_the_deadline_in_original_role(
    tmp_path: Path,
) -> None:
    sim_time = 100.0
    rule_set, sandbox, *_ = _load(
        tmp_path,
        {
            "a.lua": """
trigger.register("early")
trigger.register("late")
when.trigger("early", "pilot", function()
    say("early pilot")
    trigger.fire("late", 1)
end, {aircraft = {"Mi-24P"}})
when.trigger("early", "copilot", function() say("wrong seat") end)
when.trigger("late", "pilot", function() say("late pilot") end)
when.speech("probe", "probe", "always", function(s)
    trigger.fire("late", 3)
    trigger.fire("early", 1.5)
    trigger.fire("late", 0)
end)
"""
        },
        now_sim=lambda: sim_time,
    )
    assert rule_set.failures == ()
    assert run_rule(rule_set, "probe", None, sandbox, "Mi-24P", role="pilot").lines == [
        "late pilot"
    ]
    assert rule_set.advance_delayed_triggers(101.49, sandbox, "Mi-24P").lines == []
    sim_time = 101.5
    assert rule_set.advance_delayed_triggers(sim_time, sandbox, "Mi-24P").lines == [
        "early pilot"
    ]
    assert rule_set.advance_delayed_triggers(102.49, sandbox, "Mi-24P").lines == []
    assert rule_set.advance_delayed_triggers(104.0, sandbox, "Mi-24P").lines == [
        "late pilot",
        "late pilot",
    ]
    assert rule_set.advance_delayed_triggers(104.0, sandbox, "Mi-24P").lines == []


def test_delayed_trigger_overflows_are_logged_and_accepted_events_stay_queued(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rule_set, sandbox, *_ = _load(
        tmp_path,
        {
            "a.lua": """
trigger.register("deferred")
when.trigger("deferred", "any", function() say("delivered") end)
when.speech("probe", "probe", "always", function(s)
    for i = 1, 33 do trigger.fire("deferred", 1) end
end)
"""
        },
        now_sim=lambda: 0.0,
    )
    assert rule_set.failures == ()
    assert not run_rule(rule_set, "probe", None, sandbox).error
    assert run_rule(rule_set, "probe", None, sandbox).error
    assert capsys.readouterr().out == (
        "Lua trigger queue overflow: 33 pending, 33 rejected (limit 64).\n"
    )
    first = rule_set.advance_delayed_triggers(1.0, sandbox, None)
    assert not first.error
    assert first.lines == ["delivered"] * 32
    assert capsys.readouterr().out == (
        "Lua trigger tick overflow: 1 due event(s) carried to the next tick.\n"
    )
    second = rule_set.advance_delayed_triggers(2.0, sandbox, None)
    assert not second.error
    assert second.lines == ["delivered"]
    assert capsys.readouterr().out == ""
    assert rule_set.advance_delayed_triggers(3.0, sandbox, None).lines == []


def test_firing_events_delivers_isolated_lua_arrays(tmp_path: Path) -> None:
    rule_set, sandbox, _, _ = _load(
        tmp_path,
        {
            "firing.lua": """
                when.trigger("firing-events", "any", function(events)
                    if #events == 2
                        and events[1].initiator == 11
                        and events[1].initiator_class == "AAA"
                        and events[1].initiator_position.y == 42
                        and events[1].target_class == "aircraft"
                        and events[1].hit == false
                        and events[1].end_time == nil
                        and events[1].ack == nil
                        and events[2].id == nil
                        and events[2].initiator == 22 then
                        events[1].initiator_position.y = 0
                        say("received")
                    end
                end)
                when.trigger("firing-events", "any", function(events)
                    if events[1].initiator_position.y == 42 then
                        say("independent copy")
                    end
                end)
            """,
        },
    )
    assert not rule_set.failures
    assert not run_trigger_handlers(rule_set, "firing-events", "pilot", sandbox).lines
    records = [
        {
            "initiator": 11,
            "initiator_class": "AAA",
            "initiator_position": {"x": 1, "y": 42},
            "target_class": "aircraft",
            "hit": False,
            "ack": "collector metadata",
        },
        {"initiator": 22, "id": "unrecognized metadata"},
    ]
    outcome = run_trigger_handlers(
        rule_set, "firing-events", "pilot", sandbox, firing_events=records
    )
    assert outcome.lines == ["received", "independent copy"]
    assert not outcome.error
