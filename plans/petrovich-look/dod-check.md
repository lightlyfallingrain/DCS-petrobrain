# Petrovich look query DoD

The independent DoD review **PASSED** for revision `80cd5cbb6cfd3e857052943fc0e3486ac2fd1284` under the Codex light workflow.

- The rule receives a fresh Lua table with body-relative azimuth, elevation and optic from one completed visual poll. It reads the same resolved scan plan and optic as the visual source, including fixed looks. Both sight magnifications map to `"9k113"`. The snapshot clears on mission reset, on the ground and during a switch pause.
- The combined performance and security review approved the bounded read. It reuses the locally computed scan state, adds a fixed-size snapshot per visual poll and passes only scalar values to Lua. The existing parameter wrapper validates arity and copies the mapping. The snapshot represents Petrovich's own simulated gaze.
- Independently ran the body-layer format, lint, type and collection checks with `subproject-checks.sh body-layer --verify` and the two affected test files. All 386 targeted tests passed. `git diff --check main...HEAD` passed. Verification used offline fixtures.
- The API reference documents the values and their availability. This additive query qualifies for light review. The deferred BL-B94 covers the broader catalogue.

Next action is integration into clean `main`.
