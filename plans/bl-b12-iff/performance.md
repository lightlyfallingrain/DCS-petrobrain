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

---

## Second batch

### Performance Review
Batch: Stages 7, 9, 8, 3 · `main` `de443593` .. `97f1fc97`.
Self-review by the main loop (`/non-agentic-workflow`), again by **measurement**: `bench_iff2.py`
(scratchpad, not committed) — the first batch's heavy picture (11-point front, 30 snail squares,
5 known-enemy circles), n contacts in groups of 5 **clustered within 200 m** (OP_SPAAG, half of
them TYPE-level names so `envelope_for` takes `_match_type_row`'s row scan), ownship at 100 m AGL
among them, one pilot-set side per 10 contacts. **Can-this-fail probe asserted before timing**:
enough enemy verdicts, ≥ 1 hostile, every pilot side present. It failed three times while the
scenario was wrong (groups spread over 16 km straddle borders → no verdicts, so the hostile path
never ran; no group within the 2.4 km SPAAG reach) — the numbers below are from the run where it
passed.

### Findings

#### Hostile cue, per enemy contact per poll (`iff._cue_in_reach` → `threat.envelope_for`)
- **Location:** `_evaluate_one`, every contact with an enemy verdict, every 1 s poll.
- **Measured:** `_cue_hostile` alone **1.5 ms per poll at 565 contacts** (half TYPE-level).
  Whole `evaluate_iff` with ownship + pilot sides: 4.0 / 7.6 / 55 ms at n = 50 / 150 / 565,
  against 4.1 / 10.0 / 71 ms without — the difference is noise and the pilot path's early
  `continue`, not a cost.
- **Action:** none.

#### Contradiction line (`CalloutScheduler._iff_contradiction`)
- **Location:** every scheduler tick that is not busy.
- **Risk:** one pass over `iff_facts` (dict lookups); `describe_contact` per group member only until
  the line is told once per (group, side, cue). Same shape as `_iff_update`.
- **Action:** none.

#### Believed-enemy looks (Stage 9)
- One bool on `LookTarget`, read in `_glass_can_improve`. No new per-poll work. Whether it spends
  more glass time on enemies is behaviour (Reviewer's).
- **Action:** none.

#### Send waits for the model (Stage 3, `server._write_areas` → `RunManager.read_free_text`)
- **Location:** `PUT …/edits/areas`, a pilot action on the ground, not a loop. Only that request's
  thread waits (ThreadingHTTPServer); body-layer's areas poll and every other route are unaffected.
  An unchanged text reuses the stored reading (no model call).
- **Risk:** the call bypasses `RunManager`'s run queue, but Ollama serialises generation, so a
  Send pressed **while a mission reading is still running on the same daemon** waits behind it —
  up to the client's 120 s socket timeout (`_DEFAULT_TIMEOUT_S`), then shows "not read". The same
  queue effect is recorded for brain-layer
  (`.claude/agent-memory/performance-reviewer/project_ollama_deliberation_chained_drops.md`).
- **Action:** MONITOR — on the ground, the pilot sees "Sending… (reading your text)", and a re-Send
  after the reading finishes works. The timeout's misleading reason is passed to the Reviewer
  (`security-review.md`, second batch, "Passed to Reviewer").

#### Reference check on the model's answer (`free_text_areas._written`)
- Measured with adversarial output (100 entries of 400 chars vs a 4000-char note): **9–14 ms**.
  The look-behind pins every match to a word start, so no quadratic scan.
- **Action:** none.

### Verdict
APPROVED — MONITOR (Send behind a running reading; first batch's 150-contact MONITOR unchanged).
