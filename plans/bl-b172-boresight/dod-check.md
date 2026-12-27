# BL-B172 DoD

PASSED at `1148624a94c342c85d5459b08d0cf9dc24900dfc` against `experiment/codex` at `de5234c0`. Clean tree. Review and risk findings resolved, including the sweep type annotation.

Both subproject verification scripts passed formatting, lint, types and fast tests. Full suites including slow tests passed.

| Suite | Passed | Skipped | Expected failures |
|---|---:|---:|---:|
| Audio adapter | 974 | 2 | 0 |
| Body layer | 4659 | 0 | 4 |

- U1–U2. Body-frame geometry and sweep tests cover HUD boundaries, pitch, bank and gimbal limits. The sight retains its existing readiness gate.
- U3, U5, U7. Believed positions filter before ranking. Polling handles moving-field selection, group questions, cancellation and single expiry at the tunable 15-second window.
- U4, U6. Engagement requires a known contact or refuses immediately. Four positive transcripts preserved slots. Eleven malformed transcripts returned no action, repair or model candidates.

Accepted-items ledger, generated defaults, command map and diff checks passed. BL-B172 is marked done in the roadmap and X-T32. No blockers. Live DCS, speech recognition and timing remain unmeasured.
