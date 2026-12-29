# WB-B14 implementation

Implementer · 88ae7ed6 · READY FOR RE-REVIEW

- E1–E2. Wingmen interleave broad unaided looks, blind binocular sweeps and closer looks from recent noisy estimates. A binocular observation that falls short of identification can cue the narrow sight. The shared optics determine field of view, detection and identification ranges, and observation uncertainty.
- E3. All three optics pass through the existing WB-11 gate in the mission poll. The sight can only release a deferred observation while the earlier estimated aim and current target both remain in regard and the aircraft remains eligible.
- E4. Sight eligibility uses the mission-matched, skew-checked attitude and joined velocity. The Mi-24P and Mi-24V admit bank through both signed 20° limits, with up to 3 m/s climb or descent by default. Regard uses current heading, pitch and bank.
- Review refinement. New and deferred sight observations use Petrovich's existing sight-specific steadiness rule on the latest two distinct attitude timestamps. An unchanged duplicate frame preserves the measured rate, and an inconsistent frame at the same or earlier timestamp cannot grant sight eligibility. The rate guard complements the absolute bank and vertical-speed gates.
- No numbered user decisions. Calibration declarations and generated defaults are in 6bb05c78.

Ruff format and lint, strict source mypy, and generated defaults verification passed. Repository fast selection for the changed runtime and tests passed 284 tests. The final focused run passed 76 tests. Manager fixtures cover abrupt and gentle turns at sight acquisition and LOS release, including a late clear on a duplicate simulation timestamp. Independent re-review and the full suite are next. Live DCS behaviour has not been checked.
