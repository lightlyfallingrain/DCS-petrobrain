# BL-B32 — `POST /speak` synthesizes TTS inside the poll body

- [x] **BL-B32 — `audio-adapter`'s `POST /speak` synthesizes TTS synchronously, inside the poll
  body.** #status/done Found by the 2026-10-05 performance pass
  (`body-layer/research/2026-10-05-performance-review.md`). `audio-adapter/src/server.py:190`
  synthesizes before responding, and body-layer's `push_speech` runs inside `drain_events`, inside
  the poll body — so **every spoken callout blocks perception on speech synthesis**, and it stalls
  exactly the polls right after Petrovich notices something. Magnitude unmeasured (no TTS engine in
  the agent's sandbox). Crosses the body-layer/audio-adapter seam, so it is an Architect question
  (async synthesis, or a fire-and-forget hand-off), not a local edit. Not folded into [[BL-11]]
  for that reason.

## Cleanup 2026-12-02

**Done.** Done by `[[BL-B106]]` (`820f8b34`): synthesis runs on `body-layer/src/belief/speech_worker.py`'s `SpeechWorker`, off the poll thread, so `POST /speak` no longer blocks perception.

Roadmap/backlog cleanup the user queued 2026-11-29 (*"Done already, mark done"*; *"if it's clear it's no longer valid, mark rejected"*), checked against the code and git history on `main` at `7ae268ba`.
