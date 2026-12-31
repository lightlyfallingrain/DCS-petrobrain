# Lua scan goals DoD

DoD independently verified `edd3dc4d2d89c1c40969fb61a70177b7a23d6c75` against main `de14131c5553f66f11624c6e43119c6660783566`. **FAILED** pending correction of the spoken bearing entry hint.

- **Required finding.** The command map removes the 5° increment from the numeric scan bearing card. The existing speech parser still requires multiples of 5°, and the adapter regression rejects “scan bearing 123”. Restore the increment in the spoken command card and retain the description of the 30° sweep centered on the requested bearing.
- **U1.** Shipped Lua and the checked scan path keep 320° centered over 305°–335° and wrap the 005° sweep through north. Attention, eye and optic checks exercise turns and scan edges. Automatic sight looks release off-sector subjects, and 9K113 and binocular uncertainty aims remain in scope through heading, pitch and bank changes. Deliberate sight priorities are retained. The implementation and approved reviews resolve both runtime findings.
- **U2.** The five superseded directional bindings and their Python dispatch wrappers are gone. The calibrated HUD query, shared ground-point scan and distinct point look remain available. The approved follow-up batch covers the other recent API retirements. BL-17 and the Lua guide record the scan contract.
- **Independent checks.** The full body-layer suite passed with 5,441 passed, one skipped and four expected failures. Body-layer format, lint and types passed. Fourteen focused body tests and three focused adapter tests passed. All 14 shipped Lua rules passed, the exported speech fixture matched byte for byte, and the command-map stamp, accepted-items ledger and diff checks passed. The upstream aircraft and Wingbrain runtime files match main. Verification used offline fixtures.

Next action is implementation and independent re-review of the command-map correction, followed by DoD confirmation on the corrected revision.
