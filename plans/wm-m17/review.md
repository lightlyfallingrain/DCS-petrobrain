# WM-M17 independent re-review

- Role: Reviewer.
- Revision: `8c5b1069` against main `6046cc9f`, isolated integration `56c5ec4c`.
- Verdict: Changes requested.

## Remaining findings

1. **P1. Case-only differences still make the first mission depend on poll order.** An installed unregistered terrain's store initially carries the folder spelling. Gather rewrites it only after seeing the mission event (`world-model/src/gather/runner.py:227`). Body-layer polls the same event independently and rejects the store if it wins the race (`body-layer/src/body.py:4574`). Its same-sequence guard skips the later polls (`:5692`), so the rename does not restore commands for that mission. The new test reads the region only after gather processes the event. Resolve equivalent identities consistently at read time or establish an explicit readiness contract, and exercise body-layer before gather handles the event.
2. **P2. A case alias of a registered theatre can still lose its known-good projection.** A pre-existing registered store such as `Syria` has no fitted projection row. With a mission named `syria`, gather renames the region first and then queries the projection registry using the exact event spelling (`world-model/src/gather/runner.py:227`, `world-model/src/store/theatre.py:61`). The case-sensitive registry misses and the store is refused. Cover the registered-store upgrade case as well as an unregistered fitted store.

The fix handles case differences in collector folder lookup. Different spellings remain an acknowledged limit. The implementation report cites matching folder and entry IDs for the terrains examined, so this review has no verified installed example of a different spelling.

## Resolved findings and verification

- Legacy source rows are removed during refresh, preserving legacy airfields and unrelated sources. Both terrain-file refresh calls now precede the ownship check and are independent of probe flags. Reviewed code and regression coverage.
- The ETag includes nanosecond mtime and size. The collector scenery suite passed all 45 tests, including the case-insensitive lookup and same-second update.
- Integration merged cleanly and `git diff --check main HEAD` passed. The world-model and body-layer suites and live DCS acceptance were not run here. The supplied environments target unavailable macOS interpreters, and the workspace lacks space for the full Linux dependency set.
- Fix the remaining identity issues and verify the actual mission-start path before integration.
