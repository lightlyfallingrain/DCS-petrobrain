# Implementation

Implementer worked from `edfc1e20c56968c5cf44bb967143f4058840eed6`. **READY FOR REVIEW**.

- **U1.** Lua supplies the exact 30° world limits for numeric scans and speaks the three-digit bearing. Confirmation names the same bearing. The checked runtime projects the task from the live aircraft pose, keeps the eye centered on the bearing, and refreshes the binocular and 9K113 search geometry through turns within their physical limits.
- **U2.** Shipped directional scans now use `scan.azimuth`, `scan.box` and the calibrated HUD bounds query. The five superseded directional bindings and their Python dispatch wrappers are gone. Target boresight uses the same box execution, and the mark and waypoint rules use the shared point scan. The remaining December 30–31 migrations follow in the separate cleanup batch.
- The API guide, BL-17 and the command map describe the scan goals. The generated speech fixture matched its checked-in bytes.

Body-layer `subproject-checks.sh --verify` passed with 4,935 tests passed, one skipped and four expected failures. The 169 targeted scan, gaze, bearing and boresight cases passed, including 320° through heading changes, the 005° north crossing, active binocular timing, readbacks, invalid goals and the HUD raster. All 14 shipped Lua files passed. The command-map, acceptance ledger and diff checks passed. Verification was offline.

Next action is independent review.
