# BL-B15 — Petrovich's voice has no character — MOVED TO AA-B1

- [x] **BL-B15 — Petrovich's voice has no character — generic English TTS, and monotonous with it.** #status/done Deferred deliberately at
  [[BL-10]] slice 1 (`plans/tts-voice-output/plan.md` Decision 7) rather than forgotten. macOS `say`
  shipped no Russian-accented English voice (`Milena` is Russian-*language*, a different thing), and
  solving it would have expanded a slice whose point was "audible at all". **Partly superseded by
  [[AA-6]]**: `say` is gone (replaced by Piper on both OSes), and Piper's per-request `"voice"` field
  makes a Russian-accented voice (`ru_RU-ruslan-medium`, [[AA-B1]]) a config/test exercise rather
  than a new engine integration — whether it speaks English intelligibly is still open. **Delivery
  is a separate problem from accent** (user, 2026-09-18, on first hearing it): the voice is flat and
  evenly stressed whether it is reading a routine contact report or an urgent break call. Prosody
  may matter more for believability than the accent does, and it has different fixes — SSML,
  per-line rate and pitch, or urgency-aware templates. Cheap to try in isolation —
  `audio-adapter --target local --piper-voice <name>` plays a line on the Mac with nothing else
  running, so voice auditioning costs one command per candidate.

## Cleanup 2026-12-02

**Closed as duplicate.** Same item as `[[AA-B1]]` (accent and prosody, Piper `ru_RU-ruslan-medium`), which lives in audio-adapter where the work is. Continue there.

Roadmap/backlog cleanup the user queued 2026-11-29 (*"Done already, mark done"*; *"if it's clear it's no longer valid, mark rejected"*), checked against the code and git history on `main` at `7ae268ba`.
