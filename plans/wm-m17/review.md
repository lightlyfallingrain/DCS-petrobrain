# WM-M17 independent re-review

- Role: Reviewer.
- Revision: `766a91a4` against main `90b74ecd`, isolated integration `c2d63486`.
- Verdict: Changes requested.

## Findings

1. **P1. Existing probe stores still reject case variants on both paths.** Gather resolves both spellings to the same probe database path and passes the mission's spelling to `open_probe_store` (`world-model/src/gather/runner.py:248`). The writer compares theatre metadata exactly (`world-model/src/probe_store/writer.py:82`), so an existing `Syria` probe database raises when gather opens it for `syria`, before terrain-file refresh. The reader repeats the exact comparison (`world-model/src/probe_store/schema.py:228`), so position queries silently fall back to base data for the same mismatch. Reproduced both errors with an existing SQLite probe store. Compare theatre identifiers case-insensitively on both paths while preserving the other identity checks. Test against a pre-existing store.
2. **P2. Multi-theatre API retains a separate SQLite connection for each case variant.** The accepted variants share one database path, but the cache looks up and stores the original request string (`world-model/src/api/server.py:340`, `:380`). Repeated spellings of the same installed terrain can exhaust the service's file descriptor budget. Use a normalized cache key after name validation.
3. **P3. Single-theatre API still rejects equivalent casing.** Its request guard compares the query name literally against the bound name (`world-model/src/api/server.py:172`), so an existing `--db ... --theatre Syria` deployment returns 400 for a request using `syria`. Apply the same comparison as multi-theatre mode.

## Resolved findings and verification

- Body-layer and the multi-theatre API accept case variants of the base region directly, removing the gather rename race. Case-insensitive projection lookup preserves the registered projection and lets startup skip fitting for a registered case variant.
- The integration merge was conflict-free and `git diff --check main HEAD` passed. Ran 73 dcs-coords tests, including projection case handling. The array tests and world-model probe test suite were blocked at collection by missing NumPy. Body-layer suites and live DCS acceptance were not run here. The available workspace disk space limited dependency installation.
- Resolve the probe identity and API issues and re-review against main. Different folder and mission spellings remain the earlier documented limit.
