---
name: project_bl16_released_break_reference_asymmetry
description: BL-16 mode 1 law -- in a released break a w_ref ABOVE a sinking aircraft stays wound into the next floor bind (s14c defect), one BELOW it self-brakes first; and the break hold CAN put the collective on the bottom stop (entry -0.5 minus drop 0.55) -- check "held well off its stop" claims
metadata:
  type: project
---

Found reviewing sortie-14 fixes 1/3a/3b on `feature/bl16-lift-vector-law` (2026-12-01,
`plans/flight-lift-vector/review-2026-12-01-s14-fixes.md`). Video game add-on law (DCS Mi-24P).

**Asymmetry.** In a released break nothing ties `w_ref` to the aircraft except the governor/3b cap
above and (pre-3b) the floored bound below. A reference running *above* a sinking aircraft never
reaches its goal, so it arrives wound at the next floor bind (s14c: +6.2 while sinking 9.2). A
reference running *below* the aircraft carries `h_ref` to the goal (≥ break floor) first, so the
shaper brakes it before the aircraft binds -- in the toy plant this made the bind *stronger*
(a_u_d 3.3 vs 1.5 m/s²), not weaker. So a missing LOWER bound in a released break is not the
mirror of s14c.

**The hold reaches the bottom stop.** `u_c_hold = break_entry_u_c − break_drop × s_turn`; a break
entered at the routine collective floor (−0.5) with the full 0.55 drop clamps to −1. The
implementer's "harmless with the collective held well off its stop" was false; the conclusion held
for a different reason. Read every "X, so Y" in a BL-16 log as two claims.

**Why:** the 3c / finding-6 design pass (break floor on/off switching) will reason about which
bounds `w_ref` needs in a break; this saves re-deriving it.
**How to apply:** when a change reorders the governor/floored/3b `elseif` chain, construct the
bottom-stop break (plant `k_down` 6, entry from a descent, optional updraft) and compare `w_ref`
and `a_u_d` at the first bind. The scratch technique -- point `law._FLIGHT_CONTROL_LUA` at a mutated
copy and call `law._s12_run` / the test functions directly -- needs no `src` edit.
Related: [[feedback_bl16_stacked_fixes_and_chained_digest_asserts]].
