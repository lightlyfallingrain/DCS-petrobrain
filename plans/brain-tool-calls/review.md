# BR-2 review — Stages 2a, 2b, 2c, 3 (self-review)

**Approved** for `feature/br2-lua-free-text` at `494905ab` against `experiment/codex`.
Changes-requested pass at `616f959a` is in git (`9e3add5c`). Stage 1 review (P1 fixed) is at `d3c9ac47`.

## Findings (resolved)

| ID | Finding | Fix (`494905ab`) | Evidence |
|---|---|---|---|
| F1 | `say` glue could speak a side the model inferred ("Friendly [CONTACT_a]"), against E13 and D8. | `_SAY_FORBIDDEN_RE` refuses friend/foe words (enemy, hostile, friendly, foe, bandit, neutral, allied, ours, blue, red). | Reproduced before fix; 4 new cases in `test_say_with_position_words_of_its_own_is_refused`. |
| F2 | A turn with `get_threats` + `get_between` sharing a contact: a say naming the whole between list was replaced by the threats list. | A list named whole and in order stands. Only refs outside every whole list trigger D9. "And N more" only from whole lists. | Reproduced before fix; `test_say_naming_a_whole_list_stands_when_another_list_shares_an_item`, `test_say_naming_part_of_every_list_speaks_the_latest_list`. |

## Checked, no finding

- D8 rendering covers contacts through `contact_line` with IFF, range band and "seen earlier". It
  also covers waypoints, areas and places. An unresolved ref says "a contact now lost" or "not known now".
- D9 handles omission and reordering; code adds "and N more". D10 orders threats by tier. D11 tools
  answer only from belief: contacts, IFF, waypoints, brief page and tasks. `ref` params must be offered.
- D12 gives each part its own playback id. A cut resumes from the earliest unheard part and
  re-renders it. A new question drops the remainder. At most 32 parts stay in flight.
- D13 Lua refuses an unknown point, an unknown height and widths outside 2 m–20 km. Action bounds,
  finite checks and the per-poll ownship end hold. The corridor tunable is in `[belief.tools]`, and
  the defaults were regenerated.
- U8 starts the air-start warm-up at `MISSION_START_IN_AIR`.

## Nits (no action)

- Glue words "near/far/right" refuse harmless phrases ("all right", "so far"); errs safe.
- Place cache clears past 256 entries; a place offered in the current turn may then render as
  "not known now".

## Verification

body-layer `subproject-checks.sh --verify` passed format, lint, types and fast tests.
The full body-layer suite passed 4,822 tests with 4 expected failures at `494905ab` (working tree).
