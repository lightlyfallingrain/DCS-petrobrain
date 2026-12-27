# WB-11 design

- Role: Architect. Revision: 8368f8d0c90dff5e7da3f81934dc3da4bd3ef8ea.
- Verdict: ready for alignment review. Reuse the aircraft LOS channel with a bounded additional operation for wingman sightlines.
- Next: reassess E1 cache gaps, then implement and review the body/aircraft integration.

## Goal and acceptance

Apply E1–E3 in alignment.md. The wingman passes its WB-10 statistical draw first. Within an inclusive 500 m three-dimensional distance, a fresh joined player verdict takes precedence: clear permits the observation, blocked vetoes it. If that verdict is unavailable, or the wingman is outside the radius, use its own DCS sightline. While LOS is unknown, defer the observation briefly. Missing replies remain unknown. Belief aging and delivered radio reports continue independently.

The gap rule allows scans outside the player query wedge without making a second sightline request when sharing works. Missing player position also selects the independent sightline. Use one unambiguous ownship object from the validated world snapshot, in the same coordinates and altitude datum as the wingman.

## Design

- Gate between the statistical draw and estimate construction in perception/wingman_source.py. Extract/reuse the player join in perception/naked_eye_source.py so both consumers keep the same unit-name uniqueness, strict booleans and 3 s skew. Require finite times and reject player feed receipts predating the roster when that epoch is available. Join once for all due wingmen.
- The existing line-of-sight Hook computes DCS building and terrain verdicts together at 1 Hz. Its arbitrary ground probes still use the player observer. The world-model sampled LOS primitive is offline-only for the live player gate. Reuse the live Hook, bridge, command sender, receiver/cache and LOS GET for wingman segments. A sibling POST command carries a correlation ID and bounded list of pairs of DCS points, each (x, z, altitude_m). Results ride an optional companion field in the LOS snapshot with that ID, checked results by request index and the snapshot simulation timestamp. Keep player verdicts, area probes and terrain responses independent. Older or silent Hooks leave requested rays unknown.
- Evaluate each fresh batch at most once in the existing Hook poll, using existing scenery segment and terrain calls with the same endpoint height convention. Return unknown on query failure unless an obstruction is already established. Preserve current player failure semantics when extracting shared helpers. Validate exact arity, finite coordinates, bounds and result token/index ranges at wire boundaries; keep the Hook command input numeric and bounded. Cap extra work at 12 rays total per Hook poll across all wingmen initially. Reserve fair capacity across observers; skip cache hits and outstanding rays.
- Keep one batch of correlated pending rays at a time; associate indices with the owning wingbrain instance, its object ID and target object ID. Accept only current batch replies within the current mission and 3 simulation seconds of the originating statistical draw. Use a generation-safe correlation ID to avoid stale replies after restart. Discard pending entries for removed observers, disappeared or replaced targets or invalidated snapshots. Store clear and blocked verdicts with original tested world-sample time and expire/prune entries per observer and target; movement between samples is covered by the same short TTL approximation as cached player LOS. The ray is for the original tested positions, not a claim about latest geometry. Ignore player cache on the far side; a fresh player verdict overrides any independent cached answer on the near side.
- Accept one deferred observation for a recent successful draw after its clear answer without requiring another random success. Revalidate observer and target identity and require a current eligible world snapshot before releasing it. Estimate from the original sample, use the original detection time, and avoid moving an observation continuation backward if a newer draw already produced one. Expiry or a missing/failed answer releases capacity for a later successful scan. Keep raw IDs and positions inside the source/routing machinery. Use the existing estimate and WB-10 observation join. Terminal LOS replies do not alter radio or target-action contracts.

## Stages and verification

1. Add the bounded DCS transport and its offline HTTP, schema and Lua tests. Verify old snapshots and other commands still work, malformed requests cannot run, and repeat poll execution is bounded.
2. Add the body gating, per-observer cache and lifecycle. Register sharing radius (500 m) and cache lifetime (provisional 3 simulation seconds, matching existing player snapshot tolerance) with bounded body tuning and regenerate defaults. Keep mechanism and calibration separate per body instructions.
3. Exercise the normal manager route with offline fixtures and controlled draws. Verify both sides and exact boundary, near-player clear/blocked/absent/stale/ambiguous results, missing ownship, no ray on failed draw, clear/blocked independent cache reuse and expiry, deferred single observation, no observation for unknown/mismatched/late results, observer/mission isolation, bounded ray counts, and existing belief/radio behavior. Run both subproject checks and full suites, generated defaults verification, and Lua 5.1 parse including the extracted bridge chunk.

## Decisions Requiring User Input

**Answered.** The filed behavior sets the goal. The cache-gap rule and provisional lifetime are reversible design defaults for alignment review. This is a sibling operation following the existing request cycle and does not require a complex diagram. No new live validation requirement is agreed.
