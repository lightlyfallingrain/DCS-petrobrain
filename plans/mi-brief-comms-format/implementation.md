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
