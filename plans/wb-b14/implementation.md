# WB-B14 implementation

Implementer · 53e27913 · READY FOR REVIEW

- E1–E2. Wingmen interleave broad unaided looks, blind binocular sweeps and closer looks from recent noisy estimates. A binocular observation that falls short of identification can cue the narrow sight. The shared optics determine field of view, detection and identification ranges, and observation uncertainty.
- E3. All three optics pass through the existing WB-11 gate in the mission poll. The sight can only release a deferred observation while the earlier estimated aim and current target both remain in regard and the aircraft remains eligible.
- E4. Sight eligibility uses the mission-matched, skew-checked attitude and joined velocity. The Mi-24P and Mi-24V admit bank through both signed 20° limits, with up to 3 m/s climb or descent by default as the simulated stability proxy. The regard check uses current heading, pitch and bank.
- No numbered user decisions or material deviations. Calibration declarations and generated defaults are in 6bb05c78.

Ruff format and lint, strict source mypy, and generated defaults verification passed. Repository fast selection passed with 1,599 passed, 5 deselected and 4 expected failures after moving test scratch files off the full system filesystem. The final focused run passed 71 tests, including 21 new optics fixtures. Independent review and the full suite are next. Live DCS behaviour has not been checked.
