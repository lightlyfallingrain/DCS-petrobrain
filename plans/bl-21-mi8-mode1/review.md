# BL-21: faster start out of the hover (review)

Role: reviewer. Revisions: round 1 `49a1931ab` (parent `d5b586012`) — NEEDS REVISION. Round 2
`b466127d8` (fix for round 1's finding) — **APPROVED**, one disclosure item for the owner.

## Round 1 (settled)

`speed_row` boosted the forward accel/jerk/snap bound only while `gaining`, reverting to the
routine bound the instant a lower goal was set. A stop mid-push (3-6 s in) overshot 3-5x further
and took ~2x longer to return than before BL-21 (e.g. stop@4s: 41.7 km/h peak / 22.1 s settle vs
9.8 km/h / 4.0 s on the parent), and none of the 8 new tests exercised a mid-run goal change.

## Round 2: `b466127d8`

Fix: `gaining` also holds while `nx.ref_spd.v > 0` (still coasting up), so the boosted jerk/snap
— never the deceleration bound itself — cut the lag before the reference winds down. New test
`test_a_stop_during_the_faster_start_ends_it_briskly` (3 cases) passes on HEAD; all 62 bench +
15 debug-api cases green.

Reproduced the coordinator's numbers independently (custom schedule driver, same bench as round
1): peak after a stop at 2/3/4/6 s: 20.1/26.4/33.6/49.2 km/h (claimed 20/26/34/49, matches);
49a1931ab gave 47.5/39.1/44.2/56.3. Peak comes 3.9-4.4 s after the stop on HEAD, matching the
parent's own ~3.8-4.3 s baseline and a 100→150→100 reversal (+3.9 s) — restored to the system's
ordinary reaction lag, down from +5.5 to +8.4 s pre-fix. Stick step at most 0.0048/frame (claim
"≤0.005" holds). Mi-24P: byte-identical stop@4s peak (5.922 km/h@7.56s) before and after this
fix — still a true no-op.

New problems checked, none found: no stick kink at the `ref_spd.v=0` crossing (max step
0.0001-0.0011 near crossing); stop-then-push-again gives no hand-back, no extra overshoot
(120.0-120.4 km/h, same both sides); `hover_h="hold"` right after the stop does not shorten the
coast — same 33.6 km/h peak as the stop alone, since hold adds no extra braking; a lateral
`hover_h` move cancels the forward push (final V≈0) and `backward` has no effect while still
accelerating (final V≈120) — both identical HEAD vs pre-fix, pre-existing and unrelated.

**Disclosure for the owner:** the remaining overshoot (20-49 km/h depending on when the stop is
called, vs 4-16 km/h before BL-21) is what the faster push itself has already built up by that
moment, not an added lag — proportionate to "push harder, so there's more to unwind," not a
defect. Separately (pre-existing in `49a1931ab`, not from this fix): pushing to 120 km/h into
quickly-rising terrain that forces a ground slow-down costs more margin than the old law —
min AGL 67.2 m / sink 4.56 m/s vs 76.8 m / 3.15 m/s without the feature, in one bench case with a
400 m rise starting 300 m out. Still clear of the 50 m floor and 88 % rotor floor; worth
mentioning, not blocking.

## Not checked

Full aircraft-layer suite (ran only the two touched test files plus new/adjacent bench cases,
each under a minute). No DCS live flight. `risk-review.md` untouched (another agent's).
