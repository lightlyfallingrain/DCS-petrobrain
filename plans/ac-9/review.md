# AC-9 Mi-8 implementation review

**Reviewer · NEEDS REVISION · adf13fdc110f8688e2a0fc5e5959060cd6649f4e**

## Required finding

- **Plan metadata.** [The plan](plan.md) records accepted scope and radio decisions without the U-IDs required by [the plans convention](../README.md). [The implementation handoff](implementation.md) describes those decisions without ID coverage. `accepted-items-ledger.sh plans/ac-9` exits 2 because the decision section has no IDs. Assign IDs to the applicable owner decisions and map their implementation or deferral in the handoff before DoD.

## Implementation and evidence

- No blocking code findings. The typed Mi-8 trigger feeds the same PTT consumers, and the aircraft collector shares Mi-8 intercom availability across capture and playback. The radio worker reads the software route asynchronously and registers the flight without presets. The collector resets PTT and SPU-8 at session boundaries, and a late frequency read cannot seed a different mission receipt. Mi-24P retains its measured intercom and radio paths. Gazelle remains open.
- Independently passed format, lint, types, collection and focused tests for aircraft-layer (116) and body-layer (103). Also passed DCS PTT tests (9), radio service tests (10), Lua 5.1 syntax and diff whitespace checks. Right-seat behavior and end-to-end live sound remain unverified in DCS.
- The body console still consults measured SPU-8 for its existing deferred announcements, such as the briefing-ready notice. This is separate from direct crew exchanges and remains outside this batch.
- Current `main` advanced to `0642e5c7d70ffdb19efbba6d4c192f623137bfd0` with unrelated Git-gate changes. The implementation and review use their common baseline `ee0100b8c0986cb8e186ba23cf66da310935cee6`.

Next action is to correct the handoff metadata and independently verify that correction.
