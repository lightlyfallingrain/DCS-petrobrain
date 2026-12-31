# Implementation

Implementer worked from `edfc1e20c56968c5cf44bb967143f4058840eed6`. **READY FOR REVIEW**.

- **U1.** Lua supplies the exact 30° world limits for numeric scans and speaks the three-digit bearing. Confirmation names the same bearing. The checked runtime projects the task from the live aircraft pose, keeps the eye centered on the bearing, and refreshes the binocular and 9K113 search geometry through turns within their physical limits.
- **U2.** Shipped directional scans now use `scan.azimuth`, `scan.box` and the calibrated HUD bounds query. The five superseded directional bindings and their Python dispatch wrappers are gone. Target boresight uses the same box execution, and the mark and waypoint rules use the shared point scan. The remaining December 30–31 migrations follow in the separate cleanup batch.
- The API guide, BL-17 and the command map describe the scan goals. The generated speech fixture matched its checked-in bytes.

Body-layer `subproject-checks.sh --verify` passed with 4,935 tests passed, one skipped and four expected failures. The 169 targeted scan, gaze, bearing and boresight cases passed, including 320° through heading changes, the 005° north crossing, active binocular timing, readbacks, invalid goals and the HUD raster. All 14 shipped Lua files passed. The command-map, acceptance ledger and diff checks passed. Verification was offline.

Next action is independent review.

## Sight eligibility correction

Based on review of `e3028342645bd3cb077271163b7a8512b6a41d13`. **READY FOR RE-REVIEW**.

- **U1.** Automatic 9K113 close-up looks use the active world or aircraft window, or both axes of a HUD scan box. A subject outside the window yields to the reachable raster without consuming an attempt. A subject still inside keeps its dwell and the sight uses its live body angles. The deliberate point and lock branches retain priority. The regression exercises the shipped 320° scan with a known contact at world 000°, another at 325°, and the aircraft turning.
- **U2.** The sight uses the existing checked scan goals and resolved windows.

Body-layer affected verification passed with 3,741 tests passed, one skipped and four expected failures. The 122 focused cases, 14 shipped Lua dry-runs, command map and diff checks passed.

Next action is independent re-review.
