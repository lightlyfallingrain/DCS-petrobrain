# BL-21 stage 3, second review: Mi-8 Mode 1 (review)

Role: reviewer. Revision: `31ca67744` (feature/bl-21-mi8-mode1). Verdict: **NEEDS REVISION**

DCS World video-game add-on; the simulated Mi-8/Mi-24P, no real hardware.

## Required findings

1. **Mismatch guard's own margin claim is unverified and may be false**
   (`flight_control.lua:2766-2778`, `FAST_BIAS_MISMATCH_BOUND = 0.25`). Plan/implementation claim
   the worst real residual is 0.124/0.171 deg, "checked offline, not committed" (no reproducible
   test). Re-implementing `learn_write_bias`/`fast_write_bias_mismatch` in Python against the
   real second-flight trace's own written/measured columns, seeded from the take guard's own
   resolved bias: on the FIRST documented take ("smooth, no circling" — known-good), both axes'
   reconstructed margin exceeds 0.25 within ~0.3 s of unpinning (roll 0.356, pitch 0.254) — the
   pin holds the write while the stick is still catching up when it releases, past the guard's
   own "0.1 s actuator lag" assumption. Not a literal Lua run, and unreconciled, but it
   contradicts the committed claim on the same evidence it rests on. **Required:** run the real
   module against both traces' actual takes/unpins before trusting this bound.

2. **Take guard's `trustworthy` check is not a guaranteed per-axis property**
   (`flight_control.lua:2833-2901`, two-point path, `FAST_BIAS_AGREE_TOL = 0.03`). Replaying the
   known-bad take (0.80 pitch/0.48 roll): roll correctly gives up (0.478 disagreement, 6x past
   tolerance). Pitch independently resolves via the early two-point path at 0.112 s to `b =
   -0.439` and is wrongly marked `trustworthy` (true value ~0.80) — two early samples on a
   rate-limited ramp agreed spuriously. Only caught because roll's give-up fires first; nothing
   guarantees a future bad take fails on at least one axis. **Required:** harden the two-point
   path (a plausibility check, not just internal agreement) or document the residual risk.

## Noteworthy, not blocking

- 0.15 pitch-step (level), run through the real harness: flies through the mismatch guard, nose
  reaches 30.18° at t=8.69 s, caught by the existing `handback_nose` guard, bounded. Plausible in
  real DCS, not a test artefact. Record as a known residual gap in plan.md.
- No committed test covers a rate-limited stick landing on a plausible real trim (only an
  implausible one).

## Verification performed

- Grepped Lua sources/`ONE_LAW_KEYS` for `cyc_*/band_*/still_*/settle_*`/`cyclic_hold`/
  `cyclic_goal` — none remain, move-and-hold removal is clean. No trim-press mechanism in
  production code (matches "Petrovich never presses trim").
- **Mi-24P regression, by running:** executed the real law at `b90c1d883` and HEAD through a 20 s
  scripted scenario via the existing harness: 400/400 trace lines byte-identical (md5 match).
  Config diffs confirm only Mi-8MT `_BY_TYPE` entries changed.
- **Full checks:** aircraft-layer 2580 passed/12 xfailed/6 skipped/0 failed; body-layer 5261
  passed/4 xfailed/0 failed; `ruff`/`mypy` clean both; Lua syntax OK on all 9 changed files.
  `test_mission_start_receiver.py`'s flake reproduced directly (fails amid its file, passes alone
  3/3), confirmed unrelated.
- New guard tests are behavioural (mode/reason/attitude/time), not tautological.

## Not verified

Exhaustive mismatch-guard scan across every active stretch of both traces (one mission worked
through); the real trim-reset snap; finding 1 via literal Lua execution rather than Python
reconstruction.

## Next action

Resolve findings 1-2 (run the real module against both traces; decide/fix the take-guard gap)
before closing stage 3's second review.
