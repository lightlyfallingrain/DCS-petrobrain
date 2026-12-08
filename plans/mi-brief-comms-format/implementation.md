### Implementation Summary

Second fix pass on the pilot's brief LAN page (mission-interpreter), per
`docs/acceptance/2026-12-08-brief-comms-feedback.md` (the second real
test, mission `f4b70aea…`). Video game add-on (DCS World). Three items:
a whole-number-frequency parsing bug, a rebuilt comms-line format
(radio+channel ahead of frequency), and friendly ground rendered as a
table instead of a line list.

### Files Changed

- `mission-interpreter/src/schema/pilot_brief_page.py` — root cause
  (item 1): `_FREQUENCY_RE` changed from `\d+\.\d+` (decimal-only) to
  `\b\d+(?:\.\d+)?(?=\s?MHz\b)` — a number followed by "MHz", with or
  without a decimal part. The lookahead on "MHz" (not the decimal
  point) is what keeps a bare callsign ("38th") or waypoint token
  ("WP2") from ever matching. This single regex is shared by the
  comms/allied-ops split decision and the channel-resolution scan, so
  the routing fix (item 1's "a line now gaining a frequency belongs in
  Comms") came for free from the one change — verified directly (test
  `test_comms_reads_whole_number_frequency_without_a_decimal_point`
  asserts both the Comms text and that `allied_operations.notes` is
  empty for that line).
  New `_split_comms_line` (item 2): splits a comms line on literal
  `" - "` into `name`, a frequency segment that must fully match
  `"<number> MHz"` (`_COMMS_FREQ_SEGMENT_RE`), an optional band-word
  segment (`_BAND_WORDS = {VHF, UHF, FM, AM}`, dropped), and the
  remaining purpose text (rejoined with `" - "` if it itself contained
  one, trailing period stripped). On a clean split it looks up
  `channels_for_frequency` for that one frequency, groups the results
  by cockpit radio name (several channels for one radio render as
  `"R-863 ch5, ch18"`, preserving `channels_for_frequency`'s own
  ascending-file-channel order), and rebuilds the line as `"<name> -
  <radio> <channel(s)> - <purpose> (<frequency> MHz)"`, or `"<name> -
  <purpose> (<frequency> MHz)"` with no preset match. Returns `None`
  when the line doesn't cleanly split (`_comms_item` then falls back).
  `_comms_item` (previously the whole function) renamed to
  `_comms_item_fallback`, body unchanged — the strip-the-model's-own-
  wording-and-append-a-tag behaviour from the first pass stays exactly
  as it was for anything `_split_comms_line` can't rebuild (e.g. the
  older stored mission's own "127.5 MHz, R-863 radio, ch 0" line, whose
  frequency segment carries more than just the frequency and so never
  matches `_COMMS_FREQ_SEGMENT_RE`). `_comms_item` is now a two-line
  dispatcher between the two. The split path always returns
  `radio_channels: []` — the radio/channel is embedded in `text`
  itself, so there's nothing left for the client to add alongside it
  (see the `static/index.html` change below).
- `mission-interpreter/static/index.html` — item 3: friendly ground
  under "Allied operations" is now a `<table>` (What / Where / MGRS)
  instead of a line-per-group `<div>` list, using the page's existing
  bare `<table>` styling (same rule `renderNavTable` already uses — no
  new CSS). The sort (route progression) was already done server-side
  by `_friendly_ground_sort_key`; no change needed there. `renderComms`
  itself is unchanged: it still appends `item.radio_channels` as a
  `"[...]"` tag when non-empty, which now only ever fires for the
  fallback path (the split path reports `[]`), so a cleanly-rebuilt
  line is never tagged twice.
- `mission-interpreter/tests/test_schema_pilot_brief_page.py` — nine
  new tests (below).

### Tests Added

All in `test_schema_pilot_brief_page.py`:
- `test_comms_reads_whole_number_frequency_without_a_decimal_point` —
  root-cause fix, plus the comms/allied-ops routing check the task
  asked for explicitly.
- `test_frequency_regex_does_not_match_a_bare_integer_with_no_mhz_following`
  — "38th"/"WP2" stay out of Comms, land as a note.
- `test_comms_line_builder_rebuilds_name_radio_channel_purpose_frequency`
  — the target shape, band word dropped.
- `test_comms_line_builder_lists_several_channels_for_one_frequency` —
  "R-863 ch5, ch18".
- `test_comms_line_builder_drops_radio_segment_with_no_preset_match` —
  "<name> - <what for> (<frequency>)".
- `test_comms_line_builder_falls_back_when_not_cleanly_splittable` —
  the old-mission Skala line, unchanged output.
- `test_friendly_ground_data_shape_matches_the_table_columns` — the
  three fields the new table's columns read.
- (`test_comms_channel_resolved_from_ownship_radio_presets` and the two
  comms-strip tests from the first pass were re-run, not modified —
  their lines use commas rather than `" - "` dashes, so none of them
  take the new split path; left as-is deliberately, see Discoveries.)

### Checks (mission-interpreter, from the worktree root; `.venv`
symlinked to the main checkout's for the run, removed before committing)

- `ruff format --check src tests`: pass (2 files needed reformatting
  during dev, clean at the end).
- `ruff check src tests`: pass (3 `ISC004` findings on new test
  fixtures' implicit string concatenation inside list literals, fixed
  by parenthesizing).
- `mypy src` (strict): pass, 48 source files, clean.
- `pytest tests -q` (full suite, from inside `mission-interpreter`):
  353 passed, 5 skipped (28 pilot-brief-page tests, up from 19; all new
  ones confirmed passing **by name** in unfiltered `-v` output).
- `.claude/scripts/fast-tests.sh mission-interpreter`: 37 passed.
- `node --check` on the extracted inline `<script>` from
  `static/index.html`: clean.

### Rendered against both stored missions (read-only, `python3 -I`,
built `schema.pilot_brief_page.build_pilot_brief_json` directly against
the stored `understanding.json`, no server, no re-run)

**This test, `f4b70aea…` (Syria, Abu ad-Duhur):**

```
Comms:
  Abu ad-Duhur Ground (Sarukh) - R-863 ch4 - for ground coordination (124.550 MHz)
  Sarukh-Control - R-863 ch5, ch18 - control frequency (124 MHz)
  Combat Control Officer (Asadun) - R-863 ch0, ch9 - combat control (133 MHz)
  Special Forces Group Commander, Tiger Forces (Almakfir) - R-828 ch3 - for convoy support (28 MHz)
  Syrian Army Observation Post at Assad Military Academy (38th) - R-828 ch8 - observation post contact (55.5 MHz)
  Wingman (AI) - R-863 ch0, ch9 - wingman control via radio menu (133 MHz)

Friendly ground (table: What | Where | MGRS):
  Kub 1S91 str group | beside WP0 | 37S CV 30023 56716
  T-55 group          | beside WP0 | 37S CV 29293 56073
  BTR-80 group         | beside WP2 | 37S CV 46147 97344
  snr s-125 tr group   | beside WP2 | 37S CV 50599 93103
  T-55 group           | beside WP2 | 37S CV 49004 99367
  BTR-82A group        | beside WP2 | 37S CV 49903 90927
```

Before the fix, only two of the six comms lines resolved a channel at
all (the two with a `.550`/`.5` decimal); the other four had no
frequency match and fell through to Allied-operations notes. All six
now resolve and render in the user's target format, including the two
multi-channel cases (124 MHz → ch5+ch18, 133 MHz → ch0+ch9) matching
the acceptance doc's own worked numbers exactly.

**Previous test, `97f5efc0…` (Caucasus, CSAR):**

```
Comms:
  FARP ACHIGVARA (callsign 'Skala') - 127.5 MHz - FARP contact.  [R-863 ch0]

Friendly ground (table: What | Where | MGRS):
  Infantry AK group     | beside WP0 | 37T GH 11387 29098
  Infantry AK group     | beside WP0 | 37T GH 11443 29293
  Infantry AK group     | beside WP0 | 37T GH 11765 29410
  2S6 Tunguska group    | beside WP0 | 37T GH 11945 29222
  2S6 Tunguska group    | beside WP1 | 37T GH 12594 23986
  Strela-10M3 group     | beside WP2 | 37T GH 26042 21295
  T-72B group           | beside WP2 | 37T GH 24944 22121
  ATZ-10 group          | beside WP3 | 37T GH 26392 21414
  BTR-80 group          | beside WP3 | 37T GH 26304 21428
  T-80UD group          | beside WP3 | 37T GH 28999 19359
  Strela-10M3 group     | beside WP3 | 37T GH 32949 18313
```

Unchanged from before this pass (its one comms line's frequency segment
carries extra text and so takes the fallback path, same output as
before) — stored readings render without a re-run, as required.

### Notable Discoveries / things flagged, not silently resolved

1. **The target template string in the acceptance doc has two spaces
   before the frequency parenthesis** ("`<what for>  (<frequency>)`"),
   but every one of the doc's own worked examples ("Sarukh-Control -
   R-863 ch5, ch18 - control frequency (124 MHz)") has one. Went with
   one space, matching the worked examples over the template line,
   since those are the concrete strings the user is checking against.
2. **`radio_channels` is now `[]` for every cleanly-split comms line**,
   even when a channel resolved — the fact is embedded in `text`
   instead (e.g. `"... R-863 ch4 ..."`), so there's nothing left for
   `static/index.html`'s existing tag-append logic to add. The field
   stays non-empty only for the fallback path, where `text` doesn't
   carry the radio/channel inline. Flagged because a future reader of
   the JSON shape who expects `radio_channels` to always carry the
   resolved fact (as it did before this pass) would be surprised by an
   empty list on a line that visibly names a radio in its own text.
3. **The three comms tests that exercise frequency+channel resolution
   from the first pass** (`test_comms_channel_resolved_from_ownship_
   radio_presets`, `test_comms_strips_models_own_radio_channel_wording_
   when_resolved`, `test_comms_keeps_models_wording_when_no_channel_
   resolves`) were left unmodified on purpose — their fixture lines use
   commas, not `" - "` dashes, so none of them exercise the new split
   path at all; they continue to prove the fallback path (unchanged
   code) still works. Grepped the test file's own `comms` fixtures
   before starting, per the Implementer role's test-impact check — no
   test named in the task turned out to be missing, and no other test
   file references `_comms_item`/`_FREQUENCY_RE`/`_split_comms` outside
   this one.

## Follow-up (same pass, same branch): strip model wording before the split

The real CSAR mission's own Skala line still fell back
(`"... - 127.5 MHz - FARP contact.  [R-863 ch0]"`): its frequency
segment carried the model's own ", R-863 radio, ch 0" wording, so
`_COMMS_FREQ_SEGMENT_RE`'s anchored `"<number> MHz"` match never fired
and `_split_comms_line` always returned `None` for it, even though
`_comms_item_fallback`'s own strip would have removed exactly that
wording if it ran first.

- `schema/pilot_brief_page.py`: new `_resolved_channels(line, presets,
  unit_type)`, factored out of the old `_comms_item_fallback` body (the
  `_FREQUENCY_RE` scan + `channels_for_frequency` loop), used by both
  callers so they resolve the same set once. `_comms_item` now strips
  `_MODEL_RADIO_CHANNEL_RE` from the line before calling
  `_split_comms_line`, not only in the fallback -- the same strip the
  fallback path already did, just moved earlier in the pipeline rather
  than duplicated. `_comms_item_fallback`'s signature dropped `presets`/
  `unit_type` in favour of the already-resolved `channels` list (no
  behaviour change, just removes the now-duplicate resolution).
- `static/index.html`: the double space in `renderComms`'s bracket tag
  (`text += "  [" + ...`) was real (confirmed by reading the source,
  not just the earlier report) and inconsistent with the only other
  such append in this file (`missionText += " -- target: "`, one
  space); changed to one space.

### Tests

- `test_comms_strips_models_own_radio_channel_wording_when_resolved`
  renamed to `test_comms_strips_models_own_radio_channel_wording_
  before_splitting` and its expectation updated: the Skala line now
  rebuilds fully (`"FARP ACHIGVARA (callsign 'Skala') - R-863 ch0 - FARP
  contact (127.5 MHz)"`, `radio_channels: []`) instead of landing on the
  fallback path with only the model's wording removed.
- `test_comms_line_builder_falls_back_when_not_cleanly_splittable`
  (added in this pass, now invalidated by the fix above -- the Skala
  line it used no longer demonstrates "unsplittable") now uses a
  genuinely unsplittable line instead ("Ops Desk - 127.5 MHz and 128.0
  MHz as backup - standby.", whose frequency segment carries more than
  a clean "<number> MHz" for a reason the pre-split strip can't fix:
  two frequencies in one segment, not model radio/channel wording),
  confirming the fallback path is still reachable and still correct.

### Checks (same commands, from inside `mission-interpreter`, `.venv`
symlinked for the run and removed before committing)

- `ruff format --check src tests`: pass.
- `ruff check src tests`: pass.
- `mypy src` (strict): pass, 48 source files, clean.
- `pytest tests -q`: 353 passed, 5 skipped (same counts as the first
  pass in this feature -- one test renamed/re-pointed, one test's
  fixture replaced, no net count change).
- `.claude/scripts/fast-tests.sh mission-interpreter`: 37 passed.
- `node --check` on the extracted inline `<script>`: clean.
- All 28 tests in `test_schema_pilot_brief_page.py` confirmed passing
  by name in unfiltered `-v` output.

### Re-rendered Skala line (real stored mission `97f5efc0...`, read-only,
no re-run)

```
FARP ACHIGVARA (callsign 'Skala') - R-863 ch0 - FARP contact (127.5 MHz)
```

The `f4b70aea...` mission's six comms lines, re-checked, are unaffected
by this follow-up (none of them carry the model's own radio/channel
wording to begin with).

## Round 3 (same branch): Comms as a table, reviewer fixes

User, verbatim, appended to `docs/acceptance/2026-12-08-brief-comms-feedback.md`:
"format comms list into table as well". Plus two items from
`plans/mi-brief-comms-format/review.md` (verdict APPROVED WITH MINOR
FIXES on `b280452f`): the required fix (a dropped citation) and one
optional refinement (`\s?` -> `\s*`).

### Comms table

`comms` items changed shape from `{"text", "radio_channels"}` to
`{"name", "radio_channel", "purpose", "frequency"}` -- one field per
table column, built entirely server-side so `static/index.html` never
re-parses text in the browser (the task's own words).

- `schema/pilot_brief_page.py`: `_split_comms_line` now returns the
  four fields directly instead of a formatted `text` string --
  `radio_channel` is `""` when `channels_for_frequency` resolves
  nothing (task: "radio/channel column empty when no preset matches"),
  otherwise the same `"R-863 ch5, ch18"`-style grouping as before.
  `_comms_item_fallback` puts the whole line -- model wording stripped
  and a resolved `"[<radio> ch<n>]"` tag appended, matching this
  project's prior display -- into the row's own `name` field, leaving
  `radio_channel`/`purpose`/`frequency` empty (task: "an unsplittable
  fallback line spans the row (or sits in the name column)" -- took
  the "sits in the name column" option as the simpler of the two named
  alternatives).
- `static/index.html`: `renderComms` now builds a `<table>` (Name /
  Radio / channel / What for / Frequency) from those four fields
  directly, using the same bare `<table>` element and `"—"` for an
  empty cell that `renderAlliedOperations`'s own table already uses --
  no new styling. No client-side string-building left in this
  function at all.

### Reviewer fixes

- **Required fix**: restored the dropped citation on `_FREQUENCY_RE`'s
  own comment -- `plans/mi-brief-prose/plan.md`'s review-stages4-6.md,
  "channel numbers on the page come from code, not the model" -- with a
  line explaining the guarantee still holds for the new regex (the
  frequency is only ever looked up against the file's own presets,
  never taken from the model's prose as a channel number).
- **Optional, cheap**: `_FREQUENCY_RE`'s `(?=\s?MHz\b)` lookahead
  changed to `(?=\s*MHz\b)`, closing the double-space-before-"MHz" gap
  the review named (no evidence it occurs in the data, but free to
  close).

### Tests

New: `test_comms_data_shape_matches_the_table_columns` (the task's own
worked example, `Sarukh-Control` / `R-863 ch5, ch18` / `control
frequency` / `124 MHz`, as the four fields). Updated (shape change,
not behaviour): `test_comms_and_navaids_come_from_narrative`,
`test_comms_channel_resolved_from_ownship_radio_presets`,
`test_comms_strips_models_own_radio_channel_wording_before_splitting`,
`test_comms_keeps_models_wording_when_no_channel_resolves`,
`test_comms_channel_not_resolved_when_frequency_matches_no_preset`,
`test_comms_reads_whole_number_frequency_without_a_decimal_point`,
`test_comms_line_builder_rebuilds_name_radio_channel_purpose_frequency`,
`test_comms_line_builder_lists_several_channels_for_one_frequency`,
`test_comms_line_builder_drops_radio_segment_with_no_preset_match`,
`test_comms_line_builder_falls_back_when_not_cleanly_splittable`.

### Checks (same commands, from inside `mission-interpreter`, `.venv`
symlinked for the run and removed before committing)

- `ruff format --check src tests`: pass.
- `ruff check src tests`: pass.
- `mypy src` (strict): pass, 48 source files, clean.
- `pytest tests -q`: 354 passed, 5 skipped (one new test over the
  previous round's 353).
- `.claude/scripts/fast-tests.sh mission-interpreter`: 38 passed.
- `node --check` on the extracted inline `<script>`: clean.
- All 29 tests in `test_schema_pilot_brief_page.py` confirmed passing
  by name in unfiltered `-v` output.

### Re-rendered Comms as table rows (both stored missions, read-only,
`python3 -I`, no re-run)

`f4b70aea...` (Syria, this test):

| name | radio / channel | what for | frequency |
|---|---|---|---|
| Abu ad-Duhur Ground (Sarukh) | R-863 ch4 | for ground coordination | 124.550 MHz |
| Sarukh-Control | R-863 ch5, ch18 | control frequency | 124 MHz |
| Combat Control Officer (Asadun) | R-863 ch0, ch9 | combat control | 133 MHz |
| Special Forces Group Commander, Tiger Forces (Almakfir) | R-828 ch3 | for convoy support | 28 MHz |
| Syrian Army Observation Post at Assad Military Academy (38th) | R-828 ch8 | observation post contact | 55.5 MHz |
| Wingman (AI) | R-863 ch0, ch9 | wingman control via radio menu | 133 MHz |

`97f5efc0...` (Caucasus, previous test):

| name | radio / channel | what for | frequency |
|---|---|---|---|
| FARP ACHIGVARA (callsign 'Skala') | R-863 ch0 | FARP contact | 127.5 MHz |

Every row in both missions splits cleanly in this round -- no fallback
row currently occurs in either stored mission's real comms text.

## Round 4 (same branch): third real-flight bug, tables overflowing, nav plan reshaped

User, verbatim, appended to `docs/acceptance/2026-12-08-brief-comms-feedback.md`
("Follow-up, 2026-12-08 late"), from a LAN screenshot of the "Springfield"
Lebanon mission (Mi-24P), `understanding.json` at
`fce7d9189fd43d94d589082fd5e61239ab1fbbd8dbdb60f7af4bd5d16af0ec15`:
*"long names cause tables to overflow"*; the Rayak-Control comms line's
extra "call sign Almakfir" segment broke the split entirely and landed
the whole line (plus its own unstripped "(R-863 Channel 6)" wording) in
the Name cell, widening the Comms table past the card; the Navigation
plan's MGRS column did the same. Plus the nav plan's own reshaping
(screenshot of WP/From/To/Crs/Dist/MGRS): "must include WP 0", drop the
From and To columns since the WP column and one-row-per-waypoint already
say that. (Mi-24 pylon numbering in the same follow-up belongs to
`2026-12-08-brief-route-loadout-feedback.md`'s own open question, not
this plan -- not touched here.)

### Comms splitter: classify by content, not position

- `schema/pilot_brief_page.py`: `_split_comms_line` no longer assumes
  the frequency is segment index 1 -- it classifies every segment after
  the name by content (`_COMMS_SEGMENT_SEP_RE`, now also splitting on an
  en dash, not only a hyphen). A segment fully matching "<number> MHz"
  is the frequency; a bare band word is dropped; everything else is a
  "purpose candidate". One candidate is used verbatim as the purpose
  (unchanged behaviour for every existing line, "for convoy support"
  keeps its own "for"); more than one candidate picks the one starting
  "for " as the purpose (`_COMMS_PURPOSE_FOR_RE` strips that prefix, so
  "for Rayak control contact" becomes "Rayak control contact" -- the
  "What for" column header already says "for") and folds every other
  candidate into the name in parentheses, in order (the Rayak line's own
  "call sign Almakfir"). No candidate at all, or no frequency found,
  still returns `None` so the caller falls back, same as before.
- `_MODEL_RADIO_CHANNEL_RE` widened to also match the model's "(R-863
  Channel N)" wording (parens, the word "Channel"), not only the older
  "R-863 radio, ch N" form -- this is what the task's item 2 ("fallback
  ... strip the model's own radio/channel wording before appending the
  code's channel") turned out to need: the Rayak line's own fallback
  symptom (*"the fallback also states the radio channel twice"*) was a
  stripping gap, not a second place code appends anything twice. Since
  this strip runs both before `_split_comms_line` is tried and inside
  `_comms_item_fallback`, the fix is shared by both paths with no new
  call site.
- Net effect: the real Rayak-Control line now splits cleanly into
  `{"name": "Rayak-Control (call sign Almakfir)", "radio_channel":
  "R-863 ch6", "purpose": "Rayak control contact", "frequency":
  "124.500 MHz"}` -- the task's own exact worked example -- and never
  reaches the fallback path at all for this mission's real text.

### Tables never overflow the card

- `static/index.html`: one CSS change, applied once (`table`/`th, td`
  rules), covering every table on the page -- comms, friendly ground,
  allied operations, nav plan, radio presets. `table-layout: fixed`
  bounds every column to the table's own width; `overflow-wrap: anywhere`
  / `word-break: break-word` on every `th`/`td` let long content wrap
  inside that bound instead of forcing the table wider than the card.
  The old blanket `white-space: nowrap` on every cell is gone -- that
  was the actual cause (a cell that can never wrap has no way to shrink,
  so with `table-layout: fixed` ignored it was an auto-layout table
  whose minimum content width could exceed the card). `th.n`/`td.n`
  (reusing the existing numeric-column convention, extended to also
  cover `th`) stays `nowrap` and narrow (`width: 1%`) for genuinely
  numeric/short columns that have a wide text column nearby to absorb
  the rest of the row's width -- applied to the Nav plan's WP/Crs/Dist
  and the Comms table's own Frequency column. **Deliberately not**
  applied to the Radio presets tables' Ch/Freq columns: both of that
  table's columns are narrow, so marking both `width: 1%` would starve
  the whole table of the space `table-layout: fixed` needs to lay it out
  (no wide text column there to take the slack) -- left at the
  convention's default (even split, wraps if it ever needs to, which it
  never will for a 3-digit channel number or a 6-digit frequency).
- `waypointLabel()` (the `"WP<n> <place>"` builder) is now dead code --
  its two call sites were both in the old `renderNavTable`, replaced
  below -- and removed rather than left unused.

### Navigation plan: one row per waypoint

- `schema/briefing_facts.py`: `NavLeg` gained `from_mgrs` (same
  `_mgrs_from_world_ref` lookup `to_mgrs` already makes, against the
  leg's *origin* point instead of its destination) -- `to_mgrs` alone
  only ever gave a waypoint's own position when it happened to be some
  leg's destination, never its origin, so WP0 (which starts a leg but
  ends none) had no own-position field to read at all.
  `service/briefing_text.py`'s console route lines read `BriefingFacts.
  nav_table` directly and untouched by this field -- confirmed by
  reading that module, not assumed; it never reads `from_mgrs`/`to_mgrs`
  at all, only `true_bearing_deg`/`distance_m`/the place-name fields.
- `schema/pilot_brief_page.py`: `_nav_table` re-keys the leg list by
  waypoint instead of by leg -- one row per waypoint, WP0 through the
  route's own last waypoint, from `N` legs it builds `N + 1` rows. A
  row's `place_name` is the leg's own `from_place_name` (its `to_
  place_name` for the synthesized last row) -- never a `"WP<n>"` string
  (`NavLeg`'s own docstring: that field is always a place to *append* to
  the `WP<n>` label the page builds, never a replacement for it, so
  reading it straight through carries the "never WP text" guarantee for
  free rather than needing a new check). `true_bearing_deg`/`distance_m`
  are that waypoint's own leg *to* the next, `None` on the last row
  (synthesized, no such leg). `mgrs` is the waypoint's *own* position:
  `from_mgrs` for every waypoint but the last, the final leg's `to_mgrs`
  for the last (no leg starts there).
- `static/index.html`: `renderNavTable` now takes that row list
  directly -- columns `WP | Place | Crs °T | Dist km | MGRS`, dropping
  `From`/`To` entirely (the task's own words: "since there's column WP,
  we don't need WP<N> in the From column ... We don't need To column
  either, since that is the next waypoint on next line"). `Place` is
  `row.place_name || ""` -- blank, not "—", when there is none (a
  waypoint with no place is a normal case, not a missing fact). Crs/Dist
  check `typeof ... === "number"` before dividing `distance_m` by 1000,
  rather than `fmt`'s own `null`-coerces-to-`0` JS footgun, so the last
  row's blank columns render as "—", not "0.0".

### Tests

New, `test_schema_pilot_brief_page.py`:
- `test_comms_splits_a_line_with_an_extra_segment_before_the_frequency`
  -- the task's own exact Rayak-Control worked example.
- `test_comms_fallback_strips_model_channel_wording_leaving_one_channel`
  -- a line with the "(R-863 Channel N)" wording that still can't split
  (a second frequency in the same segment), asserting the channel
  appears exactly once in the fallback's own `name` text.
- `test_nav_table_is_one_row_per_waypoint_wp0_through_the_last` --
  replaces `test_nav_table_carries_mgrs_as_last_field` (shape change,
  not an addition: the old per-leg shape no longer exists), covering
  WP0's own row, the last row's blank Crs/Dist, each row's own `mgrs`,
  and a loop asserting no row's `place_name` ever contains the text
  "WP".

Updated, `test_schema_briefing_facts.py`:
- `test_nav_leg_carries_destination_mgrs` -- added a `from_mgrs`
  assertion alongside the existing `to_mgrs` one (same fixture, same
  fake client, no new fixture needed).

Unmodified, confirmed still passing and still exercising what they were
written for (checked by tracing the new algorithm through each by hand
before running, not only after): `test_comms_line_builder_rebuilds_
name_radio_channel_purpose_frequency`, `test_comms_line_builder_lists_
several_channels_for_one_frequency`, `test_comms_line_builder_drops_
radio_segment_with_no_preset_match`, `test_comms_line_builder_falls_
back_when_not_cleanly_splittable`, `test_comms_strips_models_own_
radio_channel_wording_before_splitting`, `test_comms_keeps_models_
wording_when_no_channel_resolves`, `test_comms_channel_resolved_from_
ownship_radio_presets`, `test_comms_data_shape_matches_the_table_
columns`, `test_nav_table_true_bearings`, `test_nav_table_legs_carry_
place_names_from_already_enriched_route`, `test_nav_table_and_friendly_
ground_mgrs_make_no_extra_describe_position_call`. Per the Implementer
role's test-impact check: grepped the test suite for every symbol this
round touches (`_split_comms_line`, `_nav_table`, `NavLeg`,
`from_mgrs`/`to_mgrs`) before starting; no test named by the task turned
out to be missing, and no file outside the two above references any of
these symbols.

### Checks (mission-interpreter, from the worktree root; `.venv`
symlinked to the main checkout's for the run, removed before committing)

- `ruff format --check src tests`: pass (1 file needed reformatting
  during dev -- a line-wrapped regex concatenation -- clean at the end).
- `ruff check src tests`: pass.
- `mypy src` (strict): pass, 48 source files, clean. One real finding
  fixed along the way: `purpose_text: str | None` couldn't be narrowed
  to `str` across the if/else that picks it, reporting a `union-attr`
  on the later `.strip()` -- restructured so both branches assign a
  plain `str` (an inner `chosen: str | None` carries the "nothing
  started with for" case instead), rather than silencing the error.
- `pytest tests -q`: 376 passed, 5 skipped (22 new/updated tests over
  the previous round's 354; all confirmed passing **by name** in
  unfiltered `-v` output, not via a `-k` filter).
- `.claude/scripts/fast-tests.sh mission-interpreter`: 231 passed, 3
  skipped.
- `node --check` on the extracted inline `<script>`: clean.

### Replayed against the real "Springfield" mission (read-only,
`python3 -I`, `build_pilot_brief_json` run directly against the stored
`understanding.json` at `fce7d9189fd43d94d589082fd5e61239ab1fbbd8dbdb60f7af4bd5d16af0ec15`
("SEE YOU, BEIRUT", Lebanon), no server, no re-run)

Comms:

```
Hajar-Ground - R-863 ch9 - for ground contact (122.350 MHz)
Hajar-Control - R-863 ch8 - for control contact (122.400 MHz)
Beirut Control - R-863 ch7 - for Beirut control contact (118.900 MHz)
Rayak-Control (call sign Almakfir) - R-863 ch6 - Rayak control contact (124.500 MHz)
Rayak-Ground - R-863 ch5 - for Rayak ground contact (124.550 MHz)
```

Every line in this mission's real comms text -- including the exact
line the bug report quoted -- now splits cleanly; none reaches the
fallback path. The Rayak-Control row matches the task's own worked
example exactly.

Navigation plan (`index | place_name | true_bearing_deg | distance_m | mgrs`):

```
0 | Wujah Al Hajar Air Base |  186.3° | 34018.1 m | None
1 | None                    |  232.8° | 15076.3 m | None
2 | None                    |   97.9° | 43740.1 m | None
3 | Rayak Air Base          |  None   | None      | 36S YC 76959 49750
```

Four rows from three legs, WP0 through WP3, last row's bearing/distance
blank as designed. `mgrs` is `None` for WP0-2: this stored reading
predates `from_mgrs` (it was produced before this round's schema
change, so those legs' JSON has no `from_mgrs` key at all) -- the same
"world-model build in use doesn't carry the field" degrade `to_mgrs`
already has, not a defect in this change. WP3's `mgrs` comes through
because it reads the *old* `to_mgrs` field, which this stored reading
does carry. A mission read freshly with this round's code would carry
`from_mgrs` on every leg and show all four rows populated.

### Notable Discoveries

1. **"Four-segment lines unchanged" and the Rayak line's stripped "for"
   turned out not to conflict, but only because of how the ambiguity
   is resolved.** The acceptance doc's two worked examples disagree on
   the surface ("for convoy support" keeps "for", "for Rayak control
   contact" loses it) unless the rule is read as: a sole purpose
   candidate is used verbatim (so a line with nothing else competing
   for the slot keeps whatever it says, "for" included), and the "for "
   marker is only a disambiguator -- consulted, and then stripped,
   only when there's more than one candidate to choose from. Implemented
   that reading and traced every existing test by hand against it before
   running anything, since getting this backwards would have silently
   changed the output of every single-segment-purpose line already in
   production. Flagging the interpretation rather than letting it pass
   as obvious.
2. **The stored "Springfield" reading has no `from_mgrs` key on any nav
   leg**, confirmed by `python3 -I` inspection of the raw JSON before
   writing the replay section above -- expected, since it predates this
   round's schema addition, but worth stating plainly rather than
   leaving a reader of the replay output to wonder why three of four
   rows show `mgrs: None` when the mission obviously has terrain data
   for them.

### Round 4 follow-up (2026-12-09): review-round4.md's two required fixes

**(1) Wingtip-only non-ATGM store (`weapon_short_names.py`).**
`_mi24_numbering` can legitimately return an empty rack-number list
(every editor hardpoint carrying the item is a wingtip, 1 or 6, neither
of which is in `_MI24_EDITOR_TO_RACK`) -- `loadout_display_items` didn't
guard that case and printed `"<item> (pylons )"`. Fixed by checking
`places_numbers` for emptiness before building the `"(label places)"`
suffix, falling back to the no-suffix path already used for an
unmapped pylon (`stations[index] is None`). Also rewrote the docstring
sentence that stated the now-false assumption ("presumed never to
occupy a wingtip") -- triggered by editing the code right next to it,
per this role's standing comment-pruning habit, not a separate sweep.
Added `test_loadout_display_items_mi24_wingtip_only_non_atgm_has_no_suffix`
(stations `[1]`, `[6]`, and `[1, 6]`, all `<CLEAN>`) -- the exact case
the review named plus its sibling wingtip.

**(2) Sole-candidate "call sign" segment (`pilot_brief_page.py`
`_split_comms_line`).** The old rule took the sole candidate between
name and frequency as the purpose unconditionally, so a line with only
one candidate and that candidate shaped `"call sign <X>"` (the real
CSAR reading's "Middle Zone Controller ... - call sign Volga - 119.700
MHz") put a callsign in the "What for" column. Fixed by classifying a
new `_COMMS_CALLSIGN_SEGMENT_RE`-shaped candidate as a name-fold
**before** candidate count is considered at all, consistent with this
round's own "classify by content, not position" principle -- it is now
pulled out of `candidates` into `extra_name_parts` first, and the
existing sole-candidate / multi-candidate "for " logic runs only on
what's left. When nothing is left (the Volga line: its only candidate
*was* the callsign), `purpose` is empty rather than the function
returning `None` and falling back -- the review's own "an empty purpose
is acceptable when the only candidate was a call sign." Guarded the
`None`-return so it still fires when candidates remain but none yields
a usable purpose (unchanged from before). Added
`test_comms_sole_candidate_call_sign_folds_into_name_not_purpose` (the
Volga line, through `build_pilot_brief_json`) and re-replayed both
`test_comms_splits_a_line_with_an_extra_segment_before_the_frequency`
(Rayak-Control, still passing) and the real CSAR/Springfield readings
below to confirm neither regressed.

**Optional item done**: `test_no_questions_flag_actually_skips_console_run`
in `test_player_intent_main.py` exercises `interpret()`'s real
`ask_questions=False` branch -- not a fake `interpret`, not a signature
check -- over the committed synthetic `.miz` fixture, with only the two
network seams (`WorldModelClient`, `OllamaClient`) replaced by minimal
local fakes; every other stage runs for real. `PlayerIntentConsole.run`
is monkeypatched on the class (it's a frozen dataclass, so an
instance-level patch would raise `FrozenInstanceError`) to raise if
called, so the test is not a tautology -- verified by temporarily
flipping `if ask_questions:` to `if True:` in `main.py`, confirming the
test fails for exactly that reason (`console.run must not be called
when ask_questions=False`), then restoring the file and checking its
sha256 against the pre-edit value.

**Full replay, both stored readings, through `build_pilot_brief_json`
directly (read-only, `python3 -I`, no server)** -- CSAR's Volga line is
now fixed, its other two comms lines (fallback-path, unrelated to this
fix) unchanged, and Springfield's Rayak-Control line unaffected:

```
=== CSAR ===
{'name': 'ATC Khmeimim Air Base - call sign Baikal - 118.500 MHz (name not given? frequency only; radio/channel numbers excluded) [R-863 ch10]', 'radio_channel': '', 'purpose': '', 'frequency': ''}
{'name': 'Middle Zone Controller (up to 75 km from airbase) (call sign Volga)', 'radio_channel': 'R-863 ch0, ch9', 'purpose': '', 'frequency': '119.700 MHz'}
{'name': 'Wingman - 119.700 MHz [R-863 ch0, R-863 ch9]', 'radio_channel': '', 'purpose': '', 'frequency': ''}

=== Springfield ===
{'name': 'Hajar-Ground', 'radio_channel': 'R-863 ch9', 'purpose': 'ground contact', 'frequency': '122.350 MHz'}
{'name': 'Hajar-Control', 'radio_channel': 'R-863 ch8', 'purpose': 'control contact', 'frequency': '122.400 MHz'}
{'name': 'Beirut Control', 'radio_channel': 'R-863 ch7', 'purpose': 'Beirut control contact', 'frequency': '118.900 MHz'}
{'name': 'Rayak-Control (call sign Almakfir)', 'radio_channel': 'R-863 ch6', 'purpose': 'Rayak control contact', 'frequency': '124.500 MHz'}
{'name': 'Rayak-Ground', 'radio_channel': 'R-863 ch5', 'purpose': 'Rayak ground contact', 'frequency': '124.550 MHz'}
```

CSAR's first and third comms lines still fall back (unsplittable --
"ATC Khmeimim..." carries an inline model aside the splitter correctly
declines to guess at, "Wingman..." names no purpose candidate at all);
both are pre-existing, unrelated to either required fix.

**Checks, run from inside `mission-interpreter/` using the main
checkout's `.venv` (none exists in this worktree):**
- `ruff format --check src tests`: 1 file needed reformatting
  (`test_miz_weapon_short_names.py`, the new wingtip-only test's long
  assert line) -- reformatted with `ruff format`, then clean.
- `ruff check src tests`: pass.
- `mypy src` (strict): pass, 48 source files, no issues.
- `pytest tests -q`: 379 passed, 5 skipped (376 passed, 5 skipped before
  this round's three new tests).
- `.claude/scripts/fast-tests.sh mission-interpreter`: could not run in
  this worktree (no `mission-interpreter/.venv` here, by the worktree
  setup itself) -- ran the full suite above instead, which is a
  superset.
