### Review Summary

Round 6 of `feature/mi-brief-comms-format` (mission-interpreter). Worktree fast-forwarded to tip
`ce8a359f` (HEAD was `56e23d56`, a strict ancestor; clean tree). Scope:
`git diff 9f266dd0..ce8a359f -- mission-interpreter` (commits `cc055342` em-dash fix, `ce8a359f`
nav/comms rewrite) -- confirmed by `--stat`: only `src/schema/pilot_brief_page.py`,
`static/index.html`, and `tests/test_schema_pilot_brief_page.py` touched, matching the task's
stated scope exactly.

Checked against the user's own words in `docs/acceptance/2026-12-08-brief-comms-feedback.md`
(2026-12-09 sections) and my own round-5 report (`review-round5.md`, which found the em-dash gap
`cc055342` fixes here).

1. **`_nav_table`**: now one row per waypoint with the row's CRS/DIST being the leg *arriving* at
   that waypoint, WP0 left blank -- matches the user's words verbatim ("each line has course and
   distance to *that* waypoint ... WP0 will always have empty course and distance since it is the
   starting point"). Verified by replaying `build_pilot_brief_json` against all 11 real stored
   missions in `~/dcs-petrobrain-mission-readings/*/understanding.json` through both the old
   (`9f266dd0`) and new (`ce8a359f`) code side by side: every mission's nav_table shows exactly the
   expected shift -- WP0's `distance_m`/`true_bearing_deg` go from a real value to `null`, and every
   later row's values shift down by one leg. No other field changed.
2. **`_split_comms_line` rewritten, anchored on `_COMMS_FREQ_ANCHOR_RE`'s single "<n> MHz"** instead
   of separators. Replayed the exact mission the user's "radio channel change did not work" report
   names (`861952c3cc41...`, comma + em-dash punctuation, as it exists on disk today): all four
   comms lines now split correctly, e.g. `'VHF ATC Khmeimim Air Base, call sign Baikal, 118.500
   MHz — contact for air base control.'` -> `{'name': 'ATC Khmeimim Air Base (call sign Baikal)',
   'radio_channel': 'R-863 ch10', 'purpose': 'contact for air base control', 'frequency': '118.500
   MHz'}`. This is the regression this round exists to fix, and it is fixed.
3. Dead-code check: every regex constant in the file (`_COMMS_FREQ_ANCHOR_RE`,
   `_COMMS_DASH_SEP_RE`, `_COMMS_COMMA_SEP_RE`, `_COMMS_ANY_SEP_RE`, `_COMMS_CALLSIGN_PIECE_RE`,
   `_COMMS_RADIO_CLAIM_PIECE_RE`, etc.) is referenced at least once outside its own definition --
   the old separator-based machinery (`_COMMS_SEGMENT_SEP_RE`, `_COMMS_FREQ_SEGMENT_RE`,
   `_COMMS_CALLSIGN_SEGMENT_RE`, `_COMMS_FREQ_COLON_RE`) is fully gone, not left dangling.
4. ReDoS probe on the new patterns (`_COMMS_DASH_SEP_RE`, `_COMMS_ANY_SEP_RE`,
   `_COMMS_FREQ_ANCHOR_RE`) and `_top_level_spans`' paren-counting: realistic comms-line-shaped
   input (long names, normal single-space text, adversarial alternating word/50-space runs up to
   15k chars) all resolved in single-digit milliseconds. A string of several thousand *consecutive*
   bare spaces with no other character does trigger quadratic backtracking in `_COMMS_DASH_SEP_RE`/
   `_COMMS_ANY_SEP_RE` (measured ~4x time per 2x length -- confirmed O(n^2), not exponential) --
   see Optional Refinements; this input shape cannot arise from a real comms line (model-synthesized
   short sentences) and the field is not on a network-facing trust boundary, so it is not a blocker.

Checks run (from inside `mission-interpreter/`, main checkout's `.venv`): `ruff format --check src
tests` clean, `ruff check src tests` clean, `mypy src` (strict) clean -- 48 files, `pytest tests -q`
-- 390 passed, 5 skipped.

### Required Fixes

1. **`_split_comms_line`'s own docstring (line 369) cites a regex that does not exist.** It reads
   "split on top-level separators (`_COMMS_NAME_SEP_RE`, outside parentheses)" -- there is no
   `_COMMS_NAME_SEP_RE` anywhere in this file (grepped: the one hit is this docstring line itself).
   The actual name-side split is `_comms_name_side`'s own two-level walk over `_COMMS_DASH_SEP_RE`
   then `_COMMS_COMMA_SEP_RE`. This is new prose in this diff, describing code that was rewritten
   out from under it -- not an inherited staleness. Low severity (purely descriptive, no behaviour
   impact) but it directly misleads the next reader of the function it sits in, which is exactly
   where this review's checklist asks to look. Fix: replace `` `_COMMS_NAME_SEP_RE` `` with the two
   real names, or drop the backticked reference and describe the two-pass dash/comma split in
   prose.

### Optional Refinements

- **The pre-split strip in `_comms_item`** (`_MODEL_RADIO_PAREN_RE.sub(...,
  _MODEL_RADIO_CHANNEL_RE.sub("", line))`, run before `_split_comms_line` whenever a channel
  resolves) now appears to duplicate `_comms_purpose_side`'s own `drop_radio_claims` piece-level
  stripping. Verified directly: calling `_split_comms_line` on the FARP/Skala line's raw,
  *unstripped* text (bypassing the pre-strip entirely) produces the identical result the full
  `_comms_item` path produces. The pre-strip is still load-bearing for `_comms_item_fallback`'s
  unsplit path, so it is not dead code, but on the split path it looks like leftover machinery from
  before the frequency-anchor rewrite. Not a blocker -- both mechanisms currently agree on every
  case tested -- but worth a look next time this function is touched, since two mechanisms doing
  the same job is exactly the kind of thing that silently diverges on a future edge case.
- **`implementation.md` has no section for either commit in this round's scope** (`cc055342`,
  `ce8a359f`) -- same gap flagged as optional in round 5 (that round's own three commits also went
  unrecorded). The convention every earlier round kept (a dated section with its own replay output
  and check results) is what made round 5's required-fix verification cheap; this review had to
  re-derive the real-mission replay from scratch for the same reason. Still not a blocker -- the
  commit messages and diff were sufficient -- but the gap is now three commits wide.
- **Quadratic-but-not-exponential backtracking on a long run of bare whitespace** in
  `_COMMS_DASH_SEP_RE`/`_COMMS_ANY_SEP_RE` (see Review Summary item 4). If comms-line length is ever
  bounded from an actually untrusted source this would be worth a length guard or an atomic-group
  rewrite; for model-synthesized narrative text of normal sentence length it is not a practical
  concern today.

### Verdict

APPROVED WITH MINOR FIXES -- one required fix (a one-line docstring correction, no behaviour
change), otherwise clean: both of the user's 2026-12-09 reports (nav-table leg direction, comma/
em-dash comms punctuation) are fixed and verified against real stored mission data as it exists on
disk today, scope matches the stated diff exactly, no tests were deleted (only four expectation
updates, matching the intended fallback-to-split behaviour change, plus two new tests), and all
mechanical checks pass.

### Review Confidence

Full read of the in-scope diff (`pilot_brief_page.py`, `static/index.html`, and the test file).
Mutation/replay performed directly against all 11 real stored missions under
`~/dcs-petrobrain-mission-readings/`, comparing old (`9f266dd0`) vs. new (`ce8a359f`) code
side-by-side for `comms`, `nav_table`, and `navaids` on every one -- not just the mission the
feedback doc names. ReDoS-probed the new regex patterns with both realistic and adversarial inputs.
Did not re-verify anything outside the stated two-commit scope (the earlier rounds' commits were
reviewed in `review-round4.md`/`review-round5.md`).
