# Wingman command and communication boundaries

Architect reviewed `daeafae673b5962a750185c0128ccc133adb9434`. **READY FOR IMPLEMENTATION.**
Petrobrain is a single-player DCS World flight-simulation video game add-on. No real hardware is controlled.

## Goal and acceptance

Apply E5–E7 in [command-alignment.md](command-alignment.md) alongside the [mark and cockpit plan](plan.md). An actor who misses a call retains its prior knowledge, directives, and autonomous behavior. A registered wingman can send to peers while the player is tuned elsewhere. Player speech remains input only.

## Design

1. **One admission boundary.** The player speech path already enqueues through `RadioWorker`. Route the debug endpoint's existing validated `WingmanCommand` shapes through the worker as player transmissions using a separate closed typed payload. Acknowledge queue admission, without reporting guessed recipients or execution. Refuse when radio is unavailable. Revalidate at receive, intersect intended address with heard recipients, then call the same manager. Debug contact identifiers remain recipient-local. Retain the normal rule-token/slots path for spoken commands and use it for an explicit checked Lua radio command action. Restrict its tokens to loaded wingman rules. Petrovich and wingbrain Lua origins come from trusted dispatch context, including delayed handlers. Never accept a sender choice from Lua or typed command data. Use the existing bounded worker queue with mission/epoch and current member identity checks.
2. **Preserve provenance on reception.** Radio resolves a peer sender against its host's live registration and transmits using that unit's own tuning. Carry the service-resolved sender ID and owner in received rows. At the body-layer boundary reject missing/invalid sender metadata, self-reception, and commands originating from a peer outside this flight/host. The body-owned radio socket remains the trust boundary. Keep player and Petrovich distinct. Admit only known typed command variants and existing typed reports. Treat status, free-text speech, reply and recall rows as non-executable. Keep mark and contact semantics, including recipient-local belief and Petrovich-only provenance binding for Petrovich-authored object references. No new report behavior is needed.
3. **Constrain actions.** Pass explicit radio recipient scope to every received rule, formation effect and continuation. Outside reception, only a valid wingman-role trigger may mutate its own wingman through direct Lua actions. Reject a different explicit wingman, broadcast, or flight-wide action in this scope. Petrovich and lost-wingman handlers use the checked send API for external commands. Reads keep their existing contracts. Delayed actions keep the original authority and current mission/member guards. Refuse native whole-flight Cover Me unless its actual affected flight is contained in the addressed audience. Keep Four's heard-order rule for Three, with Four hearing the radio transmission independently of Three being the addressee.
4. **Preserve prior orders.** Replace the paired goal release based on a partner's hidden goal change. Keep the still-current portion of an accepted element lease when the other member supersedes its own part, including Four's established follow goal and its formation-refresh guard. Clear an individual lease when its own accepted goal is replaced. Allow existing local lifecycle handling for actual leader disappearance, without using the new order as evidence. Broad orders heard by both can replace both as today.
5. **Decouple continuations from monitoring.** Distinguish an accepted transmission from a failed send and optional player playback. On accepted sends with no queued audio, complete the readback and run guarded continuations at radio acceptance. With queued audio, preserve audible order by waiting for its terminal event or the existing bounded timeout, then run continuations regardless of local audio outcome. Never continue from failed radio sends. Contact reports admit knowledge on reception and schedule readback from received data, without the separate player playback prerequisite. Keep reply pacing, dedupe, and continuation freshness. Scope supersession to the affected recipient/order so a peer command or unrelated net cannot cancel an unheard member's pending effect.
6. **Keep exact snail input.** Pass checked finite coordinates to the snail conversion without rounding. Regression-test opposite sides of a cell edge within a metre. Leave unrelated coordinate conversions alone.

## Verification

Exercise real loopback routing for player/debug, Petrovich, and peer sends with split frequencies. Test the absence of effects, acknowledgments, knowledge and replay after later tuning. Cover peer sender identity, local-only trigger authority, formation and Cover Me admission, the split element lease in both directions, retune and pending-target continuations with heard/muted/failed audio, and failed radio submission. Run affected subproject checks and full suites, plus rule validation for API or Lua changes.

## Decisions Requiring User Input

- **U3 Answered.** User required all cross-actor commands and speech to flow over radio, with local reception and player playback independent. Existing motion and same-actor autonomous behavior keep their own authority.

Next action is implementation.
