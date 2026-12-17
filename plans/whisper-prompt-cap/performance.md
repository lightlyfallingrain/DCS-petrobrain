### Performance Review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Batch: BL-B130 (single-stage bug fix) · `8261d03b..d89d1fb4`. Main loop performing the role
under `/non-agentic-workflow` (self-review).

Measured on the Mac, `ggml-small.en.bin` (488 MB), the 33 shipped rules. The harness asserted it
could fail before any number was read: vocabulary > 50 000 tokens actually read, the shipped fit
did removal work, the worst case removed all 26 IRSA words and reported a truncation.

### Findings

#### Vocabulary load at adapter startup
- **Location:** `WhisperTokenCounter.from_ggml`, once per process.
- **Risk:** reads only the header, seeks past the mel table and reads the vocabulary — not the
  488 MB of weights. Measured **16 ms**, **~6 MB** resident (50 257 distinct tokens).
- **Action:** none.

#### Prompt fit per `PUT /rules`
- **Location:** `fit_prompt`, called by `CachedRulePromptProvider` on a rule-version change and by
  `_prompt_truncation` on the HTTP handler thread after each push.
- **Risk:** per-event (a rule push: startup, mission restart, reload), never per utterance — the
  provider still caches by version (D15), so `/transcribe` pays nothing new. Measured **1.3 ms**
  for the shipped rules (6 removals), **9.1 ms** worst case (all 26 removals plus the truncation
  scan, budget forced to 50 tokens). The removal loop recounts the whole ~1.2 kB prompt each step;
  quadratic in principle, irrelevant at n ≤ 26.
- **Action:** none.

#### Per-utterance path
- **Location:** `WhisperCliEngine` prompt callable.
- **Risk:** unchanged — a cached string return. Whisper's own transcription (~0.9 s p90) dwarfs
  everything above.
- **Action:** none.

### Verdict
APPROVED
