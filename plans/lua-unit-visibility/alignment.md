# Lua unit visibility and detection

## Goal check

Role — Goal Aligner  
Revision — 03774432d045c3a737a0af5ab4d5ee55b7608fe3  
Verdict — ALIGNED

Petrobrain simulates crew interaction in the single-player DCS World flight-simulation video game. No real hardware is controlled. Rules need to distinguish a possible view from a unit the simulated observer actually notices.

### Accepted expectations

- E1 (U1). Both queries use Petrovich in crew rules and the current scoped wingman in wingman rules. Two observers may disagree about the same unit.
- E2. `can_see_unit(unitDcsId)` requires the observer's cockpit mask to admit the direction and DCS line of sight to be clear. Verify each obstruction independently and a clear view of an undetected unit. Attention and acquisition affect detection.
- E3 (U2). Detection returns a boolean for current visual detection. Verify a recent sighting followed by loss of detection while contact memory persists. Reading either answer must preserve the observer's perception.

### Evidence and inferred defaults

- E1–E3. The Lua API's flight readers and firing records supply mission unit IDs. Use `Unit:getID()` consistently. Exercise differing mission and export IDs and an unrelated numeric collision (`aircraft-layer/src/schema/world_objects.py`).
- E1–E3. Return false for missing, ambiguous or stale evidence, retired observers and mission resets. Document available LOS coverage. A wingman's visual draw depends on attention and chance (`perception/wingman_source.py`). Gating geometry on a successful draw would defeat E2. Petrovich's acquisition cap and repeated-observation suppression in `perception/naked_eye_source.py` make a newly emitted observation an unreliable proxy for E3.
- E3. Preserve the requested `is_deteceted` spelling and support the clarified question's `is_detected` spelling as the same query. The user confirmed the meaning of detection, leaving spelling preference implicit.

No outstanding user decision. BL-B185's warnings and responses remain separate. Next action — Architect should specify current evidence at each observer's cadence, LOS coverage independent of detection, and mission ID resolution, then return for plan alignment.

## Plan check

Role — Goal Aligner  
Revision — 5cccea623a9bc7ba13e55d5a61ab297433112a11  
Verdict — ALIGNED

- E1–E2. The scoped observer, mission ID join and bounded DCS coverage fit the goal. Document false for unavailable coverage, including outside Petrovich's sampled wedge and pending wingman rays. Test a clear view before any acquisition for each actor.
- E3. Successful draws through the latest complete scan, including deferred releases between scans, fit the simulated cadence. Verify replacement on a missed scan and immediate invalidation on loss of current data or identity. Detection can outlive an individual notification.
- E3. Plan item 4 preserves the next actor's ordinary ray budget while a warm-only reply is outstanding. A successful ordinary send supersedes that batch. The design protects valid ordinary requests and isolates late replies and warm-only fog data. The delayed-reply case in verification exercises this priority across polls.

Next action — Implement the aligned design and verify that the next actor's ordinary rays proceed within budget despite a delayed warm-only reply.
