# BL-21: faster start out of the hover (review)

Role: reviewer. Revision: `49a1931ab` (parent `d5b586012`), branch `feature/bl-21-mi8-mode1`.
Verdict: **NEEDS REVISION**

## Required finding (Major)

`speed_row` (`flight_law_one.lua:1612-1620`) raises the forward accel/jerk/snap bound only while
`gaining`, dropping straight back to the routine bound the instant the goal is lowered. If the
pilot commands a stop while still mid-acceleration out of the hover, the aircraft has already
built far more momentum than before, and the unchanged routine deceleration bound takes much
longer to kill it — a large overshoot.

Bench (custom schedule driver, v0=0, goal 120 km/h, goal 0 at `stop_t`, height held, Mi-8MT,
`RPM_BY_C_MI8_FLIGHT2`):

| stop at | peak speed (HEAD) | peak (parent) | settle (HEAD) | settle (parent) |
|---|---|---|---|---|
| 3 s | 38.8 km/h @10.2s | 7.3 km/h @7.0s | — | — |
| 4 s | 41.7 km/h @10.5s | 9.8 km/h @7.8s | 22.1 s | 4.0 s |
| 5 s | 47.5 km/h @11.1s | 12.6 km/h @8.8s | 24.0 s | 13.2 s |
| 6 s | 54.0 km/h @11.8s | 15.6 km/h @9.8s | 25.9 s | 14.9 s |

Across the owner's suggested 3-6 s window, HEAD overshoots 3-5x further and takes roughly twice
as long to return than before. Height deviation stays small (0.17-0.20 m HEAD vs 0.01-0.06 m
parent) and rotor stays clear — not a safety issue, but an uncommented regression on "push
forward, then change your mind", which the acceptance criteria didn't anticipate and none of the
8 new tests exercise (all apply one goal and let it run). The "already does this, only adds
tests" claim holds for height-into-hover (verified below) but not for this interaction.

**Required outcome:** the owner must explicitly accept this trade-off or the design must change
(e.g. cap the boosted window, or momentum some other way).

## Verified correct (no finding)

- Mi-24P profile/bench output byte-identical to parent (0→120, 60→0); `hover_out_accel_mps2` nil
  there, `finite(nil)` false, so the new branch is a true no-op.
- implementation.md's own numbers (20.6 s vs 30.9 s to 120 km/h, height within 0.2 m) reproduce
  exactly.
- Barometric/radar height-into-hover identical HEAD vs parent — pre-existing, test-only as
  claimed.
- Turn + climb/descent + head/tail/crosswind near 60 m AGL (50 m floor): height, sink, rotor
  (≥91.9%), pedal room all close to parent, no hand-back either side.
- Alternating speed commands, and a 60→0→100 reversal while slowing: no chatter (stick step
  ~0.002 both sides), no hand-back.
- Small hover moves (5 km/h) and drift hold: gentle, within the test's own ±6° bound, unaffected.
- All 59 `test_mi8_bench_lua.py` and all `test_debug_api_lua.py` cases pass on HEAD.

## Not checked

Full aircraft-layer suite (timed out past 60 s in budget; ran the two touched test files plus
new/adjacent bench cases only). No DCS live flight. Performance/security is another agent's.
