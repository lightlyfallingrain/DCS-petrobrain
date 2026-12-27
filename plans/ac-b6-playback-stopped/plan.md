# AC-B6 — Playback-stopped signal

Petrobrain is a single-player DCS World video-game add-on; no real hardware. Alignment and user
decisions: `alignment.md`. Entry: `aircraft-layer/ROADMAP/AC-B6.md`.

## Goal

Body-layer learns when each spoken line actually ended (or was cut or dropped), and paces
Petrovich's speech on that fact. The word-count estimate stays only as a fallback.

## Design

```mermaid
sequenceDiagram
    participant B as body-layer (Mac)
    participant A as audio-adapter (Mac)
    participant C as collector (Windows)
    B->>A: POST /speak {text, urgent, correlation_id}
    A->>C: POST /audio/play {audio_b64, urgent, correlation_id}
    Note over C: worker plays, or drops / cuts the line
    C-->>A: POST /playback/events {correlation_id, outcome, reason}
    A-->>B: POST /audio/events {type:"playback", correlation_id, outcome, reason}
    Note over B: HTTP thread → inbox; poll tick drains it in sim time
```

`--target local`: audio-adapter's local sink emits the same event itself when its blocking
`deliver` returns. Body-layer sees one source either way.

**Route: relayed via audio-adapter (decided).** Body-layer already knows only audio-adapter for
audio; Windows already pushes to audio-adapter (`AUDIO_ADAPTER_IP`, capture). One body-layer
receiver serves both targets, and `[[AA-B10]]` reuses it with `type:"transcript"`.

### Event

`{"correlation_id": str, "outcome": "finished"|"interrupted"|"dropped", "reason": str}`, one per
line that carried a `correlation_id`. Reasons: `played`, `cut` (playing line stopped),
`preempted` (queued, cleared by urgent), `stopped` (queued, cleared by `/audio/stop`),
`gate_closed`, `queue_overflow`, `play_failed`, `write_failed`. Lines without an id emit nothing.

### Collector (`aircraft-layer`)

- `AudioPlaybackSender` takes an optional `on_event` callback and emits from the worker/handler at
  each terminal point. `interrupt(reason)` marks the in-flight line as cut and reports cleared
  queued lines. The `finished` event is sent when `play()` returns; that includes the existing
  `_PLAYBACK_MARGIN_S` (0.25 s).
- New `PlaybackEventSender`: one daemon thread, bounded queue (drop-oldest), stdlib `urllib`
  POST with short timeout; failures logged warn-once; never blocks playback.
- `--playback-events-url` (absent = off). Run script passes `http://$AUDIO_ADAPTER_IP:7795`.

### audio-adapter

- `POST /playback/events`: shape-validated (id ≤ 128 chars, closed outcome/reason sets, body ≤
  4 KiB), handed to a `BodyEventPusher` — same thread/queue/timeout shape as the collector sender
  — which POSTs `{type:"playback", …}` to `--body-layer-url` + `/audio/events`. Absent = accepted
  and discarded.
- Local sinks emit `finished`, `interrupted/cut`, or `dropped/play_failed` through the same pusher.

### body-layer

- `audio_events_api.py`: loopback `ThreadingHTTPServer` like `waypoint_api.py`, `POST
  /audio/events`, port 7806, `--audio-events-host` (absent = off; E6). Validates, appends to a
  locked bounded inbox with the receipt `time.monotonic()`. Unknown `type` → 400.
- **Every pushed line carries a `correlation_id`.** `_print` mints one (`uuid4().hex[:12]`, the
  capture format) when the line has none. No second id scheme.
- `belief/playback_tracker.py`, pure sim-time state owned by `CalloutScheduler`:
  - `register(id, now_sim, estimate_s)` per audible line, entry deadline
    `now + estimate + PLAYBACK_EVENT_TIMEOUT_S` (E5);
  - `on_urgent()` moves all entries to a `cleared` multiset; an ended event first consumes from
    `cleared`, then from the oldest matching entry. The collector reports the cleared lines before
    the urgent line ends, and the relay keeps order, so a shared id cannot release the urgent line
    early (E3);
  - local drops (SpeechWorker queue clear, superseded PTT wait, failed `/speak`) come back as
    worker results and resolve their entries (E4);
  - `ended(id, at_sim)`, where `at_sim = now_sim − (mono_now − mono_receipt)`, clamped to at least
    the register time; on `finished`, release is `at_sim + INTER_UTTERANCE_GAP_S`; dropped or
    interrupted releases at `at_sim` (E1, E4, E8: one gap, applied once).
- Scheduler busy becomes a read-only property: estimate busy when not live, otherwise `max(latest
  entry deadline while any is open, release)`. Silenced lines are never pushed and keep the
  estimate.
- **Live** after the first event this mission; it falls back to estimate-only after
  `PLAYBACK_EVENT_MISSES` consecutive timeouts, until another event arrives (E5, E6).
- Replay never opens the receiver, so it stays estimate-only and byte-identical (E7).
- Events are logged to the speech log: `{correlation_id, outcome, reason, t_sim}`.

New tunable, through `tuning.py`, with defaults regenerated: `PLAYBACK_EVENT_TIMEOUT_S` 8 s (2–30).
`PLAYBACK_EVENT_MISSES` = 3 is a module literal: it is a fallback rule, not crew behaviour, and
`tuning` has no integer accessor.
- `stop_talking` clears the tracker, so a stop frees Petrovich at once.
- Callouts now carry minted ids. `join_voice_latency.py` lists them as timelines that never reached
  capture (its docstring says so). They are not filtered out, because that would also hide voice
  turns whose capture log is missing.

## Non-scope

The AA-B5 1 s gap and its move into the audio path. Waking the poll loop on arrival: busy is still
read at the 1 s tick; the gain is correct timing, not a faster tick (AA-B10 decides wake).
Removing `SPEECH_RATE_WPS`: it stays as the fallback, so it is not retired.

## Stages

1. Collector: events, sender, CLI, tests. Run script.
2. audio-adapter: endpoint, pusher, local-sink emission, CLI, tests. Run script.
3. body-layer: receiver, id minting, tracker, scheduler property, worker drop results, speech log,
   tunables, tests. Run script.

## Verification

- E1–E8 as unit tests on the tracker and scheduler, using synthetic events.
- Collector: fake `WavPlayer`, an event per outcome, urgent ordering (cleared before urgent).
- Loopback integration: audio-adapter `/playback/events` → real body receiver → inbox.
- Full checks in all three subprojects; replay-determinism test unchanged.
- Live: none required (no agreed live check). The first flight batch shows events in the speech log.

## Risks

- New Windows→Mac POST: bounded body, closed enums, no code paths from content; LAN-trust per
  project rule.
- Old collector with new body: never live, estimate as today.
