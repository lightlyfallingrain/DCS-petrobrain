# BL-B168 — implementation

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; targets are simulated mission units, nothing here touches real hardware.

Performed inline by the main loop under `/non-agentic-workflow` (2026-12-17). Branch
`feature/bl-b168-target-selection`; Stage 1 `f3fef346`, Stages 2–3 `b734b194`.

### Implementation Summary

- **Stage 1 (audio-adapter)** — `_parse_select_slots` gains `range_km` (`parse_range_km`), `mark` +
  `mark_sector` (`parse_mark_origin`: "<compass> of|from mark N", N read by sound; the compass word
  then is not also a plain `sector`), and `unheard` (`_select_unheard`: words no slot accounts for
  → `"where"` when no where-part was parsed, else `"class"` when no class, else nothing). A mark
  plus another where is a detected error. Descriptor spoken forms "triple a" / "anti aircraft" →
  `aaa`, in the prompt. New token `choose_group` ("group N", exact first word, N 1–9 by sound).
- **Stage 2 (body-layer)** — `belief/target_choice.py` (pure): `Candidate`, `iff_rank`, `choose`
  → `Selected` | `Choice` | `None`; groups ranked by best-member IFF, most-dangerous member's
  believed envelope, nearest member; the unit inside the winner by the same key; ask when the top
  group is not the nearest within its IFF rank — up to three groups, most dangerous first, the
  nearest always included. Tunables `TARGET_MARK_RADIUS_M` (5 km), `TARGET_RANGE_TOLERANCE_FRAC`
  (0.5). `CrewConsole._choose_attack_target` builds candidates (ownship frame via
  `_report_scope`, or mark frame: within 5 km and the compass ±45° seen from the mark; spoken
  range within ±50 %, nearness measured from it), replacing watched-first (U1).
  `_resolve_attack_target` keeps its signature for `engage <what> <where>`, taking the top unit
  without asking. `body.py`: `_mark_position_xz` lifted to module level (shared with the mark
  actions), wired as `crew_console.mark_position`.
- **Stage 3 (body-layer)** — `unheard` → "Say again where." / "Say again class." (Q3, U3). The
  question: `render_target_choice` (*"Which one? Group 1, ZSU-23-4, mid distance. Group 2, truck,
  near."*), `PendingTargetChoice` attached to the spoken message by `handle_command`'s tail (the
  confirm precedent), window from the heard question (`_repair_expiry`, BL-B166's constants);
  "group N" answers through the normal dispatch and tail; N not offered or no question →
  "Say again?" (question kept); another command clears it; "disregard"/"Petrovich, …" clear it;
  "say again" repeats it and restarts the window.

### Accepted user decisions

| U | Decision | Built |
|---|---|---|
| U1 | drop watched-first | `_choose_attack_target` (`b734b194`); no watched term in `target_choice` |
| U2 | spoken range ±50 % | `TARGET_RANGE_TOLERANCE_FRAC` 0.5 (`b734b194`); `test_spoken_range_keeps_units_within_tolerance` |
| U3 | ask for a mis-heard class, "Say again class." | `_select_unheard` (`f3fef346`) + handler (`b734b194`); `test_class_missing`, `TestAsks` |

Goal-check answers Q1–Q6 and Amendment 1 (incl. item 2 REVISED) are built as above;
`test_target_choice.py` `TestRanking` / `TestQuestion` cover each.

### Files Changed

- `audio-adapter/src/vocabulary.py` — `DESCRIPTOR_SPOKEN_FORMS`, `parse_mark_origin`,
  `choose_group` token + phrases.
- `audio-adapter/src/command_matcher.py` — select slots, `_select_unheard`, `_parse_choose_group`.
- `body-layer/src/belief/target_choice.py` (new), `belief/crew_console.py`, `belief/speech.py`
  (`render_target_choice`), `body.py`, `config/defaults.toml` (regenerated).

### Tests Added

- `audio-adapter/tests/test_target_selection_forms.py` (28) — the user's four forms, whisper
  variants, mis-heard part both ways, no false alarms, mark+where error, `group N`.
- `body-layer/tests/test_target_choice.py` (23) — ranking (truck vs Shilka, IFF order, IFF decides
  outright, friendly last, nearest fallback, the question, three options with the nearest), the
  dialogue (answer, wrong N, no question, other command, expiry, say again, disregard, no question
  when nearest = most dangerous), range tolerance, mark frame and unknown mark, asks, and the
  spoken-once check on the console output.

### Checks

- audio-adapter: ruff/mypy clean; suite passes (fast set 662 at Stage 1).
- body-layer: ruff/mypy clean; fast set 3477 passed, 4 xfailed.

### Notable Discoveries

- **`handle_command`'s tail speaks what a handler returns** — a handler that also `_print`s speaks
  twice, and one that returns early from `handle_command` is never spoken. The first draft did
  both; caught by a say-again test, then pinned by `test_question_and_readback_are_each_spoken_once`.
- No existing test pinned BL-14's watched-first rule.
- `engage <what> <where>` now shares the new ranking (top unit, never asks) — a behaviour change
  outside the plan's named scope, flagged to the user.
- Behaviour-affecting adapter literals: none new (the select glue word set is vocabulary).
