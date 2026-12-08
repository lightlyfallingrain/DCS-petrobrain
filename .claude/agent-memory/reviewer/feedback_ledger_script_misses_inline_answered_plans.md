---
name: feedback_ledger_script_misses_inline_answered_plans
description: accepted-items-ledger.sh exits 0 with no output on a plan that numbers U<n> decisions but answers them inline (e.g. "## User decisions (2026-12-08)") instead of using the "Decisions Requiring User Input" / "**Answered" header the script greps for -- silence there means "wrong section shape", not "nothing to check".
metadata:
  type: feedback
---

Found reviewing RC-2 (`plans/rc2-chart-drawing/plan.md`). The plan numbers **U1–U5** and the user
answered them directly during the Explore conversation that produced the plan, so the plan writes
them as `## User decisions (2026-12-08)` with the answer folded into each bullet
(`- **U1 — 32m tier only.** ...`), rather than Architect's usual `## Decisions Requiring User
Input` section followed by a separate `**Answered:` line per item.

`.claude/scripts/accepted-items-ledger.sh plans/rc2-chart-drawing` ran, exited 0, and printed
nothing. That is NOT the same as "every U<n> accounted for" — the script's own header says a plan
with no matching section/`**Answered` line "is reported and passes: the ledger can only see what
is numbered." It found no section in the shape it parses, so it had nothing to check, and silence
looks identical to a clean pass.

**Why this matters:** this is exactly the shape of gap the ledger script exists to close (BR-2's
U4, retro 2026-11-13) — an accepted item surviving review unbuilt because nobody held the list. A
small plan answered inline from Explore is low-risk precisely because it skipped a planning step
(Architect's own "Decisions Requiring User Input" phrasing), but that is also what makes it
invisible to the one mechanical check built for this failure mode.

**How to apply:** when a plan has `U<n>` ids but the ledger script outputs nothing, do not read
that as "nothing to verify." Check whether the plan's decisions section matches the script's
expected shape (`## Decisions Requiring User Input` + per-item `**Answered`). If it doesn't — e.g.
an inline-answered "User decisions" section from an Explore conversation — read the U<n> list by
hand against `implementation.md`/the diff yourself, and say explicitly in the review that the
ledger script did not apply and you hand-checked instead (root reviewer.md already asks for this
when there are no U<n> ids at all; the same discipline applies when the ids exist but the section
shape doesn't match).
