# BL-16 mode 1 lift-vector control law — alignment

## Goal check — 2026-11-20

**Verdict:** CONCERNS

Branch `goal/lift-vector`, cut at `5b76822c` (`feature/bl16-lift-vector-law`). Inputs: the user's
words in `plans/flight-desired-state/explore-notes.md` (branch `feature/bl16-desired-state-s34`),
"Mode 1 control principles" and "Stage 1–2 card, rest of the flight"; `body-layer/ROADMAP/BL-16.md`
(lift-vector item, same branch); `plans/flight-control/explore-notes.md` (2026-10-26 lift-vector
direction, 2026-11-18 break, 2026-11-19 goal-check answers and mode-1 hover);
`docs/acceptance/2026-11-20-sortie-feedback.md`; `aircraft-layer/research/2026-11-20-motion-telemetry-frames.md`,
`2026-11-20-slip-ball-recon.md`, `2026-11-18-bl16-m0-flight-axes-findings.md`;
`plans/flight-control/plan.md` (Decisions 23, 27–32); `Petrobrain/flight_control.lua` at this tip.

### Why

The player hands the helicopter to Petrovich so they can look out and work the sight. That only
helps if they can **stop watching the aircraft**: it has to fly as a competent pilot flies it, so
the player never has to wonder what it is doing. Today it does not. It holds a heading with a
standing bank and crossed controls, turns without pedal, flies the break with back-cyclic that comes
in too late and then too hard, and a voice take produced "stupid attitude changes". Mode 1 is also
the only mode another helicopter will ever have (mode 2 is Mi-24 only), so it has to be the good one.

Asking why once more: the lift vector is the user's *mechanism*, the way they fly it themselves. The
*purpose* is felt flying quality: smooth, coordinated and predictable. The plan is judged by what
the player sees from the seat (wings, ball, nose, altimeter, how fast things move), not by whether
the law solves for a 3D vector.

### Player expectations

All of these are in forward flight, in mode 1, with Petrovich holding the controls. The speed range
is Q1's answer; today it is MIN_IAS 80 to MAX_IAS 280 km/h.

- **E1 — Take without upset.** On "you have controls" or an unpark, the controls do not visibly jump
  on the first frame. Within a few seconds the aircraft settles into the desired state (heading,
  altitude, speed) through smooth, monotonic changes. No pedal kick, and no bank or pitch excursion
  the player would call an attitude change. A take that starts away from the desired state (after
  m2→m1, desired speed 200 while flying 150) gets there through a gentle transition, not a lurch.
- **E2 — Heading hold looks like a pilot holding heading.** The wings are within a few degrees of
  level, the ball is centred (raw arg 943 near its centred +0.03), and the heading is steady on the
  HSI. No standing bank against standing pedal.
- **E3 — Coordinated turns.** An ordinary turn rolls in smoothly, holds a steady bank with the ball
  centred, which means pedal goes in with the turn ("use pedals"), and rolls out on the commanded
  heading without overshooting past the band or hunting back and forth.
- **E4 — Altitude held through turns.** In a level turn, and in an ordinary turn at any bank the
  rate asks for, altitude stays in its band, because collective adds lift as the bank increases.
  The aircraft does not sag in the turn and balloon on the roll-out.
- **E5 — Break: steep, fast, measured.** Bank goes steep (60–80°) quickly, and back-cyclic and
  collective come in **promptly and in proportion**: not late, then too much. Speed stays near the
  entry speed (some fluctuation allowed). Height loss is at most about 100 m, and never below
  40 m AGL. Pedal goes toward the turn. The roll-out lands on the break heading.
- **E6 — Speed and altitude changes are coordinated.** Accelerating tilts forward *and* raises
  collective, so the aircraft does not sink. Slowing tilts back *and* lowers collective, so it does
  not balloon. A climb or descent does not swing the speed by more than its band.
- **E7 — Gentleness scales with speed.** The slower the aircraft, the softer and slower the inputs.
  Near 80 km/h nothing is abrupt, and at 250 km/h a commanded change still happens briskly. Between
  commands nothing moves for no visible reason: no "stupid attitude changes", no oscillation, no
  control hunting the player can see.
- **E8 — Envelope first, and silent.** The rotor RPM floor, retreating-blade stall above about
  250 km/h, the VRS descent cap below 50 km/h and the 40 m AGL floor are never crossed to chase a
  goal. When one of them binds, the aircraft just does less (a shallower turn, a slower climb),
  silently (E15 of the 2026-11-19 check). Low, slow, with RPM dropping: accelerate (Q-M1-2).
- **E9 — The same across the envelope.** E1–E8 hold from about 50 to 800 m AGL, and across the speed
  range from Q1's lower bound to 280 km/h. They hold regardless of how the player trimmed before
  handing over.
- **E10 — Nothing new to hear.** The law changes how the aircraft flies, not what Petrovich says.
  Readbacks, "unable", and "You have controls!" on an envelope release stay as they are. A law
  that cannot reach a value says nothing more than the existing flags already allow.

### Open assumptions

- **What "measured acceleration" is.** It serves the why if trajectory error is measured as
  *kinematic* acceleration (velocity change: along-track, vertical, and turn rate × speed), and if
  `LoGetAccelerationUnits` is used for what it is, the *felt* load: body-frame specific force with
  gravity included. Its y reading tells how long the lift vector is, and its lateral reading tells
  how well the turn is coordinated. It does not serve the why if the felt load is compared directly
  with a desired kinematic acceleration. See Finding 1.
- **What the pedal regulates.** It serves the why if, in forward flight, the pedal centres the ball
  (with the collective-torque feed-forward and a nudge into the turn), and bank owns heading and
  turn rate. In hover (later), the pedal owns heading. It does not serve the why if the pedal runs
  a yaw-rate or heading loop in forward flight. See Finding 2.
- **What gives first when the lift vector cannot be long enough.** It serves the why if the order
  depends on the manoeuvre: in a break, turn rate, then speed, with height giving way within its
  100 m budget; in ordinary flight, the user's answer to Q2. It does not serve the why if one fixed
  order is carried over from today's "floor, then altitude, then speed", or if a joint solve spreads
  the shortfall evenly across all three. See Finding 3.
- **What heading and speed refer to.** It serves the why if forward flight references the
  aircraft's own heading (the nose, true, as the HSI shows) and IAS, the units the desired state is
  written in, and lets the aircraft drift with the wind. Hover would be ground-referenced (user,
  2026-11-19, Q1 "ground speed"). It does not serve the why if the direction and length of the
  world-frame velocity vector stand in for heading and speed. In wind that flies ground track and
  ground speed, so the HSI ends up off the commanded heading, and the user has said the desired
  value is exact (sortie 2026-11-20, "desired value must be correct").
- **What "desired 3D acceleration" means at low speed.** It serves the why if forward flight down
  to Q1's bound uses the same law with softer gains (E7), and hover is a later extension of the same
  law, in which lateral cyclic translates and the pedal yaws. It does not serve the why if the
  centripetal term V·r is pushed toward zero speed, where bank-to-turn stops making sense (user:
  *"Bank in hover is not the way to change heading"*).
- **Gains by speed.** It serves the why if the gains are scheduled by IAS, or by something
  equivalent, so that E7 holds. The slip-ball calibration already shows the response to pedal
  changes with speed. It does not serve the why if one set of gains is tuned at cruise and then
  flown at 80 km/h.
- **Channels not yet calibrated** (accel x/z, velocity x/z, wind vector, AoA and sideslip getters).
  It serves the why if only channels whose sign is confirmed close a loop, and the rest are logged
  until a probe settles them. It does not serve the why if they are used because "raw telemetry"
  was asked for: a wrong sign runs away, which is worse than a slow derived value. Q4 asks which
  should come first, the probe or the law.
- **The SAU state at handover.** It serves the why if the law behaves acceptably with the K/H/T
  channels on and off, or the plan states which one it assumes. It does not serve the why if it is
  tuned in one state and silently misbehaves in the other: M0 showed attitude spread roughly three
  times smaller with the SAU on.
- **Per-aircraft profile.** It serves the why if gains, curves, limits and rotor direction live in
  one Mi-24P profile table (BL-16, user). It does not serve the why if they are scattered across
  module constants. This is already decided, so it is listed only so that the plan carries it.

### Findings

1. **The felt load is not the acceleration to steer by, and treating it as one makes the aircraft
   sink in every bank.** Lens: world truth.
   - **Assumption:** "Read acceleration from raw telemetry, what a pilot feels" is filled with
     `LoGetAccelerationUnits` used as the measured acceleration in the error "desired minus
     measured". The research note's own first approach recommends exactly this for the vertical
     channel: use y in place of the VS derivative.
   - **In the sim:** that reading is body-frame specific force with gravity included (research note,
     finding 1; M0 measured y at 0.69–1.35 g in near-level cruise). In a level turn at 60° bank, y
     reads about 2 g while vertical acceleration is zero, and the lateral reading is about zero
     because the turn is coordinated.
   - **The pilot would see:** a vertical channel that reads "+1 g too much" in a 60° bank cuts
     collective in every turn and break, so the aircraft sinks (against E4 and E5) and balloons on
     the roll-out. Unfiltered, the same reading at 140 Hz also carries rotor vibration (the
     0.69–1.35 g spread in near-level cruise), so the controls hunt (against E7).
   - **Grounded in:** `2026-11-20-motion-telemetry-frames.md` finding 1, which says gravity is
     included and the frame is the body; the M0 numbers; and the user's own framing that the
     reading is what a pilot *feels*. The physics is the agent's own, but the frame and gravity
     facts are the research note's.
   - **Suggests:** keep the two uses apart. The felt load tells how long the lift vector is (y) and
     whether the turn is coordinated (lateral), which is the same thing the ball shows. The
     trajectory error is kinematic: velocity change, and turn rate × speed. The plan should say
     which signal closes which loop.

2. **A "tail-rotor force loop" that regulates yaw or heading rebuilds tonight's crossed-controls
   heading hold.** Lens: purpose / crew sense.
   - **Assumption:** "Pedals as a tail-rotor yaw-force loop" (BL-16 item) is read as the pedal
     closing on yaw rate or heading error, while bank closes on turn rate. Two loops then own the
     heading.
   - **In the sim:** that is the failure the user flew: *"Petrovich increased left pedal quite a lot
     -> left yaw -> bank right to compensate -> ends up maintaining heading with right bank"*. Today's
     `phi_i` integrator on the turn-rate error is the bank half of it.
   - **The pilot would see:** a standing bank against standing pedal, with the ball off centre
     (against E2 and E3).
   - **Grounded in:** the sortie feedback of 2026-11-20 (the take, and "use pedals" in turns); the
     slip-ball calibration (the ball is centred by feedback, *"not straightforward function of pedal
     deflection"*); and the user's *"Bank in hover is not the way to change heading"*, which implies
     bank is the way in forward flight.
   - **Suggests:** in forward flight the pedal owns the ball: centre it, with the torque
     feed-forward ("more collective → more right pedal") and a nudge toward the turn. Bank owns
     heading and turn rate. Only one of the two owns heading at any speed, and the handover between
     them belongs to hover, which comes later. Q6 settles how much pedal into a break, beyond
     centring the ball, the user wants.

3. **One fixed priority order contradicts the break.** Lens: purpose.
   - **Assumption:** when collective is capped (RPM floor or blade stall), the new law keeps the
     existing saturation order, "floor, then altitude, then speed" (Decision 23's test list).
     Alternatively, a joint solve spreads the shortfall over all three components.
   - **In the sim, and in the user's words:** in a break the user wants a fast turn and *"Keep the
     speed up at about what is was when starting the break"*, with *"Moderate altitude drop allowed
     (~100 m, but never below 40 m AGL)"*. So in a break, height gives way first, within its budget,
     and speed is kept. When low, slow and losing RPM: *"accelerate"*, so speed comes before height
     there as well.
   - **The pilot would see:** with "altitude over speed", a break bleeds speed to hold height,
     which is exactly *"pulls too much cyclic and speed drops fast"* (against E5). With an even
     spread, every manoeuvre goes vaguely soft.
   - **Grounded in:** `plans/flight-control/explore-notes.md`, the 2026-11-18 break and speed notes
     and the 2026-11-19 Q-M1-2 answer.
   - **Suggests:** the order is part of the manoeuvre, carried with the desired state the way the
     break's rate override already is, and the envelope always comes first. The order for ordinary
     turns is Q2.

4. **"The lift-vector law fixes the erratic voice take" has not been shown.** Lens: purpose, the
   non-obvious case.
   - **Assumption:** the off → mode 1 "weird control writes" on the Stage 1–2 card are a
     flying-quality problem, so the new law is their answer (explore notes: *"the lift-vector law is
     the planned answer to mode 1's flying quality"*).
   - **In fact:** nothing has diagnosed them. That card ran the new mode authority (Stage 2), and
     the same flight also unparked to off instead of mode 1, which points at the take path. If the
     cause is the seed, a stale goal or the authority, the new law inherits it.
   - **The pilot would see:** the same erratic take on the first lift-vector flight, with two
     possible causes and no way to tell them apart. BL-16 kept the law on its own stage precisely so
     that *"a bad flight has one cause"*.
   - **Grounded in:** the explore notes, "Stage 1–2 card, rest of the flight"; the BL-16 lift-vector
     item.
   - **Suggests:** the plan treats E1 as something the law must not break, not something it repairs,
     and the take is retested on desired-state Stages 3–4 before the law flies. This is a
     sequencing note; nothing here needs the user to answer it.

5. **Vignette: a break entered at about 100 km/h.** Lens: the envelope.
   - **Situation:** the break keeps speed "about what it was". At 100 km/h, though, the plan's
     kinematic bank for the break rate (about 40°/s) is around 70°. At that speed a steep, loaded
     turn costs speed quickly. If IAS sinks under MIN_IAS minus the margin for `ENV_HOLD_S`, the
     envelope hands back, "You have controls!", in the middle of a 70° bank, low.
   - **The pilot would see:** a hand-back at the worst moment.
   - **Grounded in:** the merged `check_envelope` (the IAS release is still live; the bank release
     was removed under F-M1) and E7, "the slower, the more gentle".
   - **Suggests:** at low entry speed, a break is gentler (a lower turn rate) rather than released.
     This follows from E7 and E8, and it is a question only if the user disagrees.

### Questions for the user

1. Does this law fly forward flight only, with hover later as you said? And what is the slowest
   speed it should fly: today's 80 km/h hand-back, or down to about 50 km/h (the VRS limit), since
   25–50 km/h was "acceptable" in your hover answer?
2. In an **ordinary** turn, when the rotor cannot give more lift (RPM or blade stall), what gives
   first: turn rate (shallower turn), altitude or speed? (Recommend: turn rate first, keeping height
   and speed. A break keeps turn rate and speed and gives height within 100 m, as you said.)
3. When you hand over, are the SAU channels usually on? Should mode 1 fly the same with them off?
4. Some telemetry axes still lack a confirmed sign: forward and sideways acceleration, and velocity
   north/east. Fly a short probe before the law, or fly the law first on what is already confirmed
   and add the rest later? (Recommend: law first; probe rows on the same card.)
5. Holding a heading in a crosswind: hold the **nose** on the commanded heading and drift with the
   wind (what the HSI shows), not the ground track. Agreed? (Recommend: nose heading, which keeps
   the desired value exact.)
6. In a break you said "pedal to direction of turn". Is that the pedal it takes to keep the ball
   centred, or a deliberate extra yaw into the turn, ball off centre, to tighten it?

## Plan check — 2026-11-20

**Verdict:** CONCERNS

Plan: `plans/flight-lift-vector/plan.md`, architect pass + same-day amendment for U1–U7, branch
`feature/bl16-lift-vector-law` tip `2c42e2f9`. All six goal-check questions were answered by the
user and traced below; U5's extra pedal, the felt-load collective loop, and the Q6 ball-offset
target were checked against the full plan text (grep, not just the amendment header) and found
nowhere left as live design — fully superseded. U8 ("no floor") is a different story: see Finding 1.

| expectation | stage | status |
|---|---|---|
| E1 — take without upset | I, LV-0 card | met |
| E2 — heading hold, wings level, ball centred | D, F; LV-1 | met |
| E3 — coordinated turns, pedal with the turn | D, F; LV-1 | met |
| E4 — altitude held through turns | E (feed-forward on bank); LV-1 | met |
| E5 — break: steep, fast, measured | G (break chain), LV-2 | met |
| E6 — speed/altitude changes coordinated | C, G (slowing-down rule); LV-1 | met |
| E7 — gentleness scales with speed | B (schedule G(V)); LV-1 | met, undermined at the low end — Finding 1 |
| E8 — envelope first, silent | G (priority chains); LV-1/LV-2 | met |
| E9 — same across the envelope, any speed (Q1) | LV-1 (forward scope) → deferred → LV-3 (λ blend, ground-speed ref, pedal yaw loop) | met in LV-1's declared scope; the gap between that scope and Q1/U8's "any speed, no floor" is Finding 1, not closed by the LV-3 deferral |
| E10 — nothing new to hear | U1 removes `TOO_SLOW` speech; U8 removes the clamp-readback that would have added a new line | met |

Goal-check findings 1–5: all five resolved in the plan as built (no felt-load channel closes a loop,
sect. E; pedals never run a heading loop in forward flight, sect. F; priority order travels with the
manoeuvre, sect. G; the law is explicitly not assumed to repair the erratic take, sect. I, LV-0
retests it alone; the slow-break vignette is now a carded LV-2 row, U6).

Open assumptions (goal check): all eight settled the way that serves the why — kinematic
acceleration for trajectory error (A, E), pedal-centres-ball with bank owning heading in forward
flight (D, F), per-manoeuvre priority order (G), nose heading/IAS in forward flight with
ground-speed only near hover (C, U2), the λ blend as the hover extension of the same law (diagram 5),
speed-scheduled gains (B), unconfirmed channels logged-only and gated on LV-0 (A), and the SAU state
the law assumes stated explicitly (off, U4). No silent assumption-filling found among these eight.

### Findings

1. **U8's final answer ("no floor") was never carried into the plan's own design text, and the
   stale text describes a mitigation that no longer exists.** Lens: world truth / internal
   consistency.
   - **Assumption:** the plan's closing paragraph (U8) says the implementer should apply "no floor"
     "wherever the plan above still says 'floored at 50 km/h' or 'until LV-3'" and names four places
     (Affected Modules, the LV-1 build, the Co-moving table, the LV-1 card's low-speed rows).
   - **In the plan:** at least three more places still say the floor protects LV-1 and were not
     named: diagram 5 (`Blend, 25 to 50 km/h`, `λ = 1 throughout and the commanded speed floored at
     50 km/h`), diagram 6 (`LV1[... commanded floor 50 km/h]`), the "Removed and kept" table
     (`MIN_IAS_KMH` row: "50 km/h in LV-1, removed in LV-3"), the Tests section ("a take at 40 km/h
     is accepted and flown to the 50 km/h floor without a jerk (LV-1)"), and — the one that matters
     most — the Risks & Unknowns entry itself: *"LV-1 below 50 km/h is flown by the forward law with
     gentle gains, no ground-speed reference and no pedal yaw loop. **The commanded floor keeps the
     law from being asked to go there**; a sag below it is a gentle return, watched on the 70 km/h
     take row."* That sentence is now false: U8 removed the floor, so a *commanded* speed below
     50 km/h is no longer refused or clamped — the law will be asked to go there, in LV-1, with no
     ground-speed reference and no pedal yaw loop, and the one card row that would watch this ("a
     voice take at about 70 km/h") never goes below 50.
   - **The pilot would see:** exactly the gap the architect's own (overruled) U8 recommendation
     warned about — "a 'speed 20' command would be flown by the forward law with no ground-speed
     reference and no pedal yaw loop" — except now untested and undocumented as live risk, because
     the Risks section still reads as if the floor prevents it.
   - **Grounded in:** `plan.md` lines 152, 229, 235–236, 260–262, 434, 470–474, 497, 517, 540,
     593–594 (`grep -n "50 km/h\|floor" plan.md`) against the final U8 answer at lines 657–663.
   - **Suggests:** this is the user's own informed risk ("what does not work, I will bring back and
     we fix," Q1) and not a reason to reopen U8 — but the Implementer is working from a document
     that still tells a different story about what protects LV-1 below 50 km/h in at least seven
     places, three of which the amendment's own fix-list missed. The Risks entry should say plainly
     that nothing protects LV-1 below 50 km/h except the gain schedule, and the LV-1 card should gain
     a row near the new floor-less bottom (e.g., a voice take or a slow command at 20–30 km/h) so the
     first time this is seen is a card, not a flight.

2. **The SAU-on-at-handover rule has no stage or ID to carry it, and is explicitly excluded here.**
   Lens: purpose / crew sense.
   - **Assumption:** `explore-notes.md`'s "SAU in mode 1" section records a user rule independent of
     SAU stage 2 — "whenever mode 1 hands the controls to the player (mode off), switch SAU H, K, T
     (and B) ON" — with the effectors already named
     (`body-layer/config/sequences/mi-24p/switch-reference.md`). The plan (line 577) says this rule
     "is independent of this law and not part of this plan," and the card preamble (line 445–448)
     only reacts to it conditionally ("if the separate rule is built before a card is flown...").
   - **In fact:** I checked `body-layer/ROADMAP/BL-16.md` (the lift-vector item's own source branch),
     `todo/todo/` and `todo/backlog/`, and grepped the graph (not indexed past 2026-11-17, so a miss
     here is weak evidence, confirmed with grep too) — this rule exists nowhere outside
     `explore-notes.md`'s own prose. No `[[ID]]`, no named stage, no backlog entry.
   - **The pilot would see:** nothing wrong from this plan directly (stage 1 doesn't touch the
     handover path), but a settled, concrete, already-specified rule (mechanism and effectors named)
     sits in a plan's explore-notes with no destination — exactly the retro-2026-11-13 shape ("a
     deferral with no tracked home is an expectation quietly dropped"), except here it is not even
     labelled deferred.
   - **Grounded in:** `explore-notes.md` "SAU in mode 1" and "Main-loop reading"; `plan.md` lines
     445–448, 577.
   - **Suggests:** mint a backlog ID for it now (it is small, well-specified, and independent of
     every LV stage) rather than letting it live only in explore-notes.

### Questions for the user

1. Finding 1: should the Risks & Unknowns entry and the LV-1 card be corrected to reflect "no floor"
   honestly (no mitigation below 50 km/h besides the gain schedule, and a low-speed row added), or
   is the existing LV-1 scoping ("the card avoids flying below about 60 km/h on purpose") the answer
   — i.e. accept the gap as untested until it is flown, per Q1's own terms?
2. Finding 2: should the SAU-on-at-handover rule get its own backlog ID now, since it is fully
   specified and independent of every lift-vector stage, so it does not quietly disappear?

## Goal check — 2026-11-24 — LV-1 amendment, fourth re-fly

**Verdict:** CONCERNS

Branch `feature/bl16-lift-vector-law` at `efdfd839`. Inputs: `docs/acceptance/2026-11-24-sortie-feedback.md`
"Fourth re-fly" to the end (the specification); `plan.md` B, D, E, G, I and the LV-2/LV-3 scope;
`explore-notes.md` (U3, "Slowing down"); `body-layer/ROADMAP/BL-16.md` decisions 3 and 5 and the
hover note *"the slower the flight, the more gentle inputs need to be"*; the goal check of
2026-11-20 above (E1–E10). Code read only to confirm existing behaviour: `flight_profile.lua`
(`speed_accel_cap_mps2 = 0.5`, `theta_min_deg = −15`, `c_theta = 0.5`, the RPM and blade-stall
collective-rate caps of 0 inside their margins), body-layer `MAX_ACCEL_MPS2 = 1.0`,
`RETREATING_BLADE_STALL_IAS_KMH = 250`, `MAX_TURN_BANK_DEG = 20` (the bank of a commanded
continuous turn), and `config/rules/flight.lua` ("turn left/right" with no degrees = continuous
turn; "stop turn"; "level flight").

### Why

The player hands over mid-whatever and turns to the sight. They can only do that if Petrovich
**carries on what the aircraft was doing** and, when told to change something, does it **the way the
player would have** — brisk, small, constant corrections — so the aircraft is never late, never
lurching and never wandering while nobody watches it.

Asked why once more: the first answer is "fix the turn and speed up the speed change"; the second is
that **slowness is itself the defect the user flew.** Every complaint in this report is a lag: the
take levels off before resuming, speed takes 60 s instead of 20, pedal trails collective, pedal
changes too slowly and oscillates, corrections "lag the actual flight state". The founding promise
(decision 5, "S-curves, no oscillation") is still the goal; the user's diagnosis is that oscillation
here comes *from* sluggish corrections, not from fast ones. So the amendment is judged by
promptness *and* smoothness together, and a fix that buys smoothness by slowing things down again
moves away from the why.

### Player expectations

These extend E1–E10 of 2026-11-20; where one changes an earlier expectation it says so.

- **E11 — A take in a bank keeps the bank.** On "you have controls" (or an unpark) with |bank| ≥ 5°
  and no standing heading goal, the bank stays within a few degrees of what it was at the take, the
  aircraft keeps turning the same way, ball centred, and keeps doing so until the player commands
  something. With |bank| < 5°, the wings come level and the heading holds on the take heading. The
  5° is a first cut, tunable. (Decision 3, *"keep the turn going"*; amends E1's "settles into the
  desired state" for this case.)
- **E12 — Mode 2 → mode 1 mid-turn never rolls level first.** When mode 2 had a heading goal and
  was turning, the bank continues smoothly through the handover and the aircraft rolls out once, on
  the mode-2 heading. No wings-level moment between.
- **E13 — While a held bank flies, height and speed hold** (main loop's assumption, not yet asked;
  Q3 below). The altimeter does not sag through the circle.
- **E14 — Speed change in about 20 s for 100 km/h.** On "speed 250" from 150 km/h level: within 1–2
  s the nose is at about −15°, collective up and right pedal in with it, ball centred, altitude
  held. The nose stays near −15° until about 230 km/h, then comes up, collective down, pedals
  follow, and speed settles on 250 without overshoot or hunting. Total about 20 s. Beyond −15° only
  briefly and only when height is being traded for speed (no current command asks for that).
- **E15 — Deceleration mirrors it, with a slow roll-out.** Nose up, collective down, left pedal,
  promptly; near the target speed, nose down and collective **up smoothly over about 5 s**, so the
  rotor RPM does not drop and the aircraft does not sink. Consistent with the 2026-11-20 rule
  *"slowing down is always pitch back and also less collective"*.
- **E16 — Inputs are fast, frequent and small.** Watching the controls: cyclic moves quickly and
  often in small steps; pedals keep up with collective changes rather than trailing them; a small
  collective correction is quick; a large collective change (above all an increase) is spread out.
  Never one large jump at a fast rate. **Amends E7:** gentleness at low speed is in the *size* of
  each correction, not in slowing the input rate — *"The input changes themselves can be fast
  always… the amount of delta needs to get slower as speed slows."*
- **E17 — Breaks fly as an escape (LV-2).** Bank goes steep and **stays** steep until near the break
  heading; the nose does not rise (speed is kept, as E5 already said). Sharpens E5's "measured" to
  "aggressive and controlled".

Not expectations of this amendment (tuning or later stages, recorded so they are not lost): wobble at
the take; pedal lag on collective increases (covered by E16 as an outcome); ~50 km/h left yaw out of
control on row 10 (LV-3 low-speed scope, and LV-1's slow-flight row did its job of finding the edge).

### Open assumptions

- **What "hold the bank" is.** Serves the why: a continuous turn at the **bank measured at the take**
  (averaged over the take's own wobble), held as bank. Would not: reusing the existing commanded
  continuous turn ("turn left" with no degrees) as is — it flies the turn rate of
  `MAX_TURN_BANK_DEG` = 20°, so a 40° turn taken over rolls out to 20° and a 10° turn rolls in to
  20°. Finding 2.
- **What ends a held bank.** Serves the why: a heading-type command — "turn heading", "turn left/right
  [NN]", "stop turn", "level flight", a break — ends it; a speed or altitude command changes speed or
  height *inside* the turn. Would not: any desired-state write ending it. A speed command that
  re-applies the whole desired state (heading included, e.g. heading = current) would level the
  aircraft — exactly the levelling the user just rejected, arriving one command later. Q3.
- **Bank held or turn rate held while speed changes inside the turn.** Serves: bank, as the user
  said; the turn tightens as speed falls, which is what a pilot holding a bank sees. Would not
  matter much either way; listed so the plan says which.
- **The 5° rule's input.** Serves: the averaged bank at the take, with the threshold in the
  profile. Would not: the single take frame, where the "wobbly" take can flip a 5–6° bank either
  side of the line.
- **Mode 2 → mode 1 turn direction.** Serves: keep turning the way the aircraft already turns toward
  the mode-2 heading (that is what mode 2 chose). Would not: recomputing the shortest arc at the
  handover, which can only disagree if mode 2 was flying the long way round on a commanded
  direction — rare, but it would roll the aircraft through level into the other bank.
- **Where 20 s comes from.** Serves: 20 s is an outcome on the card, reached by whatever lets the
  nose go to −15° in 1–2 s. Would not: raising `speed_accel_cap_mps2` alone. 100 km/h in 20 s is
  ~1.4 m/s² *average* with a 1–2 s onset; body-layer's own `MAX_ACCEL_MPS2 = 1.0` ceiling alone
  means ≥ 28 s plus the S-curve tails. Finding 4 covers the deeper half.
- **What "pedals move more slowly in Mi-24 anyhow" asks for.** Serves (per the flight report):
  Petrovich's pedal corrections become faster and more frequent, because the aircraft's own yaw
  response is already slow — *"pedal inputs change quite slowly, which may cause overshoot and
  oscillation"*, *"cyclic and pedal changes are slow"*. Would not: the main loop's paraphrase
  "pedals slower" read as "keep or add a slow pedal rate limit". Finding 1; Q5.
- **How a large collective increase is made gentle.** Serves: the increase is spread over its time
  (~5 s at a decel roll-out) **by design**, so RPM never droops. Would not: commanding it fast and
  relying on the RPM guard — that guard is reactive (`collective_rate_cap_near_rpm_floor = 0` inside
  a 5 % margin), so RPM droops to the margin first, then collective freezes and the aircraft sinks at
  the end of a deceleration. Finding 3.
- **How "fast inputs" meets the blade-stall guard at 230–250 km/h.** Serves: E14's own settle
  (nose up, collective **down** from ~230) runs into nothing — the guard only caps collective
  *increases* inside 230–250 km/h. Would not matter unless the acceleration overshoots or sags near
  250, where collective cannot rise and speed gives (U3) — a silent "does less", per E8. No action;
  noted because 250 is both the user's example target and the guard's line.

### Findings

1. **"Pedals slower" filled literally keeps the oscillation the user reported.** Lens: purpose.
   - **Assumption:** the main loop's reading *"pedals slower in the Mi-24 anyway"* becomes "pedal
     corrections stay slow / get a slower rate than cyclic".
   - **The user's words:** rows 4 and 7 and the general observations say the pedal is **too slow**
     now and that is what oscillates. The sentence "pedals move more slowly in Mi-24 anyhow" reads,
     in context, as a fact about the aircraft, not a request.
   - **The pilot would see:** yaw offset after every collective change and slow overshoot, again
     (against E16 and E7's "no oscillation").
   - **Grounded in:** `2026-11-24-sortie-feedback.md`, rows 4, 7, general observations, answer 3.
   - **Suggests:** treat it as a question until answered (Q5), and plan pedal toward *faster and
     with collective* in any case — that is what the report asks for either way.

2. **Reusing the continuous turn for a held bank resets the bank to 20°.** Lens: unit of action /
   the non-obvious case.
   - **Assumption:** "hold that bank" is built as the existing mode-1 continuous turn, which is the
     natural existing mechanism (and should be reused, per "do not reinvent").
   - **In the code:** the continuous turn flies the turn rate of `MAX_TURN_BANK_DEG` = 20° at
     current speed.
   - **The pilot would see:** hand over in a 45° turn, and the aircraft rolls out to 20° and keeps
     circling wider — a visible attitude change at the take, against E11 and E1's "no bank
     excursion".
   - **Grounded in:** user, *"If bank is more than that, maintain bank"*; `flight_control.py`
     `MAX_TURN_BANK_DEG`; `flight.lua` continuous turn.
   - **Suggests:** reuse the continuous-turn mechanism, parameterised by the bank captured at the
     take; "stop turn" / "level flight" already end it.

3. **The RPM guard is not the "gently" the user asked for.** Lens: world truth (the user's).
   - **Assumption:** "collective up fast" for the speed changes is made safe by the existing RPM and
     blade-stall guards.
   - **The user's words:** *"collective needs to be raised fairly slowly to give the engines time to
     spool up… otherwise rotor RPM drops fast. Say ~5 seconds"*, and earlier *"Rotor blade load is
     what causes both RPM drop and retreating blade stall."* The spool-up time is something to
     anticipate, not detect.
   - **The pilot would see:** at the end of every deceleration, RPM droops, collective freezes, the
     aircraft settles below its height (against E15).
   - **Grounded in:** answer 2; explore-notes "Slowing down"; `flight_profile.lua` RPM cap.
   - **Suggests:** large collective increases are shaped in time by the law itself; the guard stays
     as the backstop it is.

4. **Two recorded design premises pull against E14 and need restating, not quietly overriding.**
   Lens: purpose; flags earlier decisions.
   - **(a) Plan section I / E1:** *"a take 50 km/h below the desired speed is a gentle transition,
     not a lurch."* With E14, the same speed shaper after an m2→m1 take with desired 200 at 150
     km/h pitches the nose to −15° within 2 s of the take — which the user may call a lurch, and
     which lands on top of the take's known wobble. Either the take keeps a gentler speed
     transition or the brisk profile applies there too; only the user can say (Q2).
   - **(b) Plan section D:** the pitch target is a half feed-forward (`c_theta = 0.5`) plus a trim
     loop deliberately "several seconds" slow, the stability argument of the law, and BL-16's
     *"feedback, not a model… applied incrementally and smoothly"*. The observed −8° and 60 s are
     what that produces. E14's −15° in 1–2 s cannot come from a several-second trim loop; it needs
     the pitch to be reached promptly. The user's own rule reconciles this with decision 5 and
     "feedback, not a model": **many small corrections at a fast cadence** is still incremental
     feedback, and **no overshoot on the approach** (the settle from ~230) is still the S-curve. What
     changes is the *onset*: fast. So decision 5 does not conflict with "aggressive, 20 s" — it
     governs the approach, not the start — but the plan's "slow trim" premise does, and the
     Architect should say so explicitly rather than retune around it.
   - **Grounded in:** `plan.md` I and D; `BL-16.md` decision 5 and the lift-vector "feedback, not
     a model" line; feedback answers 1 and 3; `flight_profile.lua` values above.

5. **Vignette: handover while the player is rolling out.** Lens: the non-obvious case.
   - **Situation:** the player is rolling out of a turn onto a heading, passing 12° bank, and says
     "you have controls" so as to look at the sight.
   - **By the rule:** 12° ≥ 5°, so Petrovich holds 12° and keeps circling, away from the heading the
     player was rolling out on, until told "stop turn".
   - **The pilot would see:** a slow, unexpected circle while their eyes are in the sight.
   - **Grounded in:** the rule as stated; the agent's own reading of what a pilot means by handing
     over mid-roll-out — so this is a question (Q4), not a finding against the rule.

### Questions for the user

1. Accelerating, you put in "lots more collective… all in 1–2 s"; you also said large collective
   increases need to be gentle (~5 s at the end of a deceleration). Is the acceleration entry an
   exception — engines already at cruise power — or should that increase also be spread out?
2. A take with a speed gap (mode 2 → mode 1, desired 200 while flying 150): fly the brisk speed
   change straight away, or a gentler one because it is a handover? (Plan I currently says gentle.)
3. After a take in a bank, does a speed or altitude command end the held turn, or only a heading
   command, "stop turn" or "level flight"? And does the held turn hold height and speed?
   (Recommend: only heading-type commands end it; height and speed held.)
4. If you hand over while rolling out of a turn (bank passing ~12°, coming level), should he keep
   circling at 12° per the 5° rule, or finish the roll-out? (Recommend: keep the rule as stated —
   "stop turn" is one phrase — unless this is a handover you make often.)
5. "Pedals move more slowly in Mi-24 anyhow": do you mean the aircraft's yaw response is slow, so
   Petrovich's pedal corrections should be **faster** than now? (Recommend: yes, per rows 4 and 7.)

## Plan alignment — 2026-11-24 — LV-1 amendment

**Verdict:** CONCERNS

Checked `plan.md` "LV-1 amendment (2026-11-24, fourth re-fly)" to the end (branch
`feature/bl16-lift-vector-law`, detached at `2ce1b61a`) against the goal check above (E11–E17) and
the five answered questions, plus `docs/acceptance/2026-11-24-sortie-feedback.md`'s own answers.

| expectation | stage | status |
|---|---|---|
| E11 — take in a bank keeps the bank | A | met — new `hdg_mode="bank"`, `bank_hold_deg=φ̄` (averaged), 5° threshold, `a_r,d = g·tan(bank_hold_deg)` bypassing the turn-rate path finding 2 named |
| E12 — mode2→mode1 mid-turn never rolls level first | A (E12 sub-section) | met, flagged — fix located in `law_init_at_take`'s unpark branch by symptom (t=366.5/409.5 trace), not yet by line; ships inside LV-1 per answered U10, not its own stage |
| E13 — height/speed held through a held bank | A, diagram 1 (HOLD2) | met — explicit, both in prose ("E13" cited directly) and the diagram |
| E14 — speed change ~20 s, −15° onset in 1–2 s | B, C | met in design intent; **contradicted in part** by stale rotor-RPM text in C's own header and lead-in — see Finding 1 |
| E15 — deceleration mirrors it, collective up over ~5 s | C | met — same RPM-gated taper formula serves both, by design; same Finding 1 caveat on which RPM it reads |
| E16 — fast, frequent, small corrections; pedal keeps up with collective | D, E | met, with an unverified margin — gain increases (ball P-term, torque FF 0.25→~0.6) are asserted to close the 0.16/s → ~0.9/s gap from one measured case (row 4); not computed for rows 7/8-9's conditions. Not a contradiction — same "first cut, card measures" posture as every other gain here — but worth naming, see Finding 2 |
| E17 — breaks fly as an aggressive escape | F → **LV-2** | deferred → Stage LV-2 (`F. Breaks — LV-2, recorded only`; the user's verbatim complaint is carried into F's text, and the roadmap diagram names LV-2's card "breaks, floor, RPM dummy") |
| Q1 — collective rate depends on engine state, not manoeuvre | C (same-day correction) | met for the corrected design itself; **contradicted** by un-updated text elsewhere in the same section's lead-in and the "Decisions answered" paragraph — Finding 1 |
| Q2 — speed change is brisk, including on a speed-gap take | B, I (dated note) | met — section I itself carries the restriction to the speed channel, not silently overridden |
| Q3 — only heading-type commands end a held turn; height/speed hold | A, "What reading the code turned up" §1 | met — shown to be already true of `apply_set`'s per-field writes, confirmed by a direct code read, not merely asserted |
| Q4 — keep the 5° rule as stated, vignette 5 accepted | "Decisions answered" | met — no design change, accepted as a named consequence |
| Q5 — pedal should get faster, not slower | D, "Decisions answered" | met — explicitly closes goal-check Finding 1, with the measured aircraft cap (~0.9/s) and Petrovich's own rate (p99 0.16/s) as the gap to close |

### Findings

1. **Three passages still reason on the wrong RPM after the same-day engine/rotor correction.**
   Lens: evidence rule / purpose.
   - **Assumption:** the correction box at the top of section C ("gate on **engine** RPM, not rotor
     RPM... wherever the text *below* says RPM, read engine RPM") fully supersedes every earlier
     mention.
   - **In the plan:** it does not reach backward. Three places still describe the *rotor*-RPM
     reading as the mechanism:
     - The section's own header, unchanged: `### C. Collective rate — E14/E15/Q1, **the
       rotor-RPM-gated schedule**`.
     - "Decisions answered," Q1: *"Built as a **rotor-RPM-gated** collective-rate schedule (new,
       see 'Collective rate' below), reading the existing `read_rotor_rpm_pct()` once its
       calibration is confirmed (U9)."* `read_rotor_rpm_pct()` reads arg 42 — rotor RPM, not the
       engine args (40/41/838/839) the correction requires.
     - "What reading the code turned up," point 2: *"A rotor-RPM read already exists, flagged for
       exactly this use... no new telemetry, no engine/torque proxy needs inventing; this is the
       calibration flight that reading was always waiting for."* This directly contradicts the
       correction, which **does** require a new read (args 40/41, operator 838/839) that no cited
       function currently reads.
   - **The pilot would see:** if an implementer builds from these three passages rather than the
     correction box, the schedule gates on rotor RPM — exactly the inversion the user's cockpit
     readings were given to prevent (fast collective allowed precisely when the engines are
     spooled down, because rotor RPM is then at its *highest*, 100%).
   - **Grounded in:** `plan.md` lines ~940 (header), ~828–829 (Q1 decision text), ~758–765 ("what
     reading the code turned up" point 2), against the correction box immediately below the header
     and the user's cockpit readings in the sortie feedback.
   - **Suggests:** before Implementer, reword the header to "the engine-RPM-gated schedule," amend
     the Q1 decision paragraph to name args 40/41/838/839 and drop "reading the existing
     `read_rotor_rpm_pct()`," and correct point 2 to say a new engine-RPM read is needed (it is not
     "the calibration flight that reading was always waiting for" — that line described the rotor
     read, now relegated to the unchanged generator-trip floor).

2. **Pedal gain increases are asserted to close the 0.9/s gap from a single measured case.** Lens:
   evidence rule. Not a contradiction — the plan explicitly treats `c_theta`, the collective
   schedule's thresholds, and these pedal gains the same way ("first cut... measured on the LV-1
   card"), which is this project's own established posture for every gain in this law. Flagging
   only because the task asked specifically: the row-4 climb's measured "~0.6 per unit collective
   rate" is the only case computed; rows 7 and 8–9 (take at 70 km/h, take-from-bank) are not
   checked against whether the same gain reaches close to ~0.9/s under their own collective-rate
   and ball-error magnitudes. No suggested change — the card is where this gets settled, same as
   the rest of section D.

### Questions for the user
- None — all open questions from the goal check (Q1–Q5) are answered and the answers are reflected
  in the plan's decisions (modulo Finding 1's stale text, which is a plan-wording fix, not a
  question).

## Plan check — 2026-11-27 — LV-2 amendment (breaks)

**Verdict:** CONCERNS

Checked `plan.md` "LV-2 amendment (2026-11-27)" to the end (branch `fix/bl16-flight-epoch-bound`,
tip `866fb63b`; the amendment's final paragraph records U11 answered and the diagrams approved)
against E5/E17 (goal check, 2026-11-20) and the user's own verbatim LV-2 answers in
`explore-notes.md`, "LV-2 explore — breaks (2026-11-27)." No dedicated goal-aligner pass exists for
LV-2; the explore answers serve as the settled expectations, per the task brief, so E18–E21 below
are reconstructed directly from the user's own words, not derived by this pass.

| expectation | stage | status |
|---|---|---|
| E5 — break: steep, fast, measured | B (bank/rate cap), C (height-gives routing) | met in shape; the G actually reached runs higher than intended — Finding 1 |
| E17 — breaks fly as an aggressive escape (deferred here from LV-1) | Design Overview, B, C, "what reading the code turned up" §1 | met — closes the LV-1 amendment's deferral; steep bank, no separate end condition, roll-out on break heading all addressed |
| E18 — ~2 G accepted, momentarily (*"I seem to go to about 2 G"*) | B (`break_max_bank_deg = 65°`) | contradicted in part — the cap itself yields 2.37 G, and B's own "Effect, by speed" note shows it binds continuously (not momentarily) at all three card speeds — Finding 1 |
| E19 — less, smoother pull-back: turn from bank + collective, not aft cyclic; no violent oscillation | C (class-aware shortfall routing) | met — `effective_shortfall` scaled toward 0 while height has budget, which is the pitch-back/bank-easing the user reported |
| E20 — height gives first, bounded by both ≤ 100 m loss AND ≥ 50 m AGL | C, D | met — `break_floor = max(break_floor_agl_m, break_entry_h_m − break_max_height_loss_m)`, both budgets live together, confirmed against the same-day correction text |
| E21 — break = ordinary heading goal (±90°/±180° break-away), flown more aggressively, no new end condition | "What reading the code turned up" §1, B | met — shown already built by a direct code read (`axes_break_turn`/`law_apply_goal`/the settling clear), not re-derived |

U11 (does the new 50 m break floor also move the ordinary-flight floor?) is answered ("only
breaks") and carried correctly into D: `break_floor_agl_m` (new, 50) is break-only;
`floor_agl_m` (40) and the unpark seed clamp are untouched. The diagrams were approved by the user
before this check.

### Findings

1. **The break's bank cap is picked to land "a touch above" the user's own G figure, and the plan's
   own stated reason for why that is safe is contradicted by its own next paragraph.** Lens: world
   truth / internal consistency.
   - **Assumption:** `break_max_bank_deg = 65°` is chosen "close to the ~2 G the user accepts
     momentarily... deliberately a touch above 2.0 G rather than below it... the rate-cap below, not
     this angle alone, is what actually bounds the load a break reaches in practice."
   - **In the plan's own numbers:** 65° gives `n = 1/cos(65°) ≈ 2.37 G`, not ~2.0 G (60° gives
     exactly 2.0 G, inside the same 60–80° window). The very next subsection, "Effect, by speed,"
     shows the 65° cap **binds at all three card speeds** (120/180/250 km/h all need 67–79° for a
     bare 40°/s turn), meaning the break flies at the full 65° cap, not under it, for the bulk of
     each turn (2.5–5.2 s depending on speed) — the opposite of "the rate cap... bounds the load in
     practice." The rate cap is what *drives* the bank to 65° and holds it there; it does not keep
     the load below 65°'s own G.
   - **The pilot would see:** roughly 2.37 G held for several seconds in every break at every card
     speed, not a brief overshoot — a number the user did not say and a duration that sits uneasily
     with "momentary."
   - **Grounded in:** `plan.md` section B, "Chosen to land inside..." and "Effect, by speed";
     `1/cos(60°) = 2.0`, `1/cos(65°) ≈ 2.366`; `atan(ω·V/g)` at 120/180/250 km/h ≈ 67°/74°/79° (own
     arithmetic, checked against the plan's cited values).
   - **Suggests:** either tighten the cap to 60° (exact 2.0 G, still inside E5's 60–80° window and
     matching the user's own figure, still landing above the old 40°/s-implied bank at every card
     speed), or ask the user directly whether ~2.37 G held for several seconds counts as the
     "momentary... about 2 G" they described — the Risks section already flags 65° as a first cut
     the card measures, but it does not flag this specific tension between "momentary" and
     "continuously binding," which is new information from reading the plan's own two paragraphs
     together.

### Questions for the user
1. Finding 1: is roughly 2.37 G, sustained for the 2.5–5.2 s a break's roll takes at the 65° cap,
   still what you meant by "momentary overload... about 2 G" — or should the cap come down to 60°
   (exact 2.0 G) to match your own figure more directly? (Recommend: 60°, since it still sits inside
   E5's 60–80° window and still binds tighter than the old uncapped rate at every card speed.)

## Plan check — LV-3 amendment (2026-11-28)

**Verdict:** CONCERNS

Checked at `0c03b0a4` (`fix/bl16-flight-epoch-bound`). Inputs: `explore-notes.md` "LV-3 explore
(2026-11-27)" and "LV-3 diagram review corrections (user, verbatim, 2026-11-28)"; this file's
2026-11-20 goal check (E1–E10, open assumptions, Findings 1–2); `plan.md` "LV-3 amendment
(2026-11-27)" through the end, including sections C and E's "Corrected 2026-11-28" notes and the
"Answered 2026-11-28" U12–U17 block.

The LV-3 expectations, read from the explore answers (no separate numbered E-list exists for
hover; the user's four answers plus the two 2026-11-28 corrections are the expectations):

| expectation | stage | status |
|---|---|---|
| LE1 — yaw cue is nose/yaw-rate, not ball; yaw-rate damper added in all flight | D (unexplained-yaw overlay, every speed) | met |
| LE2 — blend starts higher, top at 80 km/h (was 50) | A, diagram 2 (`lambda_forward_kmh = 80.0`) | met |
| LE3 — pedal leads collective at the same moment | D, finding 5 (existing torque feed-forward, unchanged) | met |
| LE4 — hover heading change calm, 45° in ≤10 s | C (hover `ω`/rate/accel caps, finding 3's numbers) | met |
| LE4b — pedal bounded ±0.3 of hover-stable value | E, gated correctly to "during a commanded heading change only" per the 2026-11-28 correction | met — but see Finding 1 (diagram 2's note states it unconditionally) |
| LE5 — below 80 km/h, slower *rate* of change, not smaller values; collective/pedal lead; altitude held through stop; transitional lift/ground effect left to existing integrators, no model | G | met |
| LE6 — drift at speed 0 accepted, no fixed-spot hold | B ("a position is not held … drift at speed 0 accepted, user answer 4") | met |
| LE7 (2026-11-28 correction) — bank is not "never"; crosswind countering and sideways translate still use bank; only turning-to-heading uses pedal, not bank | C (corrected text, in writing) | met in prose — but see Finding 1 (diagram 2's note still says "never bank") |
| LE8 (U13 answer) — full pedal range, no artificial ±0.5 cap | U13 answer (`pedal_limit_positive = 1.0`, `pedal_limit_negative = -1.0`) | met — but see Finding 2 (a Risks entry built on the removed cap is not rewritten, only covered by a blanket substitution that breaks its sentence) |
| LE9 — U17: low-slow-RPM "accelerate" class leaves LV-3 | deferred → `[[BL-16]]` "Open, within BL-16" list | deferred; target is named and the user's own answer places it there, so this is a clean deferral, not a drop |

### Findings

1. **Diagram 2 (the one the user reviewed and corrected) still carries both statements the
   2026-11-28 correction overturned.** Lens: in the sim / the pilot would see.
   - **Assumption:** the correction note under section C — *"carried into `plan.md` LV-3 sections
     C and E"* — covers every place in the plan that asserted the pre-correction reading.
   - **In the plan:** diagram 2's hover note (the `stateDiagram-v2` under "One blend, three
     regimes") still reads, unchanged since before the correction: `pedal owns heading (yaw-rate
     loop), never bank` and, on the next line, `pedal within +-0.3 of the learnt hover pedal` with
     no qualifier. Both are exactly what the user struck down: bank is not "never" (crosswind,
     sideways translate), and the ±0.3 band applies only during a commanded heading change, not to
     hover generally.
   - **The pilot would see:** nothing wrong in flight if the implementer reads section C in full —
     the prose is correct. But this diagram is the one the user looked at and corrected
     (AGENTS.md's diagram-review step); leaving its own text contradicting the correction it
     prompted means the artifact the user approved no longer matches the plan it sits beside, and
     an implementer skimming diagrams first (the diagrams exist precisely so a reader does not have
     to parse every paragraph) carries the wrong rule into the drift-hold or hover-pedal-band code.
   - **Grounded in:** `plan.md` lines ~1627 and ~1629 (diagram 2's hover note) against the
     "Corrected 2026-11-28" text under section C (bank) and section E (pedal band gate).
   - **Suggests:** redraw diagram 2's hover note to say what C and E now say — pedal owns the
     *turn-to-heading* share of yaw; bank stays available for drift/crosswind and later translate;
     the ±0.3 band binds only while a commanded heading change runs. Same memory pattern as
     `[[project_bl16_lv1_amendment_rpm_correction_not_backpropagated]]` and
     `[[project_lift_vector_u8_floor_removed_but_not_grepped_everywhere]]`: a same-day correction
     box reliably reaches the text below it, not diagrams or summaries that sit elsewhere in the
     document and were not named.

2. **The U13 Risks entry is "fixed" by a blanket substitution that makes it nonsensical, not
   actually rewritten.** Lens: purpose.
   - **Assumption:** the Answered-2026-11-28 instruction — *"Where the plan above says 'existing
     absolute limits stay where they are' or '+0.5', read full range"* — correctly patches every
     earlier mention of the old cap, including the Risks & Unknowns entry: *"If a stable hover
     needs more right pedal than `t_y`'s +0.5 clamp, hover cannot hold heading — the trace shows
     `t_y` pinned at +0.5 with a left yaw."*
   - **In the plan:** substituting "full range" (1.0) for "+0.5" turns that sentence into "if a
     stable hover needs more right pedal than the full range clamp, hover cannot hold heading" —
     which is vacuous (nothing needs more than 100% of the axis by definition) and loses the real
     content of the risk, which was specifically about the *artificial* half-travel cap. The actual
     remaining risk — whether the real Mi-24P's hover need exceeds what the aircraft physically has
     — is a different, much smaller risk that this sentence no longer states.
   - **The pilot would see:** nothing directly (this is a planning artifact, not flown code), but
     an implementer or reviewer reading only the Risks section comes away either confused by a
     nonsensical sentence or under the impression the old +0.5-clamp risk is still live, when the
     reason it existed (the cap) is gone.
   - **Grounded in:** `plan.md` lines ~1995–1997 (Risks & Unknowns, "The DCS Mi-24P's hover pedal
     need is unknown…") against the U13 answer's blanket substitution instruction and its own
     stated reasoning (the cap was "a software cap… never a request to cap the command").
   - **Suggests:** rewrite the Risks entry rather than relying on the find/replace: the open risk
     after U13 is narrower ("if the Mi-24P's real hover need exceeds what full pedal travel gives,
     row 3 shows a `t_y` pinned near the limit with residual yaw" — still worth watching on the
     card, just not the same statement).

Both findings are plan-text hygiene issues, not behavioural gaps — the *behaviour* the LV-3
amendment specifies (E, C corrected; U13 answered) already serves the why. They are raised because
root `CLAUDE.md`'s own calibration ("a stale risk entry reads as settled when it is the opposite of
settled") and this role's own memory on this exact plan flag this as the recurring failure mode for
same-day corrections in `flight-lift-vector/plan.md`.

### Questions for the user
None — both findings are plan-hygiene corrections the main loop can apply directly (redraw diagram
2's hover note; rewrite the Risks entry) without needing a decision from you. Flagging here so the
implementer does not build diagram 2's uncorrected reading.

## M3 terrain floor — goal check (2026-11-28)

**Verdict:** CONCERNS

Inputs: `explore-notes.md` "M3 terrain floor explore (2026-11-28)" to the end (the specification);
`plans/flight-control/plan.md` old M3 (~L3045), old Stage 3 (~L1895), the 2026-10-31 AGL-over-trees
risk (~L2026); `body-layer/ROADMAP/BL-16.md`; this plan's LV-1..LV-3 law (priority chain G, LV-2 D);
today's code at `34c1ecb4` (`flight_control.lua` altitude shaper ~L1100–1140 and take seed
~L2880–2925, `belief/flight_control.py` `clamp_altitude`, `config/rules/flight.lua` altitude rules).
Superseded by the explore and not re-raised: the "Climbing for terrain." callout (E7 of the old
plan), the 40 m floor, the 5 m/s climb cap, the AGL-trend × 5 s look-ahead.

### Why

When Petrovich flies in mode 1 the pilot's eyes are elsewhere — on the 9K113 sight, on targets, on
the map — and a barometric hold knows nothing about the ground under it. The floor exists so that
**handing him the controls never means flying into terrain**, while **the pilot still decides how
low they go**: 50 m above bare ground is the height he keeps when nobody has said otherwise, and a
height the pilot explicitly names is flown as named. Asked once more — why not simply always 50 m?
Because low is how this helicopter is flown, and a crewmate who overrides "height 20" is one the
pilot stops trusting (*"Allow player to command any altitude and then accept it"*).

### Player expectations

- **E1 — Barometric hold toward rising ground.** He starts climbing before the rise, crosses it no
  closer than 50 m to bare ground, and comes back to the commanded barometric altitude once the
  ground falls away. The commanded altitude stays the goal throughout (a later speed or heading
  command does not lose it). Nothing is said.
- **E2 — Low cruise toward a ridge.** He climbs early enough to cross the crest at ≥ 50 m (or the
  explicit lower height, E5). If the climb does not fit, **speed gives first**: nose back, less
  speed, more climb; the commanded speed comes back once the climb fits again. No numeric climb
  cap — the aircraft's own power is the limit. Nothing is said.
- **E3 — Past the crest.** He returns to the commanded height without lingering high; at cruise
  speed there is no descent-rate limit, at low speed the existing VRS guard (Decision 31) applies.
- **E4 — Clearance is owed where he will be, not everywhere within 1 km.** On a long, steady
  upslope he stays near the commanded height (or 50 m) over the ground he is flying over, not far
  above it because higher ground lies further along. *(Derived from "accept any altitude" and the
  user's worked table, `climb needed = speed × slope ahead`; at stake in Finding 1.)*
- **E5 — An explicitly commanded height below 50 m is flown as commanded.** "Altitude 20" reads
  back "20 meters." and is flown at 20 m over the ground; the look-ahead protects 20 m, not 50. The
  height stays in force across later speed, heading and turn commands, and across park/unpark,
  until another altitude command or a hand-back. Trees at that height are the pilot's problem
  (*"My 40 m floor includes tree avoidance"* — below it, he owns the trees).
- **E6 — In fog he sees less far, so he anticipates less.** He reacts to terrain only once it is
  inside the atmospheric visibility (and never beyond the configured 1 km); in thick fog the climb
  starts later and the slowing is harder. He never climbs for a ridge he could not have seen.
- **E7 — A break near the floor.** A break never takes him below the effective floor (50 m, or the
  explicit lower height); height gives first down to it, then speed, then turn rate (LV-2's order,
  now against the one floor).
- **E8 — Hover and slow flight.** The floor still holds him above the ground beneath him; a hill
  ahead that he is not moving toward does not lift him, and yawing on the pedals at hover (LV-3)
  does not make his height pump as the nose sweeps across terrain. *(At stake in Finding 1.)*
- **E9 — Silence.** No terrain callouts in any of the above (*"drop all call-outs, the player can
  see the terrain just as well"*).
- **E10 — Mode 2 is untouched.** While ED's AI flies (parked) the floor and look-ahead do nothing;
  an explicit low height commanded during mode 2 still holds when he takes over in mode 1 on unpark
  — no 50 m jump at the unpark.

### Open assumptions

- **What drives the climb from the 15–18 grid points** — serves the why: each point's clearance
  owed in proportion to how soon he reaches it, started early (a lead), so slowing down really does
  reduce what is needed; would not: climb now to clear the highest point in the grid (the main
  loop's reading, "climb early against the highest point ahead" — not the user's words). Finding 1.
- **What "explicitly commanded" covers** — serves the why: any altitude command whose readback
  names the lower height ("altitude 20", "descend 30" ending below 50, "hold altitude" read back as
  "Holding 20 meters"), carried with the altitude goal itself; would not: only the
  `altitude <n>` form, or a flag that does not survive park/unpark or the take seed. Finding 2.
- **A later command that changes only speed, heading or turn** — serves the why: explicitness is a
  property of the altitude goal and survives (the desired state's altitude stamp does not move);
  would not: re-deriving it per goal message, which drops it on the first speed-only command.
- **An explicit barometric goal whose AGL equivalent is below 50 m** — serves the why: floored at
  50 m (*"the 40 m floor is especially for barometric mode, we don't want to fly to terrain"*);
  "explicit lower" is an AGL ("radar") height. Would not: treating any spoken barometric number as
  an explicit permission to go low.
- **Visibility source** — serves the why: the look-ahead shrinks to what the fog allows; would
  not: a silent fallback to the full configured 1 km when visibility cannot be read, which is
  seeing through fog (`visibility.py` ~L120 already notes there is no fog input). Question.
- **Which floor a break uses** — serves the why: the one effective floor, min(50 m, explicit), with
  LV-2 D's 100 m loss budget beside it; LV-2 D's separate `break_floor_agl_m` beside the 40 m
  ordinary floor was "kept separate, deliberately" under U11 ("only breaks") and is now superseded
  by *"one floor is better, use 50 m"*. Would not: keeping two floors.
- **"Ahead"** — serves the why: boresight, as the user chose (*"for simplicity use boresight as
  ahead"*); in coordinated forward flight track and nose are close. It only matters at hover and in
  a pedal turn, where Finding 1's filling decides whether it matters at all.
- **Mode 2** — serves the why: floor and look-ahead are mode 1's only, as the SAU was left to ED's
  AI (*"Let ED AI do whatever it does with SAU"*); would not: body-layer clamping the AI wheel's
  altitude goal.

### Findings

1. **"Highest point ahead" climbs him far above the commanded height on any long upslope and in a
   hover near a ridge** — lens: purpose / non-obvious case
   - **Assumption:** the climb target is the highest of the grid's points plus the floor, flown now
     (the explore's own reading: *"Climb early against the highest point ahead"*).
   - **In the sim:** the grid reaches 1 km whatever the speed. On a steady 10 % upslope the point
     1 km ahead is 100 m above the ground below him, so the target is ~150 m over the ground he is
     actually flying over, for as long as the slope lasts (5 %: ~100 m). At hover, 50 m up, masked
     30 m below a crest 400 m ahead, the target becomes crest + 50 m: he climbs ~80 m and ends 50 m
     **above** the ridge he was hiding behind — the BL-16 key case is exactly the pilot on the 9K113
     with Petrovich flying. A pedal turn at hover (LV-3) sweeps the grid across hills, so his height
     follows the yaw.
   - **The pilot would see:** "height 60" toward rising ground flown at 150 m; a hover behind cover
     turning into a pop-up nobody asked for. Contradicts **E4**, **E8**, and E5 at low heights.
   - **Grounded in:** the user's *"Allow player to command any altitude and then accept it"*; the
     main loop's own worked table shown to the user, *climb needed = speed × slope ahead* — a
     clearance-on-arrival model; *"climb early. Slow down a bit if necessary so that we can climb
     faster"* — the user did not say "climb to the highest point".
   - **Suggests:** what each point ahead asks of him should depend on how soon he gets there (at
     hover, nothing ahead is urgent), with an early start as the lead. How is Architect's. Q1.
2. **"Explicitly commanded" must travel with the altitude goal, or he contradicts his own
   readback** — lens: crew sense
   - **Assumption:** the obvious filling marks only `altitude <n>` as explicit and keeps today's
     floor clamps with 40 → 50 (`clamp_altitude`, and the unpark take seed's
     `seed.alt_m < fc_limits.floor_agl_m` clamp, `flight_control.lua` ~L2892).
   - **In the sim:** at 20 m, "hold altitude" reads back *"Holding 20 meters."* (`flight.lua`
     `hold_altitude`) and "descend 30" from 60 m reads back "30 meters." — and he would then climb
     to 50 m. A "height 20" commanded in mode 2 is clamped to 50 at the unpark seed, a 30 m jump at
     the unpark.
   - **The pilot would see:** Petrovich saying one height and flying another. Contradicts **E5**,
     **E10**.
   - **Grounded in:** the user's *"if player explicitly commands lower altitude it is allowed"*;
     the project's rule that he never says one value and flies another (LV-1 U8's reasoning,
     `plan.md` ~L746).
   - **Suggests:** explicitness belongs to the altitude goal in the desired state and goes
     wherever it goes (set, step, hold, park/unpark seed); everything else floors at 50. Q2 settles
     the edge.
3. **A take below 50 m with no height spoken climbs him to 50 m** — lens: non-obvious case
   - **Assumption:** the settled reading floors "default hold at take" at 50 m.
   - **In the sim:** the pilot at 20 m — or in a low hover behind cover, about to move to the
     9K113 — says "you have controls" and nothing else; Petrovich's first act is a 30 m climb.
   - **The pilot would see:** an unasked-for pop-up at the moment he looks away. Consistent with
     the user's words (handing over is not an explicit height), which is why this is a question and
     not a concern. Q3.
4. **No visibility input exists; the obvious fallback sees through fog** — lens: bounded knowledge
   - **Assumption:** if fog cannot be read, use the configured 1 km.
   - **In the sim:** in 300 m fog at 200 km/h he would climb for a ridge 18 s away that nobody in
     the cockpit can see. Contradicts **E6** (*"no further than atmospheric visibility (ie fog)"*).
   - **Grounded in:** the user's words; `body-layer/src/perception/visibility.py` ~L120 (no fog
     input today). Needs recon before planning; what to do if recon finds nothing is Q4.

Not raised: the AGL source (telemetry AGL, bare ground — settled), the removal of the climb and
descent caps (settled, VRS guard kept), and whether the look-ahead should also lead an AGL hold
that is well above the floor (nothing the user said asks for it; the reactive AGL hold covers it,
and Flight M-B's "hold 60 m over rising ground" will show any sag).

### Questions for the user

- **Q1.** Toward rising ground, should he clear each point ahead by the time he reaches it (on a
  long 10 % upslope he stays about 50 m over the ground; in a hover nothing ahead lifts him), or
  climb now to clear the highest point within 1 km (~150 m over the ground on that slope; a hover
  400 m behind a ridge pops him above it)? *Recommend the first, with an early start — it matches
  "accept any altitude" and the speed × slope table you answered.*
- **Q2.** Does "hold altitude" at 20 m (he answers "Holding 20 meters") or "descend 30" ending
  below 50 m count as explicitly commanding the lower height? *Recommend yes — otherwise he reads
  back one height and flies another.*
- **Q3.** If you hand over below 50 m without saying a height — e.g. low behind cover before
  moving to the 9K113 — should he climb to 50 m, or keep the height you gave him?
- **Q4.** If DCS's fog distance turns out not to be readable, how far should he look ahead: the
  full 1 km, a shorter fixed distance, or the mission's weather setting?
- **Q5.** Over a crest at cruise speed, should he follow the far slope down straight away, or ease
  down?
- **Q6.** At night without NVG, does the look-ahead shrink the way it does in fog, or does only fog
  limit it? *(Low priority.)*

## M3 terrain floor — plan check (2026-11-28)

**Verdict:** CONCERNS

Checked against `plan.md` "## M3 amendment (2026-11-28)" (L2105–2784) at tip `19734a33`, including
the "Answered 2026-11-28" block under "Decisions Requiring User Input (M3)" (U20 = 10 m/s, U22 =
"every climb trades speed", not the plan's own earlier recommendations of 5 m/s and "terrain only").
Design sections A–F, the diagrams, and the Co-moving table were all written or revised to the
answered values — no stale number or branch survives there. Three spots elsewhere in the same
amendment still read as if the recommendation, not the answer, had landed; none of them changes the
law (sections A–D are consistent), but each could mislead an Implementer or Reviewer checking the
work against the user's actual decision.

| expectation | stage | status |
|---|---|---|
| E1 — baro hold toward rising ground | A (floor beneath), C (floor into shaper) | met — card row 3, test (terrain driver, E1) |
| E2 — low cruise, speed gives first then resumes | B/C/D | met — card row 4, test (terrain driver, E2) |
| E3 — past the crest, returns without lingering, VRS kept | C (ease-down), Decision 31 | met — card row 5 |
| E4 — clearance owed where he will be, not everywhere in 1 km | B (Q1→A, per-point clearance), U21 (yes) | met — test ("altitude 60" stays in U21 band, not 150 m), card row 6 |
| E5 — explicit lower height flown as commanded | A (`F_eff = min(50, AGL goal)`) | met — card rows 2, 7, 8 |
| E6 — fog limits anticipation | — | deferred → `[[BL-B138]]` (plan.md L2404–2406, L2707; `BL-B138.md`'s own entry names this as its "second consumer," BL-16 M3, verbatim) |
| E7 — break never below floor | A (break floor = max(F_eff, entry − 100)) | met — card row 10 |
| E8 — hover/pedal turn does not pump height | B (ground-speed-along-nose gate, `V_f ≥ terrain_min_speed_mps`) | met — card row 9, test |
| E9 — silence | F ("No speech at all") | met — card row 15 |
| E10 — mode 2 untouched, no jump at unpark | F, A (unpark seed clamp removed) | met — card row 12, 7 |

### Findings

1. **Risks bullet (plan.md L2697–2698) still describes the superseded U22 recommendation, not the
   answer** — lens: consistency / crew sense
   - **Assumption:** "Removing the 5 m/s cap changes every altitude command, not only terrain: big
     climbs go to available power (U22) and big descents at speed are fast." "Go to available power"
     is exactly what "terrain only" (the recommendation) would mean — a commanded climb keeps its
     speed and just climbs as fast as power allows.
   - **In the sim:** U22 was answered *"every climb trades speed"* — "altitude 500" at 220 km/h with
     nothing in the way (the plan's own card-row-11 example) now also slows toward U19's ~100 km/h
     floor before using available power, exactly like a terrain climb.
   - **The pilot would see:** nothing wrong in the cockpit — this is a Risks-section description, not
     code — but a reader checking the plan against the Answered block would read this line and
     conclude ordinary big climbs keep their speed, which is the opposite of what was decided.
   - **Grounded in:** the Answered block itself, L2747–2750 ("the lead is `w_ref_lead_max_mps` for
     ordinary commanded climbs too; no terrain-only branch").
   - **Suggests:** reword to "big climbs also trade speed, down to U19's floor, before using
     available power (U22)."
2. **Card row 11 (plan.md L2677) names U22 without saying what it now means** — lens: non-obvious case
   - **Assumption:** "'Climb 300' at 220 km/h: no 5 m/s cap; speed per U22; no overshoot at the top."
     "Speed per U22" was written generically enough to cover either answer, and was never updated once
     U22 landed on the non-recommended side.
   - **In the sim:** this exact row is the worked example the Answered block uses ("Altitude 500 at
     220 km/h, nothing in the way"). The pilot flying this row should see the aircraft slow — not just
     "whatever U22 says" — and come back to 220 after.
   - **The pilot would see:** a correctly-behaving aircraft, but the card gives whoever flies it no
     concrete thing to check against, so a real regression (speed *not* giving on an ordinary climb)
     could pass the card unnoticed.
   - **Grounded in:** every sibling row (4, 6, 9) states the concrete expected reading; row 11 is the
     one row that doesn't, and it is the row that most needs to since it is U22's test case.
   - **Suggests:** "speed falls toward U19's ~100 km/h floor and returns after, per U22's 'every
     climb' answer."
3. **Tests section has no explicit assertion for U22's actual case** — lens: non-obvious case
   - **Assumption:** the "No cap" bullet (plan.md L2636–2638) checks `w_ref − w ≤
     w_ref_lead_max_mps` under capped authority, and the terrain-driver bullet (L2628, E2) checks
     `speed_goal_mps` unchanged while speed falls toward a *terrain* climb — but nowhere does a test
     drive an **ordinary, non-terrain** altitude-step command (no grid demand at all) through capped
     authority and assert `v_ref` yields the same way. That is exactly the behaviour U22 (as answered)
     added beyond what "terrain only" would have needed.
   - **In the sim:** if a future change narrowed the governor's lead back to 0 for a plain climb (the
     "terrain only" shape the plan almost shipped), no test here would catch it — the terrain-driver
     test only exercises the terrain-bound case.
   - **Grounded in:** the Answered block's own framing of U22 as a distinct behavioural case from
     terrain climbs ("a commanded climb with no terrain in the way").
   - **Suggests:** add one toy-plant case to the "No cap" bullet: a plain "altitude 500" step, capped
     climb authority, no terrain grid — assert `v_ref` yields toward `speed_give_floor_kmh` the same
     way the terrain case does, and returns once the shortfall ends.

Not raised as findings: the ease-down value (10 m/s, U20) is consistent everywhere it is restated —
no stale "5" survives outside the historical recommendation text under "Decisions Requiring User
Input," which the project keeps on record below its own "Answered" block by convention (not stale,
by design). The deferred rows (E6) correctly name `[[BL-B138]]`, whose own roadmap entry already
mentions this plan's M3 as its "second consumer" — the deferral has a tracked home.

### Questions for the user

None — the three Findings are text the main loop can correct directly before Implementer; no
decision beyond what is already on record (U18–U22) is needed to fix them.

## Goal check — 2026-11-28 — LV-2 rework (break as attitude manoeuvre)

**Verdict:** CONCERNS

Branch `goal-lv2-rework` cut at `2c509723` (`fix/bl16-flight-epoch-bound`). Inputs:
`explore-notes.md` "LV-2 re-explore — what a break turn actually needs" and its five answers (the
specification), and "LV-2 explore — breaks (2026-11-27)", which they supersede in part;
`docs/acceptance/2026-11-28-sortie-feedback.md` (both sorties); `plan.md` LV-2 amendment and fix
pass, LV-3 C, M3 A; this file's E5, E17, E18–E21 and the M3 goal check's E7; `flight_control.lua`
at this tip, read only to confirm two existing behaviours (altitude shaper ~L1240–1280, heading
step ~L1077 and ~L1170). Expectation IDs carry a `BE` prefix so they cannot collide with E1–E21 or
the M3/LV-3 sets.

### Why

A break is the pilot's **escape**: something is shooting, or about to, and he wants the aircraft
off its current line **now** and pointed 90° (or 180°) away, **with the energy to keep going** —
not left slow, sinking and wallowing at the end of it. Asked once more, why hand that to
Petrovich? Because when the pilot calls the break his attention is on the threat, and a crewmate
who flies the break the way the pilot would — steep bank, nose low, rotor unloaded — leaves him
able to keep looking. The failed sortie (213 → 81 km/h, nose +19° then −52°, below the floor) is
the opposite: the break itself became the emergency.

So the purpose is **heading changed fast, speed and rotor kept, height spent as the currency —
never the ground**. The attitude recipe is the user's mechanism for that; the plan is judged by
the four outcomes, seen from the seat.

### Player expectations

All in mode 1, Petrovich on the controls, SAU off (or off by M4 at the take).

- **BE1 — Entry looks like the user's own break.** On "break left/right" with height to spare:
  bank rolls in promptly to the break bank (30° for now, a profile value), pedal goes in with the
  bank, the **collective visibly goes down** (about 20–30 % of lever travel) and the nose goes
  down. While height remains in budget the collective **does not rise** at any point in the turn.
- **BE2 — Speed is kept.** IAS stays near the entry speed through the turn (some fluctuation);
  the nose is wherever that takes (≈ −10° in the user's own flying, not a target). No bleed like
  213 → 81, and no run-away the other way at a fast entry (250 km/h does not become 280).
- **BE3 — Rotor is kept.** Rotor RPM stays clear of the 88 % warning; no sudden slow-down.
- **BE4 — Height is spent, within both budgets.** Altitude falls through the turn: at most 100 m
  below entry and never below the effective floor (50 m AGL, or an explicitly commanded lower AGL
  height). No nose-up excursion against forward cyclic, no nose-down plunge after it.
- **BE5 — A break is visibly faster than a turn.** At the same speed, "break right" reaches its
  heading clearly sooner than "turn right 90". At 30° bank that is about 1.6× the ordinary rate
  (table below) — this is the line on which 30° is judged.
- **BE6 — Near the floor, ground wins and it is smooth.** Approaching the floor (or the 100 m
  budget's bottom) the sink is arrested **by the time he gets there**: collective comes up **and**
  the bank comes off together ("more collective, slower turn"), the nose does not rise, and he is
  never below the floor. The turn finishes more slowly.
- **BE7 — No height to spare: a faster level turn.** A break called low (e.g. 55–70 m AGL) holds
  height and turns faster than an ordinary turn — steeper than an ordinary turn's bank — rather
  than starting the sink recipe and reversing it seconds later.
- **BE8 — Roll-out.** On the break heading (one overshoot of ~5–10° accepted, 2026-11-27) the
  wings come level, the collective comes back to what level flight needs, the sink stops and he
  **flies level at the height he has reached**, at the commanded speed. (Which height: Finding 1.)
- **BE9 — Same at every entry speed.** BE1–BE8 hold from about 100 to 250 km/h; a slow entry does
  not decay into the LV-3 low-speed regime (λ < 1), where a break becomes a calm pedal turn.
- **BE10 — Nothing new to hear** (E10 stands).

What 30° buys, by speed (steady level-turn rate `g·tanφ/V`, roll-in/out excluded; ordinary turns
cap at `max_turn_bank_deg` = 20°, ~23° peak in the toy plant):

| entry | 30° break: rate / 90° / 180° | ordinary (20°): rate / 90° | old 60° cap: 90° | 100 m over the 90° = avg sink |
|---|---|---|---|---|
| 120 km/h | 9.7 °/s / 9 s / 18 s | 6.1 °/s / 15 s | 3 s | 11 m/s |
| 200 km/h | 5.8 °/s / 15 s / 31 s | 3.7 °/s / 24 s | 5 s | 6.5 m/s |
| 250 km/h | 4.7 °/s / 19 s / 38 s | 2.9 °/s / 31 s | 6 s | 5 m/s (break away: 2.6) |

### Open assumptions

- **Roll-out height** — serves the why: level at the height reached; would not: climb back to the
  standing altitude goal, which is what the code does now by construction (Finding 1).
- **The no-spare-height turn's bank** — serves: steeper than ordinary, e.g. the break bank (30°)
  with height held; would not: an ordinary turn sent a higher rate, which the 20° cap reduces to an
  ordinary turn (Finding 2).
- **Where "no altitude to spare" is decided** — serves: continuously, one rule — the collective
  drop shrinks as the margin to floor/budget shrinks, so a low entry barely drops it (BE7) and a
  high one reaches the floor with the sink already arrested (BE6); would not: a one-time entry
  switch (a break at 60 m AGL drops collective, meets the floor 2–3 s later and reverses — the
  pumping the user calls attitude changes), or entry-only with no reaction mid-turn. The user's two
  answers ("if there is no altitude to spare…" and "more collective, slower turn") read as one rule
  seen at its two ends.
- **The floor reaction's order** — serves: bank off and collective up together, started early;
  would not: the vertical channel simply re-engaged at the floor while the bank stays on (Finding 3).
- **The 100 m budget's bottom, far above the ground** — serves: the same reaction as the floor (the
  user's own rule, *"should not lose more than 100 m"*); would not: treating only 50 m AGL as real.
- **Collective drop size** — serves: a first cut (25 %) held while the margin allows; would not, on
  long breaks: a fixed 25 % that spends the whole 100 m in the first third of a break away at cruise
  and flies the rest as BE6's slow recovery (Finding 4 — question, not concern).
- **Which speed is kept** — serves: the entry IAS, which equals the commanded speed in nearly every
  case; would not: a speed change in progress dropped silently (a break called mid-acceleration
  should not lose the commanded speed afterwards).
- **Pedal** — serves either reading below, but they differ: ball centred ("coordinated turn",
  2026-11-28) or the 2026-11-20 Q6 *"deliberate extra in hard turns"*. Question 5.
- **Terrain ahead during the break** — serves: M3's look-ahead keeps working as the nose swings,
  so a break toward rising ground arrests the sink earlier; would not: a floor that only reads the
  ground directly below while sinking toward a slope.

### Findings

1. **Roll-out: the existing law climbs back to the pre-break height; the user's words say level.**
   Lens: purpose / crew sense.
   - **Assumption:** main-loop reading, *"on roll-out, back to the ordinary level-flight law, which
     finds what is needed"*.
   - **In the sim:** the shaper's goal during a break is `max(alt_goal, break_floor)`; *"a break
     never writes `alt_goal_m`"* (`flight_control.lua` ~L1259–1262). When the break settles the
     floor drops away and the shaper drives back to the standing goal — up to 100 m of climb.
   - **The pilot would see:** a break that escapes low, then an uncommanded climb straight back to
     the height he left, re-exposing the aircraft to whatever he broke away from.
   - **Grounded in:** user, verbatim, *"On roll out, restore to whatever is needed for level
     flight"* — level flight, not a climb; and the code comment above.
   - **Suggests:** the roll-out height becomes the held height (the player re-commands one if he
     wants it). The user's words support this reading; confirm (Question 1). Contradicts **BE8**.

2. **"Just command more turn rate" changes nothing if it goes to the ordinary turn.** Lens: world
   truth (of the law).
   - **Assumption:** the no-height fallback is an ordinary heading goal with a higher rate.
   - **In the sim:** an ordinary turn's rate ceiling is `law_turn_rate_at_bank(max_turn_bank_deg =
     20°)` (`flight_control.lua` ~L1077); only a break's `rate_override` raises it. More commanded
     rate on an ordinary turn is clipped to the same 20° turn.
   - **The pilot would see:** "break right" at 60 m AGL flying exactly like "turn right 90".
   - **Grounded in:** user, *"fly a more normal turn, just command more turn rate"*; the code.
   - **Suggests:** the fallback keeps a steeper bank than ordinary (the break bank, height held) —
     Question 2. Contradicts **BE7**.

3. **The floor reaction cannot be "re-engage the vertical channel" while banked.** Lens: the
   envelope / non-obvious case.
   - **Assumption:** at the floor, the existing break-floor clamp plus LV-2 C's 30 m height-give
     band produce "more collective, slower turn".
   - **In the sim:** that machinery was in place on the failed sortie and it ended at h_ref 45 m,
     below the floor; the failure mechanism was collective driven up at steep bank at 200+ km/h,
     pitching the nose up harder than full forward cyclic could hold. A break sinking at 6–10 m/s
     that meets the floor and only then asks for collective repeats it at smaller scale.
   - **The pilot would see:** the nose rising and speed bleeding at the bottom of the break — the
     first sortie again.
   - **Grounded in:** the 2026-11-28 sortie log reading; user, *"more collective, slower turn. Not
     hitting the ground is priority."* (both actions, ground first).
   - **Suggests:** the sink is arrested before the floor (lead grows with sink rate), bank comes off
     with the collective, not after it. Contradicts **BE6** if filled the obvious way.

4. **30° is a break mostly in its energy, not its rate — and it spends more height per degree than
   60° did.** Lens: purpose. *Advice, not a veto: the user chose 30° "for now".*
   - At 30° the rate is ~1.6× an ordinary turn's (table): 90° in ~15 s at 200 km/h against ~24 s;
     the old 60° cap did it in ~5 s. At 250 km/h it is 4.7 against 2.9 °/s — distinguishable, not
     dramatic. What makes it a break is BE2/BE3: speed and rotor kept.
   - At a given sink rate, height lost is proportional to time in the turn, so a 30° break loses
     about 3× the height a 60° one would for the same heading change. A break away at cruise
     (31–38 s) fits the 100 m budget only at ≤ 2.6–3.2 m/s average sink, which a 25 % collective
     drop will very likely exceed (my estimate — unmeasured): the budget goes in the first part
     and the rest is BE6's slower recovery turn.
   - **Grounded in:** the user's own *"steep bank turns aircraft fast"* and *"30–60 degrees"*;
     arithmetic above.
   - **Suggests:** 30° is a sound first step — it tests the vertical-channel change (the sortie's
     root cause) where a failure is recoverable. The card should record the 90° time against an
     ordinary 90° at the same speed and the height used, so the next bank value is chosen from a
     measurement, and so "it works but it isn't a break" is not mistaken for the recipe failing.

5. **Low entry speed (100–120 km/h).** Lens: envelope. *My understanding of the aircraft, so a
   question, not a finding.* At 120 km/h a 30° break is already brisk (~9 s for 90°) and the
   budget allows ~11 m/s average sink, so height is not the constraint there; speed is. If the
   same 25 % drop sinks harder at low speed, holding speed may need little nose-down or even
   nose-up — and if speed is lost the break slides into LV-3's λ blend (BE9). Whether the drop
   should shrink at low entry speed is Question 4.

6. **Right breaks and the right-pedal cap — flag only.** Lens: world truth. User, verbatim
   (2026-11-20): *"As collective increases, more right pedal is needed"* — so lowering collective
   in a break **reduces** the right-pedal need, and the known authority cap (pedal arg ≈ 0.32 −
   command, `2026-11-18-bl16-m0-flight-axes-findings.md`; arg pinned at −0.567 at full command,
   second sortie 2026-11-28) should bite less *during* a right break than in slow flight. Where it
   could bite is where collective comes back up while still in a right bank: BE6's floor reaction
   and the BE8 roll-out. The card should fly right breaks and watch the ball and yaw there; a
   right-yaw problem at those moments belongs to the pedal-cap item, not to the break recipe. The
   SAU confound (H/K/T on, sortie 2) has to be ruled out on the same card.

Vignette walked (non-obvious): break left at 200 km/h, 150 m AGL, the new heading pointing up a
valley side. Budget bottom is at 50 m (both budgets meet). Collective drops, sink ~8 m/s; the
ground ahead rises as the nose swings, so the margin shrinks from both ends. BE6 holds only if the
floor sees the terrain ahead (open assumption above) and arrests the sink early; if it reads only
the ground below, the floor reaction starts late, with bank on, into rising ground — Finding 3's
case with terrain added. The turn finishing slower here is the right answer, by the user's own
priority.

### Questions for the user

1. After the roll-out, does he fly level at the height he has reached, or climb back to the height
   you had before the break? (Recommend: level at the height reached — your *"whatever is needed
   for level flight"*; you re-command a height when you want one.)
2. With no height to spare, should the turn bank steeper than an ordinary turn (e.g. the break's
   30°, height held)? (Recommend: yes — otherwise "more turn rate" flies exactly like an ordinary
   turn.)
3. Should the collective drop shrink as the height left to spend shrinks — so a low break barely
   drops it and a long break away does not spend its 100 m in the first ten seconds? (Recommend:
   yes; it is your two answers as one rule.)
4. At a slow entry (100–120 km/h), the same 20–30 % collective drop, less, or none?
5. Pedal in a break: ball centred ("coordinated turn"), or still the deliberate extra pedal into
   the turn from 2026-11-20?
6. Break away (180°) at 30° takes ~31–38 s at cruise and will likely use the whole 100 m — fine for
   now, or should break away bank steeper?

## Plan check — 2026-11-28 — LV-2 rework

**Verdict:** CONCERNS

Checked `plan.md` "## LV-2 rework amendment (2026-11-28)" against this file's "Goal check —
2026-11-28 — LV-2 rework" (BE1–BE10) and the answers in `explore-notes.md` "LV-2 re-explore" /
"Goal check's six questions". `memory-search.py break bank floor collective turn slower` — not
indexed; this is a fresh design with no prior decision to check against, so no `gq.sh` query was
needed beyond that.

| expectation | stage | status |
|---|---|---|
| BE1 | B (bank 30°), D.3 (collective drop), pedal unchanged | met |
| BE2 | C (speed loop unchanged) | met |
| BE3 | D.2/D.3 (collective reduced, rotor unloaded); card watches 88% | met |
| BE4 | D.1/D.4 (release fraction, unchanged safety net), E (roll-out) | met |
| BE5 | B (bank-derived rate ceiling); card times 90° break vs ordinary turn | met |
| BE6 | D.2/D.3 (collective), D.4/G (bank) | **contradicted** — see Finding 1 |
| BE7 | B + D.1, walked explicitly in G | met |
| BE8 | E (roll-out writes `alt_goal_m` to height reached) | met |
| BE9 | D.3 (speed-scaled drop, 100–120 km/h floor at 0.5); λ-decay defect named as out-of-scope risk, not a BE9 gap — see Finding 2 | met |
| BE10 | no new vocabulary or audio-path change | met |

### Findings

1. **BE6's "bank comes off" is reserved for an exception the plan itself says should rarely fire — so the normal near-floor path does not deliver "the turn finishes more slowly."** Lens: world truth (of the law) / purpose.
   - **Assumption:** D.2/D.3 (collective recovery: `a_u_d` fades back to ordinary, `break_drop` fades to 0) plus D.4 (the existing `phi_scale`/`effective_shortfall` safety net) jointly deliver BE6.
   - **In the sim:** Section B states bank is "not scaled by margin or anything else... full stop," and Section D.4/G label the case where `phi_scale` actually eases bank as "the exception path, not the common one" — "most breaks at 30° never reach this." Turn rate is `g·tanφ/V` (goal check's own table); with bank fixed at 30° and speed held per BE2, rate — and therefore how long the 90°/180° takes — cannot change. Only collective moves in the normal (non-exception) path.
   - **The pilot would see:** approaching the floor, the collective visibly comes up (sink arrests) but the turn keeps going at the same rate it had the whole way — not "the turn finishes more slowly," which BE6 states as the expected outcome of the ordinary floor reaction, not a rare recovery.
   - **Grounded in:** `plan.md` lines ~1537–1542, ~1625–1629, ~1693–1698, ~1755 (the architect's own wording); user, verbatim, *"more collective, slower turn. Not hitting the ground is priority"* — paired as one instruction, not collective-only.
   - **Suggests:** either BE6's "slower turn" is only meant to describe the rare under-recovery case (in which case BE6's wording should be narrowed, since as written it reads as the ordinary approach-to-floor behaviour), or the design should widen D.4's trigger so bank genuinely eases as margin runs out mid-break, not only when collective provably cannot keep up. This also leaves the "floor reaction's order" open assumption only half-settled: the collective half (early engagement via `break_recovery_lead_s`) avoids the "re-engages late" failure mode the goal check warned against, but the bank half does not — bank staying on through the recovery is exactly the "would not" case the open assumption named, just arrived at earlier rather than at the floor itself.

2. **BE9's own speed range never reaches the flagged λ-decay defect, so naming it as an out-of-scope risk rather than tracking it as a deferred BE9 item is correct, not a gap.** Lens: envelope.
   - **In the sim:** `λ = 1` at or above 80 km/h (LV-3 amendment, superseding the 25 km/h breakpoint); BE9's stated range is "about 100 to 250 km/h," entirely inside `λ = 1`. The "λ-from-total-ground-speed defect" the plan names in Risks only bites once a break decays into the `λ < 1` regime, which BE9 excludes by construction (and BE2 guards against via speed-hold).
   - **Grounded in:** `plan.md` ~line 2033 (`lambda = 1` at ≥80 km/h), ~line 1873 (defect named as orthogonal).
   - No action needed; noted so a future pass does not mistake the unlinked risk note for a dropped expectation.

### Questions for the user

1. For BE6 (reaching the floor or the 100 m budget mid-break, having flown most of it released): do you want the turn to actually slow down as collective comes back up — which needs bank to ease as part of the ordinary recovery, not only through the rare `phi_scale` safety net — or is "slower turn" in your answer just describing the overall manoeuvre (collective recovering, height arrested) without the bank itself coming off unless recovery is genuinely failing? The current plan only eases bank in the second (rare) case.

## Plan check R2 — 2026-11-28 — LV-2 rework BE6 amendment

**Verdict:** CONCERNS

Checked `plan.md` "### LV-2 rework — BE6 amendment (2026-11-28)" against this file's BE6/BE7 (Goal
check, "LV-2 rework") and the Plan check above whose Finding 1/Question 1 it answers ("A, ease bank
too"). `memory-search.py w_ref shaped vertical speed reference measured sink` — not indexed.
`gq.sh` on the w_ref/measured-sink question returned generic graph noise (no node on this
mechanism) — undocumented, confirmed by reading the code directly rather than assumed absent.
Not yet implemented at this tip (`grep break_release aircraft-layer/dcs-export/Petrobrain/
flight_control.lua` finds nothing) — checked against the plan's own described mechanism and the
code it amends (`a_ref_h`/`w_ref` integration ~L1279–1322, `a_u_d` blend D.2 ~L1592–1607,
`k_vs_error` feedback ~L1436, the collective-saturation lead clauses ~L1347–1353).

| expectation | stage | status |
|---|---|---|
| BE6 | D.4a (`recovery_phi_scale`, new) | **contradicted** — see Finding 1: the easing signal is weak exactly when BE6 needs it |
| BE7 | D.4a's own floor case (`sink_being_arrested_mps ≈ 0` since `a_u_d` is ordinary from frame 1) | met — confirmed with either signal, see Finding 1 |

### Findings

1. **`state.w_ref` is a free-running virtual reference, decoupled from the real aircraft during
   RELEASED — so by the time BE6's recovery needs easing, the signal the amendment reads can have
   already decayed to ~0.** Lens: world truth (of the law).
   - **Assumption (the pointed question):** in RELEASED, `a_u_d` blends toward 0, so `w_ref` then
     follows the real sink, and `-w_ref` at the start of RECOVERING ≈ the actual descent rate.
   - **In the sim:** `alt_goal_agl` is floored at `break_floor` unconditionally the instant a break
     starts (`state.rate_override_deg_s ~= nil`, ~L1274–1278) — **not gated by `break_release` at
     all**. `w_ref`'s own update (`a_ref_h` from `err_h`/`omega_alt`/`law_zeta`, then `next_state.
     w_ref = state.w_ref + a_ref_final * dt`, ~L1279–1322) runs every frame from this floored
     target, entirely before and independent of D.2's `a_u_d` blend (D.2 only scales `a_u_d`, which
     feeds the collective solve downstream — it has no path back into `w_ref`'s own integration).
     The only feedback from the real aircraft into `w_ref` is the saturation-lead clause
     (`collective_was_capped`/`floored`, ~L1347–1353), gated on `u_c >= 0.999` or a positive
     `dbg_shortfall` — during ordinary RELEASED flight (collective deliberately *reduced* by D.3's
     `break_drop`, not pinned at the ceiling) this does not engage. So `w_ref` is a second-order,
     critically-damped (`law_zeta = 1.0`), accel-capped (`alt_accel_cap_mps2 = 1.0 * schedule_g`,
     ≈ 0.86–1.0 at 120–250 km/h) model that chases `break_floor` **on its own clock** — roughly a
     15–25 s settle for a 100 m error at this cap/`omega_alt = 0.5` — regardless of how long the
     real aircraft actually takes to use up its real margin, since the real sink is governed by
     bank + `break_drop` physics that D.2 has just removed from the collective solve, not by this
     shaper. The goal check's own table has 180° breaks away at cruise taking 31–38 s — longer than
     the virtual model's settle time — so for any break flown released longer than the model's own
     ~20 s, `state.w_ref` reaches ~0 (virtual "floor reached, sink arrested") **before** the real
     margin (`height_margin_m = measured.h_m - break_floor`, which correctly uses real height) runs
     out and `break_release` starts falling.
   - **The pilot would see:** exactly BE6's failure case, now via a different mechanism than the
     one the amendment fixed — flying released long enough for the virtual model to "settle," then
     reaching the real floor: `sink_being_arrested_mps = max(0, -w_ref) ≈ 0`, so
     `recovery_phi_scale ≈ 1.0` and bank does *not* ease, while the real aircraft is still sinking
     at whatever rate bank + reduced collective actually produced. Collective comes up (D.2/D.3,
     unaffected) but the turn does not slow — the precise "not 'more collective, slower turn'"
     complaint Finding 1 of the prior Plan check raised, reopened by a signal choice rather than by
     a missing mechanism this time.
   - **Grounded in:** `plan.md` D.4a formula (~L1936–1949) and its own commentary ("at
     `break_release = 1`... `recovery_phi_scale = 1.0` — bank stays at 30° while the aircraft
     sinks, exactly as designed" — true for the *virtual* sink, silent on whether it still tracks
     the *real* one by the time release falls); `flight_control.lua` ~L1274–1322, ~L1347–1353,
     `flight_profile.lua` L60 (`law_zeta`), L68 (`omega_alt`), L105 (`alt_accel_cap_mps2`).
   - **Suggests:** read `sink_being_arrested_mps` off **`measured.w_mps`** (the real vertical
     speed the estimator already produces, used throughout this same function, e.g. the `a_u_d`
     error term at ~L1436) instead of `state.w_ref`: `math.max(0.0, -(measured.w_mps or 0.0))`.
     This does not change BE7 — there, `a_u_d` is ordinary from frame 1, so if the collective loop
     is actually holding height, `measured.w_mps` stays near zero through the scenario just as
     `w_ref` does (both read ~0; checked both ways). It fixes BE6 because `measured.w_mps` decays
     to zero only when the real sink is actually arrested, not on the shaper's own unrelated
     clock. Trade-off to weigh against the tuning note already in the plan (`k_phi_recovery_ease`'s
     own first-cut caveat about "ordinary turbulence-scale `w_ref` noise"): raw `measured.w_mps`
     is at least as noisy as the shaped `w_ref` it would replace, so the same noise-flicker risk
     near the RECOVERING floor applies, possibly more so — worth a light filter (or reusing
     whatever smoothing the estimator already applies to `measured.w_mps` elsewhere) rather than
     the raw per-frame value, not a reason to keep `w_ref`.

No other BE regressed: BE1–BE5, BE8–BE10 are untouched by this amendment (it adds only D.4a, gated
`class == "break"`, folded into `phi_scale` via `math.min` alongside D.4's existing term — D.4
itself, the M3 terrain override, and every other channel are explicitly "not touched by a single
character," confirmed against the diff described in the amendment text; no code to re-read since
nothing is implemented yet).

### Questions for the user

1. Swap D.4a's `sink_being_arrested_mps` from `state.w_ref` to `measured.w_mps` (the real vertical
   speed), so the easing tracks what the aircraft is actually doing rather than a virtual reference
   that can settle to zero on its own clock well before a long released break's real margin runs
   out? (Recommend: yes — `state.w_ref` has no feedback path from the real aircraft during
   RELEASED, so it is the wrong signal for "is a real sink being clawed back.")

## Goal check — 2026-11-28 — low-speed yaw authority

**Verdict:** CONCERNS

Checked at `8189b96a` (`fix/bl16-flight-epoch-bound`). Inputs: `docs/acceptance/2026-11-28-sortie-
feedback.md` (second sortie, third sortie, "User's answers on the pedal cap", the hover/temperature
remark, "Pedal-stops probe and the stops decision"); `aircraft-layer/research/2026-11-28-mi24p-hand-
flown-trim-and-transitions.md`; `aircraft-layer/research/2026-11-28-mi24p-pedal-stops.md` (both
probe runs); `plan.md` "LV-3 amendment (2026-11-27)" incl. U12–U17 answers; `explore-notes.md` "LV-3
explore" and "LV-3 diagram review corrections"; `debug-2026-11-24c.md` finding 1; earlier user words
on the same failure (`2026-11-24-sortie-feedback.md` row 10, `2026-11-27-sortie-feedback.md`,
`plans/flight-control/explore-notes.md` 2026-10-26); this file's 2026-11-20 E8/E10;
`body-layer/ROADMAP/BL-16.md` (the U17 open item); `flight_control.lua` read only to confirm what
the pedal-limit guard and write bias do today.

### Why

When Petrovich slows the Hind down or holds it slow, he must **never lose the nose to the left**:
a left-yaw runaway at low speed and low height is the one thing a pilot cannot recover from
afterwards (*"left yaw can get out of control fast and then there's no more right pedal to do
anything about it"*). The player hands over at low speed so they can look out and work the sight.
That only works if Petrovich flies the slow end the way they do: right pedal in before the nose
moves (*"I lead since I know more right pedal will be required"*), and knowing where the pedal
ends so he gives up collective, and height if he has to, *before* he gets there.

Why once more: this is the **fourth** sortie in five days to lose yaw at about 50–60 km/h
(2026-11-24 row 10 *"Not enough right pedal"*; 2026-11-27 *"right pedal was added too late and too
slowly"*; the sixth re-fly's runaway; 2026-11-28 *"pedal reacts too slowly -> loss of control"*).
Each fix so far dealt with one mechanism. The purpose is wider than any of them. Low speed is
where the Hind has least yaw margin, so Petrovich has to manage that margin the whole time, not
only react when it runs out. The user's first complaint is **speed of reaction**; the stop is
what turns a slow reaction into a loss of control.

### Player expectations

Each one is checked on the trace and from the seat, re-flown with **SAU H/K/T/ALT off and the
stops off**, as M4 now does (sortie 2 had SAU H on, and that channel works the pedal hydraulics).
The numbers are the pilot's own from one sortie (≈ 925 m field, 13 °C). Treat them as the shape to
match, not as constants.

- **E1 — The slow-down looks like the pilot's.** From cruise to a low commanded speed the nose
  comes up a median of **+5…+8°**, peaks at +10…+15° only briefly, and eases off as the target
  nears. 80 km/h to hover takes about 20–50 s, and vertical speed stays within about ±3.5 m/s. It
  is not +8…+15° held for 20 s (sortie 2).
- **E2 — Speed settles on the target.** On "speed 50" the forward speed settles at 50 within its
  band. It does not run through the target and never goes backwards (sortie 2 reached −58 km/h).
- **E3 — The nose stays on the flight path.** Through the whole slow-down sideslip stays small
  (LV-3's own aim is about 10°). It never builds to 29° and beyond as in sortie 2. If the nose starts
  yawing left while Petrovich wants it straight or right, right pedal moves **within a second or
  two**. Sortie 2's 0.11 → 0.65 over 7 s is the opposite.
- **E4 — Right pedal leads the collective.** As collective comes up through transitional lift,
  right pedal goes in at the same moment. It reaches about the pilot's trim at each speed (arg
  −0.24 at 50–70, −0.36 at 30–50, −0.56 at hover, this density) **without** a left-yaw excursion
  first. The trace shows pedal moving with collective, not after the yaw.
- **E5 — He knows where his right pedal ends.** The pedal ceiling Petrovich believes in is the
  one he actually has: with the stops off, arg ≈ −0.678 at this sortie's conditions, not the
  ±1.0 axis end. On the trace the believed ceiling and the observed pin are the same number. When
  they differ, the observed pin wins.
- **E6 — Ease the collective before the stop.** When the total right pedal comes within a margin of
  that ceiling and more is still needed, collective comes **down**, not merely stops rising, and a
  slight descent is accepted. The nose stops yawing left. He never sits pinned at the stop with
  collective still rising, which is sortie 2's 47–58 s.
- **E7 — No height to spare: speed up.** If easing the collective would take him through the floor
  (`F_eff`, M3), he lowers the nose and gains speed until the pedal margin comes back. By the
  pilot's trim that is about 50–70 km/h, where the right pedal needed is about half the hover
  value. Height never goes below the floor to save the yaw.
- **E8 — Right turns at hover respect the margin.** A commanded right turn at hover is the turn
  that uses up margin. It runs slower, or is finished with collective easing, and never runs out of
  pedal. A left turn is unaffected.
- **E9 — The low-speed yaw handling stays on in a slide.** A sideways slide at low forward speed
  is not forward flight: the nose is not following the flight path and the ball reads nothing. The
  hover yaw-rate loop and the low-speed gentleness must not drop out just because a slide keeps
  total ground speed high. (See Finding 2. As filled today this expectation is broken.)
- **E10 — Silent.** Easing the collective, a slower right turn and a speed-up out of a hover are
  the envelope binding. Per this file's 2026-11-20 E8/E10 (*"the aircraft just does less …
  silently"*), nothing new is said unless the user answers otherwise (Q5).
- **E11 — Same rules on any mission.** On a hot or high mission where hover needs nearly all the
  pedal, he applies the same rules from what he measures. He ends up hovering with less collective,
  or he stops slowing at the speed where his margin runs out. He does not lose yaw because this
  sortie's numbers were assumed. (User: *"Higher up and/or hot air, the opposite."*)
- **E12 — No yaw kick at hand-back.** If he hands back at low speed, switching the stops back on
  does not cut the pedal under the player's feet into a left yaw (Finding 5, Q4).

### Open assumptions

- **Which pedal the ceiling is compared against.** Serves the why: the **total** commanded pedal.
  That is the integrator plus the yaw damper (up to 0.25), the ball term, turn-coordination and
  torque feed-forward, because that sum is what reaches the stop. Would not serve: the integrator
  alone. Today's guard reads `state.t_y` only (`flight_control.lua` ~1550), so a pedal pinned by
  the overlays never trips it.
- **Which domain the ceiling is in, given the ~0.32 write offset.** The law's limits bound the
  *intended* pedal (`p_meas = −arg`). The write is `intended + b`, clamped to ±1. So the reachable
  right pedal is `min(physical stop, 1 − b)`. With b = 0.32 that is about 0.68, which is the
  stops-off pin. Serves the why: a ceiling that takes the smaller of the two, so a drifted `b` (the
  bound allows up to 0.5) cannot make the write clamp the real, unseen limit. Would not serve: one
  constant 0.678 that is right only while b = 0.32. Also `learn_write_bias` skips learning only at
  |written| or |arg| ≥ 0.999, so a pedal pinned at a stop short of that (stops on, −0.567) is read
  as a larger offset. This is not a goal question, but it does decide whether E5 holds.
- **Measured live vs a profile number.** Serves the why: a **profile ceiling known in advance**
  (stops-off value) that the observed pin corrects whenever he hits it, with the *margin* live
  (ceiling minus current total pedal). The probes show the ceiling flat from 14 to 140 km/h and
  moved only by the SPUU switch. What the user says changes with air density is the hover **need**.
  Petrovich measures that anyway, since it is his own pedal position. Would not serve: detecting
  the stop only once the arg stops following the command, because by then it is too late
  (Finding 3). Unverified: whether the ceiling itself moves with OAT or altitude in DCS. One data
  point (Q3).
- **What "act early" means.** Serves the why: the margin is small **and** the need is still
  growing (collective rising, slowing through transitional lift, nose yawing left, or a right hover
  turn under way). Easing starts while there is still pedal left to stop a yaw. Would not serve: a
  trigger at the stop, or one that only caps further collective rise.
- **How much height "slight descent" may take.** Serves the why: easing is allowed down to the
  floor the law already has (`F_eff`), and the speed-up (E7) starts when that floor is reached.
  Would not serve: a new altitude limit of its own, or the altitude hold winding the collective
  straight back up against the easing.
- **Whether the speed-up is a new mechanism.** It is the same manoeuvre as the deferred U17 item
  ("low and slow with RPM drooping — accelerate out of it", `BL-16.md`), which the user kept out of
  LV-3 because *"a deliberate forward acceleration out of a low hover needs its own look at
  obstacles and height"*. Serves the why: one mechanism for both, built when this need forces it,
  using the M3 terrain look-ahead. Would not serve: a second accelerate path next to the deferred
  one (Q2).
- **Pedal lead: feedback or feed-forward.** The LV-3 explore reading left the growing right-pedal
  need to the integrators (*"this can be done with the control law from vertical speed and yaw"*;
  plan D: "No speed-scheduled pedal trim"). Four failures say the feedback arrives late. The
  hand-flown data shows **pedal tracks collective**, and that is the existing torque feed-forward's
  premise. Serves the why: whichever makes E3/E4 visible on the trace. A collective-driven lead fits
  inside the user's words. A *speed-scheduled* trim would depart from plan D's line and is the
  Architect's to justify in one sentence. Would not serve: only raising feedback gains, which still
  lets the yaw lead.

### Findings

1. **The existing near-limit guard does the opposite of the pilot's rule.** Lens: crew sense.
   - Assumption: "set `pedal_limit_positive` to the real ceiling" fixes it, and the guard
     (`pedal_near_limit_margin`, `collective_rate_cap_near_pedal_limit`) "stays, now measured
     against the real stop" (U13 answer).
   - In the sim: the guard only **caps a rising** collective at 0.3/s. Its own comment says it
     "never forces collective down". It also reads the integrator `t_y`, not the total pedal.
   - The pilot would see: with the ceiling corrected, collective still rises, only more slowly,
     while the pedal sits at the stop. That is sortie 2's out-of-control phase, a little slower.
   - Grounded in: the user, verbatim: *"ease collective. That causes slight descent -> if there's
     no altitude to spare, then speeding up is the only option."* The code comment was read to
     confirm today's behaviour.
   - Suggests: E6/E7 are a new behaviour (ease, then accelerate), not a re-tuned guard. Filling the
     ceiling the obvious way and keeping the guard silently breaks **E6**.

2. **λ from total ground speed is inflated by the very failure it exists to handle.** Lens: world
   truth / the non-obvious case.
   - Assumption: λ from horizontal ground speed including the sideways part (U12, the user's own
     answer: *"ground speed (also sideways component)"*).
   - In the sim: sortie 2's slide kept total ground speed above about 76 km/h, so λ fell only to
     0.93 and came back to 1.0. The hover yaw-rate loop had 7 % weight at most. The forward law
     (ball loop, bank to turn) kept flying an aircraft at 65–73° sideslip, sliding backwards.
   - The pilot would see: the low-speed handling that LV-3 built never engages in the case that
     needs it most.
   - Grounded in: the sortie-2 log reading plus U12's verbatim answer. The brief's "λ by forward
     speed" would reverse U12. That is the user's call, not a recommendation from this check. Why
     they included the sideways part is not recorded. A sideways hover translate is the likely
     reason, and a forward-component λ treats that as hover as well.
   - Suggests: ask (Q1). Left as is, **E9** is broken. Note that λ is secondary: if E3 holds, the
     slide never builds. It is still the backstop when E3 fails.

3. **"Measured live" alone arrives too late for "act early".** Lens: purpose.
   - Assumption: from the research note, "Petrovich's limits must come from what he measures in
     flight (where the pedal is against the stop)".
   - In the sim: the stop can be seen only once the pedal is on it, and that is the moment the user
     says nothing is left. The probes show the ceiling fixed by the SPUU switch and flat with
     speed. The density dependence the user describes is about the hover *need*, which Petrovich
     already measures as his own pedal position.
   - Grounded in: pedal-stops probe runs 1–2 and the user's temperature remark.
   - Suggests: a ceiling known in advance and corrected by observation, with the margin measured
     live. A planner who reads "measured, not fixed" literally breaks **E6**.

4. **The first complaint is reaction speed, not the stop.** Lens: purpose.
   - All four user reports name lateness: "too late and too slowly", "reacts too slowly", "I
     lead". At 50 km/h the pilot's trim needs about −0.24…−0.36 of pedal, far from either stop. Sortie
     2 reached the stop only because sideslip had already built to about 30° at the slow pedal
     rate.
   - Suggests: a plan that only fixes the ceiling and the collective easing would pass E5–E7 and
     still fail **E3/E4**. Both halves belong in scope. The SAU H confound means the re-fly decides
     how much of the lateness was SAU.

5. **Hand-back at hover with the stops coming back on.** Lens: the non-obvious case.
   - Vignette: Petrovich hovers with the stops off, using right pedal between −0.567 and −0.678
     (trim −0.56, plus a right turn or a gust). The player says "I have controls". The
     `controls-to-player` sequence switches SPUU power back on, and the cap drops to −0.567 under a
     pedal that needed more. The player gets a left yaw at the moment they take over, with only
     collective to stop it.
   - Grounded in: the measured caps and trim, plus `controls-to-player.md`'s
     `p_spuu_power | on`. The user chose option 2 (*"2"*) without this case being put to them.
   - Suggests: ask (Q4). **E12**.

Vignette walked for E6/E7: "speed 0" at 50 m AGL (AGL goal 50, so `F_eff` = 50 and there is no
height to spare). Easing the collective has nowhere to go, so E7 applies. Petrovich, who was told
to stop, accelerates forward at 50 m toward whatever is ahead. That is exactly the U17 concern
about obstacles. It shows why Q2 is the user's to answer.

### Questions for the user

1. **λ in a slide.** In sortie 2, λ stayed at 1.0 because the sideways slide counted as speed (you
   chose "also sideways component" for U12). Should a slide at low *forward* speed count as slow?
   If the sideways part was there for sideways hover translate, say so and the planner can keep
   both.
2. **Speed-up fallback now?** "No height to spare → speed up" is the same manoeuvre as the deferred
   "low and slow, accelerate out of it" item. Build it now as one mechanism, or ship collective
   easing only and keep the speed-up deferred?
3. **The ceiling in other conditions.** Is the stops-off right-pedal limit (−0.678 here) worth one
   check on a hot or high mission, or do you expect it to stay put while only the hover need
   changes?
4. **Hand-back near hover.** With the stops back on at hand-back, the cap drops under Petrovich's
   pedal if he is using more than −0.567. Keep stops-on-at-hand-back as decided, or switch them back
   on only once you are above some speed or the pedal is inside the cap?
5. **Saying it.** When Petrovich gives height, or speeds up against a "speed 0", stay silent as
   the envelope does today, or one short line, for example "slowing the turn, pedal's out"?

## Plan check — 2026-11-28 — low-speed yaw authority

**Verdict:** CONCERNS

Checked at `f002e78e` (branch `fix/bl16-flight-epoch-bound`). Against the "Goal check —
2026-11-28 — low-speed yaw authority" above. Code read: `flight_control.lua` (`command_for`,
`learn_write_bias`, `law_domain`/`LAW_DIR`/`SIGN`, `pedal_output_now` ~1958, `law_lambda`/
`est.lambda` ~3234) and `flight_profile.lua` (`write_bias_seed.pedals = 0.32`,
`pedal_limit_positive = 1.0`), to check the plan's own domain claims against the code it is
amending, not only against its own prose.

| expectation | stage | status |
|---|---|---|
| E1 (decel pitch shape) | F / Tests (sortie-2 replay) | met, as a tested byproduct hypothesis — no separate mechanism; the Risk names a follow-up "if it persists" but no `[[ID]]`/stage, so a failed hypothesis has nowhere to land (finding 4) |
| E2 (settles on target, no run-through) | F / Tests | met, same byproduct hypothesis, same caveat |
| E3 (right pedal within 1–2 s) | Stage 2 (λ fix) | met for the regime the λ fix restores; **contradicted** in the genuinely-pinned regime by finding 1 — the ease/learner gate fires ~0.32 late, which is the same lateness E3 was written against |
| E4 (pedal leads collective) | existing `k_pedal_from_collective_rate` feed-forward, unchanged | met — confirmed in code at ~1962, not new to this amendment |
| E5 (believed ceiling = observed pin) | Section A | **contradicted** — finding 1 |
| E6 (ease before the stop) | Section B | **contradicted** — finding 1 |
| E7 (speed up when no height) | Section C | met in design, but inherits B's gate — finding 1 |
| E8 (hover turn respects margin) | Section C / U25 | met in design, `margin_frac` inherits the same bias-domain error — finding 1 |
| E9 (slide doesn't drop the handling) | Stage 2 (λ from `v_g_f`) | met — matches explore answer 1 and the code's existing `v_g_f` field |
| E10 (silent, one named exception) | Section E | met |
| E11 (same rules on any mission) | Section A (seed + live correction) | met |
| E12 (no yaw kick at hand-back) | Section F, explicit no-build | not built, **by the user's own explicit decision** (explore answer 4, "turn stops on regardless") — this is Finding 5 accepted as a named risk, not a plan gap |

### Findings

1. **The ceiling-learner gate and the near-ceiling ease both compare the wrong domain, by
   exactly the write bias (~0.32) against a margin of 0.05.** Lens: in the sim / grounded in.
   - Assumption: section A's prose — "the ceiling is expressed in the command/law domain for
     pedals (`LAW_DIR.pedals = 1.0`)... no conversion needed" — and its gate, "`p_meas`'s
     sign-appropriate ceiling entry is within `pedal_ceiling_margin` of **`law_out.pedals`**."
     Section B's ease trigger does the same thing with `state.pedal_total` (confirmed from
     `pedal_output_now` ~1958 — `t_y + ball-P + turn_coord_pedal + yaw_damp_pedal`, all pre-bias).
     Both are compared directly against `ceiling` (seeded 0.678, the stops-off *arg* reading).
   - In the sim (code read, not the plan's prose): `command_for` adds the write bias **after**
     `law_domain(law_out)` — `command[axis] = command[axis] + b` — and `fc_write_bias.pedals`
     seeds at 0.32 (`flight_profile.lua`). `law_out.pedals`/`pedal_total` are the pre-bias
     quantities available *inside* `command_for`'s loop and inside `law_update`; `p_meas = -arg`
     is the physical result, downstream of that +0.32 and of the physical stop. These are not the
     same domain the plan's own opening sentence claims — `LAW_DIR` (sign-only, the law↔command
     mapping) is a different table from the additive write bias, and the plan's "no conversion
     needed" answer to `alignment.md`'s open assumption 2 only addresses the first, not the second.
   - The pilot would see: with `pedal_limit_positive = 1.0` (U13, unclamped), the integrator
     (`t_y`) keeps winding up well past the point the physical arg has already pinned at 0.678 —
     because the arg pins once `pedal_total + 0.32 ≈ 0.678`, i.e. at `pedal_total ≈ 0.358`, while
     the gate (`pedal_total >= 0.678 − 0.05 = 0.628`) does not fire until `pedal_total` reaches
     0.628, roughly 0.27 of further integrator windup **after** the stop is already hit. During
     that whole window the aircraft is pinned, collective keeps rising (B's ease has not engaged —
     this is Finding 1's own complaint, reproduced by the fix meant to resolve it), and
     `learn_write_bias` keeps running (its own guards check `abs(arg) < 0.999`, not 0.678) and
     will read the growing `written − p_meas` gap as bias drift — the exact "real, previously
     undetected trap" item 3 of "what reading the code turned up" says this amendment fixes.
   - Grounded in: `flight_control.lua` `command_for`/`learn_write_bias`/`law_domain`/`LAW_DIR`/
     `SIGN` and `pedal_output_now`; `flight_profile.lua` `write_bias_seed.pedals = 0.32`,
     `pedal_limit_positive = 1.0`.
   - Suggests: the gate and the ease/speed-up/turn-scaling triggers need the bias added back in
     before comparing to `ceiling` — e.g. `pedal_total + (state.fc_write_bias_pedals or
     write_bias_seed.pedals)` — or the ceiling itself needs seeding/learning in the pre-bias
     domain instead. Either closes the gap; the plan currently does neither. **Diagram 3 in the
     plan already states the correct-domain comparison** (`abs(p_meas) >= believed_ceiling -
     margin`) — it conflicts with section A's own prose, which should be read as the thing in
     error, not the diagram.
   - This is squarely a correctness question for Architect/Implementer, not a goal/why question —
     noted here because it changes what the pilot actually experiences (E3/E5/E6/E7/E8 all run
     through the same mis-gated trigger) and because the plan's own Stage 3/4 toy-plant tests,
     if built against the real `write_bias_seed.pedals = 0.32` fixture, stand a good chance of
     catching it mechanically before a sortie does — worth confirming that fixture value is set
     before trusting a Stage-3/4 green run.

2. **E1/E2's byproduct hypothesis has a test but no named fallback.** Lens: purpose.
   - The plan's own Risk list says a residual pitch/speed-overshoot finding "would be a separate,
     smaller follow-up pass, out of this amendment's scope" — correctly flagged, not silently
     absorbed, but it names no `[[ID]]`/stage. Per this check's own rule, that makes it `missing`
     rather than `deferred`, not a failure of the plan's honesty (it says exactly what it does not
     know) but a gap in where the finding goes if Stage 1's replay shows E1/E2 still broken.
   - Suggests: mint a backlog ID for the follow-up now, contingent, rather than after the fact —
     cheap, and it is exactly the kind of deferral this check exists to stop from being quietly
     dropped.

### Questions for the user

- None beyond what the goal check already asked (Q1–Q5, answered in `explore-notes.md`). Finding
  1 is a correctness defect for Architect/Implementer to fix before Stage 3, not a question only
  the user can answer — flagging it here rather than re-opening a question the explore already
  closed.

## Whole-plan check — 2026-11-29

**Verdict:** CONCERNS

First whole-plan read of `plans/flight-lift-vector/plan.md` in full (4550 lines, base through the
Pedal-ceiling domain correction) at tip `a0ef446a`. Cross-read against `explore-notes.md`'s last
three sections and `docs/acceptance/2026-11-29-sortie-feedback.md`. The fix for the calibration
case below is being built separately (debugger, this tip); this check does not re-derive it, only
confirms its shape is present and looks for others of the same kind.

**Decisions and mechanisms, in amendment order:** U1–U8 (base, no commanded-speed floor below
80 km/h, U8) → LV-1 (gain schedule + envelope guards only protect low speed) → LV-2 (bank/rate caps,
`break_floor_agl_m`, U11 "only breaks") → LV-2 rework (break as attitude manoeuvre: bank 30°→40°
later, pitch from the speed loop, collective −20…−30 % of travel, height let go within existing
budgets; BE6; sink-signal correction; established-sink floor fix **specified but not built** —
`floor_binding` stayed a design gap) → LV-3 (λ blend 25/80 km/h on **total** ground speed, U12; full
pedal range, U13; held bank, U15) → M3 (one floor 50 m; look-ahead `w_i=(R_i−A)/max(d_i/V_f−lead,
tau_min)` with `R_i=T_i+c`, **`c = F_eff` or the AGL goal, U21 = yes**; power governor replaces the
5 m/s cap; speed-gives-first, U19/U22 "every climb") → M3 R1 (U19 revised to ≤50 km/h below
commanded) → low-speed yaw authority (pedal-ceiling learner/ease/speed-up, U23–U25; λ from forward
ground speed only for this purpose) → **Floor protection — needed means needed** (builds
`floor_binding`; uncaps both it and `terrain_binding`'s demand once each is genuinely binding,
re-clamped only by the four physical-envelope guards downstream; U27 extends the bypass to the
near-hover jerk ramp too) → Pedal-ceiling domain correction (fixes the pre-bias/post-bias mismatch
in the low-speed-yaw amendment's gate).

### Interaction table

| amendment | earlier decision/mechanism it touches | meaning changed? | finding |
|---|---|---|---|
| Floor protection (needed means needed) | M3's `w_floor`/`terrain_binding`, built on U21's `c = AGL goal` | **yes** — an ordinary commanded climb or a goal sitting above entry height on flat ground now reads, once capped-vs-capped triggers, as an uncapped ground-avoidance pull | **1 (calibration case, confirmed present, fix in progress elsewhere)** |
| Floor protection (needed means needed) | LV-3's `goal_jerk_hover_mps3`/`goal_jerk_edge_mps3` ramp (λ < 1) | yes, flagged by the amendment itself as a Risk, then closed by U27 = yes | none — caught and resolved within the plan |
| Floor protection (needed means needed) | Low-speed-yaw's pedal-ceiling ease exit (section B) | yes — `floor_binding` added as a third contender so the ease's exit no longer hands an unarrested sink to the ordinary shaper | none — caught and resolved within the plan (this is the amendment's own stated purpose) |
| Pedal-ceiling domain correction | Low-speed-yaw's section A/B/C gates (ceiling vs. `pedal_total`, pre-bias) | yes — fixed to compare the physical pedal, not the pre-bias law value | none — caught and resolved within the plan (plan check, 2026-11-28) |
| Low-speed-yaw section C (speed-up) | Floor protection's uncapped `terrain_binding`/`floor_binding` | **possibly** — section C's own trigger (`h_m ≤ F_eff+margin` and `pedal_near_ceiling` and `a_ref_h>0`) has no `not terrain_binding`/`not floor_binding` exclusion, unlike section B's ease gate, which does | **2 (unanalyzed, not shown wrong)** |
| LV-2 rework's break collective drop (−20…−30 %) | Floor protection's `a_u_d = a_u_d_ordinary` when `terrain_binding or floor_binding` | yes, by design — "ground/floor safety wins over the break's own attitude manoeuvre," stated explicitly in the amendment | none — matches the Sane-values ranking |

### Findings

1. **M3's U21 (`c = AGL goal`) combined with "needed means needed" flies an ordinary climb or
   altitude goal as an unlimited ground-avoidance pull — confirmed present at this tip, not yet
   fixed in `plan.md`.** Lens: world truth / grounded in.
   - This is the calibration case named in the task brief. `plan.md` L3541–3542 still reads
     `c = F_eff (or the AGL goal, U21)` and L3893 still answers U21 "yes" — the fix
     (ground avoidance on `c = F_eff` only; AGL terrain-following folded into the routine altitude
     hold, per `explore-notes.md`'s "Ground avoidance is ground avoidance — U21 revised") has not
     landed in `plan.md` at `a0ef446a`. Grounded in `docs/acceptance/2026-11-29-sortie-feedback.md`
     (both upsets) and `explore-notes.md`'s last section. No action needed from this check — the
     debugger is building it on this same tip — but it belongs in the table so a later `grep` for
     this check finds it recorded, not only in the sortie note.
   - **Also worth carrying into that fix**: the M3 Risks line "the AGL shaper's frame mismatch
     (finding 2) remains for goals above the floor unless U21 is yes" (L3858) will read backwards
     once U21 is revised to "ground avoidance only" — it should become "...unless the routine
     altitude hold also looks ahead, which the 2026-11-29 revision gives it." A wording fix for
     whoever lands the `plan.md` edit, not a new behavioural question.

2. **The pedal-ceiling speed-up override (section C) is not gated on `not terrain_binding`/
   `not floor_binding`, unlike the ease it sits beside (section B).** Lens: the non-obvious case /
   whose job.
   - Assumption: section C's trigger is `measured.h_m ≤ F_eff + pedal_no_height_margin_m` and
     `pedal_near_ceiling` (B's own test) and `a_ref_h > 0.0` — three conditions, none of which
     excludes `terrain_binding` or `floor_binding`. Section B's ease, immediately above it, does
     exclude both (`not terrain_binding and not floor_binding and pedal_near_ceiling...`).
   - In the sim: a plausible case clears all three of C's conditions while terrain or the floor is
     also binding — low over ground that is itself demanding climb (height at or near `F_eff`),
     pedal pinned, and the ordinary shaper still wanting lift. At that moment `terrain_binding` or
     `floor_binding` already owns `a_ref_final`/`w_ref` (uncapped, since "needed means needed"), and
     section C independently pushes `v_ref` up toward `pedal_recovery_speed_kmh` (60 km/h) on top of
     it. Faster flight is not obviously wrong here (translational lift also helps a climb), but the
     plan never states this co-occurrence was considered, and the Risks/Tests sections for both
     amendments test each trigger in isolation (the "Terrain subordination" test checks
     `pedal_binding` stays false when `terrain_binding` is true, but does not check section C's
     speed-up under the same combination).
   - The pilot would see: Petrovich asking for more speed and maximum climb at the same time, close
     to the ground, with no test on file showing that combination was flown or simulated.
   - Grounded in: `plan.md` section C's trigger text and the Floor-protection section's own
     Co-moving-fields table, which lists `pedal_binding`'s subordination to `terrain_binding`/
     `floor_binding` but says nothing about `v_ref`'s speed-up trigger.
   - Suggests: either state explicitly that the speed-up is meant to run alongside a binding
     terrain/floor demand (and add the combined case to Tests), or gate section C the same way
     section B is gated.

### Sane-values check (root `CLAUDE.md`, "Sane values, always")

- **Aircraft limits ranked first:** confirmed — the Floor-protection section states explicitly that
  the uncapped `a_required`/terrain demand "flow through `a_u_goal_s`... into `a_u_d`... and **only
  there** do the four guards [RPM-warning ease, blade-stall rate cap, engine-RPM schedule,
  anti-windup at ±1.0] actually bound the commanded collective," unchanged by this amendment. The
  shaper/schedule caps a protective demand bypasses are the *routine* rank, not the first.
- **Protective need must be real:** violated at this tip by the U21/needed-means-needed
  combination (Finding 1) — a goal is being read as terrain. The fix is in progress on this branch.
- **No separate numeric ceiling invented in place of the removed caps:** confirmed — `a_required`
  and the uncapped terrain demand are computed, never configured; `floor_binding_accel_cap_mps2`
  was explicitly removed rather than widened.

### Questions for the user

- None. Finding 1 is already being fixed on this tip; Finding 2 is a correctness/completeness
  question for Architect or the fix's own author, not one only the user can answer — worth a line
  in whatever flight card follows the floor-binding fix.

## Whole-plan check — 2026-11-29

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; "floor",
"collective", "pedal", "terrain" below are simulated Mi-24P systems in a game, nothing here
touches real hardware.

Read `plan.md` in full (~4550 lines, LV-0 base through LV-1, LV-2/LV-2 rework/BE6/sink-signal
correction/established-sink floor fix/"Floor protection — needed means needed", LV-3, M3/R1, low-
speed yaw authority, pedal-ceiling domain correction), this file's every goal/plan check, and
`explore-notes.md`'s last three sections (floor fix and the acceleration caps; "what is actually
needed"; "ground avoidance is ground avoidance — U21 revised"). `docs/acceptance/2026-11-29-
sortie-feedback.md` read in full. At this tip (`a0ef446a`), `plan.md` still reads `c = F_eff (or
the AGL goal, U21)` in M3 section B — the U21 fix is not yet written into the plan text; a
debugger is building it separately, out of this check's scope, and is noted only where it bears on
other findings below.

**Verdict: MISALIGNED** — not on the goal (the why, "needed means needed," stands, confirmed
2026-11-29), but on one mechanism built to serve it: the uncapped-acceleration design in "Floor
protection — needed means needed" has no ceiling grounded in a physically plausible Mi-24P climb/
sink acceleration anywhere before the physical-envelope guards, which is the exact shape the
user's own new standing rule — "Sane values, always" (root `CLAUDE.md`, 2026-11-29) — was written
to rule out, and the calibration case's own known fix (ground avoidance on `c = F_eff` only) does
not close it. This is a finding about the mechanism, not a re-litigation of the why; Architect
should revisit the "needed means needed" mechanism's own magnitude bound before the next card.

### The calibration case, confirmed present and not yet in `plan.md`

| amendment | earlier decision/mechanism it touches | meaning changed? | finding |
|---|---|---|---|
| M3, §B ("the look-ahead... Q1 → A", U21 = yes) | the terrain look-ahead's clearance height `c` | yes — `c = AGL goal` makes a routine altitude command read as ground to clear | already found by the user (`explore-notes.md`, "Ground avoidance is ground avoidance"); fix in progress by a debugger, not yet in `plan.md` |
| "Floor protection — needed means needed" (uncaps `terrain_binding`'s demand) | M3's terrain demand, previously comfort-capped | yes — the uncap turns U21's mislabeled climb into an unlimited one | same case; both halves (the mislabel and the uncap) were needed together to produce the sortie, as the task's own framing already states |

### Interaction table (the general finding, independent of U21)

| amendment | earlier decision/mechanism it touches | meaning changed? | finding |
|---|---|---|---|
| "LV-2 rework — established-sink floor fix" (`a_required = sink²/(2·margin)`, capped at a new 5.0 m/s² ceiling) | the ordinary `alt_accel_cap_mps2` (1.0) comfort cap | yes — a second, larger, but still-finite ceiling is introduced for the emergency case | none yet — a named, bounded first cut |
| "Floor protection — needed means needed" (removes the 5.0 m/s² ceiling: `a_ref_final = a_required`, no `min()`) | the fix immediately above, built the same day | yes — the only ceiling the established-sink fix had is deleted outright, and the same uncap is applied to `terrain_binding`'s `(w_floor − state.w_ref)/dt` | **Finding 1 (below).** Nothing replaces the removed ceiling with a bound grounded in the aircraft's own physical climb/sink authority; "uncapped" is read as "no ceiling at all," not "no *routine* ceiling," which is a stronger claim than root `CLAUDE.md`'s rule permits |
| M3 §C, power governor (`w_ref` tracks `measured.w` + lead while `shortfall > 0` or collective at ±1) | the same uncapped `a_ref_final`/`w_floor` chain | no formula change, but its *role* changes — it is now the only thing standing between an uncapped one-frame reference spike and the next frame's correction | **Finding 2 (below)**, a consequence of Finding 1: this is the mechanism the sortie trace shows firing one frame after the spike (`collective +1.00` → next frame `collective −1.00`), i.e. exactly the bang-bang the governor was never designed to absorb gracefully, only to eventually correct |
| Low-speed yaw authority, §B (`pedal_binding`, designed for a near-hover/low-margin pedal-ceiling regime) | the collective/yaw coupling (torque feed-forward → pedal) | no — `pedal_binding`'s own trigger is unchanged | **Finding 3 (minor, noted)**: sortie 1 shows `pedal_binding` true at 188 km/h cruise, a regime its own design ("near ceiling… no height to spare") was never meant to run in. It fired as a downstream symptom of Finding 1's collective flip (torque swing → yaw → pedal pinned), not because the mechanism itself is wrong — named so a future card does not misdiagnose a `pedal_binding` event at cruise as a `pedal_binding` defect |
| "Floor protection — needed means needed", U27 (bypasses `goal_jerk_hover_mps3`/`_edge_mps3` near hover, answered "yes" against the plan's own "no" recommendation) | the jerk ramp between `a_ref_h`/`a_ref_final` and `a_u_d` | yes, deliberately | none — correctly settled, with a named near-hover test added; consistent with "needed means needed" |

### Named concepts against their own name

- **"Needed" is not yet bounded by "sane."** The user's own two-part rule (2026-11-29) is "the need
  must be real" (U21's job) **and** "sane values, always" (a separate requirement, on the
  *magnitude* of the demand once the need is real). The plan's "Floor protection — needed means
  needed" section answers only the first half for terrain (by leaving the *trigger* capped) and
  does not answer the second half for either `floor_binding` or `terrain_binding`: once triggered,
  `a_required`/the uncapped terrain demand is a bare kinematic ratio with no upper bound before it
  reaches the collective-rate guards. A genuine, small-margin terrain encounter (a real cliff, not
  a mislabeled goal) can still produce the same multi-thousand-m/s² reference the sortie measured
  at 1458 m/s² — the fix in progress closes the *false positive* (an altitude goal read as
  terrain), not the *unsane magnitude* once a real one fires.
- **"Aircraft limits and controllability first" is enforced only at the output, not at the
  reference.** Root `CLAUDE.md`'s new rule ranks aircraft limits/controllability above the
  protective need. In this law, the physical-envelope guards (rotor-RPM ease, blade-stall cap,
  engine-RPM schedule, anti-windup) act on `u_c`'s *rate* and on the final ±1.0 clamp — after
  `a_ref_final`/`a_u_d`/`n_d` have already been computed from the uncapped value. A single frame
  can still write `u_c = +1.00` from an insane reference before any rate guard has a chance to
  taper it (the sortie's own first-frame jump), and the very next frame's correction is what
  produces the flip. The priority order as built is: protective demand (uncapped) → output clamp
  → rate guards catch up next frame — not "aircraft limits/controllability first."

### Findings

1. **"Needed means needed" removed the only ceiling on the protective vertical-acceleration demand
   and replaced it with nothing, not with a bound grounded in the aircraft's own physical climb/
   sink authority.** Lens: world truth / the envelope.
   - Assumption: that "uncapped" and "bounded only by the physical envelope guards" (the plan's
     own words, "Floor protection — needed means needed," "What 'bounded by the physical envelope'
     means concretely") are the same thing. They are not: the guards named (rotor-RPM ease, blade-
     stall cap, engine-RPM schedule, anti-windup) bound the *collective output's rate and travel*,
     never the *reference* (`a_ref_final`/`a_u_d`) that feeds the error terms upstream of them.
   - In the sim: `a_required = sink_now² / (2·margin_now)` and `a_ref_final = (w_floor −
     state.w_ref)/dt` (terrain, once its capped value exceeds the current `a_ref_final`) are both
     literally "a raw ratio… passed downstream," the exact pattern root `CLAUDE.md`'s "Sane
     values, always" names as a defect "wherever it comes from" — written 2026-11-29, the same day
     this section's own sortie happened, and not yet reconciled against this section's own design.
   - The pilot would see: a one-frame reference of 1458 m/s² (measured, sortie 1) drives `n_d` and
     `u_c_ff` to the collective's full travel in one step; the power governor corrects it the
     *next* frame by clamping `w_ref` to `measured.w + lead`, which is the full-up-then-full-down
     flip, the nose yaw spike, and the "oscillation in turn" the user reported. This reproduces
     with any sufficiently small margin and developed sink, terrain-caused or not — the U21 fix
     removes one way to reach a small margin falsely, not the lack of a ceiling once one is real.
   - Grounded in: `docs/acceptance/2026-11-29-sortie-feedback.md`'s own log analysis (1458 m/s²,
     one-frame collective +1.00 → −1.00); `plan.md` "Floor protection — needed means needed",
     "Mechanism" and "What 'bounded by the physical envelope' means concretely"; root `CLAUDE.md`
     "Sane values, always — every Petrovich action."
   - Suggests: a named, physically-justified ceiling on `a_required`/the uncapped terrain demand
     (e.g. a stated first cut tied to the Mi-24P's own measured collective-to-acceleration
     authority, the way `floor_binding_accel_cap_mps2` was before it was removed — but derived from
     a real capability figure, not reinstating an arbitrary 5.0) — this is a question for
     Architect, not a redesign done here.

2. **The power governor is now the only thing standing between an uncapped one-frame reference
   spike and next-frame correction, and the plan treats this as "eventually right" rather than
   naming the one-frame transient as a cost.** Lens: the envelope / the non-obvious case.
   - Assumption: M3 §C's power governor ("the reference then tracks what the aircraft can actually
     do") was designed against a *capped* `a_ref_h`/`w_floor`, where the gap between the reference
     and reality is bounded by `alt_accel_cap` each frame. "Needed means needed" changed what feeds
     it without revisiting whether the governor's own one-frame lag is still a comfort property
     (correcting a small overshoot) rather than a safety one (correcting a multi-g swing).
   - In the sim: confirmed by the sortie trace (Finding 1's grounding) — the governor did
     eventually clamp `w_ref`, but only the frame *after* the spike had already driven collective
     to +1.00 and the nose had already begun yawing.
   - The pilot would see: exactly the two 2026-11-29 upsets — oscillation in the right break,
     "unable to maintain hover" at cruise speed, and an exit before impending crash.
   - Suggests: once Finding 1 is addressed (a sane ceiling on the reference), re-measure whether
     the governor's one-frame lag is still visible at all; if it is not needed as a safety
     mechanism once the reference itself is sane, that is useful information for whoever tunes it
     next, not a reason to touch it now.

3. **`pedal_binding` fired outside the regime it was designed for, as a symptom, not a defect in
   itself.** Lens: purpose.
   - Noted for the record so a future card does not misread a cruise-speed `pedal_binding` event as
     evidence against the low-speed-yaw amendment; see the interaction table above. No action
     needed on `pedal_binding` itself.

### Questions for the user

- None — this check's own finding is a mechanism question for Architect (what physical figure
  bounds `a_required`/the uncapped terrain demand), not a why/expectation question. The debugger's
  in-flight fix for the U21 mislabeling is independent of this and should land either way; Finding
  1 stands whether or not that fix is in yet, since it is about the magnitude once a demand is
  genuinely triggered, not about what triggers it.

## Goal check — 2026-11-29 — mode 1 hover commands

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. "Hover",
"9K113", "pedal" and "collective" below are simulated Mi-24P systems in a game. Nothing here
touches real hardware.

**Verdict:** CONCERNS

Checked at `8e8e87e0` (`feature/bl16-lift-vector-law`). Inputs: the user's spec and answers,
verbatim (`plans/flight-control/explore-notes.md`, "Mode-1 hover", 2026-11-19), and the taking-in
(`body-layer/ROADMAP/BL-16.md`, "Mode 1 hover commands — taken in 2026-11-29"); `plan.md` "LV-3
amendment" (incl. U12–U17 and the 2026-11-28 corrections) and "Low-speed yaw authority amendment";
`explore-notes.md` "LV-3 explore", "Low-speed yaw authority explore", "What is actually needed",
"Ground avoidance is ground avoidance" and "Pedal capped: speed first, then climb"; this file's
low-speed yaw goal check and both 2026-11-29 whole-plan checks; `docs/acceptance/2026-11-29-sortie-
feedback.md`; `2026-11-28-sortie-feedback.md` (hover uses almost all the right pedal);
`2026-11-14-9k113-hands-off-calibration-sortie.md` (the user's own hovers for a 9K113 shot);
`plans/flight-control/plan.md` vocabulary table (mode 2's hover words). Code read only to confirm
what exists: `body-layer/config/rules/flight.lua` (the shared hover rules and their readbacks),
`rules/actions.py` (`_axes_hvrt_unready`: every hover word answers "unable, not ready" in mode 1
today), `crew_console.py` (`_ai_pilot_hvrt_ready`, `hvrt_hold`).

### Why

The player sits in the front seat with the 9K113 sight, or with eyes out of the window, and lets
Petrovich fly. A hover is where that pays off most. Petrovich holds the Hind **still over a spot
the player chose**, and moves it in **small, deliberate steps on the player's word**: unmask, shoot
and guide, mask, slide along the cover, turn the nose to the target. The player never takes the
flight controls to do it.

Why again: a hover position is chosen for what it gives, which is cover, a sightline, or a steady
platform for the missile's whole flight. Drift, or any move the player did not ask for, gives that
away. It can expose him over the crest, take the sight off the target, or put the tail into the
trees. LV-3 can stop and turn at hover, but it cannot stay or reposition, which is the user's *"LV-3
is not very usefull without them."* The user's own hovers for a 9K113 shot were flown at
**500–580 m AGL** (2026-11-14 sortie, ranges 1 and 3 km). A low hover behind a ridge is the other
use (the M3 card's row 9). Both are in scope. Landing is not: no word in the spec asks for it, and
transport is out of scope.

### Player expectations

- **E1 — "Speed 0" stops him over the ground.** The forward and sideways ground speed comes to
  zero, gently, at the height and heading he had. This is built in LV-3. What happens to the
  *spot* once he has stopped is Q3.
- **E2 — Hover words work below 25 km/h and only there.** Below 25 km/h ground speed, "move
  left/right/forward/back/up/down" and "hold" are accepted from any height and heading. Above it,
  he says why in one line and does nothing else. He does not slow down on his own to make the
  command possible (mode 2's settled rule: *"a bare direction word never brings the aircraft to a
  hover on its own"*).
- **E3 — Translate.** "Move left" makes the Hind slide left of the nose at **10 km/h over the
  ground**, in wind or not. Heading and height are held while it slides. The nose does not swing,
  and bank is used only to move sideways or to stand against the wind, never to turn (the
  2026-11-28 correction). It keeps going until "hold" or another command. Readback "Left." (and
  "Right.", "Forward.", "Back."), the same as mode 2.
- **E4 — Move up / move down.** A steady **2 m/s** climb or descent, with spot and heading held,
  until "hold". It is not a 2 m step. Readback "Up." / "Down.".
- **E5 — Hold.** "Holding." He comes to rest gently and stays over that spot, on that heading, at
  that height. Seen from the cockpit, the ground under him does not creep, and a gust is worked
  back out slowly, without rocking. "Hold" always acts while anything is moving: a stop is never
  "unable" (mode 2's review fix, `crew_console.hvrt_hold`). It also stops a continuous hover turn.
- **E6 — Heading at hover is a pedal turn.** "Turn left 45" / "heading 090" at hover yaws the nose
  on the pedals, with no bank. It is calm and takes ≤ 10 s per 45° (LV-3). Spot and height hold
  through the turn.
- **E7 — Never into the pedal stop.** No hover command adds collective that the right pedal cannot
  hold (*"Commanding a climb would add collective when right pedal is already capped leading into
  uncontrollable left yaw"*). If "move up" cannot be flown at 2 m/s, the player sees it climb
  slower. If it cannot climb at all, he hears one short line and the Hind stays where it is.
- **E8 — Never into the ground, and never stopped silently.** A "move down" or a translate that
  reaches a lower limit stops on its own and says why. A commanded "move down" is not quietly
  cancelled at a height the player did not choose.
- **E9 — The slower, the gentler.** Each start and stop takes seconds, with no jerk in pitch, bank,
  collective or pedal (*"The slower the flight, the more gentle inputs need to be"*; LV-3 section
  G). Descent stays within the VRS limit (≤ 4 m/s below 50 km/h). 2 m/s is inside it, also during
  a translate.
- **E10 — The forward-flight commands still work from a hover.** "Speed 60" leaves the hover and
  ends any translate. "Altitude 300" and "climb 50" are flown as today. The 25–50 km/h band is
  ordinary slow flight, with its limits.
- **E11 — Same at any hover height in the envelope.** The commands work low behind a ridge and at
  500–600 m AGL for a 9K113 shot. Out of ground effect a hover needs more power and more right
  pedal, so E7 bites sooner there.
- **E12 — Same words as mode 2, different meaning where the user said so.** The words and
  readbacks are those of the shared `flight.lua`. In mode 1, up/down are continuous until "hold".
  Mode 2 keeps ED's 2 m step (main-loop note, 2026-11-19).
- **E13 — Otherwise quiet.** The only unprompted lines are the auto-stop and unable lines of E7/E8
  and the existing "Unable to maintain hover." at hover. There is no line at cruise (user,
  2026-11-29: *"3 - nothing"*).

### Open assumptions

- **What "move up" does when the right pedal is near its stop.** It serves the why to climb only
  as fast as the pedal margin allows, down to not climbing at all, and to say so. Spot and heading
  stay. It would not serve the why to apply *"speed first, then climb"* literally, through the
  existing speed-up to 60 km/h (low-speed yaw section C), because that takes him out of the hover
  the player asked him to climb in. **Finding 1, Q1.**
- **Where "move down" stops.** It serves the why for "move down" to count as an explicit command
  to go lower, the same way M3's Q2 treats "hold altitude" below 50 m (*"count as explicitly
  commanding that height"*), and to stop at a minimum hover height with a line. It would not serve
  the why for the one 50 m floor (`F_eff`) to stop it silently, or for there to be no lower stop.
  **Finding 2, Q2.**
- **What "speed 0" leaves behind once stopped.** It serves the why to pin the spot where he came
  to rest, as if "hold" had been said. The alternative is ground-velocity hold only, with LV-3's
  slow drift. The user accepted drift *"for this stage"* (LV-3 Q4), before hover commands existed.
  Q3.
- **Which spot "hold" holds.** It serves the why to hold where he comes to rest after a gentle
  stop. From 10 km/h that is a few metres beyond where "hold" was said. It would not serve the why
  to brake hard to the exact point, or to stop and then back up to it, which a pilot sees as a
  bob. Q4.
- **How big a spot error is acceptable, and in wind.** It serves the why to use a tolerance the
  pilot can judge out of the window. A first cut is about half a rotor diameter (~8 m) in calm
  air, worked back slowly, with heading held and bank into the wind as LV-3's drift hold already
  does. It would not serve the why to hold tightly with brisk corrections, which E9 rules out. Q4.
- **How translates combine.** It serves the why for horizontal translates to replace one another
  (one direction at a time, as mode 2's `set_hvrt_direction` does) and for a vertical move to run
  alongside one. The direction should be relative to the nose, and "hold" should stop all of it. A
  speed command ends a translate, because it is the same channel. A heading or altitude command
  could also end it, as mode 2's "a new goal ends the translate" does, or run alongside it. Q5.
- **What ends a translate or a move besides "hold".** It serves the why for these to end one:
  another command on the same channel, the lower stop (E8), the pedal stop (E7), a park or unpark
  (Q6), and "I have controls". A seat swap does not end it, because control persists across a seat
  swap in BL-16. Crossing 25 km/h does not end it either: availability is checked only when the
  command is given, so a running translate never becomes uncancellable (mode 2's review fix).
- **Is "speed 0" in progress hover?** If the player says "move left" while still slowing through
  30 km/h after "speed 0", the obvious filling refuses it. That is safe, and mode 2 does the same,
  so the recommendation is to refuse with "Unable, not in hover.", not "Unable, not ready." (the
  project's "say again" vs "unable" convention: "unable <because>" is best). Q7.
- **Altitude reference during a translate.** While he is stationary, AGL and barometric are the
  same. Sliding over a slope at 10 km/h, they differ slowly. It serves the why to keep whichever
  reference the mode-1 altitude goal already uses. No new choice is needed, and nothing at 10 km/h
  turns on it.
- **Look-ahead direction.** M3's terrain grid looks ahead of the **nose**. A sideways or backward
  translate moves where the grid does not look. At 2.8 m/s the height hold over the ground beneath
  him covers ordinary slopes. Trees and buildings are not in his terrain at all (Q2). This is
  recorded so the plan states it, not a concern at 10 km/h.

### Findings

1. **"Move up" in a hover runs straight into the user's newest rule, and the obvious reading of
   that rule takes him out of the hover.** Lens: purpose / the non-obvious case.
   - Assumption: "move up" adds collective for 2 m/s, and the pedal-capped rule (*"there can be no
     significant climb before sufficient (50-60 km/h) forward speed is achieved"*) is applied
     verbatim by reusing the low-speed yaw speed-up (section C, to 60 km/h).
   - In the sim: a DCS Mi-24 hover uses almost all the right pedal (2026-11-28: the player at
     hover *"sat at that cap for seconds at a time"*; stops-off cap −0.678 against a hover trim of
     about −0.56). A climb from the hover needs more collective, so more torque and more right
     pedal. It is the hover command most likely to reach the stop, and unmasking is the reason
     the hover exists.
   - The pilot would see: "move up" behind a ridge, and the Hind noses over and accelerates toward
     the ridge to 60 km/h before it climbs. The position and the sightline are lost, and he is
     closing on rising ground he is not yet allowed to climb away from. The other failure is a
     climb at 2 m/s regardless, which is the left yaw the rule exists to prevent.
   - Grounded in: the user's verbatim pedal-capped rule and its *why*; the 2026-11-28 hover-pedal
     observation; the spec's "move up … until hold".
   - Suggests: for a commanded vertical move, controllability gives way by **rate**, not by
     **place**. He climbs as fast as the pedal margin allows, and says so if that is zero. Filled
     the obvious way, **E3/E5 (spot held) and E7** break. Q1.

2. **"Move down" has no stated end, and the one floor would end it silently at 50 m.** Lens: world
   truth / the envelope.
   - Assumption: "move down until hold" meets M3's single 50 m floor (`F_eff`), and
     `floor_binding`, which is protective and uncapped, arrests it there.
   - In the sim: masking behind a ridge is a low hover. The user's own cards fly ~15 m (LV-3 row 6)
     and a hover 300 m behind a ridge (M3 row 9), and M3 Q2/Q3 already let an explicit low height
     stand below 50 m. Petrovich's terrain is the ground only. Trees, which DCS forests have, and
     buildings are invisible to his height hold. The take refuses at or below 10 m AGL.
   - The pilot would see: either "move down" stops at 50 m with nothing said and the Hind
     unmasked, or, with the floor lifted and no other stop, a 2 m/s descent that goes on until the
     player remembers "hold". Neither is a front-seater's behaviour.
   - Grounded in: M3 Q2/Q3 verbatim answers, the LV-3 and M3 card rows, and
     `HELI_SURFACE_AGL_MAX_M` (10 m).
   - Suggests: a named lower stop for a commanded descent in hover, with a line when it is reached.
     Its value is the user's (Q2). Left to the obvious filling, **E8** breaks.

3. **Pedal binding at a held hover: the existing escape order meets the commonest new state.**
   Lens: the non-obvious case.
   - Vignette: holding at 30 m behind a ridge 300 m ahead, nose toward it, wind from the left. In
     DCS physics as this check understands it, wind from the left yaws the nose left and needs more
     right pedal. That is a question, not a fact. The pedal binds. The built order eases collective
     first. At the floor it speeds up forward to 60 km/h, and climb is suppressed until then (the
     user's rule). That is forward, toward the ridge, at 30 m.
   - This is not new behaviour. The user chose it (low-speed yaw Q2, *"2 - yes"*), and the first
     2026-11-29 whole-plan check's Finding 2 already notes that the speed-up and the terrain demand
     can act together. What is new is that hover commands make a low, held hover near terrain the
     **normal** state, not a rare one. It contradicts no expectation recorded here, so it is a
     question (Q8), not a concern.

4. **The same words change meaning with the mode, and park/unpark changes the mode silently.**
   Lens: crew sense.
   - Park and unpark switch mode 1 ↔ mode 2 without handing back the controls (Decision 24, U5).
     A "move up" spoken just before a park climbs continuously, and the same words just after it
     climb 2 m. Each mode's one-shot fields are a separate namespace, so the obvious filling drops
     a running move on a mode change. That is safe, but it is silent. Q6.

Vignette walked for E3/E5/E7: at 500 m AGL, 3 km from a BMD-1 (the user's 2026-11-14 geometry),
the player says "speed 0", "hold", then "move left" to clear a tree line from the sight, then
"hold". Out of ground effect the pedal margin is smallest. A left translate needs a little left
bank and almost no extra collective, so it fits. A "move up" from here is the case Finding 1
governs.

### Questions for the user

1. **"Move up" with little right pedal left.** Climb slower, down to not at all, and say *"Unable,
   no right pedal."*, staying on the spot? Or gain forward speed first, as for a capped pedal
   elsewhere? *Rec: climb slower or not at all, and never leave the spot for a commanded climb.*
2. **How low may "move down" go?** Treat it as an explicit command below the 50 m floor and stop at
   a set minimum hover height with a line (e.g. *"Holding, fifteen metres."*)? What first cut,
   given he cannot see trees? *Rec: yes, configurable, first cut ~15 m.*
3. **After "speed 0" has stopped him, does he hold that spot** as if "hold" were said, or keep
   LV-3's slow drift until you say "hold"? *Rec: hold the spot.*
4. **"Hold": which spot, and how close?** Where he comes to rest after a gentle stop, kept within
   about half a rotor diameter (~8 m) in calm air and worked back slowly? *Rec: yes.*
5. **Combining moves.** A new direction replaces the old, and up/down runs alongside a slide.
   "Speed …" ends a translate. Should "heading …" and "altitude …" end it too, as in mode 2, or run
   alongside? *Rec: heading and altitude run alongside; "hold" stops everything.*
6. **Park or unpark during a move.** End the move and hold the hover, saying *"Holding."*? *Rec:
   yes.*
7. **Hover words above 25 km/h**, including while still slowing after "speed 0": answer *"Unable,
   not in hover."* and do nothing? *Rec: yes, as mode 2.*
8. **Held low hover, pedal at its stop, no height to give.** Today he speeds up forward to 60 km/h
   before he may climb. Behind a ridge with the nose toward it, is that still right, or should
   something else give first (for example, the nose yielding left into the wind)? *No rec: your
   call, and it depends on DCS behaviour this check cannot confirm.*

### Answers — 2026-12-16

Video game add-on context: the simulated Mi-24P in DCS World; nothing here touches real hardware.

Questions 1, 3, 7 and 8 were already answered before today: Q1 by the user on 2026-11-29 (in
`body-layer/ROADMAP/BL-B144.md`) and Q3 and Q8 in the one-law plan's Stage 7
(`plans/flight-law-one-law/plan.md` 1.25 (5), D14-7, D14-8). The remaining four (2, 4, 5, 6) were
asked again on 2026-12-16 in this shorter form:

1. *How low can "move down" go? Stop at a lower limit you can set, first cut ~15 m, saying
   "Holding, fifteen metres."?*
2. *Which spot does "hold" keep: where he comes to rest after a gentle stop, within ~8 m in calm
   air, error worked back slowly?*
3. *Combining: should "heading …" / "altitude …" end a slide, or run alongside it?* (Recommendation:
   alongside.)
4. *Park/unpark during a move: end the move, hold the hover, say "Holding."?*

The user, verbatim:

> *"1 - if move moving down, stop at 15 m automatically. Allow further move down if player
> commands. The automatic stop is then a safeguard against unintentional descend into terrain.
> 2 - as recommended
> 3 - as suggested
> 4 - as suggested"*

| Q | Answer |
|---|---|
| 1 "move up", little right pedal | (2026-11-29) climb slower, down to not at all; never leave the spot for a commanded climb. Since Stage 7: if the height or nose still cannot be held, speed up straight ahead to 60 km/h (D14-8) |
| 2 lower stop for "move down" | **A "move down" stops by itself at 15 m AGL** (configurable first cut). The stop guards against an *unintended* descent into terrain. A further "move down" said at or below the stop goes on down: the player has then asked for it explicitly. The line at the stop is a design detail for Architect, e.g. *"Holding, fifteen metres."* |
| 3 "speed 0" pins the spot? | no: zero ground speed, slow drift accepted (*"Ground speed 0 or whatever user set goals require"*, Stage 7) |
| 4 which spot "hold" keeps | as recommended: where he comes to rest after a gentle stop (a few metres past the word from 10 km/h), held within about half a rotor diameter (~8 m) in calm air, the error worked back slowly with no rocking; no braking to the exact point, no backing up to it |
| 5 combining moves | as suggested: a new direction replaces the old one; up/down runs alongside a slide; "speed …" ends a slide; **"heading …" and "altitude …" run alongside a slide**; "hold" stops everything |
| 6 park/unpark during a move | as suggested: the move ends, he holds the hover and says *"Holding."* |
| 7 hover words above 25 km/h | refuse and do nothing. Wording proposed 2026-12-16 as *"Unable, not in hover."* (today *"Unable, not ready."*); the user did not object |
| 8 held low hover, pedal on stop, no height | (Stage 7) speed up straight ahead to 60 km/h, no special case (D14-8) |

**Left for Architect to state, not asked:** what stops the explicit second "move down" (the
player's "hold", ground contact, or both, and what the existing sink bound near the ground does
with it); whether the 15 m stop is re-armed by a "move up" or "hold" above it.

## Plan check — 2026-11-29 — fix batch amendment (U21 revised, sane bounds, controllability first)

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. "Terrain",
"floor", "collective", "pedal" and "SAU" below are simulated Mi-24P systems in a game; nothing here
touches real hardware.

**Verdict: CONCERNS**

Checked `plan.md`'s new section "## U21 revised, sane-values bound, controllability-first
(2026-11-29)" (`478ffab9`, `debug-2026-11-29.md` for the full root-cause account) against: the last
five sections of `explore-notes.md` ("Floor fix and the acceleration caps", *"What is actually
needed"*, "Ground avoidance is ground avoidance — U21 revised", "Pedal capped: speed first, then
climb"), `docs/acceptance/2026-11-29-sortie-feedback.md`, `body-layer/ROADMAP/BL-B144.md`
"Answered early", root `CLAUDE.md` "Sane values, always", and this file's two 2026-11-29 whole-plan
checks (CONCERNS then MISALIGNED) whose findings this amendment is meant to close. This check
reads ideas and plan text only; a reviewer is checking the code in parallel.

| item | closes | status |
|---|---|---|
| U21 revised (`c = F_eff` only for ground avoidance; AGL-goal terrain-following folded into routine `a_ref_h`) | whole-plan check (both), Finding 1 — the calibration case | met — matches `explore-notes.md` "Ground avoidance is ground avoidance" answer "a" exactly; the stale M3 Risks line is fixed in place |
| Sane bounds (`protective_accel_cap_mps2` 5.0, `protective_w_cap_mps` 12.0) on `floor_binding`/`terrain_binding` | second whole-plan check, Finding 1 (no ceiling on the uncapped reference) | met, with a caveat — Finding A below |
| Governor one-frame-lag re-measurement (no reversal once the reference is sane) | second whole-plan check, Finding 2 | met — re-measured, not reasoned about, in two toy-plant scenarios |
| Controllability-first, section C unconditional vs. `terrain_binding`/`floor_binding` | first whole-plan check, Finding 2 (unanalyzed co-occurrence) | met in principle, but the mechanism is broader than the closed finding — Finding B below |
| Graded climb scaling by `pedal_margin_frac` (`[[BL-B144]]`) | BL-B144's own "Answered early" quote | met — matches the quote almost verbatim, correctly generalised past the hover-only case it was said about |
| Cruise speech gate (`PEDAL_BINDING_SPEECH_MAX_KMH` 80) | sortie-feedback Q3 ("nothing" at cruise) | met |
| SAU `blind_write` on the four channel-off presses | sortie-feedback Q4 ("every take sends SAU off for every channel") | met |
| 40° break bank | sortie-feedback, *"40 degree bank in break turn is better than 30"* | met |
| `format_trace_line` label fix | sortie-feedback's own log-analysis section (testing aid, not a player expectation) | met |

### Findings

1. **Finding A — the new sane bounds reuse the exact number the whole-plan check's own suggestion
   said not to reinstate.** Lens: grounded in / the envelope.
   - **Assumption:** the second whole-plan check's Finding 1 asked for "a named, physically-
     justified ceiling… derived from a real capability figure, **not reinstating an arbitrary 5.0**"
     — explicitly naming the removed `floor_binding_accel_cap_mps2` (5.0) as the thing not to bring
     back unchanged.
   - **In the sim:** `protective_accel_cap_mps2` is set to exactly 5.0, sourced as "reuses the
     measured value of the superseded (never-shipped) `floor_binding_accel_cap_mps2`," justified by
     closing two established-sink toy-plant cases to <0.5 m residual — an empirical fit, not a
     derivation from the Mi-24P's actual collective-to-acceleration authority. `protective_w_cap_mps`
     (12.0) is sourced the same way, from an adjacent existing constant rather than a capability
     figure.
   - **The pilot would see:** nothing different from before this specific finding was raised — the
     cockpit outcome (a bounded, sane-looking demand) is the same whichever way the number was
     justified, which is why this is not a contradiction.
   - **Grounded in:** root `CLAUDE.md` "Sane values, always" does permit a bound sourced from "a
     measurement, the plan, or a stated first cut," and the plan text names its source honestly —
     "First cut only… unverified, same posture as every other first-cut constant in this plan…
     the card is where this gets checked against real collective authority" was already true of
     the original constant and remains true here. So this is not a rule violation, but it is a
     narrower fix than the whole-plan check asked for, undisclosed as such.
   - **Suggests:** no action required before the next flight card — the number is traced and
     labelled a first cut — but the card should explicitly watch whether 5.0 m/s² and 12.0 m/s are
     still "sane" once flown against a genuine (not mislabeled) terrain/floor event, since that
     check has not yet happened for either number under this specific revision.

2. **Finding B — the speed-up trigger (`pedal_capped_low_speed`) was widened past "no height to
   spare," and the plan does not say the user approved that specific widening.** Lens: the pilot
   would see / whose job.
   - **Assumption:** the plan's own text says the fix "generalised past section C's own
     height-margin-only condition" to fire on `pedal_near_ceiling and ias_kmh <
     pedal_recovery_speed_kmh` alone — dropping the "no height to spare" (`h_m ≤ F_eff + margin`)
     half of the old trigger entirely (confirmed in `debug-2026-11-29.md`: *"generalised to fire
     whenever `pedal_near_ceiling and ias_kmh < pedal_recovery_speed_kmh`… not only on the old
     height-margin trigger"*).
   - **In the sim:** the low-speed-yaw goal check's own **E7** reads "No height to spare: speed
     up… If easing the collective would take him through the floor, he lowers the nose and gains
     speed." With the trigger widened, Petrovich now gives up station-keeping and accelerates
     forward whenever the pedal is near its ceiling and he is below ~60 km/h, **even with plenty of
     height to spare** — a hover task with ample altitude but a right pedal near the stop (e.g. a
     right hover turn commanded in still-hot conditions) now also triggers a forward speed-up.
   - **The pilot would see:** "speed 0", hold a spot, turn right — and instead of Petrovich merely
     easing the turn (E8's own words: "runs slower, or is finished with collective easing"), he
     unexpectedly starts flying forward, even though there was no reason tied to height or terrain.
     That is a materially different flown behaviour from what E7/E8 described and from what the
     user has been shown.
   - **Grounded in:** the user's own quote this change is traced to — *"in state where pedal is
     capped and therefore acceleration is needed, there can be no significant climb before
     sufficient (50-60 km/h) forward speed is achieved"* — is about **suppressing a climb**, not
     about mandating a forward speed-up independent of height. `debug-2026-11-29.md`'s own wording
     ("generalised… not only on the old height-margin trigger") is the debugger's inference, not a
     verbatim instruction, and the plan's "Decisions Requiring User Input: None" line attributes
     the whole section to direct user direction without separating this specific widening out.
   - **Suggests:** confirm with the user whether the speed-up itself (not just the climb
     suppression) should fire whenever pedal is near ceiling and slow, or only when height is also
     short — Q1 below.

3. **Stale plan text: the existing "Floor protection — needed means needed" section (2026-11-28)
   still says there is no cap, and the amendment does not mark it superseded.** Lens: consistency /
   crew sense.
   - **Assumption:** every other revision in this plan that changes an earlier section's meaning
     adds an inline "**Superseded 2026-11-2x**" note at the spot it overrides (confirmed at
     `plan.md` L2125, L2181, L3573, L4217 for other changes) — the new 2026-11-29 section does this
     for the M3 Risks line (U21) but not for the "Floor protection — needed means needed" section's
     own code and diagram.
   - **In the sim:** nothing — this is plan text, not flown behaviour. But the section at
     `plan.md` L2356 still reads `a_ref_final = a_required -- uncapped: no min() against any
     profile accel-cap constant`, L2479 still says *"No replacement constant is added; the formula
     (`a_required`) is the only 'value,' and it is computed, never configured,"* and the Mermaid
     diagram at L2456 still shows `a_ref_final = a_required (uncapped kinematic demand)` with no
     reference to `protective_accel_cap_mps2`/`protective_w_cap_mps` — all three now contradicted
     by today's section, which adds exactly the "replacement constant" this text says does not
     exist. The same diagram's `SPEEDUP["speed-up override (unchanged)"]` box is also stale against
     Finding B above (the trigger did change).
   - **The pilot would see:** nothing directly, but an Implementer or Reviewer reading the
     "Floor protection" section on its own (without reaching the new section 2200+ lines later)
     would build or check against "no cap at all," the exact shape this amendment exists to close.
   - **Grounded in:** `plan.md` L2260–2484 (unedited by this commit) vs. the new section's own
     `protective_accel_cap_mps2`/`protective_w_cap_mps` and `pedal_capped_low_speed` text.
   - **Suggests:** add the same "Superseded 2026-11-29" inline note at L2356, L2456 (diagram) and
     L2479, mirroring the pattern already used elsewhere in this plan.

### Whole-plan check findings — closed?

- First whole-plan check (CONCERNS, before the debugger's fix) Finding 1 (calibration case):
  **closed** by U21 revised.
- First whole-plan check Finding 2 (section C unanalyzed co-occurrence): **closed in principle**,
  but see Finding B — the chosen closure is broader than the finding asked about.
- Second whole-plan check (MISALIGNED) Finding 1 (no magnitude ceiling): **closed**, with the
  sourcing caveat in Finding A.
- Second whole-plan check Finding 2 (governor one-frame lag now safety-critical): **closed** —
  re-measured directly, not reasoned about.
- Second whole-plan check Finding 3 (`pedal_binding` firing outside its regime): no action
  required by that check itself; the cruise speech gate (item 6 above) additionally silences the
  symptom, and the root cause (U21/sane-bounds) should prevent the collective flip that produced it
  at cruise in the first place.
- The debug pass's own open item (a yaw-coupled regression test, named in "Decisions Requiring
  User Input" as a question, not decided) carries **no `[[ID]]`/stage** — per this role's own rule,
  that makes it a dropped deferral, not a tracked one, the same shape flagged in this file's
  2026-11-28 low-speed-yaw plan check (Finding 2). Minted now would cost one line.

### Questions for the user

1. **Does the speed-up itself need height to be short, or just the pedal?** Finding B: section C's
   speed-up now fires on pedal-near-ceiling-and-slow alone, even with plenty of height — e.g. a
   right hover turn, ample altitude, pedal near its stop, now ends in a forward speed-up rather
   than just a slower turn. Is that the behaviour you want, or should the speed-up stay tied to "no
   height to spare" while the climb-suppression (graded by `pedal_margin_frac`) applies more
   broadly on its own?

## Plan check — 2026-11-29 — fix round edits

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. "Terrain",
"floor", "collective", "pedal" and "SAU" below are simulated Mi-24P systems in a game; nothing here
touches real hardware.

**Verdict: ALIGNED**

Checked `git diff 6262bf5c bd4e00e9 -- plans/flight-lift-vector/plan.md` (the fix-round edits)
against the user's verbatim words in `explore-notes.md` ("Follow-up, the speed-up trigger") and
`docs/acceptance/2026-11-29-sortie-feedback.md`, against `review-2026-11-29.md`'s Required Fixes,
and against this file's own prior section's Findings 2/B and 3.

| edit | traced to | status |
|---|---|---|
| speed-up trigger restored to height-margin-only (`pedal_near_ceiling and a_ref_h > 0.0 and measured.h_m <= f_eff + pedal_no_height_margin_m`) | `explore-notes.md` "Follow-up, the speed-up trigger", user verbatim `"a"` | met — wording matches the quote exactly, including "ease collective first... speed up only when there is no height to spare" |
| hover callout gated at 25 km/h, compared against ground speed not IAS | sortie-feedback "Silent above 80 km/h -> make it silent above 25 km/h"; `review-2026-11-29.md` Required Fixes (value + IAS/ground-speed gap) | met — both the value and the metric switch trace to the review's required fix, not an undisclosed addition |
| SAU hand-back H/K/T `blind_write = true` | sortie-feedback "SAU at hand-back... Recommended yes. User, verbatim: 'yes'" | met |
| supersession marks on the three stale 2026-11-28 "needed means needed" passages (code comment L2356, diagram L2456, tuning-constants line L2479) | this file's own prior Finding 3 ("add the same 'Superseded 2026-11-29' inline note at L2356, L2456... and L2479") | met — all three marked, each naming what changed and why; diagram's `PB`/`SPEEDUP` edge note confirms that one edge needed no further fix since it now matches the restored trigger |
| `[[BL-B145]]` for the yaw-coupled test | this file's own "Whole-plan check findings — closed?" note (dropped, untracked deferral) | met — `body-layer/ROADMAP/BL-B145.md` exists, names its origin as this plan check and the review's "Open question 2", and the plan's "Decisions Requiring User Input" section now points to it by ID |

Previous section's Finding 2/B (undisclosed widening of the speed-up trigger) and Finding 3 (stale
"no cap" text) are both **closed**: the trigger text at L4653–4669 and every other mention of the
trigger condition in the plan (diagram L2408/4145, tuning table L4258/4353/4382/4416/4455) now
agree on the height-margin-only form, and no surviving paragraph still asserts "no replacement
constant" or "uncapped" without its supersession note. The Tests list and card rows (L4715–4720)
add a test isolating the restored height-margin trigger from `floor_binding`/`terrain_binding`,
closing the same gap the widening would have left untested.

### Findings

None — this round's edits each trace to a verbatim user answer or the review's stated required
fix, and no earlier finding from this plan's alignment history is reopened by them.

### Questions for the user

None beyond the one still open from the prior section (Q1, speed-up height-vs-pedal — already
closed by this round's "a" answer, so it can be considered resolved; restated here only to note
that no new question was raised by the fix round itself).

## Plan check — 2026-11-30 — sortie 3 fixes

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. "Floor",
"collective", "pedal", "terrain" and "SAU" below are simulated Mi-24P systems in a game; nothing
here touches real hardware.

**Verdict: CONCERNS**

Checked the "Sortie 3 fixes (2026-11-29)" and "BL-B146 — right-break wobble, and BL-B145 closed
(2026-11-30)" sections against `explore-notes.md`'s "Pedal limit applies to climbs only; VRS by
speed; SAU press-and-release" (verbatim user answers 1–4) and `body-layer/ROADMAP/BL-B146.md`
(scope: oscillation only, bank overshoot accepted).

| expectation | stage | status |
|---|---|---|
| E1 pedal-margin limit applies to climbs only, full authority for hold/sink-arrest/floor/terrain | Item 1 (`state.climb_commanded`, `a_ref_is_plain_shaper`) | met — code at `flight_control.lua` L1696–1707 excludes `floor_binding`/`terrain_binding`/`terrain_routine_binding`/`pedal_binding` and gates on `climb_commanded` |
| E2 climb limit bites only near the stop, not linearly from zero | Item 1 (`climb_pedal_scale`, `pedal_climb_margin_band_frac = 0.1`) | met |
| E3 speed-up for translational lift even with height to spare, if pedal truly pinned and altitude cannot be held | Item 2 (`pedal_truly_pinned_margin_frac = 0.02`, `sink_now > 0`, `collective_was_capped`) | met — correctly disclosed as additive to, not a re-widening of, the height-margin trigger the user restored same day in "Fix round 2026-11-29" (verified: the two triggers have independent, non-overlapping conditions) |
| E4 VRS: 4 m/s to 25 km/h, 2 m/s 0–25 km/h, gradual transition, keyed on IAS | Item 3 (`vrs_tight_ias_kmh`/`vrs_tight_max_descent_mps`, linear taper) | met — code at L1748–1756 matches; outer `vrs_ias_threshold_kmh` (50) and `vrs_max_descent_mps` (4.0) correctly left unchanged, so the plan's other VRS mentions (L3618, 3715, 3806, 3853, 3926) are not contradicted, only given a new inner tier |
| E5 SAU: press, hold 0.5 s, release, once, no repeats | Item 4 (sequence-file press/wait/release rows, retry mechanism removed) | met |

### Findings

1. **Section H's original anti-windup description is now stale, uncorrected** — lens: in the sim /
   grounded in. Line 452–455 ("H. Anti-windup... `φ_i`/`θ_i` also hold while **the** attitude
   error exceeds a profile bound") describes exactly the gate the BL-B146 fix (2026-11-30, this
   same commit) found to be a single shared condition across both axes and replaced with
   `phi_not_following`/`theta_not_following`. Every other superseded passage in this plan carries
   an inline `> **Superseded <date>**` note (the U21/pedal-margin chain is the model: four such
   notes in this same commit's diff). Section H has none. A reader who opens the plan at line 452
   and stops there — which is exactly how a reader finds "the" design statement for this gate —
   still reads the pre-fix (ambiguous-reads-as-shared) description, with no pointer to the
   per-axis fix or to `BL-B146.md`. Cheap fix: one inline note at L455, same pattern as the others.
2. **The right/left pitch-wobble asymmetry is carried as `#needs-flight`, not re-opened here** —
   this is correctly scoped: the BL-B146 entry and the plan both say the gate fix is symmetric and
   cannot explain the asymmetry, and both name a re-flown break as the real check. Not a finding,
   noted only so the next plan check does not re-litigate it.

Interaction check (per amendment, against earlier decisions/mechanisms this one touches):

| amendment piece | earlier decision/mechanism touched | meaning changed? |
|---|---|---|
| Item 1 `climb_commanded` scoping | the 2026-11-29 "BL-B144" graded-scaling text (L4671–4694) | no — already carries its own `Superseded 2026-11-29` note pointing here |
| Item 2 "any height" trigger | the same-day "Fix round 2026-11-29 (a)" height-margin restoration (L4656–4669) | no — additive, disjoint trigger conditions, and explicitly answered by the user as a distinct question (explore-notes Q1) rather than silently reopening the restored one |
| Item 3 VRS two-tier | Decision 31 (below 50 km/h, 4 m/s) | no — outer threshold/value literally unchanged, inner tier added |
| BL-B146 per-axis gate split | Section H (L452–455) / Decision 30 | **yes, uncorrected** — see Finding 1 |

### Questions for the user

None — items 1–5 and the BL-B146/BL-B145 work are all the user's own direction, verbatim, and
trace cleanly. Finding 1 is a documentation gap, not a decision.

## Plan check — 2026-11-30 — Fly it like the pilot

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. "Collective",
"pedal", "stick", "break", "torque" and "sink" below are simulated Mi-24P systems in a game;
nothing here touches real hardware.

**Verdict: CONCERNS**

No goal check is on file for this amendment (the plan says so itself). Reconstructed from the
plan's own "Goal" paragraph (four items), `explore-notes.md`'s "Fly it like the pilot" and
"Break-turn answers and combat speed" sections, `docs/acceptance/2026-11-30-sortie-feedback.md`
sorties 6–10, and `aircraft-layer/research/2026-11-30-pilot-reference-technique.md` — labelled
**PE1–PE9** below. Checked against the two goal checks the plan names as still governing (BE1–BE10,
LV-2 rework; E1–E12, low-speed yaw), since this amendment changes their mechanism, not their intent.
Checked `flight_control.lua` at this tip (`e1bb5a11`) to confirm the amendment's own claims about
what it is replacing — the overshoot fix (`236a31a7`) and the U31/sane-values chain (U21
revised/floor protection/sortie-3 fixes) are already on the branch.

| expectation | stage | status |
|---|---|---|
| PE1 — break collective set and held, drop shrinks with height to spare | A | met |
| PE2 — collective movement always drags stick and pedal with it | B | met |
| PE3 — right pedal leads the falling speed, nose held | C | met |
| PE4 — climb/descent at speed is a kick then a settle, no "very very slow... oscillating" | D | met, as item D's own behaviour — **but see Finding 1**, which is about a side effect of U31, not item D itself |
| PE5 — every schedule/test/card spans 200–280 km/h, breaks ≥100 km/h only | A–G, Tuning constants, Tests, Card | met |
| PE6 — approaches and landings out of scope | not touched anywhere in this amendment | met |
| PE7 — no escape acceleration after a break | not built; item 2's "roll" is explicitly deferred to a trigger, not escape accel | met |
| PE8 — full right pedal reachable leaving the hover | F-addendum | met, with a named test (`TestHoverDepartureFullRightPedal`) |
| PE9 — hover guidelines (trim, turns, slowing, departure) as test/card expectations, no gain change | F | met |
| BE1/BE6/BE7 (LV-2 rework: collective down and held; floor reaction eases bank+collective together; low entry holds height) | A (`w_hold`, `s_h`, zeroed by `terrain_binding`/`floor_binding`/`pedal_binding`) | met — unchanged mechanism from the prior settled check, now height-scaled |
| BE8 (roll-out at the height reached) | unaffected; D.2 unchanged | met |
| E4/E6/E7/E8 (low-speed yaw: pedal leads collective; ease before stop; speed up; hover turn respects margin) | B (λ-blended FF), F-addendum (speed term slowing-only, full pedal reachable) | met, strengthened — F-addendum directly answers the hand-back/departure gap those checks left open |

### Findings

1. **U31's speed-scheduled `alt_accel_cap` is read not only by the routine climb/descent shaper but by `floor_binding`'s and `terrain_binding`'s own trigger formulas — so the amendment's own Risk line ("protective climbs are unchanged") is true for the *value* once triggered and false for *when the trigger fires*.** Lens: world truth (of the law) / the envelope.
   - **Assumption:** the plan's own Risks text, "U31 changes the routine terrain climb too (it reads the same cap), toward brisker; protective climbs are unchanged" (plan.md, Risks & Unknowns, this section) — read as "U31 only touches the routine path."
   - **In the sim:** `flight_control.lua` L1193 computes one local, `alt_accel_cap = profile.alt_accel_cap_mps2 * schedule_g` (U31 makes this schedule-and-speed-dependent, reaching `alt_accel_cap_fast_mps2` = 2.0 at ≥200 km/h). That same local feeds `stopping_margin_m = sink_now² / (2 × alt_accel_cap)` (L1588, `floor_binding`'s own trigger) and `a_ref_terrain_capped = clamp((w_floor − state.w_ref)/dt, −alt_accel_cap, alt_accel_cap)` compared against `a_ref_final` (L1646–1648, `terrain_binding`'s own trigger) — both "capped-vs-capped" comparisons, by design (the comment at L1629–1631 says so), that decide **whether** the uncapped, protective branch engages at all. Raising `alt_accel_cap` from 1.0 to 2.0 at speed halves `stopping_margin_m` for a given sink rate and raises the bar `a_ref_terrain_capped` must clear to trip `terrain_binding` — both push the genuinely protective trigger closer to the ground/terrain at exactly the 200–280 km/h band this amendment targets. The amendment's own `a_ref_final` clamp inside each branch (`protective_accel_cap_mps2` = 5.0) is untouched, which is what "protective climbs are unchanged" is true about; the trigger timing is a different thing sharing the same variable, and the plan's sentence does not distinguish them.
   - **The pilot would see:** at cruise speed, the ground/terrain floor engaging slightly later than it would have before this amendment — assuming the ordinary shaper can now brake at up to 2.0 m/s² when, near the ground at speed, the collective-rate guards (RPM-warning ease, blade-stall cap, engine-RPM schedule) may not actually deliver that. If they can't, the margin by which M3/"needed means needed" promised "never below the floor" (BE4) shrinks without anyone having re-measured it.
   - **Grounded in:** `flight_control.lua` L1193, L1588, L1646–1648 (read at this tip); plan.md's U31 Tuning-constants row and its Risks line, this section.
   - **Suggests:** either state explicitly that U31 also moves `floor_binding`/`terrain_binding`'s own trigger point at speed (and re-run the existing floor-never-crossed suite at `alt_accel_cap_fast_mps2` = 2.0, not only at 1.0), or decouple the trigger formulas from the routine-brisk cap (e.g. compare against the *ordinary* `alt_accel_cap_mps2` always, independent of the fast schedule) so a routine-comfort choice cannot move a safety trigger. This is exactly the shape the whole-plan check exists for — each piece (U31 alone; `floor_binding`/`terrain_binding`'s shared-variable trigger, settled weeks earlier) is sound on its own; together, a brisker routine schedule quietly narrows a protective margin nobody re-tested. No card block or test in this amendment exercises `floor_binding`/`terrain_binding`'s trigger near the ground at ≥200 km/h with the fast cap active — blocks A–C all fly with height to spare or at low AGL with no sustained high-speed descent toward the floor.

### Questions for the user

- None yet — Finding 1 is a correctness/completeness question for Architect (whether to re-test the
  trigger at the new cap or decouple it), not one only the user can answer. Worth naming on the
  card if the Architect's fix is not landed before the next flight: a sustained descent toward the
  floor at ≥200 km/h is the case to fly to see whether the later trigger point still holds the
  floor.

## Whole-plan check — 2026-11-30

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. "Collective",
"pedal", "floor", "terrain" and "break" below are simulated Mi-24P systems in a game; nothing here
touches real hardware.

Third whole-plan read (after the two 2026-11-29 checks above), prompted by this amendment being the
fourth since the last one (U21 revised/sane-values, sortie 3 fixes, BL-B146, Fly it like the
pilot). Read `plan.md` in full (5802 lines) at this tip (`e1bb5a11`); this check does not repeat
the two prior whole-plan checks' own findings (Finding 1/2 of the first 2026-11-29 check, already
closed by "U21 revised, sane-values bound, controllability-first" — confirmed landed and tested at
this tip) except where this amendment touches the same mechanism again.

**Decisions and mechanisms, in amendment order (continuing the list the first 2026-11-29 whole-plan
check started):** … → U21 revised/sane-values bound/controllability-first (`protective_accel_cap_mps2`
5.0, `protective_w_cap_mps` 12.0, ground-avoidance-only `c`, speed-first-then-climb order, graded
pedal-margin climb scaling) → Sortie 3 fixes (`climb_commanded` scoping, "cannot hold altitude"
speed-up, two-tier VRS, SAU press/wait/release) → BL-B146 (per-axis anti-windup gate) → **Fly it
like the pilot** (set-and-hold break collective with height-scaled drop, collective→stick/pedal
feed-forward, speed-pedal feed-forward + widened yaw-hold, vertical kick-then-settle feed-forward
with `alt_accel_cap_fast_mps2`/U31, hover guidelines as tests, F-addendum full-right-pedal-on-
departure).

### Interaction table

| amendment | earlier decision/mechanism it touches | meaning changed? | finding |
|---|---|---|---|
| U31 (`alt_accel_cap_fast_mps2`, routine) | `floor_binding`/`terrain_binding`'s own trigger formulas (`stopping_margin_m`, `a_ref_terrain_capped`), settled by "Floor protection — needed means needed" and the sane-values fix | **yes, undisclosed** — a routine-comfort schedule bump moves a protective trigger's own threshold at the same speeds the amendment targets | **1 (above, in the per-amendment check)** |
| Item 4's vertical feed-forward (`u_c_vff`) | the overshoot fix's `w_ref` braking ceiling (already on branch) and the rank-2 protective gates | no — both read `alt_accel_cap`/`a_ref_is_plain_shaper` consistently and the vff's own gate (`a_ref_is_plain_shaper and not is_break and not collective_was_capped and not collective_was_floored`) matches the ceiling fix's scoping exactly | none — correctly reused, not reinvented |
| Item 1's break hold (`w_hold`) | Floor protection's `a_u_d = a_u_d_ordinary` when `terrain_binding`/`floor_binding`; low-speed-yaw's `pedal_binding` | no — `w_hold` is explicitly zeroed by all three, matching the settled ranking (protective overrides the break's own attitude manoeuvre) | none — matches the prior settled interaction table row |
| Item 2's collective→pedal/stick feed-forward | `climb_commanded`'s pedal-margin scaling (sortie-3 fixes) | no — the feed-forward reads `u_c_rate` *after* every guard, including the climb-margin scaling, so a scaled-down climb demands proportionally less feed-forward pedal; no double count | none — consistent by construction |
| Item 3(a)/(b)'s speed-pedal and yaw-hold widening | low-speed-yaw's pedal-ceiling ease/speed-up (Section B/C) and BL-B146's per-axis anti-windup | no — both feed-forwards enter before each axis's own anti-windup check (BL-B146's fix), and F-addendum makes the speed term slowing-only so it cannot subtract pedal during the departure case low-speed-yaw's F-addendum was written to protect | none — correctly composed |
| F-addendum (full right pedal reachable) | `hover_pedal_band`, the pedal integrator clamp, `pedal_binding`'s near-ceiling ease | stated, not yet built — the plan requires the implementer to *confirm in code and test* that `hover_pedal_band` binds only during a commanded heading change | **2 (below — a stated requirement, not yet verifiable at this tip; not a design flaw)** |

### Named concepts against their own name

- **"Break hold" (`w_hold`) still takes only the break goal and the three protective flags as
  input** — no routine goal (altitude, speed, a plain heading change) can set `w_hold` away from 0,
  confirmed by the Co-moving Fields table (`break_entry_u_c`/`break_s_turn_peak` cleared on every
  non-break path) and by `test_normal_heading_change_is_not_a_break` in the Tests list. This is the
  BL-16 upset's shape checked for directly, and it is not present here.
- **"Vertical feed-forward" (`u_c_vff`) takes only the routine shaper's own reference as input** —
  gated off by every protective flag and by `is_break`, so a protective need cannot be amplified by
  this feed-forward the way M3's `w_ref` was amplified by the removed comfort cap in the first
  2026-11-29 whole-plan check. Confirmed by the gate condition in section D and by
  `test_protective_paths_unchanged` in the Tests list.
- **"Routine comfort cap" (`alt_accel_cap`) is not itself bounded to the routine case** — Finding 1
  above is exactly this: a value named and reasoned about as routine-only (`alt_accel_cap_fast_mps2`,
  "the routine profile" in the Sane-values ranking) is read, unlabelled, by two protective-trigger
  formulas. Nothing in the plan's own "Sane values, always" accounting (the U21-revised section)
  anticipated a later amendment reusing the same local for a brisker routine number.

### Sane-values check (root `CLAUDE.md`, "Sane values, always")

- **Aircraft limits/controllability ranked first:** confirmed for every new mechanism in this
  amendment — the break hold, both feed-forwards and the vertical feed-forward all sit inside the
  candidate rate, before the RPM-warning ease, blade-stall cap, engine-RPM schedule and ±1 clamp
  (sections A, B, D each say so explicitly and the implementation plan lists the guard order).
- **Protective need must be real before it is acted on:** the break hold and vertical feed-forward
  both correctly defer to a real protective flag rather than manufacturing one. Finding 1 is the one
  place this amendment weakens the *other* half of the rule — not "is the need real" but "is the
  threshold at which the need is recognised still sane" — by sharing a variable with a routine
  comfort schedule.
- **No new numeric ceiling invented in place of a removed one:** confirmed — `alt_accel_cap_fast_mps2`
  is a named, sourced first cut (sortie 10), and the protective caps (`protective_accel_cap_mps2`/
  `protective_w_cap_mps`) are untouched by this amendment.

### Findings

(Carried from the per-amendment check above, listed here per the whole-plan procedure.)

1. See "Plan check — 2026-11-30 — Fly it like the pilot", Finding 1.
2. **F-addendum's three `hover_pedal_band`/ceiling/ease claims are design-time assertions, not yet
   checked against the shipped code** (`pedal_binding`'s trigger, the integrator clamp's domain, and
   `hover_pedal_band`'s own gating condition) — the plan itself says "the implementer confirms this
   in code and test," which is correct practice, not a gap; flagged only so this check's own
   `grep -l 'deferred'`-style trace has a record that PE8's "met" status above rests on an
   implementation step still to happen, with a named test (`TestHoverDepartureFullRightPedal`) that
   will prove or disprove it.

### Questions for the user

- None — both findings are implementation/verification questions for Architect/Implementer, not
  ones only the user can answer. Recommend Finding 1 be resolved (re-test or decouple) before the
  card flies a sustained high-speed descent toward the floor.

## Plan check — 2026-11-30 — plan-check resolution, toy-plant G note, altitude tolerance

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. "Floor",
"terrain", "collective" and "AGL" below are simulated Mi-24P systems; nothing here touches real
hardware.

**Verdict: CONCERNS**

Checked against the expectations the two goal checks above already settled: M3's E1 ("crosses it
no closer than 50 m to bare ground") and E7 ("a break never takes him below the effective floor");
LV-2's BE4 ("never below the floor"); and the review's own required fix
(`review-2026-11-30-fly-like-pilot.md`). Confirmed in code at this tip (`60a726db`):
`flight_control.lua` L1334–1360 (`alt_accel_cap_routine`, read only by L1711's `a_ref_h` clamp and
L1978's `w_ref_ceiling`), L1788 (`stopping_margin_m`, still reads the unscheduled `alt_accel_cap`),
L1846 (`a_ref_terrain_capped`, same). No test class yet exercises the claim
(`grep -n TestFlyLikeThePilot aircraft-layer/tests/test_flight_control_law.py` finds seven classes,
none testing the floor/terrain trigger height at `alt_accel_cap_fast_mps2`) — this matches the
Reviewer's own Required Fix, already in the Implementer→Reviewer loop; not re-raised here as a new
finding.

| item | stage | status |
|---|---|---|
| Plan-check resolution (U31 decouples from `floor_binding`/`terrain_binding`'s own triggers) | `flight_control.lua` L1334–1360/1711/1788/1846 | met — closes the prior Finding 1 (above); test still owed, already the Reviewer's Required Fix |
| G note (toy-plant gate loosened to qualitative, "cannot hope to match DCS... should not try") | Section G, Implementation note "Toy-plant gate, revisited" | met, as a verification-posture change — it does not alter `law_update` itself; sortie 6's pitch-ring/break-symmetry case stays unmodelled, already carried as `#needs-flight` and the card's own block A |
| Altitude tolerance (10 % of set AGL, temporary, for holds/level-offs) | "Altitude tolerance" section | met for holds/level-offs — card block E's stricter ≤5 m overshoot bound is inside the 10 % band at every altitude in the 50–800 m operating envelope, so no existing test is loosened by this alone |
| Altitude tolerance, main-loop's break-budget reading ("never below the 50 m floor" stays absolute, 10 % applies after roll-out) | same section | met — matches E7/BE4 exactly as stated |
| Altitude tolerance, "Floor arrest" bullet (10 % of the 40 m floor = 4 m, so the −0.02 m crossing is "within tolerance") | same section, re `TestLV2ReworkRealAircraftNeverCrossesTheFloor` | **contradicted — Finding 1** |

### Findings

1. **A tolerance stated for holds and level-offs is read, by the same section, onto a protective
   floor's own crossing margin — the one case M3/LV-2 named as absolute.** Lens: named concepts
   against their own name / world truth of the law.
   - **Assumption:** the "Altitude tolerance" section's own three bullets. The first two are
     consistent with each other and with E7/BE4 (break budget stays absolute; 10 % is for the
     *routine* hold/level-off that follows). The third — "Floor arrest: measured against the 40 m
     floor, 10 % is 4 m, so the −0.02 m crossing is within tolerance" — applies the same number to
     a different thing: not a hold excursion around a set altitude, but `floor_binding` itself, the
     mechanism M3's E1/E7 and LV-2's BE4 state as **never** (*"crosses it no closer than 50 m to
     bare ground"*, *"never below the floor"*), and that `TestLV2ReworkRealAircraftNeverCrossesThe
     Floor` is named for.
   - **In the sim:** nothing in the law changes here — `floor_for_arrest`/`stopping_margin_m` are
     untouched by this addition, and the −0.02 m crossing is the same pre-existing toy-plant
     property the review already judged "insignificant" on its own terms (Flag 1,
     `review-2026-11-30-fly-like-pilot.md`). What changes is the *justification* on file: a general
     "10 % of AGL is acceptable" rule now sits next to a test whose own name says "never," with no
     stated bound on how far this reading could be read to extend (at a 500 m hold, 10 % is 50 m of
     floor crossing; nothing in the section says the rule stops at a few centimetres).
   - **The pilot would see:** nothing different in this flight — the law is unchanged, and the
     actual measured case is 2 cm. The risk is forward: a later amendment or test change citing
     "altitude tolerance, 10 %" against a real floor/terrain crossing, the way U31's `alt_accel_cap`
     was read by a protective trigger it was never meant to touch (the Finding this same plan
     resolved two sections up). The user's own words (*"2.3 m is insignificant"*, given about this
     exact test row) support the narrow reading; the plan's written generalisation does not confine
     itself to it.
   - **Grounded in:** `plan.md` "Altitude tolerance" section (this amendment); M3's E1/E7 and LV-2's
     BE4 (`alignment.md` lines 762/776, 1033–1042); `review-2026-11-30-fly-like-pilot.md` Flag 1.
   - **Suggests:** state the floor-arrest reading narrowly — e.g. "this specific, already-accepted
     ~2 cm case, not a general floor-crossing allowance" — or, if a general tolerance on
     `floor_binding`/`terrain_binding`'s own margin is actually intended, say so as its own decision
     (with the user's sign-off on the number), separately from the hold/level-off rule it is
     currently riding in on. Root `CLAUDE.md`'s "Sane values, always" ranks a protective need above
     a routine one; a routine tolerance rule should not be the thing that defines how far a
     protective trigger is allowed to miss.

### Questions for the user

- **Does the 10 % AGL tolerance apply to `floor_binding`/`terrain_binding`'s own crossing margin in
  general, or only to the ~2 cm toy-plant case you already called insignificant?** Recommend: the
  latter — keep "never below the floor" absolute for the protective trigger itself (as E1/E7/BE4
  already state), and let the already-settled "2.3 m is insignificant" stand on its own as a
  one-off judgment on this one test row, not as a standing rule that could excuse a larger crossing
  at a higher hold altitude.

## Whole-plan check — 2026-11-30 (second)

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. "Collective",
"floor", "pedal" and "AGL" below are simulated Mi-24P systems; nothing here touches real hardware.

Fourth whole-plan read, prompted by three pieces landing since the last one (line 2356): the
plan-check resolution, the toy-plant G note, and the altitude-tolerance section. Per the task,
focused on the four named mechanisms: the break collective hold (`w_hold`), the floor rescue
(`floor_binding`/`terrain_binding`/`pedal_binding` raising the collective, and the one-way window
afterward), the U31 routine cap, and the hover/departure pedal (F-addendum).

### Interaction table

| amendment | earlier decision/mechanism it touches | meaning changed? | finding |
|---|---|---|---|
| Plan-check resolution (`alt_accel_cap_routine` split) | `floor_binding`'s `stopping_margin_m`, `terrain_binding`'s `a_ref_terrain_capped` — the exact pair the prior whole-plan check's Finding 1 named | no — restores the unscheduled trigger threshold, closing that finding; confirmed in code | none, resolved |
| G note (qualitative toy-plant gate) | the break collective hold's own sizing (`break_collective_drop_frac` 0.25→0.55) and the right/left pitch-wobble asymmetry (`BL-B146`, `#needs-flight`) | no new meaning for the law — it changes how much the larger drop and the known asymmetry are verified before flight, not what they do; both stay disclosed (card block A, `#needs-flight`) | none, consistent with existing disclosure |
| Altitude tolerance — holds/level-off reading | the routine altitude shaper (M3's `a_ref_h`, U31's `alt_accel_cap_routine`) | no — 10 % of AGL is looser than or equal to every existing hold/overshoot test in the 50–800 m operating envelope | none |
| Altitude tolerance — break-budget reading | BE4 (break budget: ≤100 m lost, never below 50 m) | no — the main-loop's own reading keeps this absolute, 10 % starts only after roll-out | none |
| Altitude tolerance — floor-arrest reading | `floor_binding`'s own crossing margin, E1/E7/BE4's "never below the floor", `TestLV2ReworkRealAircraftNeverCrossesTheFloor` | **yes, as written** — a routine-hold tolerance is applied to a protective trigger's own "never" | **Finding 1 above (per-amendment check)** |

### Named concepts against their own name

- **"Break hold" (`w_hold`) still takes only the break goal and the three protective flags as
  input** — unaffected by these three additions; re-confirmed, not re-tested here (prior whole-plan
  checks already did this directly).
- **`TestLV2ReworkRealAircraftNeverCrossesTheFloor` no longer asserts "never"** — by design, since
  the Reviewer's own Flag 1 judgment (`min_expected_margin = −0.03`), and that is not new here. What
  is new is a plan-level rule (altitude tolerance) now cited as the reason it is acceptable, written
  broadly enough to outlive the one case it was written for. Same shape as the per-amendment
  Finding 1.
- **The floor rescue's one-way window (Review Flag 2 — an elevated post-rescue collective cannot
  hand back to the hold trajectory once margin is restored)** — untouched by all three additions.
  The altitude-tolerance section's 10 % reading is about crossing *below* a floor or a hold
  altitude; the window lock holds the collective *above* the hold trajectory, the opposite
  direction, so the two do not compound into a new case. Still open as the Reviewer's own named
  question for the user (not re-litigated here, since neither of the two prior whole-plan checks'
  own findings nor these three additions touch it).

### Sane-values check (root `CLAUDE.md`, "Sane values, always")

- **Aircraft limits/controllability ranked first:** unaffected by all three additions.
- **Protective need must be real before it is acted on, and the threshold at which it is recognised
  must stay sane:** the plan-check resolution strengthens this (restores the un-scheduled trigger
  threshold the prior whole-plan check flagged as silently moved). The altitude-tolerance section's
  floor-arrest bullet is the one place in this batch that risks the *other* half — not manufacturing
  a need, but loosening how far a real protective trigger (`floor_binding`) is allowed to miss once
  it has fired, via a rule written for a different (routine) case. Finding 1 above.
- **No new numeric ceiling invented in place of a removed one:** confirmed — the altitude-tolerance
  rule does not remove or replace any existing cap; it adds a pass/fail reading alongside one.

### Findings

(Carried from the per-amendment check above.)

1. See "Plan check — 2026-11-30 — plan-check resolution, toy-plant G note, altitude tolerance",
   Finding 1.

### Questions for the user

- Same as the per-amendment check above: scope the 10 % AGL tolerance to holds/level-offs
  explicitly, or confirm it is meant to bound `floor_binding`/`terrain_binding`'s own crossing
  margin in general.

## Plan check — 2026-12-01 — Sortie 12 design batch

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the terms below are simulated Mi-24P systems, nothing touches real hardware.

No goal check is on file for this batch, as the plan itself says; traced against E6–E8 of the
2026-11-20 goal check and M3's E2–E4 (M3 E3 changed by the user's later words), per the plan's own
pointer.

**Verdict: ALIGNED.**

| expectation | stage | status |
|---|---|---|
| E6 — speed/altitude changes coordinated, no sink on accel, no balloon on decel | item 2 (power balance, §2) + item 1 (sink wall, collective floor) | met — "In level flight too" worked example directly answers E6's own wording |
| E7 — gentleness scales with speed | item 3 (nose-up jerk 1.5, was effectively unbounded) | met — same shape as today's existing speed-scheduled/λ-blended jerk mechanism, one new value, not a new scheme |
| E8 — envelope first, silent | item 1's own "Sane-values check" paragraph + §2 "protection is unchanged, bit for bit" | met — every new routine term is explicitly rank-3, yields to every rank-1 guard and to a protective binding; no new speech added (§7's trace fields are debug-only) |
| M3 E2 — climbs early enough for a crest; speed gives first if climb doesn't fit | §6 "the routine rate band applies to FOLLOW too... lets the AGL shrink until the protective look-ahead takes over at the floor clearance" | met — the protective branch's unconditional yield (U21-revised, 2026-11-29) is untouched by this batch |
| M3 E3 — at cruise speed there is no descent-rate limit | §1 reversal table | met, narrowed by the user's own later words — disclosed in the amendment's own "Earlier user directions this batch reverses" table, scoped to routine flight only; not a Finding |
| M3 E4 — clearance owed where he will be, not everywhere ahead | not touched by this batch (`terrain_ahead.py`/grid logic listed as unaffected) | met (unchanged, carried from M3) |
| U38 — floor-relief deadband at or below 50 m | §6, tuning table | met — built as recommended (yes), framed directly against "a need must be real" |
| U40 — collective-step calibration flag | Tuning constants / implementation order | met — built as option (b): a separate commit, off by default, "no normal-flight behaviour change" stated explicitly in the plan |
| U33–U37, U39, U41 | §§1–7, tuning table | met — all answered as recommended, each traced to its own section |

### Findings

1. **U38's floor-relief deadband has no line of its own in Risks & Unknowns.** — lens: grounded in
   - The plan's own Risks & Unknowns section discloses the sibling HOLD-mode risk ("the aircraft
     does not react to ground rising under it until 10 % is used up... Accepted by the user's
     '10% also for the floor, temporarily'") but names no equivalent line for U38 itself, which
     applies the *same* 10 % figure to the *protective* ground-avoidance branch at the altitude
     band with the least margin (≤ 50 m, where `F_eff` is the goal itself — 3 m of tolerance at a
     30 m goal). The derivation is in §6's body text, not in the risk list a reader would scan.
   - Not a misalignment: the mechanism itself traces cleanly to "a need must be real" and stays a
     purely physical test (ground elevation vs. `F_eff`), so it does not reintroduce the
     goal-coupling U21-revised removed. This is a documentation-completeness note.

2. **The mutual exclusivity between the controllability-first speed-up (§2's "Protection is
   unchanged, bit for bit," read with the controllability-first fix of 2026-11-29) and the new
   routine power balance (item 2) is implied, not stated.** — lens: the pilot would see
   - `routine_vertical` is defined (§1) as "no floor_binding, no terrain_binding, no pedal_binding
     and no active break," and `accel_scale` (§2) is 1 whenever `not routine_vertical`. So a
     pedal-capped, low-speed, forced speed-up (rank 1, controllability) should automatically
     suspend the balance (rank 3) rather than compete with it on the same channel — but the plan
     never cross-references `pedal_binding`'s role in `routine_vertical` against §2's gating in
     one place. This is exactly the shape of entanglement that produced Cause A (two mechanisms
     both reaching for one channel), so the implementer should confirm in code, and a test should
     pin, that a pedal-capped forced speed-up is never scaled down by `accel_scale` and never
     fights it for the same frame's `a_ref_v`.

### Questions for the user

None — every open decision in this batch (U33–U41) was already answered 2026-12-01, and both
findings above are implementation/documentation notes, not forks that need the user's call.

## Whole-plan check — 2026-12-01

Owed before this flight card (two-or-more-amendments-since-last-check rule); the last one was
2026-11-30 (second). Since then: "Sortie 12 design batch" (above) plus the debugger's A+B fix
pass (`debug-2026-11-30-s12.md`), which this batch is written against as its own Stage 0
precondition.

**Verdict: ALIGNED.**

### Decisions and mechanisms, in order

1. LV-2 rework — break priority order: height gives first, then speed, then turn rate.
2. M3 — `F_eff`/the one 50 m floor, the terrain look-ahead grid, protective speed-give for climb
   clearance.
3. U21 revised (2026-11-29) — splits the terrain branch into protective ground avoidance
   (`c = F_eff`, pure terrain elevation, uncapped) vs. routine AGL-following (capped, ordinary
   comfort rate).
4. Sane-values bound (2026-11-29) — `protective_accel_cap_mps2` (5.0), `protective_w_cap_mps`
   (12.0) bound the two uncapped protective branches.
5. Controllability-first (2026-11-29, refined by `[[BL-B144]]`) — pedal-capped + low speed ranks
   above the protective climb; graded by `pedal_margin_frac`, scoped to a commanded climb only
   (sortie-3 fix).
6. Fix pass A+B (2026-12-01, step 1 of this batch's own three) — the terrain branch can only
   raise the demand (`math.max`, not override); `a_u_d` bounded −0.3 g … +1 g; bank target
   clamped; ball weighted by load factor; governor fixed for a descending reference.
7. **This batch** — routine rate band (8/−8 m/s, floor-approach bound), sink wall (clamp to
   0.3 g), collective floor (25 % lever), power balance (climb/accel share), governor "capped"
   exact form, pitch/pedal/speed-integral tweaks, HOLD/FOLLOW terrain mode (10 % deadband), U38's
   floor-relief deadband (10 % at ≤ 50 m).

### Interaction table

| amendment | earlier decision/mechanism it touches | meaning changed? | finding |
|---|---|---|---|
| Routine rate band + sink wall + collective floor (item 1) | Sane-values bound's `protective_accel_cap_mps2`/`protective_w_cap_mps` | no — the new routine ceiling (10 m/s, 0.3 g) is strictly nested inside the protective caps (12 m/s, 5.0 m/s²), and `routine_vertical` is mutually exclusive with the protective flags | none — nesting is correct and the plan states it explicitly |
| Routine rate band (item 1) | U31's braking-distance ceiling | no — the plan explicitly keeps the braking ceiling's scope to "the plain shaper only," naming that the sortie-11 debug pass tried widening it to routine terrain following and it broke the early-climb case; only the band itself is new there | none — the plan names and avoids the exact widening that caused a prior defect |
| Governor "capped" exact form (item 2) | the governor fix already re-measured in the sane-values pass (2026-11-29) | refines, does not reverse — "never turns a climb into a descent" is a tighter statement of the same mechanism, explicitly scoped to routine only | none |
| Power balance / `accel_scale` (item 2) | Controllability-first's pedal-capped forced speed-up | should not change its meaning (both are gated so only one can be active — `routine_vertical` requires no `pedal_binding`) — **but the cross-reference is implied, not stated** | **Finding 2 above** — confirm in code/tests, not just inference from two separate flag definitions |
| HOLD/FOLLOW terrain mode (item 6) | U21-revised's "ground avoidance is ground avoidance" / protective look-ahead | no — HOLD only ever substitutes the *routine* height-feedback frame; "everything protective keeps the true radar AGL" is stated as an explicit invariant, and HOLD cannot even engage at ≤ 50 m because the protective branch dominates there (finding 7) | none |
| U38 floor-relief deadband (item 6) | U21-revised's protective ground-avoidance branch itself | **yes, in a bounded way** — for the first time the protective branch's own trigger, not just its magnitude, gets a tolerance; it stays a pure physical test (ground vs. `F_eff`), so it does not reintroduce goal-coupling, but it does mean "needed" now excludes relief below 10 % of `F_eff` | **Finding 1 above** — the exception is sound and user-directed, but undocumented in Risks & Unknowns |

### Named concepts against their own name

- **"Ground avoidance is ground avoidance" (U21-revised)** — still true after this batch: the
  protective trigger's input is ground elevation vs. `F_eff` only, never a routine quantity, never
  the commanded altitude goal. U38 adds a minimum-magnitude filter on that same physical test, not
  a new input. Holds.
- **"Routine" (new derived flag, this batch)** — takes as input the absence of every protective
  flag and of a break; it is the mirror image of "protective," not an overlap with it. This is the
  opposite shape from the pre-U21 terrain branch (one formula serving two purposes), which is what
  produced Cause A; this batch does not repeat that shape.
- **"Collective floor" vs. "the floor" (`F_eff`)** — two different things sharing the word
  "floor": a minimum lever position (routine, rank 3) and the terrain/altitude clearance height
  (protective, rank 2). The plan's own naming (`routine_collective_min` vs. `F_eff`/`floor_binding`)
  keeps them textually distinct; no finding.

### Sane-values check (root `CLAUDE.md`, "Sane values, always")

- **Ranking.** The plan's own "Sane-values check" paragraph (end of §1) states the ranking
  explicitly and correctly: rank 1 (aircraft limits/controllability, the guard chain) acts after
  the routine floor and can still lower through it; rank 2 (protective) leaves `routine_vertical`
  and is unbounded by the new routine ceilings; rank 3 (routine) is the band/wall/floor/balance
  themselves, bounded and yielding to both ranks above. This matches root `CLAUDE.md` exactly.
  - **Bounds named.** Every new number in the Tuning constants table carries a source (a user
    quote, a measured figure, or a stated first cut with a range) — the standing requirement is
    met for all 22 new constants.
  - **A need must be real.** The floor-approach bound (item 1, finding 5) and U38's deadband (item
    6) both move in the direction of *not* firing a protective branch on a need that is not real
    (a routine braking curve that would needlessly trip `floor_binding`; a few metres of relief at
    the lowest altitude band) — consistent with the rule's own third bullet, not a weakening of
    it, because the magnitude bound on a genuine need (protective caps) is untouched.

### Findings

Carried from the plan check above (Findings 1 and 2); no new whole-plan-only finding beyond the
interaction-table entries.

### Questions for the user

None.

## Plan check — 2026-12-01 — Full law review decisions (U42–U44), plus the unchecked fix round

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; "collective", "pedal", "pitch", "sink" and "mode 1" below are simulated Mi-24P systems in a
game, nothing here touches real hardware.

No goal check is on file for this batch. Traced against the expectations already settled by name
in `review-2026-12-01-mode1-full-law.md` itself (finding 1b, Q1/Q2, R3) and against the standing
goal checks those findings point back to: the low-speed-yaw check's E7/E8/N5, the F-addendum ("full
right pedal must be available"), sortie-3's E1–E4, and the Sortie 12 design batch's own U36. Also
covers, per the task, the review-fix round (`cb8375b0`, `implementation-review-fixes-2026-12-01.md`
findings 4/5/7/1a/3) and R2 (`d68a5586`), which changed behaviour and shipped without a plan check
of their own.

**Verdict: CONCERNS.**

| expectation | stage | status |
|---|---|---|
| U42 — pedal-ceiling collective ease (finding 1's "ease", section B of the LV-3 amendment) acts only below `pedal_recovery_speed_kmh` (60 km/h); above it a pedal-at-stop reading is a wrong belief, not a reason to hold collective back | plan text, "Full law review decisions"; mechanism is section B's existing ease gate, now speed-gated | met — directly answers finding 1b/Q1; reuses the existing `pedal_recovery_speed_kmh` constant (U24) rather than adding a new one; the user's own carve-out (hard full-collective acceleration at speed) is named and knowingly left unflown, consistent with "Petrovich doesn't fly that manoeuvre" |
| U42 vs. sortie-3 E1 ("pedal-margin limit applies to climbs only, full authority for hold/sink-arrest/floor/terrain") | sortie-3 fixes, item 1 (`climb_pedal_scale`/`climb_commanded`) is a *different* mechanism than finding 1's ease (plan.md:4839–4850 names the ease as one of the things that "keep full authority unconditionally" under E1) | met, no interaction — the two pedal-adjacent mechanisms are named distinctly in the plan and U42 only gates the ease, not the climb-margin scale |
| U42 vs. N5 (pedal ease in a right break) | breaks fly at ≥100 km/h (PE5), gate is <60 km/h | met — the ease cannot fire in a break at all now; N5's "Q1's answer removes this" is realized by U42, not left open |
| U43 — routine sink limit ramps 4 m/s at 50 km/h to 8 m/s at 80 km/h, replacing the step at 50 | plan text; sits between the existing outer VRS tier (`vrs_ias_threshold_kmh`=50, `vrs_max_descent_mps`=4.0, flat 25–50 km/h) and the routine band (flat 8 m/s above 80) | met — continuous at both ends (4.0 at 50, 8.0 at 80) with the two unamended VRS tiers from sortie-3's E4 (0–25 km/h taper 2→4, 25–50 km/h flat 4), so the full 0→∞ curve is one continuous, monotonic ramp; serves the same "gradual transition" intent E4 stated, extended one step further up as the user asked |
| U44 — a held output (non-finite target, ~1 s) releases the take with a stated reason instead of holding the axis silently while status reads "active" | plan text; R3's own recommendation | met, as a first cut — matches the existing pattern of a spoken take-refusal (`TOO_SLOW`'s speech line, `check_envelope` failure already hands back with a reason) rather than inventing a new channel; R3 itself says "no known path reaches it today", so this is a disclosed safety net, not a response to a live defect |
| Finding 3 fix (nose feed-forward on `dv_ref`) vs. **U36** ("the nose-down for an acceleration [150→250] stays as it is" — user's own words, "150→250 OK") | `implementation-review-fixes-2026-12-01.md` item 3; re-review's "Status of each finding" table | **contradicted** — see Finding 1 below |

### Findings

1. **Finding 3's fix changes the one side of the pitch channel U36 explicitly said must not change, and nobody checked it against U36.** — lens: grounded in / the pilot would see
   - U36 (Sortie 12 design batch, answered 2026-12-01) is not a vague preference; it is a named
     decision with the user's own reasoning quoted beside it: *"the nose-down for an acceleration
     stays as it is"* — *"why: you called the pitch-up too strong and the 150 → 250 OK."* The
     mechanism built for it keeps `goal_jerk_edge_mps3` (5.0, nose-down/accelerate side) untouched
     specifically so 150→250 would be "unchanged" (plan.md:6330, 6593, 6656).
   - Finding 3's fix (reviewed and implemented 2026-12-01, same day) replaces the feed-forward's
     source signal for *both* directions (`a_f_goal_s` now slews toward `next_state.dv_ref`
     instead of `a_ref_v`). The implementer's own measured table
     (`implementation-review-fixes-2026-12-01.md`) shows 150→250 changing, not staying as it was:
     peak nose −11.0° → −12.8°, and the re-review's N10 note states plainly that `goal_jerk_edge_
     mps3` "no longer limits the nose-down side" because `dv_ref`'s own jerk (1.9 m/s³) is now the
     binding limit — the exact knob U36 left alone is now moot.
   - The reviewer called this "acceptable" on narrow, correct grounds (it is the plan's own
     formula, tracked three times closer, height stays inside 10 %) — but that review never reads
     back against U36's own text, and the task that produced this amendment (the full-law review)
     never ran a plan check on the fix round at all, which is exactly the gap the task flagged. A
     pilot who was told 150→250 "stays as it is" and now sees ~2° more nose and tighter but
     different speed tracking is seeing a behaviour change that was never put to them as one.
   - **In the sim:** this is very likely the *better* behaviour — it removes a real sign-conflict
     defect, and the 150→250 side was arguably only "OK" before by the same coincidence that made
     250→150 "too strong" (both ran through the same broken `a_ref_v` signal). But "probably an
     improvement" is not the same thing as checking a plan against an explicit user decision, which
     is this role's one job, and the fix round shipped without that check.
   - **Recommendation:** tell the user plainly that U36's "150→250 stays as it is" no longer holds
     exactly — nose peak is now ~13° instead of ~11°, and ask once whether that is still fine (it
     almost certainly is, since it is a *tighter*, more correct track, not a worse one) rather than
     letting the re-measurement stand in for their answer.

2. **U44's "about 1 s" and "a stated reason" are not yet tied to a concrete speech line or status value.** — lens: the pilot would see
   - This is a first cut and explicitly scoped as one (root `CLAUDE.md`'s "each bound names where
     its number comes from" is satisfied — "first cut" is stated). Not a misalignment: R3 itself
     says no known path reaches this today, so there is nothing to measure yet. Worth tracking so
     the eventual implementation picks a reason string consistent with the existing `check_envelope`
     failure / `TOO_SLOW` speech pattern rather than inventing new wording, and so E13's "otherwise
     quiet" (no unprompted cruise chatter) is read as not covering this failure-path line, which is
     abnormal, not routine.

### Questions for the user

- U36 said 150→250 "stays as it is"; finding 3's fix (shipped same day, no plan check) now moves
  its peak nose from about 11° to about 13° and tightens the speed track from ~25 km/h to ~9 km/h
  of lag. **Recommendation: keep it** — it removes a real sign-conflict defect and the change is
  small and in the safer direction — but say so explicitly rather than letting this alignment check
  stand in for your answer.

## Whole-plan check — 2026-12-01 (second)

Owed before the next flight card: two amendments since the last whole-plan check (2026-12-01,
first) — the review-fix round (`cb8375b0`/R2) and this batch's U42–U44.

**Verdict: CONCERNS** (same Finding 1 above; everything else interacts cleanly).

### Decisions and mechanisms touched, in order since the last whole-plan check

8. Review-fix round (`cb8375b0`) — findings 4 (rate-band clamp), 5 (HOLD/`asl_valid`), 7
   (non-finite reads/output hold), 1a (ceiling-learner evidence-of-a-pin), 3 (nose feed-forward on
   `dv_ref`, retouches U36's mechanism).
9. R2 (`d68a5586`) — test-only; no law change.
10. **This batch** — U42 (ease speed-gated to <60 km/h), U43 (sink-limit ramp 50→80 km/h), U44
    (held-output release, design decision only, not yet built).

### Interaction table

| amendment | earlier decision/mechanism it touches | meaning changed? | finding |
|---|---|---|---|
| Finding-3 fix (item 8) | Sortie-12 batch's U36 (nose-down "stays as it is") | **yes** — the shared `a_f_goal_s`/`dv_ref` slew now governs both directions, so `goal_jerk_edge_mps3` stops binding and the nose-down side moves | **Finding 1 above** |
| U42 (item 10) | LV-3 section B (the ease) and sortie-3 item 1 (climb-margin scale) | no — U42 adds a speed gate to section B only; sortie-3's separate climb-margin mechanism is untouched and was already named as keeping full authority regardless of the ease (plan.md:4844) | none |
| U43 (item 10) | sortie-3's E4 (VRS two-tier, 0–25/25–50 km/h) | no — U43 only replaces the 50 km/h step with a ramp to 80; the two VRS tiers below 50 are untouched and the curve stays continuous at the join | none |
| U44 (item 10) | `check_envelope` failure's existing hand-back-with-reason pattern | no — U44 is described as mirroring that pattern, not replacing or widening it; nothing built yet | none (see Finding 2 above for a documentation note once it is built) |
| 1a fix (item 8) | U42 (this batch) | no — 1a fixes the *learner* (when the belief updates); U42 gates the *ease* (when the belief, once learnt, is allowed to act). Different halves of finding 1, both now closed, neither touches the other's trigger | none |

### Named concepts against their own name

- **"The pedal-ceiling ease" vs. "the pedal-margin climb limit"** — two mechanisms that share the
  word "pedal" and both key off `pedal_binding`/pedal margin, but take different inputs (the ease:
  belief-vs-measured pedal, gated by U42 to <60 km/h; the climb limit: `climb_commanded` and
  `pedal_climb_margin_band_frac`, ungated by speed). The plan keeps them textually and
  mechanically distinct (sortie-3's own item 1 names the ease as a thing the climb limit does
  *not* touch). Holds, no drift.
- **"The nose feed-forward"** — after the finding-3 fix this is no longer two independently-tuned
  jerk caps (1.5 up / 5.0 down) shaping two different user-approved behaviours; it is one slew
  toward `dv_ref` with one cap (`dv_ref`'s own ~1.9 m/s³) effectively binding both sides. The name
  did not change, but what it takes as input, and therefore what each of the two historical user
  answers (250→150 "too strong", 150→250 "OK") actually describes, did. This is the same shape the
  BL-16 upset retro warned about — a mechanism's meaning moving out from under an earlier decision
  — just caught here rather than in flight. **Finding 1 above.**

### Sane-values check (root `CLAUDE.md`, "Sane values, always")

- **Ranking.** U42 strengthens, not weakens, the ranking: it stops a *wrong belief* (not a real
  physical limit) from holding back collective at speed, which is controllability (rank 1) acting
  correctly against a false protective-looking signal. U43 and U44 are both routine/first-cut
  items and name their sources (U43: the user's sortie-8 words for the 80 km/h end, the existing
  VRS value for the 50 km/h end; U44: stated "first cut").
- **A need must be real.** U42 is exactly this bullet applied to the ease's own trigger: above
  60 km/h, "pedal at the stop" is no longer treated as a real need.

### Findings

Carried from the plan check above (Findings 1 and 2); no new whole-plan-only finding.

### Questions for the user

Carried from the plan check above (one question, on U36/finding 3).

## Plan check — 2026-12-01 — Sortie 14 design pass (U46–U50)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game. "Collective", "floor", "terrain" and "AGL" below are simulated Mi-24P systems in a game;
nothing here touches real hardware.

No goal check is on file for this batch specifically. Traced against the standing goal checks
already on file: the 2026-11-20 check's E4 (altitude held, no sag/balloon), E5 (break: ≤100 m lost,
never below 40 m AGL), E8 (envelope first, silently); M3's E1/E7 and LV-2's BE4 (floor crossing);
U32 (break budget scales from the full 100 m at ≥150 m AGL to zero at ~50 m AGL); the altitude-
tolerance rule (2026-11-30, amended 2026-12-01 to cover the floor too, user verbatim: *"10% also
for the floor, temporarily. About the 2 cm: anything in centimeter range is utterly insignificant.
We have to be extremely low for even individual meters to matter."*); the sortie-14 answer that a
break's altitude goal re-pinning to the post-break height is fine (*"2 — that is ok"*).

**Verdict: CONCERNS.**

| expectation | stage | status |
|---|---|---|
| E4/M3-E1/BE4 — floor/terrain protection only raises, never crosses the floor | item 2(b) (`a_ref_final = max(a_ref_h, needed)`) | met — a protective branch "replace" that could win with a *smaller* value than the shaper wanted is removed; raise-only now holds for both protective branches, as the terrain branch already did |
| U21-revised split (routine AGL-goal terrain-following stays capped at the ordinary routine rate; ground avoidance stays the separate, uncapped-but-bounded branch) — the exact shape the 2026-11-29 upset retro named | item 1 (`w_tf`, `law_terrain_rise_rate`) | met — `w_tf` is slewed at `alt_accel_cap_routine` and clamped to the routine band, and the sum with the shaper is clamped to the routine cap; "protection's look-ahead is unchanged" (still `c = F_eff` only, bounded by `protective_accel_cap_mps2`/`protective_w_cap_mps`); the plan states "a goal is not terrain" holds by construction (the helper never reads the goal) — the retro's specific defect shape does not recur |
| Block H (terrain 10 % rule), already passed live in DCS at an earlier tip | item 1 replaces the branch block H exercised | deferred → flight card "Block H again" — explicitly re-flown, not assumed; the design table's own numbers (91.5–111.0 vs the old 72.9–106.0) show a real behaviour change under the same test, so re-flying it is the right call, not a formality |
| Altitude tolerance, "the floor too" (10 % dip, temporary, settled 2026-12-01) | U48 (arrest line at `F_eff × (1 − floor_dip_tolerance_frac)`, recommended 5 %) | met — a narrower, conservative instance of an already-settled allowance (recommends half the accepted ceiling), and the routine shaper still holds the floor itself so the dip is temporary, not a new steady state |
| E5 ("height loss at most about 100 m... never below 40 m AGL") and the sortie-14 answer that the goal re-pins to the post-break height | item 3 (break window held open to the break's end) + U50 | **contradicted, understated** — see Finding 1 below |
| U32 (break budget scales to *zero* margin at ~50 m AGL — the user's own statement of where there is no room to give) | item 3's prototype table, the "from 120 m (floor 50)" row | **contradicted** — see Finding 1 below |

### Findings

1. **Item 3's disclosed cost ("up to about 30 m" after roll-out) is a mid-table figure, not the
   worst one measured, and the worst cases land exactly where U32 says there is the least room for
   them.** Lens: the pilot would see / grounded in.
   - **Assumption:** U50's own wording — "he may climb up to about 30 m after roll-out" — reads as
     the bound. The plan's own prototype table (item 3, "Prototype numbers") measures two rows
     clearly past it: the 50 m-floor case ("from 120 m (floor 50)") ends the 20 s window at 67.5 m,
     **+17.5 m over the floor (35 %)**; the 217 km/h/180°/bank-sink-9 case ends at 231.8 m over a
     200 m floor, **+31.8 m (16 %)**. Both are higher than the figure the user is being asked to
     accept against.
   - **In the sim:** this overshoot only happens after a break that needed floor protection in the
     first place — by U32's own linear scaling, that is a break entered with little or no height
     budget to spare (the 50 m-floor row is exactly U32's "~50 m" zero-margin case). So the largest
     *proportional* overshoot (35 % over the floor) lands in the one regime the user has twice said
     is the one where metres matter most: "we have to be extremely low for even individual meters
     to matter" (altitude tolerance, 2026-12-01) and U32's own "the drop shrinking linearly to none
     at ~50 m." A 10 % floor-dip allowance going *below* the floor was just settled at 5 m (at a
     50 m floor); this item's *overshoot above* the floor after the same kind of event is more than
     three times that, in the same scenario.
   - **The pilot would see:** a break that pulled collective near the floor, then — after rolling
     level — keeps climbing for several seconds past where the turn needed, well above where the
     hold left him, before the routine law eventually brings him back down. That reads as a
     different thing than "I may raise it... but I don't oscillate it" (the quote U50 cites): the
     user described *not giving the raise back during the turn*, not an extended climb *after* it.
   - **Grounded in:** `plan.md` item 3's own table and U50's text; U32 (`plan.md`, "U32"); the
     altitude-tolerance section's floor wording (`plan.md`, "Altitude tolerance"); the 2026-11-20
     goal check's E5.
   - **Suggests:** put the measured worst case (up to 35 % over the floor, not "about 30 m") in
     front of the user for U50, not the mid-table figure — the recommendation to accept may well
     still stand (the rejected alternative failed five break-floor tests), but the user should be
     agreeing to the number that was actually measured, especially since it concentrates in the
     exact low-altitude zone they have flagged twice as the one where it counts.

### Questions for the user

- **U48 (5 % dip tolerance on the floor's own arrest line): accept the recommendation (yes, at 5 %)?**
  Recommend yes — it is a conservative half of the 10 % you already accepted for the floor.
- **U49 (early climb looks only at the ground on the track, not the flanks): accept the
  recommendation (track only)?** Recommend yes — matches the valley case already settled against
  the M3 law's over-climb for a nearby flank.
- **U50, with the real worst case, not the "about 30 m" one: after a break that needed floor
  protection at a low floor (≈50 m), he may keep climbing to about 35 % over the floor (67.5 m from
  a 50 m floor) before the routine law brings him back down, not only "about 30 m". Still accept for
  the next flight?** Recommend yes, unchanged — the alternative (lowering while still climbing)
  failed five break-floor tests — but say so knowing the real number, since it is well past the 10 %
  floor-dip tolerance you set the other direction and lands in the zone U32 names as having the
  least room to spare.

## Whole-plan check — 2026-12-01 (third)

Requested directly for this amendment (one amendment since the last whole-plan check, below the
usual ≥2 trigger, but asked for explicitly ahead of the next flight card).

**Verdict: CONCERNS** (Finding 1 above; everything else interacts cleanly, including the one
interaction this amendment was built to avoid repeating).

### Decisions and mechanisms touched, in order since the last whole-plan check

11. U46/U47 — decided and built on an earlier tip, assumed here (power-share ease from collective
    0.8; routine acceleration 1.4 m/s², matching the ~1.3 m/s² measured level in DCS).
12. This batch — item 1 (`w_tf`, the just-in-time terrain climb, replacing the old routine
    AGL-goal branch), item 2 (follower re-base + `max` in the floor branch), item 3 (one-way window
    held open to the break's end), U48 (floor arrest-line dip, open), U49 (track-only look-ahead,
    open), U50 (accept the break climb-after-roll-out residual, open).

### Interaction table

| amendment | earlier decision/mechanism it touches | meaning changed? | finding |
|---|---|---|---|
| Item 1 (`w_tf`) | U21-revised split (routine AGL-goal terrain-following capped; ground avoidance protective, uncapped-but-bounded) — the exact mechanism the 2026-11-29 upset retro is about | no — `w_tf` replaces the old routine branch's *implementation*, not its *rank*: still slewed at the routine cap, still clamped to the routine band, the uncapped protective branch untouched. Checked directly because this is the calibration shape; holds. | none |
| Item 2(a)+(b) (follower re-base, `max` in the floor branch) | the sane-values bound on the protective branches (`protective_accel_cap_mps2`, `protective_w_cap_mps`, from the 2026-11-29 fix) | no — `max()` only changes which of two already-bounded candidates wins; the bound on "needed" itself is untouched | none |
| Item 3 (window held open through the break) | U32 (break budget: full 100 m at ≥150 m AGL, shrinking to 0 at ~50 m) | **yes** — the window used to hand the raised collective straight back once past roll-in; now it is held through the whole break, specifically inside the zone U32 names as having no margin, and leaves a disclosed residual (climb after roll-out) that is largest, proportionally, exactly there | **Finding 1 (per-amendment check above)** |
| U48 (floor arrest line, recommended 5 %) | the floor-dip tolerance settled 2026-12-01 ("10 % also for the floor, temporarily") | no — a narrower instance of an already-accepted allowance, not a new one | none |

### Named concepts against their own name

- **"Floor protection"** still triggers only on a measured sink against a real line (now the arrest
  line, not the floor itself, if U48 is yes) and still only raises (item 2(b)). What is new after
  item 3 is what it *leaves behind* once a break ends — a held-up collective that keeps climbing for
  a while after roll-out. That residual was not previously part of what "floor protection" meant to
  the user (who has only ever described *not giving the raise back during the turn*), and giving it
  a name of its own when asking U50 — rather than folding it into "floor protection" — would make
  the question land as what it actually is. Same shape as Finding 1.
- **"The break hold" (`w_hold`)** still takes only the break goal and the protective flags as
  input, unaffected by the window change — the window governs when a protective raise is given
  back, not what triggers the hold itself. Holds, no drift.

### Sane-values check (root `CLAUDE.md`, "Sane values, always")

- **Ranking.** Unaffected — item 3 touches only when a protective raise is handed back, not
  whether controllability or the protective branches themselves outrank the routine profile. `max()`
  keeps every protective branch "raise only," which is the ranking working correctly, not a new
  priority.
- **A need must be real.** Holds throughout: `w_tf` never reads the goal (item 1); the floor's
  arrest line (U48) is a measured sink against a line, not a goal. The one open point is not
  whether the *trigger* is real (it is) but whether the *residual it leaves* — the overshoot after
  the window closes — is sized sanely for how low the aircraft was. Finding 1.
- **Each bound names its source.** `terrain_follow_window_s` (4.0, named as 2× the measured
  collective lag), `terrain_follow_half_width_m` (100 m, named as half the grid spacing),
  `floor_dip_tolerance_frac` (5 % recommended, named against the user's own 10 % floor allowance) —
  all first cuts, all labelled as such, consistent with root `CLAUDE.md`'s rule.

### Findings

Carried from the plan check above (Finding 1); no new whole-plan-only finding.

### Questions for the user

Carried from the plan check above (U48, U49, and U50 with the corrected worst-case number).

### Answers recorded — 2026-12-01 (no re-check owed)

The user answered U48 yes at 5 %, U49 track only, U50 yes (*"OK for U48-50. Go ahead and build."*).
All three equal the recommendations both checks above were run against, and the plan's only edit is
the answers line and stage 4's heading; no behaviour changed, so the plan check and whole-plan
check above stand for the build. Finding 1 (U50's post-roll-out climb) is accepted by the U50 answer.

## Plan check — terrain trigger amendment (2026-12-01)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game. "Terrain protection", "floor" and "collective" below are simulated Mi-24P systems in a game;
nothing here touches real hardware.

Scope: "### Amendment: terrain trigger against the early climb (2026-12-01)" at the end of the
sortie-14 design pass — design only, no law code shipped yet. Source: the re-review's new
required fix 1 (`review-2026-12-01-s14-design-pass.md`, "Re-review (fix round)"), which found that
the terrain-protection trigger's `clamp` vs `clamp` comparison locks protection out for as long as
the routine side (`w_tf`'s slew, or any commanded climb) sits on the unscheduled 1.0 m/s² cap — a
real break of "aircraft limits > protective need > routine" that is older than this pass and not
limited to item 1. Traced against the standing goal checks (E4, E5, E8, E9 — 2026-11-20) and root
`CLAUDE.md` "Sane values, always".

**Verdict: CONCERNS.**

| expectation | stage | status |
|---|---|---|
| E8 / rank order — protective need outranks routine, limits always last | new clause (`w_floor > 0 and w_floor > min(w_ref + a_ref_final×dt, w_hi)`) | met — the branch still only raises (`max(a_ref_final, a_ref_terrain)`), caps unchanged (`protective_accel_cap_mps2`/`protective_w_cap_mps`); closes a lockout the comparison's clamping hid, confirmed on the reviewer's own late-reveal and commanded-climb cases |
| "A need must be real" / "a goal is not terrain" / "flat ground needs no avoidance" | `w_floor > 0` gate | met — a pure terrain-elevation fact that a goal step or level ground cannot produce; the existing flat-ground and goal-step tests stay green unedited (tests 3–5) |
| Review's required fix 1 ("ground avoidance locked out while `w_tf` ramps"), escalated by the reviewer to go to the user alongside a design decision | this amendment | met — mechanism confirmed, a design chosen over three rejected alternatives, a late-reveal closed-loop test added as the reviewer asked |
| U48 (floor arrest line) interaction | "Other protective triggers" table | met — explicitly checked: "a floor demand ≥ 1.0 hid a larger terrain demand. The new clause covers it" |
| Item 2(a) follower re-base interaction | Risks, "More protective time in a commanded climb" | met, narrowed — re-base now fires on terrain binds that happen more often; disclosed as unchanged mechanism, not a new one |
| U50 (break climb-after-roll-out residual, already CONCERNS in the 2026-12-01 Sortie 14 check, accepted by the user at "about 35 % / 67.5 m over a 50 m floor") interaction with the new clause | not addressed | **missing** — see Finding 1 |
| "A need must be real" for the descent-bound side (`w_floor ≤ 0`), named in Risks as still not fully met | Risks, "wants its own design... and its own backlog entry" | **deferred, untracked** — see Finding 2 |

### Findings

1. **The new clause can make terrain protection bind during exactly the regime U50's already-accepted
   residual lands in, and that combination was never measured.** Lens: grounded in / the pilot would
   see.
   - **Grounded in:** the amendment's own "Other protective triggers" row says the new clause also
     fires "after floor protection bound" — i.e. precisely the state item 3 leaves behind through
     roll-out and the held-open window (floor protection having just raised the collective near a
     low floor). The amendment's measured table has ridge/commanded-climb cases but none that first
     puts the aircraft through a break near the floor (item 3) and then into a ridge needing a climb.
   - **In the sim:** the 67.5 m / "35 % over a 50 m floor" figure the user accepted for U50 in this
     same file (2026-12-01, Sortie 14 check) was measured on the tip *without* this clause. Once this
     clause ships in the same batch (per "Implementation" above), a break that needed floor protection
     near sloped ground can now additionally pull in terrain protection where before the floor
     demand's saturation masked it — the aircraft could end up higher above the floor, for longer,
     than the number the user just agreed to.
   - **The pilot would see:** a break near rising ground that climbs further past roll-out than the
     break alone would explain, because two protective branches are now stacking in a case the plan
     disclosed each one separately for but never ran together.
   - **Suggests:** before this ships, add the closed-loop case the reviewer's fix asked for, but
     with item 3's window held open (a break at a low floor, rolling out toward a ridge), and report
     the new worst-case number against the one already given to the user for U50 — not as a new
     decision (the design itself needs none), but as the number the user should see before flying it.

2. **The disclosed descent-side gap has no tracked home.** Lens: grounded in.
   - **Grounded in:** Risks says the defect (a routine descent over ground "nearly flat but over
     U38's 5 m" binds protection for no real sink, costing 6 s in one measured case) "wants its own
     design... and its own backlog entry," but no ID is minted and no file under `body-layer/ROADMAP/`
     or `todo/` names it (checked: `grep -rl` over both trees finds nothing).
   - **Why it matters:** this is the exact failure `docs/BEHAVIOUR_ALIGNMENT.md`'s retro names —
     nothing downstream reads `alignment.md`, so a deferral recorded only in plan prose and never
     minted is dropped the moment this amendment's section stops being the newest one on file.
   - **Suggests:** `.claude/scripts/mint-id.sh BL-B` for this one before the next plan-aligner pass
     moves on; the amendment itself needs no change, only the backlog entry it already says it wants.

### Questions for the user

- **Before this ships: should the implementation batch add a closed-loop test that combines item
  3's break-hold window (a break near a low floor) with a ridge needing a climb on roll-out, and
  report the resulting worst-case height against the 67.5 m / 35 %-over-floor figure already given
  for U50?** Recommend yes — it is one more case in a batch that is already adding closed-loop
  tests, and it is the one combination of two already-accepted amendments that was never measured
  together.
- **Mint a backlog ID now for the descent-bound-side defect (Risks), so it has a tracked home
  before this section is no longer the newest one?** Recommend yes, no design decision implied.

### Answers to the terrain trigger amendment's check — 2026-12-01 (no re-check owed)

Finding 1 (the clause stacking with U50's break hold) was measured by the implementer and put to
the user: U51 keeps the height reached at the break's end even after a protective climb, U52
accepts 77-82 m after a break near a 50 m floor. Both keep the plan as written, so the check above
stands for the build. Finding 2 is filed as `[[BL-B149]]`.

## Goal check — 2026-12-03 — BL-B150, fast breaks

**Verdict:** CONCERNS

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight simulator. The
aircraft, its controls and everything below are simulated game systems; nothing here touches real
hardware.

Branch `fix/bl-b150-fast-break` at `7dff462c`. The specification is `explore-notes.md` from "BL-B150
explore — fast breaks (2026-12-03)" (**EN**) to its end, later sections winning. Also read:
`reference-flight-2026-12-03.md` (**RF**), `debug-2026-12-03-fast-break.md`, the 2026-12-03 sortie
feedback and `BL-B150.md`. The law was read only to see what today's breaks do. Where a source below
is "code", it was read at this tip and not flown. Ids are `FB` (no collision with E / BE / PE).

### Why

A break is the pilot's escape while he watches the threat and not the instruments: the aircraft leaves
its line **with its speed kept or gained**, and height is what it spends (*"In break I typically want
to maintain high speed since it is an escape manouvre"*, EN first answers). Petrovich's fast break does
the opposite: +45° of nose, 100 km/h gone, then a dive, so calling it makes the pilot take over.
Asked once more: the purpose is a break the pilot can call at 200–250 km/h, his normal combat band,
**and not have to watch**. Curing the pitch-up is the means. A build that avoids the pitch-up by
flying a slow, shallow turn, or by leaving him slow afterwards, has missed the why.

### Player expectations

Mode 1, Petrovich flying, SAU off as the law assumes. `(derived)` = from the logs, physics or this
check's reasoning, not the user's words: a question or a first cut, not a contract.

- **FB1 — No upset.** No large nose-up, no plunge after, no oscillation, left or right, over the whole
  200–280 km/h band; corrections are fine. `(derived)` first cuts from RF: the nose does not come above
  the horizon while banked, load stays at or under about 1.85 G (the user's 250 km/h breaks; 300 right,
  2.05 G, is his own over-pull and not a target). BL-B146's pitch wobble is in scope; bank overshoot is
  accepted.
- **FB2 — Fast break (entry 200+): speed is kept.** It may gain, including past 280 for a time; he
  never spends nose-up or G to take the gain off. `(derived)` first cut: no more than about 10 km/h
  under entry at any point (the user's breaks at 200 and 250: 0–1).
- **FB3 — Slow break (entry under 200): he aims for at least 200,** nose down, bought with height and
  not with a large raise, while the allowance lasts. When it runs out, height wins and he arrives slower.
- **FB4 — Height spent.** Lowest point, pull-out included, is no more than one third of the AGL height at
  the start below it. It is an allowance, not a target: `(derived)` a high break does not dive deeper
  because it may. Getting near it is handled gently.
- **FB5 — Real ground.** He keeps 100 m over the ground in a break, the terrain ahead along the curved
  path included. This is firm, in the pilot's order (FB6), and ranked under controllability.
- **FB6 — The correction, seen from the seat.** Bank eases first, to about 30°, and stays there to the
  end of that turn. Then the collective, smooth and fast rather than jerked, with stick and pedal going
  in with it. A few degrees of nose at most. Nothing reverses: no second raise after a bank that came
  back. Full collective is allowed if it is countered.
- **FB7 — It is still a break.** While height remains, the steep bank stays, and it reaches its heading
  clearly sooner than "turn right 90". Easing is for a real shortage, not routine. *(BE5, E17)*
- **FB8 — Roll-out.** The collective comes back as the bank comes off, stick leading. He flies level at
  the height he has (U51) and **holds the speed he has**, never above 280. From above 280 the return is
  slow and smooth: no nose-up, no G, no cut of collective.
- **FB9 — 280 everywhere.** In all Petrovich-controlled flight no held or desired speed is above 280 km/h
  IAS, whatever set it: spoken, stepped, carried through an unpark, **taken at hand-over**, or left by a
  break. Temporary excess is allowed.
- **FB10 — What the pilot commands wins.** A heading, speed or height spoken during a break is not lost
  at its end. *(User, 2026-11-20: "If player commands anything during a break, act on it. Latest player
  command always wins." Said of headings in mode 2; carrying it to speed and height here is
  `(derived)`, Q1.)*
- **FB11 — One held value.** After a break "speed up", "slow down" and "descend 30" step from what he is
  now flying, and a park or unpark carries that. `(derived)`
- **FB12 — Every collective change is countered, in all flight.** Climbs, level-offs, speed changes and
  hover departures too, small when slow and significant when fast. What passed on the sortie 14 card
  still passes: no new nose bob on a climb or a deceleration.
- **FB13 — Breaks in a row.** A break called the other way during a break, or straight after one, is as
  calm as a single one. `(derived)`
- **FB14 — Low breaks.** Below the height where there is anything to spend, the break is a level turn,
  steeper than an ordinary one. He does not climb to 100 m first. *(Main-loop assumption in EN, Q2.)*
- **FB15 — Nothing new to hear.** BE10 carried; the held speed changes without a word. *(Q5)*

Seen against the old break: the same roll-in and lowered collective, then one slow swing. The turn may
end shallower (30°) than it began. The height lost is larger from high up and smaller from low down than
the old fixed 100 m. He ends faster, not slower.

### Each earlier break expectation

| expectation | now | by which words |
|---|---|---|
| E5 (2026-11-20) steep, fast, 60–80°; back-cyclic and collective come in | bank figure and "collective comes in" **withdrawn** already (2026-11-28, 40° 2026-11-29); "promptly" survives in FB7 | LV-2 re-explore; *"40 degree bank in break turn is better than 30"* |
| E5 speed near entry | **changed**: kept or gained (FB2, FB3) | EN "Speed in and after" 1 and 3 |
| E5 ≤ 100 m, never below 40 m | **changed**: one third, 100 m AGL | EN "After the reference flights" 1; second round 1 |
| E17 bank stays steep, nose does not rise | **stands** while there is height; **changed** once eased (30°, a few degrees of nose) | second round 2; first answers |
| E18 about 2 G momentarily accepted | **changed**: high G *"should not happen in a turn where the aim is to maintain speed"* | "After the diagnosis" 1. No number was set |
| E19 less, smoother pull; no oscillation | **stands**, strengthened (FB1) | first answers |
| E20 height first; ≤ 100 m and ≥ 50 m AGL | **changed**: one third and 100 m; below 100 m entry see Q2 | as E5 |
| E21 ordinary heading goal, +90° / +180° | **stands** | — |
| BE1 entry: bank, pedal, collective and nose down, no rise while in budget | **stands** (bank 30 → 40° already; RF: collective held or lowered while banked at 200+, part of 250 left aside) | second round 3 allows a raise only to hold or arrest |
| BE2 speed near entry | **changed**: "250 does not become 280" **withdrawn**; "no bleed" stands; slow break aims for 200+ | EN "Speed in and after" 1, 3 |
| BE3 rotor kept | **stands** | — |
| BE4 ≤ 100 m, never below 50 m; no nose excursion | budget and floor **changed**; nose sentence **stands** (FB1) | as E5 |
| BE5 visibly faster than a turn | **stands**, at risk (finding 3) | — |
| BE6 collective up and bank off **together**, nose does not rise | **changed**: bank first, then collective; a few degrees of nose allowed; eased bank stays | *"Ease the bank first, then raise collective"*; *"stay. 30 degrees sounds good"* |
| BE7 low entry holds height, steeper than ordinary | **stands**; the line moves from about 50 to 100 m AGL | second round 1; the line for low entry is Q2 |
| BE8 level at the height reached, at the commanded speed | height **stands** (U51); speed **changed** to the speed he has | *"hold the new speed"* |
| BE9 same from 100 to 250 | **withdrawn** for speed (below 200 he accelerates); **stands** for calmness | "After the reference flights" 1 |
| BE10 nothing new to hear | **stands** | Q5 |
| PE1 collective set and held, drop shrinks with height | **stands**; its 50–150 m scale goes with the 100 m budget | — |
| PE2 collective drags stick and pedal | **stands**, strengthened: always, in all flight (FB12) | *"changes in collective always need corrective adjustmens"* |
| PE3, PE4, PE6, PE8, PE9 (not break rows) | **stand**; PE4, PE8 and PE9 are the regressions FB12 can cause | — |
| PE5 200–280 band, breaks only at 100+ | **stands** (below 100 not reopened: Q6) | — |
| PE7 no escape acceleration | **changed**: a slow break accelerates in the turn and the speed is kept. Still nothing that accelerates after the roll-out | *"hold the new speed"*; EN says where it conflicts |
| M3-E7 and U3 order: height, then speed, then turn rate | **changed**: turn rate gives to 30° before speed does | *"turn at lower rate. Ease the bank first"*; *"maintain high speed"* |
| U32, U52, the fixed 100 m | **superseded** by the third and 100 m; U52's 77–82 m over a 50 m floor needs re-measuring | — |
| U50, U51 | **stand**; U50 gives way to rank 1 (a raise may come off when the nose is running away) | root `CLAUDE.md` "Sane values" |
| Altitude tolerance, 10 %, floor too, briefly | **stands** for the after-break hold. `(derived)` it may also cover a brief dip under the 100 m line; not a reason to plan one | 2026-11-30 and 12-01 |

### How the rules rank when they compete

The notes give pieces. This is the one order that fits all of them; the rows marked `(derived)` are ours.

| rank | rule | source |
|---|---|---|
| 1 | controllable: nose rate, G, stick not at its stop, blade stall, rotor, pedal | `CLAUDE.md` "Sane values"; user 2026-11-29 |
| 2 | real ground: 100 m, entry below it Q2 | second round 1 |
| 3 | the height allowance (gentle) | one third |
| 4 | speed kept; 200+ aimed for | *"height wins and he arrives slower"* (EN question, "yes") |
| 5 | turn rate | *"turn at lower rate"* |

- The allowance is `AGL − max(2/3 AGL, 100)`: 0 m at 100, 20 at 120, 50 at 150, 67 at 200, 100 at 300,
  167 at 500, 267 at 800. Today's fixed 100 m is the 300 m row.
- 100 → 200 km/h costs about 118 m of height without spare power, 150 → 200 about 69 `(derived, energy
  arithmetic)`. So from 150–200 m AGL a slow break often ends well short of 200. That is the user's
  answer 1 working, and the card should expect it.

### Open assumptions

- **Speed held after** — serves: finding 1, Q1. Would not: whatever IAS reads at the instant the
  heading is captured.
- **Break bank** — serves: today's 40° target (48–56° peaks accepted, BL-B146), eased to 30. Would not:
  adopting the hand-flown 49–80° as a new target. RF is the reference for speed, nose and G; the user has
  not reopened the bank. His *"30 degrees sounds good"* is about the eased bank, not the entry bank.
- **Eased to 30 at every speed** — asked at 250, used everywhere. Serves: 30 everywhere (about 9.7 °/s at
  120 km/h). Would not: the current limit, which eases to 20°, an ordinary turn (code).
- **When 30° and full countered collective still cannot hold 100 m** — serves: bank comes off further,
  against real ground only (*"Not hitting the ground is priority"*). *"Not to level bank, I still want to
  turn"* is about the ordinary correction. Q4.
- **"The turn" the eased bank stays to** — serves: the break that eased it; a new command starts
  its own. Finding 7.
- **Deeper nose than the profile's −15° target** — RF: −20..−27 in fast breaks, −22..−35 in slow ones
  (−46 discarded). Serves: a bound with a named source, shrinking with the allowance because the
  pull-out must fit in it. Would not: −15 kept silently (the 200+ aim fails) or −35 at 150 m AGL.
- **Axis effects "the same in banks and climb/descend"** — the user's later words replace his earlier
  *"depending on whether the aircraft is turing of climbing/descending"*; the first bullet of EN "For the
  plan to answer" still asks for the old one and is stale. Serves: size by speed, on body axes (so a bank
  needs no separate term). Would not: taking the measured lowering-from-a-climb (no nose-up, against
  +5..+8 °/s from level) as a contradiction, or a fixed-sign lowering term. The same law in a different
  starting state gives both, as RF says. No more data is wanted (*"What more data do you need?"*). The
  card should watch lowering at the end of a break and of a climb.
- **Counter size, 150–200** — the step says 0.16–0.22, the lasting trim slope half that (RF); 0.3 was
  cut to 0.1 for an 11° overshoot on a deceleration (sortie 12). Serves: a lead that fades. Would not: a
  2–3x bigger lasting trim.
- **Entry height** — serves: the AGL he is at. Would not: the height he is told to hold, when the break is
  called mid climb or descent.

### Findings

Agreed with the main loop's facts, with two corrections. `max_ias_kmh` 280 caps the spoken goal and an
**unpark carry**, but a take with no speed spoken takes the measured IAS uncapped (code:
`v_m_at_take`, and `flight_desired`'s reseed), so a hand-over at 290 holds 290: against **FB9**. The break
writes nothing to the speed goal today; entry IAS only sizes the collective drop.

1. **Copying the "hold the height he has" pattern for speed contradicts FB8, FB10 and FB11.** Lens:
   purpose / non-obvious case.
   - Assumption: at heading capture, speed goal := the IAS then, as U51 does for height.
   - In the sim: (a) a break that lost speed (the 137 km/h case, or 250 → 235 several times over) makes
     the loss permanent and silent, which is the failure hidden, not fixed. The question the user
     answered was about *gained* speed. (b) An altitude spoken during a break is overwritten at its end
     today (code: the write is unconditional); speed would be too. (c) The law's post-break height is
     written to the law's own state only; "descend 30" steps from the pre-break value the pilot last
     commanded. Speed the same: set 100, break, flying 220, "speed up" steps from 100 and brakes.
   - The pilot would see: slow after the break, his words ignored, or "speed up" slowing him down.
   - Grounded in: *"hold the new speed"*; the 2026-11-20 "latest wins"; code.
   - Suggests: Q1's rule; the held speed is one value for all readers. (c) also exists for height now.
2. **Leaving the speed loop "as it is" makes it fight the break.** Lens: purpose.
   - Assumption: EN, "The existing speed loop is left as it is" (said of the dropped shape G).
   - In the sim: the loop holds the pre-break goal, so a nose-low gain from 250 to 285 asks for nose-up in
     the bank; and in a break a collective shortage makes the loop give up to 50 km/h and pitch the
     nose back (code: `speed_yields` includes `is_break`, from U3's order).
   - The pilot would see: the nose coming up in the turn, or deliberate slowing, in the break that must
     keep speed. Against **FB2**, **FB1** and the changed U3 order.
   - Suggests: in a break speed is a floor to keep (200 when slow, entry when fast), not a target to
     return to; the return starts at the roll-out and from above 280 is slow.
3. **An early gentle limit plus an ease that never comes back is a 30° turn every time.** Lens: purpose.
   - Assumption: the gentle limit uses a comfortable arrest, so it starts when the stopping distance is
     used up: at 13 m/s and 1 m/s² that is 86 m of a 100 m allowance (today: 23 m lost).
   - In the sim: 90° at 250 km/h is about 19 s at 30°, 13 s at 40° and 31 s in an ordinary turn. Eased after
     2–3 s, a break from 300 m AGL flies nearly all of it at 30°.
   - The pilot would see: a brief steep bank and then a shallow turn, every break. Against **FB7**.
   - Grounded in: *"stay. 30 degrees sounds good"*, about a correction; *"turn rate is prioritized"*;
     EN "where the gentle height limit starts to act, so it is not a wall".
   - Suggests: an ordinary 90° from 300 m AGL up does not ease at all; the recipe shrinks for a small
     allowance from the start (PE1) rather than being cut short.
4. **"One third of AGL" measured as AGL is wrong over slopes.** Lens: world truth.
   - Assumption: lowest AGL against entry AGL (today's line is AGL, code).
   - In the sim: rising ground eats the "loss" without him sinking, so bank eases for nothing. Falling
     ground hides it: off a 200 m ridge at 120 m AGL he sinks past the third and the reading still rises.
   - The pilot would see: an early shallow turn over a rise; a much deeper break off a ridge.
   - Suggests: the third is taken from AGL once, at the start; what is spent is his own height change;
     only the 100 m (below and ahead) is AGL. Q3. Against **FB4**.
5. **The 100 m line, done as today's protection, is the second raise again at 100–150 m AGL.** Lens:
   non-obvious case / envelope.
   - Assumption: the firm line gets the existing 5 m/s² protection and fires on the stopping distance.
   - In the sim: a break at 105 m AGL sinks 3 m/s in the roll-in, the stopping distance is 5 m, and
     protection raises the collective hard in the bank at speed: the ingredients of the upset, in the
     one place with no height to recover. At 99 m the line is 50 m and nothing happens, so a metre at
     entry changes the whole break. Rising ground in a break entered at 120 does the same as a climb demand.
   - The pilot would see: a calm break at 95 m and a lurch at 105 m. Against **FB1**, **FB6**, **FB14**.
   - Suggests: continuous through 100 m (the recipe fades to the level turn as AGL goes 150 → 100), and the
     firm arrest obeys FB6's order and rank 1.
6. **"Always" is all flight, and that is the risk to what already passes.** Lens: purpose.
   - In scope by the user's words (*"changes in collective always need corrective adjustmens"*; EN "not
     only when protection acts"; FB12). Not a question.
   - Assumption: one gain rise fixes breaks. In the sim it reaches every climb and deceleration, and the
     lowering sign differs (RF: from level at 150+ it pitches **up**, where today's term adds aft stick).
   - Suggests: its own stage and its own card rows, so a bad flight has one cause, and the sortie 12
     deceleration and sortie 14 climb rows re-flown.
7. **A reversed or repeated break can rebuild the second raise.** Lens: non-obvious case; user's normal
   use.
   - In the sim: "break left", eased, collective raised to 0.35; then "break right" mid-turn. A new break
     gets a fresh third and the full bank target with the collective already raised. That is the bank
     coming back, which was the cause (debug section 3). A chain also spends a third of what is left each
     time: 300 → 200 → 133 → 100.
   - The pilot would see: the upset, on the evasive S-turn. Against **FB13**.
   - Suggests: the plan states it as a case and tests it. The chain itself is fine: 100 m bounds it.

Vignette walked: 100 km/h at 150 m AGL, break left toward a valley side. Allowance 50 m, so no more than
about 150 km/h from height alone `(derived)`. Nose-down with the pull-out counted, 30° bank, terrain ahead
cutting in. He arrives around 140–160, holds that (FB8), and says nothing. Right by the user's answers.
The pilot who expected 200 would see a break that did not accelerate, so the card must say so.

### Already answered — do not ask again

- Cap or ceiling on collective in a break: none (second round 3). Eased bank returning: no (second round 2).
- Height or speed first after an upset: dropped (after diagnosis 1). More data: no (after reference 2).
- Whether the counter is for all flight: *"always"*. Whether the pedal stays ball-centred: 2026-11-28, 5.
- Height kept after the break: U51. Climb back to the pre-break height: no.
- Gain in a fast break: *"those are fine"*. Over 280 for a time: allowed, *"smoothly (slowly) return"*.

### Questions for the user (ranked)

1. After a break he holds the speed he has. If he ended **slower** than the speed set before, go back to
   the set one? And does a speed you say during the break win? (Suggest: hold the faster of "set before"
   and "has", up to 280; a speed or height you say during the break wins, started at roll-out so he does
   not slow in the bank. *"hold the new speed"* was asked about a gain.)
2. Entry between 100 and 150 m AGL: spend only down to 100. Entry below 100: no climb to 100, a level,
   steeper turn, protected by 50 m or the lower height you commanded. Right? (Suggest: yes, changing
   smoothly through 100 so a metre at entry does not matter.)
3. Over sloping ground: is the third taken once, from the AGL at the start, and then counted as height he
   himself loses, with the 100 m measured to the ground under and ahead? (Suggest: yes.)
4. If 30° of bank and full collective are not enough to keep 100 m, may the bank come off further?
   (Suggest: yes, against real ground only.)
5. The speed he now holds was not one you commanded. Does he say it? (Suggest: no, as the height is not;
   you can ask or command.)
6. A slow break with no height to spend (100 km/h at 80 m AGL): does he still push for 200 on engine power
   while holding height, or turn at about the speed he has? And below 100 km/h, as today? (Suggest: what
   power gives while the height holds, no more; below 100 as today.)
7. From 800 m AGL the third is 267 m; you had said 200 *"is getting to be quite a lot"*. Plain third, or
   at most 200? (Suggest: plain third, since you lost 254 and 266 m in your own 250 breaks; he does not
   spend it unless the turn needs it.)

### Answers (user, 2026-12-03)

Q1 *"hold whatever we end up, I can always command a new speed"*. Q2 *"yes."* Q4 *"yes, urgent terrain
avoidance wins always"*. Q3, Q5, Q6, Q7: the suggested answers were stated to the user as assumptions and not
objected to. Details: `explore-notes.md`, "Goal-check questions".

## Plan check — 2026-12-03 — BL-B150 (fast breaks)

**Verdict:** CONCERNS

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the Mi-24P and its controls are simulated. Checked at `fix/bl-b150-fast-break`
(d532a84b7daab79c48ee1dc230583441112e55c9) against GC (Goal check — 2026-12-03 — BL-B150) and EN to
its end. The plan carries its own exhaustive "Each expectation and finding, traced" table and
"Co-moving Fields" state table — unusually thorough self-checking, confirmed below rather than
re-derived line for line.

| expectation | stage | status |
|---|---|---|
| FB1 no upset | Stages 1, 2; 3.3; 3.8 | met |
| FB2 fast break keeps/gains speed, no nose-up/G to shed a gain | 3.7 | met |
| FB3 slow break aims for 200+ | 3.7 | met |
| FB4 one third, gentle | 3.1, 3.2 | met |
| FB5 100 m, curved path | 3.1, 3.4, Stage 4 | met |
| FB6 bank-then-lever correction | 3.3, 3.4, Stage 1 | met |
| FB7 still a break (steep bank most of it) | 3.2, 3.2a | met, arithmetic self-corrected in-plan |
| FB8 roll-out: level, holds speed he has | 3.8, Stage 5 | met |
| FB9 280 everywhere | Stage 5 | met (closes the take-at-290 gap GC itself found) |
| FB10 pilot's command wins, from roll-out | 3.8 edges, Stage 5, U57 | met, narrowed — see finding 2 |
| FB11 one held value, every reader | Stage 5 | met |
| FB12 every lever change countered, all flight | Stage 1 | met |
| FB13 breaks in a row stay calm | 3.6 | met |
| FB14 low breaks: level, steeper, no climb-to-100 first | 3.2, 3.5 | met |
| FB15 nothing new to hear | Stage 5 | met |
| findings 1–7 (GC) | Stages 1, 2, 3.1–3.7 as listed in the plan's own table | met |
| U54–U58 | 3.2–3.4, Stage 1, 3.8/Stage 5 | met, as decided |
| U59 (smaller roll-in drop at 250) | 3.2a | met; plan states its own effect may be small — see finding 3 |
| U55 (nose bound, −25°..−15° by height) | 3.7 | contradicted — see finding 1 |
| "eased bank 30° at every entry speed" (GC open assumption) | 3.3, `break_eased_bank_deg` | missing — never put to the user; see finding 2 |

### Findings

1. **U55 was answered once ("ok"), then silently revised by the plan from a different remark.**
   Lens: non-obvious case / consent.
   - Assumption: the plan treats *"At 250 km/h, there's no need to accelerate, we're fast
     already"* — said about speed, in the "Roll-in drop and speed at 250" exchange — as if it also
     answered "how deep may the nose go" at 200+ km/h, and uses it to overturn the already-decided
     U55 (recommended −25° fading to −15°, accepted with a plain *"ok"*) down to a flat −15° for
     every entry at 200 km/h and above. The plan's own heading says so: *"U55 — DECIDED (\"ok\"),
     then REVISED 2026-12-03... The decision as reviewed stays below for the record."*
   - In the sim: the two bounds are not the same thing. A deeper nose at 200–250 km/h was the
     user's own measured technique (RF: −20 to −27° in his fast breaks) and the mechanism U55
     exists to bound. Reasoning backward from "no need to seek speed" to "therefore no need to go
     below −15°" assumes depth of nose and seeking of speed always move together; FB7's bank-time
     arithmetic and the roll-in drop (3.2a) already show the plan treating related-but-distinct
     numbers as separable elsewhere.
   - The pilot would see: a 250 km/h break bounded a full 10° shallower than the −25° he was told
     would apply, decided from a remark he made about something else, never asked back.
   - Grounded in: plan.md "3.7", "Decisions Requiring User Input" U55; EN "Roll-in drop and speed
     at 250" has no sentence about nose depth.
   - Suggests: ask, rather than infer — U55's own quoted recommendation already explained why −25°
     was wanted (a slow break needs height for speed below 200; a fast one does not), so the
     question is narrow: does "no need to accelerate at 250" also mean "no need to go below −15°"
     there, or does the −25° allowance still cover a fast break that is *not* seeking speed (just
     flying it steeper on the height it has)?
2. **"30° at every speed" was flagged by the goal check as open and never closed, then shipped as
   if the user had said so.** Lens: consent / traceability.
   - GC's own "Open assumptions" lists it by name: *"Eased to 30 at every speed — asked at 250,
     used everywhere... Would not: the current limit, which eases to 20°, an ordinary turn
     (code)."* It is not among GC's seven ranked Questions, so it was never put to the user and
     never answered — unlike Q1–Q7, which were either answered directly or stated as assumptions
     the user did not object to.
   - In the sim: `break_eased_bank_deg` = 30 is a single, speed-independent constant (plan.md
     3.3's tuning table cites "user" as its source). At 120 km/h a 30° ease is a much smaller
     relative cut from the 40° entry bank than at 250 km/h, and the ordinary-turn cap it departs
     from is 20°, not something between — the regime GC flagged as untested.
   - The pilot would see, if 30° turns out wrong at low speed: an ease that is too shallow (slow,
     tight-radius break) or too steep (loses the "calmer turn" FB6 asks for) outside the one speed
     actually discussed.
   - Grounded in: GC "Open assumptions"; plan.md 3.3, the tuning table row `break_eased_bank_deg`.
   - This also touches FB10/U57's edge choice (plan's own Risks already asks the user back if B10
     fails) — a smaller finding, not raised separately since the plan already discloses it and
     names its fallback (edge 3).
3. **Disclosed honestly, not a defect:** U59's own text says the smaller roll-in drop "may change
   little" because the bank, not the lever, accounts for most of the measured sink (3.2a). The
   plan ships it anyway with a named off-value and a card row (B1) that can send the constant back
   to 1.0 or 0 without touching anything else. No action needed; recorded so this check does not
   re-flag it as a hidden gap.

### Stage-alone check (per the dispatch instructions)

- **Card A (Stage 1 alone).** Deliberately excludes breaks above 200 km/h (row A6: "150 and 200
  only... not the fix yet"). Stage 1's change at these speeds is a forward-stick *lead* on raises
  (replacing a term that today zeroes the counter on a low nose) and removes the lowering's
  mirrored aft-stick term that RF shows is the wrong sign at 150+ km/h. Both changes point the
  same way the defect needs correcting, not the other way, and Stage 1's own test list keeps every
  passing case green (250→150/150→250, the power-limited climb, the level-off, hover, low-speed
  yaw, bit-exact at take). Flying Card A alone does not create a worse state than today's.
- **Card B (Stage 2 added).** The one case Stage 1 alone could have made worse — a raise with no
  Stage 2 nose-rate bound, at the fast-break speeds Card A excludes — is exactly what Card A
  withholds. No gap between what Card A tests and what Stage 1 alone could break.

### Questions for the user (ranked)

1. **U55 (nose bound):** does "no need to accelerate at 250" also mean −15° is the bound for every
   200+ km/h entry, or does the −25° allowance (sized for exactly the depth you flew, RF) still
   apply to a fast break that is not seeking speed, just descending on the height it has? (Suggest:
   ask directly; do not ship the −15° generalisation on an inference from a remark about speed.)
2. **Eased bank at low speed:** is 30° the right ease at every entry speed, or only confirmed at
   250 (where you said "sounds good")? The code's own ordinary-turn cap is 20°, not 30, so a 120
   km/h break eases to something between its own 40° entry and a shallower regime nobody has
   flown. (Suggest: fly B2's 200 km/h row as the first check below 250, and treat 30° as a first
   cut pending it, not a settled constant.)

## Whole-plan check — 2026-12-03 — BL-B150 against the sections it revises

**Verdict:** ALIGNED

Four `REVISED 2026-12-03` pointers and one `superseded` pointer hand specific earlier mechanisms to
BL-B150: "A. Set-and-hold break collective" (Stage 3), "B. Collective → stick/pedal feed-forward"
(Stages 1, 6), "3. Pitch on deceleration" (Stage 1), "Item 3 — break hold against floor protection"
(Stages 2, 3), and U52 (Stage 3). This is the shape the BL-16 retro warned about — two sound
amendments composing badly — so each is checked for what it changes about an earlier decision's
*meaning*, not just whether it compiles.

| BL-B150 piece | earlier decision/mechanism it touches | meaning changed in flight? | finding |
|---|---|---|---|
| Stage 1 (stick-counter rebuild) | "Pitch on deceleration" cause-C fix, `stick_ff_oppose_err_deg` | Yes — the drop-on-error rule that protected the sortie 12 250→150 deceleration is removed outright | none: Stage 1's own test list re-asserts 250→150/150→250 stay calm (the same case the fix was for), and the "stays" part of the new table is explicitly set to the value sortie 12's fix converged on |
| Stage 2(b) nose guard (new rank-1) | U50's one-way window; the established-sink floor fix; "Needed means needed" / "Sane values, always" rank order (2026-11-29) | Yes — a new mechanism can now lower the lever *through* the one-way window and through protective (floor/firm-line) demand | consistent, not accidental: the plan states the guard's shortfall is handed to the bank-ease (3.4, "the bank comes off further"), which is rank 2's own fallback, not a silent override. This is "Sane values, always" applied correctly — controllability (rank 1) outranking real ground (rank 2) — rather than the Nov-29 shape (a routine goal disguised as protective input) |
| Stage 3 (allowance vs firm line) | "Ground avoidance is ground avoidance" (U21 revised): routine altitude-hold vs protective ground-avoidance use different authority and different inputs | No — Stage 3 explicitly keeps the split: the allowance (routine, `alt_accel_cap`) and the firm line (protective, up to 5 m/s², with U48's dip) are two separate lines with separate authorities (3.1 table), the same shape U21's fix established. The plan even states which of the two a given height reference belongs to | none; the hard-won distinction is reused, not collapsed |
| Stage 3.7 (speed as a floor in a break) | U3's order (height, then speed, then turn rate); PE7 "no escape acceleration"; `speed_yields` `is_break` | Yes, for breaks specifically — turn rate now gives before speed inside a break | user-directed and stated as such (*"turn at lower rate... maintain high speed"*); `speed_yields` no longer includes a break, so the change is a removal of a case, not a new conditional fighting the old one |
| Stage 5 (one held speed/height, 280 at take) | FB9 / the goal check's own finding that `v_m_at_take` holds an uncapped hand-over speed | No new risk — this closes a contradiction GC itself found between the existing code and FB9, rather than opening one | none |

No composite failure of the BL-16 shape (a routine quantity read as protective input, or a cap
silently removed from under something that then fires on a routine case) was found: every place a
rank-1/rank-2/rank-3 boundary is crossed, the plan names which side the quantity is on and keeps the
boundary (the allowance/firm-line split; the nose guard's shortfall routed through the existing
bank-give rather than invented fresh). The two open items from the per-amendment check above (U55's
unconfirmed nose-bound revision; the un-asked "30° at every speed") are parameter-confirmation gaps,
not a mechanism-interaction defect — they do not change what any of the five rows above do to each
other.

**"Sane values, always" check (root `CLAUDE.md`).** Every new protective-side bound in this plan is
sourced to a measurement or a stated first cut (the tuning table), and the plan's own rank-ordering
diagram puts aircraft limits/controllability above the real-ground line above the gentle allowance
— the order root `CLAUDE.md` requires. The one new uncapped-by-construction authority (Stage 2's
rank-1 nose guard) is a *restraint*, not a demand: it can only hold or lower the lever, never ask
for more, so it cannot recreate the Nov-29 shape (an unbounded demand dressed as protective) from
the inside.

### Answers (user, 2026-12-03)

Q1 (nose bound, −15° at 200 and above or −25° everywhere): *"1 - A"*, −15° at 200 and above. Q2 (30° eased bank at
every speed as a first cut, judged at 150 and 200 on Card B): *"2 - ok"*. U57's edge, 1–2 s into the roll-out:
*"3 - ok"*. The concerns are settled; the plan carries the changes.

## Plan check — 2026-12-03 — "Stage 2 (a) amended", U60/U61

**Verdict:** ALIGNED

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the Mi-24P, its controls and its flight law are simulated. Branch `fix/bl-b150-fast-break`,
merged to `157fd1ed` for this check. Checked against GC (Goal check — 2026-12-03 — BL-B150, FB1–FB15)
and the earlier plan check's own table (U55 above is not reopened here). Inputs beyond `plan.md`:
`implementation-bl-b150-s2.md` ("Where the plan was wrong", items 1–6), the 2026-11-30 sortie
feedback ("initial pitch up is too strong", line 368 — the remark U56 was answered against), and
`.claude/agent-memory/implementer/feedback_clamped_p_error_is_not_a_rate_limit.md`.

Scope: Stage 2 was built (all-flight nose-up-rate bound, U56 "yes") before its own replay against
the flown traces showed the premise wrong (silent-in-passed-flights was false; "6 °/s asked" ≈
2–2.5 °/s flown). "Stage 2 (a) amended" is the design fix: the bound is now weighted by Stage 1's
own `stick_lead` (near-zero outside a lever raise) with a release while the nose falls, and reopens
U56 as **U60** rather than silently revising it — unlike the U55 case this project's own memory
already flags (`project_bl_b150_decided_question_silently_revised.md`), this reopening names the
old decision, keeps its text "for the record," and asks a new, narrower question under a new
number. U61 is new (which toy-plant fixture a changed unit test keeps).

| expectation | stage | status |
|---|---|---|
| FB1 no upset (nose-up rate bound at the raise) | Stage 2(a) amended | met — the three upset raises (s15a 178.0/247.7, s14c 132.4) are all raise-linked, so the raise-weighted bound (option 4/5) still cuts about 67–72 % of what the built all-flight bound cut there (−0.07/−0.13/−0.08 vs −0.10/−0.18/−0.12) |
| FB1 (guard, rank 1) | Stage 2(b), unchanged | met — plan states (b) "stands as built"; the amendment only widens when (a)'s stick clause can light, never earlier, so the guard's own thresholds (10/13 °/s, −0.5/−0.8 stick) are untouched |
| FB12 every lever change countered, all flight | Stage 1, unchanged; Stage 2(a) only reads `stick_lead` | met — Co-moving fields note `stick_lead` "gains readers, not writers"; no new write site |
| FB6 bank-then-lever correction, "a few degrees of nose at most" | 3.4, 3.7 via Stage 2(a) | met — both cite Stage 2(a) unchanged for the rank-2 ease and the post-floor return; amendment text revises only the figure (6 °/s asked, not 6 °/s achieved), not the mechanism cited |
| U56's second half (deceleration from 200+ starting "a little gentler") | reopened as U60 | open, correctly tracked — U60 is a new, numbered, ranked decision with a recommendation and a named test (Card A row A1) that will confirm or reopen it, not a silent drop |
| sortie-12 "initial pitch up too strong" (the remark U56 was originally answered against) | U60 option A (recommended) leaves it unaddressed outside a raise; option B restores a trimmed version | disclosed, not hidden — the plan's own "why" for option A says so in the same breath it recommends it, and names Card A's unflown A1 row as the check |

### Findings

1. **U60 and U61 are each fairly put, with one asymmetry worth naming.** Lens: consent /
   traceability.
   - U60: premise is now correct (both of U56's wrong statements are named and corrected: the
     bound's real-world incidence rate, and the asked-vs-achieved rate gap). Options A/B/C span
     the real space (none outside a raise / a mild all-flight ceiling layered on top / the built
     all-flight bound), each stated in terms a pilot reads directly (when a slow-down starts, how
     much later, what row it would re-touch). Grounded in `implementation-bl-b150-s2.md` findings
     1–2 and the measured-ratio table in "Stage 2 (a) amended".
   - U61: premise and options are clear, but the question is not a cockpit-behaviour question at
     all — it is which toy-plant coupling one regression test keeps, with zero path to anything
     the pilot would see. Root `CLAUDE.md`'s escalation rules ("pick one and proceed" for a local,
     reversible, non-product-affecting choice) would normally settle this without the user. Not a
     plan-alignment defect — U61 does not misrepresent anything or touch an FB — but it is a
     decision that did not need the pilot's domain knowledge to answer, unlike U60.
   - Suggests: answer U61 as recommended without further discussion; U60 is the one worth the
     user's attention, and the plan already frames it that way (it is listed first, with the
     longer rationale).
2. **The amendment correctly avoids the U55 shape it has a standing memory entry for.** Lens:
   consent.
   - In the prior plan check, U55 was silently revised from a remark made in a different exchange
     about a different thing (speed-seeking, not nose depth) — logged in
     `project_bl_b150_decided_question_silently_revised.md`. Here, U56's premise is found wrong by
     the implementer's own replay (not inferred from an unrelated remark), and the plan reopens it
     under a fresh number (U60) with the old decision kept "for the record" rather than quietly
     overwriting U56's text. No action needed; recorded so the earlier memory does not read as a
     standing pattern that repeated.

### Questions for the user

None beyond the plan's own U60 and U61, which are correctly posed. If the user wants to answer them
now rather than waiting for Card A's A1 row, option A (U60) and "yes" (U61) are this check's own
reading of the better default, matching the plan's recommendation.

## Plan check — 2026-12-03 — BL-B150 simple break

**Verdict:** CONCERNS

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the Mi-24P, its controls and its flight law are simulated game systems. Checked at
`fix/bl-b150-fast-break` (`662aa867`), "BL-B150 — simple break (2026-12-03)" section of `plan.md`
(replaces Stages 2–6 of the withdrawn fast-break design; Stage 1 stays, already merged).

The frame is **not** the FB1–FB15 goal check above (written for the withdrawn design, and the plan
itself says so). The why is the user's own two messages, `docs/acceptance/2026-12-03-sortie-
feedback.md`, "Step back" and "Simple break, and what the law must be" — plus one earlier answer in
the same document that was never withdrawn ("Third follow-up", real-ground bank). No fresh goal
check was written for this section; this check reconstructs expectations from those quotes rather
than re-deriving a why the user has not been asked to restate.

| expectation | stage | status |
|---|---|---|
| E1 — a break is not a different rule set, just a faster turn with acceleration when needed | Goal, section 1, removal list | met — three ordinary goals (heading, height, speed) through the ordinary law; only the bank cap and roll-in rate stay break-specific |
| E2 — 40° bank, acceleration to 200 km/h, "if not able to maintain, bank gives first" | section 1 (goals), section 2 (order) | met, with a disclosed exception — see finding 1 |
| E3 — apart from terrain and aircraft-limit avoidance, the ordinary law covers everything (no special-case rules, deterministic, no overlapping rule interaction) | removal list, section 4 | met — no new limiter, no nose guard, no collective ceiling; pitch-up left to the ordinary law and Stage 1's counter |
| E4 — the law must not let the aircraft reach violent attitude change / extreme attitude (prevention in scope, recovery out of scope) | section 5 | met, unverified above 200 km/h in a level bank — the plan says so itself; see finding 2 |
| E5 — a collective change always carries its own cyclic/pedal correction, sized by speed and manoeuvre, from the law itself | section 5, Stage 1 (kept) | met, same unverified band as E4 |
| E6 — against real ground, urgent terrain avoidance wins always and the bank may come off further, even to level (sortie-feedback.md, "Third follow-up", answer 3: *"yes, urgent terrain avoidance wins always"*) | section 4 ("the ordinary protection eases the bank through the same `phi_scale`") | **contradicted** — see finding 3 |

### Findings

1. **"Bank gives first" is not strict in the band the plan itself names, and the margin at the
   speed that matters is an estimate, not a measurement.** Lens: purpose / non-obvious case.
   - Assumption (plan's own, section 2): the power-share acceleration ease can start at collective
     0.8, before the bank ease (`phi_scale`) starts at a shortfall. The plan accepts this because
     its own estimate for a 150 → 200 break lands at about 0.55, "under the band" — so in that one
     case the order the user asked for still holds in practice, by margin, not by construction.
   - In the sim: section 5's own estimate for a level 250 km/h break puts the collective at
     "about +0.2 to +0.4, ending near 0.55–0.75" — the top of that range sits close to the same
     0.8 line, and section 5 says plainly "collective in a level bank was not flown, so this is an
     estimate." A break that runs a little hotter than the estimate (headwind, a slightly deeper
     bank overshoot — "accepted" at 48–56° per the same section) crosses into the band where the
     user's own rule ("bank gives first") can be read backwards: the acceleration eases before the
     bank does.
   - The pilot would see: at 250 km/h and above, a break that slows down a little while still
     holding 40° of bank, instead of the bank easing first as asked.
   - Grounded in: plan.md section 2 ("the order is not strict... the estimate below puts a 150 →
     200 break at about 0.55, under the band") and section 5's own figures.
   - Suggests: not a reason to hold the plan — it is disclosed, and the card's row 6 (250 km/h) is
     exactly the row that would show it. Worth asking the user whether "bank gives first" should be
     made strict (one more break-only comparison, the cost the plan already weighed and declined)
     if row 6 shows the acceleration easing ahead of the bank, rather than treating it as "watch and
     see" after the fact.
2. **The card does not fly the combination the "why" names as the point of a break.** Lens:
   purpose.
   - Assumption: the goal check's own why (not re-derived here, read from the file) is that a
     break is the pilot's escape while watching the threat, at his normal combat band of
     200–250 km/h, and the first explore answer that is the frame for this section says the same
     thing a different way: *"In break I typically want to maintain high speed since it is an
     escape manouvre."* Section 5's own risk list names "low and fast" as where the raise can
     still be sharp (terrain protection re-engaging the 1.1/s rate it was built to avoid).
   - In the sim: the card (section 7) flies 250 km/h only at 300 m or more (row 6); the two low
     rows (4, 5) are 150 and 200 only. "Not on the card: a low break at 250, and 280 and above" is
     the plan's own line.
   - The pilot would see, if row 6 passes and they then fly a break low at 250 for real: a result
     nobody has watched, in the one place section 5 itself flags as the remaining way to reach the
     old upset's ingredients (collective raised hard while banked at speed).
   - Grounded in: plan.md section 5, section 7 and its own "Not on the card" line.
   - Suggests: ask the user whether to add a low-250 row to the card before calling the simple
     break flight-ready, or accept the gap for this "simple version now, refine later" pass — the
     plan's own words for the whole section — and flight-card it as `#needs-flight` with the gap
     named.
3. **The answer that lets the bank come off to level against real ground is not delivered, and
   the plan does not say so.** Lens: world truth / consent.
   - The user was asked, and answered, outside the withdrawn FB1–FB15 design: *"If 30° of bank and
     full collective are not enough to keep 100 m, may the bank come off further? ... 3 - yes,
     urgent terrain avoidance wins always"* (sortie-feedback.md, "Third follow-up"). That answer
     was never reopened by "Step back" or "Simple break" — both are about removing break-only
     *rules*, not about what terrain protection may do to the bank.
   - In the sim: section 4 names one mechanism for easing the bank against real ground — "the same
     `phi_scale` when the collective runs short" — and section 2 gives `phi_scale`'s floor:
     `law_clamp(1 - k_phi_give × excess, phi_ff_min_scale, 1.0)`, `phi_ff_min_scale = 0.3`
     (`flight_profile.lua:218`, unconditional — not a terrain-specific value). Read in
     `flight_control.lua` (lines 3714–3718, confirmed at the merged tip): `excess` can grow without
     bound, but the clamp's floor cannot — `phi_scale` never goes below 0.3, so the bank never eases
     past about 30 % of its target (about 12° at a 40° entry, not 0°). No other mechanism in this
     section, or in the M3 terrain floor/look-ahead it leaves unchanged, drives bank toward level;
     `law_bank_target_limit_deg` (kept, section 3) is a ceiling on the bank *target*, not a floor on
     how far the ease may go.
   - The pilot would see: calling "urgent terrain avoidance wins always" over a turn and getting a
     break that holds roughly a third of its bank no matter how close the ground is, never the
     level attitude they were told would be available as the last resort.
   - Grounded in: `docs/acceptance/2026-12-03-sortie-feedback.md`, "Third follow-up" answer 3;
     `plan.md` sections 2 and 4; `flight_profile.lua:218`; `flight_control.lua:3714–3718`.
   - Suggests: either the user is asked whether a 12°-ish floor against real ground is acceptable
     for this "simple version now" (it may well be, given "refine later" and the rest of this
     section's deliberate restraint), or the plan names a terrain-only exception to
     `phi_ff_min_scale`'s floor, as a stated, bounded addition rather than a silent gap. This is the
     one place in the section where a settled, unwithdrawn answer and the chosen mechanism point in
     different directions without the plan saying so — everywhere else (U55/U57/the collective-0.8
     band/the hover departure/the untested low-250 row) the plan names the gap itself.

### Questions for the user

1. Section 2 admits "bank gives first" is not strict between collective 0.8 and the stop, with the
   250 km/h case closest to that band and unflown. If the card's row 6 (250 km/h) shows the
   acceleration easing before the bank does, should "bank gives first" be made strict there (one
   more break-only site), or is the current estimate-based margin acceptable for this pass?
2. Is a 250 km/h break flown low acceptable to leave off this card, given section 5 names it as the
   one place the old upset's ingredients can still occur? If left off, this plan's card rows should
   be flagged `#needs-flight` with that gap named, not called complete once rows 1–8 pass.
3. "Urgent terrain avoidance wins always, may bank come off to level" was answered yes and never
   withdrawn, but the mechanism this plan keeps (`phi_scale`, floored at 0.3, about 12° at 40°)
   cannot reach level against real ground. Is a ~12° floor acceptable for this simple version, or
   does real-ground protection need its own, lower (or zero) floor on the bank ease — stated and
   bounded, not inherited unchanged from the collective-shortage case it was built for?

### Settled by the main loop (2026-12-03), before the build

- **Question 1 and 2** (the 0.8 band; no low break at 250 on the card): both were in the message the user answered with
  *"OK to build break"*. Accepted for this version: the 0.8 band is watched on row 6, and a low break at 250
  stays off the card.
- **Question 3** (bank never below 0.3 of its target, about 12 degrees of 40, against real ground): the floor
  (`phi_ff_min_scale` 0.3) is on `main` today and is not changed by this plan. At 12 degrees the turn takes 2 % of the
  lift (1/cos 12 = 1.022), so taking the last 12 degrees off adds very little lift. Not changed in this
  version; reported to the user, who can ask for it. *"yes, urgent terrain avoidance wins always"* is met to that extent.
