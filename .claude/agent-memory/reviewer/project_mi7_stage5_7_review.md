---
name: mi7-stage5-7-review
description: MI-7 Stages 5-7 (mission-interpreter briefing rework) reviewed NEEDS REVISION -- has_reading gates "done" on file existence only, never schema_version, so the first-ever SCHEMA_VERSION bump (this plan's own Stage 1) silently serves a near-empty Stage 7 brief forever instead of re-running.
metadata:
  type: project
---

Reviewed 2026-12-07 against `plans/mi-briefing-reading/plan.md` (U1-U5 amended), `alignment.md`
(E1-E10), `explore-notes.md`, `plan-alignment.md`, `implementation.md` (second pass), commit
`29c49048`. Verdict NEEDS REVISION, one required fix, full account in
`plans/mi-briefing-reading/review-stages5-7.md`.

**What was solid**: a direct recheck of the main loop's "Group name: Springfield11 looks wrong"
observation turned out to be correct DCS-screen behaviour, not a bug — explore-notes' own worked
example ("my callsign: 800" labelled "group name: 800" on the DCS briefing screen) already
establishes that "Group name" means the callsign, not the Mission Editor's internal group id.
Confirmed by reading the real Flaming Aleppo bytes directly (editor name `01-A-Mi-24P011` vs.
callsign-resolved `Springfield11`) rather than trusting the main loop's flag at face value — worth
remembering that a plausible-sounding "this looks like a bug" observation from another agent still
needs the same direct-against-real-data check as anything else, not just a code read.

**Required fix — found by reproducing, not reading**: `service/store.py`'s own docstring states "a
stored reading whose schema_version differs... is not current... the caller treats that as 'run
again'" but that invariant is enforced only in `ReadingStore.load_reading`, never in
`has_reading` (bare `Path.exists()`), which is what `RunManager.state_of`/`request_full` actually
gate "done" on. The project's own test (`test_stale_schema_version_reading_is_not_current`) proves
this split explicitly in its own comment (`has_reading` True, `load_reading` None, same key) but
nobody had connected that to what the *runtime* (`RunManager`) actually does with it. Built a
15-line repro against `RunManager.request_full` with a hand-built pre-bump reading (`schema_
version: 1`, missing `briefing_facts`/`narrative`): state comes back `"done"`, printed output is
an entirely empty brief body, no warning, no re-run queued. This is the project's **first-ever**
`SCHEMA_VERSION` bump (1→2, this plan's own Stage 1), so the gap had never been exercised before;
Stage 7's new fixed-template renderer makes the symptom worse than before (the old generic
key-value dump at least printed stale `purpose`/`task` values; the new one prints nothing for
missing keys).

**Lesson**: when a plan's Risks section asserts "X already handles this correctly, so it's not a
risk" (here: "`service/store.py` already treats a mismatched version as 'not current'... a
correct, already-handled re-read"), that claim names one mechanism but the actual question is
*which call sites* consult it. `grep`-ing for the mechanism's real callers (not just its own
existence) found that only one of several callers used it. The two existing memories on this
exact failure mode — [[feedback_a_literal_pin_is_not_a_drift_guard]] and the stage1-4 review's
`project_mi7_stage1_4_review.md` — are both about a *table* claiming a guarantee it doesn't have;
this is the same shape one layer up: a *docstring* claiming a guarantee that only one of its
callers actually honours. Worth generalizing: "a claim that something is handled" should be
checked by listing every caller of the thing that's supposed to handle it, not just confirming the
handling code itself exists and has a passing test in isolation.

See [[project_mi7_stage1_4_review]] for the earlier Stage 1-4 pass on this same plan.
