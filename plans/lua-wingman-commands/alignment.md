# Lua wingman commands

## Goal check

Goal Aligner reviewed `aa62bfa852e3fe15bce92fe3668231cfd210b3a1`. **ALIGNED** for design.

The player should hear credible radio procedure and see only wingmen who heard an order act on it. Rule authors should be able to change aircraft defaults and slot selection in Lua using separate queries and actions.

### Accepted expectations

[Flight feedback and U1–U4](../../docs/acceptance/2026-12-31-sortie-feedback.md) establish these outcomes.

- **E1.** “Two, set radio channel three” elicits “Two, channel three” and selects R-863 on a Mi-24. Naming a radio adds “on” and its name to the readback and selects that radio's preset.
- **E2.** On a Flight call the first responder gives the full readback and later responders give their numbers. Each finishes its own reply on the old frequency before Lua looks up its channel and sets the frequency. Missing data or no applicable default produces “petrobrain error - no radio channel data” and leaves tuning alone.
- **E3.** In Mode 1, require an explicit Flight address. Each receiver uses Lua to select its own row from the requested formation table and scale it for spacing. Two and Three follow One. Four follows Three.
- **E4.** If Three is tuned elsewhere, Two and Four can still take their new slots. Three retains its assignment. Four's movement remains relative to Three even when Three missed the order.

### Evidence and inferred boundaries

- **E1–E2.** The current handler requires a radio. RA-2 establishes reply order. The reply scheduler distinguishes transmission from playback completion. Exercise unsuccessful, interrupted and stale replies to ensure they cannot retune. Infer the error follows lookup on the original frequency, with no automatic destination check-in.
- **E3–E4.** The existing shared request rejects partial reception and accepts unaddressed calls. Exercise both cases and verify missed orders stay missed through later guidance updates. WB-B11 and formation help distinguish native Mode 2. Preserve its existing command path, independent tasks, detach and rejoin behavior outside the requested change.

Direct frequency commands are deferred. No unresolved user decision. Next action is architecture and a check against E1–E4.

## Plan check

Goal Aligner reviewed [the design](plan.md) at `2307416833948f75ced69241e35675209684cd73`. **ALIGNED** for implementation.

- **E1–E2, U1–U2.** The reply sequence retains one full readback. Each successful playback enables Lua lookup and tuning for that sender. Missing data elicits the agreed error on the original frequency. Interrupted or superseded replies cannot trigger a switch.
- **E3–E4, U3–U4.** Mode 1 applies scaled slots only to receivers of an explicit Flight call. Four tracks Three even if Three misses the call. Per-member assignments prevent later polls from spreading the order to absent receivers.

No consequential mismatch. Next action is implementation and offline verification of these scenarios.
