# Lua scan goals risk review

Performance and Security reviewed `e683a36b0dba7a1f00bf7d1fc2d486bb34ffd078` against `de14131c5553f66f11624c6e43119c6660783566`. **APPROVED** for DoD.

- **U1 finding resolved.** The active scan predicate now filters automatic binocular and 9K113 uncertainty steps using the live aircraft pose. In an independent reproduction, a 334° contact with 15° uncertainty stayed inside the 305°–335° scan through heading, pitch and bank changes. A second run tracked a 351° contact in a 350°–020° scan through north. The deliberate point, lock and guidance branches retain priority.
- **Performance approved.** Filtering operates over the fixed-field uncertainty raster, retains dwell time and uses poll-local predicates. A representative filtered narrow-sight contact raster averaged 6.88 μs across 10,000 offline runs. Earlier maximum-sized HUD raster checks yielded 50, 16 and 56 steps for binocular, wide and narrow optics. No new blocking operations or persistent aim-filter state.
- **Defensive security approved.** Checked Lua actions bound finite angular inputs, optional window pairs and callout length. World projection uses ownship pose and believed contact positions. The startup integration retains the upstream aircraft and Wingbrain code and adds no scan-related listener, dependency or host execution capability.
- **Verification.** 192 focused scan, sight and startup tests passed. The acceptance ledger and diff checks passed. The reproduction and measurements used offline fixtures. Live DCS timing remains unverified.

Next action is independent DoD verification.
