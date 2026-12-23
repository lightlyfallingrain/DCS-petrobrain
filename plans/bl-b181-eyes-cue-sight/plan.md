# BL-B181 plan — eyes cue the 9K113 in a missile run

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

Workflow: non-agentic (user, 2026-12-23). All verdicts are self-review.
Requirements: `body-layer/ROADMAP/BL-B181.md` (user decisions 1–5, expected-behaviour table).

## Goal

In a missile run (`[[BL-B67]]` sight lock) the 9K113 never searches blind forever. When it cannot
serve the target, Petrovich looks by eye or binoculars. When eyes or binoculars see the target, the
sight is pointed at those current angles.

## Scope / non-scope

- In: the ATGM run's sight lock only (`sight_lock_contact_id` set).
- Out: ordinary SIGHTING looks keep `[[BL-B80]]`'s rule (a binocular look never steers the sight).
  Attack-run guidance speech and the "Tracking." call (on target, user's earlier rule) unchanged.
  No new speech (decision 3).

## Design

```mermaid
stateDiagram-v2
  [*] --> Sight
  Sight --> Eyes: head not free (OBSERV off / aligning)\nor believed target outside gimbal\nor not seen for SIGHT_LOCK_SEARCH_TIMEOUT_S
  Eyes --> Sight: head free, inside gimbal,\nand eyes/binoculars saw it last poll (cue)
  Sight --> Sight: seen through the sight → track
```

One optic per poll throughout (decision 2): "Eyes" is one optic, eyes **or** binoculars.

| Piece | Where | Change |
|---|---|---|
| Lock decision | `optic_policy._decide_sighting_locked` | New inputs `head_free`, `eye_seen`. Eyes when head not free, believed direction outside `within_field_of_regard(SIGHT_WIDE_OPTIC)`, or search clock ≥ timeout. Eyes optic = `least_capable_sufficient_optic(floor=UNAIDED, ceiling=BINOCULAR)`, aimed at the believed target. `eye_seen` restarts the search clock (sweep step 0). Clock is `None` while head not free / outside gimbal |
| Eyes survive guidance | `optic_policy.decide` | New `OpticState.sight_lock_eyes_optic`; after `_apply_guidance`, a sight-tier decision in a lock-SIGHTING poll is replaced by it. Post-clamp like `body.py`'s head-not-free cap, so the 10 s guidance grant guard does not delay switching and no grant is charged |
| Cue | `sight_head.select_sight_goal` | New `"cue"` aim source, lock only (`single_unit`): the locked contact's seen direction from the previous poll's non-sight look. Held like `"seen"` for `SEEN_AIM_HOLD_S`. Not "seen": does not say "Tracking." |
| Inputs | `body.py` `run_once` | `sight_lock_head_free = head_will_be_free and seat == "copilot"`; `sight_lock_eye_seen` = locked contact's `last_seen_sim` equals the previous poll and that poll's optic was unaided/binocular; `last_look_sim = last_t_sim` to the head |
| Timeout | `optic_policy` tuning | `SIGHT_LOCK_SEARCH_TIMEOUT_S` 12 s (5–60 s, judgement): a little over one full bearing-line sweep with the narrow sight (7 steps × 1.5 s) |

Fences kept: `seen_world_direction` still called only in `select_sight_goal`; no new
`relative_direction` reader.

## Decisions (self, reversible local detail)

- D1 Timeout 12 s (user: value set in design).
- D2 Gimbal test on the believed direction, not the sweep band.
- D3 Eyes↔sight switching costs no hands-busy time (as the existing head-not-free cap).

## Stages and checks

1. Mechanism: optic_policy + sight_head + body wiring; unit tests for each table row, the cue, the
   guidance-bypass and an unchanged no-lock path. Regenerate tuning defaults.
2. Full `subproject-checks.sh body-layer --verify` and `fast-tests.sh --full body-layer`.
3. Self-review of the diff; ask the user before integrating (no independent DoD).

## Risks

- Eyes↔sight oscillation when eyes see what the sight never resolves: period ≈ timeout + 1 poll,
  accepted by decision 5.
- Existing lock tests with believed elevation below −15° now take the eyes branch; fixtures move
  inside the gimbal.
