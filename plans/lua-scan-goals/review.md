# Lua scan goals review

Reviewer independently verified `8a291b81e2f57baa31feb0677f31a6e337c906ac` against `ff27230a9`. **APPROVED** for performance and security review.

- **U1.** Shipped speech and confirmation use the exact numeric bearing. Attention, unaided gaze and the generated optic sweeps retain the correct center through turns and north crossing. The previous off-sector 9K113 finding is resolved. A fresh reproduction through the shipped 320° rule and optic policy cancelled a prior automatic look at 000° without recording an attempt and resumed the raster. The sight then tracked a contact at 325° through a heading change without restarting its dwell. A deliberate point beyond the scan limits retained its own look. Explicit lock and guidance still take precedence in the dispatch.
- **U2.** The five superseded directional bindings and their Python dispatch wrappers are gone. The calibrated HUD box, shared point scans and existing point look remain reachable.
- Independently passed 383 focused body-layer tests, all 14 shipped Lua files, a byte comparison of shipped speech registrations, the command map, acceptance ledger and diff check. Verification used offline fixtures and the production optic decision path.

Next action is performance and security review.
