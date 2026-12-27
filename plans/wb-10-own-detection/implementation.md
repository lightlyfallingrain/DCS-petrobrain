# WB-10 implementation

- Role: Implementer. Input revision: `1a4cae26515409c57628db483bb87c3ccd67faae`.
- Verdict: mechanism ready for independent review and comparative measurement.
- **U1 / E1–E2**: Mission-local observation source and belief per wingman. Shared world candidates decode once per compatible simulator sample. Local target lookup uses the player's frame with a separate enrichment cache and no inherited IFF. Each recipient answers independently. A failed selection leaves the prior one and queues no engagement from that request. Queued work cannot cross into a replacement wingbrain, and stale engagement binding reports target lost.
- **U2 / E3**: The user accepted controlled offline comparisons and the available sortie data. Detection constants remain provisional in this mechanism commit. Comparative measurement and any calibration are separate from implementation; no live check was agreed.
- Checks: 313 targeted perception, body-layer rules, wingbrain and radio tests passed. Ruff formatting and lint passed, mypy passed for 132 source files, generated defaults match, and Lua validation with adapter wording passed for 12 files. A separate DoD full run is still required.
- Next: independently review mechanism, measure range/time/misses and CPU, and validate the calibration cleanly.
