# Definition of done

DoD · b11ca643803365d0d4b527cb274b4120101ebb9e · **PASSED for opt-in integration**

Reviewed code f1fd97a7200fd57cea15e184cd0a1fdb37236c1d matches the tested tree outside verdict files. Implementation and risk review approved that code after retry, separation, and lease-release fixes. No numbered user decisions require verification.

Independent format, lint, type, and targeted checks passed for aircraft-layer, body-layer and audio-adapter. Independent full suites passed:

| Subproject | Passed | Skipped | Expected failures |
|---|---:|---:|---:|
| Aircraft layer | 2,453 | 6 | 12 |
| Body layer | 5,237 | 0 | 4 |
| Audio adapter | 1,145 | 2 | 0 |

Lua 5.1 parsed the deployed hook source. Full tests executed embedded chunks under Lua 5.1. Generated tuning defaults, the 87-token command map, pronunciation tests, and Git whitespace checks passed.

- E1–E2. Radio and manager tests cover Three-only native dispatch, Four following Three, stable ownership through repeat orders and rejoin, and assembled Two and Three following One. The hook harness covers rotating slots, isolated release on lost geometry, expiry, retry, and successful replacement.
- E3. Category-appropriate shapes and all three spacing presets produce distinct slots. Exact slot geometry remains estimated.
- E4. Both comparison modes are selectable through startup tuning. The default retains paired WB-B9 steering. The runbook gives matched DCS comparison steps.

The software slice can merge. Mark WB-B11 in progress and retain the live comparison and permanent controller choice as open. Live simulator behavior was unavailable for this check.
