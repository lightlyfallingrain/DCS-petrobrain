# BL-21 stage 3, third review: Mi-8 Mode 1 (review)

Role: reviewer. Revision: `5fba8d43e` (feature/bl-21-mi8-mode1) with the prepared, uncommitted
merge of `31840afd9`, conflicts resolved and staged. Verdict: **APPROVED**

## Both earlier findings

Resolved by redesign: the two-point fit, `trustworthy` and the mismatch guard (prior review,
`31ca67744`) no longer exist. One continuous estimator (`fast_write_bias`,
`flight_control.lua:2749-2784`) replaces all of it.

## Estimator correctness

Read `flight_control.lua:2673-2982, 3150-3182` line by line. One-frame delay confirmed: `fast_write_bias` reads `fc_last_command`
before this frame's own `write_outputs` runs. The `0.02s` lead/`0.15` floor on the start factor,
the `0.05s` smoothing tau and the per-axis sign/scale/offset mapping all match the code. No
self-feedback: `samples.lag` tracks `written` alone, pinned or not, so a committed bias can't
corrupt its own future estimate (bench `..._does_not_corrupt_its_own_estimate`, run, passes).
State resets fully at every take; release paths leave fast-bias state stale but nothing reads it
before the next take rebuilds it (traced every call site).

## Real-data verification: own literal-Lua replay (written before reading the author's own)

Lua driver embedding the verbatim `fast_write_bias` body/constants, fed the real
traces' `out_pitch`/`out_roll` (written) and `ck_p`/`ck_r` (measured; already command domain,
Mi-8 pitch/roll `scale=sign=1, offset=0`), one-frame delay preserved. Ran all 8 real takes (7
good + known-bad take 3 of `mi8-mode1-second-flight`):

- Good: max `|estimate|` is 0.467 (trim-flight take 1's roll, true -0.461). At release -0.449 (diff 0.012), at 1 s -0.455
  (diff 0.006).
- Bad: both axes exceed 0.5 within ~0.19 s (pitch -0.588 at t=0.188, roll -0.550 at t=0.298) --
  `handback_trim` fires.

Limitation: traces log every ~0.04 s, not at ~140 Hz. The margin to 0.5 is real, not wide.

## Edge cases

0.46 trim (both signs/axes, level and banked, instant step, 20 s observed) and a step past the
bound: `test_flight_control_mi8_trim_reset_lua.py`, pass. A plausible vs. the bad rate-limited
take: both covered, pass.

## Mi-24P and the merge

Merge base `b90c1d883`; origin/main's only touch to `profiles/` or `flight_control.lua` was a
`mi-24p.lua` path-in-comment rename (`config/sequences` -> `config/rules`), already resolved in
the staged merge -- no remaining `config/sequences` reference anywhere except one inert comment
in `switches.lua`. Both aircraft types still registered in `aircraft.lua`.

## Checks run, all green, independently

`TestFastWriteBiasTrim` (26); write-bias closed-loop + trim-reset (68); Mi-8 bench + slip (55);
`test_flight_control_lua.py` full file (140); combined `mi8|mi24|flight_control|slip` selection
(567 passed, 6 skipped, 2 xfailed).

## Not verified

Full aircraft-layer/body-layer/audio-adapter suites beyond the author's reported run
(2730/1181/5357, one unrelated flake). `guard/est.py` not executed, only compared structurally. The real trim-reset
snap; an exhaustive scan beyond the 8 takes examined.

## Orchestrator's supplement (measured after the review)

- Mi-24P against `31840afd9`: written commands identical to 17 digits; 60 s at 140 Hz, 5-255 km/h,
  release and retake.
- 64 trim jumps of 0.05-0.46, 20 s each, hold 0.2 s: no hand-back; level bank at most 2.3 deg, nose
  3.3 deg. The bench's 22 deg nose in turns also appears without a jump.
- The branch's body-layer changes don't touch the BL-17 effector queue.

## Next action

None for the reviewer.
