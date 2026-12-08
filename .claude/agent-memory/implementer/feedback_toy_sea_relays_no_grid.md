---
name: toy-sea-relays-no-grid
description: BL-B154 one-law toy (DCS video game add-on) -- a run_case with no `ground` relays no points ahead (ol_gpts 0), so a "the ground path asks nothing over flat ground" test there passes even with the ground path broken; use `ground = function() return 0 end`. Also: a plan's counterfactual threshold on the toy (e.g. collective at its top 5 s) may need a steeper fixture because the toy's climb does not fall with speed
metadata:
  type: feedback
---

Met building amendment 12a (2026-12-08):

1. **The sea is not flat ground with a grid.** `T.run_case` without `ground` hands only the ground under
   him (`ol_ground` set, `ol_gpts` 0). A negative test ("a goal is not terrain: lift 0") over the sea stayed
   green on a mutant that read the height goal as terrain. With `ground = function(x, z) return 0.0 end` the
   grid is relayed and the mutant goes red. Gate "computed" counts on `(st.dbg_gpts or 0) > 0`.
2. **The toy has no speed-dependent climb and no pedal stop**, so "the corner" (collective at its top at
   100 km/h, card 9c) barely appears on the plan's 33 % flank (0.53 s against a 5 s threshold); 38 % shows it.
   The plan's stop clause named exactly this case; steepening the fixture (not the toy) was the remedy.
3. A function of the *speed flown* reaching "exactly the off form at and above X" is not bit-identical when
   another bound holds the *goal* at X: the speed dips just under X (0.2 km/h) and the bits differ.

**Why:** 1 is a tautological negative-space test, found only by running the counterfactual.
**How to apply:** for any one-law ground test, use a ground function, not the sea; run each plan counterfactual
on the toy before writing the assertion. Related: [[one-law-ground-stage-traps]],
[[bench-diff-by-recording-lua-driver-outputs]].
