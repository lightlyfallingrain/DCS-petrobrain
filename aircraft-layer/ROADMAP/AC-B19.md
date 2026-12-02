# AC-B19 — Flight-control command channel jams at `fc_last_cmd_seq` = 2^31-1 for the DCS session — REJECTED

- [x] **Flight-control command channel jams at `fc_last_cmd_seq` = 2^31-1 for the DCS session.** #status/done Filed 2026-11-18 at the BL-16 mode 1 M1+M2 merge. Security residual from `plans/flight-control/security-m1-m2.md` Finding A after the restart-reconciliation fix: a message carrying the maximum seq still walks body-layer's `wire_seq` to the ceiling, after which every command fails (now a logged `AircraftLayerError`, not silent). Single-user LAN, low probability; the physical park gesture stays an independent escape. Fix would bound how far one message may advance the counter.

## Cleanup 2026-12-02

**Rejected.** The premise is gone: BL-16 Stage 3 (`1a95043f`) retired `fc_last_cmd_seq` and body-layer's seq reconciliation; the replacement `fd_last_seq` resets on every body-layer start and checks the epoch first (`flight_desired.lua`). What remains, a LAN peer sending a crafted seq, is outside the threat model by the user's 2026-11-28 rule (`.claude/agents/security.md`: *"some computer on LAN sending an action command to Petrobrain is non-issue"*).

Roadmap/backlog cleanup the user queued 2026-11-29 (*"Done already, mark done"*; *"if it's clear it's no longer valid, mark rejected"*), checked against the code and git history on `main` at `7ae268ba`.
