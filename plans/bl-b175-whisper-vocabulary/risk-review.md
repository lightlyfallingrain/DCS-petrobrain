# BL-B175 — risk review (performance and security, Stages 1–3)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

**Verdict:** APPROVED — MONITOR (self-review, non-agentic). No dependency change.

## Performance (measured: Mac, Apple Silicon, `ggml-small.en`, 33 shipped rules)

| path | measured | action |
|---|---|---|
| second whisper decode (T1–T3) | pass 1 median 0.50 s / p90 0.55 s; pass 2 median 0.49 s / p90 0.51 s → letter commands ~0.5 s later; fired on 2 of 164 bench clips | MONITOR via clip log `second_pass.duration_s` and latency log `second_pass_duration_s` |
| prompt fit on push or mode change | `fit_prompt` 0.23 ms; `worst_overflow` 0.44 ms (≤4 mode combinations) | none |
| per-poll `active_modes` (body-layer, 1.0 s) | 1.2 µs | none |
| `plan_second_pass` / `targeted_prompt` per clip | 1–2.4 µs / 2.3 µs | none |

- Two whisper processes can overlap (`ThreadingHTTPServer`) while pass 2 runs; PTT clips are
  seconds apart and pass 2 is ~0.5 s.
- The cut loop recounts the prompt after each cut (quadratic in cut words); nothing is cut today,
  push size bounded by `[[AA-B8]]` once fixed.

## Security

| location | assessment |
|---|---|
| `stt_engine.transcribe` `--prompt` argv | one argv element, no shell, starts with fixed framing; same origin as pass 1. Not a finding. |
| `server` `/transcribe` `channel` | closed set; `repr()` echoed in a JSON 400, size-bounded. Not a finding. |
| `server` `PUT /rules` `mode` | closed set, 400 before use. Not a finding. |
| `server._second_pass` | at most ×2 whisper per request, existing class. Not a finding. |
| `audio_client.get_transcripts` | `urlencode` of an internal set. Not a finding. |
| `server._parse_modes` `unknown_modes_seen` | grows by each distinct unknown mode a LAN peer sends; low probability (loopback default), low impact (memory/log growth, no crash). **U4: accepted (ignore), user 2026-12-19.** |

No new numeric parse from the wire, no new path from received data; the pass-2 transcript reaches
body-layer and the brain by the pass-1 path.
