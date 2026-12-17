### Debug Report — BL-B130, whisper prompt over its token cap

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Branch `fix/whisper-prompt-cap`, base `main` `8261d03b`. Performed by the main loop under
`/non-agentic-workflow` (no subagent).

### Observed Issue

Evening sortie 2026-12-17 (`body-layer/logs/speech-20261217-184856.jsonl`): short scan commands
came back garbled past matching — "Scrante" (scan right), "and develop a clock" (scan twelve
o'clock), "kind of life". User: *"The bigger problem is not getting action because of STT errors."*
Capture and the user's words: `docs/acceptance/2026-12-17-sortie-feedback.md`, "Evening sortie".

### Hypothesis

The whisper prompt (shipped vocabulary + every rule word pushed by body-layer) is longer than the
224 tokens whisper.cpp keeps (`n_text_ctx / 2`; it keeps the **last** 224 and drops the front).
The front is the framing sentence and "scan ahead" — the only "scan" in the prompt — so whisper
loses its bias toward "scan". The adapter's guard counted **words** against 200 and the prompt was
197 words, so nothing warned.

### Evidence

1. **Size.** Prompt rebuilt from the 33 shipped rules (`RuleSet.ids_and_pattern_lists()` dump),
   tokenised with the vocabulary inside `ggml-small.en.bin`: **237 tokens**, 197 words. Dropped:
   `Helicopter crew intercom, pilot to gunner. scan ahead`.
2. **When.** Most of the overflow is the IRSA alphabet, which entered the prompt with
   `set_mark_snail` (BL-19 Stage 5, `0fedfeb5`, 2026-12-11): foxtrot/juliett/november/romeo/
   sierra/yankee are 3 tokens each.
3. **Effect, measured.** Bench on the 252-clip corpus (`audio-adapter/data/corpus/raw`, the user's
   voice, `small.en`, matcher as `stt_bench._match_token`), today's prompt vs one fitted under
   the budget by leaving out five IRSA words:

   | prompt | ok | WRONG | miss |
   |---|---|---|---|
   | A — today's, 237 tokens (front cut by whisper) | 236 | 10 | 6 |
   | B — fitted, 222 tokens | **240** | **9** | **3** |

   The differences are almost all the scan family, and read like the flight log:
   "This is kind of hit" → `scan_ahead` (was a miss — cf. the flight's "kind of life"),
   "Scanner head"/"Scandal head" → "scan ahead", "scan lift" → "scan left", "scan vest"/"Scan vest"
   → "scan west", "scan note" → "scan north", "this can be ring 090" → "scan bearing zero nine
   zero" (was a miss), "Wait for it." → "Petrovich" (was a miss). One clip regressed in text only
   ("report southwest" → "report so quest", still matched).
   Script: session scratchpad `prompt_bench.py` (not kept; method recorded here).
4. **Tokenizer.** whisper.cpp's `tokenize()` pre-splits with the GPT-2 regex and then takes the
   greedy longest match against the model vocabulary — no BPE merges — so reading the vocabulary
   from the model file and matching greedily reproduces its count. (From whisper.cpp's source as
   known to the main loop; the source is not on this machine to cite. The bench outcome is
   consistent with it.)

### Fix Applied

- `audio-adapter/src/whisper_prompt.py` (new): `WhisperTokenCounter.from_ggml` reads the
  vocabulary from the `--whisper-model` file; `count` mirrors whisper.cpp's tokenizer.
  `fit_prompt` builds the prompt and, over `PROMPT_TOKEN_BUDGET` (224 − 4 headroom for any regex
  difference), leaves out IRSA words, most tokens first, until it fits; if it still does not fit,
  `truncated` names the front words whisper will drop. `RulePromptFitter` is the
  `CachedRulePromptProvider` build callable and keeps the last fit.
- `vocabulary.to_prompt` gains `omit` (words left out).
- `audio_adapter/__main__.py`: the 200-word guard is gone; with a whisper model, the prompt is
  fitted, and the server gets a `prompt_truncation` callable.
- `server.py`: `PUT /rules` answers `prompt_truncated` (empty without a model).
- body-layer: `PutRulesResult.prompt_truncated`; `_push_rules` prints a banner and sets
  `action_file_error_pending` (spoken "Action file error.") when it is non-empty — the same loud
  posture as a rejected rule. `--print-rules` prints it too.

With the shipped rules: **219 tokens, six IRSA words left out** (foxtrot, juliett, november,
romeo, sierra, yankee), nothing truncated, "scan ahead" and the framing back in.

Why IRSA first: user decision U1 (2026-12-17), on the main loop's recommendation — ordinary
English words whisper hears without bias; command words stay. The snail-grid matcher already
reads letters by sound (`[[BL-B166]]`), so a lost IRSA bias costs little.

### Verification

- New tests: `audio-adapter/tests/test_whisper_prompt.py` (ggml read, refusal of a non-ggml or
  short file, greedy count incl. `o'clock` and an unknown byte, fit leaves IRSA out most-expensive
  first, truncation reported, `omit`), `test_rules_api.py` (`prompt_truncated` empty by default,
  carried from the callable, sees the swapped-in version), body-layer `test_audio_client.py`
  (parsed, absent → empty, non-strings dropped), `test_push_rules_prompt_budget.py` (loud only when
  non-empty, against the real rule files).
- Checks: ruff format/check and mypy --strict clean in both subprojects; fast sets
  audio-adapter 749 passed, body-layer 3220 passed.
- Real model + shipped rules: 219 tokens, `truncated == ()`.
- Owed: a flight (`#needs-flight`) — scan commands on the user's voice in the cockpit.
