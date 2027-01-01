# Lua unit visibility and detection

Role — Architect
Revision — 9a30f8477204de3ddc0bf199829da445541083fa
Verdict — Ready for design alignment

Petrobrain is a single-player DCS World flight-simulation video game add-on. No real hardware is controlled.

## Outcome

Implement E1–E3 in [alignment.md](alignment.md). Expose `can_see_unit(unitDcsId)` and `is_detected(unitDcsId)` as boolean Lua globals. `is_deteceted` calls the same detection reader. Use positive integral DCS mission IDs below 2⁵³. Missing, invalid, stale or ambiguous evidence yields false. Flight inputs, contact memory and BL-B185 warning logic stay outside this feature.

## Design

1. **Resolve identity in the poll.** Add a bounded optional name-to-ID companion to the existing mission-telemetry Hook and unit-velocity receiver/schema. Gather guarded `getID()` values during the live-object enumeration, using existing hex name encoding and the companion framing. Omit it before dropping existing fields on UDP size pressure. Retain the old payload and accept older Hooks. Join by unique unit name with current export candidates, rejecting duplicate names/IDs across the inputs, ambiguous export keys, excessive clock skew and samples received before current mission start. Reuse the current velocity feed and identity join shape. Keep raw identities in perception/runtime. Only boolean answers cross to Lua.
2. **Petrovich view.** Use the current station mask and body-relative target direction, and the same fresh DCS building/terrain LOS joined in `NakedEyePerceptionSource`. Consider candidates before gaze, optic, size and acquisition gates. Coverage follows the live LOS feed's queried wedge and budget. Current detection is this poll's visible IDs intersected with the selected acquisition mode's acquired set after its cap runs. Continued visibility survives emission deduplication. Clear on suppressed/missing perception, ground scan suspension and mission reset.
3. **Wingman view.** Compute mask admission from the current actor pose and per-aircraft mask; require current attitude. Consume fresh independent observer/target rays from `WingmanSightlines`, reusing already available independent answers. A player-shared answer does not establish this observer's LOS. After existing visual and formation work, opportunistically warm unknown in-mask targets with the remaining per-actor slots in the existing bounded batch. Rotate candidates so a saturated scene does not continually favor the first targets. Use isolated warm cache keys so these answers cannot change ordinary perception. Test budget and ordinary-ray priority. Pending, expired and uncovered targets return false. Detection comes from successful current visual draws, including resolved deferred draws, retaining them between scan passes until the next complete scan or loss of current actor/target data. Neither geometry warming nor contact retention creates a detection.
4. **Ordinary rays take priority across polls.** Resolve any matching reply first. Allocate the usual ordinary budget while only warm work is outstanding. Keep that batch if no ordinary ray queues. If ordinary work queues, a successful send supersedes the warm-only batch with a fresh request ID, using at most the existing per-batch and per-actor caps. The Hook already replaces its pending request. Never supersede valid outstanding ordinary work or replace a warm-only batch with more warm-only work. Ignore late replies with superseded IDs. Warm-only replies leave ordinary ray and fog state untouched. In a mixed reply, only normal work contributes to existing fog update rules.
5. **Publish and bind.** Publish immutable actor snapshots from the poll with mission/receipt, sample time and actor identity. Keep lookup bounded and perform no network, LOS scheduling or perception mutation in the Lua bridge. Reuse the thread-local wingman rule scope and active-actor checks, rejecting lost, replaced and out-of-scope actors without falling through to Petrovich. Use Petrovich for ordinary crew scope, including solo flight. Clear on feed and actor invalidation.

## Verification

Exercise real Lua dispatch for both observers and both spellings. Cover same-unit disagreement, mask and LOS failures independently, clear undetected units including an independently warmed wingman ray, acquisition caps, detection loss with surviving contact memory, and repeated read purity. Delay a warm-only reply across the next actor's due poll, verify ordinary rays take priority within budget, and ignore the late reply without touching ordinary or fog state. Cover stale receipts/clocks, ambiguous identities and unrelated export-ID collision, missing feeds, ground suspension, wingman retirement/replacement and mission reset. Exercise the Hook/collector wire path with fixtures, older payloads and UDP budget fallback. Run both subproject checks and full suites, the Lua rule checker and Lua 5.1 syntax for the Hook and embedded chunk.

## Decisions Requiring User Input

- **U1.** Which observer should the queries use?
- **U2.** When should detection return true?

**Answered.** U1 uses the current scoped actor. U2 reports current visual detection.

Next action — Align the amended LOS priority rules, then implement.
