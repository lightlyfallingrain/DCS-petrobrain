### Review Summary

Reviewed `feature/mi-brief-comms-format` (tip `b280452f`, base `56e23d56`) against
`docs/acceptance/2026-12-08-brief-comms-feedback.md` and `plans/mi-brief-comms-format/
implementation.md`. No `plan.md` with `U<n>` decisions exists for this item (it is a direct
flight-feedback fix pass, not an Architect-planned feature), so the accepted-items-ledger script
does not apply; the acceptance doc's three items (whole-number frequency parsing, comms-line
reformat, friendly-ground table) were read by hand and checked against the diff and rendered
output in `implementation.md`.

Two commits: the main fix pass, plus a same-branch follow-up that fixed an order-of-operations bug
(strip model wording *before* trying the split, not only in the fallback) found against the real
CSAR mission's own comms line. Both were reviewed together as one unit of work.

**Checks run from inside the snapshot's `mission-interpreter/` (after fast-forwarding this
worktree's branch to the tip, since HEAD was a strict ancestor with a clean tree):**
`ruff format --check` clean, `ruff check` clean, `mypy src` (strict) clean on 48 files, full
`pytest tests -q` 353 passed / 5 skipped, `fast-tests.sh mission-interpreter` 37 passed.

**`_FREQUENCY_RE` (`\b\d+(?:\.\d+)?(?=\s?MHz\b)`) probed directly** against the cases named in the
task (see Optional Refinements for the one real gap found: comma-decimal). Lowercase `mhz` and
no-space `124.550MHz` both match correctly (`re.IGNORECASE`, `\s?` is optional). The routing change
(a line gaining a frequency now stays in Comms via `_split_comms.​_FREQUENCY_RE.search`) is correct
per the acceptance doc's own worked examples — confirmed against both stored missions'
rendered output in `implementation.md`, not just the diff.

**Code facts win over model text**: `_split_comms_line` always resolves the radio/channel via
`channels_for_frequency` (the mission file's own presets), never the model's claimed radio name;
the model's band word is dropped once a radio is shown. Matches the project's "file over prose"
invariant.

**`radio_channels: []` on split lines**: grepped every consumer (`static/index.html`,
`tests/`) — the only consumer is `renderComms`'s tag-append, which checks `.length` before
appending, so an empty list on a split line (whose radio/channel is already embedded in `text`)
correctly produces no double-tagging. No other caller, Python or JS, reads this field.

**Stored readings render** (`implementation.md`'s read-only re-render against both stored
`understanding.json` missions, `python3 -I`, no server) — exact text confirmed against the
acceptance doc's own worked numbers (124/133/28 MHz → correct channel groupings, multi-channel
case `R-863 ch5, ch18` present).

### Required Fixes

- **Durable citation dropped from `_FREQUENCY_RE`'s comment, not relocated.** The removed line
  `(required fix, `plans/mi-brief-prose/plan.md`'s review-stages4-6.md: "channel numbers on the
  page come from code, not the model")` is a dated citation with a verbatim quote — exactly the
  kind of line the comment-pruning rule requires to survive, superseded-and-marked rather than
  deleted, even though the regex mechanism changed. Checked the rest of the file and
  `miz/radio_presets.py`: the adjacent "file over prose" / `review-stages4-6.md` citation survived
  intact on `_comms_item_fallback`'s docstring (relocated from the old `_comms_item`) and on
  `radio_presets.py`'s module docstring, but the exact phrase quoted on `_FREQUENCY_RE` itself —
  "channel numbers on the page come from code, not the model" — is gone from the codebase
  entirely (`grep -rn "channel numbers on the page come from code" src/` returns nothing). Restore
  that line on `_FREQUENCY_RE`'s comment (or note there that it is carried by the sibling
  citations, if the author judges the sibling wording already covers it) rather than leaving the
  regex's new comment with no trace that this exact guarantee was once stated and reviewed.

### Optional Refinements

- **Comma-decimal frequency ("124,5 MHz") is a partial false match, not a clean miss** — `findall`
  returns `['5']` (matches only the fragment after the comma), which then fails
  `_COMMS_FREQ_SEGMENT_RE`'s full-segment match and falls to `_comms_item_fallback`, where
  `channels_for_frequency(presets, unit_type, 5.0)` will not resolve any real R-863/828 channel (no
  radio preset lives at 5 MHz), so in practice this degrades to "no channel resolved," not a wrong
  channel. Mitigated further upstream: `synth/synthesize.py`'s per-line numeric verification
  (`_NUMBER_RE`, period-decimal) would also tend to drop a comma-formatted model line before it
  ever reaches this parser, since "124" and "5" individually rarely both appear in the period-
  decimal source text. Given the project's own stated convention (frequencies are always written
  with a decimal point in this project's data — the original `_FREQUENCY_RE` docstring, see the
  required fix above), this is a low-probability, already-softly-mitigated edge case, not a
  blocker. Worth a one-line regex test if anyone wants to pin the current (benign) degradation
  behaviour, but not required for this fix.
- **Double space before "MHz"** (`"124.550  MHz"`) does not match — `\s?` only allows one
  whitespace character. No evidence this occurs in practice (model output and stored mission data
  both use single spaces in every sample seen), so not required, but the lookahead could use `\s*`
  instead of `\s?` for a cheap extra margin if the author wants to close it preemptively.
- No regex-level unit tests exist for the lowercase-`mhz` / no-space / comma-decimal cases
  specifically (the existing 28 tests cover the feature's behaviour end-to-end, which is the right
  level, but a few bare `_FREQUENCY_RE.findall` assertions would make the edge-case behaviour
  explicit and pin it against regression).

### Verdict
APPROVED WITH MINOR FIXES

### Review Confidence
Full read — diff read in full, both affected files (`pilot_brief_page.py`, `static/index.html`)
read in context, regex probed directly against the task's named edge cases plus comma-decimal and
double-space variants, every `radio_channels` consumer grepped, all format/lint/type/test commands
run from inside the mission-interpreter subproject (not the repo root), both stored-mission
renderings in `implementation.md` cross-checked against the acceptance doc's worked numbers. No
`plan.md`/`U<n>` ledger applies to this item (flight-feedback fix pass, not an Architect plan).

---

### Re-review of 68c0b8f1

Re-reviewed commit `68c0b8f1` (Round 3, on top of this review's own `c483447d`), against
`docs/acceptance/2026-12-08-brief-comms-feedback.md`'s new line ("format comms list into table as
well") and `plans/mi-brief-comms-format/implementation.md`'s "Round 3" log. First action confirmed
HEAD (`56e23d56`) was a strict ancestor of `68c0b8f1` with a clean tree; fast-forwarded this
worktree's branch rather than merging.

**Required fix restored, and strengthened, not just relocated.** `_FREQUENCY_RE`'s comment now
carries both the original citation (`plans/mi-brief-prose/plan.md`'s review-stages4-6.md, "channel
numbers on the page come from code, not the model") verbatim, and a new sentence tying that
guarantee explicitly to the now-widened regex: the frequency is only ever looked up against the
mission file's own presets, never taken as a channel number from the model's prose. `grep -rn
"channel numbers on the page come from code" src/` now finds it again. The optional refinement from
Round 2 (`\s?` → `\s*` on the MHz lookahead) was also taken, as noted in the log.

**JSON shape change has no orphaned consumer.** `comms` items moved from `{"text",
"radio_channels"}` to `{"name", "radio_channel", "purpose", "frequency"}`. Grepped for
`radio_channels` and for any other reader of brief/briefing JSON across `body-layer`,
`aircraft-layer`, `world-model`, and for a `/brief` HTTP route anywhere in the repo — the only hits
are this feature's own source/tests, an unrelated TSV column name, and an unrelated research note.
`static/index.html`'s `renderComms` is the sole consumer and was updated in the same commit to read
the four fields directly, with no client-side re-parsing left (matches the acceptance line's own
"put the split pieces into the page JSON as fields rather than re-parsing text in the browser").

**Fallback path loses no text.** `_comms_item_fallback` now puts the whole line — model wording
stripped, resolved `"[<radio> ch<n>]"` tag appended exactly as the previous `text` field did — into
the row's own `name` column, leaving `radio_channel`/`purpose`/`frequency` empty rather than guessed
at. This is the "(or sits in the name column)" option the task named as acceptable, and the tests
(`test_comms_line_builder_falls_back_when_not_cleanly_splittable`,
`test_comms_keeps_models_wording_when_no_channel_resolves`) confirm the full text, including the
appended tag, survives verbatim in `name`.

**Table matches existing styling.** `renderComms`'s new `<table>` uses the same bare `el("table")` /
`<th>`/`<td>` construction and `"—"` empty-cell convention as `renderAlliedOperations`'s own table
elsewhere in `index.html` — no new CSS, no new rendering idiom introduced.

**Checks**, run from inside `mission-interpreter/` (`.venv` symlinked in for the run, removed
after): `ruff format --check src tests` clean, `ruff check src tests` clean, `mypy src` (strict)
clean on 48 files, full `pytest tests -q` 354 passed / 5 skipped, `fast-tests.sh mission-interpreter`
38 passed. All match `implementation.md`'s own figures.

**Tests**: ten existing comms tests updated for the shape change (not behaviour — same inputs,
same split/fallback outcomes, reshaped assertions), plus one new test
(`test_comms_data_shape_matches_the_table_columns`) pinning the four-field shape against the task's
own worked example (`Sarukh-Control` / `R-863 ch5, ch18` / `control frequency` / `124 MHz`).
Meaningful, not decorative — each asserts the full row, not just presence.

#### Verdict
APPROVED

No new required fixes or optional refinements from this round. Security was not run this round per
instruction (runs once before merge, covering the whole branch).

#### Review Confidence
Full read — diff read in full (`pilot_brief_page.py`, `static/index.html`, test file), required fix
confirmed restored and strengthened, JSON-shape-change blast radius grepped across every subproject
and confirmed to have exactly one consumer (already updated), fallback text-preservation confirmed
against two tests, table styling confirmed consistent with existing code, all format/lint/type/test
commands run myself from inside the mission-interpreter subproject and cross-checked against
`implementation.md`'s reported figures.
