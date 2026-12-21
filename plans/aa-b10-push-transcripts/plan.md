# AA-B10 — Push recognised commands to body-layer

Petrobrain is a single-player DCS World video-game add-on; no real hardware. Entry:
`audio-adapter/ROADMAP/AA-B10.md`. Reuses the AC-B6 channel (`plans/ac-b6-playback-stopped/`).

## Goal

Petrovich reads back a voice command up to one poll interval (1 s; 0.5 s on average) sooner,
because a recognised command reaches body-layer at once instead of waiting for the next poll.

## User decisions (2026-12-21)

| Question | Decision |
|---|---|
| When body-layer handles a pushed command | Its arrival wakes the poll loop: one full poll runs at once, and the next deadline is counted from there. |
| `GET /transcripts/poll` | Kept every second for modes and the rules version, and as the fallback: a command whose push fails is queued for it. |

## Design

```mermaid
sequenceDiagram
    participant A as audio-adapter
    participant B as body-layer listener
    participant L as poll loop
    A->>B: POST /audio/events {type:"transcript", …row}
    B->>L: inbox.put_transcript, wake.set()
    L->>L: wait ends → poll now: pushed commands, then GET /transcripts/poll
    Note over A: push failed → TranscriptQueue (poll fallback)
```

- audio-adapter: `TranscriptQueue(pusher=BodyEventPusher.push_transcript)`. Server code is
  unchanged. A transcript dropped by a failed POST or by queue overflow runs `on_failure`, which
  puts it back in the poll queue. Pushes share one FIFO with playback events.
- body-layer: the listener checks only the envelope (`type`, a string `transcript`, at most
  64 KiB). `_dispatch_transcripts` is the one field validator, for polled and pushed rows alike.
- `_wait_for_next_tick(…, wake)`: waking ends the wait, clears `wake`, and re-bases the deadline
  (the overrun rule). Shutdown sets `wake` as well as `stop_event`. `drain_transcripts` clears
  `wake` first, so a command that arrives mid-poll triggers one more poll.
- Without `--body-layer-url` or `--audio-events-host`, behaviour is today's: poll only.

## Verification

- audio-adapter: a pushed transcript reaches a loopback body-layer and is not queued; a failed
  push falls back to the poll; with no pusher it queues as today.
- body-layer: the listener queues the row and sets `wake`; a malformed row is refused; wake ends
  the wait and re-bases it; an idle wake keeps the deadline; a pushed row dispatches through
  `handle_transcript`.
- Full suites for audio-adapter and body-layer. No live check agreed.

## Risks

- Polls are irregular while commands arrive. This is the same as today's overrun behaviour, and
  commands are a few a minute.
- LAN: same trust as `/transcribe`. The listener bounds body size and validates every field
  before dispatch.
