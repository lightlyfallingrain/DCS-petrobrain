---
name: project_bl_b154_amendment14_sink_room_predictive
description: BL-B154 amendment 14's sink_room reads a predicted sink (w + lift-row acceleration over lift-per-vs), not the sink now -- a pattern worth recognizing elsewhere in this law
metadata:
  type: project
---

BL-B154 amendment 14 (Stage 7, slow flight and hover; `plans/flight-law-one-law/plan.md` 1.25
D14-7) built `M.sink_room` to read the sink the collective is **already heading for**
(`-w - a_u / lift_per_vs(ias)`), not the sink measured this step, and departed from the plan's
literal "2.5 m/s at hover" in favour of the height row's existing `vrs_tight_max_descent_mps`
(2.0 m/s) -- a case where the plan's own prose number was simply wrong against the table it said
it reused, and the code (and its test, `test_cq_the_pedal_on_its_stop_never_sinks_past_the_bound`)
is right.

**Why this matters for review, generally:** a rate bound enforced on the *collective's* rate of
change does not bound the *resulting* vertical speed -- the sink keeps growing for about
1/`lift_per_vs` seconds after the collective stops moving (measured on the bench: reading "now"
gave 2.85 m/s against a 2.0 m/s bound; reading the prediction gave 2.003 m/s). Any future
mechanism in this law that bounds a *rate on an actuator* to protect a *result* (sink, bank rate,
whatever) should be checked for this same gap -- does it bound the actuator's movement, or the
thing the movement is supposed to keep in bounds? This exact gap was flagged by
`plan-aligner`'s alignment check (`plans/flight-law-one-law/alignment.md` "Amendment 14," Finding
1) before the build, and the Implementer's fix is the kind of answer to look for: a predictive
read of the bound quantity, not just a tighter gate on when the actuator may move.

See also: the commit record's own "Notable Discoveries" in
`plans/flight-law-one-law/implementation-stage1.md` ("A rate bound enforced on the collective's
movement does not bound the sink it causes...").
