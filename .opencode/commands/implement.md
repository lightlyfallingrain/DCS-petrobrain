---
description: Implement a named Claude-Code plan (optionally one stage) on the named branch, then commit and report
agent: implementer
---

Petrobrain is a hobby add-on for the DCS World flight-simulation video game;
this is simulated game code, not real hardware.

Implement the approved plan at the path given below, following your agent
instructions exactly (read the plan first, verify branch/HEAD/tree, smallest
change, run the subproject's checks, commit on the branch only, report).

Arguments: $ARGUMENTS
Expected form: `<plan-path> [stage-or-section] <branch>`
Example: `plans/body-layer/plan.md BL-16-stage-2 feature/bl16-stage2`

Rules for interpreting the arguments:
- The last whitespace-separated token is the branch name, unless the
  arguments say "create branch", in which case create `feature/<plan-slug>`.
- Anything between the plan path and the branch is the stage/section to
  implement. If no stage is named, implement the plan's next unbuilt stage
  only — and say which one in your report before editing.
- If the plan path, branch, or stage cannot be determined, stop and ask.
  Do not guess, do not edit on `main`, do not commit partial work silently.
