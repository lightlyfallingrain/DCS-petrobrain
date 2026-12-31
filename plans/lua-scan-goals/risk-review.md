# Lua scan goals risk review

Performance and Security reviewed `1514397a1695a2597b0dd9194483c29d07d19a4a` against `ff27230a9`. **NEEDS REVISION** for U1 optic scope.

- **Performance approved.** Scan geometry adds bounded local polling work. Lua accepts at most two sight windows and a 180° azimuth span. Raster sizes derive from finite angles and fixed optic fields. A representative 180° tilted world scan generated 4 binocular, 11 narrow-sight and 8 fallback steps in 0.158 ms per iteration over 3,000 offline iterations. The maximum accepted HUD rectangle yielded 50, 16 and 56 steps for binocular, wide and narrow optics respectively. The change retains mission-scoped areas and existing poll and network paths.
- **Defensive security approved.** Checked Lua actions reject nonfinite, unordered and out-of-range geometry and invalid optional window pairs. Callout text is length-bounded. Candidates use ownship pose and believed contact positions. The change adds no listener, dependency or host execution capability.
- **U1 required finding.** Automatic 9K113 acquisition checks that a contact center belongs to the scan, then `_sight_contact_sweep` in `belief/optic_policy.py` clips its uncertainty raster only to the gimbal. In the production `decide` path at heading 320°, a contact at 334° with the ordinary 15° uncertainty creates aim centers at 334°, 324° and 344°. Polling at simulated seconds 1, 13 and 25 actually commands all three, so the 305°–335° scan can still aim at 344°. Keep automatic uncertainty aim centers within the explicit scan bounds and add a near-edge regression using ordinary nonzero uncertainty. Retain deliberate pointing and lock priorities.
- **Verification.** 190 focused scan and sight tests, ledger and diff checks passed. The reproduction and timings used offline Python fixtures. Live DCS timing was outside this review.

Next action is to correct automatic uncertainty aim and re-review the result.
