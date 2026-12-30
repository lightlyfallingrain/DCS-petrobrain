"""`rules.engine.RuleSet`/`run_rule` -- the full load->dispatch path over
real `*.lua` files, no mocking of `lupa`."""

from __future__ import annotations

from pathlib import Path

import pytest

from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from rules.actions import ACTION_NAMESPACES, Action, ActionContext, ActionParam
from rules.engine import RuleSet, run_rule
from rules.sandbox import RuleSandbox


def _ctx() -> ActionContext:
    return ActionContext(console=CrewConsole(store=ContactStore()))


def test_a_clean_rule_loads_and_dispatches(tmp_path: Path) -> None:
    (tmp_path / "greet.lua").write_text(
        'when.speech("hello_rule", "hello", "always", function(s) say("hi") end)',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    assert rule_set.failures == ()
    assert set(rule_set.rules) == {"hello_rule"}
    outcome = run_rule(rule_set, "hello_rule", None, sandbox)
    assert outcome == type(outcome)(lines=["hi"], error=False)


def test_tools_import_has_private_state_and_reloads_with_the_rules(
    tmp_path: Path,
) -> None:
    helper = tmp_path / "tools.lua"
    helper.write_text(
        "local count = 0\n"
        "return {step = function() count = count + 1; return count end}",
        encoding="utf-8",
    )
    for rule_id in ("before", "z_after"):
        (tmp_path / f"{rule_id}.lua").write_text(
            'local tools = require("tools")\n'
            'local again = require("tools")\n'
            f'when.speech("{rule_id}", "{rule_id}", "always", function(s)\n'
            "  if tools == again then say(tostring(tools.step())) end\n"
            "end)",
            encoding="utf-8",
        )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    assert rule_set.failures == ()
    assert list(rule_set.rules) == ["before", "z_after"]
    assert run_rule(rule_set, "before", None, sandbox).lines == ["1"]
    assert run_rule(rule_set, "before", None, sandbox).lines == ["2"]
    assert run_rule(rule_set, "z_after", None, sandbox).lines == ["1"]

    helper.write_text("return {step = function() return 7 end}", encoding="utf-8")
    assert run_rule(rule_set, "before", None, sandbox).lines == ["3"]
    reloaded = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    assert reloaded.failures == ()
    assert run_rule(reloaded, "before", None, sandbox).lines == ["7"]


def test_tools_import_has_rule_readbacks_and_no_registration_or_loader_api(
    tmp_path: Path,
) -> None:
    (tmp_path / "tools.lua").write_text(
        "return {reply = function()\n"
        "  if not when and not trigger and not require and not package"
        "      and not load and not loadfile and not dofile and not io and not os then\n"
        '    say("tools ready")\n'
        "  end\n"
        "end}",
        encoding="utf-8",
    )
    (tmp_path / "rule.lua").write_text(
        'local tools = require("tools")\n'
        'when.speech("rule", "rule", "always", function(s) tools.reply() end)',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    assert rule_set.failures == ()
    assert run_rule(rule_set, "rule", None, sandbox).lines == ["tools ready"]


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (None, "could not read"),
        ("return {", "unexpected symbol"),
        ("return os.time()", "nil value"),
        ("while true do end", "instruction budget exceeded"),
        ("return 1", "expected the module to return a table"),
        (
            "local first = mark.get(1)\nreturn {}",
            "action refused during initialization (NOT_READY)",
        ),
    ],
)
def test_bad_tools_import_discards_only_the_importing_file(
    tmp_path: Path, source: str | None, message: str
) -> None:
    if source is not None:
        (tmp_path / "tools.lua").write_text(source, encoding="utf-8")
    (tmp_path / "dependent.lua").write_text(
        'when.speech("partial", "partial", "always", function(s) end)\n'
        'local tools = require("tools")',
        encoding="utf-8",
    )
    (tmp_path / "unrelated.lua").write_text(
        'when.speech("other", "other", "always", function(s) end)',
        encoding="utf-8",
    )
    rule_set = RuleSet.load(tmp_path, RuleSandbox(), ACTION_NAMESPACES, _ctx())
    assert set(rule_set.rules) == {"other"}
    (failure,) = rule_set.failures
    assert failure.file == "dependent.lua"
    assert "tools.lua" in failure.reason
    assert message in failure.reason


@pytest.mark.parametrize(
    "arguments", ['"../tools"', '"tools.lua"', '"os"', '"tools", "extra"', ""]
)
def test_tools_import_only_accepts_the_exact_module_name(
    tmp_path: Path, arguments: str
) -> None:
    (tmp_path / "tools.lua").write_text("return {}", encoding="utf-8")
    (tmp_path / "rule.lua").write_text(
        f"local tools = require({arguments})", encoding="utf-8"
    )
    rule_set = RuleSet.load(tmp_path, RuleSandbox(), {}, _ctx())
    (failure,) = rule_set.failures
    assert 'require expects exactly one module name, "tools"' in failure.reason


def test_tools_import_is_unavailable_during_dispatch(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "tools.lua").write_text("return {}", encoding="utf-8")
    (tmp_path / "rule.lua").write_text(
        "local import = require\n"
        'local tools = import("tools")\n'
        'when.speech("rule", "rule", "always", function(s) import("tools") end)',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    assert rule_set.failures == ()
    outcome = run_rule(rule_set, "rule", None, sandbox)
    assert outcome.error
    assert outcome.lines == []
    assert 'require("tools") is only allowed at file scope' in caplog.text


def test_slots_reach_the_handler(tmp_path: Path) -> None:
    (tmp_path / "r.lua").write_text(
        'when.speech("echo", "x", "always", function(s) say(s.word) end)',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    outcome = run_rule(rule_set, "echo", {"word": "copy"}, sandbox)
    assert outcome.lines == ["copy"]
    assert outcome.error is False


def test_unable_renders_the_closed_catalogue(tmp_path: Path) -> None:
    (tmp_path / "r.lua").write_text(
        'when.speech("nope", "x", "always", function(s) say(unable("NOT_READY")) end)',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    outcome = run_rule(rule_set, "nope", None, sandbox)
    assert outcome.lines == ["Unable, not ready."]


def test_digits_reuses_the_digit_readback(tmp_path: Path) -> None:
    (tmp_path / "r.lua").write_text(
        'when.speech("spell", "x", "always", function(s) say(digits(315)) end)',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    outcome = run_rule(rule_set, "spell", None, sandbox)
    assert outcome.lines == ["3 1 5"]


def test_a_lua_error_during_dispatch_is_reported_as_error(tmp_path: Path) -> None:
    (tmp_path / "r.lua").write_text(
        'when.speech("boom", "x", "always", function(s) error("kaboom") end)',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    outcome = run_rule(rule_set, "boom", None, sandbox)
    assert outcome.lines == []
    assert outcome.error is True


def test_a_runaway_handler_is_aborted_and_reported_as_error(tmp_path: Path) -> None:
    (tmp_path / "r.lua").write_text(
        'when.speech("loop", "x", "always", function(s) while true do end end)',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    outcome = run_rule(rule_set, "loop", None, sandbox)
    assert outcome.lines == []
    assert outcome.error is True


def test_a_valid_category_loads_and_is_carried_on_the_compiled_rule(
    tmp_path: Path,
) -> None:
    (tmp_path / "r.lua").write_text(
        'when.speech("flies", "x", "flight_control", function(s) end)',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    assert rule_set.failures == ()
    assert rule_set.rules["flies"].category == "flight_control"


def test_an_unrecognised_category_disables_only_that_rule(tmp_path: Path) -> None:
    """A bad `when.speech` call (here, an unrecognised category) disables
    that one rule, not the whole file -- the file's other, valid rule
    still loads."""
    (tmp_path / "r.lua").write_text(
        'when.speech("bad_category", "x", "not_a_real_category", function(s) end)\n'
        'when.speech("good_rule", "y", "always", function(s) end)\n',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    assert set(rule_set.rules) == {"good_rule"}
    assert len(rule_set.failures) == 1
    assert rule_set.failures[0].rule_id == "bad_category"


def test_a_missing_category_degrades_to_a_load_error_not_a_crash(
    tmp_path: Path,
) -> None:
    """A three-argument call shape (no `category`) is a bad `when.speech`
    call, same as any other -- not a bare Python `TypeError` escaping the
    sandbox and discarding the whole file."""
    (tmp_path / "r.lua").write_text(
        'when.speech("old_style", "x", function(s) end)\n'
        'when.speech("good_rule", "y", "always", function(s) end)\n',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    assert set(rule_set.rules) == {"good_rule"}
    assert len(rule_set.failures) == 1
    assert rule_set.failures[0].rule_id == "old_style"


def test_a_lua_array_of_patterns_loads_as_one_rule_with_several_patterns(
    tmp_path: Path,
) -> None:
    """`when.speech`'s second argument may be a non-empty Lua array table
    of strings, not just one string; the rule loads once, carrying every
    pattern."""
    (tmp_path / "r.lua").write_text(
        'when.speech("mark_here", '
        '{"mark here", "mark this position", "remember this location"}, '
        '"always", function(s) end)',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    assert rule_set.failures == ()
    assert rule_set.rules["mark_here"].patterns == (
        "mark here",
        "mark this position",
        "remember this location",
    )


@pytest.mark.parametrize(
    "patterns_literal",
    [
        "{}",  # empty table
        '{"ok", 5, "also ok"}',  # a non-string element
    ],
)
def test_a_bad_shaped_pattern_list_disables_only_that_rule(
    tmp_path: Path, patterns_literal: str
) -> None:
    """An empty table, or a table with a non-string element, is a bad
    `when.speech` call: one `RuleLoadError`, not a crash -- same posture
    `_coerce_patterns` documents. A trailing `nil` hole (`{"ok", nil}`) is
    deliberately not covered here: Lua's own `#` operator (what `len()`
    reaches through lupa) is undefined on a table with holes and, measured
    directly against the pinned `lupa==2.8`, collapses `{"ok", nil}` to a
    length-1 table -- `_coerce_patterns` then sees one valid pattern, not a
    bad shape. This is Lua's own table-length semantics, not a defect in
    the coercion."""
    (tmp_path / "r.lua").write_text(
        f'when.speech("bad_patterns", {patterns_literal}, "always", '
        "function(s) end)\n"
        'when.speech("good_rule", "y", "always", function(s) end)\n',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    assert set(rule_set.rules) == {"good_rule"}
    assert len(rule_set.failures) == 1
    assert rule_set.failures[0].rule_id == "bad_patterns"


def test_duplicate_rule_id_disables_both_even_across_two_files(tmp_path: Path) -> None:
    (tmp_path / "a.lua").write_text(
        'when.speech("dup", "a", "always", function(s) end)', encoding="utf-8"
    )
    (tmp_path / "b.lua").write_text(
        'when.speech("dup", "b", "always", function(s) end)', encoding="utf-8"
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    assert rule_set.rules == {}
    assert len(rule_set.failures) == 2
    assert {f.file for f in rule_set.failures} == {"a.lua", "b.lua"}
    assert all(f.rule_id == "dup" for f in rule_set.failures)


def test_version_is_stable_for_the_same_rules_and_changes_when_they_do(
    tmp_path: Path,
) -> None:
    (tmp_path / "r.lua").write_text(
        'when.speech("a_rule", "a", "always", function(s) end)', encoding="utf-8"
    )
    sandbox = RuleSandbox()
    rule_set_1 = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    rule_set_2 = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    assert rule_set_1.version == rule_set_2.version

    (tmp_path / "r.lua").write_text(
        'when.speech("a_rule", "a changed", "always", function(s) end)',
        encoding="utf-8",
    )
    rule_set_3 = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    assert rule_set_3.version != rule_set_1.version


def test_an_unknown_rule_id_is_a_defensive_no_op(tmp_path: Path) -> None:
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    outcome = run_rule(rule_set, "not_a_real_rule", None, sandbox)
    assert outcome == type(outcome)(lines=[], error=False)


def test_a_reload_picks_up_an_edited_file(tmp_path: Path) -> None:
    """Rule files reload at mission restart; `--rules-dir` pointing at a
    temp directory lets this be exercised without a real DCS mission."""
    rule_file = tmp_path / "r.lua"
    rule_file.write_text(
        'when.speech("greet", "hi", "always", function(s) say("first") end)',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set_1 = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    assert run_rule(rule_set_1, "greet", None, sandbox).lines == ["first"]

    rule_file.write_text(
        'when.speech("greet", "hi", "always", function(s) say("second") end)',
        encoding="utf-8",
    )
    rule_set_2 = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    assert run_rule(rule_set_2, "greet", None, sandbox).lines == ["second"]


def _probe_rule_set(
    tmp_path: Path, body: str, result: dict[str, object] | None = None
) -> tuple[RuleSet, RuleSandbox]:
    """One rule, `probe_rule`, whose handler is `body`, over one bound
    action `probe.one(n)` (`n` in 0..10) answering `result`."""
    (tmp_path / "r.lua").write_text(
        f'when.speech("probe_rule", "x", "always", function(s)\n{body}\nend)',
        encoding="utf-8",
    )
    answer = result if result is not None else {"ok": True, "reason": None, "n": 7}

    def _invoke(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
        return answer

    namespaces = {
        "probe": (
            Action(name="one", params=(ActionParam("n", lo=0, hi=10),), invoke=_invoke),
        )
    }
    sandbox = RuleSandbox()
    return RuleSet.load(tmp_path, sandbox, namespaces, _ctx()), sandbox


def test_a_successful_action_returns_its_result_table(tmp_path: Path) -> None:
    rule_set, sandbox = _probe_rule_set(
        tmp_path, '  local r = probe.one(3)\n  say("got " .. r.n)'
    )
    outcome = run_rule(rule_set, "probe_rule", None, sandbox)
    assert outcome == type(outcome)(lines=["got 7"], error=False)


def test_a_failed_action_ends_the_handler_and_says_unable(tmp_path: Path) -> None:
    """User's rule: rules do not check `r.ok`. A failed action ends the
    handler; lines already said stay, and `unable(reason)` follows. Not an
    error."""
    rule_set, sandbox = _probe_rule_set(
        tmp_path,
        '  say("Arming.")\n  probe.one(3)\n  say("never")',
        {"ok": False, "reason": "NOT_READY"},
    )
    outcome = run_rule(rule_set, "probe_rule", None, sandbox)
    assert outcome == type(outcome)(
        lines=["Arming.", "Unable, not ready."], error=False
    )


def test_a_failed_action_with_no_reason_says_plain_unable(tmp_path: Path) -> None:
    rule_set, sandbox = _probe_rule_set(
        tmp_path, "  probe.one(3)", {"ok": False, "reason": None}
    )
    outcome = run_rule(rule_set, "probe_rule", None, sandbox)
    assert outcome == type(outcome)(lines=["Unable."], error=False)


def test_a_rule_cannot_catch_a_failed_action(tmp_path: Path) -> None:
    """No `pcall` in the sandbox: a rule trying to catch the failure
    itself is a Lua error, not a recovery."""
    rule_set, sandbox = _probe_rule_set(
        tmp_path,
        '  local ok = pcall(probe.one, 3)\n  say("caught")',
        {"ok": False, "reason": "NOT_READY"},
    )
    outcome = run_rule(rule_set, "probe_rule", None, sandbox)
    assert outcome.error is True
    assert outcome.lines == []


def test_an_out_of_bounds_argument_is_a_rule_error(tmp_path: Path) -> None:
    """A bad call is a bug in the rule file (user's rule: rules are fixed,
    not recovered from): "Action file error.", never a closed "unable"
    reason."""
    rule_set, sandbox = _probe_rule_set(tmp_path, "  probe.one(99999)")
    outcome = run_rule(rule_set, "probe_rule", None, sandbox)
    assert outcome == type(outcome)(lines=[], error=True)


def test_a_wrong_argument_type_is_a_rule_error(tmp_path: Path) -> None:
    rule_set, sandbox = _probe_rule_set(tmp_path, '  probe.one("ten")')
    outcome = run_rule(rule_set, "probe_rule", None, sandbox)
    assert outcome == type(outcome)(lines=[], error=True)


def test_a_wrong_argument_count_is_a_rule_error(tmp_path: Path) -> None:
    rule_set, sandbox = _probe_rule_set(tmp_path, "  probe.one(1, 2)")
    outcome = run_rule(rule_set, "probe_rule", None, sandbox)
    assert outcome == type(outcome)(lines=[], error=True)


def test_nan_argument_is_a_rule_error_not_a_bare_exception(tmp_path: Path) -> None:
    """Security Required Fix 1: `0/0` is a Lua float `nan`, which `int()`
    cannot convert -- the wrapper must reject it before `int()` raises a
    bare `ValueError`."""
    rule_set, sandbox = _probe_rule_set(tmp_path, "  probe.one(0/0)")
    outcome = run_rule(rule_set, "probe_rule", None, sandbox)
    assert outcome == type(outcome)(lines=[], error=True)


def test_infinite_argument_is_a_rule_error_not_a_bare_exception(
    tmp_path: Path,
) -> None:
    """The `inf` twin: `int(inf)` raises `OverflowError`."""
    rule_set, sandbox = _probe_rule_set(tmp_path, "  probe.one(1/0)")
    outcome = run_rule(rule_set, "probe_rule", None, sandbox)
    assert outcome == type(outcome)(lines=[], error=True)


def test_digits_rejects_a_string_slot_as_a_dispatch_error(tmp_path: Path) -> None:
    """`digits` is a bare global with no "the rule author checks and
    handles this" contract, so a `WordSetElement` slot (always a Lua
    string) reaching `digits(s.direction)` is a rule-file bug, not a
    legitimate precondition failure -- it must raise `RuleRuntimeError`
    and surface as a dispatch error (stderr log, "Action file error.")
    rather than degrade to a silent "Unable." that reads as one of
    `_UNABLE_TEMPLATES`' closed reasons."""
    (tmp_path / "r.lua").write_text(
        'when.speech("spell_word", "x", "always", function(s) say(digits(s.direction)) end)',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    outcome = run_rule(rule_set, "spell_word", {"direction": "left"}, sandbox)
    assert outcome.lines == []
    assert outcome.error is True


def test_digits_rejects_nan_as_a_dispatch_error(tmp_path: Path) -> None:
    """The `digits` twin of the action-wrapper `nan` test above: `int(nan)`
    raises `ValueError`, not a `LuaError`, with no stdlib needed to
    produce the `nan` in the first place, and `_digits_readback` turns that
    into a `RuleRuntimeError` so it surfaces as a dispatch error instead of
    a silent "Unable."."""
    (tmp_path / "r.lua").write_text(
        'when.speech("spell_nan", "x", "always", function(s) say(digits(0/0)) end)',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, {}, _ctx())
    outcome = run_rule(rule_set, "spell_nan", None, sandbox)
    assert outcome.lines == []
    assert outcome.error is True
