# WB-8 — Radio layer: simulated frequencies, transmissions with speech and data

Roadmap: `wingbrain/ROADMAP/WB-8.md` (moves to `radio/ROADMAP/`, see U8). Context: Petrobrain is a
single-player DCS World video-game add-on; no real hardware is controlled.
Base `30feb127`.

## Goal

Wingmen sit on a simulated frequency. The player reaches them only when the selected cockpit radio
is on, transmitting on their frequency; the player hears them only when that radio is on, tuned to
their frequency, louder or quieter with its volume. Every transmission carries spoken text (for the
player) and a data payload (for the wingbrains).

## Decisions Requiring User Input

- **U1 D2 location.** **Answered (2026-12-26):** own subproject `radio/`.
- **U2 player net.** **Answered:** SPU-8 selector + live frequency of the selected radio (the
  channel defines it) + radio power + volume.
- **U3 gated speech.** **Answered:** every wingman line goes over the radio; `wingman-lost` stays
  Petrovich on the intercom.
- **U4 scope.** **Answered:** wingmen fixed on R-863 channel 0; channel command stays WB-9.
- **U5 presets source.** **Answered:** the mission-start hook reads the player unit's presets.
- **U6 volume.** **Answered:** scales loudness, the way Petrovich's ICS volume already does.
- **U7 speech→data.** **Answered:** body-layer rules (the matched rule and its slots are the data).
- **U8 filing.** **Answered:** `radio/` with its own `ROADMAP/`. Proposed: prefix `RA-`; WB-8's
  entry becomes `RA-1` (WB-8 retired, never reused); WB-9/WB-12 "Needs" point at `RA-1`.
- **U9 design.** Open: approve diagram, layer split and U8 proposal.

## Facts

| Fact | Source |
|---|---|
| Selector pilot arg 455, operator 659; position 0 = R-863, 2 = R-828, others no wingman net | switch reference; SRS `Mi24P.lua` |
| R-863 = device 49, R-828 = device 51, frequency via device `get_frequency()` | SRS `Mi24P.lua` (precedent, not yet read live here) |
| Power R-863 arg 375, R-828 arg 373; volume R-863 511, R-828 339; SPU-8 radio volume pilot 453, operator 657 | switch reference |
| Mission presets: radio 1 = R-863, 2 = R-828; cockpit channel = file preset − 1 | `mission-interpreter/src/miz/radio_presets.py` |
| Cockpit audio plays on Windows; the SPU-8 gate and volume scaling are applied per line right before playback | `aircraft-layer/src/collector/audio_sender.py` |

## Design

```mermaid
flowchart LR
  EX["Export.lua: seat, selectors, power,<br>volumes, frequency dev 49/51"] -- on change --> COL["collector<br>GET /radio/state"]
  HK["mission-start hook:<br>player unit presets"] --> COLP["collector<br>GET /radio/presets"]
  COL --> R{"radio service"}
  COLP --> R
  PT["radio PTT transcript"] --> BL["body-layer: match → data<br>{command, slots}"]
  BL -- "POST /transmit from player" --> R
  BL -- "PUT /members (R-863 ch 0)" --> R
  R -- "GET /receive: transmission + recipients on that frequency" --> BL
  BL -- "rule runs for recipients only;<br>readback = POST /transmit from wingman" --> R
  R -- "/speak voice wingman + frequency" --> AA["audio-adapter"] --> PL["collector playback:<br>radio gate + radio volume"]
```

| Layer | Owns |
|---|---|
| aircraft-layer | Export sends the radio args and both frequencies on change (`push_radio_state`, beside `push_spu8_state`); hook sends a `radio_presets` message with the roster; collector caches and serves `GET /radio/state`, `GET /radio/presets`; playback gates a line that carries a frequency by the radio, not the SPU-8. Raw values only, decisions in schema properties as `Spu8Sample` does. |
| audio-adapter | `/speak` takes optional `frequency_hz`, passed through to the collector with the audio. |
| radio (new) | Members and their frequencies; the player's transmit frequency; who receives a transmission; forwards wingman speech to audio-adapter tagged with its frequency; transmission log. Knows nothing of rules or wingman behaviour. |
| body-layer | Registers its wingbrains; turns a radio transcript into `{command, slots}` and transmits it; polls `/receive` and runs the rule for the recipients only; wingman lines (readbacks, triggers) become transmissions. |

### Radio service (`radio/`, stdlib HTTP, no runtime dependency on other subprojects' code)

- `PUT /members` `{host, members: [{id, radio, channel}]}` replaces that host's set. body-layer
  sends it on change and every 5 s (radio restart heals itself). Channel → frequency from the presets;
  no presets → member has no frequency, logged, hears nothing.
  - *user comment*:  Do not depend on channel presets. Many helicopters can freely enter frequency (Mi-8, Ka-50, NATO helos).
- `POST /transmit` `{from, speech, data}`. `from: "player"`: frequency from `/radio/state`, only if
  the selected radio is R-863/R-828 and powered (volume does not matter for sending). From a member:
  its registered frequency. Recipients = members within 1 kHz, sender excluded. Member speech →
  `/speak {text, voice: "wingman", frequency_hz}`. Returns `{seq, frequency_hz, recipients}`.
- `GET /receive?host=&after=` → transmissions with recipients for that host, bounded ring.
- `GET /state` for debugging; JSONL transmission log (`--transmission-log`).
- Every transmission is logged with frequency and recipients, also when nobody receives it.

### Player hearing (collector playback)

A line with `frequency_hz` plays only if the player's selected radio (by seat) is R-863/R-828, powered
and its live frequency is within 1 kHz; gain = radio volume × SPU-8 radio volume, the existing
`scale_wav_volume`. Checked right before playback like the SPU-8 gate; no state → closed. Lines
without a frequency (Petrovich, `wingman-lost`) keep today's SPU-8 gate.
- *user comment*: Mi-24 copilot seat has no radio or channel selector, only pilot seat has. Copilot listens and transmits on whatever radio and frequency pilot has set. Copilot seat does have radio/ICS selector, if I remember correctly.

### body-layer

- Radio transcript → matched token + slots (unchanged matching). Not understood → dropped, as WB-4.
  Understood → `POST /transmit {from: "player", speech, data: {command: token, slots}}`.
- `/receive` polled on the crew loop. For each command transmission: `WingmanRadio.command` with
  `WingmanScope` limited to the recipients; readback order as WB-4 (first full, others number).
- `WingmanSpeech` keeps its worker and PTT wait; it transmits `{from: "wingman-<n>", speech, data:
  {kind: "readback"|"trigger", ...}}` instead of `/speak`.
- `--radio-url`; omitted → no wingman radio at all (logged at start). No direct `/speak` fallback.

## Departures from existing patterns

- A second playback gate keyed by line, beside the SPU-8 gate.
- Wingman speech leaves body-layer through the radio service, not audio-adapter.

## Stages

| Stage | Content | Checks |
|---|---|---|
| 1 aircraft-layer | Export radio state + debug flag log; hook presets; schemas, caches, endpoints; playback radio gate | `subproject-checks aircraft-layer --verify`; parse, gate, volume, seat, no-state tests |
| 2 audio-adapter | `/speak` `frequency_hz` pass-through | `--verify` |
| 3 radio | New subproject: pyproject, CLAUDE.md, README, ROADMAP `RA-`, run script, launcher entry; service | `--verify`; recipients, player tx rules, presets missing, restart re-register |
| 4 body-layer | Client, transmit, receive, scope limit, speech via radio | `--verify`; routing, recipients-only, off-frequency silence |
| 5 review | Full suites of all four; `review.md`; roadmap | |

## Verification

- Fast tests per stage; full suites at DoD.
- Live: none agreed. Unverified live facts: `get_frequency` on devices 49/51 and selector mapping —
  the Export debug log (flag-gated) shows them on the first flight.

## Risks

- `get_frequency` may not work on these devices; then the radio is deaf until fixed (fails closed).
- Readback latency grows by up to one crew poll (1 s default).
- One more service to start; without it wingmen are unreachable.
