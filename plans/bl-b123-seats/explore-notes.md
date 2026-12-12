# BL-B123 — Pilot and copilot seats: explore notes (2026-12-12)

Petrobrain is a hobby add-on for the DCS World video game; the seats, the 9K113 and attack runs here
are simulated game systems.

Entry: `body-layer/ROADMAP/BL-B123.md`. Scope for this pass: **design only, no implementation**
(user, 2026-12-12: *"design BL-B123. Do not implements"*).

## What already exists (checked 2026-12-12, main `6bfc5c4c`)

- **Seat signal:** `ParkedFlightState.player_seat` (`"pilot"`/`"operator"`) from `Export.lua`'s
  camera-based `apw_seat`; `seat-pilot`/`seat-copilot` effector triggers fire on a change between
  two known seats.
- **"No optic while he flies" is built** (BL-16, U6 answered 2026-11-18): `ConsolePerceptionRunner.
  run_once(flying=...)` clamps the chosen optic to `UNAIDED_OPTIC` while
  `CrewState.has_controls`, both modes (`body.py` ~L1486). Binoculars and 9K113 denied, naked eye
  continues.
- **Stubs waiting for this item:** `CrewState.seat` (always `"copilot"`), `hands_free`
  (`= not has_controls`), `eyes_free` (always `True`) — `belief/crew_state.py`; BL-17 rule gates
  read them (`plans/speech-rules/plan.md` D16).
- **Cockpit mask:** only `STATION_CO_PILOT` is populated (`perception/cockpit_mask.py`, keyed per
  station by design, D6).
- **Sequence files** all say `petrovich-role | copilot`.
- **Settled 2026-11-17** (entry): Petrovich as pilot may *read* the ASP-17V, never write it.
- **BL-16:** control authority persists across a seat swap (memory
  `project_petrovich_operates_opposite_seat`, refined 2026-10-31).

Seat × flying matrix shown to the user:

| | Petrovich not flying | Petrovich flying |
|---|---|---|
| player in pilot seat → he is copilot | eye, binoculars, 9K113 (today) | naked eye only (built) |
| player in front seat → he is pilot | **new** | naked eye only (built) |

## User answers, verbatim (2026-12-12)

> *"1 - overlay flying = Petrovich flying, though not Petrobrain flying. Naked eye contacts yes,
> especially someone firing (at us!).*
> *2 - rear seat needs it own mask, I have to measure it*
> *3 - any 9K113 related command "unable". "Launch" -> "unable".*
> *4 - keep the target, continue guidance with o'clock. If player hands over controls (likely) stop
> guidance. Player jump to plot seat: keep the target, keep guidance, is Petrovich has controls keep
> them until Player commands hand back.*
> *5 - Sometimes. He would scan then. Actual use case for copilot flying would be pilot doing
> navigation, looking at maps, etc hands off controls. We're not modeling that for Petrovich.*
> *6 - I will create lua rules for what he needs to do. Now, just flying and looking around is
> enough."*

Questions they answer (as asked):

1. Front seat on the 9K113 with the overlay flying — what does he do as pilot?
2. Does the rear seat need its own mask?
3. 9K113 commands spoken from the front seat?
4. Seat swap mid-task (target held, attack run under way)?
5. Pilot seat, not flying — real case? binoculars?
6. Pilot-seat switches he should work?

## Reading (main loop; to be checked by goal-aligner/Architect, not settled)

- **(1)** ED's AI overlay flying counts as Petrovich flying for the hands rule — already true
  (`has_controls` covers mode 2). His pilot job: naked-eye scan and callouts, **being fired on is
  the top priority callout**.
- **(2)** Rear-seat (`pilot` station) mask is a **user measurement**, a dependency. Until it exists
  the design needs a stated interim (placeholder mask, or reuse the front mask flagged as such).
- **(3)** Every 9K113 command (sight/slew/track/launch, and anything else in the sight family) from
  the player in the front seat → **"unable"**. Per memory `project_say_again_vs_unable`, "unable
  <because>" is best; exact wording open.
- **(4)** Swap pilot→front (he becomes pilot): **keep the target, continue guidance as o'clock
  calls**. If the player then hands him the controls (the likely next move) — guidance stops
  (he is flying; the overlay aligns). Swap front→pilot (he becomes copilot): **keep the target, keep
  guidance**; if he has the controls he **keeps them until the player commands the hand-back**
  (BL-16 rule unchanged).
  - Open: "guidance" here = BL-14 attack-run alignment words. In the front-seat case who owns the
    sight target — does his kept target become something he *tells* the player (o'clock) rather
    than slews to?
- **(5)** Pilot seat, not flying: **real but occasional** — he scans. Binoculars presumably allowed
  (hands free, no 9K113) — *assumption, confirm*. The real-world reason a pilot takes hands off
  (navigation, maps) is **not modelled**.
- **(6)** No pilot-seat switch work now; the user will write Lua rules later. **Scope: flying and
  looking around.** Sequence-file `petrovich-role` must still stop copilot sequences running while
  he is pilot.
