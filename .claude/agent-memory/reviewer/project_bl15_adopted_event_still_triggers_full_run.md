---
name: bl15_adopted_event_still_triggers_full_run
description: BL-15 Stage 5/6's advance_briefing_state makes no distinction between a genuine mission (re)start and an adopted first event -- an adopted cold-start mission still gets a full MI run requested, contradicting the plan's own invariant that it never should.
metadata:
  type: project
---

`plans/bl15-mission-start/plan-stage2.md` states, in three separate places (Stage 5's own
paragraph, the Invariants section's "Model work on the ground (E10)", and Risks & Unknowns), that
an **adopted first event** (body-layer started mid-mission, no reset fired) must load route/
reading silently and **never request a full MI run**. The built state machine
(`belief.briefing.advance_briefing_state`/`_advance_on_reset`/`_apply_route_result`) has no
parameter distinguishing "adopted" from "genuine reset" at all -- both of `_check_for_new_mission`'s
call sites in `body.py` route through the identical `reset=True` path, and once the deferred route
result classifies the mission cold, `_apply_route_result` unconditionally sets
`request_full_key`. So an adoption of an already-running, never-before-seen cold-start mission (the
common case) silently kicks off a 1-3 minute Ollama run and eventually speaks "Mission questions,
commander"/"Briefing ready" for a mission the pilot is already flying -- exactly what the plan
forbids.

**How this was found**: not by reading `advance_briefing_state` in isolation (its own unit tests in
`test_briefing.py` are thorough and all pass) but by tracing the *caller side* -- grepping
`test_body.py` for `mission_reading_client`/`briefing_state` and finding zero hits, meaning the
wiring between the two call sites and the pure function was never tested at all. The pure
function's own signature has no slot for the distinction the plan requires, which is the tell: if
the plan names a case ("adopted") as behaviourally different and the state machine's parameters
can't express that difference, the difference isn't implemented, whatever the unit tests for the
cases it *can* express say.

**Pattern for next time**: when a plan requires two *triggers* to produce different outcomes (here:
"genuine start" vs. "adopted first event", both producing the same `reset=True` call), check
whether the thing being called can actually tell them apart -- not just whether each call site is
individually correct. A state machine's exhaustive unit tests prove nothing about a distinction its
own parameter list has no room for.

See `plans/bl15-mission-start/review-stage2-stages5-6.md`, Required Fix 1, for the full trace and
fix shape (thread an `adopted` bool through to suppress `request_full_key`).
