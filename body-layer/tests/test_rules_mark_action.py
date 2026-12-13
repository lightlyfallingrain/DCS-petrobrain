"""`rules.actions.MARK_ACTIONS` (`plans/set-mark/plan.md` Stage 2) --
param validation through the real sandbox, and the `mark_ops=None`
degrade-to-"NOT_READY" posture every other action wrapper in this module
already has (`_write_effector`'s own "no live collaborator" case)."""

from __future__ import annotations

import io
from pathlib import Path

from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from rules.actions import ACTION_NAMESPACES, ActionContext, MarkActionOps
from rules.engine import RuleSet, run_rule
from rules.sandbox import RuleSandbox


def _console() -> CrewConsole:
    console = CrewConsole(store=ContactStore())
    console.output = io.StringIO()
    return console


def _fake_mark_ops(
    *,
    here_index: int = 1,
    target_result: dict[str, object] | None = None,
    target_referent_result: dict[str, object] | None = None,
    exists_found: bool = True,
    from_mark_result: dict[str, object] | None = None,
    snail_result: dict[str, object] | None = None,
    fly_to_result: dict[str, object] | None = None,
    from_waypoint_calls: list[tuple[int, int, int]] | None = None,
) -> MarkActionOps:
    def from_waypoint(
        origin_index: int, bearing_deg: int, distance_m: int
    ) -> dict[str, object]:
        if from_waypoint_calls is not None:
            from_waypoint_calls.append((origin_index, bearing_deg, distance_m))
        return {"ok": True, "index": 4}

    return MarkActionOps(
        here=lambda: {"ok": True, "index": here_index},
        target=lambda: target_result or {"ok": True, "index": 2},
        target_referent=lambda descriptor, clock: (
            target_referent_result or {"ok": True, "index": 2}
        ),
        exists=lambda index: {"ok": True, "found": exists_found},
        from_mark=lambda origin_index, bearing_deg, distance_m: (
            from_mark_result or {"ok": True, "index": 3}
        ),
        from_waypoint=from_waypoint,
        snail=lambda letter1, letter2, digits: snail_result or {"ok": True, "index": 4},
        # `[[BL-20]]`, `plans/use-marks/plan.md` Stage 6 -- this test
        # file predates `mark.fly_to`; this fake exists only so
        # `MarkActionOps`'s now-required field constructs, not because
        # this file tests the action (`test_fly_to_mark.py` does).
        fly_to=lambda index: fly_to_result or {"ok": False, "reason": "NOT_READY"},
    )


def _load(
    tmp_path: Path, rule_body: str, ctx: ActionContext, sandbox: RuleSandbox
) -> RuleSet:
    (tmp_path / "r.lua").write_text(
        f'when.speech("probe_mark", "x", "always", function(s)\n{rule_body}\nend)\n',
        encoding="utf-8",
    )
    rule_set = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx)
    assert rule_set.failures == ()
    return rule_set


def test_mark_here_runs_end_to_end(tmp_path: Path) -> None:
    ctx = ActionContext(console=_console(), mark_ops=_fake_mark_ops(here_index=5))
    sandbox = RuleSandbox()
    rule_set = _load(
        tmp_path,
        'local r = mark.here()\nsay("mark " .. digits(r.index) .. ".")',
        ctx,
        sandbox,
    )
    outcome = run_rule(rule_set, "probe_mark", None, sandbox)
    assert outcome.error is False
    assert outcome.lines == ["mark 5."]


def test_mark_target_referent_no_referent_speaks_unable(tmp_path: Path) -> None:
    ctx = ActionContext(
        console=_console(),
        mark_ops=_fake_mark_ops(
            target_referent_result={"ok": False, "reason": "NO_REFERENT"}
        ),
    )
    sandbox = RuleSandbox()
    rule_body = (
        'local r = mark.target_referent("armor", 3)\n'
        'say("mark " .. digits(r.index) .. ".")'
    )
    rule_set = _load(tmp_path, rule_body, ctx, sandbox)
    outcome = run_rule(rule_set, "probe_mark", None, sandbox)
    assert outcome.error is False
    assert outcome.lines == ["Unable, no contact."]


def test_mark_target_referent_found_runs_end_to_end(tmp_path: Path) -> None:
    ctx = ActionContext(
        console=_console(),
        mark_ops=_fake_mark_ops(target_referent_result={"ok": True, "index": 9}),
    )
    sandbox = RuleSandbox()
    rule_body = (
        "local r = mark.target_referent(nil, nil)\n"
        'say("mark " .. digits(r.index) .. ".")'
    )
    rule_set = _load(tmp_path, rule_body, ctx, sandbox)
    outcome = run_rule(rule_set, "probe_mark", None, sandbox)
    assert outcome.error is False
    assert outcome.lines == ["mark 9."]


def test_mark_target_no_such_contact_speaks_unable(tmp_path: Path) -> None:
    ctx = ActionContext(
        console=_console(),
        mark_ops=_fake_mark_ops(
            target_result={"ok": False, "reason": "NO_SUCH_CONTACT"}
        ),
    )
    sandbox = RuleSandbox()
    rule_set = _load(
        tmp_path,
        'local r = mark.target()\nsay("mark " .. digits(r.index) .. ".")',
        ctx,
        sandbox,
    )
    outcome = run_rule(rule_set, "probe_mark", None, sandbox)
    assert outcome.error is False
    assert outcome.lines == ["Unable, no target selected."]


def test_mark_exists_is_always_ok_true_even_when_not_found(tmp_path: Path) -> None:
    ctx = ActionContext(console=_console(), mark_ops=_fake_mark_ops(exists_found=False))
    sandbox = RuleSandbox()
    rule_body = (
        "local e = mark.exists(7)\n"
        'if not e.found then\n  say("unable, no mark " .. digits(7) .. ".")\nend'
    )
    rule_set = _load(tmp_path, rule_body, ctx, sandbox)
    outcome = run_rule(rule_set, "probe_mark", None, sandbox)
    assert outcome.error is False
    assert outcome.lines == ["unable, no mark 7."]


def test_from_mark_off_map_speaks_unable(tmp_path: Path) -> None:
    ctx = ActionContext(
        console=_console(),
        mark_ops=_fake_mark_ops(from_mark_result={"ok": False, "reason": "OFF_MAP"}),
    )
    sandbox = RuleSandbox()
    rule_body = (
        'local r = mark.from_mark(1, 90, 15000)\nsay("mark " .. digits(r.index) .. ".")'
    )
    rule_set = _load(tmp_path, rule_body, ctx, sandbox)
    outcome = run_rule(rule_set, "probe_mark", None, sandbox)
    assert outcome.error is False
    assert outcome.lines == ["Unable, not on this map."]


def test_from_mark_bearing_out_of_bounds_is_an_action_file_error(
    tmp_path: Path,
) -> None:
    ctx = ActionContext(console=_console(), mark_ops=_fake_mark_ops())
    sandbox = RuleSandbox()
    rule_body = (
        "local r = mark.from_mark(1, 999, 15000)\n"
        'say("mark " .. digits(r.index) .. ".")'
    )
    rule_set = _load(tmp_path, rule_body, ctx, sandbox)
    outcome = run_rule(rule_set, "probe_mark", None, sandbox)
    assert outcome.error is True
    assert outcome.lines == []


def test_snail_not_on_map_speaks_unable(tmp_path: Path) -> None:
    ctx = ActionContext(
        console=_console(),
        mark_ops=_fake_mark_ops(snail_result={"ok": False, "reason": "NOT_ON_MAP"}),
    )
    sandbox = RuleSandbox()
    rule_body = (
        'local r = mark.snail("charlie", "uniform", "5-1-6")\n'
        'say("mark " .. digits(r.index) .. ".")'
    )
    rule_set = _load(tmp_path, rule_body, ctx, sandbox)
    outcome = run_rule(rule_set, "probe_mark", None, sandbox)
    assert outcome.error is False
    assert outcome.lines == ["Unable, not on this map."]


def test_from_waypoint_passes_three_args(tmp_path: Path) -> None:
    calls: list[tuple[int, int, int]] = []
    ctx = ActionContext(
        console=_console(), mark_ops=_fake_mark_ops(from_waypoint_calls=calls)
    )
    sandbox = RuleSandbox()
    rule_body = (
        "local r = mark.from_waypoint(0, 90, 2000)\n"
        'say("mark " .. digits(r.index) .. ".")'
    )
    rule_set = _load(tmp_path, rule_body, ctx, sandbox)
    outcome = run_rule(rule_set, "probe_mark", None, sandbox)
    assert outcome.error is False
    assert outcome.lines == ["mark 4."]
    assert calls == [(0, 90, 2000)]


def test_mark_ops_none_degrades_every_action_to_not_ready(tmp_path: Path) -> None:
    """No live `MissionMemory`/runner to close over (e.g. `--print-rules`'s
    own standalone load) -- same degrade-rather-than-crash posture
    `request_effector_write=None` already has."""
    ctx = ActionContext(console=_console(), mark_ops=None)
    sandbox = RuleSandbox()
    rule_body = 'local r = mark.here()\nsay("mark " .. digits(r.index) .. ".")'
    rule_set = _load(tmp_path, rule_body, ctx, sandbox)
    outcome = run_rule(rule_set, "probe_mark", None, sandbox)
    assert outcome.error is False
    assert outcome.lines == ["Unable, not ready."]
