# WM-M17 independent code review

- Role: Reviewer.
- Revision: feature/wm-m17 at `85c67207f`, tested for integration with main at `207706409` in isolated merge `83f9a0ef`.
- Verdict: Changes requested.

## Findings

1. **P1. Refresh leaves stale DCS rows in stores created by the legacy build.** The current build writes DCS rows under `towns.lua` and `beacons.lua` (`world-model/src/build/pipeline.py:454`, `:479`). The refresh replaces rows only under its collector source IDs (`world-model/src/gather/towns.py:52`, `world-model/src/gather/airfields.py:198`). After an upgrade, deleted places and navaids remain queryable alongside refreshed rows. Handle the legacy DCS sources during refresh and verify that unrelated sources survive.
2. **P2. Mission-start refresh depends on ownship and probe settings.** `world-model/src/gather/runner.py:363` returns before checking the files when ownship is unavailable. At lines 369–375 it also skips towns when scenery is disabled and beacons when airfields are disabled. The roadmap requires both checks at mission start. Run them on the mission transition independently of live probing.
3. **P2. Store creation assumes the installed folder and mission theatre have identical names.** Startup writes the folder name as the region and projection identity (`world-model/src/gather/runner.py:191`, `world-model/src/gather/theatre_store.py:46`). Mission consumers use the event name literally. For names differing only in case, the lowercase database path resolves to the same file but both body-layer and the API reject the region identity (`body-layer/src/body.py:4574`, `world-model/src/api/server.py:364`). For names with different spelling, the mission-time collector lookup also uses the event name as the folder. The plan already identifies this risk. Resolve the identities consistently and cover both cases.
4. **P3. A newer file within the same second is treated as unchanged.** `aircraft-layer/src/collector/dcs_files.py:63` truncates the timestamp, and `aircraft-layer/src/api/server.py:1332` uses that value to return 304. A synthetic file rewritten at two distinct times 800 ms apart in the same second produced identical validators. Preserve filesystem timestamp precision in the conditional request.

## Verification and next action

- The isolated integration merge was conflict-free. `git diff --check main HEAD` passed. Reproduced the timestamp collision with a temporary file using the collector's own timestamp helper. Other findings are from tracing the code paths.
- Tests and live DCS acceptance remain unverified in this review. The supplied virtual environments point at unavailable macOS interpreters, and a temporary Linux dependency install exhausted disk space.
- Resolve the findings and re-review the updated feature against main before integration.
