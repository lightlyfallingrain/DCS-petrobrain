# WB-10 implementation

- Role: Implementer. Calibration input revision: `6f347433e95163b5653758c817a7721cbfd879ee`.
- Verdict: mechanism and calibration ready for independent review. Offline acceptance criteria met.
- **U1 / E1–E2**: Mission-local source and belief per wingman. Shared world candidates decode once per compatible simulator sample. Local target lookup uses the player's frame with a separate enrichment cache and no inherited IFF. Each recipient answers independently. A failed selection leaves the prior one and queues no engagement from that request. Queued work cannot cross into a replacement wingbrain, and stale engagement binding reports target lost.
- **U2 / E3**: Off-axis detection rate declines with effective distance, preserving the forward rate and allowing closer peripheral sightings. The range is halved at 60° off-axis. The authorized limited sortie context is in investigator.md.

| 32 trials per type and angle | Reference median range / time | Wingman median range / time |
|---|---:|---:|
| Forward | 2,000 m / 40 s | 1,950 m / 40.5 s |
| 30° off-axis | 1,550 m / 44.5 s | 1,500 m / 45 s |

T-72B and BTR-80 had identical summaries. No misses or first-sample detections. The 96-trial extension also had zero misses and differences within tolerance. The wingman retains less phase-dependent spread off-axis (32-trial P10–P90 range 1,210–1,700 m vs 1,000–2,300 m). Results apply to controlled unaided, unobstructed passes with a 100 m/s closing speed and one-second samples.

| Candidates / observers | Process CPU ms per sample, wingman / reference | Reference CPU |
|---|---:|---:|
| 12 / 1 | 0.071 / 0.890 | 7.9% |
| 12 / 3 | 0.150 / 2.685 | 5.6% |
| 72 / 1 | 0.375 / 9.847 | 3.8% |
| 72 / 3 | 0.742 / 29.511 | 2.5% |

- Checks: The mechanism passed 313 focused tests and a full body-layer run (5,098 passed, four xfailed). The calibrated source passed 140 wingbrain tests. Ruff, mypy, generated defaults and Lua validation with adapter wording passed. Canonical fast selection on the mechanism exposed a baseline fixture that discarded tuning declarations loaded during test collection. The separate test-only fix restores the original state. The ordered reproducer now passes all 29 tests.
- Review fix at input `53783474e99b0c64cf3fea8620ef4d17e77dbdee`: Rule targeting projects earlier queued selections for the same wingbrain from the FIFO. The published status still shows applied selections. Engagement rechecks the exact contact and wingbrain instance when the queue drains. Both separate-call reproductions failed before the fix and now pass, alongside combined-command and mission-restart guards. Focused replay: 268 passed. Ruff, mypy, regenerated-defaults check and Lua validation passed.
- Next: repeat independent review and DoD checks at the FIFO-corrected revision.
