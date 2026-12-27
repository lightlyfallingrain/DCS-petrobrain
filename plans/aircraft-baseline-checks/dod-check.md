# Aircraft baseline fixes definition of done

Role: DoD
Assessed revision: `48bc975a4f536cf6fbf46cc2046db45c9207e203`
Verdict: **PASSED.**

- The Linux collector wakes blocked TCP accept before closing. Repeated real loopback shutdown
  passes, and the accept-error regression still checks unexpected-error recovery.
- Four platform-sensitive flight checks now compare complete historical samples with a measured
  roundoff allowance. Exact structure, trace parity and deliberate-change checks pass. All six
  fixtures match the replayed historical source streams. Production flight Lua is outside the diff.
- Review and performance/security approvals cover the final aircraft code at `89617aad`. No
  aircraft code or test changes followed that revision. Both WB-8 branches retain their paused tips.

## Checks

- Independently ran the five former failures and the frame-law counterfactual. All six passed.
  Verified fixture tokens, clean worktree, and `git diff --check` from the integration baseline.
- Full aircraft suite completed with 2,306 passed, 6 skipped and 12 expected failures. Fast
  verification completed with 1,224 passed and 12 expected failures, plus format, lint and types.
  Focused LuaJIT checks also passed.
- Non-Linux listener teardown and live DCS were outside this verification. No roadmap milestone
  changes with this baseline maintenance fix.
