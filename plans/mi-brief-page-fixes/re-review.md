# Re-review of 37fc0956 (DCS World video game add-on)

Follow-up commit `37fc09563e60761c17cde52f2b5032b0a8d8fbf2` on
`feature/mi-brief-page-fixes`, on top of the earlier APPROVED tip `e9926ce5`
(`plans/mi-brief-page-fixes/review.md`). This worktree is not based on that
branch (`git merge-base --is-ancestor` fails both ways), so this is a new
file rather than an appended section — verification was done against an
isolated `git archive 37fc0956` snapshot, never against the checked-out
worktree at `/Users/sg/Code/DCS-petrobrain-brief-fixes`.

### Scope of this commit

Three review follow-ups plus a user-flagged duplicate, per
`plans/mi-brief-page-fixes/implementation.md`'s "Follow-up" section:

1. Strip the model's own "`<radio> radio, ch <n>`" wording from a `comms`
   line, but only when code resolved a channel for that line — plus a
   system-prompt tweak so a fresh run stops writing it.
2. One-line comment on `total_round_count`'s Mi-24P-only halving assumption.
3. `math.isfinite()` on the two radio-preset frequency reads in
   `miz/radio_presets.py::channels_for_frequency` and
   `schema/pilot_brief_page.py::_radio_presets_cockpit`.

### Checks run (isolated snapshot, mission-interpreter/.venv symlinked in
and removed after)

- `ruff format --check src tests` — clean.
- `ruff check src tests` — all checks passed.
- `mypy src` (strict) — clean, 48 source files.
- `pytest tests/test_miz_radio_presets.py tests/test_schema_pilot_brief_page.py`
  — 30 passed.
- `pytest tests -q` (full suite) — 343 passed, 5 skipped, matching the
  implementation log's own count.

### Strip-regex review (the three things asked for)

1. **Can't eat unrelated text.** Traced the match against the real Skala
   line: `", R-863 radio, ch 0"` is exactly the matched span (leading
   comma+space consumed, so no orphan comma is left behind), leaving
   `"... 127.5 MHz - FARP contact."` — matches the test. Checked the
   `"ch\.?\s*\d+"` tail specifically against the word "channel" (model
   prose elsewhere writes "channel 9"): after matching literal `"ch"`,
   the optional `\.?` and `\s*` both match zero-width, then `\d+` must
   match the very next character, which is `"a"` in "channel" — no
   match. So a channel number written as English prose ("channel 9")
   is never eaten, only the specific "radio, ch N" shorthand is.
2. **Model/code channel disagreement.** The regex strips the model's
   wording whenever `channels` resolved for *some* frequency in the line,
   regardless of what number the model wrote after "ch" — it does not
   require the model's number to match code's. That is the right call:
   code's own `[R-863 ch0]`-style tag is the one source of truth either
   way, and leaving a contradicting model claim in `text` next to the
   correct tag would be worse than removing it. Confirmed by reading the
   condition (`text = _MODEL_RADIO_CHANNEL_RE.sub("", line) if channels
   else line`) — it is gated on "a channel resolved for this line" only.
3. **One residual edge case, not exercised by either new test:** the gate
   is per-*line*, not per-*frequency*. A line naming two frequencies where
   only one resolves a preset would still have the *other* frequency's
   (unresolved) "radio, ch n" wording stripped, since `channels` is
   non-empty for the line as a whole. `implementation.md` names this as a
   deliberate simplification ("a line whose frequency resolves no preset
   is left untouched" — true only when *no* frequency in the line
   resolves), not an oversight, and every real comms line seen so far
   names one contact/frequency. Logging as an **optional refinement**:
   worth a comment or a narrower per-frequency match if a line with two
   frequencies and mixed resolution ever shows up in a real mission.

### Other findings

- **`math.isfinite` additions** are correctly placed at both the
  `freq == frequency_mhz` comparison (where `inf == inf` would otherwise
  wrongly match, confirmed in the implementation log as an actually-run
  counterfactual, not assumed) and the unconditional append in
  `_radio_presets_cockpit`. Matches the sibling pattern in
  `briefing_facts._finite_or_none` / `miz.reader._finite_float`. Required
  fix from the earlier review — satisfied.
- **Synth prompt tweak does not weaken the verbatim-number check.** Traced
  `synth/synthesize.py`'s `_filter_unverified` — it checks every number in
  a `comms`/`ndbs` line against the set of numbers literally present in
  the source text sent to the model, independent of whether that number
  is a frequency or a channel digit. The prompt change only tells the
  model not to *write* the radio name/channel; it does not touch this
  check, and nothing about the check's own logic changed in this diff.
- **ATGM-halving comment** (`weapon_short_names.py::total_round_count`) is
  the reviewer's own wording carried over, names the Mi-24P two-pylon
  assumption, a concrete counter-example (`{CHAP_8x9M120_Ataka_V}` on a
  different airframe), and why it's safe today (ownship is always Mi-24P,
  the sole call site is ownship's own loadout). Accurate, no overclaim.
- **Minor, optional:** `_MODEL_RADIO_CHANNEL_RE`'s comment calls
  `miz.radio_presets.ZERO_BASED_RADIOS` "the closed set of radios this
  project models." That's true only by coincidence today —
  `ZERO_BASED_RADIOS` is semantically "radios whose channel numbering is
  offset by one," and it happens to equal `COCKPIT_RADIOS`'s full value
  set because both modeled radios (R-863, R-828) are zero-based. If a
  third, non-zero-based radio is ever added to `COCKPIT_RADIOS`, this
  regex would silently stop recognizing its name in model prose (the
  strip would just never fire for it — not a crash, not a wrong answer,
  just a missed duplicate). No test pins this coupling either way.
  Suggest deriving the regex's name set from `COCKPIT_RADIOS.values()`
  instead, or at least correcting the comment's claim — optional, since
  it changes nothing for either radio that exists today.
- No comment-pruning concerns: the diff only adds comments (the dated
  "Sane values, always" notes and the ATGM-halving note); nothing durable
  was removed.
- No tuning-mechanism concern: none of the three changes alter what
  Petrovich says, sees, or waits on — mission-interpreter is offline/
  pre-mission tooling outside body-layer, where the tuning loader does
  not exist anyway.
- No vocabulary-table concern: no voice command or slot word is touched.
- New files: none; all changes are to existing tracked files plus test
  additions, already staged on `feature/mi-brief-page-fixes` per the
  implementation log.

### Verdict

APPROVED

### Review Confidence

Full read — diff, both touched modules' surrounding code, the prompt and
its verbatim-number check, and all checks (format/lint/type/targeted
tests/full suite) run against an isolated snapshot of the commit under
review.
