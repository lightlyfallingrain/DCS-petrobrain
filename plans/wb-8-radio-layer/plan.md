# WB-8 — Radio layer: simulated frequencies, transmissions with speech and data

Roadmap: `wingbrain/ROADMAP/WB-8.md` (moves to `radio/ROADMAP/`, see U8). Context: Petrobrain is a
single-player DCS World video-game add-on; no real hardware is controlled.
Architect verdict at `818c0ead`: **Ready except Mi-24 copilot routing.** Implement the
common frequency contract. Investigate the selector discrepancy before finalizing that resolver.

## Goal

Wingmen sit on a simulated frequency. The player reaches them only when the selected cockpit radio
is on, transmitting on their frequency; the player hears them only when that radio is on, tuned to
their frequency, louder or quieter with its volume. Every transmission carries spoken text (for the
player) and a data payload (for the wingbrains).

## Decisions Requiring User Input

- **U1 D2 location.** **Answered (2026-12-26):** own subproject `radio/`.
- **U2 player net.** **Answered:** pilot-selected radio and its live tuned frequency, power and
  volume. Both Mi-24 seats share the pilot's radio selection and tuning. The copilot's local
  radio/ICS control is subject to cockpit verification.
- **U3 gated speech.** **Answered:** every wingman line goes over the radio; `wingman-lost` stays
  Petrovich on the intercom.
- **U4 scope.** **Answered:** wingmen stay on one fixed net; channel changes stay WB-9. The original
  R-863 channel 0 designation is superseded by an explicit frequency (U5).
- **U5 frequency source.** **Answered:** support preset channels and direct frequency entry where
  the aircraft provides them. On radios with both, the cockpit mode switch selects the source.
  Proposed: configure a fixed wingman net frequency in Hz at startup, shared by all wingmen.
- **U6 volume.** **Answered:** scales loudness, the way Petrovich's ICS volume already does.
- **U7 speech→data.** **Answered:** body-layer rules (the matched rule and its slots are the data).
- **U8 filing.** **Answered:** `radio/` with its own `ROADMAP/`. Proposed: prefix `RA-`; WB-8's
  entry becomes `RA-1` (WB-8 retired, never reused); WB-9/WB-12 "Needs" point at `RA-1`.
- **U9 design.** **Answered:** approved the diagram, layer split, fixed net configuration (U5), and U8 filing.

## Facts

| Fact | Source |
|---|---|
| Pilot radio selector arg 455; position 0 = R-863, 2 = R-828, others outside WB-8 | cockpit research and SRS `Mi24P.lua` |
| R-863 device 49, R-828 device 51. Start with protected `get_frequency()` reads. | SRS; repo research `2026-09-07-petrovich-perception-export.md` |
| Power R-863 arg 375, R-828 arg 373; volume R-863 511, R-828 339; SPU-8 radio volume pilot 453, operator 657 | switch reference |
| Copilot arg 659 is a source selector in SRS and Chuck's guide, conflicting with U2. Arg 660 is the separate ICS/radio switch; its audio effect is unverified. | [SRS](https://github.com/ciribob/DCS-SimpleRadioStandalone/blob/master/Scripts/DCS-SRS/Scripts/DCS-SRS-Modules/Mi24P.lua), [guide](https://assets.chucksguides.com/pdf/DCS%20Mi-24P%20Hind%20Guide.pdf#page=99), `mi24p-command-surface.md` |
| Cockpit audio plays on Windows; the SPU-8 gate and volume scaling are applied per line right before playback | `aircraft-layer/src/collector/audio_sender.py` |

## Design

```mermaid
flowchart LR
  EX["Export.lua: seat, selection, audio controls,<br>power and tuning inputs"] -- on change --> COL["Aircraft-specific resolution<br>collector GET /radio/state"]
  COL --> R{"radio service"}
  PT["radio PTT transcript"] --> BL["body-layer: match → data<br>{command, slots}"]
  BL -- "POST /transmit from player" --> R
  BL -- "PUT /members with frequency_hz" --> R
  R -- "GET /receive: transmission + recipients on that frequency" --> BL
  BL -- "rule runs for recipients only;<br>readback = POST /transmit from wingman" --> R
  R -- "/speak voice wingman + frequency" --> AA["audio-adapter"] --> PL["collector playback:<br>radio gate + radio volume"]
```

| Layer | Owns |
|---|---|
| aircraft-layer | Exports raw cockpit samples on change, resolves aircraft-specific radio paths, serves them through `GET /radio/state`, and applies the receive gate at playback. |
| audio-adapter | `/speak` takes optional `frequency_hz`, passed through to the collector with the audio. |
| radio (new) | Members and their frequencies; the player's transmit frequency; who receives a transmission; forwards wingman speech to audio-adapter tagged with its frequency; transmission log. Knows nothing of rules or wingman behaviour. |
| body-layer | Registers its wingbrains; turns a radio transcript into `{command, slots}` and transmits it; polls `/receive` and runs the rule for the recipients only; wingman lines (readbacks, triggers) become transmissions. |

### Cockpit radio contract

Aircraft-layer resolves the active seat's effective transmit and receive paths. Each path exposes
the selected radio and tuned frequency in Hz when available. The receive path also exposes effective
gain. Each aircraft integration resolves seat selection, radio power and audio routing.

On dual-mode radios, resolve the frequency from the active mode selected by the cockpit switch.
In preset mode, use the tuned frequency reported by the radio or resolve the selected channel through
that radio's preset table. In direct mode, use the tuned frequency or decode the frequency entry.
If the active tuning cannot be resolved, the path is unavailable. The radio service routes both
modes using the same Hz value. Wingmen register their own frequencies independently of cockpit presets.

| Aircraft | Tuning and seat controls | Delivery |
|---|---|---|
| Mi-24 | Preset channels only. The pilot selects the radio and channel for both seats. Copilot radio/ICS routing is to be verified. | WB-8 |
| Mi-8 | A switch selects preset or direct tuning. Each seat has its own radio selector and volume. Either seat can change the shared tuning of a radio. | Future |
| Gazelle | Direct frequency entry. Either seat can change the frequency. | Future |
| Ka-50 | A switch selects preset or direct tuning. Single seat. Petrobrain reads radio state and handles wingmen and their communications independently of Petrovich. | Future |

### Radio service (`radio/`, stdlib HTTP, no runtime dependency on other subprojects' code)

- `PUT /members` `{host, members: [{id, frequency_hz}]}` replaces that host's set. Frequencies are
  positive integer Hz values. Body-layer registers the configured net on change and every 5 s so the
  radio service can recover its membership after a restart.
- `POST /transmit` `{from, speech, data}` uses the resolved transmit path from `/radio/state` for
  the player, or the registered frequency for a member. Transmit eligibility is independent of
  receive gain. Recipients = members within 1 kHz, sender excluded. Member speech →
  `/speak {text, voice: "wingman", frequency_hz}`. Returns `{seq, frequency_hz, recipients}`.
- `GET /receive?host=&after=` → transmissions with recipients for that host, bounded ring.
- `GET /state` for debugging; JSONL transmission log (`--transmission-log`).
- Every transmission is logged with frequency and recipients, also when nobody receives it.

### Player hearing (collector playback)

A line with `frequency_hz` plays only if the active seat's resolved receive path is tuned within
1 kHz. For the Mi-24, both seats use the powered, pilot-selected R-863 or R-828 for transmit
and receive. Receive gain is radio volume × the listening seat's SPU-8 radio volume, using
`scale_wav_volume`. Verify whether the copilot's local
radio/ICS mode gates playback or PTT before wiring it into either path. Apply the gate just before
playback and fail closed without a resolved receive path. Untagged lines (Petrovich, `wingman-lost`) keep the
existing SPU-8 gate.

### body-layer

- Radio transcript → matched token + slots (unchanged matching). Not understood → dropped, as WB-4.
  Understood → `POST /transmit {from: "player", speech, data: {command: token, slots}}`.
- `/receive` polled on the crew loop. For each command transmission: `WingmanRadio.command` with
  `WingmanScope` limited to the recipients; readback order as WB-4 (first full, others number).
- `WingmanSpeech` keeps its worker and PTT wait; it transmits `{from: "wingman-<n>", speech, data:
  {kind: "readback"|"trigger", ...}}` instead of `/speak`.
- `--radio-url` enables wingman radio and requires a fixed net frequency in Hz. Omit the URL to
  disable wingman radio, logged at startup. Wingman speech always uses the radio service.

## Stages

| Stage | Content | Checks |
|---|---|---|
| 1 aircraft-layer | Export radio state + debug flag log; verify copilot mode and routing; schema, cache, endpoint; playback radio gate | `subproject-checks aircraft-layer --verify`; parse, gate, volume, pilot tuning shared across seats, no-state tests |
| 2 audio-adapter | `/speak` `frequency_hz` pass-through | `--verify` |
| 3 radio | New subproject: pyproject, CLAUDE.md, README, ROADMAP `RA-`, run script, launcher entry; service | `--verify`; recipients, player tx rules, explicit Hz registration, same routing for equal frequencies from either tuning mode, restart re-register |
| 4 body-layer | Client, transmit, receive, scope limit, speech via radio | `--verify`; routing, recipients-only, off-frequency silence |
| 5 review | Full suites of all four; `review.md`; roadmap | |

## Verification

- Fast tests per stage; full suites at DoD.
- Review the cockpit contract against the future aircraft cases. Check that the selected tuning
  mode controls frequency resolution and that seat-local controls can coexist with shared tuning.
- Check cockpit evidence for `get_frequency` on devices 49/51, pilot selector mapping and copilot
  radio/ICS routing before implementation. The flag-gated Export log can capture unresolved
  telemetry on the first flight. Live verification is optional under the current agreement.

## Risks

- `get_frequency` may not work on these devices; then the radio is deaf until fixed (fails closed).
- Readback latency grows by up to one crew poll (1 s default).
- One more service to start; without it wingmen are unreachable.
