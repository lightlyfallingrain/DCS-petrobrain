---
name: trace-field-claimed-added-but-never-wired
description: a new dbg_* state field written by step logic, claimed in the implementation log as "added to trace_fields" -- grep the diff for the trace function itself, not the field name, before trusting the claim
metadata:
  type: feedback
---

BL-B154 amendment 16 (breaks; DCS video game add-on), Stage 5 review. `implementation-stage5.md`
said: "Trace: `ol_spare` (`state.dbg_spare`), `ol_floor_f` (`state.dbg_floor_f`), both added to
`M.trace_fields`." False. `step_wanted` does write `nx.dbg_spare`/`nx.dbg_floor_f`
(`flight_law_one.lua:2402`, `:2449`), but `M.trace_fields` (`:2862`) was never touched in the
whole amendment's diff -- confirmed by `git diff <base>..<head> -- flight_law_one.lua | grep
trace_fields` (no hits) and by calling `L.trace_fields(r.state)` on a toy run and grepping the
output for both keys (absent). Nothing in the test batch caught this because none of (dh)/(di)/
(dj)/(dm)/(dn)/(do) exercise `trace_fields`'s own wire-format string -- they all read toy-level
locals (`r.min_left`, `p.h`, etc.) directly, never the formatted trace line. The gap only breaks
downstream consumers the test suite doesn't reach: card 13's D16-7(2) print list, and
`body-layer/tools/flight_test.py`'s `_break_poll`, which reads `r.get("ol_spare")` and would
silently print `n/a` forever on a live flight.

**Why this slips past a normal review:** the field name (`ol_spare`) *does* appear in the diff --
in the body-layer tool that consumes it, and in the plan/log prose describing it -- so a
text-search for the field name alone looks "present" everywhere you'd check. The only place it is
*absent* is the one function that actually emits it on the wire, and that function's own diff hunk
is empty for this amendment.

**How to apply:** when a plan or implementation log says "field X added to trace/status output,"
don't grep for the field name across the diff -- grep for the *emitting function itself*
(`trace_fields`, `format_trace_line`, `semantic_facts_for`, whatever this module's one write site
is) inside the diff, and if it has no hunk, run the actual function (toy/harness call, not a unit
test of the upstream value) and check the string it returns contains the key. A `dbg_*`/`nx.*`
write by itself proves the *value exists in memory*, never that it *reached the wire* -- those are
two different claims and only one of them is usually tested.

Related: [[feedback_check_the_premise_not_just_the_mechanism]] (same shape: verify the output of
the specific function that makes the plan's claim true, not an adjacent proxy),
[[feedback_claimed_gate_order_mirroring_needs_checking_against_source]].
