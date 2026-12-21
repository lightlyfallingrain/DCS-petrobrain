# AC-B6 — Report when audio playback has actually stopped

- [x] **AC-B6 — Publish a "playback stopped" signal from the collector, so the layers above stop
  predicting when Petrovich has finished speaking.** #status/done Closed 2026-12-21; the user approved merging on
  self-review only, without independent DoD. Design and decisions: `plans/ac-b6-playback-stopped/`.

  Built: the collector reports each line's end (`finished`, `interrupted` or `dropped`, with a
  reason) through `--playback-events-url`. audio-adapter relays it to body-layer
  (`--body-layer-url`), and with `--target local` reports it itself. Body-layer's
  `PlaybackTracker` paces speech on these reports. Without them, including replay, the
  `SPEECH_RATE_WPS` estimate stays the fallback.

  Not built: the 1 s gap in the audio path (`[[AA-B5]]`). Known limit: a line held behind
  pilot PTT for longer than its estimate plus 8 s times out in the tracker.
