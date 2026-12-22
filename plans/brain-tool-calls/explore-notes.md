# BR-2 — explore notes (accepted intent)

Older rounds verbatim: `git show 93de149e0dbeea7d79f38ba998471a27d32f588c:plans/brain-tool-calls/explore-notes.md`
and `docs/acceptance/2026-11-16-br2-brain-sortie-feedback.md`.

## Standing (2026-10-31, 2026-11-01, 2026-11-16)

- Wake word routes to the brain; without it, the phrasebook answers fast (A4). The brain runs only when prompted (A10).
- Commands understood by the brain: read back and do. Weapons, sight and flight are fixed-phrase only (U2, A8).
- "Stand by" first; 2–6 s is fine; never more than 1 min. No brain: "Unable, no brain." (U3 wording set.)
- Primary role (user, 2026-11-16): *"free-text and complex questions or complex commands. To answer/act brain needs
  access to the complete tool set"*. Phrasebook-shaped questions are basic-function tests.
- "Which one" names position and type. Lists are short, most important first, and say "nothing" when empty.
- Pilot's examples: next waypoint → heading + km; "scan along the route to waypoint 3" → "scanning";
  "what lies between us and target area"; "where are air defences".

## 2026-12-22 (user)

- Sequencing (X-T33): BR-2 *"so that it uses the lua rules"*.
- *"the speech template lines may change. For brain actions a safer approach is the lua funtion key and parameters."*
- Answers to the re-check: *"5 - finish when speech is free / 8 - "seen earlier" / others as recommended"*:
  1. "Uses the Lua rules" = brain commands are the speech rules (id + params), new rules reachable without brain code.
  2. Eligible: every `always` rule except engage, disengage, weapons_armed/safe, observ_on/off, point, launch.
  3. Order: rule commands + basic fixes first, then free text.
  4. Corridor target: the one named, else the selected target, else "unable, which target?".
  5. Interrupted answer: finish when speech is free (re-rendered then).
  6. At most 4 items, then "and N more".
  7. Danger order: type and range by the threat-levels table, until "tracking us" exists.
  8. A unit not visible now: "seen earlier".
  9. Route-leg scan reports contacts as found, like the phrasebook scan.
- Facts that changed since 2026-11-16: IFF exists (BL-B12), so seen units carry inferred verdicts. "Briefed" =
  the brief page area picture (pilot-typed known enemy areas, friendly circles, frontline). The briefing threat
  line names weapon classes only, with no position. The hidden-unit threat source is gone.
- Design approved (*"yes"*). *"For stage 2 and 3 a comprehensive query tool set from body/belief is important. Brain
  layer must independently query for information that it needs to answer/action."*
