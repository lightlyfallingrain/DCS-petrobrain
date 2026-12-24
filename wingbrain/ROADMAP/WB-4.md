# WB-4 — Player commands, stage 1: speed, heading, altitude over the radio PTT

- [x] **WB-4 — The player commands wingmen by voice on the radio PTT: "speed <value>", "heading
  <value>", "altitude <value>". The audio adapter records the whole radio press, tags it RADIO or
  ICS, and sends RADIO to the wingbrains and ICS to Petrovich. Wingman rules get their own
  triggers.** #status/done Filed 2026-11-19 from
  `docs/concept/wingbrain.md`, "Commands from player", stage 1. Needs `[[WB-3]]` and `[[BL-17]]`'s
  rule engine. Cross-subproject: audio-adapter (capture, routing) and wingbrain (rules).

  > *"Wingbrain gets commands not from ICS, but radio. Therefore audio capture needs to listen to
  > full radio trigger (VOIP) press and record. Attach metadata to recording that tells*
  > *- ICS/RADIO*
  > *- if radio, then frequency of radio channel. SPU-8 selector tells us which radio is selected
  >   (R-8xx) and from that radio we get active channel and from that the frequence that channel is
  >   set to.*
  > *In audio-adapter route RADIO commands to wingbrain, ICS commands to Petrovich. Before radio
  > interface is built, simply ignore the frequency and send all commands to wingbrain(s)."*
  >
  > *"Stage 1:*
  > *- simple player commands:*
  >     *- "speed <value>"*
  >     *- "heading <value>"*
  >     *- "altitude <value>""*

  Commands are `[[BL-17]]` rules: fixed wording, typed slots, a handler that calls `[[WB-3]]`'s
  actions. BL-17 is parked (2026-11-18), but its rule engine is merged on `main`; this milestone
  needs only what is there.

  **Decided 2026-12-24** (`plans/wb-4-radio-commands/plan.md`):

  - Every radio command goes to every AI wingman; addressing by number stays `[[WB-9]]`.
  - The wingmen answer with a short readback in a second Piper voice (`en_US-ryan-medium`).
    Wingman communication proper is its own roadmap item; WB-4 keeps commands simple.
  - Radio commands are `when.speech` rules with category `wingman`, matched against radio clips
    only. Trigger rules gain role `wingman`, which binds only wingman triggers: `wingman-start`,
    `wingman-arrived`, `wingman-damaged`, `wingman-separated`, `wingman-lost` (Petrovich speaks).
  - Altitude without "radar"/"barometric": radar below 700 m, barometric at or above.
  - The trigger's radio stop now records a radio clip instead of discarding it.

  **Done 2026-12-24** (merged into `experiment/codex`, DoD self-review). No live flight yet;
  `en_US-ryan-medium` must be downloaded where Piper runs.
