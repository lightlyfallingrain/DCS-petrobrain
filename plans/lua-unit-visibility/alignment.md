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
Revision — e599bdda44fa77bd7d6c794ff7f0fef28a62cd37  
Verdict — CONCERNS

- E1–E2. The scoped observer, mission ID join and bounded DCS coverage fit the goal. Document false for unavailable coverage, including outside Petrovich's sampled wedge and pending wingman rays. Test a clear view before any acquisition for each actor.
- E3. Successful draws through the latest complete scan, including deferred releases between scans, fit the simulated cadence. Verify replacement on a missed scan and immediate invalidation on loss of current data or identity. Detection can outlive an individual notification.
- E3 requires a correction. In `wingbrain/sightlines.py`, an outstanding batch prevents allocation of ordinary rays. A delayed or dropped warm-only reply could suppress other actors' subsequent visual draws for the cache lifetime. Preserve ordinary capacity across polls by allowing ordinary requests to supersede a batch containing only warm work. Ignore superseded replies and keep warm-only observations out of ordinary perception, including the fog sample. Verify with a delayed reply and another actor due on the next poll.

Next action — Architect should incorporate the cross-poll priority condition before implementation. No user decision is necessary.
