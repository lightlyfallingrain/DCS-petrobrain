# BL-B171 — implementation

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

Implementer role performed inline by the main loop (`/non-agentic-workflow`), branch
`feature/bl-b171-short-fuzzy`, plan `plan.md` + Amendment 1. Commits `6f25519e`..`050b3f66`.

## What was built, by stage

| Stage | Where | What |
|---|---|---|
| 1 "them" | `audio-adapter/src/vocabulary.py` | `REFERENT_WORDS` += "them". "mark them" → `mark_target {referent}` (was `mark_here`, 0.75). Whisper prompt 219 → **220 tokens** (budget 220), nothing further left out. |
| 2 likely rules | `rule_patterns.likely_match` | Every rule; short ones need 1 fixed word heard and ratio ≥ `LIKELY_SHORT_FLOOR` (0.6 = `MATCH_FLOOR`). |
| 3 sound | `command_matcher._sound_phrase_match`, `rank_sound_candidates`; `vocabulary.sound_key` (public rename), `consonant_skeleton` | Phrase templates (clock hour → `<hour>`), word-aligned sound score, hour by step 1 then skeleton guess (`HOUR_GUESS_MARGIN` 0.1), "say again clock" partial when unreadable. |
| 4 clarification | `body-layer/src/belief/voice_clarify.py` (new, pure), `crew_console` | `PendingClarification`; "Scan or report?"; I/you tie → "Say again?"; one question at a time. Tunable `CLARIFY_WORD_FLOOR` 0.75 (rendered in `defaults.toml`). |
| 5 match_step | `MatchResult`, `TranscriptEvent`, `server.py`, `body._repair_kwargs`, `_log_transcript` | `exact`/`likely`/`sound` on the wire and in the speech log; `alternatives` likewise. |
| 6 card | — | Deferred to DoD (test card). |

## Departures from the plan (each measured or forced)

1. **Anchor is an exactly heard word only.** The plan allowed a sound-equal anchor (key ratio ≥
   0.8); measured, "you can" then anchored "can"≈"scan" and acted `scan_full` at 0.67 — on the
   plan's own must-not-act list. Exact-only keeps the worked case (anchored by "o'clock" once "a
   clock" is folded).
2. **Phrases whose exact parse carries slots are not sound templates.** Not in the plan. Measured:
   "correct right" → `report` 0.75 **with no slots** — the phrase "report right" is the slotted
   `report` token; acting on the bare token would be a different command.
3. **Rival = different first word *and* different token.** "follow / watch nearest air defence" are
   one token; without this every garbled form of it became a tie.
4. **A multi-word reply that is itself another command is that command, not an answer** to "Scan
   or report?" ("scan right" was picked as "scan" — caught by the test written for the Co-moving
   table's "other command" arrow).
5. **`MatchResult.match_step` is `compare=False`.** It is log-only; ten existing tests compare whole
   `MatchResult`s and would otherwise all need it.
6. **Legacy phrase-table fuzz is reported as `exact`** — it is today's step 2.

## Tests

- New: `audio-adapter/tests/test_sound_phrase.py` (24+2), `TestShortRules` in
  `test_likely_template.py`, "mark them" in `test_command_matcher.py`,
  `body-layer/tests/test_voice_clarify.py` (20).
- **Pinned tests changed (by user decision, not convenience):** `test_referent_words_is_exactly_it_
  that_and_them` (was `…_it_and_that`; user's "mark it/that/them"); `test_transcribe_then_poll_
  round_trips_a_matched_command`'s key set gains `match_step` (the planned additive field).
  `test_short_rule_gets_no_likely_match` renamed `test_no_extra_word_after_a_short_rules_value` —
  same assertion, the old name described the gate this item removes.
- **Corpus check (scratch, not a test):** all 107 logged say-agains/fallthroughs and all 282
  distinct logged `act` transcripts through `main` and the branch: **0 `act` transcripts change**;
  newly acting: break right/left ×4, controls ×3, line level flight, align for launch, set mark
  correct position → mark here, hold altitude N → altitude N, follow air defenses ahead,
  "and develop a clock" → scan twelve o'clock, "2nd 12 o'clock" → scan twelve.
- Checks: audio-adapter ruff/mypy clean, 888 passed; body-layer ruff/mypy clean, fast set 3389
  passed.

## Accepted decisions ledger

- **U1** (act on closest hour) — built: `_resolve_hour` skeleton guess, test `test_and_develop_a_
  clock_scans_twelve`.
- **U2** ("which one?", "have controls" → say again) — built: `voice_clarify`, `_open_clarification`,
  `TestControls`.
- **U3** (digits from BL-B166 logic, before this stage) — built: number words never scored by
  sound; bearing tokens excluded; rule partial stops the sound pass (`test_incomplete_heading_is_
  say_again_heading`).

## Noted, not changed

- "hold altitude one" → `set_altitude` 1 m: the same value an exact "altitude one" already gives
  (`ActionParam` 0–9999). Pre-existing; the flight law's own floor governs.
- `NEVER_GUESS_TOKENS` still blocks BL-B166's "say again <part>" for e.g. a half-heard break turn
  (plain "Say again?" instead). BL-B173 lifted never-guess for *matching*, which this item honours
  (the adapter never consults the list); whether the hold/ask list should also go is BL-B166's
  code and was not in this plan.
- "brake lift"/"break down lift" stay say-again (word-set alternatives matched by spelling).
- Comments pruned: none beyond the two rewritten next to changed code (`_match_rules` likely loop,
  `likely_match` docstring).
