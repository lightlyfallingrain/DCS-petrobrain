# WB-B14 definition of done

DoD · `7b5dca7a` · **PASSED**

- E1–E2. The wingman's independent scan starts unaided, interleaves blind binocular sweeps and uses noisy prior observations to direct closer looks. The active optic sets range tiers, field of view and uncertainty. Offline fixtures verify discovery beyond unaided reach, estimated cueing, and sight reach within its cone.
- E3–E4. The mission poll uses existing WB-11 sightlines and mission-matched attitude. Mi-24-only sight acquisition and deferred results use current stability and body-frame regard. Fixtures verify both inclusive bank edges, current-attitude gimbal boundaries, missing or stale input, blocked sightlines, and gentle and abrupt turns including duplicate timestamps. The stability finding is resolved in `88ae7ed6`. The reviewer and performance and security approved this code. There were no numbered user decisions or agreed deferrals.
- Independent body-layer verification at `7b5dca7a` against `main` at `9f2feb8a` passed Ruff format and lint, strict source mypy, generated defaults and `git diff --check`. The full suite, including slow tests, returned 5,263 passes and 4 expected failures. Live DCS behaviour remains unverified.
- The tested checkout was clean. Integrate the verified feature and then close WB-B14 in its roadmap entry and index. No milestone change is needed.
