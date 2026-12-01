---
name: project_bl16_lv_pedal_ceiling_bias_domain_mismatch
description: BL-16/LV low-speed yaw amendment traces E1-E12 mostly clean but the ceiling-learner gate and ease trigger compare a pre-write-bias quantity against a ceiling measured post-bias; grep law_domain/LAW_DIR vs SIGN and command_for's +b step before trusting a plan's own "domains coincide" claim.
metadata:
  type: project
---

Low-speed yaw authority amendment (2026-11-28, `plans/flight-lift-vector/plan.md`) traced cleanly
against most of the goal check's E1–E12, but section A's ceiling-learner gate and section B's
near-ceiling ease compare `law_out.pedals`/`state.pedal_total` (pre-write-bias, computed as
`pedal_output_now` before `command_for` ever runs) directly against `ceiling` (seeded 0.678,
measured as `p_meas = -arg`, i.e. *post*-bias, physical). `command_for` adds the write bias
(`write_bias_seed.pedals = 0.32` in `flight_profile.lua`) **after** `law_domain(law_out)` — a
separate step from the sign-only `LAW_DIR` table the plan's own "no conversion needed" claim
addresses. With `pedal_limit_positive = 1.0` (unclamped integrator), this delays the "at ceiling"
gate by roughly the bias magnitude (~0.32, far bigger than the 0.05 margin) after the physical
arg has already pinned — reproducing the exact "collective keeps rising while pinned" and
"pin misread as bias drift" failures the section claims to fix. Caught by reading
`learn_write_bias`/`command_for`/`law_domain` in the actual code, not by trusting the plan's own
one-line domain-equivalence claim — and by noticing the plan's own diagram 3 states the *correct*
comparison (`abs(p_meas)` vs ceiling) while section A's prose uses the wrong one, i.e. the plan
contradicts itself and the diagram is the one to trust.

**Why:** a plan can get `LAW_DIR` (sign-only law↔command mapping) right and still conflate it
with a *different*, additive mapping (`write_bias`) that the same code applies one step later —
"domains coincide" is a claim worth re-deriving from the code's own pipeline order, not accepting
from the plan's prose, especially when a diagram elsewhere in the same plan silently gets it right.

**How to apply:** whenever a plan introduces a new live-learned limit/ceiling that is compared
against a law-domain quantity, trace the actual write pipeline (`law_out` → domain mapping →
additive bias/offset → clamp → physical result) and check which stage the plan's comparison
constant was measured at vs which stage the comparand is read from. A probe-measured physical
value (arg) is downstream of every additive term; a law-domain/pre-write quantity is upstream of
all of them. See [[project_bl_b112_buk_forward_note_wrong_precedent]] for the general pattern of
checking a plan's self-consistent reasoning against the thing it reasons about.
