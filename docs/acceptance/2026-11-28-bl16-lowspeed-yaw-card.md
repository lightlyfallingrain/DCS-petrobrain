# BL-16 low-speed yaw authority amendment — flight card (2026-11-28)

Video game context: Petrobrain, DCS World Mi-24P add-on — "pedal", "hover" below are simulated
cockpit systems in a game. Rows from `plans/flight-lift-vector/plan.md`, "Low-speed yaw authority
amendment", "Flight card".

- **Branch:** `feature/bl16-lift-vector-law` — repo root: `git checkout feature/bl16-lift-vector-law && git pull`.
- SAU off per M4; stops off per the built sequence.
- Deploy the usual redeploy (`Export.lua`'s own `Petrobrain/flight_control.lua`/`flight_profile.lua`
  modules, same files as the earlier M3/LV-3 cards).
- **Not flown/reviewed yet** — this implementation pass built the production code and the toy-plant
  test suite only; no sortie has flown it. Treat the whole card as untested.

| # | Do | Expect | Record |
|---|---|---|---|
| 1 | From 160 km/h, "speed 50," hold heading, 30 s | sideslip (trace `aoss`) stays small; pedal moves within 1–2 s of any nose deviation; no backward overshoot | Peak sideslip? Pedal lag? |
| 2 **prize** | Hold a hover heading change into a stiff crosswind or a deliberate right turn until `fc_pedal_binding = true` | `fc_pedal_ceiling_positive` settles near the probe's own 0.678 within a few seconds; does **not** drift while flying ordinarily unpinned | Settled ceiling value? Drift when unpinned? |
| 3 | "Speed 0" at 50 m AGL with the same disturbance as row 1 | "Unable to maintain hover." spoken once; forward acceleration toward ~60 km/h bounded by the terrain grid — note how close it gets to anything ahead (accepted-risk edge case, not pass/fail) | Spoken once? Distance to obstacle? |
| 4 | Repeat row 3 at 300 m AGL | collective eases and height sags a little; no acceleration at all (confirms the margin trigger, not the speed-up, fires first) | Height sag? Any speed-up? |
| 5 | Commanded 90° right turn at hover under a margin-starved pedal | visibly slows, completes (never pins) | Slowed? Completed? |
| 6 | Hand back controls while Petrovich uses more pedal than the stops-on cap allows | Finding 5's accepted risk — not fixed, only confirmed; note how it actually feels | Yaw kick at hand-back? |

Bring back: answers, `aircraft_layer_flight_trace.log` (new fields: `p_ceil+`, `p_ceil-`,
`pedal_total`, `pedal_binding`, `a_ref_pedal`), `aircraft_layer_debug.log`, body-layer logs
(watch for "Unable to maintain hover." in the speech log).

Known risks going in (from the plan): the left-pedal ceiling seed (−0.678) is unmeasured and
symmetric-guessed; `pedal_ceiling_ease_accel_mps2` (0.5) and `pedal_recovery_speed_kmh` (60.0)
are first-cut numbers; a terrain-vs-pedal conflict is an accepted edge case (terrain wins,
pedal pins); E1/E2 (decel pitch shape, no run-through) are a tested-as-byproduct hypothesis,
not a separately built mechanism — row 1 above is also the check for that.

**Added after toy-plant testing (2026-11-28, same day):** a closed-loop toy-plant test found
that `pedal_binding`'s own exit (height crosses `F_eff + pedal_no_height_margin_m`) does not
account for the sink rate already built up during the ease — the real aircraft can carry on
sinking well past the floor before the ordinary shaper arrests it. Row 4 is **also now the
check for this**: watch `aircraft_layer_flight_trace.log`'s `w_ref`/radar AGL closely right
at the moment `pedal_binding` flips back to false, not just whether height "sags a little."
If AGL keeps falling meaningfully after `pedal_binding` clears, that confirms the toy-plant
finding in the real aircraft — flag it, do not treat a small further sag as expected.

**Closed by "floor protection — needed means needed" (2026-11-28, `plans/flight-lift-vector/
plan.md`), implemented after this card was written.** A new mechanism, `floor_binding`,
is evaluated at the same combination point as `terrain_binding`/`pedal_binding` — including
the exact frame `pedal_binding`'s own candidate gate turns itself off — and demands the
needed (uncapped) vertical acceleration to arrest whatever sink the ease produced, before it
is handed unarrested to the ordinary shaper. Toy-plant measurement (both the 55 m and the new
80 m entry row 4 names above): min height now ~39.9 m, a sub-decimetre residual, against the
~-24 m (80 m entry) / +3.5 m (55 m entry) crossings the unfixed mechanism produced. The trace
now also carries `floor_binding` (new field) — watch it alongside `pedal_binding` at the exact
frame the ease exits; `floor_binding` going true there, briefly, is the expected signature of
the fix actually engaging, not a defect. If AGL still sags meaningfully below 40 m despite
`floor_binding` showing true, that is new information the toy plant did not predict — flag it.
