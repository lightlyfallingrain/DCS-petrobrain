# BL-B175 — implementation (Stages 1–3)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

## U-ID coverage

| id | coverage |
|---|---|
| U1 | phrase list `audio-adapter/tests/fixtures/corpus/bl-b175-letters-phrases.txt`; bench pending recordings (Stage 4) |
| U2 | Stage 1 bench in `audio-adapter/research/2026-12-18-tiered-prompt-bench.md` |
| U3 | tiered prompt kept; `[[AA-B9]]` filed |
| U4 | ignored; no code change |

## Code

- audio-adapter: `whisper_prompt.py` (`fit_prompt(rules, modes, counter)`, `worst_overflow`,
  `first_pass_prompt`; `EXPENDABLE_WORDS` removed); `rule_patterns.py` (`KNOWN_MODES`,
  `CompiledRule.mode`, `has_letter_slot`, `rule_words(letters=)`, `RuleRegistry.modes`, cache
  key); `server.py` (poll `modes`, rule `mode`, `channel`, `_second_pass`); `second_pass.py` (new);
  `stt_engine.py` (per-call prompt override); `clip_log.py`; `__main__.py`; `tools/phrase_bench.py`.
- body-layer: `rules/gates.py` (`CATEGORY_MODE`, `active_modes`); `belief/audio_client.py`
  (`mode` on push, `modes` on poll); `body.py` (poll passes `active_modes`).

## Deviations from the plan

- No `ChannelProfile` type: with one channel it would only wrap `vocabulary`'s framing and words.
  Part A is `KNOWN_CHANNELS = ("ics",)` plus `channel` in the clip log.
- The targeted prompt carries every value alphabet the rule uses (`set_mark_snail` needs letters
  and digits to complete); "dash" for `snail_digits`, "niner" with the digits.
- Clip-log top level describes pass 1; `second_pass` holds pass 2 and whether it was used.

## Tests

New: `test_second_pass.py` (triggers fire and never fire, targeted prompt, `choose`, server
selection); `test_whisper_prompt.py` rewritten for the new API (letters out, digits in, cut order,
handover kept, order preserved, `worst_overflow`). Extended: `test_rule_patterns.py`,
`test_rules_api.py`, `test_transcribe_api.py`, `test_stt_engine.py`; body-layer
`test_rule_gates.py`, `test_audio_client.py`, `test_body.py`. Existing assertions changed only
where the wire changed (`mode` in push payloads, `modes` on fakes).

## Limits

- Letter accuracy unmeasured (U1).
- `speed_target` value words ("max") are not in the targeted prompt; the Stage 3 bench's two
  firings were such clips and pass 2 could not help.
