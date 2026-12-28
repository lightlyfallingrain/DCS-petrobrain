# WB-B5 implementation

Implementer verdict **READY FOR REVIEW** at `509c850b5f53316549d52b25225de339db6666b7`.

- U1. The wingman radio recognizes “break left” and “break right” for the addressed recipients. Each wingbrain takes its own sampled heading and current MSL altitude to form a one-shot waypoint 90° to the requested side, 1,500 m away at defaults. Existing arrival logic rejoins and later commands can supersede the leg. The readback reports the request. Unusable telemetry leaves the current goal in place. When the pilot simulation clock is known, the manager rejects a break whose sample falls outside the existing world-object skew allowance in either direction.
- U2. The transmitted speed target is the larger of 200 km/h and sampled speed rounded to a whole km/h. The existing wire and DCS aircraft limits still apply.

Body-layer format, lint, types and targeted fast checks passed with 1,855 tests. Audio-adapter format, lint, types and targeted checks passed with 98 tests. The Lua dry run and production wording check passed. The generated defaults and shipped rules fixture are current. The production compiler and matcher resolved both calls with no wingman rule rejections, and the real Lua and manager path dispatched the resulting waypoints only to the intended recipients.

For the freshness fix, body-layer format, lint, types and 206 targeted fast tests passed, including both skew boundaries and refusing out-of-sync samples while retaining the current goal. The generated defaults remained current.

DCS controls the actual turn, bank and acceleration. Close-formation direction and live performance are unverified. Next, independently review the committed code and run the full suites in DoD.
