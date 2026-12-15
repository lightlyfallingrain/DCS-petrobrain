---
name: lua-trigger-rules-body-wiring-untested
description: Lua trigger rules review, every unit (engine queue, rules API, check tool) had tests but the body.py poll-loop wiring between them had none — mutating both wiring points left 310 tests green; for a new rules→body seam, mutate the closures and the poll-loop drain, not only the units.
metadata:
  type: project
---

`feature/lua-trigger-rules` (2026-12-15, self-review under `/non-agentic-workflow`). The
implementation shipped 50+ new tests: engine queue, `run_trigger_handlers`, `check_rules`, the
shipped `switches.lua`. All of them call the units directly. The poll loop's half —
`drain_fired` → `trigger_rule_runner` → `queue_effector_table` → `enqueue_table` — had none:
replacing the dispatch with `if False:` **and** dropping the enqueue branch left
`test_body.py`/`test_rules_effector_action.py`/`test_crew_console_rules.py` green.

Fixed with one poll-loop test reusing `test_body.py`'s seat harness
(`_start_effector_poll_loop`), binding `seat-pilot` to role `copilot` so a stale role read also
fails it.

**How to apply:** when a feature adds closures in `body.py` that connect `rules/` to `belief/`,
mutate the wiring in `body.py` itself (the closure and the poll-loop drain), not just the units.
Also: a plan that keeps its user decisions in a table, not a "Decisions Requiring User Input"
section, is invisible to `accepted-items-ledger.sh` — ledger it by hand in the review.
