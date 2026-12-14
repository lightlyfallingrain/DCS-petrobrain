---
name: recurring-plan-test-file-naming
description: plans/implementers naming an incomplete test-impact/call-site list has recurred 4x+ — graduated from "watch for it" to "the plan's own list is a floor, grep for the rest" (BL-17 multi-pattern, 2026-12-11)
metadata:
  type: project
---

**Graduated 2026-12-11 (BL-17 multi-pattern DoD).** A 4th and 5th occurrence landed on one branch:
the Implementer found `test_command_matcher.py`'s own `_rule()` helper broke the same way as the
two files the plan named, by grepping every `CompiledRule(` call site rather than trusting the
plan's list (own new memory: `.claude/agent-memory/implementer/
feedback_grep_all_call_sites_not_just_plan_named_ones.md`); separately, Reviewer's Required Fix 1
found the plan's own Stage 2/3 test-impact list (D22/D23's named proofs) simply had not been built
at all — not wrong, not omitted by oversight, just not done, caught only because the Reviewer
checked the plan's named list against what actually existed (own new memory: `.claude/agent-memory/
reviewer/feedback_plans_own_test_list_is_a_checklist_not_a_log_entry.md`). Both are the same shape
as the three below: a plan's named scope (test file, call site, or test case) is treated as the
complete set, when real coverage/call sites extend past what was named.

**This is no longer "if a fourth occurrence surfaces" — it surfaced, twice, on one feature.** The
recommendation below (Architect greps before finalizing a plan's test-impact list) is sound but
insufficient on its own: this stage's gaps were not wrong file names, they were *missing test
cases the plan correctly named* that nobody built until Reviewer checked. **Process signal for the
next retro**: the mechanical floor already exists for *decisions* (`accepted-items-ledger.sh`
checks every `U<n>` is mentioned); there is no equivalent floor for a plan's own named *test*
list — nothing mechanically checks that every test the plan's Implementation Plan explicitly
promises was actually written, the same way the ledger checks every accepted decision was
addressed. Worth proposing as a companion script or a Reviewer checklist line, not just a watch-for-it note.

Three earlier, separate occurrences, across different features, of a plan naming a test file/expectation
that turns out not to match reality at implementation time:

1. A design named an `xfail` test it expected to flip; the test no longer existed under that name
   (folded into another by an unrelated commit). See `NOTES.md` — "A design written against a
   stale test list produces phantom expectations."
2. A file referenced in a plan's test list was omitted from the actual list entirely (referenced
   in `plans/voice-command-completeness/implementation.md` Notable Discoveries as a prior
   incident, no further detail recovered there).
3. `plans/voice-command-completeness/plan.md` named `audio-adapter/tests/
   test_transcript_queue.py`/`test_server.py` for the `TranscriptEvent`/`POST /transcribe` wire
   changes; real coverage lives in `test_transcribe_api.py` — a real file, just named wrong.

**Why this matters:** all three were caught cheaply (implementer grepped before writing), so no
branch shipped broken from it. But three variants of the same failure shape (doesn't exist /
omitted / wrong name) across unrelated features suggests the generating step is Architect's
plan-writing, not Implementer's execution discipline — each incident was caught downstream of
where it was introduced.

**How to apply:** if a fourth occurrence surfaces, this graduates from "worth a NOTES.md entry"
to "worth a checklist step" — recommend Architect grep for every test file/test name a plan cites
before finalizing it, the same verify-before-trusting discipline
[[verify_roadmap_prose_claims]] already applies to ROADMAP/plan prose claims. Not yet acted on as
a process change; recorded here so the next DoD pass that sees this pattern doesn't have to
rediscover the count from scratch.
