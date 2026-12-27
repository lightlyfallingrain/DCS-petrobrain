# RA-2 — Reply scheduler implementation

- Implementer worked from `396c28d5686de5ad04e711c943ee21a054ae615c`. **READY for integration.** The poll-driven scheduler separates accepted recipients from current readiness, retains one bounded pending line, and discards older unsent replies on supersession or cancel.
- **U1 / E2.** Deterministic fixtures cover numeric order, completion-relative gaps, skipped members, and a busy 2 saying only their number after 3 reads back and 4 confirms. They also cover the first actual reply occurring in the tail. **E3.** A check-in emits number-only reply intents. **U2 / E4.** Channel changes belong to the transport integration batch.
- Eight focused pytest cases passed. Ruff formatting and lint, strict mypy on the module, and the diff whitespace check passed. The sparse checkout contains the scheduler and focused tests. Full body-layer and loopback checks belong to the integrated revision.
- Next action is to wire crew-poll timing, current member identity and speech readiness, tuned recipient snapshots, playback completion and delivery outcomes. Keep bounded timing values in generated body-layer tuning.
