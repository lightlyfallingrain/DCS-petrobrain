---
name: flight-control-toy-plant-must-close-psi-loop
description: a direct-state (non-closed-loop) toy-plant scenario against flight_control.lua's heading-rate shaper that never updates measured.psi_deg silently inflates the settled turn rate/lift-length forever -- cost five tests a debugging round, BL-16 LV-2 rework (2026-11-28)
metadata:
  type: feedback
---

When writing a toy-plant test against `law_update`'s heading-rate shaper (`r_d = next_state.r_ref +
k_heading_track * law_wrap180(next_state.psi_ref - measured.psi_deg)`) WITHOUT a full closed-loop
plant (i.e. a direct-state test that calls `law_update` in a loop but never advances
`measured.psi_deg`), the heading-error feedback term never collapses to ~0 because `measured.
psi_deg` stays frozen while `psi_ref` (the shaper's own internal reference) correctly converges
toward the goal. The result: `r_d` (hence `a_r_d` and the lift length `n_d` derived from it) keeps
growing without bound for as long as the loop runs -- a scenario that "settles" at 400 steps reads
`n_d ~= 1.9` instead of the expected `~1.15` (`1/cos(30deg)`, BL-16 LV-2 rework's own bank cap).

**Why this was hard to spot**: the SHAPER's own reference (`psi_ref`) looks correct in isolation
(it reaches the goal heading and stops moving), so a trace that only prints `psi_ref`/the goal
looks fine; the inflation is specifically in `r_d`, the law's actually-commanded rate, which is
`r_ref` PLUS this unclosed error term.

**Fix**: in any direct-state scenario (not using one of the file's existing closed-loop drivers
like `_BREAK_PLANT_DRIVER`/`_LV2_CLOSED_LOOP_DRIVER`, which already integrate `measured.psi_deg`
every step), add one line inside the loop: `measured.psi_deg = (measured.psi_deg + state.dbg_r_d *
dt) % 360.0` (open-loop integrating the LAW's own commanded rate is enough -- no real bank-lag
plant needed for a lift-length/settle-value test).

**Second, related trap**: a scenario built around a FINITE heading goal (e.g. a 90 deg break) has a
"mid-turn plateau" and a "fully settled" phase that give very different answers for "what does the
law settle on" -- the lift length/bank genuinely DECAYS back toward 1/level once the shaper starts
decelerating near the target (confirmed by tracing it: peaks ~5s in, starts decaying ~8s in for a
120 km/h 90 deg break at `break_omega_heading=1.0`). "n_d at settle" in the project's own plan
language means the mid-turn plateau (what the law holds for most of the turn), not the asymptotic
end state after the break is over -- pick `steps` to land in that plateau window (confirm by
tracing a few points, don't guess).

**How to apply**: whenever writing a NEW direct-state (non-closed-loop) test against this law's
heading/turn-rate path, close the `measured.psi_deg` loop explicitly and verify by tracing
intermediate values before trusting a final "settled" number, especially for a finite (not
continuous) heading goal.
