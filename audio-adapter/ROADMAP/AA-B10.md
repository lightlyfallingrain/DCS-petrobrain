# AA-B10 — Push recognised commands to body-layer instead of polling

- [x] **AA-B10 — audio-adapter pushes each recognised transcript to body-layer as soon as whisper
  returns it, replacing body-layer's `GET /transcripts/poll` drain.** #status/done Closed
  2026-12-21; the user approved merging on self-review only, without independent DoD. Design and
  decisions: `plans/aa-b10-push-transcripts/`.

  Built: with `--body-layer-url`, audio-adapter pushes each transcript through the [[AC-B6]]
  channel (`POST /audio/events`, `type: "transcript"`). Its arrival wakes body-layer's poll loop,
  which handles the command at once and re-bases the next 1 s tick. `GET /transcripts/poll` stays
  for modes, the rules version and any transcript whose push failed, so none is lost or handled
  twice. Replay never opens the receiver.
