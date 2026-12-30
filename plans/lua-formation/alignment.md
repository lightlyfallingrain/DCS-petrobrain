# Lua formation controls

## Goal check

Goal Aligner reviewed `a74c6809b902910dbba224156af4b175b7b63f2e`. **ALIGNED** for design.

The rule author needs to arrange the player's AI wingmen, send one to follow another flight and recall it. The player should see the assigned aircraft respond in the simulator.

### Requested outcomes

- E1. Set and read the flight's selected formation.
- E2. Set and read each wingman's desired position relative to its own lead. A turn by that lead rotates the requested slot.
- E3. Set and read the lead by flight member or DCS mission unit ID. An aircraft outside the player's group can lead. Only addressed AI wingmen receive orders.
- E4. Rejoin returns an addressed wingman to formation.
- E5. Detach lets an addressed wingman leave formation and remain independent.

### Evidence and inferred defaults

- E1–E2. WB-B3 and WB-B11 define flight shapes, spacing and individual task precedence. Share the selection with radio orders. Report requested settings, distinguish unknown values, and document how selecting a preset restores its slots. Existing geometry uses signed forward and right metres. Vertical displacement would extend that convention.
- E2–E3. Mode 1 supplies custom guidance. The existing automatic four-ship layout is a default, not a reason to exclude a two-ship from explicit assignments. Preserve native and paired behavior for ordinary orders. Clearly report unavailable custom guidance wherever unsupported. Never claim that DCS confirmed a slot from an accepted request.
- E3. Return both identifiers when known. Distinguish an outside lead from an in-flight slot even if numbers coincide. Reject self-follow and known cycles. A missing lead must release stale steering. Keep mission identities and geometry out of crew belief. Clear assignments across mission changes.
- E4–E5. The rules API already offers `wingman.rejoin` with recipient scoping and attack cancellation. Resume the assigned lead and offset. Infer detach as leaving formation on current course, speed and altitude when free, preserving an ongoing independent task. Avoid automatic recapture on the next tick. WB-B9 paired radio steering has separate recipient semantics. Avoid player-distance separation calls for deliberate departures.

No blocking question. WB-B12 owns visual acquisition and rendezvous procedures. Next action is architecture with offline examples covering both identifiers, detach and rejoin against the configured lead.
