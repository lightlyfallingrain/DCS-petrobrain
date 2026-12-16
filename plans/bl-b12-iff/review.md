# BL-B12 — review (first batch: Stages 1, 2, 4, 5, 6)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

**Self-review**, performed by the main loop under `/non-agentic-workflow` in the same session that
wrote the code — no independent read. Mitigation: worked from `git diff main..HEAD`, the plan as
written and the checklist item by item; probed the renderers by running them rather than reading
them.

## Round 1 — 2026-12-16, branch tip `635b0191`

### Review Summary

Scope matches the plan's first batch (U9): Stages 1, 2, 4, 5, 6; Stage 3/7/8/9 not built and named
as the second batch; Stage 4 (briefing-text model reading) dropped by U2. Responsibility sits where
the plan put it: parsing and side resolution in MI (`schema.area_picture`, `service.areas`),
belief-side geometry in a leaf (`belief.area_picture`), cue order in one "when" function
(`belief.iff.evaluate_iff`), wording in `belief.speech`, the update timing in `belief.callouts`.

Checklist:
- **No omniscience**: every IFF cue reads belief (`Contact.classification`, `.position`,
  `.firing_targets_ownship`, `Group` motion) or briefing (compact artifact, the pilot's areas).
  No DCS coalition anywhere (`grep -rn coalition body-layer/src/belief/iff.py` — none).
- **Finite floats at every boundary**: MI `_resolve_points`/`_finite`; body-layer
  `parse_area_picture` (NaN/inf/bool tested), `iff._finite_xy` (NaN/bool tested), client refuses a
  non-finite picture (`1e400` → `Infinity` on the wire, tested).
- **Tuning**: 5 new body-layer constants via `tuning.real`, bounds literal; **rendered
  `defaults.toml` read** — first sentences say what each does; `IFF_BRIEFED_POSITION_MATCH_M`'s
  dangerous direction was second-sentence and was moved into the first before this review. MI's
  `KNOWN_ENEMY_POINT_RADIUS_M` is a plain constant with a note (no loader outside body-layer).
  No cross-key coupling enforced or needed (border speak band and front band are independent).
- **Ledger**: U1–U15 each named in `implementation.md` with where it is built or that it is
  second-batch (U7 → Stage 8).
- **Co-moving fields** (`BriefingState`): both reset construction sites clear `airborne_sent`,
  `areas_revision`, `areas_polled_wall`; the construction-site grep test still passes.
- **Vocabulary/STT**: no new voice words in this batch (Stage 8 is where they land).
- **Tests meaningful**: the scheduler update test runs the real `CalloutScheduler`; MI Send runs
  over HTTP against a real synthetic `.miz` in a registered theatre.
- Checks: MI ruff/mypy/pytest pass (590), body-layer ruff/mypy/fast-tests pass (3768).

### Required Fixes

1. **Group lines lower-case an acronym** — `_with_group_iff` lower-cases the first letter of the
   composition: `"SAM and something"` → `"Enemy, sAM and something"` (run, not read). Shown in the
   overlay and odd to TTS. Lower-case only when the first word is not all caps.
2. **Plural single-contact lead reads as a defect** — `"Enemy several trucks."` (run). A listener
   hears it as a missing word, the case the speech module's own grammar note says to fix. The
   verdict belongs after the count phrase: *"several enemy trucks"*, *"a handful of suspected
   friendly trucks"*.

### Optional Refinements

- **Plan Co-moving row not built**: "no update line for a change caused only by an areas revision
  before lift-off". On the ground there are rarely reported contacts, so the cost is low; either
  build it (suppress updates while on the ground) or strike the row. Recorded, not blocking.
- A lone contact reported, then folded into a group, keeps both keys in `_told_iff` and could be
  told twice on one change. Rare; drop the contact key when a group containing it is told.
- `service.areas._point_resolver`/`_square_resolver` return `Any`; a `Callable` return type would
  let mypy check the closure.
- The questions box does not poll other devices (brief/nav edits do). One device is the expected
  use; say so in the test card.

### Verdict

NEEDS REVISION — two small wording fixes (1, 2), then re-check.

### Review Confidence

Full read of the new modules (`schema/area_picture.py`, `service/areas.py`, `belief/area_picture.py`,
`belief/iff.py`) and of every changed hunk in `briefing.py`, `mission_reading_client.py`,
`speech.py`, `callouts.py`, `server.py`; spot-checked the console-removal hunks in `runs.py`/
`main.py` (mechanical deletions, covered by their tests) and the page JS (syntax-checked only — it
renders only in a browser; the card is a desk check for the user).

## Round 2 — 2026-12-16, fixes for round 1

- **Fix 1** (acronym) — `_with_group_iff` lower-cases the first letter only when the first word is
  not all caps; `test_group_lead_keeps_an_acronym_capitalised` (`"Enemy, SAM and something"`,
  `"Enemy, pair of trucks"`). Red before the fix: the round-1 probe printed `"sAM"`.
- **Fix 2** (plural) — the verdict follows the count phrase:
  `test_count_phrase_comes_before_the_verdict` (`"several suspected enemy trucks"`). Red before:
  the round-1 probe printed `"Enemy several trucks."`.
- Re-checked the whole `_contact_report_text`/`_with_group_iff` hunks after the edit (containing
  unit, not only the edited lines): the `lead` (Danger) path still wins over the verdict; the
  singular path is unchanged. body-layer ruff/mypy/fast-tests pass.

### Verdict

APPROVED — optional refinements stay recorded above; the Co-moving "revision on the ground"
row is a known deviation carried to the DoD report.

### Review Confidence

Full read of the two fixed functions; self-review as stated at the top.

## Round 3 — 2026-12-16, user desk check

User: *"`Questions for Petrovich` -> "Questions for Player" otherwise the form looks ok."* Card
title changed in `static/index.html` (one string, no logic). Re-checked: no other occurrence in
code or tests. Verdict stays APPROVED.

## Round 4 — 2026-12-16, performance mitigations (`performance.md`)

Change request from the Performance Reviewer re-entered the loop (AGENTS.md): implemented, then
reviewed here from the diff.
- `border_distance_m`: nearest-edge-first search. Same answer by construction (the first side-
  changing edge in ascending distance is the minimum the old loop found); `test_area_picture.py`
  border tests unchanged and passing.
- `evaluate_iff`: movement cue memoised per group id per call. Same answer: `_cue_movement`
  reads only the group and the picture, never the member, except the armour check, which now runs
  before the memo lookup — a non-armoured member of an armoured group gets no movement cue, as
  before. `test_iff.py` passes.
- `area_to_speak`: ownship-side check first. Same truth table (contact on another side → spoken;
  same side → spoken only near a border; neutral → always); `test_iff_speech.py` area tests pass.

Verdict stays APPROVED.

## Round 5 — 2026-12-16, security fix (`security-review.md`)

`/airborne` and its `finish-without-answers` alias record a key only when a mission is stored for
it. Read the containing handlers whole: key validation still first, response unchanged (`200`
either way, so a scanner learns nothing). The new test checks that our own mission is unaffected;
it cannot see the closure-local set directly, so the growth itself is covered by reading, not by a
test — stated plainly. Verdict stays APPROVED.

---

## Round 6 — second batch, Stages 3, 7, 8, 9 (2026-12-16)

Performed by the main loop under `/non-agentic-workflow` — **self-review** of code the same session
wrote, from `git diff main..c155f8ca` and `plan.md` as written. Mitigations: checklist walked item
by item; the two absence tests (enemy↔hostile silent, no update after the pilot's side) were
mutated red and restored by checksum; the STT prompt was checked by calling `recognised_words()` /
`to_prompt()`; the ledger and invariant scripts were run.

### Review Summary
Scope matches the plan's Stages 3, 7, 8, 9. Hostile is a flag on an enemy verdict (Q4: changes
silent, update key unchanged); believed enemy joins the exact-location clause without changing the
glass order; the voice override follows the Co-moving Fields table (pilot side wins, merge rule,
reset via `__init__`, readback is the announcement, contrary cue once); the free text is rewritten
by the model and admitted only through a written-reference check and the same parser. No new
behaviour constant (MI's `MAX_ENTRIES_PER_BOX`/`MAX_ENTRY_CHARS` are protocol bounds). No DCS truth
read. Spoken words `identification`/`friendly`/`enemy`/`neutral` are in `recognised_words()` and the
prompt. Invariant check: one FAIL, a docstring in `raster-chart-viewer/…/sheets.py` this branch does
not touch (pre-existing false positive). Ledger: U7 (readback) built in Stage 8; U1–U10 are in
the plan's answered section, read by hand.

### Required Fixes
1. **A Send can be stored after lift-off.** `server._write_areas` checks `airborne` once, then
   waits for the model (up to the client's 120 s timeout). Lift-off during that wait →
   the document is saved after body-layer's final fetch, so the page shows areas Petrovich never
   received, against "Airborne — areas locked". Re-check after the read and answer `409`; test it.
2. **Stale docstrings next to changed code.** `optic_policy._glass_can_improve` ("a watched contact
   whose exact-location gain…") and `choose_glass_look` (bucket 2 "whose `watched`/`location_gain_m`
   qualifies it") now also admit a believed enemy.

### Optional Refinements
- The contradiction line's wording (*"Check identification, … looks enemy."*) is a first cut; ask
  the user at the boundary.
- `_cue_in_reach`'s `alt_min_m` clause has no test: every envelope in `threat_envelopes.json` has
  `alt_min_m = 0`, so no data row can exercise it.
- `identity`/`ident` are matched but not in the prompt (alternatives for a misheard noun, not words
  to bias toward) — fine as is.

### Verdict
NEEDS REVISION (two small fixes).

### Review Confidence
Full read of the diff (21 files).

## Round 7 — review of the round 6 fixes (2026-12-16)

Self-review, from the fix commit's diff.

1. `_write_areas` re-checks `airborne` after the model read and compile, before `save_edits`; the
   whole handler was read again: the early check, `400`/`500` paths and the `200` response are
   unchanged. `test_lift_off_while_the_model_reads_refuses_the_send` lifts off from inside the
   (faked) read and expects `409` and revision `0` — **red shown** with the re-check removed,
   restored by checksum.
2. Both `optic_policy` docstrings now name the believed-enemy clause; nothing else in the blocks
   changed.

Checks: mission-interpreter ruff/mypy pass, `test_service_areas.py` passes; body-layer ruff/mypy
pass.

### Verdict
APPROVED.

## Round 8 — Amendment 3: Stages 10, 11, 12, plan check fixes, two MI items (2026-12-16)

Self-review (same session that implemented it), from `git diff 31eed444..6b841a1c` and `plan.md`
"Amendment 3" + "Plan check fixes" as written — not from memory of the build.

### Review Summary
Matches the plan. Walked as the pilot:
- **A truck that fires at us** (no verdict before): next poll held enemy·hostile; the firing report
  is the only line; no "Update", no "hostile" (`test_a_verdict_changed_by_firing_is_not_announced`,
  red shown).
- **Units he is not looking at** keep their verdict; a new look re-judges, except a held hostile
  (`test_an_unseen_contact_keeps…`, `test_hostile_sticks…`, both red shown).
- **A column with one shooter**: mates show enemy·hostile through the group; each mate's lost entry
  carries the combined side (`_iff_info` reads `iff_facts`, which is that); the shooter's entry is
  written even below the floor.
- **U16** (contradiction line kept): built by Stage 8's `_iff_contradiction`, fed by `_with_pilot`'s
  `contradicted_by`; evaluator test added, Stage 8's scheduler test still passes. **U17** (pilot
  wins, hostile underneath): `_with_pilot` hides hostile under a non-enemy pilot side; `_iff_info`
  restores it for memory. The ledger script lists only U11–U15 (U16/U17 sit in "Answered" prose);
  read by hand.
- Departures from the plan, accepted: "keep the last combined result in `ContactStore`" — the
  existing `EnrichmentContext.iff_facts` already is that, and admission already receives it; a
  second copy would be a second source. `Entry.iff` (the field reserved for exactly this) instead of
  a new payload field; schema 2 → 3 as planned.
- Grepped the new mechanism's call sites: `judge_seen` — `body._refresh_iff` only; `held_iff`
  writers — `judge_seen`, `merge_contact`, reset; `"Hostile"` — none left in `speech.py`;
  `evaluate_iff` with `ownship` — no caller left.
- No new constants (tuning check n/a); no vocabulary change; no new float parse.
- MI: over-long model box → nothing listed as read; timeout reason (read and connect); both red
  shown.

### Required Fixes
1. **Two verbatim user quotes deleted from `belief/iff.py`'s module docstring** (round 1, Q3's
   definition of hostile; Q4's *"say nothing on enemy/hostile transitions"*). A verbatim line is
   superseded, not deleted. **Fixed in this round** (restored, marked superseded by rounds 10–11);
   format/lint/IFF tests re-run green.

### Optional Refinements
- Judgement lags one poll (`_refresh_iff` runs before ingest) — harmless at 1 s; noted in
  `implementation.md`.
- The plan's "area revision" unseen case is tested with a changed type prior (same mechanism: the
  context changes, the contact is not seen).

### Verdict
APPROVED (after required fix 1).

### Review Confidence
Medium-high: self-review; every negative-space test has a recorded red run; live behaviour is
`#needs-flight` (a ground start with a unit firing at us).

---

## Round 9 — performance change request: group verdict once per group (2026-12-16)

Self-review by the main loop (`/non-agentic-workflow`), from `git diff 6b0c2959` read fresh, not
from memory. Scope: `body-layer/src/belief/iff.py`, `body-layer/tests/test_iff.py`,
`implementation.md`. Source of the request: `performance.md`, "Group border-straddle check"
(user chose B at the segment 3 boundary).

### Review Summary
- **Equivalence**: the loop body moved verbatim into `_group_verdict`; its inputs (`group`,
  `by_id`, `own`) do not depend on the asking member, and pilot-set members `continue` before it,
  so every member gets the value it got before. Bench verdict counts identical (40 / 140 / 540).
- **Test**: `…once_per_member_not_per_member_pair` — red on the previous `iff.py` (`9 == 3`).
- Grepped callers: `evaluate_iff` — `body._refresh_iff` and tests; none passes groups it mutates
  during the call.
- No constants, no vocabulary, no float parse, no comment pruned; the new comment states its why.

### Required Fixes
1. **Cache keyed on `Group.id`** — `GroupStore._new_group_id` makes runtime ids unique, but the
   tests' `_group` helper names every group "G1", so two groups in one call would share a verdict
   silently, and no test passes two groups. **Fixed**: keyed on `id(group)`;
   `test_two_groups_sharing_an_id_keep_their_own_verdicts` (red when keyed on `Group.id`).
2. **`implementation.md` named `GroupTracker._new_group_id`** — the class is `GroupStore`. A
   wrong reason for a right decision. **Fixed** (the reason is now the object key, which needs none).

### Optional Refinements
None.

### Verdict
APPROVED (after both required fixes). body-layer: ruff format/check, mypy src, fast-tests
4119 passed, 4 xfailed.

### Review Confidence
Full read of a small diff; self-review; both tests' red runs executed.
