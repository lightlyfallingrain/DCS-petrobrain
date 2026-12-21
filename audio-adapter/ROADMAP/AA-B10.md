# AA-B10 — Push recognised commands to body-layer instead of polling

- [ ] **AA-B10 — audio-adapter pushes each recognised transcript to body-layer as soon as whisper
  returns it, replacing body-layer's `GET /transcripts/poll` drain.** #status/open · filed
  2026-12-21 by user direction · after [[AC-B6]]

  User, 2026-12-21: *"Since this builds push functionality to body-layer, that same functionality
  could be used with audio capture. Not poll for commands, but commands get pushed to body layer."*

  Today: body-layer drains `GET /transcripts/poll` (`body-layer/src/belief/audio_client.py`) on its
  1 s poll loop, so a recognised command waits 0–1 s, 0.5 s on average, just to be noticed.
  [[AA-4.7]] measures press-to-readback at ~3 s and names this poll as the cheapest part to
  remove. Pushing removes it entirely, rather than polling faster (AA-4.7's first candidate).

  **Reuse, do not duplicate:** [[AC-B6]] builds a push channel into body-layer for "playback
  stopped" events. This entry uses that same inbound mechanism with a second event type
  (transcript). It does not add a second receiver. Design waits on AC-B6's plan
  (`plans/ac-b6-playback-stopped/`).

  To decide when planned:
  - whether `GET /transcripts/poll` stays as a fallback when the push target is not reachable,
    as AC-B6 keeps the estimate;
  - delivery on a failed push (retry, or queue for the poll), so a command is never lost silently;
  - when body-layer handles the command: on arrival, or on the next tick with sim-time stamping and
    replay determinism held as in AC-B6.

  Why it matters to the pilot: up to 1 s less between the pilot's command and Petrovich's readback.
