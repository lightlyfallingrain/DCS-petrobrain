# BL-B175 — implementation (Stages 1–3)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Performed by the main loop in the Implementer role (non-agentic mode, `session-state.md`).

### Implementation Summary

- **Stage 1** (`66561cec`, bench `5e5a6780`, U3 `993fe9fa`): first-pass prompt without the IRSA
  alphabet; tier cut order by mode replaces `EXPENDABLE_WORDS`; `worst_overflow` over every mode
  combination the rules use; per-rule `mode` on `PUT /rules`, `?modes=` on the poll, `channel` on
  `/transcribe` (only `ics`; anything else 400), clip log `channel`/`modes`. Bench missed U2 by one
  WRONG; user kept it (U3 "A"), the two matcher false-accepts are `[[AA-B9]]`.
- **Stage 2** (`c741f3b0`): body-layer `CATEGORY_MODE` + `active_modes` in `rules/gates.py`;
  `put_rules` sends each rule's mode; every poll sends `?modes=`.
- **Stage 3** (`f7978834` + bench commit): `second_pass.py` (T1–T3, `targeted_prompt`, `choose`),
  `STTEngine.transcribe(wav, prompt=None)` override, wiring in `_handle_transcribe`, clip log
  `second_pass`, latency log `second_pass_duration_s`, `phrase_bench.py` `D_tiered` + `--two-pass`.

- **U1** (letter corpus): **deferred to Stage 4**. The phrase list is
  `audio-adapter/tests/fixtures/corpus/bl-b175-letters-phrases.txt`; the bench runs once the user
  has recorded it.

### Files Changed

audio-adapter:
- `src/whisper_prompt.py` — `fit_prompt(rules, modes, counter)`, `worst_overflow`,
  `RulePromptFitter(rules, modes)`, `first_pass_prompt`; `EXPENDABLE_WORDS` removed.
- `src/rule_patterns.py` — `KNOWN_MODES`, `CompiledRule.mode`, `has_letter_slot`,
  `rule_words(rule, letters=)`, `RuleRegistry.modes`, provider keyed by `(version, modes)`.
- `src/server.py` — poll `?modes=`, rule `mode`, `channel`, `_second_pass` helper in the handler.
- `src/second_pass.py` (new) — the targeted second pass.
- `src/stt_engine.py` — per-call `prompt` override; the provider is not consulted for that call.
- `src/clip_log.py` — docstring: `second_pass` row field.
- `src/audio_adapter/__main__.py` — fallback prompt, overflow from `worst_overflow`, modes in
  `prompt_info`.
- `tools/phrase_bench.py` — `D_tiered` prompt and `--two-pass`.
- `CLAUDE.md` — prompt paragraph brought current (it said IRSA is cut first); `second_pass.py` entry.

body-layer:
- `src/rules/gates.py` — `CATEGORY_MODE`, `active_modes`.
- `src/belief/audio_client.py` — `put_rules` adds `mode`; `get_transcripts(modes=None)`.
- `src/body.py` — `_poll_transcripts` passes `active_modes(crew_console.current_crew_state())`.
- `config/rules/README.md` — one paragraph: a category's mode and the prompt.

### Tests Added

- `audio-adapter/tests/test_whisper_prompt.py` (rewritten in Stage 1 — the module's API changed):
  letters out, digits in, cut order by mode, handover kept, no reordering, `worst_overflow`.
- `audio-adapter/tests/test_rule_patterns.py` — provider keyed by modes; `TestLetterSlots`.
- `audio-adapter/tests/test_rules_api.py` — rule mode, 400 on unknown mode, poll modes.
- `audio-adapter/tests/test_transcribe_api.py` — channel in the clip row, `radio` → 400.
- `audio-adapter/tests/test_second_pass.py` (new, 21) — T1/T2/T3 fire; complete number command,
  bare words, addressed, legacy token and inline-set partial never fire; targeted prompt contents;
  `choose`; server: pass 2 used, pass 1 kept (partial / other rule / pass-2 failure), one pass when
  nothing triggers. **Shown red**: forcing `plan_second_pass` to always fire fails 12 of 21,
  including every "never fires" case; restored by checksum.
- `audio-adapter/tests/test_stt_engine.py` — the override reaches `--prompt` and the provider is
  not called for that call.
- `body-layer/tests/test_rule_gates.py` — `CATEGORY_MODE` covers exactly `GATE_REGISTRY`; values
  inside the adapter's `KNOWN_MODES` (copied, module independence); `flight_control*` → flying;
  `active_modes` by controls and seat.
- `body-layer/tests/test_audio_client.py` — poll query for `None` / empty / one / two modes.
- `body-layer/tests/test_body.py` — the poll carries `flying` exactly while he has the controls.

**Existing tests changed** (consequence of the planned wire change, stated rather than silent):
`test_audio_client.py`'s two `put_rules` payload assertions gain `"mode"`; the GET handler records
the path and ignores the query; the poll-client and console test doubles in `test_body.py`/
`test_template_pick.py` gain the `modes` parameter / `current_crew_state`; `_FakeSTTEngine` in
`test_transcribe_api.py` gains `prompt`.

### Checks

- audio-adapter: ruff format/check pass; mypy src pass; fast tests 848 passed, 2 skipped.
- body-layer: ruff format/check pass; mypy src pass; fast tests 3309 passed, 4 xfailed.

### Deviations from the plan

- **No `channel_profile.py`.** With one channel, a `ChannelProfile(name, framing, static_words)`
  type would hold exactly `vocabulary`'s framing and static words and nothing else would read it.
  Part A ships as `KNOWN_CHANNELS = ("ics",)` validation plus `channel` in the clip log; the radio
  entry and the type arrive together with `docs/concept/wingbrain.md`'s radio vocabulary.
- **Targeted prompt carries every value alphabet the rule uses**, not only the triggering slot's
  kind: `set_mark_snail` has letters and digits, and pass 2 must hear both to match completely.
  `"dash"` is added for a `snail_digits` slot.
- **Clip log row top level describes pass 1**; `second_pass` holds pass 2's transcript, token and
  whether it was used. What went to body-layer is pass 2 when `used`, else pass 1.
- **`active_modes` also sends `operator`** (front seat), which ranks nothing until the 9K113
  commands have a category (`[[BL-B173]]`).

### Notable Discoveries

- `"set mark snail two nine"` leaves `digits` missing too: the matcher does not take "two nine" as
  `snail_digits` without the letters before it, so T2 reports the letter kind (correct trigger).
- Comments pruned: none beyond the CLAUDE.md paragraph that had gone stale with Stage 1.
