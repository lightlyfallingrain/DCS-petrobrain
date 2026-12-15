---
name: bl-b154-stage1-bench-gate-stop-is-by-design
description: BL-B154 Stage 1 stopped at the bench gate with two failing bench cases ((o1), (o5) at 1.6) — this is the plan's own stop condition, not an implementation defect; check the plan's own stage-order text before reading an incomplete stage as a miss.
metadata:
  type: project
---

BL-B154 Stage 1 ("Hold and take") built the law, then stopped before card (g) because two bench
cases ((o1) the pitch row at a 0.4 s growth/0.10 s delay, and (o5) at the stick's true effect 1.6x
assumed) do not pass. This is **not** a defect to flag: Amendment 3's "order inside Stage 1" in
`plans/flight-law-one-law/plan.md` (section 7, Implementation Plan item 2) says explicitly "a case
that does not pass stops the stage and goes to the user with its numbers, untuned." The implementer
correctly stopped, built (c) through (f) anyway (reasoned as independent of the user's pending
answer), and surfaced both failures with their numbers and the plan's own named one-number remedies
(stick bound toward 2.0 /s; `w_pitch` down) rather than tuning past the gate itself.

**How to apply:** when a stage's own plan text names a stop condition tied to a bench/measurement
outcome, check that text before reading an unfinished stage (no card flown, open items left for the
user) as a miss. The right question is "did the stage stop where the plan says it should," not "is
the stage complete." Also: an engineering-domain constant derived by extending an existing pattern
(here `snap_speed_mps4 = g × nose_accel_max_deg_s2 / DEG`, one derivative down from the plan's own
`jerk_speed_mps3 = g × nose_rate_max / DEG`) is worth checking numerically before treating it as an
unexplained deviation — it checked out exactly (1.369 ≈ 1.37) once computed.

See [[feedback_do_not_reinvent_the_wheel]] for the general pattern of checking derivations against
an existing one before calling them novel.
