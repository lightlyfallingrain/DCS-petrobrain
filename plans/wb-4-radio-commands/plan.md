# WB-4 — Player commands wingmen on the radio

Roadmap: `wingbrain/ROADMAP/WB-4.md`. Context: Petrobrain is a single-player DCS World video-game add-on.
Built on `feature/wb-2-lifecycle` with WB-2 and WB-3 as one combined feature (user, 2026-12-24).
Workflow: non-agentic (self-review only; merge needs the user's word).

## Goal

The player presses the stick trigger to its radio stop and says "speed 200", "heading 320" or
"altitude 300". Every AI wingman does it and answers with a short readback in its own voice. Wingman
communication proper (radio layer, procedure, addressing) stays in WB-8/WB-9: commands are simple.

## Decisions Requiring User Input

- **U1 addressing.** **Answered (2026-12-24):** every radio command goes to every AI wingman.
- **U2 answer.** **Answered:** short readback in a second Piper voice.
- **U3 trigger role.** **Answered:** build the `wingman` role for trigger rules in WB-4, with
  wingman-specific triggers; player-cockpit triggers are of little use to a wingbrain (user,
  2026-12-24).
- **U5 wingman triggers.** **Answered:** `wingman-arrived`, `wingman-damaged`, `wingman-separated`,
  `wingman-start`, and `wingman-lost` with Petrovich speaking.
- **U4 altitude reference.** **Answered:** as Petrovich: optional "radar"/"barometric"; without one,
  radar below 700 m, barometric at or above.
- **Wingman voice.** **Answered:** `en_US-ryan-medium`, set by `--wingman-voice`; needs downloading
  into the Piper voices folder.
- **Design diagram and layer split.** **Answered (2026-12-24):** approved, with the five wingman
  triggers and `en_US-ryan-medium`.

## Design

```mermaid
flowchart LR
  T["stick trigger<br>intercom stop / radio stop"] --> CAP["capture: clip + channel ics/radio"]
  CAP --> AA["audio-adapter /transcribe:<br>rules + prompt of that channel"]
  AA -- "transcript + channel" --> BL{"body-layer<br>dispatch by channel"}
  BL -- ics --> P["Petrovich (unchanged)"]
  BL -- radio --> WR["wingman rule (category wingman)"]
  WR --> WB["WB-3 wingman.* actions → wingbrains"]
  WR -- "readback lines" --> RB["'Two, heading three two zero.'<br>'Three.'"]
  WT["wingbrain tick: start, arrived,<br>damaged, separated, lost"] --> TR["trigger rule, role wingman<br>(for that wingman)"]
  TR --> WB
  TR -- lines --> RB
  RB -- "POST /speak voice=wingman" --> AA2["audio-adapter: wingman Piper voice"]
```

| Layer | Owns |
|---|---|
| Capture (audio-adapter) | Records while the trigger is at either stop; tags the clip `radio` if the radio stop was reached during the press, else `ics`. Replaces today's discard. |
| Audio-adapter server | Keeps one rule set per channel: each is collision-checked, matched and prompted on its own, so Petrovich's "speed <x>" and the wingman's do not clash. Transcripts carry `channel`. `/speak` takes `voice: "wingman"`. |
| Rules (Lua) | Radio commands are `when.speech` rules with category `wingman`; handlers call WB-3's `wingman.*` actions and `say` the readback. Trigger rules bind wingman triggers with role `wingman`. |
| Body-layer | Routes radio transcripts to wingman rules only; never to Petrovich, his brain or "say again". Speaks wingman lines through the wingman voice with the flight number in front. |

### Channels

- **Wire.** `PUT /rules` gains `channel` per rule (`"ics"` default, `"radio"` for category `wingman`).
  `POST /transcribe` already has `channel`; `KNOWN_CHANNELS` gains `radio`. `TranscriptEvent` gains
  `channel`; body-layer reads a missing one as `ics`. `/debug/say` takes an optional `channel` for
  test flights.
- **Matching.** One `RuleRegistry` per channel, swapped together under one version. A radio clip is
  decoded with a prompt built from radio rules only (passed as the explicit prompt, the way the second
  pass already does); the ICS prompt and its mode fitting stay as they are. The prompt-overflow check
  covers both.
- **Category `wingman`.** Gate always passes; no crew mode. Never offered to Petrovich: excluded from
  his enabled ids and so from the brain's list (that takes category `always` only).
- **Not understood on the radio.** Dropped and logged; nothing is spoken (no one on the frequency asks
  "say again" in WB-4).

### Readback

- The radio dispatcher records which wingman numbers each `wingman.*` call addressed. The first
  speaks `"<Number>, <the handler's lines>"`; each other answers `"<Number>."` (concept,
  `docs/concept/wingbrain.md`, "Commands from player").
- No wingman addressed (none in the flight) → nothing spoken, logged. An action refusal for another
  reason is read back as the handler's `unable` line by the first wingman.
- Lines go straight to `AudioAdapterClient.push_speech(text, urgent=False, voice="wingman")`, logged in
  the speech log; Petrovich's speech scheduling is not involved.

### Rules (`config/rules/wingman.lua`)

| Rule | Wording | Action | Readback |
|---|---|---|---|
| `wingman_speed` | `speed <speed_kmh:quantity>` | `wingman.fly{speed_kmh}` | "Speed 200." |
| `wingman_heading` | `heading <heading_deg:heading>` | `wingman.fly{heading_deg}` | "Heading three two zero." |
| `wingman_altitude` | `altitude <altitude_m:quantity> [<reference:radar\|barometric>]` | `wingman.fly{altitude_m, ref}` | "300 meters." / "800 meters barometric." |

- **Heading** is true: the Mi-24P compass and HSI read true heading (measured,
  `aircraft-layer/dcs-export/Petrobrain/flight_desired.lua`), which is what WB-3's `fly` takes.
- **Altitude reference.** `wingman.fly` accepts `altitude_m` without `ref` and resolves it with
  Petrovich's `resolve_altitude_reference` (700 m cap, no current reference → barometric below the cap
  unless "radar" is said). U4 says radar below 700 m by default, so the wingman action passes
  `requested=None, current="radar"` — the cap then decides. Returns `barometric` for the readback.
- Speeds and altitudes the wingman cannot fly are clamped by WB-3; the readback repeats what was said.

### Wingman triggers and role `wingman`

`when.trigger(name, "wingman", handler)`. Wingman triggers bind only role `wingman`, and role `wingman`
binds only wingman triggers; any other pairing is a load error for that binding. A trigger fires for
the one wingman it happened to:

| Trigger | Fires when (wingbrain tick) |
|---|---|
| `wingman-start` | its wingbrain starts: at mission start, or when the wingman appears later |
| `wingman-arrived` | it reaches a fly-to point (`ARRIVAL_RADIUS_M`), after the goal switches to hold or rejoin; a command from the rule replaces that |
| `wingman-damaged` | its DCS `life` is lower than at the last known reading; at most once per `DAMAGED_COOLDOWN_S` (tuning, 30 s; user 2026-12-24) |
| `wingman-separated` | it has no goal (flying formation) and is farther than `SEPARATED_M` (tuning, 3000 m, 500–20000) from the player; fires once, re-arms within `REJOINED_M` (tuning, 2000 m, must be below `SEPARATED_M`) |
| `wingman-lost` | its wingbrain stops because the unit is gone (WB-2's absent check); not on mission stop or shutdown |

- Inside a handler `param.wingman()` is that wingman's number (nil elsewhere). `wingman.*` without a
  `wingman` argument addresses that wingman; in `wingman-lost`, every remaining wingman.
- `say` lines are spoken by that wingman (`"Two, …"`, wingman voice); in `wingman-lost` by Petrovich,
  through his normal speech path.
- The wingbrain records trigger edges in its tick; the manager runs the handlers after the tick, on
  the poll thread, so rule code never runs inside a wingbrain. The player's position comes from the
  same world-objects poll the wingbrains read.

## Departures from existing patterns

- A radio press now records instead of discarding. Intent of the discard ("not speech aimed at the
  crew") holds: radio clips never reach Petrovich.
- Second rule set per channel in the adapter; the matcher, collision checks and prompt builder are
  reused unchanged per set.
- Speech that bypasses Petrovich's scheduler: wingmen are not Petrovich, and WB-8 owns radio timing.

## Stages

| Stage | Content | Checks |
|---|---|---|
| 1 audio-adapter (done, 00759b4c) | Capture channel tagging; `KNOWN_CHANNELS`; per-channel registries, prompt, transcript `channel`; `/speak` voice; `--wingman-voice`; `/debug/say` channel; RUN.md voice download | `subproject-checks audio-adapter --verify`; tests for radio press, slow press, channel match isolation, voice field, collision per channel |
| 2 body-layer (done, f4749621) | Category `wingman`; push `channel`; radio dispatch; readback; `push_speech` voice; `wingman.lua`; altitude resolution; wingman triggers and role `wingman`, `param.wingman()`, `SEPARATED_M`/`REJOINED_M` tuning and generated defaults; README; `check_rules.py` | `--verify`; tests for routing, readback forms, no wingman, ICS never runs wingman rules, each trigger's edge and re-arm, role/trigger pairing load errors, lost spoken by Petrovich |
| 3 self-review (PASS, `review.md`) | Full suites of audio-adapter, body-layer, aircraft-layer; self-review in `plans/wb-4-radio-commands/review.md`; roadmap | |

## Verification

- Fast tests while building; full suites at DoD for all three subprojects.
- `tools/check_rules.py` on the shipped rules, including `wingman.lua`.
- Live: none agreed. A debug flight could use `/debug/say` with `channel: "radio"`.

## Risks

- Whatever the radio stop does in DCS still happens (VOIP transmits; without VOIP it opens the comms
  menu). The player's binding, unchanged by WB-4.
- Whisper on a three-rule prompt may hear Petrovich wording on the radio as a wingman command; the
  full-consumption match keeps a mismatch from running.
- Wingman readback and Petrovich speech share the cockpit audio queue; they can follow each other
  closely.
- The wingman voice must be downloaded on the machine running Piper, or `/speak` for it fails (logged,
  command still flown).
