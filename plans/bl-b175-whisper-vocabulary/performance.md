# BL-B175 — performance review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

**Self-review**: the main loop performing the Performance Reviewer role (non-agentic mode). Every
figure below was measured, on the Mac (Apple Silicon), `ggml-small.en`, the shipped 33 rules. The
timing harness was checked first: a 5 ms sleep measured 6.2 ms, so the timer can see work.

### Performance Review
Batch: Stages 1–3 · base `1727a265` .. `2721fd7a`

### Findings

#### Second whisper decode on letter commands and failed number slots
- **Location:** `server._second_pass` → `STTEngine.transcribe(wav, prompt=...)`, per `/transcribe`
  when T1–T3 fire.
- **Measured:** 20 bl17-stage3c clips, each decoded with both prompts. First pass median 0.50 s,
  p90 0.55 s; targeted pass median 0.49 s, p90 0.51 s. A letter command (T1, always fires) waits
  **~0.5 s longer** before Petrovich acts, less than the plan's 0.9 s estimate (that was the older
  2026-10-23 p90). On the Stage 3 bench it fired on 2 of 164 clips, so commands without letters
  almost never pay it.
- **Risk:** the request thread holds the clip through both decodes. `ThreadingHTTPServer` lets the
  next PTT clip start its own whisper process meanwhile, so two whisper-cli processes can share the
  CPU with Ollama on the same Mac. PTT clips are seconds apart and pass 2 is ~0.5 s, so the overlap
  window is small.
- **Action:** MONITOR. The clip log's `second_pass.duration_s` and the latency log's
  `second_pass_duration_s` record it on every flight.

#### Prompt fitting on mode change and on push
- **Location:** `CachedRulePromptProvider` (re-fits only when `(version, modes)` changes);
  `worst_overflow` at `PUT /rules`.
- **Measured:** `fit_prompt` 0.23 ms; `worst_overflow` 0.44 ms (2 mode combinations in use; at most
  4, since `KNOWN_MODES` is closed at 2). Runs on a handover or a push, never per clip.
- **Note:** the cut loop recounts the whole prompt after each cut, which is quadratic in cut words.
  Nothing is cut today (187 of 220 tokens). An oversized push is bounded by the existing huge-push
  test, and by `[[AA-B8]]` once that caps rules per push.
- **Action:** none.

#### Per-poll mode report (body-layer)
- **Location:** `_poll_transcripts` → `active_modes(crew_console.current_crew_state())`, every
  1.0 s.
- **Measured:** 1.2 µs per poll. Adapter side: `_parse_modes` on a short query string; the provider
  re-fits only on a change.
- **Action:** none.

#### Second-pass decision per clip
- **Location:** `plan_second_pass` (builds an id → rule dict of 33 entries), `targeted_prompt`.
- **Measured:** 1–2.4 µs and 2.3 µs. Negligible next to a 0.5 s decode.
- **Action:** none.

### Verdict
APPROVED — MONITOR (the second decode's latency, through the clip and latency logs on flights)
