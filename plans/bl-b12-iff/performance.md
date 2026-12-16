# BL-B12 — performance review

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

### Performance Review
Batch: Stages 1, 2, 4, 5, 6 · `main` `60258d88` .. `a29d3bc4` (plus the mitigations below).
Performed by the main loop (`/non-agentic-workflow`) — self-review, made honest by **measuring**,
not reasoning: `bench_iff.py` (scratchpad, not committed) runs `evaluate_iff` and `area_to_speak`
over a deliberately heavy picture — an 11-point front, 30 snail-square areas, 5 known-enemy
circles (24 vertices) = 961 segments — and n contacts in groups of 5, **every group moving with
a heading** (worst case for the movement cue), 20 briefed friendly positions. n = 50 / 150 / 565
(565 = the largest unit count on disk, `aircraft-layer/research/2026-09-29-bridge-call-cost-at-
scale.md`; belief contacts are far fewer — what he has seen). Budget: body-layer polls every 1 s
(`body._DEFAULT_POLL_INTERVAL_S`).

### Findings

#### `evaluate_iff` every poll (`body._refresh_iff`)
- **Location:** `belief/iff.py` `evaluate_iff` → `_cue_movement` → `area_picture.border_distance_m`.
- **Risk (measured):** 34 / 84 / 313 ms per poll at n = 50 / 150 / 565 as built. Profile: ~80% in
  the movement cue's border search, computed **per member** although it is a group property, and
  each border search probing every edge.
- **Action:** NOW — done.
- **Mitigation:** (1) border search sorts edges by distance and stops at the first across which
  the side changes; (2) the movement cue is worked out once per group per evaluation, armour only.
  Result: **6 / 17 / 56 ms** per poll.

#### The area word at report time (`belief.tools._add_enrichment_facts` → `area_to_speak`)
- **Location:** every facts build — the callout scheduler builds member facts for each group
  candidate each tick, so this can run for every reported contact every poll.
- **Risk (measured):** 0.95 ms per contact as built (≈ 140 ms per poll at 150 contacts).
- **Action:** NOW — done.
- **Mitigation:** compare with ownship's area first (one point-in-shapes test); search for the
  border only when the contact is on ownship's side. Result: **0.17–0.19 ms** per contact
  (25 ms at 150).

#### Remaining worst case
- **~42 ms per 1 s poll at 150 believed contacts** (17 + 25), ~16 ms at 50 — **MONITOR**. If a
  sortie with a dense picture shows it, the next step is a per-shape bounding-box prefilter (skip
  edges whose box is farther than the best found), precomputed once per area picture.

#### MI side
- `compile_areas` (Send) re-reads the `.miz` through an `lru_cache` keyed on path + mtime: one parse
  per mission, not per Send. `drawn_rows` (page JSON) shares the cache. Send is a pilot action, not
  a loop. No finding.
- Body-layer's areas poll: one small `GET ?since=` every 3 s on the ground only, answered with the
  revision alone when unchanged. No finding.

### Verdict
APPROVED — MONITOR (the 150-contact worst case above; mitigations built and tested).
