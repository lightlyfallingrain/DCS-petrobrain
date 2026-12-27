# WB-10 independent wingman perception

- Role: Architect. Reviewed revision: e267733173f0e9cd9db88788c42ff4566afaacfc.
- Verdict: mechanism aligned for implementation. Controlled comparisons and limited historical cross-check accepted.

## Goal and acceptance

See alignment for E1–E3. Independent detections produce targetable contacts with estimated positions and limited classification. The player frame still defines clock, direction and distance for named target requests. Each addressed wingman uses its own belief and reports its own outcome, including “no contact.” An unsuccessful lookup leaves its prior selection alone. An explicit engage-with-filters cannot engage that prior selection when the new lookup failed. WB-11 owns occlusion and WB-12 owns contact sharing.

## Design

- Keep the existing crew-poll lifecycle and shared aircraft snapshots. Remove the production injection of Petrovich’s store and source index at both manager construction sites in body.py. Wingbrain constructs a ContactStore with default options and one statistical source for its mission lifetime. Use a distinct documented visual source and the existing observation → percept → ingest boundary. Reuse normal belief aging and group association. Measure the cost of ContactStore processing as part of this feature.
- Decode world candidates once per snapshot with the existing WorldObjectCandidate decoder. Reuse the valid current wingman state as observer, and existing ownship exclusion, observer-relative geometry, classification and unaided tier ranges. Precompute type-dependent thresholds where inputs are constant. Ignore invalid, missing, stale or duplicate simulation samples. Apply a broad heading-relative viewing envelope and a distance-dependent chance that declines across the presence range. Compute a chance from elapsed simulation time on a bounded scan cadence so poll rate changes and paused or repeated packets do not create extra opportunities. Keep observer draws independent. No extra HTTP calls or dwell, optic control or visibility simulation. Put adjustable constants in bounded tuning and regenerate defaults. Separate calibration from mechanism changes.
- Emit only after detecting, with a tier-limited label, estimated bearing/range and explicit uncertainty using existing estimation helpers where possible. Derive any world estimate from the perturbed measurement. Use opaque observation IDs and the existing continuity protocol. Keep the DCS identifier mapping in the source, only accessed through the existing contact_object_ids join for DCS action naming. Rule callbacks and queued selection identify contacts by wingman number plus local contact ID.
- Reuse the target choice and report predicates with an explicit optional store through the relevant CrewConsole helpers. Keep the player enrichment and marks as the request frame. Check contact loss per recipient for engage. Resolve wingman pronouns only against a wingman’s own selection, including a selection in the current rule scope, and apply existing qualifiers. With no local antecedent the pronoun has no contact. Petrovich’s referent IDs are local to his store.
- The bundled set-target and engage radio rules need per-recipient scope, including the combined command, to prevent cross-recipient results. Reuse the rules and one scheduled radio exchange, collecting a line per recipient. Preserve shortened later readbacks when outcomes are identical. Differing results need their own line. Keep recipient restrictions and FIFO command order. Recheck a local selection where the queued command is applied if it could have gone stale. Empty or stale source binding is target lost, never evidence of destruction.

## Verification

- Offline behavior: independent draws/stores; stale and repeated samples; mission restart; missing geometry; tier-limited estimates and no truth fields; stable contact continuity; same numeric contact ID in different stores; targeted and mixed flight-wide lookup/readback; player-relative queries; combined engage refusing a failed new selection; no destruction on stale local target mapping. Verify generated defaults and full body-layer checks. Goal Aligner should review the local pronoun and individual readback behavior before implementation.
- See investigator.md for the aggregate sortie cross-check. Its three distinct first-sighting geometries provide a limited range reference. Single-timestamp samples cannot establish timing or miss rates. Keep private logs untracked.
- Run the current Petrovich pipeline and statistical source against identical synthetic straight/oblique passes with frozen seeds and clear visibility, representative tracked/wheeled targets and candidate loads. Record first-sighting range, elapsed time and miss fraction with startup clipping noted. Before measuring wingman results, set provisional per-case tolerances of ±25% median range, ±7 s median timing and at most 10 percentage points additional misses. Report private log aggregates as a limited real-sortie cross-check. Compare incremental process CPU including ingestion at one and three wingmen against one and three equivalent Petrovich observers with the same snapshots and workload. Provisional target is at most half the baseline CPU per observer. Report absolute cost and the typical one-wingman case.

## Decisions Requiring User Input

**Answered**

- **U1 Answered**: A wingman reports “no contact” when its independent belief cannot resolve a named target.
- **U2 Answered**: Use controlled offline comparisons plus the available sortie data.
