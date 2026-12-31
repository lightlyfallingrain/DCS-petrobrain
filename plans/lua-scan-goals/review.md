# Lua scan goals review

Reviewer independently verified `6dc6214d77f8f74bd40c54780eff775dc2d398a4` against `de14131c5553f66f11624c6e43119c6660783566`. **APPROVED** for performance and security re-review.

- **U1.** Shipped speech and confirmation use the exact numeric bearing. Attention, eye and optic sweeps retain the requested center through heading changes and north crossing. Automatic 9K113 looks release off-sector subjects without recording an attempt and resume the reachable raster. The new near-edge regression exercises a 334° contact with 15° uncertainty through heading, pitch and bank changes. Both binocular and 9K113 aim centers remain within 305°–335°. Automatic aim uses live body angles and retains its dwell clock. The deliberate point, lock and guidance branches retain their existing priority.
- **U2.** The five superseded directional bindings and their Python dispatch wrappers are gone. The calibrated HUD box, shared point scans and existing point look remain reachable.
- The upstream merge keeps the startup-message changes in the crew loop and the scan changes in perception. The aircraft-layer files and Wingbrain manager match the upstream parent. Four startup-message tests, 385 focused body-layer tests, all 14 shipped Lua files, the command map, acceptance ledger and diff check passed. Verification was offline.

Next action is performance and security re-review on the integrated revision.
