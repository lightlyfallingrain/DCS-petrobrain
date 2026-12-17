# BL-B166 — implementation

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

Performed inline by the main loop under `/non-agentic-workflow` (2026-12-17). Branch
`feature/bl-b166-command-repair`; Stage 0 `6b074b25`, Stage 1 `e946dfa3`, Stage 2 `41b688aa`,
Stage 3 `99e58b8b`.

### Implementation Summary

- **Stage 0 (Amendment 1 REVISED)** — one resolver, `vocabulary.resolve_digit_word`: numeral →
  digit word → `DIGIT_SOUND_ALIKES` table → sound-key fallback (floor 0.8, lead 0.2). Used by every
  numeric slot consumer and the legacy bearing/clock/range readers. Never reads the pattern's next
  word (`stop`, via `_lead_words`), a real number word ("seventy"), or a 1–2 letter word. Number
  phrases gain "X thousand" and "X thousand Y hundred". `digit_hazards()` lists any word a rule
  lets follow a numeric slot that sounds like a digit; `PUT /rules` returns them as `warnings`
  and body-layer prints a "RULE DIGIT HAZARD (loaded)" banner.
- **Stage 1** — `align_pattern()` (bounded backtracking, optionals expanded) and `likely_match()`:
  for holdable rules (≥ 3 values) with no exact match, fixed words may be substituted, dropped or
  preceded by one extra word (budget 1, ≥ 2 heard); values consume exactly as before; a value-like
  word is never discarded; no extra word after a value.
- **Stage 2** — `partial_match()` and `continuation_matches()` on `MatchResult`, carried on the
  poll row only when present. Both require every fixed word / word-set heard at ≥
  `REPAIR_WORD_FLOOR` 0.75; a partial must have heard its opening element; two rules fitting
  equally → no partial.
- **Stage 3** — `belief/voice_repair.py` (pure: parse types, `choose_continuation`,
  `merge_attempts`, `render_repair_ask`, tunables, `NEVER_GUESS_TOKENS`); `CrewConsole.
  _handle_repair` / `_open_repair` / `_apply_merge` / `_ask_repair`, `_pending_repair`,
  `LastSpokenMessage.repair` + `_print(repair=)` for the say-again re-arm; `body._parse_partial` /
  `_parse_continuations` at the wire.

### Accepted user decisions

| U | Decision | Built |
|---|---|---|
| U1 | likely-template match acts like exact, + Amendment 1 (sound-alike digits) | Stage 1 `likely_match` → ordinary `MatchResult`, ordinary bands; Stage 0 resolver |
| U2 | max 2 asks | `REPAIR_MAX_ASKS` = 2 (tunable 1–4); `_handle_repair` gives "Say again?" and drops past it |
| U3 | holdable = ≥ 3 values, derived, generic | `rule_patterns.is_holdable` / `HOLDABLE_MIN_VALUES`; tests use a made-up non-mark `orbit_point` rule |
| U4 | bare "cancel", "disregard", "never mind" drop only the hold | `_is_bare_cancel` + `cancel_nevermind` branch → "Copy.", nothing dispatched |

### Files Changed

- `audio-adapter/src/vocabulary.py` — `DIGIT_SOUND_ALIKES`, sound key, `resolve_digit_word`;
  `parse_bearing`/`parse_clock`/`parse_range_km` use it.
- `audio-adapter/src/rule_patterns.py` — consumers take `stop`; `_lead_words`; thousands;
  `_resolve_word_set` refuses to fuzz a digit into a word-set; aligner, `likely_match`,
  `partial_match`, `continuation_matches`, `digit_hazards`, `is_holdable`.
- `audio-adapter/src/command_matcher.py` — `_match_rules` falls back to `likely_match`;
  `match_transcript` wraps `_match_transcript_core` and attaches `partial`/`continuations`.
- `audio-adapter/src/transcript_queue.py`, `server.py` — carry both; `PUT /rules` `warnings`.
- `body-layer/src/belief/voice_repair.py` (new), `belief/crew_console.py`, `body.py`,
  `belief/audio_client.py` (`PutRulesResult.warnings`), `config/defaults.toml` (regenerated).

Pruned: 1 comment block in `rule_patterns.py` (the `_DIGIT_WORD_HOMOPHONES` block — the table moved,
the December measurement kept and re-pointed at the sound key); the D14 "thousand is out of scope"
sentence in `_consume_number_word_phrase`.

### Tests Added

- `audio-adapter/tests/test_digit_sound_alikes.py` (61) — resolver yes/no tables from the
  measurement, every numeric slot, stop words, hundreds/thousands, "thirty" kept, legacy readers,
  hazards incl. the shipped Lua rule files read as text (none found).
- `audio-adapter/tests/test_likely_template.py` (17) — logged mis-hearings, non-mark rule, values
  never guessed (digit→letter, stray digit, trailing word, two misses), cost < 50 ms per call.
- `audio-adapter/tests/test_repair_partial.py` (16) — partial label/lead/garbled for both forms and
  a short rule; no partial on ties, loose words, missing opening; user's three snail replies and
  "bearing 3 1 5" as continuations; wire row.
- `body-layer/tests/test_voice_repair.py` (26) — pure choice/merge/wording; every arrow of the
  hold diagram; never-guess, low confidence, short rule; log row; wire boundary incl. NaN/±inf.

### Checks

- audio-adapter: ruff format/check pass, mypy pass, full suite 765 passed / 2 skipped.
- body-layer: ruff format/check pass, mypy pass, fast set 3326 passed / 4 xfailed.

### Notable Discoveries

- `_DIGIT_WORD_HOMOPHONES` already held most of the sound-alikes; the legacy bearing reader and the
  number-phrase path never used it.
- **Pre-existing value guess fixed**: `_resolve_word_set` fuzzed "five" to IRSA "mike" at the 0.5
  floor — an exact-path match could set a wrong snail letter. Now a digit is never fuzzed into a
  word-set. IRSA fuzz at 0.5 is otherwise still loose ("bearing"/"tango" 0.5); repairs use 0.75.
- **Trade-off to watch**: a free sentence opening with a short command's word ("altitude is
  fine") now yields a partial → "Say again altitude." rather than falling through.
- **Behaviour-affecting constants outside body-layer** (no tuning loader there, declared as
  `Final` literals and flagged): `DIGIT_SOUND_KEY_FLOOR`/`_MARGIN`, `LIKELY_MAX_LITERAL_MISSES`,
  `LIKELY_MIN_LITERALS_HEARD`, `HOLDABLE_MIN_VALUES`, `REPAIR_WORD_FLOOR`.
- **Cross-key coupling**: `REPAIR_HEARD_BUFFER_S` compensates for `SPEECH_RATE_WPS` (callouts) —
  stated in its rendered first sentence. Not guarded.
- `"Copy."` for a dropped hold is a main-loop wording choice (the user specified the behaviour,
  not the words).
- Two existing tests pinned the old wire shape / `handle_transcript` signature; resolved by sending
  the new fields only when present, not by editing the tests.

### Review round 1 fixes (2026-12-17)

1. `_apply_merge`: a completing reply in the `say_again` band keeps the hold and re-asks (counted),
   test `test_faint_completing_reply_keeps_the_hold`.
2. Restored the bench measurement ("altitude 3 **to** 0 radar" -> 320, ×3) in
   `vocabulary.DIGIT_SOUND_ALIKES`'s comment.
3. Restored D14's "thousand out of scope" sentence, marked superseded by BL-B166.
4. Test `test_merge_into_confirm_band_carries_merged_slots` (co-moving row).
5. Round 2: the faint-reply check moved to the top of `_apply_merge`, so a faint *partial* fill
   is not stored either; test `test_faint_partial_reply_fills_nothing`.

### Amendment 2 — IRSA by sound (2026-12-17, `31dbd6d5`)

`rule_patterns.resolve_irsa` (exact → two-word forms → `IRSA_SOUND_ALIKES` → sound key ≥ 0.8 /
0.2 lead, never a digit, never a `stop` word) replaces `_resolve_word_set`'s 0.5 spelling fuzz for
IRSA word-sets in `_match_elements` and the aligner; `_could_be_value` treats a sound-alike letter
as a value. Directive word-sets unchanged. Tests: `audio-adapter/tests/test_irsa_sound_alikes.py`
(29). Adapter suite 794 passed. New behaviour-affecting adapter literals (flagged, no loader):
`IRSA_SOUND_KEY_FLOOR`, `IRSA_SOUND_KEY_MARGIN`.

### DoD-found fix (2026-12-17)

Running the flight card's phrases through the real shipped rules showed *"turn heading banana"*
got no partial: it tied with `turn <left|right> [<degrees>]` on fixed words heard (1 each).
`partial_match` now ranks by fixed words **plus kept values** heard (`turn_heading` heard "turn"
as its verb value too) → *"Say again heading."*. Test `test_more_heard_wins_the_tie`. Known
wording quirk left as is: *"turn banana"* → *"Say again turn."*
