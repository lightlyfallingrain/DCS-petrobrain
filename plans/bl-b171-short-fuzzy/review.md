# BL-B171 — review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

**Self-review.** Reviewer role performed inline by the main loop that wrote the code
(`/non-agentic-workflow`). Mitigation: worked from `git diff main..HEAD` and the plan as written, the
checklist item by item, and probes run against the branch rather than recollection. The independent
read a fresh agent gives is missing.

### Review Summary

Scope matches plan + Amendment 1, with six departures, each recorded in `implementation.md` with
the measurement that forced it (anchor exact-only; slotted phrases out of templates; synonym rival;
multi-word reply is a new command; `match_step` not in equality; legacy fuzz reported as `exact`).
All three strengthen the plan's own must-not-act list rather than widen behaviour.

Checklist:
- **Ledger** (`accepted-items-ledger.sh`): U1, U2, U3 each "built", with the named test. ✓
- **Player-facing correctness**: walked the Co-moving table against `_handle_clarification` /
  `_open_clarification` — ask → answer, other command, unrecognised, addressed, disregard, expiry,
  "say again" re-ask, BL-15 refusal (returns before the block; hold untouched), one question at a
  time. Each arrow has a test in `test_voice_clarify.py`. The window is read **after** `_print`
  budgets the ask (heard-time semantics, as BL-B166). ✓
- **Boundary floats**: none new on the wire (`alternatives` strings/ints, `match_step` closed set);
  parse is all-or-nothing with tests for oversize, junk, wrong count. ✓
- **Tuning**: `CLARIFY_WORD_FLOOR` through `tuning.real`; rendered `defaults.toml` line read — first
  sentence says what it does and the dangerous direction. Audio-adapter constants
  (`LIKELY_SHORT_FLOOR`, `SOUND_PHRASE_FLOOR`, `HOUR_GUESS_MARGIN`) are bare `Final`s with a "no
  loader in this subproject" note — correct per the rule. `LIKELY_SHORT_FLOOR == MATCH_FLOOR` pinned
  by a test (duplicated value, circular import). ✓
- **Vocabulary vs prompt**: "them" lands in `REFERENT_WORDS`, read by `recognised_words()`; prompt
  measured 220/220 tokens with the real model vocabulary. The clarify reply words are existing
  command words. ✓
- **Sane values**: no new aircraft-control path. "hold altitude one" → 1 m is pre-existing
  (identical to exact "altitude one"); noted in `implementation.md`, not widened. ✓
- **Pinned tests changed**: two, both by user decision / planned additive field, named in
  `implementation.md`. ✓
- **Comments**: the two rewritten blocks (`_match_rules` likely loop, `likely_match` docstring) lost
  no date, quote or measurement. ✓
- Checks: both subprojects ruff format/check, mypy, fast set — pass.

Probes on the branch (beyond the tests): `"stop the clock"`, `"around the clock"`, `"skin o
clock"` → "Say again clock." (a short partial: a narrower say-again, never an action); first missed
transcript cost 81 ms because templates were built lazily.

### Required Fixes

None.

### Optional Refinements

- **Templates built at import** (applied in this review loop): the lazy build put ~80 ms on the
  first missed transcript in flight; now built at module import (+~80 ms at adapter start,
  first miss 2 ms). Re-checked: ruff, mypy, 888 passed.
- `_rule_alternatives` passes a `dict` slot (`speed_target`) through, which body-layer's
  `_scalar_slots` rejects → the whole alternatives list is dropped and today's confirm runs. Safe
  failure; only matters if two speed rules ever tie. Not fixed.
- The "say again clock" partial names the family by its first token (`scan_clock_8`) in the speech
  log's `rule`; cosmetic.
- A target-choice question opened from a non-voice path (F10) while a clarification is open would
  coexist until the next transcript, which clears the clarification first. Not reachable by voice.

### Verdict

APPROVED

### Review Confidence

Full read of the source diff (adapter `command_matcher`, `rule_patterns`, `vocabulary`,
`transcript_queue`, `server`; body-layer `voice_clarify`, `crew_console`, `body`); tests read for
meaning, not only run. Self-review caveat above.

### Re-review — security change request (segment 3)

Fix: `normalize_for_match` NFKC-folds before lowercasing. Checked: typographic apostrophe in
"o’clock" is untouched by NFKC (the variant table still folds it); fullwidth/superscript/circled
digits become ASCII; no existing test changed; full audio-adapter suite 892 passed, ruff/mypy clean.
New test `test_unicode_digits_never_raise`. **APPROVED.**
