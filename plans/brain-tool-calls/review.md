# BR-2 review — Stages 2a, 2b, 2c, 3 (self-review)

**Changes requested** for `feature/br2-lua-free-text` at `616f959a` against `experiment/codex`.
Stage 1 review (P1 fixed, self-review) is in git at `d3c9ac47`.

## F1 — A `say` can speak a side the model inferred (E13)

`brain_reply._SAY_FORBIDDEN_RE` rejects numbers, clock, range, bearing and left/right, but no
friend/foe word. Reproduced: `say "enemy [CONTACT_a], friendly [CONTACT_b]"` is spoken as
"Enemy T-72, …" / "Friendly T-72, …". D8 says side words are rejected; E13 says a side comes only
from IFF or the brief page.

**Fix:** reject side words (enemy, hostile, friendly, foe, bandit, neutral, allied …) in the glue.
Test them in `test_say_with_position_words_of_its_own_is_refused`.

## F2 — A second list sharing an item replaces a correct answer

`_validate_turn_say` checks every complete list the say touches. When a turn calls `get_threats`
and then `get_between`, a contact may appear in both lists. If the say names the whole between list,
it still names part of the threats list. The validator then speaks the threats list instead.
Reproduced: the say "between us and [WP_3]: [b]" is spoken as the three-item threats list.

**Fix:** accept a say that names every item of at least one complete list, in order. Only a list
item outside every fully named list triggers D9's fallback. Add a test for overlapping lists.

## Checked, no finding

- D8 rendering: contact via `contact_line` (IFF word, range band, "seen earlier"), waypoint,
  area, place; unresolved ref says "a contact now lost" / "not known now".
- D9 omission/reorder, "and N more" by code; D10 tiers; D11 tools answer from belief only
  (contacts, IFF, waypoints, brief page, tasks); `ref` params must be offered.
- D12: per-part playback ids, cut → resume from earliest unheard part, re-rendered; new question
  drops it; in-flight map bounded (32).
- D13: Lua refusals (no point, unknown height, width 2 m–20 km), action bounds, `scan_line_task`
  finite checks, ownship end re-read per poll, corridor tunable in `[belief.tools]` with defaults
  regenerated.
- U8 air-start warm-up wired at `MISSION_START_IN_AIR`.

## Nits (no action)

- Glue words "near/far/right" refuse harmless phrases ("all right", "so far"); errs safe.
- Place cache clears past 256 entries; a place offered in the current turn may then render as
  "not known now".
