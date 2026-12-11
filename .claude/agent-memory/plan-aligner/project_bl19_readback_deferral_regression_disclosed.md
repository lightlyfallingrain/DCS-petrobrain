---
name: project_bl19_readback_deferral_regression_disclosed
description: BL-19 Set Mark — ported mark_target off the deferred-readback path named by CLAUDE.md; disclosed cleanly, still worth a direct user question before shipping.
metadata:
  type: project
---

BL-19 (`plans/set-mark/plan.md`, Amendment 2 review) ported `mark_here`/`mark_target` from Python
closures onto `"always"`-category Lua rules (D3). `body-layer/CLAUDE.md` names `mark_target` by
name in its list of readbacks deferred while `CalloutScheduler.busy_until_sim` is modeled busy —
Lua-rule dispatch has no generic equivalent (only `flight_control*` categories get one). The
implementer caught this themselves, pinned it with a regression test
(`test_mark_rule_dispatch_is_not_deferred_by_the_busy_channel`), named the exact CLAUDE.md
paragraph, and the main loop recommended accepting it before dispatching plan-aligner.

**Why this still got a Finding/CONCERNS rather than a clean pass-through:** a disclosed departure
with a pinned test is not the same as a settled user decision. Nobody but the user can judge
whether an overlapping/dropped "mark N" (no retry word exists for a dropped answer, unlike "say
again" for a misheard command) is acceptable for this specific readback. "Main loop recommended
accepting" in a dispatch brief is a recommendation to evaluate, not pre-approval — [[feedback_verify_state_not_the_account_of_it]] applies to a brief's framing too.

**Also exercised:** a positive whole-plan-check catch already closed before the check ran — Amendment 2's `_consume_heading` fix touched a slot type used well outside this feature
(`turn_heading_relative`, `scan_bearing_deg`); the implementer found the regression only by running
the *full* test suite, not the fast/targeted one, and fixed it before handoff. Worth noting as the
real shape the whole-plan check exists to catch — this time the implementer caught it first.
