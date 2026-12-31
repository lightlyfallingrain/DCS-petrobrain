# Lua scan goals DoD

DoD independently verified `d6418406a3b8c98b900abd12fe1bcf1ffc8797b3` against main `de14131c5553f66f11624c6e43119c6660783566`. **PASSED** for integration.

- **U1.** Shipped Lua and the checked scan path keep 320° centered over 305°–335° and wrap the 005° sweep through north. Attention, eye and optic checks exercise turns and scan edges. Automatic sight looks release off-sector subjects, and 9K113 and binocular uncertainty aims remain in scope through heading, pitch and bank changes. Deliberate sight priorities are retained. The approved reviews resolve both runtime findings.
- **U2.** The five superseded directional bindings and their Python dispatch wrappers are gone. The calibrated HUD query, shared ground-point scan and distinct point look remain available. The approved follow-up batch covers the other recent API retirements. BL-17 and the Lua guide record the scan contract.
- **Command map finding resolved.** The spoken bearing card again states the 5° entry increments. Its description retains the exact 30° world-relative sweep. The corrected revision differs from the full-tested revision only in the command-map hint and review reports. The command-map, accepted-items ledger and diff checks passed again.
- **Independent checks.** At runtime revision `edd3dc4d2d89c1c40969fb61a70177b7a23d6c75`, the full body-layer suite passed with 5,441 passed, one skipped and four expected failures. Body-layer format, lint and types passed. Fourteen focused body tests, three focused adapter tests and all 14 shipped Lua dry-runs passed. The exported speech fixture matched byte for byte. The upstream aircraft and Wingbrain runtime files match main. Verification used offline fixtures.

Next action is to merge the verified scan feature into main.
