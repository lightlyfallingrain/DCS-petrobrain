# Review round 10 — `feature/mi-brief-comms-format`, commit 33b58d81

Scope: `git diff eae1f40d..33b58d81 -- mission-interpreter` (5c8293ff: round-9's required docstring
fix; 33b58d81: "prompt describes comms/NDB line shape in words; strip copied template brackets" —
the last section of `docs/acceptance/2026-12-08-brief-comms-feedback.md`, "Template placeholders,
2026-12-09").

## What changed

`src/synth/prompts.py`: the system prompt no longer gives the comms/NDB line shape as a literal
angle-bracket template (`'<who> - call sign <call sign, if given> - <frequency> - <what for>'`,
`'<name> - <frequency>'`); it now describes the shape in prose ("who the contact is, then the words
'call sign' and its call sign if the text gives one, then the frequency, then what the contact is
for, separated by ' - '" / "the beacon's name as the text gives it, ' - ', its frequency") and adds
"Write the text's own names and words, never a placeholder."

`src/schema/pilot_brief_page.py`:
- `_ANGLE_BRACKETS_RE` / `_PLACEHOLDER_RE` + `_unbracket`, applied in `_string_list` (so it covers
  both `comms` and `ndbs` raw lines before any further splitting).
- `_comms_name_side` now dedupes call signs (`list(dict.fromkeys(callsigns))`) — a line can name the
  same call sign twice ("Leader (call sign 63) - call sign 63").
- `_navaid_item` drops its `if not name: return {"name": text, ...}` fallback — a line whose name is
  now legitimately empty (after bracket/placeholder stripping) stays empty rather than falling back
  to the whole raw text.

## Verification performed

- `git rev-parse HEAD` (`56e23d56`) was a strict ancestor of the dispatched tip; `git merge --ff-only
  33b58d81` succeeded, tree clean throughout.
- `ruff format --check`, `ruff check`, `mypy src` (strict, run from inside `mission-interpreter/`
  using the main checkout's `.venv`, since the worktree has none): all clean.
- Full fast test set (`pytest tests -q -m "not slow"`): 396 passed, 5 skipped — same skip set as
  round 9 (live-Ollama test), no new skips.
- **Real-content check on the bracket strip.** Grepped every stored reading
  (`~/dcs-petrobrain-mission-readings/*/understanding.json`, 17 missions, read-only) for literal `<`
  or `>` in `comms`/`ndbs`/`mission_summary`/`threat`/`support`/`friendly_operations`. Every hit (5,
  all in one mission, `9bb4f64a87cf…`) is a template-shaped placeholder the model copied
  (`<middle zone controller>`, `<Tiyas Air Base RP>`, `<leader>`, `<name>` x2) — no case of a
  legitimate `<`/`>` anywhere in any stored mission that the strip could damage.
- **Replayed every stored reading** through `build_pilot_brief_json` on both revisions (`eae1f40d`
  loaded from a `git archive` snapshot as a separate module tree, current revision loaded from the
  worktree, both read-only — the stored readings were never modified) and diffed `comms`/`navaids`.
  16 of 17 are byte-identical across the change (no regression). The one mission with brackets
  (`9bb4f64a87cf…`) changed exactly as intended:
  - comms purpose `'<middle zone controller>; follow commands'` → `'middle zone controller; follow
    commands'`, `'<Tiyas Air Base RP>; VHF RP'` → `'Tiyas Air Base RP; VHF RP'` — brackets removed,
    content kept.
  - navaids name `'<name>'` → `''` (both rows) — bare placeholder dropped rather than kept as
    literal text; `static/index.html` line 170 (`item.name || "—"`) already renders an empty navaid
    name as "—", so this reaches the page correctly with no further change needed there.
  - A bonus, consistent side effect: the same mission's Allied-operations note (`<leader> - call
    sign 63 - ...`) also lost its brackets, because `_string_list`'s cleaning runs once, upstream of
    where `_split_comms` later routes a line to comms/notes/navaids — not a second mechanism, the
    existing one simply covers every reader of the cleaned line.
  - Ran a second pass over both revisions' outputs scanning every string in `comms`/`navaids` for a
    leftover `<`/`>` on the current revision alone: none, across all 17 missions.
- **Placeholder word list vs. the old template**: `_PLACEHOLDER_RE`'s five words (`name`, `who`,
  `frequency`, `what for`, `call sign`) are exactly the five bracketed placeholder words the
  *removed* prompt template used (`<who>`, `<call sign...`, `<frequency>`, `<what for>`, `<name>`) —
  one-to-one correspondence, nothing orphaned on either side.
- **Order of operations**: `_unbracket` applies `_PLACEHOLDER_RE.sub("", ...)` before
  `_ANGLE_BRACKETS_RE.sub(r"\1", ...)`, so a bare `<name>` is dropped first and a real-content
  `<middle zone controller>` is unwrapped, not treated as a placeholder — confirmed by both the new
  unit test and the live replay above.
- **Prompt self-consistency**: the new prose instruction does not contradict the pre-existing "name
  the frequency but never the radio name or channel number" rule (still present, unchanged) or the
  round-9 "write no note about what you left out" rule (still present, unchanged); no angle-bracket
  template remains anywhere in `_SYSTEM_PROMPT` or the structured-output schema for the model to
  copy from.
- **Round-9 docstring fix (5c8293ff)** checked against the actual function body
  (`_split_comms_line`, lines ~496–572): the new prose ("With a call sign, Name is the call sign and
  What for merges the description and purpose... Without one, Name is the description, its band
  word dropped once a radio is shown") matches the code's `if callsigns: ... else: ...` branches
  exactly — accurate, the required fix from round 9 is correctly resolved.
- **Second-renderer check** (recurring lesson on this branch, round 8): `service/briefing_text.py`
  (the console renderer) reads only `mission_summary`/`support`/`threat`/`friendly_operations` from
  `narrative` — it never reads `comms`/`ndbs` at all, so there is no second reader of these two
  fields that this fix needed to reach and didn't.
- **Dedup check**: the new call-sign dedup (`_comms_name_side`) is exercised by the new unit test's
  second comms line (`"... - call sign Sambo-1 - ..."` with `"(call sign Sambo-1)"` also inside the
  name) and confirmed live against the real mission's first comms line, which has the single-mention
  form and was unaffected.
- Comment-prune check: `git diff eae1f40d..33b58d81` for this file pair shows no dated/quoted/
  measured line removed that isn't already accounted for by round 9's own fix (the removed template
  sentences in `prompts.py` and the stale docstring sentences in `pilot_brief_page.py` are exactly
  what 5c8293ff and this commit replace, not an unrelated deletion).

## Required Fixes

None.

## Optional Refinements

None beyond round 9's still-open, low-severity item (`_covers`'s prefix-based stem match) — unchanged
by this commit, already recorded as optional there.

## Checklist notes

- No `plan.md` with `U<n>` ids exists for this feature (iterative flight-feedback fix cycle against
  `implementation.md`/`docs/acceptance/...`) — nothing to ledger with `accepted-items-ledger.sh`,
  same as every prior round on this branch.
- Not applicable: tuning mechanism (outside `body-layer`), vocabulary/STT prompt coverage (no voice
  vocabulary touched), coordinate transforms, provenance/confidence fields (text formatting only),
  world-model data staging.
- Player-facing correctness: text-label correctness for a LAN brief page, not a DCS-control surface
  — "sane values, always" does not apply; no omniscience leak (all text still derived from the
  model's own narrative text, nothing invented — the fix only removes template artefacts the model
  copied, it adds no new content).

## Verdict

APPROVED

## Review Confidence

Full read of the diff, plus live replay of every stored mission reading against both revisions of
the changed function (not the implementer's own replay notes), a dedicated grep of every stored
reading for literal `<`/`>` outside the diff's own test case, and the full fast test suite.
