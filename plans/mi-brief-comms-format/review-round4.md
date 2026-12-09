### Review Summary

Scope: `65034f40..69491474` in `mission-interpreter/` (video game add-on, DCS World Mi-24P/Ka-50
mission briefing, not a real-world system). Three changes: (a) MI-B7's `--no-questions` flag; (b)
the "Hardpoints, pylons, stations" loadout follow-up (no halving for any aircraft, Mi-24-only
rack/station renumbering); (c) brief-page Round 4 (comms splitter by content, tables that never
overflow, nav plan reshaped to one row per waypoint). No `plan.md` with `U<n>` decisions exists for
this item (a direct flight-feedback fix pass); each item was checked by hand against
`docs/acceptance/2026-12-08-brief-comms-feedback.md`,
`docs/acceptance/2026-12-08-brief-route-loadout-feedback.md`, and
`plans/mi-brief-comms-format/implementation*.md`.

**(a) `--no-questions`.** `interpret(ask_questions=True)` default, `--no-questions` on both the
service and the CLI, forwarded correctly (`RunManager` → `interpret`). `on_question_count(0)` is
called on the disabled path, matching the "questions: none" contract. Verified by reading
`player_intent/main.py` lines 118–233 directly.

**(b) Loadout.** `_MI24_EDITOR_TO_RACK`/`_MI24_EDITOR_TO_STATIONS` match the task's mapping table
exactly (confirmed by direct comparison, not by trust). `_is_mi24` gates on `ownship_unit_type`,
never on a weapon property — correct per the brief. Replayed all three stored missions named in the
task (`build_pilot_brief_json` directly, read-only, `python3 -I`, no server):

- CSAR (`37362d9f...`, Ataka on hardpoints 1,2,5,6): `"8 x 9M120 Ataka (stations 1, 2, 3, 4, 5, 6,
  7, 8)"` — matches the docstring's own worked example.
- "Springfield" (`fce7d919...`): `"4 x 9M114 Shturm (stations 1, 2, 3, 4)"`, `"64 x S-5KO (pylons
  1, 4)"` — matches the spec's own worked example verbatim.
- Convoy Hunt (`a8a565e0...`, Ka-50): `"12 x 9M127 Vikhr (pylons 1, 4)"`, `"40 x S-8OFP2 (pylons 2,
  3)"`, `"<CLEAN> (pylons 5, 6)"` — editor numbers unchanged, as required for a non-Mi-24.

**(c) Page Round 4.** Comms splitter now classifies segments by content, not position — the
Springfield Rayak-Control worked example replays exactly as specced. Nav table is one row per
waypoint, WP0 through the last, with `from_mgrs`/fallback-to-previous-leg's-`to_mgrs` as designed.
CSS: a single un-scoped `table`/`th, td` rule set (`table-layout: fixed` + `overflow-wrap: anywhere`
+ `word-break: break-word`) applies to every table on the page (comms, friendly ground, allied
operations, nav, radio presets) with no per-table override needed — confirmed by reading the CSS,
not assuming the stated "one rule, every table" claim. `th.n`/`td.n` stay `nowrap`/`width: 1%` for
numeric columns. `index.html`'s `el()` only ever sets `textContent`; the only `innerHTML` uses
(`container.innerHTML = ""`, clearing) are pre-existing and unrelated to this diff. `node --check`
on the extracted `<script>` is clean.

**Checks**, run myself from inside `mission-interpreter/` (`.venv` symlinked to the main checkout's
for the run, removed before this commit):
- `ruff format --check src tests`: pass (77 files)
- `ruff check src tests`: pass
- `mypy src` (strict): pass, 48 source files, no issues
- `pytest tests -q`: 376 passed, 5 skipped
- `.claude/scripts/fast-tests.sh mission-interpreter`: 231 passed, 3 skipped

All match `implementation.md`'s own reported figures.

### Required Fixes

- **Wingtip-only non-ATGM store on a Mi-24 renders as `"<item> (pylons )"` — no number at all.**
  `mission-interpreter/src/miz/weapon_short_names.py`, `_mi24_numbering` (lines 250–262) returns an
  **empty** `places_numbers` list when every editor hardpoint carrying a non-ATGM store is a wingtip
  (1 and/or 6, neither of which is in `_MI24_EDITOR_TO_RACK`). `loadout_display_items` (lines
  233–247) does not guard against that empty case: `label = singular if len(places_numbers) == 1
  else f"{singular}s"` picks the plural branch (`len([]) != 1`), and `", ".join(str(n) for n in
  [])` is `""`, producing `f"{display_name} (pylons )"` — a trailing space before the closing
  paren, with no station/pylon number shown at all. Confirmed directly:
  `loadout_display_items(["<CLEAN>"], [1], "Mi-24P")` → `['<CLEAN> (pylons )']`; same for
  `stations=[6]` and `stations=[1, 6]`. The function's own docstring already names the assumption
  this violates ("a wingtip hardpoint ... dropped from that mapped set, which happens only for a
  non-ATGM store presumed never to occupy a wingtip on this airframe") — the presumption is false:
  the existing test `test_loadout_display_items_mi24_clean_wingtip_has_no_rack_number` already
  proves `<CLEAN>` can sit on a wingtip (station 6 there), it just happens to pair with a non-wingtip
  station (5) in that test, so the empty-set case was never exercised. A `<CLEAN>` pylon on **only**
  wingtip hardpoints is an ordinary, not a hypothetical, loadout shape. Fix: when a non-ATGM item's
  mapped number set comes back empty, print the item with no pylon/station suffix at all (the same
  path already used when `numbers` itself is empty), not a dangling "(pylons )". Add a test for
  exactly this case (e.g. `stations=[1, 6]` for `<CLEAN>` alone, or `stations=[1]`).

- **A real CSAR-mission comms line's bare callsign segment is misclassified as the purpose, not
  folded into the name.** `mission-interpreter/src/schema/pilot_brief_page.py`'s `_split_comms_line`
  only folds a `"call sign <X>"`-shaped segment into `name` when there is **more than one**
  candidate segment between name and frequency (the Rayak-Control 4-segment case, which is tested).
  With exactly **one** candidate, the "sole candidate is used verbatim" rule applies unconditionally
  — including when that sole candidate is itself a callsign annotation, not a purpose. Reproduced
  against the real, stored CSAR reading
  (`~/dcs-petrobrain-mission-readings/37362d9f97addd7e26c7b4090d98d537188177e77396ff21dd83d00036dc67f1`),
  whose narrative comms line is `"Middle Zone Controller (up to 75 km from airbase) - call sign
  Volga - 119.700 MHz R-863 CHANNEL 9"` (3 segments after the model's "R-863 CHANNEL 9" wording is
  stripped: name, `"call sign Volga"`, `"119.700 MHz"`). `build_pilot_brief_json` on this reading
  produces `{"name": "Middle Zone Controller (up to 75 km from airbase)", "radio_channel": "R-863
  ch0, ch9", "purpose": "call sign Volga", "frequency": "119.700 MHz"}` — the "What for" column
  would show "call sign Volga" to the pilot, which is not what the frequency is for. **This is a
  regression this round introduced**, not a pre-existing issue: before this round's position-based
  parser required the frequency at a fixed segment index, so this 3-segment line (frequency at
  index 2, not index 1) would not have cleanly split at all and would have fallen back to the
  full-line-in-`name` path, which at least doesn't put the callsign where a purpose belongs. No test
  exercises the sole-candidate "call sign" shape — only the multi-candidate Rayak-Control case
  (`test_comms_splits_a_line_with_an_extra_segment_before_the_frequency`) is covered. Fix: classify
  a `"call sign <X>"`-shaped segment as a name-fold candidate regardless of how many candidates are
  present, consistent with this round's own "classify by content, not position" principle, rather
  than letting candidate count decide it. Add a test for the sole-candidate case (the Volga line
  above, or a synthetic equivalent).

### Optional Refinements

- **`--no-questions`'s actual runtime branch (`interpret`'s `if ask_questions: ... else:
  on_question_count(0)`) has no direct test exercising it.** `test_no_questions_flag_turns_questions_off`
  checks the signature default and CLI arg parsing only; `test_run_forwards_no_questions_to_interpret`
  checks that `RunManager` forwards the kwarg, via a fake `interpret` that raises before reaching the
  real branch. This is consistent with this module's documented precedent (`test_player_intent_main.py`'s
  own module docstring: `main()`/`interpret()` end-to-end needs a live world-model server and Ollama
  daemon, so it is not tested that way), and the branch itself is simple (an `if`/`elif` with no
  real logic), so not a blocker — but worth naming, since it is the one piece of this change with no
  test proving `console.run` is actually skipped or that `on_question_count(0)` actually fires.
- **`loadout_display_items`'s non-Mi-24 path now always sorts the displayed pylon numbers**
  (`sorted(numbers)`, was insertion order before this round's diff) — a quiet behaviour change with
  no citation of its own, though harmless in practice (pylons already arrive in ascending order in
  every sample seen) and arguably an improvement (consistent with the Mi-24 station numbers' own
  "sorted ascending" requirement). Not required, but the comment block above it doesn't mention this
  changed, which a future reader diffing behaviour might find surprising.
- Comment-pruning check (per this role's own `#status/open` on this habit): no durable citation was
  dropped in this round's diff — the `_MI24_ATGM_CLSIDS` and `total_round_count` docstrings were
  rewritten but kept (and restated) their dated user citations and the unconfirmed-CLSID flag;
  `_COMMS_PURPOSE_FOR_RE`'s comment was rewritten in the last commit (`69491474`) and correctly
  labels the new behaviour as a **main-loop** decision ("main loop, 2026-12-09"), not user feedback
  — good practice, flagged here only as a positive confirmation, not a finding.

### Verdict
NEEDS REVISION

Both required fixes are real, player-facing defects found by replaying the exact stored missions
the task named (not hypothetical): one produces garbled loadout text with no number at all
("(pylons )"), the other mislabels a real mission's comms purpose column with a callsign. Both are
narrow, mechanical fixes (a guard on an empty number set; a content check that doesn't depend on
candidate count) that fit within the existing design — not a scope or architecture problem.

### Review Confidence
Full read — all three changes' diffs read in full against their acceptance-doc sections;
`loadout_display_items`/`_mi24_numbering`/`total_round_count` probed directly by mutation
(wingtip-only, and sorted-vs-insertion-order); `_split_comms_line` traced by hand through every
candidate-count branch, not only the tested ones; every one of the three stored missions the task
named (Springfield/`fce7d919...`, Convoy Hunt/`a8a565e0...`, CSAR/`37362d9f...`) replayed read-only
through `build_pilot_brief_json` directly against the stored `understanding.json`, not assumed from
`implementation.md`'s own figures alone; format/lint/type/test commands run myself from inside the
mission-interpreter subproject, matching the implementer's reported counts exactly.

---

## Re-review (commit `10db91ec..683a3162`, 2026-12-09, DCS World video game add-on)

Scope: `683a3162` on `feature/mi-brief-comms-format`, the fix commit for this review's two required
fixes, `mission-interpreter/` only (fast-forwarded this worktree from `56e23d56` to `683a3162` —
HEAD was a strict ancestor, tree clean, no merge needed).

**(1) Wingtip-only `(pylons )` suffix — fixed correctly.** `loadout_display_items`
(`weapon_short_names.py`) now checks `places_numbers` for emptiness before building the
`"(label places)"` suffix, falling back to the no-suffix path already used for an unmapped pylon.
Verified directly, beyond the implementer's own new test (`stations=[1]`, `[6]`, `[1, 6]`, all
`<CLEAN>`): a **mixed** loadout (`['<CLEAN>', 'S-8OFP2']` on stations `[1, 2]`) still prints the
mapped item's own pylon number (`'S-8OFP2 (pylon 1)'`) while the wingtip-only item prints bare
(`'<CLEAN>'`) — the guard is scoped to the one item whose own mapped set is empty, not a
blanket suppression. The docstring's superseded "presumed never to occupy a wingtip" sentence was
correctly rewritten, not just the code.

**(2) Sole-candidate "call sign" landing in purpose — fixed correctly.** `_split_comms_line`
(`pilot_brief_page.py`) now pulls `_COMMS_CALLSIGN_SEGMENT_RE`-shaped candidates into
`extra_name_parts` **before** the sole-candidate/multi-candidate branch runs, so a callsign segment
is never eligible to become the purpose regardless of count — matching the round's own "classify by
content, not position" principle, as the fix commit's comment states. Traced by hand beyond the new
test: a synthetic 3-candidate line (callsign + an unlabeled note + a `"for "`-prefixed segment) still
picks the `"for "` candidate as purpose and folds *both* the callsign and the unlabeled note into
the name, in order — the existing multi-candidate logic is unchanged for non-callsign candidates, it
just now runs on the filtered list. A callsign-only candidate with no frequency match still
correctly returns `None` (no regression to the "no frequency → None" contract).

**No regression in the comms splitter or loadout code elsewhere.** Replayed both named stored
readings directly through `build_pilot_brief_json`/`loadout_display_items` (read-only, not reading
`implementation.md`'s figures on trust):

- CSAR (`37362d9f...`): Volga line now `{'name': 'Middle Zone Controller (up to 75 km from
  airbase) (call sign Volga)', 'radio_channel': 'R-863 ch0, ch9', 'purpose': '', 'frequency':
  '119.700 MHz'}` — purpose empty, callsign in the name, not in "What for". The other two comms
  lines (pre-existing fallback cases, unrelated to this fix) are byte-identical to before. Loadout:
  `'8 x 9M120 Ataka (stations 1, 2, 3, 4, 5, 6, 7, 8)'`, `'40 x S-8OFP2 (pylons 2, 3)'` — unchanged,
  matches the docstring's own worked example (an ATGM loadout, never touched by the wingtip-only
  guard since ATGM items don't go through `_mi24_numbering`'s non-ATGM branch).
- Springfield (`fce7d919...`): Rayak-Control line unchanged (`'Rayak-Control (call sign Almakfir)'`,
  `purpose: 'Rayak control contact'`) — the round-4 multi-candidate case still works after this
  commit's refactor. Loadout unchanged: `'4 x 9M114 Shturm (stations 1, 2, 3, 4)'`, `'64 x S-5KO
  (pylons 1, 4)'`.

Both outputs match `implementation.md`'s own reported replay exactly.

**The new `ask_questions=False` test (`test_no_questions_flag_actually_skips_console_run`) is
sound.** It exercises the real `interpret()` branch over the committed synthetic `.miz` fixture (not
a fake `interpret`), replacing only the two network seams (`WorldModelClient`, `OllamaClient`) with
local fakes; `PlayerIntentConsole.run` is monkeypatched on the class to raise `AssertionError` if
called at all, so a regression that calls it anyway fails loud rather than passing by omission.
`implementation.md` records that the implementer demonstrated the red (flipped `if ask_questions:`
to `if True:`, confirmed the test fails for exactly that reason, restored and checksummed the file)
— this is the "Show the red" discipline this role's checklist asks for on an absence-asserting test,
done by the implementer and stated, not merely claimed.

**Checks, run myself from inside `mission-interpreter/`** (`.venv` symlinked from the main
checkout for the run, removed before this commit, same convention as the round-4 review):
- `ruff format --check src tests`: pass (77 files)
- `ruff check src tests`: pass
- `mypy src` (strict): pass, 48 source files, no issues
- `pytest tests -q`: 379 passed, 5 skipped
- `.claude/scripts/fast-tests.sh mission-interpreter`: 234 passed, 3 skipped

All match `implementation.md`'s own reported figures (379/5 full; 231+3 new = 234/3 fast).

### Re-review Verdict
APPROVED

Both required fixes are correct, narrowly scoped, and verified against the real missions that
exposed them — not just the synthetic test cases. No regression found in either the comms splitter
or the loadout formatter by direct mutation beyond the implementer's own tests. The optional
`ask_questions=False` test was also added and is a real (non-tautological) test of the branch it
targets. Checks pass and match reported figures. Ready for Security (once, before DoD, per the
batch cadence — this re-review is the Reviewer side of the Security/Performance-Reviewer re-entry
loop for a required fix, root `CLAUDE.md`/`AGENTS.md`).

### Re-review Confidence
Full read — the fix commit's diff read in full against both required-fix descriptions; both fixes
probed directly by mutation beyond the implementer's own new tests (mixed loadout, synthetic
3-candidate comms line, callsign-only-no-frequency case); both named stored missions (CSAR
`37362d9f...`, Springfield `fce7d919...`) replayed read-only through `build_pilot_brief_json`
directly, not assumed from `implementation.md`; format/lint/type/test commands run myself inside
the subproject, matching the implementer's reported counts exactly.
