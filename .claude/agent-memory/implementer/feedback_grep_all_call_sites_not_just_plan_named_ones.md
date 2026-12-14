---
name: grep-all-call-sites-not-just-plan-named-ones
description: a type/dataclass-shape change's test impact is found by grepping every call site of the old constructor, not by trusting the plan's own test-impact list
metadata:
  type: feedback
---

When a plan changes a dataclass's field shape (e.g. `rule_patterns.CompiledRule.pattern` ->
`patterns`, BL-17 multi-pattern stage, `plans/speech-rules/plan-multi-pattern.md`), grep every
`ClassName(` construction site across the whole test suite before starting, not just the test
files the plan names.

**Why**: the plan named `test_command_matcher_rules.py` and `test_flight_rules_matching.py` as
needing updates for their own `_rule()` helper (both build `CompiledRule` directly). A third file,
`test_command_matcher.py`, had an **independently-written, identically-shaped** `_rule()` helper
(`TestHvrtBareWordShortcut`) that the plan never mentioned — it broke with the exact same
`TypeError` once the field was renamed. Caught only because `pytest tests -q` (the full suite, not
just the targeted selection) was run before declaring the stage done.

**How to apply**: before editing, `grep -rn "ClassName(" tests/` across the *whole* subproject,
not just the plan's named files. The plan's test-impact list is a hypothesis (the role's own
process step says so) — a phantom entry is loud (you look, don't find it), but a *missing* entry
is silent until the full suite runs. Cross-reference against `grep` before trusting the list is
complete, especially for a dataclass/type-shape change where several test files independently
copy the same construction pattern.

See also [[feedback_test_fixture_pattern_drift_from_real_lua]].
