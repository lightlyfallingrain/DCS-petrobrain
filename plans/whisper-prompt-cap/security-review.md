## Security Deep Analysis: whisper-prompt-cap (BL-B130)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Batch: BL-B130 (single-stage bug fix) · `8261d03b..d89d1fb4`, fix re-reviewed at the tip of this
segment. Main loop performing Mode 2 under `/non-agentic-workflow` (self-review). Diff read first;
risky-pattern grep run over the changed `.py` files only (no `eval`/`exec`/shell/pickle; one
`open()`).

### Dependency Status
No dependency change. The token counter reads the vocabulary from the ggml model file itself
rather than adding a tokenizer package.

### Code Findings
| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `audio-adapter/src/whisper_prompt.py` `_front_words_over` | Quadratic work driven by a LAN request | `PUT /rules` (LAN-reachable) → `fit_prompt` → the front-truncation scan recounted the whole tail once per word. Measured: 1 000 words 0.56 s, **4 000 words 7.97 s**; the same rebuild also runs on the transcription thread (shared prompt provider), so one oversized push could stall recognition. In scope: "unbounded or malformed input that wedges a listener". | **Fixed in this segment** — binary search (the tail's count only falls as the cut grows): 4 000 words 0.01 s, 16 000 words 0.04 s; identical output to the linear scan on 300 and 1 000 words. Test `test_a_huge_rule_push_is_trimmed_in_logarithmic_counts` (count calls < 60) — red on the linear scan, green on the fix. |
| `audio-adapter/src/whisper_prompt.py` `from_ggml` | File read from a path | Path is `--whisper-model`, the operator's own command line, never from the network. Sizes validated (magic, positive mel/vocab sizes, non-negative token lengths, short read → `WhisperModelError`). A hostile model file is outside the threat model — whisper itself would execute it. | None. |
| `audio-adapter/src/server.py` `PUT /rules` | New response field | `prompt_truncated` is derived from the adapter's own prompt; bounded by the words pushed. | None. |
| `body-layer/src/belief/audio_client.py` `put_rules` | New field parsed from the adapter's JSON | Non-list → empty, non-strings dropped, capped at 200 words × 40 chars; only printed in a banner and joined into a log line. No numeric parsing. | None. |
| `audio-adapter/src/server.py` `_read_body` | `Content-Length` with no upper bound | Pre-existing, not widened by this feature (after the fix, a large `PUT /rules` costs what it did before). Recorded before as RECOMMENDED, non-blocking (`plans/dcs-driven-los/security-deep-analysis.md`, `plans/spu8-intercom/security-deep-analysis.md`). | **Not filed, intentionally** — pre-existing posture, already recorded and accepted on this LAN-only project. |

### Verdict
APPROVED (after the in-segment fix above)

### Required Fixes (if any)
1. Quadratic front-truncation scan → binary search — `audio-adapter/src/whisper_prompt.py`
   `_front_words_over`. **Done**, then re-reviewed (`review.md`, "Security fix re-review").
