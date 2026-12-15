# BL-16 mode 1 lift-vector control law, stage 1 (no SAU): plan

Architect pass, 2026-11-20; **amended the same day** with the user's answers to U1–U7
(`explore-notes.md`, "Answers to the plan's U1–U7"). Branch `feature/bl16-lift-vector-law` (tip
`2c42e2f9`); the law is built **on top of desired-state Stage 3** (`feature/bl16-desired-state-s34`,
tip `f0a3540f`, approved), and this plan reads that code as it will be: `flight_control.lua`,
`flight_desired.lua`, `core.lua` and `plans/flight-desired-state/` at `f0a3540f`.

### Amended (2026-11-20, user's answers)

- **Consistency pass (2026-11-20, architect, arch3/lift-vector).** U8's final answer ("no floor")
  was carried through every remaining place the plan still described a 50 km/h commanded-speed
  floor or deferred its removal to LV-3 (`alignment.md` Finding 1): the summary above, Affected
  Modules, diagrams 5 and 6, the "Removed and kept" table, the LV-1 build, the LV-3 build, and the
  Tests section. The Risks entry is rewritten to say plainly that nothing protects LV-1 below
  50 km/h except the gain schedule and the envelope guards, by the user's own informed choice (Q1).
  The LV-1 card gains a deliberate slow-flight row (speed 40, then speed 20) so the gap is observed
  on a card rather than discovered in a flight. The 25/50 km/h λ-blend breakpoints, the
  pitot-gauge instrument context (U2) and the RPM-guard regime below 50 km/h are unchanged — those
  are not the commanded-speed floor. Plan check Finding 2 (SAU-on-at-handover rule had no stage or
  ID to carry it) is resolved: built and reviewed on `feature/bl16-sau-handover`, already merged
  into this branch (`review-sau-handover.md`).
- **No felt load.** *"Consider just using raw velocity and acceleration. No need to model how pilot
  would feel it… Deltas probably need to be a running average to filter out vibration."* The
  felt-load collective cascade (old section E, `n_target`, `n_i`, `LIFT_LENGTH_SOURCE`) is gone.
  Collective is now a feed-forward from the desired lift length plus an integrator on **vertical
  acceleration error**, measured from raw velocity (E). Every derivative is a running average
  (A). `LoGetAccelerationUnits` is logged in the trace only, for diagnosis; no loop reads it.
  Goal-check finding 1 still holds, more strongly: nothing the law reads rises with load in a bank.
- **U1 → LV-1.** The 80 km/h hand-back (Lua release and take refusal, body-layer `TOO_SLOW`) goes in
  **LV-1**. What protects low speed in LV-1 is a gentler law alone, not a floor and not a
  hand-back (LV-1; U8 settled with no floor).
- **U2, U3, U6, U7: yes.** Recorded as answered; the instrument context is noted, but the law uses
  raw telemetry. U7 is now a profile switch, `VELOCITY_SOURCE`, set by LV-0's comparison.
- **U4:** SAU off on every LV card; the SAU stage follows once the law works without it.
- **U5 reverted.** No deliberate extra pedal: **the pedals always fly the slip ball**, target =
  centre. The ball-offset target, its severity ramp and its tests are removed (this also supersedes
  the goal check's Q6 answer).
- Diagrams 2, 3, 5, 6 updated; base shas moved to `2c42e2f9` / `f0a3540f`.

Inputs read in full: `explore-notes.md` and `alignment.md` (this directory);
`aircraft-layer/research/2026-11-20-motion-telemetry-frames.md`, `2026-11-20-slip-ball-recon.md`
(including its calibration flight), `2026-11-18-bl16-m0-flight-axes-findings.md`;
`docs/acceptance/2026-11-20-sortie-feedback.md`; `plans/flight-control/plan.md` (the control law
under Decision 23, Decisions 27–32); `plans/flight-control/explore-notes.md` (2026-10-26 lift
vector and feedback direction, 2026-11-18 break, 2026-11-19 mode-1 hover); `body-layer/ROADMAP/BL-16.md`
(lift-vector item); `plans/flight-desired-state/{plan,explore-notes}.md` at `f0a3540f`.

**Stage 2 (with the SAU) is out of scope.** What stage 1 leaves open for it is under "Stage 2 seam".

### Goal

Replace mode 1's per-axis law with one that flies the way the user flies: from the desired state it
derives a **desired 3D acceleration**. The **cyclic tilts the lift vector** toward it, the
**collective sets the vector's length**, and the **pedals fly the slip ball**. Each is corrected by
what the aircraft is observed to do, measured from raw velocity and acceleration, never by a trusted
model of the lift vector. It flies at any speed, hover included, gentler the slower it goes, and it
neither uses nor depends on the SAU.

### Value against effort (step 1a)

Worth it: mode 1 is the only mode any future helicopter will have (`alignment.md`, Why), and today's
law produces exactly the faults the user flew (standing bank against standing pedal, turns without
pedal, a break that pulls late and then too hard). **One part is expensive for what it buys now:
hover.** "Any speed" (Q1) is designed in from the start, so that nothing hands back, but it gets its
own last stage (LV-3). Hover *commands* (fixed-spot hold, translate, move up/down) stay in BL-16's
"Later — mode 1 hover"; LV-3 only makes the law fly sensibly at and near zero speed.

### What reading the code turned up (step 3a)

Two latent errors in today's inner loop are a better explanation of the break report (*"too slowly
pulls cyclic back… then pulls too much"*) than the gains are. Both rest on one unconfirmed fact:
that `LoGetAngularVelocity` returns **body-axis** rates. M0-A could not tell, because it was flown
level, where body rates and Euler rates are the same.

1. **Pitch damping fights every steady turn.** `law_outputs` writes
   `u_pitch = … − K_Q·q`, with `q` the body pitch rate. In a coordinated level turn the nose must
   pitch around the horizon at `q = ψ̇·sin φ`: about 13°/s in a 60° bank at 15°/s. That is about 0.13
   of forward stick fighting the turn. The slow `T_p` integrator then winds up to cancel it (late),
   and on the roll-out `q` drops to zero while `T_p` is still wound up, so the nose comes up and
   speed bleeds (too much).
2. **The heading rate reads low in a bank.** `read_measured` takes `r = −ang.y`. If that is the body
   yaw rate, it is `ψ̇·cos φ`: half the true turn rate at 60°. `phi_i` integrates `r_d − r`, so it
   keeps adding bank in every steep turn.

The LV-0 card settles the frame: in a steady 60° turn, body rates give `q ≈ ψ̇·sin φ`, Euler rates
give `q ≈ 0`. LV-1 damps on Euler rates (`φ̇, θ̇, ψ̇`, from body rates by the standard transform);
if LV-0 shows the getter already returns Euler rates, the transform is the identity and nothing
else changes.

**Constants checked (widened 4a rule).** Grepped `flight_control.lua` and `defaults.toml` at
`f0a3540f` for every time constant, speed, bank, rate and gain. Reused: the shaper ω/ζ/caps,
`K_HEADING_TRACK`, `K_VS_ERROR`/`K_ALT_ERROR`/`K_SPEED_ERROR`, the inner-loop `K_THETA*`/`K_PHI*`
(re-damped, see above), `PEDAL_LIMIT_*`, the RPM and blade-stall margins, `FLOOR_AGL_M`,
`BREAK_MAX_HEIGHT_LOSS_M`, `VRS_*`, `MAX_TURN_BANK_DEG`, `MAX_CLIMB_VS_MPS`, `MAX_ACCEL_MPS2`,
`OUTPUT_RATE_LIMIT_PER_S`, `DT_CAP`, `TURN_SETTLE_DEG_S`. **Replaced:** `TAU_ACCEL_FILTER_S` (IAS/VS
derivative), `K_COLLECTIVE`, `K_TILT_FROM_AX`, `K_TILT_FROM_AZ_SATURATED`, `K_BANK_INCREMENT`,
`K_TURN_COORD_PEDAL`, `K_BREAK_PEDAL_BIAS` (see "Removed and kept"). **Removed in LV-1:**
`ENV_IAS_MARGIN_KMH`, `ENV_HOLD_S` and `fc_env_low_ias_since_t` (only the IAS release uses them);
`MIN_IAS_KMH` is removed outright in LV-1, along with its hand-back meaning (U8, no floor).
**No existing constant governs** the hover/forward blend speeds, the running-average windows, the
velocity source switch, the lift-length feed-forward gain or the gain schedule; all are new and live
in the profile. The user's hover threshold (25 km/h, "configurable") exists only in the explore
notes, not in code.

**Investigator not invoked (step 3), deliberately.** The plan depends on three unverified facts:
the body-rate frame above, `LoGetSelfData().Position` axes (x north, z east: this project's
established convention, `world-model/src/coordinates/projections.py`, but not checked for this
call), and `LoGetVectorVelocity` being the world-frame velocity that matches `dP/dt` (the user's
own test, 2026-11-20: it is 3D, sideways movement shows; axes and sign still to compare). Desk
research could give at best a forum claim for each; the LV-0 card measures all three in one flight
that is already needed for the take retest (alignment finding 4). So LV-1 is gated on that card,
not on a recon note.

### Affected Modules / Files

- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — **new**, a `dofile`d chunk holding the
  one per-aircraft profile table (`PROFILES["Mi-24P"]`): every loop gain and time constant, the gain
  schedule, the regime blend speeds, the running-average windows, `VELOCITY_SOURCE`, the pedal
  limits, the ball centre and usable range, the per-manoeuvre priority orders, and `rotor_dir`
  (which flips the torque feed-forward). A separate chunk because it is data the user will edit,
  and it keeps `flight_control.lua`'s 200-local budget. **Selection:** `ACTIVE = PROFILES["Mi-24P"]`;
  select by `LoGetSelfData().Name` is a one-line change once a second profile exists (not built now).
- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — the law. New `est_*` estimator
  (velocity → acceleration by running averages, Euler rates, ball), run **every frame in every
  mode** so it is warm at a take; `law_update` restructured into the loops below; `law_outputs`
  damps on Euler rates; `law_init_at_take` initialises the new state bit-exact. Every `law_*`
  function takes `profile` as an explicit parameter beside `limits`, so the toy plant can pass a
  test profile. **LV-1:** `check_envelope` loses the IAS release, `check_unpark_preconditions` loses
  `too_slow` (an unreadable IAS is no longer a refusal cause; NaN handling stays in
  `check_envelope`'s `"nan"`). `build_take_seed`'s unpark clamp (added at `f0a3540f`) loses its
  speed floor (U8; keeps its ceiling and the AGL floor). Status push gains the estimator fields; a
  flag-gated per-frame trace (`aircraft_layer_flight_debug.flag` →
  `aircraft_layer_flight_trace.log`, owed since Decision 23) lands in LV-0.
- `aircraft-layer/dcs-export/Export.lua` — load `flight_profile` before `flight_control`.
- `aircraft-layer/dcs-export/Petrobrain/flight_desired.lua` — **unchanged.** The law reads desired
  by stamp as Stage 3 built it; break vs ordinary is derived from `turn_rate_deg_s` being set.
- **body-layer, LV-1** — `belief/flight_control.py`: `take_controls` loses `too_slow` and the
  `TOO_SLOW` reason; `MIN_IAS_KMH` and every commanded-speed floor go entirely (U8, no floor):
  `clamp_speed`'s lower bound becomes 0, `min_ias_kmh` leaves the lease `limits` and
  `FC_LIMIT_BOUNDS`; `belief/crew_console.py` and `body.py` lose the `too_slow` plumbing;
  `belief/speech.py` loses the `TOO_SLOW` line; `config/rules/README.md`'s `take_controls` row loses
  `"TOO_SLOW"`; `config/defaults.toml` regenerated. `belief/flight_authority.py` (carried-value
  announcement) follows `clamp_speed` and needs no edit. **LV-3:** nothing left to remove here —
  `MIN_IAS_KMH` and the floor are already gone, removed in LV-1. Wherever `fc_*` status fields are
  parsed (`collector/*`): new estimator fields, passed through for the cards.
- `aircraft-layer/tests/test_flight_control_law.py` — toy plant rebuilt as a 3D point mass (below);
  `test_flight_control_lua.py`, `test_export_lua_constants_parity.py`,
  `test_dcs_export_lua_local_order.py` — extraction tuples and parity for the new module and fields.
  body-layer's `TOO_SLOW` tests are deleted with the behaviour (rewritten, not extended: the
  refusal no longer exists).
- `aircraft-layer/CLAUDE.md` (`flight_control` bullet), `body-layer/CLAUDE.md` (flight_control
  entry), `body-layer/ROADMAP/BL-16.md` (lift-vector item status).
- `docs/acceptance/<date>-bl16-lv<n>-card.md` — one card per stage.

### Design Overview (diagrams)

**1. Who owns what.** Unchanged seams in grey; new pieces are the profile and the estimator.

```mermaid
flowchart LR
  subgraph BL["body-layer (guidance)"]
    CMD["player commands<br/>rules, latest wins"] --> REQ["numbered 'flight' requests<br/>set / take / release"]
    TUN["tuning.py limits<br/>what he does: bank, VS, accel,<br/>floor, RPM floor, stall IAS, VRS"] --> LEASE["flight_lease<br/>every poll"]
  end
  subgraph LUA["Export.lua, per frame (~140 Hz)"]
    FD["flight_desired.lua<br/>desired heading/turn, alt+ref, IAS<br/>stamps, rate override"]
    PROF["flight_profile.lua NEW<br/>how the loop closes, per aircraft:<br/>gains, schedule, blend speeds,<br/>averaging windows, velocity source,<br/>ball centre, pedal limits,<br/>priority orders, rotor_dir"]
    EST["estimator NEW<br/>raw velocity and acceleration,<br/>running averages; every mode"]
    LAW["flight_control.lua law<br/>pure functions over a state table"]
    OUT["output stage<br/>rate limit, wobble, LoSetCommand"]
  end
  DCS[("DCS sim")]
  REQ --> FD
  LEASE --> LAW
  FD -- "read by stamp" --> LAW
  PROF --> LAW
  DCS -- "telemetry, draw args" --> EST --> LAW --> OUT --> DCS
  LAW -- "settle write-back" --> FD
  LAW -- "status 5 Hz, trace if flagged" --> BL
```

**2. What is measured, and which loop each signal closes.** Raw telemetry only; every derivative is
a running average. Signals whose sign is unmeasured are logged, never used.

```mermaid
flowchart LR
  VV["LoGetVectorVelocity<br/>world, m/s, 3D"] --> SEL{"VELOCITY_SOURCE<br/>(set by LV-0)"}
  POS["SelfData.Position<br/>world, m"] --> DP["dP/dt<br/>running average W_V"] --> SEL
  SEL --> V["v world: v_n, v_u, v_e"] --> A["a = dv/dt<br/>running average W_A"] --> H["rotate by nose heading psi<br/>into a_f, a_r, a_u"]
  V --> VG["V_g horizontal, V_g,f along nose"]
  ANG["AngularVelocity<br/>body rates"] --> EUL["Euler rates<br/>phi-dot, theta-dot, psi-dot"]
  ATT["ADIPitchBankYaw<br/>SelfData.Heading"] --> EUL
  BALL["draw arg 943 / 784"] --> BF["ball, running average"]
  AIR["IAS, TAS, AGL/radar, ASL"] --> SH["shapers and refs"]
  H -->|"a_f, a_r: tilt trim, slow"| L1["cyclic trims"]
  H -->|"a_u: collective integrator"| L2["collective"]
  EUL -->|"damping"| L3["attitude loop"]
  EUL -->|"turn rate"| SH
  BF -->|"pedal loop"| L4["pedals"]
  LOG["logged only: AccelerationUnits x/y/z,<br/>AoA/AoSS, wind,<br/>the unselected velocity source"] -.-> TR["trace"]
```

**3. The loops.** Fast inside, slow outside; the feed-forwards carry the quick response, the
integrators remove what the feed-forwards get wrong.

```mermaid
flowchart TB
  D["desired state<br/>heading or turn, rate override,<br/>alt + ref, IAS"] --> S["shapers (kept)<br/>S-curves, zeta = 1,<br/>caps scaled by speed schedule"]
  S --> AD["desired accel a_d, heading frame<br/>a_f = speed channel<br/>a_r = V_t * r_d  (forward)<br/>a_u = altitude channel"]
  AD --> FF["lift-vector feed-forward (nudge)<br/>phi_ff = atan(a_r / (g + a_u))<br/>d_theta_ff from a_f<br/>u_c,ff = K_L * (n_d - 1), n_d = length(a_d + g) / g"]
  AD --> E["trajectory error e = a_d - a_measured"]
  E --> TI["integrators<br/>phi_i from e_r, theta_i from e_f (slow)<br/>u_c,i from e_u"]
  FF --> T["targets: phi_d, theta_d, collective"]
  TI --> T
  PR["priority allocation<br/>per manoeuvre, envelope first"] --> T
  T --> IA["inner attitude loop<br/>u = T + k*(target - att) - k_d*Euler rate"]
  T --> IC["collective = u_c,ff + u_c,i<br/>rate-limited, RPM / stall / pedal caps"]
  IA --> CY["cyclic pitch, roll"]
  IC --> CO["collective"]
  PD["pedal loop, target = ball centre<br/>t_y rate = K_b * (ball - centre)<br/>+ torque FF from collective rate * rotor_dir<br/>+ turn-entry FF nudge"]
  CO --> PD
  PD --> PE["pedals"]
```

**4. Under limits, who gives first: the order travels with the manoeuvre.** The envelope (RPM floor,
blade stall, VRS, 40 m floor, physical stops) is never crossed; when it caps the lift length, the
shortfall goes down the manoeuvre's own chain. (Orders confirmed by the user, U3.)
**Superseded in part, 2026-11-28** ("M3 amendment" below): the 40 m floor is one 50 m floor,
`min(50, AGL goal)`; speed giving now yields the speed reference (J built for speed, D there).

```mermaid
flowchart TB
  L{"lift length capped?<br/>collective at stop, RPM near floor,<br/>near blade-stall IAS, right pedal at limit"} -- no --> N["fly a_d as is"]
  L -- yes --> C{"manoeuvre class<br/>(derived each frame)"}
  C -- "ordinary (Q2)" --> O1["1. speed gives:<br/>tilt back AND less collective<br/>(lower blade load: RPM, blade stall)"] --> O2["2. turn rate gives:<br/>shallower bank"] --> O3["3. height gives, never below floor"]
  C -- "break (rate override set)" --> B1["1. height gives:<br/>within 100 m of entry, never below 40 m AGL"] --> B2["2. speed gives"] --> B3["3. turn rate gives"]
  C -- "low, slow, RPM drooping (Q-M1-2)" --> R1["accelerate: tilt forward,<br/>height gives first"]
```

**5. Speed regimes: one law, blended.** `λ` goes from 0 (hover) to 1 (forward flight) on measured
horizontal ground speed. Nothing switches; every term is weighted. LV-1 and LV-2 fly with `λ = 1`
throughout and no commanded-speed floor (U8, no floor); LV-3 adds the blend below 50 km/h.
**Superseded in part, 2026-11-27** ("LV-3 amendment" below): the blend runs **80 → 25 km/h**, not
50 → 25, and the pedal's yaw term is no longer hover-only — a yaw-rate damper acts at all speeds.

```mermaid
stateDiagram-v2
  direction LR
  Hover: Hover-ish, below 25 km/h (λ = 0)
  Blend: Blend, 25 to 50 km/h
  Forward: Forward flight, above 50 km/h (λ = 1)
  Hover --> Blend
  Blend --> Forward
  Forward --> Blend
  Blend --> Hover
  note right of Hover
    pedal owns heading (yaw-rate loop)
    a_r holds sideways drift at 0 (lateral cyclic translates)
    speed = ground speed along the nose
    gentlest gains
  end note
  note right of Forward
    bank owns heading, a_r = V_t * r_d
    pedal centres the ball (+ torque FF, + turn-entry FF)
    speed = IAS
  end note
```

**6. Delivery.** Each stage flies its own card from the feature branch before the next is built.
SAU off on every card (U4).

```mermaid
flowchart LR
  S3["desired-state Stage 3<br/>(approved, f0a3540f)"] --> LV0["LV-0 instruments + shadow<br/>no behaviour change<br/>card: take retest, frames,<br/>velocity source, vibration"]
  LV0 --> LV1["LV-1 forward-flight law<br/>80 km/h hand-back removed,<br/>no commanded-speed floor<br/>card: take, hold, turns,<br/>speed/alt changes, slow take"]
  LV1 --> LV2["LV-2 break and priorities<br/>card: breaks, floor, RPM dummy"]
  LV2 --> LV3["LV-3 low speed and hover<br/>blend to hover regime<br/>card: slow down to 0 and back"]
  LV3 --> S4["desired-state Stage 4<br/>(user's order)"]
  LV3 --> SAU["stage 2: SAU<br/>(after the law works without it)"]
```

### The law, in words

Symbols: `ψ` true heading (the nose), `φ` bank, `θ` pitch, `H` the heading frame (forward along the
nose, right, up; horizontal), `V` IAS, `V_t` TAS, `V_g` horizontal ground velocity.

**Instrument context (U2, user, for reference only).** The pitot IAS gauge reads down to 50 km/h;
the pilot's Doppler shows ground speed up to 45 km/h forward and 25 km/h back, left and right, and a
Doppler vertical speed of ±10 m/s; the copilot has only pitot IAS and the VSI. **The law uses none
of these gauges' limits**: it reads raw telemetry (*"Petrobrain is to use raw telemetry data to
calculate speeds and accelerations and control inputs from that"*). The ranges explain why "speed"
near hover is ground speed (U2), and are what the player sees when judging a card.

**A. Estimator (every frame, every mode).** No model of what the pilot feels: velocity and
acceleration from raw telemetry, every derivative a running average (user: *"Deltas probably need to
be a running average to filter out vibration"*).
- **Velocity.** World-frame velocity `v = (v_n, v_u, v_e)` from the source `VELOCITY_SOURCE`
  selects (profile):
  - `"position"`: `LoGetSelfData().Position` (x north, y up, z east) in a model-time-stamped ring
    buffer; `v` is the least-squares slope over the last `W_V` seconds (first cut 0.1 s, by
    timestamp, never by frame count), which is a running average of the per-frame deltas.
  - `"vector"`: `LoGetVectorVelocity` (U7, answered yes), averaged over the same `W_V`. The user's
    test shows it is 3D (sideways movement shows). LV-0 compares it against `dP/dt` for axes and
    sign; if they match, the profile selects `"vector"` (one less differentiation) and the other
    source stays in the trace as the cross-check, **computed only while the per-frame trace flag is
    on**, never every frame for nothing (`perf-plan-review.md` item 1).
- **Data structure** (`perf-plan-review.md` item 2): every window is a fixed-size ring buffer
  preallocated once at module load, with the least-squares sums (Σt, Σt², Σx, Σtx) updated
  incrementally as samples enter and leave, so each frame is O(1) work and allocates nothing.
  The trace flag is checked before any trace string or extra `LoGet*` read is built (item 4).
  The estimator runs in every mode by design; LV-0's card watches for a frame-time symptom (item 3).
- **Update rate, not every frame** (user, 2026-11-20, verbatim): *"many of the flight control
  calculations (including estimator) don't really need to run *every* frame. Nothing ever changes
  that fast. I'd say 30Hz would be plenty, even 10 Hz might do. Maybe interleave calculations so
  that not everything is calculated in single frame, but spread accross a couple of frames."* So:
  the estimator and the law run at a profile rate (`LAW_HZ`, first cut 30 Hz), on model time, not
  frame count; the work is interleaved across frames (e.g. sample and estimator on one frame, the
  law's outer loops on the next, inner loops and output target on the third), so no single frame
  carries all of it. The **output stage still writes every frame**, repeating the latest target
  (with the existing rate limit and wobble), because the axis override is per-frame
  (`LuaExportBeforeNextFrame`). Confirmed by the user (2026-11-20, verbatim): *"the axis write itself
  may have to stay every frame -> this is true."* So the write stays every frame; no LV-0 check
  needed. Every `dt` in the law becomes the time since that
  calculation last ran, never a frame `dt`. **All timing is DCS mission (model) time
  (`LoGetModelTime`), never wall-clock** (user, 2026-11-20, verbatim: *"Timing must use mission
  time, not wall clock time. Reason: DCS may be paused by user."*): the law-rate scheduler, the
  ring-buffer timestamps and windows, and every `dt`. While paused, model time stops, `dt` is 0,
  no new samples or law steps happen, and the existing pause row (rewrite the last outputs, freeze
  shapers and integrators) still applies on the every-frame write.
- **Acceleration**, including **vertical acceleration**: `a = dv/dt` as the least-squares slope of
  `v` over `W_A` (first cut 0.2 s), then one more running mean over `W_A2` (first cut 0.1 s). The
  vertical component `a_u` is simply the slope of `v_u`, the world-up velocity: no gravity in it, no
  body frame, so in a level 60° turn it reads zero, exactly as the altimeter says. Horizontal
  `a_n, a_e` are rotated into `H` by the measured `ψ` to give `a_f, a_r`. Window lengths are profile
  values, chosen as multiples of the blade-pass period so that vibration falls in a running
  average's null; LV-0's trace measures the real spectrum and the noise before LV-1 relies on it.
  Total lag about 0.15–0.2 s (half of each window).
- **Ground speed**: `V_g` (horizontal magnitude) and `V_g,f`, `V_g,r` (along and across the nose)
  from `v`, for the speed channel near hover (LV-3) and the trace.
- **Euler rates** from body rates and `φ, θ` (the standard kinematic transform). `ψ̇` replaces
  `−ang.y` as the turn rate the shapers and the yaw loop read.
- **Ball** from arg 943/784 (whichever seat is live, as today), running average `W_B`. Centred is
  +0.03, usable ±0.5, ball right = positive (calibration flight, 2026-11-20).
- **Logged only** (trace, diagnosis): `LoGetAccelerationUnits` x/y/z, AoA/AoSS, wind, the
  unselected velocity source. None of them closes a loop.
- **Reset/priming.** On `dt > DT_CAP` (pause, stall), mission stop, `reset(epoch)` and first frame,
  the ring buffers and averages re-prime from the current sample instead of differencing across the
  gap. A stall must never produce an acceleration spike.

**B. Shapers (kept).** Heading/turn, altitude and speed references exactly as today, ζ = 1, with
their accel and rate caps multiplied by the **speed schedule** `G(V)` (E7: about 0.3 at hover, 1.0
from 150 km/h; profile breakpoints, first cut). Heading wraps by the shortest arc unless a direction
was given. The break's height floor (Decision 29) and the VRS cap (Decision 31) stay where they are.

**C. Desired acceleration** in `H`:
- `a_u,d = ẇ_ref + k_w(w_ref − w) + k_h(h_ref − h)` (unchanged formula; `w = v_u` from the estimator).
- `a_f,d = dV_ref + k_v·[λ(V_ref − V) + (1 − λ)(V_ref − V_g,f)]`: IAS in forward flight, ground
  speed along the nose near hover (U2, answered yes). `λ = 1` until LV-3.
- `a_r,d = λ·V_t·r_d + (1 − λ)·k_vg·(0 − V_g,r)`: centripetal in forward flight, "stop drifting
  sideways" near hover. `r_d = r_ref + K_ψ·wrap(ψ_ref − ψ)` as today.
- **Superseded in part, 2026-11-27** ("LV-3 amendment", C): `λ` blends from 80 down to 25 km/h; the
  speed term is written over one blended measured speed `V_m`; the near-hover heading rate is flown
  by the pedal under its own hover bandwidth and rate cap.

**D. Lift-vector direction (cyclic).** The targets the inner loop flies are a **feed-forward nudge
plus a trim learnt from observation**:
- `φ_d = φ_ff + φ_i`, `φ_ff = atan(a_r,d / (g + a_u,d))`, `φ̇_i = K_φ·e_r` with `e_r = a_r,d − a_r`.
- `θ_d = θ_i + Δθ_ff`, `Δθ_ff = −c_θ·atan(a_f,d / (g + a_u,d))` with `c_θ ≤ 1` (profile; the disc
  tilt the fuselage needs to balance drag is unknown, so it is left to `θ_i`), `θ̇_i = −K_θ·e_f`.
- `K_φ`, `K_θ` give the trim loops time constants of several seconds, at least three times slower
  than the estimator lag plus the attitude response; that separation is the stability argument,
  and the toy plant checks it with the plant's gains deliberately wrong.
  **Superseded in part, 2026-11-24** (see "LV-1 amendment" below): this slow-trim premise is what
  produced the 60 s, −8° acceleration the fourth re-fly measured against a 20 s, −15° target. The
  trim loop's *time constant* is unchanged (it still exists to learn the fuselage trim the
  feed-forward cannot know); what changes is that the **onset** of a commanded speed change no
  longer waits on it — see the amendment's "Speed changes" for the feed-forward split that makes
  this consistent with decision 5 ("S-curves, no oscillation") rather than abandoning it.
- The inner attitude loop is today's form, `u = T + k(target − attitude) − k_d·(Euler rate)`, with
  `T` integrating and solved at take for a bit-exact first frame.

**E. Lift-vector length (collective): feed-forward plus vertical-acceleration integrator.** The
measurement is the aircraft's **vertical acceleration** from raw velocity (A), never a load reading:
- `u_c = u_c,ff + u_c,i`.
- `u_c,ff = K_L(V)·(n_d − 1)`, with `n_d = |a_d + g·up| / g`, the lift length the desired
  acceleration needs (1 in level flight, 2 in a level 60° turn). This is a **nudge, not a model**:
  `K_L` starts deliberately below the collective a 1 g increase needs, so the integrator supplies
  the rest and a wrong `K_L` is a slower settle, never a balloon. It is what makes collective rise
  **with** the bank, the same frame, rather than after an altitude error builds (E4, E5).
  *Main-loop note from the flight-dynamics research
  (`aircraft-layer/research/2026-11-20-helicopter-flight-dynamics.md`, finding 9), not the
  architect's text:* induced power grows roughly with n², not n (60° bank, n = 2: about 4× induced
  power). The linear nudge stays right for LV-1; if LV-2's break card shows the collective lag
  growing with bank instead of staying roughly constant, taper `K_L` with bank or `n_d` in the
  profile. Same "nudge, not model" framing.
- `u̇_c,i = K_c(V)·e_u`, `e_u = a_u,d − a_u` (world up). `a_u,d` already carries the altitude and
  vertical-speed errors (C), so this one integrator holds height through turns, climbs and speed
  changes.
- Rate-limited, saturated, and capped by the existing RPM, blade-stall and pedal-margin guards
  (Decision 30's flags, kept).
- **Goal-check finding 1, satisfied by construction:** in a level 60° turn `a_u` is zero and `n_d`
  rises, so collective goes **up**. No signal the law reads grows with load in a bank, so no channel
  can cut collective because load rises. A toy-plant test asserts both.
- Comparison row: `K_L = 0` in the profile flies the integrator alone (the old shape, with better
  measurement), to show what the feed-forward buys.

**F. Pedals: fly the slip ball, always.** One integrator, one target, the ball's centre; never a
heading loop in forward flight (finding 2), and no deliberate extra pedal in hard turns or breaks
(U5 reverted, user: *"revert my idea about extra pedal. Just fly the slip ball."*).
- Forward flight: `ṫ_y = λ·K_β(V)·(ball − centre)`. Sign from the calibration: ball right of centre
  → more right pedal, and `t_y` is in the command domain (`SIGN·arg`), where positive is right
  (`2026-11-20-slip-ball-recon.md`, "Centring direction"). A toy-plant sign test and a card row both
  check it. `K_β` is scheduled by speed: the calibration showed slip per pedal depends on airspeed.
- Feed-forward nudges (starting values, profile), whose only job is to keep the ball centred while
  the loop catches up: torque `K_cy·u̇_c·rotor_dir` (more collective, more right pedal on the
  Mi-24P), and a small turn term on `r_d` at turn entry.
- Near hover (LV-3): `+(1 − λ)·K_r(V)·(r_d − ψ̇)`. The pedal yaws the nose; bank does not (*"Bank in
  hover is not the way to change heading"*). Bank's share of the heading job is `λ`, pedal's is
  `1 − λ`.
- The asymmetric pedal limits stay (right is the small side for `rotor_dir = +1`), and a collective
  increase is still rate-capped near the right limit.
- **Superseded in part, 2026-11-27** ("LV-3 amendment", D): "never a heading loop in forward
  flight" stands, but the pedal now also carries a **yaw-rate damper at every speed**, on the yaw
  the bank does not explain (user: *"Would be a good idea to have some of that yaw based pedal in
  all flight"*). It holds no heading and no rate of its own choosing — its forward-flight reference
  is the rate the measured bank implies — so finding 2's reason survives; the "only the ball" part
  does not. The ball's share is `λ`-weighted; near hover the pedal also carries a bounded yaw-rate
  integrator and a ±0.3 band around the learnt hover pedal.
- **Superseded in part, 2026-11-30** ("Fly it like the pilot (2026-11-30)", section C): below
  130 km/h, while holding heading, the hover yaw-rate integral's weight widens from `1 − λ` to
  `(1 − λ) + λ × band(IAS)`. The feet hold the nose on the heading change the bank does not
  explain (user: *"Hold the nose on a point with your feet"*). It is still not a loop on `psi_ref −
  psi`, so finding 2's reason holds. The torque feed-forward becomes speed-scheduled (section B
  there).

**G. Priority under limits (diagram 4).** The manoeuvre class is **derived every frame**:
`break` if a rate override is set, `low_slow_rpm` if the RPM guard is active below 50 km/h, else
`ordinary`. While the lift length is capped and `e_u` stays positive (not enough lift), the shortfall
is handed down that class's chain, each absorber until its own limit:
- **speed gives**: `θ_i` is allowed to integrate nose-up on `e_u` (today's `K_TILT_FROM_AZ_SATURATED`
  idea, now one entry in a chain) **and collective is reduced at the same time**, until IAS falls
  below the speed band's floor. User, 2026-11-20, verbatim: *"Also needs less collective so that
  load on rotor blades decreaes. Rotor blade load is what causes both RPM drop and reatreating
  blade stall. Slowing down is always pitch back and also less collective."* So any deceleration,
  in this chain or from an ordinary speed reduction, is pitch back plus less collective, never pitch
  back alone; a rule for the speed channel generally, not only under limits;
- **turn gives**: `φ_ff` is scaled down (shallower bank, less lift needed) until a minimum share;
- **height gives**: `a_u,d` is allowed below zero, bounded by the break floor or the 40 m floor.
  **Superseded 2026-11-28** ("M3 amendment", A): the 40 m floor was never read by this chain; M3
  adds one floor, `F_eff`, to the altitude target itself.
- `low_slow_rpm`: `θ_i` integrates nose-**down** (accelerate) and height gives.
The orders are profile data (ordinary: speed, turn rate, height; break: height, speed, turn rate;
U3, answered yes); the chain code is one place. The when (class) is separate from the actions
(absorbers), per the actions-and-params rule. A break entered slow turns more gently because its
rate is capped by the speed schedule (U6, answered yes).

**H. Anti-windup.** `φ_i`, `θ_i`, `u_c,i`, `T_p`, `T_r`, `t_y` stop integrating in the direction
that pushes their own output further into saturation. `φ_i`/`θ_i` also hold while the attitude error
exceeds a profile bound (the inner loop is not following, so the trajectory error says nothing about
trim). This closes Decision 30's unguarded `phi_i` windup risk.

> **Superseded 2026-11-30** (see "BL-B146 — right-break wobble, and BL-B145 closed (2026-11-30)"
> below): the attitude-error hold is now **per axis**. `φ_i` holds only on its own bank error
> (`phi_not_following`), and `θ_i` holds only on its own pitch error (`theta_not_following`). The
> shared gate described above froze the pitch trim during a break's fast roll-in, which was the
> right-break wobble.

**I. Take (E1).** `law_init_at_take` keeps Decision 24's guarantee: the first written frame equals
the captured command exactly. The references start at measured value and measured rate (today); the
integrators start where the measured state puts them (`φ_i = φ − φ_ff(measured a)`, `θ_i = θ`,
`u_c,i = captured collective − u_c,ff(n_d of measured a)`), so every target equals the measured
attitude and the collective equals the captured one on the first frame. The estimator is already
warm (it runs in every mode). From there the shapers carry the aircraft to the desired state as
S-curves; a take 50 km/h below the desired speed is a gentle transition, not a lurch. A take is
accepted at any airspeed from LV-1 on (only on-ground still refuses). **The law must not break E1;
it is not assumed to repair the erratic voice take** (alignment finding 4): LV-0's card retests the
take on Stage 3 alone.

**Superseded in part, 2026-11-24** (see "LV-1 amendment" below): "a take 50 km/h below the desired
speed is a gentle transition, not a lurch" no longer holds for the *speed* channel specifically —
a take with a speed gap now flies the brisk speed change at once (Q2 answer, "brisk"), restating
rather than quietly overriding this sentence. The bank/heading side of a take is **also** revised
(the "maintains current state" rule now holds a captured *bank*, not a heading, when |bank| ≥ 5°)
— see the amendment's take-mode design.

**J. Recovery.** When a break settles (Decision 27's clearing, kept), the class becomes ordinary and
the altitude shaper chases the standing goal from where the break left it (its reference is never
snapped). When an absorber gave (speed, height, bank), its reference is **re-seated** to measured
when the limit releases, so the aircraft returns through the shaper's S-curve rather than snapping
back. Low, slow and RPM drooping accelerates first.

**K. Desired-state handover.** Unchanged: the law applies `desired` by stamp
(`apply_desired_changes_to_law`), the unpark seed carries it (Decision 32/Q4) clamped to what mode 1
flies (`f0a3540f`, U2 of the desired-state plan), and the roll-out and break settles write the
settled heading back. No new wire field: the break is the rate override; `turn_style` stays ignored
by mode 1. Desired-state Stage 4 (mode 2 manoeuvres) is not touched.

### Removed and kept

| today (`flight_control.lua` at `f0a3540f`) | in this law |
|---|---|
| `a_x`, `a_z` from IAS/VS derivatives (`TAU_ACCEL_FILTER_S`) | **removed**: acceleration from raw world velocity, running averages (A) |
| collective integrates on `a_z` error (`K_COLLECTIVE`) | **replaced**: lift-length feed-forward + vertical-acceleration integrator (E) |
| pitch target from `a_x` error (`K_TILT_FROM_AX`) | **replaced**: `θ_i` on `e_f` + nudge (D) |
| `K_TILT_FROM_AZ_SATURATED`, one fixed trade | **replaced**: per-manoeuvre chain (G) |
| bank `= atan(V_t·r_d/g) + phi_i`, `phi_i` on yaw-rate error | **replaced**: `φ_ff` from `a_d` + `φ_i` on lateral acceleration error |
| damping on body `q`, `p`; turn rate `= −ang.y` | **replaced**: Euler rates (gated on LV-0) |
| `K_TURN_COORD_PEDAL` overlay, `K_BREAK_PEDAL_BIAS` + `break_pedal_bias_accum` unwind | **replaced**: ball loop, target always centre (F) |
| low-IAS release (`ENV_IAS_MARGIN_KMH`, `ENV_HOLD_S`), unpark `too_slow`, body-layer `TOO_SLOW` | **removed in LV-1** (U1) |
| `MIN_IAS_KMH` as commanded-speed floor | **removed entirely in LV-1** (U8, no floor) |
| shapers, `K_HEADING_TRACK`, altitude/speed feedback gains, baro conversion | kept |
| break floor (D29), VRS cap (D31), RPM seam (D28), collective-limited flags (D30) | kept; the flags feed the chain |
| inner loop form, bit-exact take, capture, `armed`/unpark take, envelope dead/NaN | kept |
| output stage (rate limit, wobble, `LoSetCommand`), `SEAT_ARGS`/`CMD`/`SIGN` | kept (`[[BL-18]]` owns the per-module arg/cmd map) |
| pure functions over a state table, toy-plant testable | kept; `profile` added as a parameter |

### Implementation Plan

Each stage flies a card from **the feature branch** (`feature/bl16-lift-vector-law`, checked out in
the repo root by the user), with no deploy steps and the readout through `$DCS_COLLECTOR_IP`
(`source run-scripts/petrobrain.env`). **All LV cards: SAU H, K and T off before every take** (U4;
stage 1 is without the SAU, and the SAU stage follows once the law works without it). The separate
"SAU on at hand-back to the player" rule (`explore-notes.md`, SAU section) is now built and
reviewed on `feature/bl16-sau-handover`, already merged into this branch
(`review-sau-handover.md`): it fires on hand-back, not on take, so every LV card still switches
SAU H, K and T off itself before each new take.

1. **LV-0 — instruments and shadow (no behaviour change).**
   - Estimator (A) running every frame; status fields `fc_est_*` (`a_f/a_r/a_u`, `V_g`, `V_g,f`,
     Euler rates, averaged ball, `λ`) and the flag-gated per-frame trace, which also logs both
     velocity sources and the unsigned channels (`LoGetAccelerationUnits` x/y/z,
     `LoGetAngleOfAttack/SideSlip` raw).
   - `flight_profile.lua` created and the **existing** law constants moved into it, values
     unchanged; a test asserts the law's outputs are bit-identical before and after the move.
   - Card: (a) the take retest on Stage 3 alone (voice take off→m1, unpark m2→m1): smooth or not,
     with the trace on (finding 4); (b) level 60 s northbound and eastbound: track from `V_g` matches
     heading within a few degrees (position axes); (c) steady 30° and 60° turns, both directions:
     `q` against `ψ̇·sin φ` (body vs Euler), `a_u` near zero while level (the vertical channel is
     load-free); (d) level accel and decel: `a_f` sign; (e) `LoGetVectorVelocity` against `dP/dt`
     on all three axes, including a sideslip row (U7, sets `VELOCITY_SOURCE`); (f) 10 s straight and
     level for the vibration spectrum and the noise of each running average. Pass: (b)–(e) give
     signs and axes; the noise of `a` in steady flight is small against 0.5 m/s².
2. **LV-1 — forward-flight law, no hand-back (gated on LV-0's frame answers).** B–F, H, I, the
   ordinary chain in G, the gain schedule `G(V)` **defined down to 0** with its gentlest value at the
   low end. **Amended 2026-11-24** (fourth re-fly, "LV-1 amendment" below): this build also carries
   the new take-mode bank hold (A), the rebalanced speed feed-forward (B), the **engine**-RPM-gated
   collective schedule (C; corrected 2026-11-24 from rotor RPM), and the raised pedal gains (D) — not a new stage, the same LV-1 card
   reflown. The removed pieces in the table go, **including the 80 km/h hand-back** (U1): Lua's IAS
   release and `too_slow` take refusal, body-layer `TOO_SLOW` with its speech line and rules-README
   entry, and **every commanded-speed floor** (U8, no floor): `MIN_IAS_KMH` is removed outright,
   `clamp_speed`'s lower bound becomes 0, and the desired-state unpark clamp loses its speed floor
   too (keeps its ceiling and the AGL floor). **What protects low speed in LV-1, with no hover
   regime yet:** (i) the speed schedule makes everything gentler as speed falls (bank, turn-rate and
   acceleration caps, gains), so a slow command or a sag is flown gently, never a hand-back; (ii) the
   RPM, blade-stall and VRS guards stay as they are. Nothing else: a commanded speed below 50 km/h
   is flown by the forward law as it is, with no ground-speed reference and no pedal yaw loop — the
   user's own informed choice (Q1, verbatim: *"remove the limit. Any speed. What does not work, I
   will bring back and we fix"*). Card: take into a held heading (E1, E2: wings within a few
   degrees, ball near +0.03), turns of 30° and 90° both ways at 120 and 220 km/h (E3, E4: ball
   centred, pedal with the turn, collective in with the bank, no sag or balloon), speed 150→220→150
   (E6), climb and descent 100 m (E6), heading hold in a crosswind (Q5: nose on the heading, drift
   accepted), one row with `K_L = 0` to compare, one voice take at about 70 km/h (accepted, no "too
   slow", gentle acceleration to the desired speed). **Deliberate slow-flight row, so the gap is
   observed rather than untested:** at safe height (at least 300 m AGL) in steady wings-level
   flight, a "speed 40" command; then, only if that settles cleanly, a "speed 20" command. Watch for
   drift off heading, a sag in altitude the collective loop cannot arrest, or hunting in bank or
   pedal as the forward law runs with no ground-speed reference and no pedal yaw loop. Take the
   stick back (or call a return to the 70 km/h row) the moment any of those appears, rather than
   letting it develop — this row is expected to find the edge of LV-1's scope, not to pass cleanly.
3. **LV-2 — break and priorities.** The break and low-slow-RPM chains (G), recovery (J), and
   vignette 5: a break entered slow is gentler because its rate is capped by the speed schedule
   (U6), never released. Pedals fly the ball throughout (no extra pedal). Card: break left and right
   at 120, 180 and 250 km/h (E5: 60–80° bank quickly, collective in with the bank, ball centred,
   speed near entry, height loss ≤ 100 m, roll-out on the break heading), break away, one break
   started at about 120 m AGL (the 40 m floor holds), one break with a lowered
   `ROTOR_RPM_DUMMY_PCT` (the aircraft does less, silently, E8), one break entered at about 100 km/h
   (gentler, no hand-back). **Routed here from round 3's blade-stall-threshold debug**
   (`plans/flight-lift-vector/debug-2026-11-27.md`, "Round 3",
   `aircraft-layer/research/2026-11-27-mi24p-rotor-engine-limits.md`): a G-load cap above
   200 km/h (1.8 G light load, 1.5–1.6 G combat load, tighter still above 2 000 m or in turbulence)
   and keeping rotor RPM ≥ 92% at high speed (low RPM lowers the retreating-blade-stall onset) are
   both unbuilt — noted only, not designed, same "recorded only" posture section F already gives
   the break chain. A natural fit for this stage's own break/turn card, not built as part of round 3.
4. **LV-3 — low speed and hover regime.** `λ` blend (C, F), ground-speed reference (U2), gentlest
   schedule, the pedal yaw loop, the drift hold. (`MIN_IAS_KMH` and the commanded-speed floor are
   already gone — removed in LV-1, U8 — so there is nothing left to remove here.) Hover hold and
   translate commands stay in BL-16 "Later". Card: speed 150→60→0 (no jerk, settles over the
   ground), heading change of 90° at speed 0 (pedal, bank stays within a few degrees), speed 0→150
   (smooth through 25–50 km/h), a voice take at 20 km/h (accepted), low-slow with the lowered RPM
   dummy (accelerates). **Routed here from the sixth re-fly** (`docs/acceptance/2026-11-27-sortie-
   feedback.md`, LV-1 debug-2026-11-27.md): user, verbatim, *"on command to speed 60, nearing the
   60 speed, right pedal was added too late and too slowly which caused left yaw to run away. This
   is more slow speed behaviour, so can go to that stage."* Watch the pedal loop's own response
   near 60 km/h on this stage's card, not only the blend/jerk behaviour already listed.
   **Superseded, 2026-11-27**: LV-3's design, stages and card are now "LV-3 amendment
   (2026-11-27)" below (blend 80 → 25 km/h, all-speed yaw damper, hover pedal band, low-speed goal
   slew). The low-slow-RPM row is proposed for deferral there (U17).

Each stage runs the subproject checks (`fast-tests.sh aircraft-layer`; body-layer too in LV-1 and
LV-3). LV-1 and LV-2 may be built back to back as one perf/security batch if LV-1's card is flown
between them; LV-3 is its own batch.

### Tests (real-Lua toy-plant harness)

The toy plant in `test_flight_control_law.py` becomes a **3D point mass**: lift vector of length
`n·g` along body-up rotated by `φ, θ`; `n` first-order on collective; attitude first-order on cyclic;
yaw on pedal with a torque term from collective; ball from lateral specific force in body axes;
position and velocity integrated from the forces with drag along the air velocity and an optional
constant wind. It feeds the estimator **positions and velocities** (both sources), so the
running-average chain is tested, not bypassed.

- **The never-known lift vector, as a test**: every convergence scenario is run with the plant's
  gains at ×0.5 and ×2 of nominal, and with an unknown fuselage pitch trim; the law must converge
  without retuning (the user's principle that the vector is steered, not computed).
- Take: bit-exact first frame; a take 50 km/h off the desired speed reaches it monotonically; a take
  at 40 km/h is accepted and flown toward the desired speed without a jerk, with no floor (LV-1).
- Heading hold: bank settles within 2° of level with the ball centred; no standing crossed controls
  (a constant pedal disturbance is absorbed by the pedal integrator, not by bank).
- Coordinated turn: ball within band through entry, steady state and roll-out; altitude in band;
  steady 60° turn: no pitch-stick fight (Euler damping), the turn rate the shaper sees equals `ψ̇`.
- Lift length: in a level 60° turn, collective rises with the bank in the same second (feed-forward),
  not after an altitude error; collective never falls on roll-in while altitude is held (finding 1);
  the law's inputs do not include `LoGetAccelerationUnits` (asserted on the call log); with `K_L` at
  ×0.5 and ×2 the turn still holds height within band.
- Vibration: 20 Hz ripple injected into position and velocity (amplitude from LV-0's trace, first cut
  ±0.3 m/s²-equivalent) keeps the collective and cyclic outputs' high-frequency content under a
  bound.
- Estimator: position quantised to 1 cm and `dt` jittered 5–12 ms with one 116 ms stall gives no
  acceleration spike and no visible output hunting; a pause re-primes; both `VELOCITY_SOURCE` values
  give the same `a` within noise on the same plant run.
- Speed and altitude changes: accelerating raises collective, decelerating lowers it (E6).
- Priorities: with the lift length capped, ordinary loses speed first, break loses height first and
  stays above `max(40, entry − 100)`, low-slow-RPM accelerates; the envelope is never crossed.
- Break: 60–80° bank at 150 and 220 km/h; ball held centred through entry, steady turn and settle;
  nothing left wound up afterwards.
- Pedal sign: a ball right of centre drives the pedal command positive.
- No hand-back (LV-1): IAS held at 40 km/h for 10 s produces no release; `check_unpark_preconditions`
  accepts any IAS; body-layer `take_controls` has no `TOO_SLOW` path; `clamp_speed(30)` returns 30
  (no floor, U8).
- Regimes (LV-3): `λ` crosses 25 and 50 km/h with no output step; speed 0 holds ground speed near 0
  in wind; a 90° heading change at hover moves the pedal, bank stays under a few degrees;
  `clamp_speed(0)` returns 0. **Superseded, 2026-11-27**: the LV-3 test list is in "LV-3
  amendment" below (breakpoints 25 and 80 km/h; runaway reproduction; hover band).
- Kept tests stay green: pause freeze, VRS cap, RPM/stall caps, stopping height, settle write-back.
- Harness hygiene: every new local and module added to the extraction tuples (the silent-default
  trap from the desired-state plan).

### Co-moving Fields

The law state is built in one place (`law_init_at_take`) and copied whole by `law_apply_goal` and
`law_update` (`for k, v in pairs(state)`), so a new field carries only if `law_init_at_take` creates
it. Grep of construction and teardown sites at `f0a3540f`: `law_init_at_take` (create);
`law_apply_goal`, `law_update` (copy); `request_release`, `check_envelope` failure, park → `armed`,
`on_stop`, `reset` (set `fc_law = nil`). The estimator lives **outside** `fc_law` (it runs in every
mode), so its own reset sites are listed separately. `fc_env_low_ias_since_t` and its three reset
sites go in LV-1 with the IAS release.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `φ_i, θ_i, u_c,i, T_p, T_r, t_y` | internal (take) | voice take, unpark take | outputs equal the captured command bit-exact; targets equal measured attitude; collective equals captured |
| `rate_override_deg_s`, `break_entry_h_m` | external (desired, by stamp) | break set | class = break the same frame; alt/speed goals untouched (B1, kept) |
| same | external | ordinary heading/turn set mid-break | both cleared in that `law_apply_goal`; class ordinary (B2, kept) |
| same + desired `turn_rate_deg_s` | internal (settle) | break reaches band | all cleared the same frame and written back once (kept); integrators not reset |
| absorber references (`v_ref`, `h_ref`, `φ_ff` scale) | internal (chain) | limit releases | reference re-seated to measured; no snap-back |
| `λ`, class, schedule `G` | derived each frame | any | never stored: nothing to carry or forget |
| estimator ring buffers and running averages | internal | `dt > DT_CAP`, mission stop, `reset(epoch)`, first frame | re-primed from the current sample; next `a` is finite and near zero |
| `fc_law` | internal | release, envelope, park, stop, reset | `nil`; next take rebuilds every field above |

### Stage 2 seam (SAU), not built

> **Decision REVISED 2026-12-15 (BL-B154 merge):** `law_update` and its inner attitude loop no
> longer exist (`[[BL-B154]]` Stage 8 removed "today's law" entirely). The one law carries its own
> equivalent as **Stage 6a, "SAU as stabiliser," also not built** — `plans/flight-law-one-law/plan.md`
> section 1.28 (7) and its own Stage 6a text; same open question (does the SAU fight a commanded
> change), not yet triggered because no swing-at-rest has shown it is needed.

The SAU acts on attitude and rates, so the only place it meets this law is the inner attitude loop.
Stage 1 leaves: the inner loop behind one function with its gains in a profile sub-table
(`inner.sau_off`), so an `inner.sau_on` set, a read of the SAU switch state and the trim-hold
pattern the user described (trim held through an attitude or heading change, released once stable;
effectors `SAU-H/K/T/B-*` in `body-layer/config/sequences/mi-24p/switch-reference.md`) can be added
without touching the outer loops; the trace logs whatever SAU state is readable for free. M0-H (does
the SAU fight commanded changes) is still unflown and is stage 2's first question. The "SAU on at
hand-back to the player" rule, independent of this law, is now built and reviewed on
`feature/bl16-sau-handover`, already merged into this branch (`review-sau-handover.md`).

### Risks & Unknowns

- **The body-rate frame decides LV-1's inner loop.** If LV-0 shows Euler rates, the two latent
  errors above are not the break's cause and its cause is still open; LV-1's design is unaffected
  either way, only the explanation.
- **Vertical acceleration from velocity lags about 0.15–0.2 s and carries rotor vibration.** That is
  why the collective's fast response comes from the `n_d` feed-forward and the integrator only
  corrects. If LV-0 shows the averages noisier than expected, the windows grow and the integrator
  slows, which is acceptable; the feed-forward is unaffected because it reads only the desired state.
- **`K_L` is a guess.** Too small: a brief sag at roll-in until the integrator catches up (the old
  fault, smaller). Too large: a balloon. It starts small on purpose; the `K_L = 0` card row and the
  ×0.5/×2 tests bracket it.
- **`LoGetVectorVelocity`'s axes are unconfirmed** (3D is confirmed). `"position"` is the default
  until LV-0's row (e) says otherwise.
- **LV-1 below 50 km/h** is flown by the forward law with gentle gains only — no floor, no
  ground-speed reference, no pedal yaw loop. This is the user's own informed choice (Q1, verbatim:
  *"remove the limit. Any speed. What does not work, I will bring back and we fix"*); nothing in
  LV-1 protects this range beyond the gain schedule and the RPM/blade-stall/VRS guards. The LV-1
  card's deliberate slow-flight row (speed 40, then speed 20) is where this is first observed, on a
  card rather than discovered in a flight; whatever fails there is brought back to the architect per
  the user's own rule rather than being treated as a defect in this plan.
- **Hover with no position hold drifts.** LV-3 holds ground velocity near zero, not a spot; the user
  gets slow drift until BL-16's hover item adds the fixed spot.
- **Strong wind at low speed.** `λ` runs on ground speed while the aerodynamics follow airspeed; at
  hover in a 10 m/s wind the law is in hover regime while the rotor sees 36 km/h. Bounded by the
  gentle schedule; watched on LV-3's card. **Revisited 2026-11-27** ("LV-3 amendment", U12): the
  60 km/h runaway was flown in no wind, so the source did not decide it; ground speed kept.
- **Every gain is a first cut**, as today. The schedule and chain shapes are designed; their numbers
  come from the cards.
- **The ball arg's update rate is unknown** (the control args update at about 25 Hz). The pedal loop
  is slow by design; LV-0's trace measures it.
- **Lua budget:** `flight_control.lua` gains the estimator; keep its state in tables, and check the
  60-upvalue ceiling on `run_flight_control`/`law_update`.
- **Tuning without the X-T26 mechanism.** Profile values are edited in Lua, not `tuning.py`, as for
  every loop constant today; that is the existing split (behaviour limits on the wire, loop values in
  Lua).

### Second-order effect

The profile plus an aircraft-generic law is everything a second helicopter needs on the mode-1 side
(one table and `rotor_dir`), and the `λ` regime is the slot BL-16's deferred hover commands plug into
(fixed-spot hold is a position term on `a_r`/`a_f` near `λ = 0`). Removing the hand-back in LV-1
changes the body-layer vocabulary (`TOO_SLOW` disappears), so any open plan that assumes mode 1
refuses or releases at low speed needs a look when LV-1 merges. When this plan merges, Decision 3
(forward flight only) and the control-law steps 2–5 under Decision 23 in `plans/flight-control/plan.md`
get `REVISED` pointers to this plan (step 10), and desired-state Stage 4's card should fly on this law.

### Decisions Requiring User Input

**Answered 2026-11-20 (user, verbatim):** *"'filtered felt load' -> consider just using raw velocity
and acceleration. No need to model how pilot would feel it. For flight control, code is allowed to
know and act on raw telemetry data. Deltas probably need to be a running average to filter out
vibration. Q1 - LV-1 / Q2 - yes. [instrument ranges, see 'The law, in words'] Regardless, Petrobarin
is to use raw telemetry data to calculate speeds and accelerations and control inputs from that. /
Q3 - yes / Q4 - yes, SAU after all this works without SAU / Q5 - revert my idea about extra pedal.
Just fly the slip ball. / Q6 - yes / Q7 - yes. I just tested DCS velocity is 3D, so sideways
movement is reported as velocity. In all likelihood it is the 3D vector's length."* (full text:
`explore-notes.md`, "Answers to the plan's U1–U7").

- **U1: When does the 80 km/h hand-back go?** — **answered: LV-1.** Built as LV-1 above.
- **U2: What "speed" means near hover.** — **answered: yes** (IAS from 50 km/h, ground speed along
  the nose below 25, blended). Built in LV-3 (C).
- **U3: The rest of each priority order.** — **answered: yes** (ordinary: speed, turn rate, height;
  break: height, speed, turn rate). G and diagram 4.
- **U4: SAU on the LV cards.** — **answered: off on every LV card; the SAU stage after the law works
  without it.** Implementation Plan preamble.
- **U5: Deliberate extra pedal.** — **answered: reverted; the pedals fly the slip ball, always.** F;
  the ball-offset target is removed everywhere.
- **U6: A break entered slow.** — **answered: yes, it turns more gently.** G, LV-2.
- **U7: Velocity source.** — **answered: yes**, `LoGetVectorVelocity` if LV-0 confirms it matches
  the position deltas. A, LV-0 row (e).

Open:

- **U8: The commanded-speed floor in LV-1.** The brief was to remove `MIN_IAS_KMH` in LV-1. The plan
  removes everything that **hands back or refuses** in LV-1, but keeps `MIN_IAS_KMH` as the floor on
  a *commanded* speed, lowered from 80 to 50 km/h, until LV-3 removes it. — recommend: keep the
  50 km/h commanded floor through LV-1 and LV-2; why: without a hover regime, a "speed 20" command
  would be flown by the forward law with no ground-speed reference and no pedal yaw loop, and a
  clamp is honest to the player (read back as clamped by the existing path) where a silent
  Lua-only floor would make Petrovich say one speed and fly another. The alternative, floor 0 in
  LV-1, lets the player command slow flight the law is not built for until LV-3.

  **Answered 2026-11-20** (user, verbatim): *"no floor"*. `MIN_IAS_KMH` and every commanded-speed
  floor go entirely in LV-1: no hand-back, no refusal, no clamp. A slow command is flown by the LV-1
  law as it is (gentler at low speed per the speed schedule); what doesn't work, the user brings
  back (his own Q1 answer). The implementer applies this wherever the plan above still says
  "floored at 50 km/h" or "until LV-3" (Affected Modules, the LV-1 build, the Co-moving table, the
  LV-1 card's low-speed rows), and the U2 unpark clamp from desired-state Stage 3 loses its speed
  floor too (its ceiling and the AGL floor stay).

## LV-1 amendment (2026-11-24, fourth re-fly)

Architect pass. Branch `feature/bl16-lift-vector-law`, detached at tip `46d6a5f2` (the user's
answers to this report's questions; no new code since LV-0/LV-1 were first built). Inputs read in
full: `docs/acceptance/2026-11-24-sortie-feedback.md` "Fourth re-fly" to the end; `alignment.md`'s
"Goal check — 2026-11-24" (E11–E17, findings 1–5, questions 1–5, now all answered); this plan's
sections B, D, E, F, G, I (amended above); `explore-notes.md` U3 "Slowing down"; `body-layer/
ROADMAP/BL-16.md` decisions 3 and 5. Code read: `flight_control.lua` (`law_init_at_take`,
`law_update`'s D/E/F/G sections, `check_envelope`, `read_rotor_rpm_pct`/`ROTOR_RPM_SOURCE`),
`flight_profile.lua` (every gain named below), `flight_desired.lua` (`desired`, `reseed_from_
measured`, `reseed_from_overlay`, `convert_turn_to_heading_for_m2`, `apply_set`, `derive_mode`/
`tick`'s mode-edge dispatch), `body-layer/src/belief/flight_control.py` (`MAX_TURN_BANK_DEG`,
`clamp_speed`, `MAX_ACCEL_MPS2`), `body-layer/src/rules/actions.py`/`crew_console.py` (`axes_*`
bodies — confirmed every `flight.*` action writes only the field(s) it changes; `axes_set_speed`/
`axes_set_altitude` never touch `hdg_mode`, already satisfying Q3 by construction, see "What
reading the code turned up" below).

**What reading the code turned up (step 3a), before designing anything new.** Two things this
amendment needs already exist and are not reinvented:

1. **Speed/altitude commands already never touch `hdg_mode`.** `flight_desired.lua`'s `apply_set`
   branches on `heading_deg ~= nil` / `turn ~= nil` to write `hdg_mode`; the `alt_m`/`ias_kmh`
   branches write only those fields. So Q3's answer ("only heading-type commands end a held
   turn; height and speed hold through it") is **already true of the wire protocol** — no change
   needed there, only in what a "held turn" *is* (below). The alignment's own worry ("a speed
   command that re-applies the whole desired state would level the aircraft") does not apply to
   this codebase's `apply_set` shape; it would apply to a different, whole-state-write design this
   project does not have.
2. **A rotor-RPM read already exists, flagged for exactly this use, and is not yet turned on.**
   `read_rotor_rpm_pct()`/`ROTOR_RPM_SOURCE` (`flight_control.lua`) reads cockpit draw arg 42
   (`aircraft-layer/research/2026-11-19-mi24p-readable-args-recon.md`) behind a `"dummy"`/
   `"arg_proxy"` switch, shipped as `"dummy"` (fixed 90%) "until a flight confirms arg 42 tracks
   rotor RPM and resolves its calibration." Q1's engine-state rule (fast collective when the
   engines are already at normal output, gradual when they are spooled down) is exactly a function
   of this one reading — no new telemetry, no engine/torque proxy needs inventing; this is the
   calibration flight that reading was always waiting for.
   **Superseded 2026-11-24 (same day, user's cockpit readings, see C's correction):** Q1's rule is
   a function of **engine** RPM, not rotor RPM — the two move oppositely (descent: engine 74%,
   rotor 100%). A **new read is needed**: engine RPM args 40/41 (pilot) and 838/839 (operator),
   lower of the two, calibration unconfirmed. Arg 42/845 (`read_rotor_rpm_pct`) keeps only the
   85% generator-trip floor guard. Both get logged in the trace and calibrated from one flight (U9).

### Why this amendment is judged (restated from `alignment.md`)

Every complaint in the fourth re-fly is a lag — the take levels before resuming, speed takes 60 s
instead of 20, pedal trails collective — and the user's own diagnosis is that **the oscillation
comes from being slow, not from being fast.** So this amendment is judged by promptness and
smoothness together: a fix that buys smoothness by slowing anything down further is moving away
from the goal, not toward it.

### Design Overview (diagrams)

**1. Take-mode decision.** What a "you have controls" or unpark with no standing goal does, now
that a bank is held directly rather than mapped onto the fixed-rate continuous turn.

```mermaid
flowchart TB
  TAKE["take (off/taking -> m1)<br/>no m2 standing goal to carry"] --> AVG["read averaged bank phi_bar<br/>(estimator's own running average,<br/>already warm every mode)"]
  AVG --> CMP{"abs(phi_bar) &lt; 5 deg?<br/>(profile, tunable)"}
  CMP -- yes --> HDG["hdg_mode = heading<br/>heading_deg = measured heading<br/>(today's behaviour, unchanged)"]
  CMP -- no --> BANK["hdg_mode = bank (NEW)<br/>bank_hold_deg = phi_bar (signed)<br/>heading free-runs, no psi_ref"]
  HDG --> HOLD1["alt_m / ias_kmh captured as today<br/>(apply_set never touches these on a<br/>heading-type command either way)"]
  BANK --> HOLD2["alt_m / ias_kmh captured the same way<br/>-> height and speed hold through the circle (E13)"]
  BANK --> END{"next command"}
  END -- "turn heading / turn L-R [NN] /<br/>stop turn / level flight" --> EXIT["apply_set's existing heading/turn<br/>branches overwrite hdg_mode --<br/>already end bank mode, no change"]
  END -- "speed / altitude" --> STAY["bank_hold_deg untouched,<br/>circle continues (per Q3)"]
```

**2. Speed change, 150 -> 250 (E14), what makes it 20 s instead of 60.** The shaper's own S-curve
(kept, decision 5) is unchanged; what changes is how promptly `theta_i`/collective reach the shaper's
own demand, and whether the engines can take the collective fast.

```mermaid
sequenceDiagram
  participant Pilot as "speed 250" command
  participant Shaper as speed shaper (B, kept)
  participant Pitch as cyclic (D)
  participant Coll as collective (E)
  participant RPM as engine RPM read (NEW: args 40/41, 838/839)
  participant Pedal as pedal (F)
  Pilot->>Shaper: a_f,d up to speed_accel_cap_mps2 (schedule-scaled)
  Shaper->>Pitch: a_f,d ~1.8-1.9 m/s^2 (unchanged formula)
  Note over Pitch: theta_ff now reaches close to atan(a_f,d/g)<br/>within 1-2s (feed-forward split revised,<br/>not the slow trim loop alone)
  Pitch->>Coll: n_d from a_d (unchanged feed-forward)
  RPM->>Coll: engine RPM % this frame (lower engine)
  alt Coll: engine RPM at or above ~93% (level cruise before the command)
    Coll->>Coll: collective rate near its stop/pedal/rate cap -- fast, ~6s to full (E14)
  else Coll: engine RPM spooled down toward ~74% (after a deceleration/descent)
    Coll->>Coll: rate tapered by RPM -- gradual, ~5s (E15 roll-out)
  end
  Coll->>Pedal: torque FF scaled with collective RATE (k_pedal_from_collective_rate, raised)
  Pedal->>Pedal: + proportional ball term (NEW) -- keeps up with the aircraft's own ~0.9/s cap
  Note over Shaper,Pedal: near 230km/h the shaper settles (B, unchanged) --<br/>nose up, collective down, pedals follow, no overshoot
```

### Decisions answered (continuing U1–U8 above)

**Answered 2026-11-24 (user, verbatim), Q1 — collective-increase rate:** *"at higher speed,
collective can be increased faster. At level flight the engines are already at high/normal
output, so increasing collective is no problem. When descending or decelerating or both, the
engines spool down as torque is not needed. Then adding lot's of collective in that state quickly
slows down the rotor... That is why collective increase need to be gradual, when engine RPM is
low initially. When engine RPM is high initially, the collective increase can be fast as well."*
Built as an **engine-RPM-gated collective-rate schedule** (new, see "Collective rate" below),
reading a **new** engine-RPM read (args 40/41, operator 838/839, lower of the two) once its
calibration is confirmed (U9). *(Corrected 2026-11-24: first written as rotor-RPM-gated via
`read_rotor_rpm_pct()`; the user's readings showed that inverts the rule — see C.)*

**Answered 2026-11-24, Q2 — speed-change character:** *"brisk."* Built: the speed channel's own
feed-forward reaches its target promptly (1-2 s), superseding section I's "gentle transition" for
the speed channel specifically, on a take with a speed gap as well as an ordinary command.

**Answered 2026-11-24, Q3 — what ends a held bank:** *"as recommended"* — only a heading-type
command ("turn heading", "turn N left/right", "stop turn"/"level flight") ends it; height and
speed hold through it. Already true of `apply_set`'s shape (finding 1 above); the only new work is
giving the held state (`hdg_mode = "bank"`) the same immunity the existing "heading"/"turn" modes
already have, which it gets for free from the same per-field write discipline.

**Answered 2026-11-24, Q4 — handover mid-roll-out:** *"as recommended"* — keep the 5° rule as
stated; "stop turn" is one phrase. A take at 12° mid-roll-out holds 12° until the player says so
(vignette 5, accepted as a known, named consequence of the rule rather than a defect).

**Answered 2026-11-24, Q5 — pedal rate:** *"The Mi-24 limits pedal movement speed. We have
measurements... From there you can get the actual pedal delta speed."* Measured: the aircraft
itself caps pedal-arg travel at ~0.90-0.91/s (p99 0.72, max 1.29/s across the fourth re-fly's
hand-flown rows) on top of M0's τ ≈ 0.25 s lag; Petrovich's own pedal moved at p99 **0.16/s** —
about 5× below what the aircraft allows. Read as: the law's own commanded pedal rate should be
free to approach the aircraft's ~0.9/s cap; nothing here asks for a *slower* pedal, and finding 1
of the goal check (treating "pedals move more slowly in Mi-24 anyhow" as a request to slow them
further) is explicitly wrong and closed by this answer.

### A. Take rule — E11/E12 (new `hdg_mode = "bank"`)

**Where this lives: entirely in `flight_desired.lua`/`flight_control.lua` (Lua), not a round trip
through body-layer.** The take event (off/taking → m1, no m2 goal to carry) is detected and
measured in Lua already (`reseed_from_measured`, called from `tick`'s mode-edge dispatch); adding
a network hop to ask body-layer "what was the bank" would add latency to exactly the moment
decision 24 requires to be bit-exact, for a value only Lua has first. This also keeps the rule out
of the wire protocol's closed vocabularies — body-layer never states a bank angle, matching
`[[BL-16]]`'s "no LAN message carries a raw flight-axis value" invariant in spirit (this is an
attitude goal, not an axis write, but the same reasoning against a network round trip applies).

- **New `desired` field:** `bank_hold_deg` (signed, degrees), alongside the existing `heading_deg`/
  `turn_dir`/`turn_rate_deg_s`/`turn_style`. New `hdg_mode` value: `"bank"` (today's are `"heading"`
  and `"turn"`).
- **`reseed_from_measured()` (off/taking → m1, no m2 carry) reads the estimator's own averaged
  bank** `φ̄` (the running average already kept warm every mode, LV-0's "A. Estimator" — reused, not
  a new signal) rather than the raw single-frame bank, so a wobbly take cannot flip a 5-6° bank
  across the line (open assumption, "the 5° rule's input," now settled this way).
  - `|φ̄| < 5°` (profile `bank_hold_threshold_deg`, tunable, first cut 5.0 per the user's own
    figure): unchanged — `hdg_mode = "heading"`, `heading_deg` = measured heading.
  - `|φ̄| ≥ 5°`: `hdg_mode = "bank"`, `bank_hold_deg = φ̄`. `heading_deg`/`turn_dir`/
    `turn_rate_deg_s` are cleared (nil) — heading free-runs, there is no reference to chase.
  - `alt_m`/`ias_kmh` are captured exactly as today, in both branches — height and speed hold
    through the held bank for free, no change needed (E13).
- **The law (section D) gets a third `a_r,d` source, not a third mechanism.** Section C's
  `a_r,d = λ·V_t·r_d + …` (turn-rate-driven, what the existing continuous turn and break use) is
  **not** reused for a held bank — finding 2's own point: that mechanism flies the turn rate
  `MAX_TURN_BANK_DEG` produces at the current speed, so a 45° take rolls out to 20°, visibly, at
  the take. Instead, when `hdg_mode == "bank"`: `a_r,d = g·tan(bank_hold_deg)` directly — the
  geometric relation a steady bank implies, bypassing the turn-rate path entirely. Section D's
  existing formula `φ_ff = atan(a_r,d/(g+a_u,d))` then recovers `φ_ff ≈ bank_hold_deg` unchanged
  (in level flight; `a_u,d` near zero), so **no new formula in section D**, only a new source for
  one of its inputs in section C. Turn rate is whatever the held bank and the *current, changing*
  speed produce (`ψ̇ = g·tan(bank_hold_deg)/V_t`) — the turn tightens as speed falls inside the
  held bank, same as a real pilot holding a bank would fly it (the open assumption's own answer:
  "bank, as the user said").
- **Ending the held bank needs no new code.** `apply_set`'s existing `heading_deg ~= nil` and
  `turn ~= nil` branches unconditionally overwrite `hdg_mode`, regardless of its current value —
  they already end `"bank"` the same way they already end `"turn"` today. The **one thing that
  must be added**, so nothing leaks: both branches must also clear `bank_hold_deg = nil` (the
  Co-moving table below is where this is checked explicitly, because exactly this kind of leak —
  a new field a pre-existing branch doesn't know about — is this project's own recorded failure
  mode, `[[BL-B71]]`).
- **E12, mode 2 → mode 1 mid-turn (the "first goes level, then resumes" bug).** This is **not**
  the take-rule case above — the `desired` table is correctly left untouched on the m2→m1 edge
  (`tick`'s own comment: *"`desired` is left exactly as it stood; `law_init_at_take` reads it as
  the unpark seed"*) — `hdg_mode` is already whatever mode 2's standing heading goal was. The bug
  is in `law_init_at_take`'s unpark branch failing decision 24's own bit-exact guarantee for the
  *rate* state, not the attitude: the first frame must seed `φ_i` (or whatever state feeds `φ_ff`)
  from the **measured** bank/turn-rate exactly, so the heading shaper's S-curve starts already
  turning at the measured rate and closes the gap to the standing heading goal by adjusting rate
  smoothly — never by snapping the rate reference to 0 first and re-accelerating into the turn.
  This is a fix inside a function LV-1 already owns and is already touching (for the new `"bank"`
  branch above); it does not need its own stage. **Flagged, not fully traced** — the exact field
  responsible for the "first goes level" transient wants one more read of `law_init_at_take`'s
  unpark branch against the fourth re-fly's own trace (t=366.5/409.5, alignment finding, "Take
  from a bank, heading-hold case") before the implementer writes the fix; the goal-state in the
  table above is what the fix must achieve, not a line number.

### B. Speed changes — E14/E15

**The feed-forward/trim split (section D) is rebalanced for onset, not reverted.** Decision 5
("S-curves, no oscillation") and the "feedback, not a model" principle both survive: what changes
is how much of `θ_d` the feed-forward itself supplies on the first second of a commanded change,
versus how much is left for the several-seconds-slow trim loop to learn.

- **`c_theta` is raised** from 0.5 toward a value close to the full kinematic tilt (the user's own
  figure: "about `atan(a/g)`, slightly more" — about 12° of nose-down for 1.9 m/s², against
  `atan(1.9/9.81) ≈ 10.9°`). First cut: `c_theta = 0.85` (profile), leaving `θ_i` a smaller but
  still real residual to learn — the fuselage-trim unknown section D's own comment names, not
  reintroducing a model of it.
- **The slow trim loop's own time constant (`k_theta_trim`) is unchanged** — it still exists for
  exactly the reason section D gives it, to learn what the feed-forward cannot know. What moves is
  the feed-forward's own share, so the *onset* no longer waits three-trim-time-constants to reach
  the target.
- **Deceleration roll-out (E15) stays `θ_i`-driven, by the same mechanism, not a new one**: as
  speed approaches the target from above, the shaper's own S-curve (B, kept) reduces `a_f,d`
  itself, which both `Δθ_ff` and `θ_i` already track — no separate "roll-out mode" needed; the
  gentleness the user asked for at the very end of a deceleration (collective up over ~5 s) comes
  from the collective side (C below), not from slowing the pitch channel back down.
- **Section I's "gentle transition" on a take with a speed gap is restated for the speed channel
  only** (dated note added to section I above): a take 50 km/h below the desired speed now flies
  the same brisk `c_theta`-led pitch change as an ordinary command (Q2, "brisk"). The *bank* side
  of a take is unaffected by this — section A above is what governs it, and it stays bit-exact and
  gentle by construction (the shaper's own S-curve, never skipped).

### C. Collective rate — E14/E15/Q1, the engine-RPM-gated schedule (corrected from rotor RPM)

> **Corrected 2026-11-24, same day (main loop, from the user's cockpit readings):** gate on
> **engine** RPM, not rotor RPM. User, verbatim: *"In level flight, 170 km/h — engine RPM steady
> at ~93%, rotor RPM steady at ~96%. Fast acceleration — engine RPM ~98-100%, rotor RPM ~88%. Fast
> descent at collective full down — engine RPM ~74%, rotor RPM ~100%. When rotor RPM drops below
> ~85%, the generator trips off -> loss of electrical power. Therefore 85% is the rotor RPM low
> limit."* (`docs/acceptance/2026-11-24-sortie-feedback.md`). The two move in opposite directions:
> spooled-down engines (74%) coincide with the **highest** rotor RPM (100%), so a rotor-RPM gate
> would allow a fast increase exactly when the engines are behind. Therefore:
> - **The schedule below reads engine RPM**: pilot args **40/41** (left/right engine), operator
>   **838/839** (`aircraft-layer/research/2026-11-19-mi24p-readable-args-recon.md`, DCS-BIOS
>   cross-reference, calibration unconfirmed); use the lower of the two. At or above normal cruise
>   output (~93%) → fast; tapering toward ~74% (fully spooled down) → gentle, ~5 s. First-cut
>   thresholds from the user's readings, tunable.
> - **Rotor RPM (arg 42/845) keeps only its existing role**, the reactive floor guard, and the floor
>   is **85% because the generator trips below it** (electrical loss), not a soft preference. A
>   fast acceleration already runs ~88%, so the 5% guard margin above 85% will engage during the
>   brisk accelerations E14 asks for; that interaction is the implementer's to test on the toy
>   plant and the card's to check.
> - **Calibration (U9, reworded):** log args 40, 41, 42 (and 838/839/845) in the flight trace and
>   calibrate against the user's three reference states; until confirmed, the schedule stays off
>   (always "fast", today's behaviour) and the RPM guard stays on its dummy.
>
> Wherever the text below says "RPM" for the schedule, read **engine RPM**; diagram 2's "rotor RPM
> read" participant likewise means engine RPM.

**New, profile-level: `collective_rate_cap_from_rpm(rpm_pct)`.** Replaces nothing — the existing
reactive guards (`collective_rate_cap_near_rpm_floor`, `rotor_rpm_near_floor_margin_pct`) stay
exactly as they are, as the backstop they were always meant to be (alignment finding 3: "the RPM
guard is not the 'gently' the user asked for... the spool-up time is something to anticipate, not
detect"). This is the anticipatory layer above it:

- At/above a `spooled_rpm_pct` threshold (profile, first cut 97%): the collective-increase rate is
  capped only by the existing physical/pedal-margin caps — fast, matching the user's own 1-2 s full
  collective at level cruise (E14).
- Below it, down to the existing reactive margin: the increase rate is linearly tapered toward a
  gentle minimum (profile, first cut consistent with the user's own "~5 seconds" figure for a full
  collective swing starting from a spooled-down state).
- **Decreases are never gated by this** — spooling down is not the hazard; only a sharp *increase*
  while the engines are behind is.
- **One reading drives both E14 and E15 without a manoeuvre-class special case.** A level-cruise
  acceleration finds RPM already near 100% (fast); a deceleration's own roll-out collective-up
  finds RPM drooped from several seconds of low demand (gentle) — the same formula, read at the
  moment the increase is asked for, produces both outcomes the user described without the law
  having to know which manoeuvre it is in.

### D. Pedals — E16/Q5

- **`k_ball_pedal` gains a proportional term.** Today's pedal loop is integral-only on the ball
  (`ṭ_y = λ·K_β·(ball − centre)`); the measured row-4 climb needed a pedal response the pure
  integrator cannot give fast enough (ball grew to 0.12 over ~15 s before the integrator caught
  up). Add `t_y += K_β,p·(ball − centre)` (new profile field `k_ball_pedal_p`, first cut same order
  of magnitude as the existing integral gain) alongside the unchanged integral term — a standard
  PI, not a new loop shape, and finding 2 (never a heading/yaw-rate loop in forward flight) is
  untouched: this is still purely a ball-centring term.
- **`k_pedal_from_collective_rate` (the torque feed-forward) is raised** from 0.25 toward the
  measured ~0.6 the row-4 climb needed per unit collective rate.
  *(Superseded in part 2026-11-30, "Fly it like the pilot", section B: the value is now
  speed-scheduled. 0.6 is kept below 100 km/h, a sortie-10 slot; it is 0.35 at ≥200 km/h, from
  the sortie-9 reference. A stick term of the same shape is added.)*
- **No yaw-rate damping term is added in forward flight.** This resolves the conflict the
  alignment flagged between Q5 and plan F's "finding 2" (never a heading/yaw-rate loop in forward
  flight): Q5's own words are about the aircraft's *physical* pedal-travel limit, not about adding
  a new sensed term — the measured gap (0.16/s commanded against a ~0.9/s aircraft cap) is fully
  explained by the two gain increases above, with no rate-limit anywhere in the pedal path
  currently tighter than the aircraft's own (`OUTPUT_RATE_LIMIT_PER_S = 4.0` is already well above
  it). **Recommendation, not yet a decision needed:** keep finding 2 as stated through LV-1; if the
  raised ball/torque gains do not close the row-10 slow-flight yaw gap (LV-3 scope, not retested by
  this amendment), that is the point at which a yaw-rate term gets its own look, in LV-3, against
  the hover regime's pedal-yaw-loop section (F) rather than bolted onto forward flight.
  **Superseded, 2026-11-27** ("LV-3 amendment", D): they did not close it, and the user asked for
  yaw-based pedal in all flight. LV-3 adds a yaw-rate damper at every speed.

### E. Input shape — E16

**Satisfied by construction, no new mechanism.** "Fast, frequent, small corrections, never one big
delta at a fast rate" is what a rate-limited, feed-forward-led loop running at `law_hz` (30 Hz)
already produces once B–D above let it reach its target promptly: each 1/30 s step moves by a
rate-capped delta, so the output is inherently a sequence of small steps at a fast cadence, not one
jump — the *size* of each correction already shrinks as the remaining error shrinks (the
shaper/integrator combination), which is exactly "gentleness in the size, not the rate" (E16's own
amendment to E7). No profile constant is added for this section; it is the sum of A–D.

### F. Breaks — LV-2, recorded only

The user's own words, for the LV-2 section when it is built: *"Break turn starts fine, but then
nose rises too much and bank smooths soon. Could fly breaks more agressively, it is an escape
manouvre."* No design here — LV-2 is not in scope for this amendment, and designing against one
flight's worth of break feedback before LV-1's own fixes are flown risks tuning around a symptom
B-E above may already change (break entry currently shares the same pitch/collective channels).

### Co-moving Fields

Trigger (6a): `hdg_mode` is written both internally (take, roll-out settle, m2→m1 carry) and
externally (`apply_set`, a wire command), with several fields that must move with it
(`heading_deg`, `turn_dir`, `turn_rate_deg_s`, `turn_style`, and the new `bank_hold_deg`). Grepped
every construction/write site of `desired.hdg_mode` in `flight_desired.lua` at the detached tip:
`clear_desired`, `reseed_from_measured`, `reseed_from_overlay`, `convert_turn_to_heading_for_m2`,
the m2→m1 carry (a deliberate no-op), `apply_set`'s `heading_deg`/`turn` branches, and
`law_init_at_take`/`law_apply_goal` on the `flight_control.lua` side (the one place that *reads*
`hdg_mode` to decide what the law flies).

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `hdg_mode`, `heading_deg`, `turn_dir`, `turn_rate_deg_s`, `turn_style`, `bank_hold_deg` (NEW) | internal | `clear_desired` (mode → off) | all nil/default; next take rebuilds from scratch |
| same | internal (NEW branch) | `reseed_from_measured`, `|φ̄| < 5°` | `hdg_mode = "heading"`, `bank_hold_deg = nil`, `heading_deg` = measured heading |
| same | internal (NEW branch) | `reseed_from_measured`, `|φ̄| ≥ 5°` | `hdg_mode = "bank"`, `bank_hold_deg = φ̄`, `heading_deg`/`turn_dir`/`turn_rate_deg_s` = nil |
| same | internal | `reseed_from_overlay` (off → m2) | `hdg_mode = "heading"` from the overlay's held heading; `bank_hold_deg` must be set nil here too (new field, not yet written by this existing function) |
| same | internal | `convert_turn_to_heading_for_m2` (m1/off → m2, standing turn) | `hdg_mode = "heading"`; `bank_hold_deg` must be set nil here too (same reason — a standing `"bank"` take could reach this edge directly) |
| same | internal (deliberate no-op) | m2 → m1 carry | `desired` untouched; `law_init_at_take`'s unpark branch (E12 above) is what must seed the law's own state bit-exact from whatever `hdg_mode` already is, `"bank"` included |
| same | external (`apply_set`, `heading_deg` branch) | "turn heading", a break's heading target | `hdg_mode = "heading"`, `turn_dir = nil`; **`bank_hold_deg` must be set nil here too** (not written today — the one new write this branch needs) |
| same | external (`apply_set`, `turn` branch) | "turn left/right [no degrees]", "stop turn" (`turn = 0`) | `hdg_mode = "turn"`; **`bank_hold_deg` must be set nil here too** (same, new write) |
| `alt_m`, `alt_ref`, `ias_kmh` | external (`apply_set`, separate branches) | any altitude/speed command, any `hdg_mode` | unchanged by this amendment — already never touch `hdg_mode`/`bank_hold_deg` (finding 1) |

### Tuning constants

All new constants are declared in `flight_profile.lua` (Lua-edited data, this subproject's own
loop-constant convention — no `tuning.py`-equivalent exists outside body-layer, root `CLAUDE.md`):
`bank_hold_threshold_deg` (5.0), the bank-averaging window (reuse `w_v_s`/a similarly-sized new
window rather than inventing a second one — first cut: reuse the existing velocity window's time
constant, since both exist to reject the same vibration), `c_theta` (raised 0.5 → 0.85),
`spooled_rpm_pct` and the gentle-minimum collective rate it tapers to (new), `k_ball_pedal_p`
(new), `k_pedal_from_collective_rate` (raised 0.25 → ~0.6, pending the arg-42 calibration row, U9).
None of these governs anything a `tuning.py` constant already covers — grepped `flight_profile.lua`
in full (reproduced above) and `body-layer/config/defaults.toml`'s flight-control keys
(`MAX_TURN_BANK_DEG`, `MAX_ACCEL_MPS2`) before naming any of them; no existing key overlaps.

### Risks & Unknowns (amendment-specific)

- **`ROTOR_RPM_ARG_PILOT` (42)'s calibration is still unconfirmed** ("value × 100 = %RPM, unless
  the dial goes over 100%" — unverified). The collective-rate schedule in C is only as good as
  this reading; see U9.
- **E12's exact defect is named by its symptom, not its line.** The implementer may find the fix
  is smaller (or in a different function) than `law_init_at_take`'s unpark branch once the trace is
  read against the code directly.
- **`c_theta = 0.85` is a first cut**, like every gain in this plan; LV-1's card (speed
  150→220→150, now reflown) is where it is measured, same posture as the rest of section D.
- **The pedal gain increases (D) are not retested against the slow-flight row (row 10)** in this
  amendment — that row is LV-3 scope per the task's own framing, and per the alignment's "not
  expectations of this amendment" list.

### Decisions Requiring User Input (amendment)

- **Answered 2026-11-24 (user, on the diagram review):** *"accepted, as recommended"* — diagrams
  approved; U9 as reworded (log and calibrate engine/rotor RPM from one flight, schedule and guard
  off until then); U10 inside LV-1's own build, retested on rows 8–9.
- **U9 (reworded 2026-11-24 after the user's RPM readings — the schedule is on engine RPM, args
  40/41/838/839; rotor RPM 42/845 stays the 85% generator-trip floor; see C's correction):**
  calibrate both from one logged flight against the user's three reference states, schedule and
  guard off until then. Original wording kept below for the record.
- **U9 (original): Confirm the rotor-RPM arg-42 calibration before the collective-rate schedule (C) goes
  live, or ship it provisionally?** — recommend: add one calibration row to the (already-being-
  reflown) LV-1 card — hold a steady low-power descent/deceleration until RPM visibly droops on the
  cockpit gauge, compare the `arg_proxy` reading logged in the trace against the gauge by eye, then
  confirm or correct `ROTOR_RPM_ARG_SCALE_MAX_PCT`. Keep `ROTOR_RPM_SOURCE = "dummy"` (today's
  fixed 90%, meaning the new schedule never gentles — same absence of protection LV-1 already
  has today) until that row confirms the scale; never flip `arg_proxy` on blind, since a wrong
  calibration could gentle too little (RPM droop, the original fault) or too much (a brisk
  acceleration the user explicitly asked for becomes sluggish again).
- **U10: Should E12's fix (the "first goes level" unpark bug) get its own focused debugging pass
  before LV-1 ships, or ride inside LV-1's own build and card?** — recommend: inside LV-1 — it is a
  defect in a function (`law_init_at_take`'s unpark branch) LV-1 is already touching for the new
  `"bank"` take-mode seeding, and LV-1's card already has a bank-handover row to retest it against
  (rows 8-9). A separate debugging pass would retest the same code path twice.

## LV-2 amendment (2026-11-27)

Architect pass. Branch `fix/bl16-flight-epoch-bound`, tip `866fb63b` (*"BL-16 LV-2: capture break
explore answers (2 G, less pull, height to 50 m AGL, heading goal)"*), reached here via `lv2-plan`
at the same sha in this worktree's own object store (`feature/bl16-lift-vector-law`'s own tip,
`6a28a6a6`, is not an ancestor of `866fb63b` — the two diverged after LV-1's card pass; harvesting
this amendment back onto `feature/bl16-lift-vector-law` is the main loop's job, not this pass's).
LV-1 is flown and passed (user, verbatim: *"speed change: pass. proceed to next stage"*). Inputs
read in full: `explore-notes.md`'s "LV-2 explore — breaks (2026-11-27)"; this plan's sections B–G,
I, J (as amended 2026-11-24) and diagram 4; `alignment.md` E5/E17 and "Open assumptions"; `aircraft-
layer/research/2026-11-27-mi24p-rotor-engine-limits.md`; `docs/acceptance/2026-11-24-sortie-
feedback.md`'s fourth re-fly break note and `2026-11-27-sortie-feedback.md`. Code read in full for
every break-touching path: `flight_control.lua`'s `law_apply_goal` (break's `desired`→`state` write),
`law_update`'s heading/turn-rate step (the `else` branch, `rate_override_deg_s`), the altitude
shaper's break-floor clamp, and the shortfall chain (`n_d`/`e_u`/`u_c_rate`/`shortfall`/
`theta_speed_give`/`phi_scale`/`theta_i`/`phi_i`); `body-layer/src/belief/crew_console.py`'s
`axes_break_turn`/`axes_break_away`; `body-layer/config/rules/flight.lua`'s `BREAK_TURN_RATE_DEG_S`.

**Correction, same day (coordinator, from the user's own further words):** the user's answer 3
is *both* budgets, not one replacing the other — *"In a break turn, we should not lose more than
100 m of altitude. The 50 m AGL is the safety floor below which we must not descend in a break."*
So: height loss ≤ 100 m from the break's own entry height, **and** never below 50 m AGL (50
replaces the plan's old 40 m break floor; see "D. The floor" below for whether this also moves the
*ordinary*-flight floor). This is settled, not an open decision.

### What reading the code turned up (step 3a), before designing anything new

Three things this amendment needs already exist, and one gap explains the fourth/sixth re-fly's
break complaint better than a gain tune would:

1. **"A break is an ordinary heading goal" is already built, exactly as the user described it.**
   `axes_break_turn`/`axes_break_away` (`crew_console.py`) already compute `target = current ±
   90°`/`current − 180°` and send one `FlightControlGoalRequest(heading_deg=target,
   turn_rate_deg_s=±rate)`; `law_apply_goal`'s `goal.heading_deg` branch is the **one** place a
   break's `desired` reaches `state` — it writes `heading_goal_deg`, the signed
   `rate_override_deg_s`, and snapshots `break_entry_h_m`. There is no separate break state
   machine anywhere in Lua. **Ending needs no new code either**: `law_update`'s own "settling
   clears it" block (Decision 27) clears `rate_override_deg_s`/`break_entry_h_m` the instant
   `in_band_heading` goes true — a break ends by *reaching its heading goal*, nothing else, which
   is already answer 4 (*"just set desired heading as usual and fly to it"*) in full. This
   amendment changes none of this; it is cited so the implementer does not re-build it.
2. **The break's commanded rate has no bank/G cap today.** In `law_update`'s heading step, the
   `else` branch's `rate_limit` is `math.abs(state.rate_override_deg_s)` when a break is active —
   the fixed 40°/s `BREAK_TURN_RATE_DEG_S`, unconditionally, with **no comparison against any
   bank or load limit**. Contrast the ordinary/continuous-turn branch two cases above it, which
   derives its rate *from* a bank cap (`law_turn_rate_at_bank(limits.max_turn_bank_deg, v_t)`) —
   the break is the one heading-rate path in this file that commands a rate with nothing capping
   the resulting bank. At typical break-entry speeds (120–250 km/h) a steady 40°/s turn needs a
   bank well past 80° (`atan(ω·V/g)`), so this path is already relying on something *else* to keep
   the bank sane — and the thing that actually does is the item below, which reduces bank as a
   side-effect of pitching the nose up, not by capping the bank itself. This is the real "G cap"
   gap item 3 of the brief asks after; it is not a separate load-sensing mechanism to invent, it is
   a missing ceiling on an existing rate commanded with none.
3. **The envelope-shortfall chain is class-blind — it is the "too much pull back" bug.** Section G's
   prose gives the break a different absorber order (height, speed, turn rate) from ordinary flight
   (speed, turn rate, height), but the code implementing it (`law_update`, the `shortfall`/
   `theta_speed_give`/`phi_scale` block, right after the collective-rate guards) reads no manoeuvre
   class at all — the same `shortfall = max(0, u_c_rate_nominal − u_c_rate)` feeds
   `theta_speed_give` (pitch back) and `phi_scale` (bank eases) whether or not a break is active.
   Worse for a break specifically: `shortfall` is driven by `u_c_rate_nominal − u_c_rate`, and
   `u_c_rate` is already capped by the RPM-warning ease, the blade-stall margin, the pedal-limit
   margin and (LV-1 amendment C) the engine-RPM-gated schedule — all **rate** caps on how fast
   collective can rise. A break's fast roll-in (bank going 0→60–80° quickly, E5) asks `n_d` to
   jump from 1 toward ~2 in a second or two; if collective's *rate* cannot keep up with that jump
   even momentarily, `shortfall` appears and is converted **immediately** into aggressive pitch-
   back and bank easing — exactly *"roll-in is good, pull back is too much… bank smooths soon"*.
   This is not a gain-tuning symptom; it is the ordinary chain firing during a transient the break
   chain was never given a different answer for. Fixed in C below.

### Design Overview (diagrams)

**1. Break as a heading goal — confirming the existing mechanism, nothing new.** What changes this
amendment is only inside the shaded box.

```mermaid
flowchart LR
  CMD["pilot/voice: 'break left/right'/'break away'"] --> AX["axes_break_turn / axes_break_away<br/>(crew_console.py, UNCHANGED)<br/>target = heading +-90 deg / -180 deg<br/>rate = BREAK_TURN_RATE_DEG_S (40 deg/s)"]
  AX --> WIRE["FlightControlGoalRequest<br/>heading_deg, turn_rate_deg_s<br/>(UNCHANGED wire)"]
  WIRE --> APPLY["law_apply_goal (UNCHANGED)<br/>writes heading_goal_deg,<br/>rate_override_deg_s, break_entry_h_m"]
  subgraph NEW["LV-2: what changes"]
    RATE["heading-rate step<br/>rate_limit = min(|rate_override|,<br/>law_turn_rate_at_bank(break_max_bank_deg, V_t))"]
    CHAIN["shortfall chain, class-aware (C)<br/>break: height gives before pitch/bank"]
  end
  APPLY --> RATE --> CHAIN --> OUT["phi_d, theta_d, u_c (law_outputs)"]
  CHAIN -. "in_band_heading" .-> SETTLE["settling clears rate_override/<br/>break_entry_h_m (UNCHANGED, Decision 27)"]
```

**2. Priority chain for a break, as it will actually run.** Height is consulted *before* the
shortfall reaches pitch or bank, not after (today it never is consulted at all — §3 above).

```mermaid
flowchart TB
  S["shortfall this frame<br/>(u_c_rate_nominal - u_c_rate, UNCHANGED source)"] --> Q{"class == break<br/>AND height above<br/>break_floor + margin?"}
  Q -- "yes: height has budget" --> H["absorb via height:<br/>scale theta_speed_give/phi_scale input<br/>toward 0 (new, profile-scheduled on margin)<br/>-- altitude reference keeps sinking<br/>toward the break floor instead"]
  Q -- "no: at/near break_floor,<br/>or class != break" --> P["ordinary chain (UNCHANGED):<br/>theta_speed_give (pitch back),<br/>then phi_scale (bank eases)"]
  H -.->|"margin shrinks toward 0"| P
```

### B. Shape and G — the bank/rate cap (item 2 and 3 of the brief)

**New profile constants**, break-specific, so ordinary flight's own `max_turn_bank_deg` (20°) is
untouched:

- `break_max_bank_deg` — first cut **65°**. Chosen to land inside E5's own target window (60–80°)
  and close to the ~2 G the user accepts momentarily (`n = 1/cos(φ)`; 60° → 2.0 G exactly, 65° →
  2.37 G — deliberately a touch above 2.0 G rather than below it, since the user's own figure was
  "about 2 G", and the rate-cap below, not this angle alone, is what actually bounds the load a
  break reaches in practice: see the note on `n_d` below).
- **The heading-rate step's `else` branch gains one line**: when `state.rate_override_deg_s ~=
  nil` (a break), `rate_limit = math.min(math.abs(state.rate_override_deg_s),
  law_turn_rate_at_bank(profile.break_max_bank_deg, measured.v_t_mps))` — reusing
  `law_turn_rate_at_bank`, the same function the ordinary continuous-turn branch already calls
  with a different bank argument, not a new formula. `accel_limit` (the roll-in rate) is derived
  from this same capped `rate_limit` exactly as today (`rate_limit / profile.t_roll`).
- **Effect, by speed**: at 250 km/h, 40°/s would need ~75° bank (close to the cap, so the break
  flies near 40°/s, close to today); **main-loop correction:** `atan(ω·V/g)` gives 67° at 120,
  74° at 180, 79° at 250 km/h, so the 65° cap binds at all three card speeds — steady rate at 65°
  is ~36 / 24 / 17°/s (90° in ~2.5 / 3.7 / 5.2 s). The cap only binds where the commanded rate would otherwise ask for more
  bank than `break_max_bank_deg` allows — exactly "steep bank angle … to get a fast turn rate" (the
  turn rate is a *consequence* of flying to the bank/G cap, the same relationship ordinary turns
  already have with `max_turn_bank_deg`, not a second mechanism).
- **This does not, by itself, fix "too much pull back."** The resulting `n_d` from a capped bank
  alone is already ≈ 2 G by construction (`a_r_d = g·tan(break_max_bank_deg)`, feeding `law_phi_ff_
  deg`/`law_lift_length_g` exactly as section D/E already do) — the pitch-back/bank-easing the user
  reports comes from the **collective's own rate lagging the roll-in**, not from the target bank
  being too large. That is section C.

### C. Height gives first in a break (item 3's real fix, from §3 above)

**New, class-aware shortfall routing** — the one place `law_update`'s shortfall block changes:

- **Manoeuvre class, derived, never stored** (G's own stated design, now actually read):
  `class = "break"` if `state.rate_override_deg_s ~= nil`, else unchanged. (`low_slow_rpm`'s own
  class is out of this amendment's scope — LV-3.)
- **`break_floor_agl_m` (new, 50.0, see "D. The floor" below)** replaces `limits.floor_agl_m` only
  in the break-floor clamp the altitude shaper already computes (`break_floor = max(limits.
  break_floor_agl_m, state.break_entry_h_m − limits.break_max_height_loss_m)`, same formula,
  one constant swapped).
- **`height_margin_m = measured.h_m − break_floor`**, read at the same point in `law_update` the
  shaper already computed `break_floor` (hoisted one step earlier if needed so the shortfall block
  can read it; no second computation of the formula).
- **A new profile band, `break_height_give_band_m` (first cut 30.0)**: `height_available_frac =
  clamp(height_margin_m / break_height_give_band_m, 0, 1)` — 1 with plenty of height above the
  floor, ramping to 0 as the aircraft nears it.
- **The shortfall feeding `theta_speed_give`/`phi_scale` is scaled by this fraction only in break
  class**: `effective_shortfall = (class == "break") and (shortfall * (1 − height_available_frac))
  or shortfall`. With height to spare, `effective_shortfall ≈ 0` — no pitch-back, no bank easing —
  and the vertical loop's own `e_u` integrator (`u_c_i`, unchanged) is left to under-track `a_u,d`,
  which is exactly "height gives": the altitude reference itself sinks toward the break floor
  rather than the aircraft fighting to hold it with pitch or a shallower bank. As height runs out,
  `effective_shortfall` rises back toward the full `shortfall` and the ordinary absorbers (speed,
  then turn rate) take over near the floor — the order the user answered (U3, break: height,
  speed, turn rate), finally implemented rather than only described.
- **Nothing about the ordinary (non-break) chain changes** — `class != "break"` keeps
  `effective_shortfall = shortfall` exactly as today, so LV-1's own cards are not retested by this.

### D. The floor — both budgets, and whether the 50 m is break-only

**Superseded 2026-11-28** ("M3 amendment", A): one floor, `limits.floor_agl_m` = 50, for every goal
(user: *"one floor is better, use 50 m"*); `profile.break_floor_agl_m` is removed and the break floor
is `max(F_eff, entry − 100 m)`. The 100 m loss budget is unchanged.

The user's words apply to a break specifically (*"below which we must not descend **in a break**"*).
`limits.floor_agl_m` (40.0) is shared today by the break-floor clamp **and** the ordinary chain's
own passive height-giving and the unpark seed clamp (`flight_control.lua:2612-2613`) — raising it
globally to 50 would also raise the floor for ordinary flight and the unpark seed, which the user
did not ask for here (though it would match this project's own recorded 50–800 m AGL operating
envelope). **Kept separate, deliberately, to not expand scope silently**: a new
`break_floor_agl_m = 50.0` is added beside the unchanged `floor_agl_m = 40.0`; only the break-floor
clamp (section C above) reads the new one. `break_max_height_loss_m` (100.0) is unchanged — both
budgets apply together, exactly as the correction states (`break_floor =
max(break_floor_agl_m, break_entry_h_m − break_max_height_loss_m)`, the same `max()` shape as
today, so whichever is more restrictive at a given entry height still wins).

### E. U6 (a break entered slow turns more gently) — already satisfied, no new mechanism

Unchanged from the original plan's own claim: the roll-in's `accel_limit` is `heading_accel_cap *
schedule_g` (section B, kept), and `schedule_g` falls toward `profile.schedule_gain_min` at low
speed regardless of manoeuvre class. A break entered at ~100 km/h therefore ramps into its turn
rate more slowly than one entered at 250 km/h, with no break-specific code — confirmed by reading
the code (not re-derived), so no new constant is added for this item.

### F. The RPM/G-load items routed here from debug round 3 — status

Per the task brief: **both remain deferred, unbuilt, recorded only** — not retroactively built by
this amendment, since neither was asked for in items 1–4 and building either now risks tuning
against one flight's worth of symptom before this amendment's own fix is flown:

- **A general ordinary-flight G-load cap above 200 km/h** (1.8 G light / 1.5–1.6 G combat,
  tighter above 2 000 m or in turbulence, `aircraft-layer/research/2026-11-27-mi24p-rotor-engine-
  limits.md`) — this is a cap on *ordinary* flight's own accel demand, separate from the break-
  specific `break_max_bank_deg`/~2 G allowance just built; nothing here reads or enforces it.
- **Keeping rotor RPM ≥ 92 % at high speed** (a *proactive* floor, stricter than the existing
  *reactive* backstops this amendment relies on and leaves untouched: `rotor_rpm_warning_pct =
  88.0`'s ease guard, `rotor_rpm_floor_pct = 85.0`'s generator-trip floor, and the engine-RPM-gated
  collective schedule from the LV-1 amendment). Those three already exist and already bound a
  break's collective-rate excursions; a 92 % anticipatory floor is a different, additional
  mechanism and stays recorded-only.

### Tuning constants

All new, in `flight_profile.lua` (this subproject's loop-constant convention, no `tuning.py`
equivalent outside body-layer): `break_max_bank_deg` (65.0), `break_floor_agl_m` (50.0),
`break_height_give_band_m` (30.0). `break_max_height_loss_m` (100.0, `flight_control.lua` limits
table) is unchanged — confirmed by reading `flight_profile.lua` and `flight_control.lua`'s limits
table in full (widened 4a rule) before naming any of these; none overlaps an existing key.

**Non-finite check (standing rule).** `break_max_bank_deg`, `break_floor_agl_m` and
`break_height_give_band_m` are boundary floats read from profile/limits data the same way every
other constant in these tables is — the implementer checks each with `math.isfinite`-style
guarding (or the project's established pattern for these tables) the same way the other limits in
`flight_control.lua`'s bounds tables already are, per the architect/implementer/reviewer standing
rule on boundary floats (merged to `main` as `c0d8af86`).

### Co-moving Fields

Trigger (6a) checked: a break is a phase the law tracks via `rate_override_deg_s`/
`break_entry_h_m`, written both externally (`axes_break_turn`/`axes_break_away` → `goal.heading_deg`
+ `goal.turn_rate_deg_s`) and internally (settling clears both). **This amendment adds no new
persisted field** — `class` is derived fresh every frame from the existing `rate_override_deg_s`
(never stored), and `break_floor_agl_m`/`break_height_give_band_m` are profile constants, not
state. The full construction/write/clear table for `rate_override_deg_s`/`break_entry_h_m` is
already in the original plan's own Co-moving Fields section above (`law_apply_goal`'s `turn`/
`heading_deg` branches, the settling clear in `law_update`) and is unchanged by this amendment — no
new row is owed because no new field exists to leak.

### Tests

- Bank/rate cap: at 250 km/h a break commands bank approaching `break_max_bank_deg` (within the
  toy plant's settle tolerance), not the kinematic bank a bare 40°/s would imply; a speed low enough
  that 40°/s needs less than 65° (below ~105 km/h) shows the cap not binding.
- Height-gives-first: with the plant's collective rate artificially capped low (simulating a
  roll-in collective lag), a break entered with height to spare shows altitude sinking and
  `theta_i`/`phi_scale` essentially untouched; the same scenario entered near `break_floor_agl_m`
  shows `theta_speed_give`/`phi_scale` engaging at close to today's (pre-amendment) strength.
- Floor: `break_floor_agl_m` (50) binds instead of `floor_agl_m` (40) for the break-floor clamp;
  the ordinary chain's own floor and the unpark seed clamp are unaffected (still 40).
- Settle: unchanged from the original plan's own break tests (in-band heading clears
  `rate_override_deg_s`/`break_entry_h_m` the same frame, nothing left wound up).
- Regression: every LV-1 card scenario (`class != "break"`) produces bit-identical
  `effective_shortfall == shortfall`, i.e. no behaviour change outside break class.

### LV-2 card (rewritten against the answers)

SAU off before every take (U4, unchanged project-wide rule). Break left and right at 120, 180 and
250 km/h (watch: steep bank reached promptly, **little to no nose-up**, ball centred, speed near
entry, height loss ≤ 100 m and never below 50 m AGL, roll-out on the break heading); break away;
one break started at about 70 m AGL (both budgets should bind: the 100 m loss and the 50 m floor —
watch which one actually limits the sink at that entry height); one break entered at about 100
km/h (gentler roll-in, U6, no hand-back); one break entered already near the rotor-RPM warning
threshold (88 %) — e.g. right after a hard pull or a high-power climb, not a dummy toggle (the RPM
read is now live, `arg_proxy`, not `"dummy"` — the original card's "lowered `ROTOR_RPM_DUMMY_PCT`"
row no longer applies and is replaced by this one). Each row: note whether the fix reads as *"roll-
in good, pull-back gone"* against the fourth re-fly's own words, or whether the shortfall is still
reaching pitch/bank sooner than the margin band predicts — that comparison is this card's real
pass/fail, more than any single number.

### Risks & Unknowns (amendment-specific)

- **`break_max_bank_deg = 65°` and `break_height_give_band_m = 30 m` are first cuts**, like every
  gain in this plan — the card above is where they are measured, not derived analytically; 65°
  sits inside E5's 60–80° window but the resulting G depends on how close to the cap a given entry
  speed actually drives the bank.
- **The height-gives mechanism trades a known problem (pitch-back) for a new one (sink rate)** —
  if `break_height_give_band_m` is too wide, a break could sink more briskly than the fourth re-
  fly's own complaint anticipated; the card's 70 m AGL row is where this is checked against the
  50 m floor rather than discovered in a flight.
- **Interaction with the LV-1 amendment's engine-RPM-gated collective schedule (section C there)
  is untested until this card flies** — a break's roll-in is exactly the brisk-acceleration case
  that schedule already anticipates (collective fast when engine RPM is near 100 %), so the two
  mechanisms may already cooperate; if the card shows collective still lagging the bank, the
  schedule's own thresholds (not this amendment's height-gives logic) are the first place to look.
- **The deferred G-load cap and the 92 % RPM floor (F) stay unbuilt** — if the card's high-speed
  break rows show RPM or load excursions the existing reactive backstops do not catch cleanly,
  that is the point at which either gets its own look, not retrofitted blind into this amendment.

### Decisions Requiring User Input (amendment)

- **U11: Does the new 50 m break floor also move the ordinary-flight floor (`floor_agl_m`, still
  40 m) and the unpark seed clamp?** — recommend: no, keep them separate (`break_floor_agl_m`,
  new, 50 m, break-only; `floor_agl_m`, unchanged, 40 m, everything else) — the user's own words
  named the break specifically, and widening to ordinary flight is a separate, if plausible
  (matches the project's own 50–800 m AGL operating-envelope note), change this amendment was not
  asked to make. Flagging rather than deciding silently, per "do not expand scope silently."

**Answered (user, 2026-11-27, verbatim):** *"U11, only breaks"* — `break_floor_agl_m` (50 m) is
break-only; ordinary flight and the unpark seed keep `floor_agl_m` (40 m). Diagrams (throwaway
artifact): *"diagrams approved"*.
**U11 REVISED 2026-11-28** by the user's M3 answer *"one floor is better, use 50 m"*: see "M3
amendment", A (one floor; the unpark seed clamp is removed, E10).

**Plan-check CONCERNS resolved (main loop, 2026-11-27):** `alignment.md` Finding 1 — 65° binds at
every card speed, so a break sits at ~2.37 G for seconds, above the user's own *"about 2 G"*.
**`break_max_bank_deg` first cut is 60° (2.0 G)**, not 65°, matching the user's figure; still a
`flight_profile.lua` tunable the card measures. Steady rate at 60°: ~32 / 21 / 15°/s at 120 / 180 /
250 km/h. Where this section says 65°, read 60°.

### LV-2 fix pass (2026-11-27, `review-lv2.md` required fix 1) — "Effect, by speed" corrected

The two paragraphs above (and this section's own "steady rate at 60°: ~32/21/15°/s" figure) assumed
the bank/rate cap bound as soon as a break was commanded. It did not: section B's `rate_limit` was
correctly capped, but the `a_ref` formula feeding `r_ref` toward it reused the *ordinary*
`omega_heading` (0.3) — a critically-damped 2nd-order step response peaks at `err·ω/e`, independent
of speed and of any ceiling above that peak, so a bare 90° break error only ever drove the rate to
~9.95°/s at every speed, regardless of `break_max_bank_deg`. The cap this section built had,
almost always, nothing to cap (full finding and the measured numbers: `review-lv2.md`).

**Fix, same scope as section B, no new mechanism**: a second, break-only shaper bandwidth,
`break_omega_heading` (first cut **1.0 rad/s** — its own natural peak rate for a 90° error,
`90·1.0/e ≈ 33.1°/s`, exceeds every card speed's bank-derived cap, ~14–29°/s, so the cap now binds
at 120 km/h to ~97% and fully at 180/250 km/h), used only while `state.rate_override_deg_s ~= nil`
(the same test section B's own `rate_limit`/`accel_limit` selection already uses). `zeta` is
unchanged and shared — the shaper's own reference (`r_ref`/`psi_ref`) stays critically damped, zero
overshoot by construction, confirmed numerically independent of the cap. Ordinary (non-break)
heading flight reads `omega_heading` exactly as before — bit-identical, confirmed by the full
pre-existing regression suite and a new pinned test.

**Real numbers, toy-plant (closed loop through the real heading error, shipped profile), replacing
the two paragraphs above**:

| speed | 90° break: peak bank / 90%-of-turn time | ordinary 90° turn (unaffected) | 90° break overshoot | 180° break-away overshoot |
|---|---|---|---|---|
| 120 km/h | ~56° / ~5.4 s | ~23° / ~15.4 s | ~5.5° | ~10.1° |
| 180 km/h | ~63° / ~6.2 s | ~23° / ~20.9 s | ~5.4° | ~8.9° |
| 250 km/h | ~64° / ~7.3 s | ~23° / ~28.1 s | ~5.4° | ~6.9° |

The break is genuinely faster than before at every speed (previously it was not — both pre-fix
break and ordinary turns converged on the same ~10°/s shaper-limited peak) and now actually flies
close to the 60° bank cap rather than well under it.

**Known residual, not fixed by this pass, flagged for the card and for the user**: the real
(lagged) heading overshoots the break's own target by ~5.4–5.5° for a 90° break and ~7–10° for a
180° break-away, because the aircraft's own bank cannot reverse instantly once the shaper starts
decelerating — a single overshoot-and-settle (confirmed by zero-crossing count, never more than
one reversal), not sustained oscillation, but not the "no overshoot" this section's own earlier
text assumed either. This is a property of flying the turn *faster* (present at any
`break_omega_heading` above ~0.5, growing with the bandwidth) — the SHAPER's own reference is still
overshoot-free by design (zeta=1); it is the toy plant's own first-order bank lag, reached once the
break is fast enough to expose it, that overshoots. Not addressed here (would need a lookahead/
anticipation term ahead of the deceleration, a separate mechanism, out of this one-constant fix's
scope) — added to the LV-2 card's own "roll-out on the break heading" watch line for a live read
against these measured figures.

## LV-2 rework amendment (2026-11-28)

**Diagrams approved (user, verbatim, 2026-11-28):** *"break plan ok"* — reviewed as the throwaway
artifact https://claude.ai/artifact/HPQAEpYd11UibGVcc5SqE5 (this section's two diagrams plus a
by-channel change table).

**Plan check CONCERNS on BE6 settled (user, verbatim, 2026-11-28):** *"go with 'A, ease bank
too:'"* — the question (`alignment.md`, "Plan check — 2026-11-28 — LV-2 rework"): near the floor,
does bank ease together with the collective so the turn really slows (A), or does bank stay at 30°
unless collective alone fails (B)? **A**: in the RECOVERING regime the bank eases as the collective
comes up — ordinary recovery, not only the safety-net exception. Section B's "fixed 30°" is
amended accordingly in "LV-2 rework — BE6 amendment" below.

Architect pass. Branch `fix/bl16-flight-epoch-bound` (pushed as `feature/bl16-lift-vector-law`),
tip `7773b8ef`. Supersedes the collective/vertical-channel design of "LV-2 amendment (2026-11-27)"
section C and the bank cap of section B — the first LV-2 card flew and failed
(`docs/acceptance/2026-11-28-sortie-feedback.md`, first sortie): roll-in to 66° overshoot, the
vertical loop demanding full collective to hold altitude at that bank, full collective pitching
the nose to +19° against full forward cyclic, IAS 213 → 120, then the pitch integrator winding to
−1 under the saturation and the nose falling to −52° once bank came off — h_ref 190 → 45 m, below
the 50 m floor. Inputs read in full: `explore-notes.md` "LV-2 re-explore — what a break turn
actually needs" and its five follow-up answers (the specification); `alignment.md` "Goal check —
2026-11-28 — LV-2 rework", BE1–BE10, the open assumptions and Findings 1–6 (every finding answered
below); `docs/acceptance/2026-11-28-sortie-feedback.md` (sortie 1's trace reading); the existing
"LV-2 amendment"/"LV-2 fix pass" sections above, read in full before changing them (not re-derived).
Code read in full for the paths this touches: `law_apply_goal`'s break branch (~L676–722),
`law_init_at_take`'s default/seed bookkeeping (~L930–945), `law_update`'s heading-rate step
(~L1137–1218), the altitude shaper and break floor (~L1236–1378), the desired-acceleration/
collective block (~L1433–1686), the inner tilt-loop integrators (~L1738–1748), the settling clear
(~L1840–1849), the unpark carry-over (~L3572–3593), and `law_outputs` (~L1895–1931).

### Why this amendment is judged (restated from `alignment.md`)

A break is the pilot's escape: heading changed fast, speed and rotor kept, height spent as the
currency — never the ground. The first design chased a *trajectory* (hold this much height loss,
solve for whatever lift vector that needs) and the solve demanded more collective exactly when bank
was steepest, which is what pitched the nose into the sky. The rework instead sets an *attitude*
(bank, pitch, a deliberate collective offset) the way the user actually flies it, and lets height be
whatever falls out — never commanding the vertical channel to fight for a number.

### A. What changes and what does not

| | old design (failed) | rework |
|---|---|---|
| Bank target | `break_max_bank_deg = 60°` (2.0 G) | **30°** (profile value, "for now" — BE1, Q1) |
| Pitch | — (no separate target; fell out of `a_u_d`'s climb/descent demand) | unchanged mechanism: the speed loop's own `a_f_d`/`theta_d` — "whatever holds entry speed" (BE2) — **no new code** |
| Collective | `a_u_d` tracks the break-floor altitude reference; `u_c_ff` solves for whatever lift length that bank+climb-demand needs | `a_u_d` blended toward **0** (no climb/descent demand) plus an explicit **drop** below level-flight trim, both scaled by the same release fraction (D) |
| Pedal | ball-centred (unchanged) | unchanged — **no new code** |
| Near-floor/no-margin safety net | `effective_shortfall` (height-gives) feeds `theta_speed_give`/`phi_scale` | **kept, same formula**, now gated by the widened release fraction (D) — this is what makes bank "come off" when collective genuinely cannot keep up (BE6), not a second mechanism |
| Roll-out height | shaper drives back to the standing `alt_goal_m` (implicit climb back) | **the height reached becomes the new standing goal** (E) — supersedes Decision 29's "a break never writes `alt_goal_m`" |
| Pitch-loop anti-windup | freezes `t_p`/`t_r` only at their *own* ±1 bound | freezes at the **combined output's** ±1 bound too (F) — a generic law fix, every regime, not break-specific |

### B. Bank — 30°, unchanged mechanism

`break_max_bank_deg: 60.0 → 30.0`. The rate-cap mechanism (section B of the earlier LV-2 amendment,
`law_turn_rate_at_bank(profile.break_max_bank_deg, v_t)` feeding `rate_limit`) is untouched — it is
exactly what turns "set a bank" into "a bank-derived turn rate." `break_omega_heading` (1.0) is also
unchanged: its natural peak rate for a 90° step (~33°/s) still exceeds every card speed's
30°-derived rate ceiling (9.7/5.8/4.7°/s at 120/200/250 km/h, BE5's table), so the cap binds
immediately and fully at every speed — "steep bank quickly" (BE1) falls out with no new tuning.
`break_max_bank_deg` is **not** scaled by margin or by anything else: the bank target is 30°
whenever a break is active, full stop — BE7's "steeper than ordinary turn's bank, even with no
height to spare" settles this directly (Finding 2's "just command more turn rate" reading is
answered: the ordinary 20° cap never applies to a break, by construction, regardless of margin). What
*does* ease the bank when it genuinely must (BE6) is the existing `phi_scale` safety net in D, not
this cap.

At 30°, the coordinated-turn lift length is `1/cos(30°) ≈ 1.15` — nowhere near the old 60°/65°
design's ~2 G. This is why the rework is materially safer even before the collective redesign in D:
holding altitude at 30° never demands a dramatic collective jump the way holding it at 60°+ did.

### C. Pitch — unchanged, no new mechanism

Confirmed by reading the code, not re-derived: `a_f_d` is driven by the ordinary speed shaper
(`v_ref` tracking `state.speed_goal_mps`, the *standing* commanded speed, untouched by a break) with
`k_speed_error` feedback, exactly as today. A break does not freeze or re-capture a separate "entry
speed" goal — it keeps using whatever `speed_goal_mps` already was, so a break called mid-
acceleration does not silently lose the commanded speed (the open assumption "which speed is kept,"
answered). `theta_d` (pitch target) is whatever that speed-hold produces; the user's own "≈ −10°" is
an outcome, not a target (BE2). No profile constant changes here.

### D. Collective & the vertical channel — the attitude-manoeuvre redesign (the sortie's actual fix)

**New state, co-moving with the break (full table in "Co-moving Fields" below):**
`break_entry_ias_kmh` — IAS at the moment a break's heading goal is applied, captured the same
frame and cleared the same way `break_entry_h_m` already is. Needs one new cached-from-measured
field, `state.measured_ias_kmh` (written every `law_update` frame exactly as `measured_v_t_mps`
already is at ~L1817/L938), since `law_apply_goal` has no access to the live `measured` table —
the same reason `measured_v_t_mps` exists.

**1. The release fraction (widens the existing `height_available_frac`, not a new mechanism).**
Hoisted right after `break_floor` is computed (~L1278), so both this section and the shortfall
block below (today's ~L1618–1634) read the same value:

```
height_margin_m = measured.h_m - break_floor
sink_lead_m      = profile.break_recovery_lead_s * max(0, -state.w_ref)   -- lead grows with sink rate (Finding 3)
effective_band_m = max(profile.break_height_give_band_m, sink_lead_m)
break_release     = clamp(height_margin_m / effective_band_m, 0, 1)        -- 1 = plenty of height, 0 = at/near the floor
```

`break_recovery_lead_s` (new, first cut 4.0 s) is what makes the near-floor reaction start *before*
the floor rather than at it (Finding 3): a break sinking faster gets a wider effective band, so the
recovery (D.2/D.3 below, and the existing `phi_scale` safety net) engages earlier. At `break_release
= 0` from the very first frame (a break called at 55–70 m AGL, BE7), the mechanism below falls
straight into "fully held," which is exactly BE7's "holds height and turns faster than ordinary"
with no separate entry-time branch needed.

**2. `a_u_d` is blended, not zeroed outright — and terrain safety always wins.** The ordinary
formula (today's `a_u_d`, unchanged, call it `a_u_d_ordinary`) still runs every frame, since M3's
terrain look-ahead (`w_floor`/`terrain_binding`, computed earlier at ~L1313–1321) must keep working
unconditionally through a break (the "terrain ahead during the break" open assumption):

```
a_u_d = terrain_binding and a_u_d_ordinary
     or ((1.0 - break_release) * a_u_d_ordinary)     -- only while class == "break"
```

`terrain_binding` (M3) overrides the release outright — ground/terrain safety never yields to the
attitude manoeuvre (E8's "envelope first"). Away from terrain and with height to spare
(`break_release = 1`), `a_u_d = 0`: no climb/descent is demanded at all, which is what lets the
aircraft actually sink rather than fight to hold a sinking reference (the sortie's root cause,
removed). As the margin shrinks, `a_u_d` fades back toward the full ordinary (height-tracking)
value — collective is asked to arrest the sink before the floor, not at it.

**3. The explicit collective drop — "collective visibly goes down ~20–30%" (BE1), in command-domain
units, not solved from a trajectory:**

```
speed_scale = clamp((break_entry_ias_kmh - break_drop_speed_low_kmh)
                     / (break_drop_speed_high_kmh - break_drop_speed_low_kmh),
                     break_drop_speed_scale_min, 1.0)
break_drop  = profile.break_collective_drop_frac * speed_scale
u_c_ff      = k_lift_ff * (n_d - 1.0) - ((not terrain_binding) and break_release * break_drop or 0.0)
```

(`n_d = law_lift_length_g(a_f_d, a_r_d, a_u_d)`, unchanged formula — fed the blended `a_u_d` from
D.2, so at `break_release = 1` away from terrain, `n_d` is already the "level, no climb" lift length
for the current bank/speed, ≈1.15 at 30°, and `u_c_ff` additionally subtracts the drop on top of
that — literally "less collective than level flight needs," the mechanism the user described.) At
100–120 km/h entry, `speed_scale ≈ 0.5–0.6` — "about half the collective drop" (BE/Q4). At 180 km/h
and above, `speed_scale = 1.0` — the full drop. The drop fades to 0 the same way `a_u_d` fades back
(both gated by `break_release`, and both suppressed outright when `terrain_binding`), so there is
one release fraction, not two independently-tuned ones.

> **Superseded in part 2026-11-30** ("Fly it like the pilot (2026-11-30)", section A). Two claims
> above were wrong. (1) "`a_u_d = 0`: no climb/descent is demanded at all": the integrator still
> runs `k_collective × (0 − a_u)`, which holds the vertical acceleration at zero. At 224 km/h that
> regulator drove the sortie-6 pitch wobble through the collective → pitch coupling. (2) The drop
> `0.25` "is the 20–30 % lever-travel drop": in command units (−1..+1) it is 12.5 %. The break
> collective is now **set and held**: `u_c_entry − break_drop × s_turn`, with
> `break_collective_drop_frac` 0.55, blended out by `break_release` and zeroed by any protective
> binding. D.2's `a_u_d` blend remains, for the unheld share. **Revised 2026-11-30 after sortie
> 10:** `break_release` is also scaled by the height to spare at entry (`s_h`, section A there), so
> a low break is the ordinary height-holding turn from the start, and the collective is one-way in
> the turn.

**4. The existing near-floor safety net is kept, unchanged in formula, now gated by the same
fraction.** Today's `effective_shortfall = shortfall * (1.0 - height_available_frac)` (LV-2
amendment, section C) stays exactly as written — `height_available_frac` is simply `break_release`
from D.1, computed once. This is what makes bank genuinely "come off" (BE6) when the modest ~1.15 G
collective recovery still cannot keep up (an engine still spooling down from a prior manoeuvre, say)
— `phi_scale` eases the bank *as a consequence of a real shortfall*, not as a scheduled function of
margin. Most breaks at 30° never reach this: BE6's "comes off" is the exception path, not the
common one, which is the point — at the old 60–65° cap it was the common path, and that was the bug.

**No change to the RPM-warning ease, blade-stall, pedal-limit or engine-RPM-gated collective-rate
guards** — they are symmetric in sign only for *increases*; a break's collective is now mostly
*decreasing* at entry (D.3), which those guards never throttle. Only the anti-windup check at
`u_c` (unchanged, "Section H" today) still applies.

### E. Roll-out — level at the height reached (supersedes Decision 29)

**Decision 29 REVISED 2026-11-28.** Decision 29 and its restated comment ("a break replaces only
the heading goal," ~L1261) assumed the standing `alt_goal_m` is never touched by a break, so the
shaper drives back to it once the break settles — Finding 1 showed this means an uncommanded climb
back to the pre-break height, contradicting the user's own *"restore to whatever is needed for
level flight"* and BE8. The settling block (today's ~L1847–1849, the same frame `rate_override_
deg_s`/`break_entry_h_m`/`break_entry_ias_kmh` clear) gains one more write:

```
if state.alt_goal_ref == "agl" then next_state.alt_goal_m = measured.h_m
else                                 next_state.alt_goal_m = measured.asl_m end
```

(Either branch makes the shaper's own `alt_goal_agl` formula evaluate to the current height at that
instant — `asl_m - h_m` cancels for the baro branch — so there is no step in the reference, only a
redefinition of what "home" means from here.) The player re-commands a height if they want one
(BE8); nothing climbs on its own. This is the one place this amendment writes `alt_goal_m` from
inside `law_update` rather than from a desired-state command — flagged because it is a genuine,
deliberate exception to "a break never writes `alt_goal_m`," not a silent one.

### F. Pitch-loop anti-windup — all regimes, not break-specific

**The sortie's second failure, independent of the break redesign above.** Today's freeze condition
(`(state.t_p >= 1.0 and d_t_p > 0.0) or (state.t_p <= -1.0 and d_t_p < 0.0)`, ~L1740–1745) checks
only `t_p`'s *own* bound. But the value actually clamped at write time is the **combined** output,
`u_pitch = t_p + k_theta*(theta_d - pitch) - k_q*theta_rate` (`law_outputs`, ~L1899–1900) — and that
combination can saturate at ±1 while `t_p` itself is still well inside [-1, 1], because the
proportional/damping terms can carry the sum past the bound on their own. That is exactly the
sortie: full forward cyclic (`out_pitch = -1`) from t = 63.3 while `t_p` kept integrating toward −1
because its *own* value hadn't hit the bound yet — by the time it got there (wound up), bank had
come off and the nose fell to −52°. **Fix: estimate the combined output before deciding whether to
freeze, using the same terms `law_outputs` uses:**

```
u_pitch_est = state.t_p + profile.k_theta * (next_state.theta_d - measured.pitch_deg)
            - profile.k_q * (measured.theta_dot_deg_s or measured.q_deg_s)
d_t_p = profile.k_theta_i * (next_state.theta_d - measured.pitch_deg)
freeze if (u_pitch_est >= 1.0 and d_t_p > 0.0) or (u_pitch_est <= -1.0 and d_t_p < 0.0)
      or (state.t_p's own bound, as today)       -- OR'd, strictly more conservative, never less
```

Same change, same reasoning, for `t_r`/`u_roll` (~L1746 onward) — structurally identical risk, not
observed in this sortie but not break-specific either, and fixing one loop and not its twin would be
inconsistent for no stated reason. **Applies in every regime** (break or not, every speed): it is a
correctness fix to the generic law, not gated on `class == "break"`. `t_p`/`t_r`'s own ±1 clamp
stays as a second, independent guard — the new check only ever freezes *earlier*, never later.

### G. How BE6/BE7 fall out without a separate mechanism

Walking the two cases against B–D, so the plan does not merely assert they are covered:

- **BE7 (called low, e.g. 55–70 m AGL, no margin from frame 1):** `break_release ≈ 0` immediately
  (D.1). `a_u_d` is already ≈ `a_u_d_ordinary` (D.2) — the vertical loop is fully engaged from the
  first frame, holding height at 30° bank. `break_drop ≈ 0` (D.3, release gates it to zero). Bank
  stays at 30° throughout (B — never eased by margin). Result: a level turn at 30°, steeper than the
  ordinary 20° cap, height held — BE7, verbatim.
- **BE6 (reaches the floor mid-break, having flown most of it at `break_release = 1`):** as margin
  shrinks, `a_u_d` fades toward full height-tracking and `break_drop` fades to 0 (D.2/D.3) —
  collective "comes up." Bank itself stays commanded at 30° (B); it only actually eases if the
  ~1.15 G recovery genuinely outruns what collective-rate can deliver, via the unchanged
  `effective_shortfall`/`phi_scale` safety net (D.4) — "bank comes off... together [with collective
  rising]," the exception path, not a scheduled one.

### Tuning constants

All new, in `flight_profile.lua`. Checked the full table (widened 4a rule) before naming any of
these — none overlaps an existing key; `break_max_bank_deg` and `break_height_give_band_m` are
existing keys whose *value*/*role* change, not new keys.

| constant | first cut | role |
|---|---|---|
| `break_max_bank_deg` (existing, value changes) | 30.0 (was 60.0) | the break's bank target, B |
| `break_collective_drop_frac` | 0.25 | the "20–30%" lever-travel drop, full-speed value, D.3 |
| `break_drop_speed_scale_min` | 0.5 | the slow-entry floor on the drop's speed schedule, D.3 |
| `break_drop_speed_low_kmh` | 110.0 | entry IAS at/below which the drop scale floors at `break_drop_speed_scale_min` |
| `break_drop_speed_high_kmh` | 180.0 | entry IAS at/above which the drop scale reaches 1.0 (covers the 180/250 card rows at full) |
| `break_recovery_lead_s` | 4.0 | seconds of sink-rate lookahead widening the release band near the floor, D.1/Finding 3 |
| `break_height_give_band_m` (existing, role widens) | 30.0 (unchanged) | the release band at zero sink rate — floor of `effective_band_m`, D.1 |

**Non-finite check (standing rule).** All of the above are boundary floats read from profile data
the same way every other constant in these tables is — guarded with `math.isfinite`-style checking
the same way the existing bounds tables are, per the standing rule (merged to `main` as `c0d8af86`).
`break_entry_ias_kmh`/`measured_ias_kmh` are derived from `measured.ias_mps` (already finite-checked
at the telemetry boundary) — no new boundary-float path is introduced.

### Co-moving Fields

Trigger (6a) checked: a break is tracked by `rate_override_deg_s`/`break_entry_h_m`, written
externally (`axes_break_turn`/`axes_break_away` → `law_apply_goal`) and internally (the settling
clear). This amendment adds one more co-moving field (`break_entry_ias_kmh`) and one new
cached-from-measured field (`measured_ias_kmh`, written every frame like `measured_v_t_mps`, not a
phase field itself but read by the new capture). Every construction/write site of the break phase,
found by grep (`rate_override_deg_s\|break_entry_h_m`), gets the new field alongside it:

| site | writes today | `break_entry_ias_kmh` |
|---|---|---|
| `law_apply_goal`, `goal.turn` branch (~L692–693) | clears `rate_override_deg_s`/`break_entry_h_m` to `nil` (a continuous turn ends any break) | **add:** clear to `nil` too |
| `law_apply_goal`, `goal.heading_deg` branch (~L717–722) | sets `rate_override_deg_s`; snapshots `break_entry_h_m = state.h_ref` only if an override is present, else `nil` | **add:** snapshot `state.measured_ias_kmh` (or `nil`) the same way, same condition |
| `law_init_at_take` default seed (~L943–945) | `rate_override_deg_s = nil`, `break_entry_h_m = nil` (a fresh session never inherits a stale break) | **add:** `break_entry_ias_kmh = nil` |
| `law_init_at_take`'s own measured-cache seed (~L938, alongside `measured_v_t_mps`) | — | **add:** `measured_ias_kmh = ias_kmh` at the take instant |
| settling clear (today's ~L1847–1849) | clears `rate_override_deg_s`/`break_entry_h_m` to `nil` when `in_band_heading` and a break was active; **this amendment also writes `alt_goal_m`** here (E) | **add:** clear `break_entry_ias_kmh` to `nil` in the same `if` |
| unpark carry-over (~L3578–3587) | calls `law_apply_goal` directly with `heading_deg`/`turn_rate_deg_s` — covered automatically once the `goal.heading_deg` branch above carries the new field | no separate site — confirmed by reading the call, not assumed |
| `law_update`, every frame (~L1817, alongside `next_state.measured_v_t_mps`) | caches `measured.v_t_mps` | **add:** cache `measured.ias_kmh` (already computed locally as `ias_kmh` at ~L1066) the same way |

No other field is added or changed by this amendment; `break_release` (D.1) is a local, never
persisted, same posture as `shortfall`/`class` already are.

### Design Overview (diagrams)

**1. What a break actually commands, by regime — bank is constant; the vertical channel and the
collective offset are what move.**

```mermaid
flowchart TB
  ENTRY["break left/right commanded<br/>(axes_break_turn, UNCHANGED)"] --> REL["break_release (D.1)<br/>height_margin_m / effective_band_m<br/>(band widened by sink-rate lead)"]
  REL -->|"= 1, height to spare"| FREE["RELEASED<br/>bank: 30 deg (B, fixed)<br/>pitch: holds entry-ish speed (C, unchanged)<br/>a_u_d = 0 -- no climb/descent demand (D.2)<br/>collective: level trim MINUS break_drop (D.3)<br/>-> aircraft sinks, by design"]
  REL -->|"fading toward 0, near floor/budget"| RECOV["RECOVERING<br/>bank: still 30 deg (B, fixed)<br/>a_u_d fades back to ordinary height-tracking (D.2)<br/>break_drop fades to 0 (D.3)<br/>-> collective comes up, sink arrested BEFORE the floor"]
  REL -->|"= 0 from frame 1 (BE7, called low)"| HELD["HELD FROM ENTRY<br/>bank: still 30 deg (B, fixed)<br/>a_u_d = ordinary (height held) from the start<br/>-> a level turn, steeper than ordinary, height held"]
  RECOV -->|"shortfall persists despite recovery<br/>(effective_shortfall, D.4, SAFETY NET, kept unchanged)"| EASE["phi_scale eases bank<br/>theta_speed_give pitches back<br/>-- the EXCEPTION path (BE6), not scheduled"]
  TERRAIN{"M3 terrain_binding?"} -.->|"yes, at any regime"| FREE
  TERRAIN -.-> RECOV
  TERRAIN -.-> HELD
  TERRAIN -->|"overrides release outright (D.2)"| GROUND["a_u_d = full ordinary, break_drop = 0<br/>ground/terrain safety first, always"]
  FREE --> SETTLE["heading reached: settle (UNCHANGED)<br/>+ alt_goal_m := height reached (E, NEW)<br/>-> level at the height reached, no climb back"]
  RECOV --> SETTLE
  HELD --> SETTLE
```

**2. Who owns what, by channel — contrast with the superseded design.**

```mermaid
flowchart LR
  subgraph OLD["Superseded (LV-2 amendment, failed sortie)"]
    OB["bank 60 deg (~2.37 G)"] --> OA["a_u_d tracks break-floor altitude"]
    OA --> ON["n_d solved for bank+climb demand (~2 G+)"]
    ON --> OC["u_c_ff chases it -- FULL COLLECTIVE"]
    OC --> OP["nose pitches up against full forward cyclic"]
  end
  subgraph NEW["Rework"]
    NB["bank 30 deg (1.15 G), FIXED"] --> NP["pitch: speed loop only (C, unchanged)"]
    NB --> NA["a_u_d blended toward 0 by break_release (D.2)"]
    NA --> ND["u_c_ff = level trim MINUS break_drop (D.3)"]
    ND --> NS["aircraft sinks -- height is the currency, not a target"]
    NA -.->|"margin shrinks / terrain_binding"| NR["a_u_d -> full ordinary tracking<br/>(D.2), collective comes up"]
  end
```

### Implementation Plan

1. **Cache `measured_ias_kmh`** in `state` every `law_update` frame (alongside `measured_v_t_mps`)
   and at `law_init_at_take`'s seed — no behaviour change by itself, just the data `break_entry_
   ias_kmh` needs.
2. **Capture/clear `break_entry_ias_kmh`** at every site in the Co-moving Fields table.
3. **Bank**: change `break_max_bank_deg` to 30.0. No other code change in section B.
4. **Collective & vertical channel (D)**: hoist `break_release`'s computation after `break_floor`
   (D.1); blend `a_u_d` (D.2); add the explicit drop to `u_c_ff` (D.3); re-point `effective_
   shortfall`'s `height_available_frac` input at the same `break_release` value (D.4, formula
   unchanged). Add the four new/changed tuning constants.
5. **Roll-out (E)**: add the `alt_goal_m` write to the settling-clear block.
6. **Pitch-loop anti-windup (F)**: change the freeze condition for `t_p` and `t_r` to also check the
   estimated combined output. No profile constants.
7. **Toy-plant tests** (below) before any card flight.

### Tests (real-Lua toy-plant harness)

- **Bank cap, three card speeds (120/200/250 km/h):** steady-state bank settles at 30° (within the
  toy plant's own tolerance), not 60°; `n_d` at settle ≈ 1.15.
- **Release/collective-offset, height to spare:** break entered well above the floor with the whole
  budget free — `a_u_d` reads ≈ 0 for the duration, `u_c_ff` sits `break_drop` below the level-trim
  value computed independently in the test, altitude sinks monotonically (never oscillates), no
  collective saturation.
- **Speed-scaled drop:** same scenario at a 110 km/h entry vs. a 200 km/h entry — the 110 km/h
  case's measured `u_c_ff` offset is ≈ half the 200 km/h case's, both read against the test's own
  independently-computed level-trim baseline.
- **BE7, no margin from entry:** a break commanded with the plant already at/near the floor —
  `break_release` reads 0 from the first `law_update` step, `a_u_d` tracks the ordinary height
  reference from the first frame (no sink-then-recover pumping), bank still reaches 30°.
- **Recovery before the floor (Finding 3):** a break with a fast artificial sink rate injected —
  `effective_band_m` (hence `break_release`'s fall-off) starts earlier than the fixed 30 m band
  alone would predict, and the plant's altitude never crosses below the floor in the scenario.
- **Terrain override:** `terrain_binding` forced true mid-break — `a_u_d` reads the full ordinary
  value and `break_drop` reads 0 for that frame regardless of `break_release`.
- **Roll-out height:** break settles (heading in-band) at a height below the pre-break standing
  goal — the plant holds that height afterward, no climb back; a speed or altitude command given
  after roll-out still works normally (re-commanding height is unaffected).
- **Anti-windup:** a scenario that drives the combined pitch output to saturation (e.g., a large
  commanded deceleration at low rotor-RPM-gated collective rate) while `t_p` itself is still well
  inside [-1, 1] — `t_p` stops advancing in the saturating direction the frame the *combined*
  output saturates, not later; a companion scenario confirms `t_r` behaves the same way on roll.
  Regression: every existing anti-windup test (the ones written against the old, `t_p`-own-bound-
  only condition) still passes — the new condition only ever freezes earlier or at the same time,
  never later.
- **Regression:** every LV-1 card scenario and every non-break LV-2/LV-3 toy-plant test is
  bit-identical (bank cap and `a_u_d`/`u_c_ff` changes are gated on `class == "break"`; the
  anti-windup change is the one exception that is *meant* to change ordinary-flight behaviour in the
  rare case it would have wound up, by design — F above).

### LV-2 card (rewritten against BE1–BE10)

SAU off before every take. Break left and right at **120, 180 and 250 km/h** (watch: bank reaches
~30° promptly, collective visibly comes down at entry, nose does *not* rise, speed stays near entry,
rotor RPM stays clear of 88%, height loss ≤ 100 m and never below the floor, roll-out holds the
height reached — no climb back). **For each of these three, time the 90° break and compare it
against an ordinary "turn right 90" at the same entry speed, and record the height used by
each** — this is BE5's own test, and the number that tells whether 30° is "a break" rather than a
slightly brisker ordinary turn (Finding 4). One break started at **55–70 m AGL** (BE7: watch for a
level turn held from the first second, not a sink-then-recover pump). One break entered at **100–
120 km/h** (BE/Q4: collective offset about half; watch roll-in gentleness, U6). One break away
(180°) at **30°** — record whether the 100 m budget is used up before the heading is reached
(Finding 4's own flag) and whether it needs a steeper bank, per Q6. One right break, watched
specifically for the pedal cap and yaw at the roll-out (item H below). Each row: note whether the
pitch stays near the speed-loop's own target throughout (no excursion toward the old +19°/−52°
pattern) — that comparison is this card's real pass/fail criterion, more than any single number.

### Risks & Unknowns (amendment-specific)

- **`break_collective_drop_frac` (0.25), the speed schedule's breakpoints, and `break_recovery_
  lead_s` (4.0 s) are all first cuts**, like every gain in this plan — this card is where they are
  measured, not derived analytically. A drop too small may not read as "visibly less collective"; a
  drop too large, combined with a long break away at cruise, may still spend the whole 100 m budget
  before the heading is reached (Finding 4's own flag, carried forward — 30° spends roughly 3× the
  height per degree of heading change that 60° did, for the same sink rate).
- **The near-floor safety net (D.4) is now the only mechanism standing between a genuinely
  under-powered recovery and the floor.** At 30° bank the demand is modest (≈1.15 G) compared to
  the old design, so this path should rarely engage — but if the card's 55–70 m AGL row or the
  break-away row shows `phi_scale` easing bank and it still sinks past the intended arrest point,
  `break_recovery_lead_s` (widen it) is the first tunable to revisit, not a new mechanism.
- **The anti-windup fix (F) changes ordinary (non-break) behaviour in the rare case where it would
  have wound up** — by design, but it is the one change in this amendment not gated to `class ==
  "break"`, so any LV-1/LV-3 card regression involving pitch should be checked against this fix
  first, not assumed unrelated.
- **Out of scope, named for where it would interact (per the task brief):** the right-pedal cap
  (DCS adjustable stops cap the effective pedal at ~0.57 right, `pedal_limit_positive` is 1.0) could
  bite during the D.4 recovery path's torque feed-forward (more collective coming back up → more
  right-pedal demand) and at the BE8 roll-out in a right break specifically — the card's right-break
  row (above) is where this would first show as a yaw/ball excursion, not a break-recipe defect. The
  λ-from-total-ground-speed defect (second sortie, slow-speed pedal runaway) is orthogonal to this
  amendment (it only matters once a break decays into LV-3's low-speed regime, BE9, which this
  amendment does not touch) but is named so a BE9 card row that misbehaves is not misdiagnosed as a
  break defect. The M4 SAU-at-take delay bug (sortie 2) must be fixed or worked around (confirm SAU
  off before the take, by hand if needed) before this card is flown, since SAU H/K/T on is a
  confound this amendment cannot be judged against.
- **`break_recovery_lead_s` uses `state.w_ref`, not measured vertical speed** — consistent with the
  rest of this file's "reference, not raw measurement, drives the law" posture, but it means the
  lead only grows once the shaper's own reference has started sinking, one frame or so behind a
  sudden real sink. Not expected to matter at `law_hz`, flagged because it is a design choice, not
  an oversight.

### Decisions Requiring User Input

None — every open question from the goal check (`alignment.md`, "Goal check — 2026-11-28 — LV-2
rework", Questions 1–6) was answered "as recommended" before this pass began, and Findings 1–6 are
each addressed above: Finding 1 (roll-out climbs back) by E; Finding 2 ("more turn rate" collapsing
to an ordinary turn) by B's fixed 30° regardless of margin — **refined by the BE6 amendment below**:
bank now also eases transiently while a developed sink is actively being arrested, so "regardless of
margin" holds as stated only for the steady-state/no-sink case (BE7), not for BE6's mid-break
recovery; Finding 3 (floor reaction re-engaging too late) by D.1's sink-rate lead; Finding 4 (30°
spends more height per degree) carried forward as a Risk and a card measurement, not a design change
(the user chose 30° "for now"); Finding 5 (slow entry) by D.3's speed schedule; Finding 6 (right
breaks and the pedal cap) named in Risks, out of this amendment's scope. The task brief's own two
"out of scope, name the dependency" items (pedal cap, λ-from-ground-speed) are named in Risks, not
decided here.

### LV-2 rework — BE6 amendment (2026-11-28)

**Plan check CONCERNS, settled (user, verbatim): *"go with 'A, ease bank too:'"*** — restated from
the top of this section. `alignment.md`'s "Plan check — 2026-11-28 — LV-2 rework" Finding 1: as
written, Section B's bank stayed at 30° "regardless of margin, full stop," and the only thing that
could ever ease it was D.4's `phi_scale`/`effective_shortfall` safety net — which the plan itself
calls "the exception path, not the common one," engaging only when the collective-rate limiter is
provably the bottleneck. So on the ordinary approach to the floor (BE6: flew most of the break
released, margin now running out), the pilot would see collective visibly come up but the turn keep
going at the same rate — not *"more collective, slower turn"* (user, `explore-notes.md` line 527),
which pairs the two as one instruction, not collective-only.

**The fix must not undo BE7.** BE7 (`alignment.md` Goal check answer 2, *"as recommended"*) is a
different case: a break called with **no margin from the first frame** flies a level turn **at 30°**
the whole time, steeper than the ordinary 20° cap — it is not "fly a normal turn," and bank must not
ease there just because margin is low. The two cases differ in exactly one thing: BE7 never develops
a sink to arrest (`a_u_d` is already the ordinary, height-tracking value from frame 1, so `state.
w_ref` stays near zero throughout); BE6 has been sinking by design (`a_u_d = 0` while `break_release
= 1`) and only *now*, as `break_release` falls, does the vertical loop have an actual sink rate to
claw back. **So the easing signal has to be the sink actually being arrested, not the height margin
itself** — margin alone (`break_release`) is exactly the "low height" signal the task brief warns
off; a signal built only from margin would fire identically in BE7 and wrongly ease a turn that was
never sinking in the first place.

**B (revised). Bank is 30° unless an actual sink is being clawed back.** `break_max_bank_deg` (30°,
unchanged) is still the commanded target and the rate-cap mechanism is still untouched — this
amendment adds a second, independent scale on the realised bank, alongside D.4's existing one, not a
replacement for either:

```
-- new, D.4a: eases bank in proportion to the sink rate actually being arrested, scaled by how far
-- recovery has progressed (break_release) -- NOT by margin alone, so BE7 (no sink ever develops) is
-- untouched and RELEASED (sinking by design, break_release = 1) is untouched too.
local sink_being_arrested_mps = math.max(0.0, -(state.w_ref or 0.0))
local recovery_phi_scale = 1.0
if class == "break" then
    recovery_phi_scale = law_clamp(
        1.0 - profile.k_phi_recovery_ease * sink_being_arrested_mps * (1.0 - break_release),
        limits.max_turn_bank_deg / profile.break_max_bank_deg,   -- floor: no steeper-than-ordinary
        1.0)                                                     --        easing below the 20 deg cap
end
phi_scale = math.min(phi_scale, recovery_phi_scale)   -- D.4's own phi_scale, untouched above this line
```

This sits immediately after D.4's existing `phi_scale` computation (today's ~L1671–1675) and
combines with it by `math.min` — **D.4's own formula, and the M3 terrain-binding override, are not
touched by a single character.** Reading the product: at `break_release = 1` (RELEASED, sinking by
design) the `(1.0 - break_release)` factor is zero regardless of sink rate, so `recovery_phi_scale =
1.0` — bank stays at 30° while the aircraft sinks, exactly as designed. In BE7 (`break_release = 0`
from frame 1, but `a_u_d` already ordinary so no sink ever develops) `sink_being_arrested_mps ≈ 0`,
so again `recovery_phi_scale ≈ 1.0` — bank stays at 30° throughout, BE7 unchanged. In BE6 (margin
falling *and* a real sink rate built up from flying released) both factors are non-zero together,
`recovery_phi_scale` drops below 1, and `phi_scale` eases the coordinated bank — the turn genuinely
slows while collective comes up, down to a floor of the ordinary 20° cap's share of 30°
(`limits.max_turn_bank_deg / profile.break_max_bank_deg ≈ 0.667`), never further; below that floor
only D.4's own safety net (unchanged, a provable collective-rate shortfall) can ease it more. **Bank
returns to 30° on its own, with no separate "recovered" check**, because the same `w_ref` that drives
the easing is what the vertical loop is clawing to zero — once the sink is arrested (`w_ref → 0`),
`sink_being_arrested_mps → 0`, `recovery_phi_scale → 1.0`, and the aircraft is left flying BE7's own
steady state: level, height-held, 30° bank. RECOVERING and HELD converge to the same place; this
amendment only changes what happens while they are not yet there.

**Regime diagram, RECOVERING node revised** (replaces the `RECOV` node and the edge into `EASE` in
"Design Overview (diagrams)" diagram 1 above):

```mermaid
flowchart TB
  ENTRY["break left/right commanded<br/>(axes_break_turn, UNCHANGED)"] --> REL["break_release (D.1)<br/>height_margin_m / effective_band_m<br/>(band widened by sink-rate lead)"]
  REL -->|"= 1, height to spare"| FREE["RELEASED<br/>bank: 30 deg (recovery_phi_scale = 1, no sink yet)<br/>pitch: holds entry-ish speed (C, unchanged)<br/>a_u_d = 0 -- no climb/descent demand (D.2)<br/>collective: level trim MINUS break_drop (D.3)<br/>-> aircraft sinks, by design"]
  REL -->|"fading toward 0, near floor/budget"| RECOV["RECOVERING<br/>a_u_d fades back to ordinary height-tracking (D.2)<br/>break_drop fades to 0 (D.3)<br/>bank EASES too (D.4a, NEW): recovery_phi_scale falls with<br/>sink_being_arrested_mps * (1 - break_release), floored at<br/>the ordinary 20 deg cap's share of 30 deg<br/>-> collective comes up AND the turn genuinely slows"]
  REL -->|"= 0 from frame 1 (BE7, called low, no sink ever develops)"| HELD["HELD FROM ENTRY<br/>bank: still 30 deg (D.4a reads ~1: w_ref stays ~0, nothing to arrest)<br/>a_u_d = ordinary (height held) from the start<br/>-> a level turn, steeper than ordinary, height held"]
  RECOV -->|"sink arrested (w_ref -> 0): D.4a's own ease -> 0"| HELD
  RECOV -->|"shortfall still persists despite D.4a (collective genuinely can't keep up, rare)<br/>(effective_shortfall, D.4, SAFETY NET, kept unchanged)"| EASE["phi_scale eases bank further, below the 20 deg floor<br/>theta_speed_give pitches back<br/>-- the EXCEPTION path (BE6's under-recovered tail), not scheduled"]
  TERRAIN{"M3 terrain_binding?"} -.->|"yes, at any regime"| FREE
  TERRAIN -.-> RECOV
  TERRAIN -.-> HELD
  TERRAIN -->|"overrides release outright (D.2)"| GROUND["a_u_d = full ordinary, break_drop = 0<br/>ground/terrain safety first, always"]
  FREE --> SETTLE["heading reached: settle (UNCHANGED)<br/>+ alt_goal_m := height reached (E, NEW)<br/>-> level at the height reached, no climb back"]
  RECOV --> SETTLE
  HELD --> SETTLE
```

(Diagram 2, "Who owns what, by channel," is unaffected — it contrasts the superseded design's
collective-only chase against this rework's attitude manoeuvre and does not break out the bank-ease
detail; no change needed there.)

**Implementation Plan, revised** (inserts one step; steps 5–7 above are renumbered 6–8):

5. **Bank easing in recovery (D.4a, new)**: immediately after D.4's `phi_scale` computation
   (today's ~L1671–1675), compute `recovery_phi_scale` from `state.w_ref` and `break_release` as
   above and fold it in via `phi_scale = math.min(phi_scale, recovery_phi_scale)`. Gated on
   `class == "break"` exactly like D.4's own term; no change to D.4's formula, to the M3
   terrain-binding override, or to anything outside this one `phi_scale` line. One new tuning
   constant (`k_phi_recovery_ease`).

**Tuning constants — one addition** to the table above:

| constant | first cut | role |
|---|---|---|
| `k_phi_recovery_ease` | 0.1 (s/m) | D.4a's gain on sink-rate-being-arrested × `(1 − break_release)`; first cut only, the card is where this is measured — too low and BE6 will read like today's plan (collective recovers, bank barely moves); too high and ordinary turbulence-scale `w_ref` noise during a long released sink could flicker the bank near the floor of RECOVERING unnecessarily |

**Tests — two additions** to "Tests (real-Lua toy-plant harness)" above:

- **Recovery bank-ease (BE6, the new behaviour):** a break flown released long enough to build a real
  sink rate, then margin run down so `break_release` falls toward 0 while `w_ref` is still clearly
  negative — measured bank visibly eases below 30° (reading the realised `phi_ff * phi_scale`, not
  the commanded target) while `a_u_d`/collective are also recovering (D.2/D.3, unchanged), turn rate
  drops with it (`r_ref` falls off the 30°-derived ceiling as realised bank falls), and the plant
  never crosses below the floor. Then, once `w_ref` returns to ~0 (sink arrested, height held),
  measured bank returns to 30° on its own, with no separate "recovered" transition in the test's own
  assertions — it is read off the same `recovery_phi_scale` formula settling back to 1.
- **HELD-from-entry still flies flat 30° (BE7, regression against this amendment):** the existing
  "BE7, no margin from entry" scenario above, re-asserted with `recovery_phi_scale` read every frame
  — it stays at (or indistinguishably close to) 1.0 for the scenario's whole duration, since `w_ref`
  never develops a meaningful sink to arrest when `a_u_d` is already the ordinary value from frame 1;
  measured bank holds flat at 30°, not easing toward the 20° floor the way the BE6 case above does.

**Card, low-entry row revised** ("One break started at 55–70 m AGL..." in "LV-2 card" above):

> One break started at **55–70 m AGL** (BE7: watch for a level turn held flat at ~30° from the first
> second, not a sink-then-recover pump, **and not an easing bank either** — this row has no sink to
> arrest, so unlike the 120/180/250 rows above it if they run the margin down late in the turn, bank
> here should stay visibly steady throughout, not come off).

### LV-2 rework — sink signal correction (2026-11-28, plan check R2)

**Overrides every use of `state.w_ref` as "how fast the aircraft is sinking" in this rework** — the
D.1 sink lead (`sink_lead_m`) and the D.4a easing (`sink_being_arrested_mps`) alike. Main-loop
correction from `alignment.md`, "Plan check R2 — 2026-11-28 — LV-2 rework BE6 amendment":

- `state.w_ref` is the altitude shaper's own second-order reference. During a break `alt_goal_agl`
  is floored at `break_floor` from frame 1, and `w_ref` integrates toward it on its own clock
  (critically damped, accel-capped: ~15–25 s for a 100 m error) with no feedback from the real
  aircraft while RELEASED. In a break longer than ~20 s (break-away at cruise: 31–38 s) `w_ref`
  reaches ~0 before the real margin runs out — so both the lead and the bank easing would vanish
  exactly when they are needed. The R1 risk note ("one frame or so behind") understated this.
- **Use the measured vertical speed `measured.w_mps`** (`LoGetVerticalVelocity`, already read every
  frame and already used by the `a_u_d` error term) in both places:
  `sink_lead_m = profile.break_recovery_lead_s * max(0, -measured.w_mps)` and
  `sink_being_arrested_mps = max(0, -measured.w_mps)`. Everything else in D.1/D.4a is unchanged.
- BE7 is unaffected: height is held from frame 1, so the measured sink stays ≈ 0 and so does the
  easing. Bank still returns to 30° by itself once the real sink is arrested.
- Noise: `LoGetVerticalVelocity` is DCS's own filtered value, the one the vertical loop already
  closes on; no extra smoothing is added. If the card shows bank flicker near the floor, smooth it
  then (the estimator's ring buffers are the existing mechanism) — `k_phi_recovery_ease` is still a
  first cut.
- **Test added:** a long released break (≥ 30 s, toy plant sinking steadily) in which the shaper's
  reference would have settled before the margin runs out — the lead and the bank easing still engage
  as the real margin shrinks, and the floor is never crossed.

### LV-2 rework — established-sink floor fix (2026-11-28)

This is a DCS World (Mi-24P) flight-simulation video-game add-on; nothing here touches real
hardware. Architect pass on `review-lv2-rework.md` required fix 1's own follow-on finding
(`implementation-lv2-rework.md`, "Notable Discoveries"): a break commanded at a 30 m margin while
already sinking at −8 m/s crosses the floor by ~7.8 m (−10 m/s: ~22.5 m), `xfail(strict=True)` as
`test_a_developed_sink_at_a_low_margin_entry_crosses_the_floor`. User's standing words: *"more
collective, slower turn. Not hitting the ground is priority."*

**Q1 — is this break-specific, or a general M3 gap? Tested directly, not reasoned about: general.**
Ran the identical state (70 m AGL, −8 m/s, 220 km/h) through the **ordinary** (non-break) law —
`law_init_at_take` with a plain altitude goal of 40 m AGL (the same floor, no heading-rate
override, no bank) — through the real `law_update`/`law_outputs`, driving `measured.h_m`/`w_mps`
through the same collective-driven toy plant `TestLV2ReworkReleaseCollectiveOffset` already uses.
**It crosses too, by −3.82 m** (half the break's −7.8 m, but a real crossing with no break
mechanism involved at all). So the defect is not in D.1–D.4's break-only release logic; it is that
**nothing in `law_update`, break or not, ever demands more vertical acceleration than
`profile.alt_accel_cap_mps2` (1.0 m/s²)** — and 1.0 m/s² is not enough to arrest an already-
established sink within a margin smaller than the sink's own kinematic stopping distance
(`w²/(2·a)`: 32 m for −8 m/s, 50 m for −10 m/s, against alt_accel_cap=1.0). The break makes it worse
on top of this (−7.8 m vs. the general −3.82 m) only because D.1's graded `break_release` also
delays full tracking authority by several seconds — but even with that delay removed, the general
1.0 m/s² ceiling alone still crosses. **Fix belongs in the shared vertical channel (`law_update`,
today's section C/D.1–D.2), read every frame regardless of `is_break`** — not gated to the break,
and this amendment places it there rather than deferring it to a future M3 revision, since this
pass is already in the exact lines (`break_floor`/`f_eff`/`a_ref_h`/`a_u_d`) and a second,
`is_break`-only patch next to a general gap would be the "two independently-tuned ones" this plan
has already rejected once (D.3's own precedent).

**Mechanism — `floor_binding`, modelled directly on M3's own `terrain_binding` (same posture: a
plain per-frame local, never persisted, "ground/terrain safety never yields").** Computed right
after `break_floor` (today's ~L1298–1303), before `break_release`:

```
local floor_for_arrest = is_break and break_floor or f_eff
local sink_now = math.max(0.0, -measured.w_mps)
local stopping_margin_m = (sink_now * sink_now) / (2.0 * math.max(alt_accel_cap, 1e-6))
local floor_binding = (measured.h_m - floor_for_arrest) < stopping_margin_m
```

When `floor_binding` is true:

1. **`break_release = 0.0` unconditionally** (overrides D.1's own ratio outright, after it is
   computed). This is the task's own "treat margin < stopping distance as no height to spare, HELD
   from frame 1" — but re-evaluated **every frame**, not only at entry, so a sink that develops or
   worsens mid-break (not just one present at the moment the break is commanded) is caught too, and
   it needs no new co-moving field: `break_release` is already a plain per-frame local, recomputed
   from scratch every `law_update` call, never persisted in `state`. Because D.2 (`a_u_d` blend),
   D.3 (`break_drop`), and D.4a (`recovery_phi_scale`) all already key off `break_release`, forcing
   it to 0 here cascades through all three existing formulas unchanged — no second override is
   needed in D.3's `u_c_ff` or D.4a's bank-ease line. Bank eases toward the 20° floor the same way
   D.4a already allows (its own `(1 − break_release)` factor goes to 1): "more collective, slower
   turn," literally, in the one emergency case that needs it hardest.
2. **`a_u_d = a_u_d_ordinary`** — add `floor_binding` to the existing `terrain_binding` check
   (today's ~L1500–1507: `if terrain_binding or floor_binding then a_u_d = a_u_d_ordinary`). Outside
   a break this is already true (`a_u_d` is always `a_u_d_ordinary` when `not is_break`), so this
   line only changes behaviour for the break path — but is needed there for the same reason
   `terrain_binding` already overrides the release: ground/floor safety wins over the attitude
   manoeuvre.
3. **`a_ref_h` is driven by the actual kinematics of the remaining margin, not clamped at the
   ordinary `alt_accel_cap`:**

```
local margin_now = math.max(measured.h_m - floor_for_arrest, 0.1)
local a_required = (sink_now * sink_now) / (2.0 * margin_now)
a_ref_h = math.min(a_required, profile.floor_binding_accel_cap_mps2)
```

   > **Superseded 2026-11-28** ("Floor protection — needed means needed" below): the 5.0 m/s²
   > ceiling is removed outright, per the user's own *"remove that limit. Ask for needed
   > acceleration/lift"* — `a_ref_h = a_required`, no `min()` against any profile constant.

   replacing the ordinary `law_clamp(a_ref_h, -alt_accel_cap, alt_accel_cap)` **only inside this
   branch** — every other frame, every other mode, keeps the existing clamp untouched.
   `floor_binding_accel_cap_mps2` (new, first cut 5.0 — see Tuning constants) is a **separate,
   larger emergency ceiling**, not a change to `alt_accel_cap_mps2` itself: the ordinary shaper
   comfort cap stays 1.0 m/s² everywhere this branch does not fire, the same "a guard that only
   binds near its own limit" posture as the rotor-RPM/blade-stall/collective-rate guards already in
   this file. This is the one piece that actually matters — step 2 above (b), "demand full arrest
   authority," **measured insufficient on its own**: capping at the ordinary `alt_accel_cap_mps2`
   (1.0) from frame 1 (step 1+2 alone) only closed the −8 m/s case from −7.8 m to −2.96 m, and left
   the −10 m/s case at −20.95 m (nearly unchanged from today's −22.5 m) — because 1.0 m/s² simply
   cannot arrest a −10 m/s sink inside a 30 m margin, regardless of when the demand starts. Only
   letting the demand scale with the actual remaining distance (the kinematic `a_required` above,
   capped at the new, larger ceiling) closes both cases.

**Measured directly** (probe built against the real `law_init_at_take`/`law_update`/`law_outputs`
and `TestLV2ReworkReleaseCollectiveOffset`'s own collective-driven plant, both with and without the
break's own heading-rate override and bank loop closed, not reasoned about from the diff):

| scenario | today (unfixed) | floor_binding, capped at `alt_accel_cap` (step 1+2 only) | floor_binding, capped at `floor_binding_accel_cap_mps2=5.0` (full fix) |
|---|---|---|---|
| ordinary (no break), 70 m/40 m floor/30 m margin, 220 km/h, −8 m/s | −3.82 m | −2.96 m | −0.32 m |
| ordinary, same, −10 m/s | not separately measured, expected worse | −20.95 m | −0.28 m |
| break (xfail scenario: heading-rate override, 30° bank), 70 m/40 m floor/30 m margin, 220 km/h, −8 m/s | −7.8 m | not separately measured | **+0.0125 m (does not cross)** |

The remaining sub-metre residual (≈0.3 m at −8/−10 m/s, +0.0125 m in the full break mechanism) is
discretisation/loop-lag in the toy plant, not a formula error — a tighter margin still matched the
bare kinematic shortfall almost exactly (−10 m/s against a 30 m margin: kinematic shortfall 50 m −
30 m = 20 m at `alt_accel_cap`; measured −20.95 m), which is the evidence the mechanism is working
as designed rather than coincidentally close. **This residual is an accepted, physically-irreducible
sliver, not a target for further tuning in this pass** — see U26.

**Q2 (`h_ref`'s own overshoot below the floor) — tested directly: not a meaningfully contributing
cause.** Patched the probe to clamp `h_ref` at the effective floor every frame
(`next_state.h_ref = math.max(state.h_ref + next_state.w_ref * dt, floor_for_arrest)`, the same
posture `terrain_binding`'s `h_ref = measured.h_m` branch already has) with **no other change**:
the ordinary −8 m/s case moved from −3.82 m to −3.79 m — a 0.03 m difference. `h_ref`'s own overshoot
(the reviewer's own suspected mechanism, and the property `TestBreakHeightFloor`'s docstring
measures at ~15–17 m in its own forced-goal, non-integrated scenario) is real but **not the lever
that matters here** — confirms the reviewer's own hedge ("distinguishing the two would need a
further probe this task did not run") the other way: the ordinary-tracking handoff's own
acceleration ceiling is sufficient on its own to produce the crossing, and remains so even once
`h_ref` is clamped. **No `h_ref` clamp is added by this fix** — it would be a second mechanism
doing negligible work next to the one that actually closes the gap.

**D.1's own linear `sink_lead_m`/`break_recovery_lead_s` is left unchanged.** It still governs when
RECOVERING begins to graze in from `break_release = 1`, which is a comfort/feel parameter (how
early the pilot sees collective start coming up), not the safety property — `floor_binding` is the
safety net underneath it, firing independently of whatever D.1's own lead happens to read, the same
layering M3's power governor already has under the ordinary shaper.

### Tuning constants (addition)

> **Superseded 2026-11-28** ("Floor protection — needed means needed" below): `floor_binding_
> accel_cap_mps2` is removed, not widened — same convention as `MAX_CLIMB_VS_MPS`'s own removal
> in the M3 amendment.

| constant | first cut | role |
|---|---|---|
| `floor_binding_accel_cap_mps2` | 5.0 | the emergency vertical-acceleration ceiling `floor_binding` may demand, once the ordinary `alt_accel_cap_mps2` (1.0) provably cannot arrest the established sink in the remaining margin — 5x the ordinary shaper comfort cap, not a change to it. First cut only, measured against the toy-plant probe above (closes both the −8 and −10 m/s cases to <0.5 m); the card is where this gets checked against real collective authority, same posture as every other first-cut constant in this plan (`k_phi_recovery_ease`, `break_recovery_lead_s`). |

**Non-finite check (standing rule).** `floor_binding_accel_cap_mps2` is a profile constant, not a
boundary float parsed from outside the process — no new finite-check path.

### Co-moving Fields (addition)

Trigger (6a) checked and found **not to apply**: `floor_binding` is a plain per-frame local
(modelled on `terrain_binding`'s own posture), never written to `state`/`next_state`, never
persisted across frames, and read by nothing outside this one `law_update` call. It forces
`break_release` — itself already a plain per-frame local, not a stored field — to 0; no new
co-moving field, and no change to the existing Co-moving Fields table above.

### Tests

- **The xfail becomes a real, passing assertion** (remove `xfail`, rename to reflect the outcome,
  e.g. `test_a_developed_sink_at_a_low_margin_entry_is_still_arrested_at_the_floor`). Given the
  measured residual (+0.0125 m in the full break mechanism — a wafer-thin margin by the nature of
  this fix), assert a small tolerance band (e.g. `result.min_margin >= -2.0`) rather than `>= -1e-6`
  — tight enough to catch a real regression, loose enough not to flake on toy-plant/profile drift at
  the very edge of the aircraft's own arrest capability.
- **Add `-6`/`-8`/`-10` m/s at 70 m entry (per the task's own ask)**, 220 km/h, same floor/margin —
  `-6` should already clear today (per `implementation-lv2-rework.md`'s own table, +1.2 m) and must
  stay clearing; `-8`/`-10` must now clear per the table above.
- **Add the 250 m/−10 m/s case** (generous margin) as an explicit non-engagement check:
  `floor_binding` must stay false throughout (structurally a no-op whenever margin ≥ stopping
  distance), confirming the new mechanism does not perturb a break that was never close to the
  floor.
- **New test class for the general (non-break) half of the fix**, mirroring
  `TestLV2ReworkRealAircraftNeverCrossesTheFloor` but driving `law_apply_goal({alt_m = floor,
  alt_ref = "agl"})` instead of a heading-rate override (no bank, no break) — the ordinary-flight
  scenario this amendment's own Q1 probe used. Same −6/−8/−10 m/s sweep. This is the regression
  lock for the M3-scope half of the fix; without it, nothing in the existing suite would ever
  exercise `floor_binding` outside a break.
- **No regression**: run the full `TestLV2*`/`TestM3*`/`TestBreakHeightFloor` classes and the full
  non-slow suite — `floor_binding` is structurally a no-op whenever margin ≥ stopping distance, so
  every existing passing scenario (including BE1–BE10, `alignment.md`) is expected unchanged; this
  must be confirmed by running them, not assumed from the structural argument alone.

### Risks & Unknowns (addition)

- **The fix is now evaluated every `law_update` call in mode 1, not only during a break** — a wider
  surface than this task's own branch name suggests. Reviewer/Performance Reviewer should confirm
  the general-path addition (two per-frame scalar computations, one `min`/`max` pair) has no
  measurable cost and, more importantly, no behavioural change when nowhere near a floor (expected
  no-op, needs confirming against the full suite per Tests above, not assumed).
- **`floor_binding_accel_cap_mps2 = 5.0` is an unverified first cut**, same posture as every other
  first-cut constant in this plan — needs the card. A real DCS collective's actual achievable
  vertical acceleration near this flight regime is not independently confirmed here.
- **A sufficiently extreme entry (very high established sink, very small margin) can still exceed
  what even this emergency ceiling and the real collective-rate/RPM guards can arrest** — this is a
  genuine physical limit of the aircraft, not a software gap, and is not something this fix (or any
  software fix within the existing control-authority model) can remove entirely. See U26.
- **Toy-plant caveat, same as `review-lv2-rework.md`'s own**: the probe's collective-driven plant
  (`plant_w_gain`/`plant_w_damping`) is a simplified stand-in for real DCS vertical dynamics, not a
  validated aerodynamic model — the live card remains the real verification.

### Decisions Requiring User Input

- **U26: accept the sub-metre residual (and the genuine physical-limit case beyond the new emergency
  ceiling) as-is, or add an explicit entry-time warning/refusal when a break (or any altitude
  command) is given with a margin the aircraft provably cannot arrest even at full authority?**
  Recommend: accept as-is for this pass — the measured residual is a fraction of a metre at the
  tested sinks, and a refusal/warning mechanism is new scope (detecting "this command cannot be
  flown safely" before it is even issued) this task was not asked to design; revisit only if a live
  card finds the real aircraft's margin is worse than the toy plant predicts.

  **Answered 2026-11-28 (user, verbatim, `explore-notes.md` "Floor fix and the acceleration
  caps"):** *"2 - yes, accept"* — the residual and the genuine-physical-limit case are accepted,
  now against the uncapped mechanism in "Floor protection — needed means needed" below (which
  measures a smaller residual than the 5.0-cap version this U26 was originally written against,
  since the emergency ceiling it accepted no longer exists). No refusal/warning mechanism is added.

### Floor protection — needed means needed (2026-11-28)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation
video game; "floor", "collective" and "pedal" below are simulated Mi-24P systems in a game,
nothing here touches real hardware. Architect pass, same branch/tip as the two amendments this
one touches (`fix/bl16-flight-epoch-bound`, pushed as `feature/bl16-lift-vector-law`); M3, M3/R1
and the low-speed yaw authority amendment are built; the established-sink floor fix directly
above was **never implemented** — `floor_binding` does not exist anywhere in
`flight_control.lua` (grepped at the tip: no match) or in any test. It stayed a design-gap entry
(xfail, strict) through M3 and the low-speed yaw amendment, both of which therefore built their
own vertical-channel contenders (`terrain_binding`, `pedal_binding`) at the same combination
point without ever reconciling against it. **The specification is the user's own words**,
already settled through `/explore`: `explore-notes.md`, "Floor fix and the acceleration caps
(2026-11-28)" — *"remove that limit. Ask for needed acceleration/lift, in any direction and in
any situation"*, then *"(b) Needed means needed"* between the two readings the main loop put to
them. Inputs read in full: that note; this plan's "LV-2 rework — established-sink floor fix"
(above, including the superseded pointers just added); the M3 amendment sections A/C and its
Tuning constants/Co-moving fields; the low-speed yaw authority amendment sections A–D and its
Tuning constants/Co-moving fields; `implementation-lowspeed-yaw.md` "Notable Discoveries (round
2)". Code read at the tip: `flight_control.lua` `law_update`'s vertical channel in full
(~1322–1523, the `f_eff`/`break_floor`/`break_release` derivation through the `a_ref_h`/
`a_ref_final`/`terrain_binding`/`pedal_binding` combination and the `h_ref`/`a_u_d` consumers at
D.2 ~1614–1621 and ~1506), the collective/envelope-guard chain ~1651–1803 (rotor-RPM-warning
ease, blade-stall rate cap, the engine-RPM anticipatory schedule, the anti-windup clamp),
`law_init_at_take`'s field defaults (~965–990); `aircraft-layer/tests/test_flight_control_law.py`
`TestLV2ReworkRealAircraftNeverCrossesTheFloor` (~5922) and `TestPedalCeilingNeverCrossesTheReal
Floor` (~1834).

**Investigator not invoked (step 3).** Nothing here depends on an unverified DCS fact — this is a
law-internal combination-order fix, same posture the M3/low-speed-yaw amendments already took.

#### What reading the code turned up (step 3a), before designing

1. **`floor_binding` was planned, not built.** The established-sink floor fix subsection above
   reads as implemented prose ("Mechanism — `floor_binding`... Measured directly...") but the
   mechanism was never written into `flight_control.lua`, and the two xfail tests the brief names
   are exactly the gap: `test_a_developed_sink_at_a_low_margin_entry_crosses_the_floor` (break,
   `implementation-lv2-rework.md`'s own Notable Discoveries) and
   `TestPedalCeilingNeverCrossesTheRealFloor::test_real_aircraft_height_never_drops_below_the_floor`
   (`implementation-lowspeed-yaw.md`'s own "Notable Discoveries (round 2)"). Both fail *today*
   for the same root cause: nothing in `law_update`'s vertical channel ever asks "is the current
   sink about to carry the real aircraft through the floor," regardless of break/terrain/pedal
   state.
2. **M3's terrain climb demand already passes a protective demand through the routine cap.**
   `a_ref_terrain = law_clamp((w_floor - state.w_ref) / dt, -alt_accel_cap, alt_accel_cap)`
   (~1432) is re-clamped at the comfort cap *even once `terrain_binding` is true* — the exact
   shape "needed means needed" rules out, confirmed directly in code, not only in the plan prose
   the pointer above flags.
3. **The pedal-ceiling ease's exit is the second crossing the brief names, and it is a
   combination-order gap, not a height-threshold tuning error.** `pedal_binding`'s own candidate
   gate (~1449–1450) turns off purely on `measured.h_m > f_eff + pedal_no_height_margin_m`; once
   it does, `a_ref_final` falls through to whatever `a_ref_h`/`terrain_binding` already produced
   — which, absent `floor_binding`, is the ordinary comfort-capped shaper. Whatever sink `state.
   w_ref` built up while easing (the ease's own `a_ref_pedal = -pedal_ceiling_ease_accel_mps2` ran
   for however long the candidate held) is carried straight through the exit with nothing to
   arrest it — measured directly (`TestPedalCeilingNeverCrossesTheRealFloor`'s own docstring): 80 m
   entry crosses to −24 m, 55 m entry to +3.5 m against a 40 m floor. The fix is not "exit later"
   or "exit more gently" (that re-tunes a symptom); it is giving the vertical channel a mechanism
   that is *always* evaluated, pedal-ease-exit included, and wins over the ordinary demand whenever
   the real margin requires it — which is exactly `floor_binding`, generalized.
4. **The two mechanisms (floor_binding's planned `a_ref_h` override, and the terrain/pedal
   combination tree M3 and the low-speed-yaw amendment actually built) were never reconciled**
   because `floor_binding` was never built to reconcile against — a design gap compounding across
   two later amendments, not three independent bugs. One general mechanism, evaluated at the same
   combination point as `terrain_binding`/`pedal_binding`, closes all three (the break case, the
   general non-break case, and the pedal-ease exit) with no separate code per case.

**Constants checked (widened 4a rule).** Grepped `flight_profile.lua` in full for every
`*_accel_cap_mps2`/`*_cap_*`-shaped constant the direction's own list names
(`alt_accel_cap_mps2`, `speed_accel_cap_mps2`, `heading_accel_cap_deg_s2`, `schedule_gain_min`)
plus `goal_jerk_hover_mps3`/`goal_jerk_edge_mps3` (not named by the user, found by reading the
code path `a_ref_h` actually flows through before reaching `a_u_d` — see Risks). **Reused,
unchanged:** `alt_accel_cap_mps2`/`schedule_gain_min` (stay exactly as-is for the *trigger test*
and for every routine command — "needed means needed" does not touch them, it only stops a
protective demand being re-clamped by them once the trigger fires). **Removed, not widened**
(same convention as `MAX_CLIMB_VS_MPS`): `floor_binding_accel_cap_mps2` — never shipped (point 1
above), so this is a plan correction, not a code revert. **No existing constant governs** the
established-sink stopping-margin trigger itself (new: it is a formula, `w_mps²/(2·alt_accel_cap)`,
not a named constant) — unchanged from the (unbuilt) established-sink fix's own derivation.

#### Mechanism — one `floor_binding`, the established-sink case and the terrain case both route
through it

**The trigger test stays exactly as already designed** (established-sink floor fix, step
"Mechanism"), evaluated every `law_update` frame regardless of `is_break`, now placed immediately
before the terrain/pedal combination block (today's ~1429) rather than left unbuilt:

```
local floor_for_arrest = is_break and break_floor or f_eff
local sink_now = math.max(0.0, -measured.w_mps)
local stopping_margin_m = (sink_now * sink_now) / (2.0 * math.max(alt_accel_cap, 1e-6))
local floor_binding = (measured.h_m - floor_for_arrest) < stopping_margin_m
local a_ref_final = a_ref_h
if floor_binding then
    local margin_now = math.max(measured.h_m - floor_for_arrest, 0.1)
    local a_required = (sink_now * sink_now) / (2.0 * margin_now)
    a_ref_final = a_required   -- uncapped: no min() against any profile accel-cap constant
end
```

> **Superseded 2026-11-29** ("U21 revised, sane-values bound, controllability-first" below):
> "uncapped: no `min()` against any profile accel-cap constant" is no longer true — `a_ref_final`
> is now clamped to `±protective_accel_cap_mps2` once `floor_binding` fires (debug 2026-11-29,
> defect 2: an uncapped `a_required` of 1458 m/s² is not a sane value for the real airframe,
> whatever produced it). "Needed means needed" still holds against the *ordinary comfort cap*
> (`alt_accel_cap`) — it is the physically-plausible emergency ceiling below that is new.

`alt_accel_cap` (the comfort cap, schedule-scaled) decides **whether** ordinary tracking can
make the margin — that question is unaffected by the new direction, because it is a trigger test,
not a demand. Once it says no, the demand itself (`a_required`) is **not** re-capped at any
profile constant, first-cut or otherwise — "needed means needed" removes exactly the `min(...,
floor_binding_accel_cap_mps2)` the unbuilt design had, and adds nothing in its place.

**Terrain's own demand gets the same two-stage treatment, trigger unchanged, cap removed once
triggered** — the M3 pointer above, made concrete:

```
local terrain_binding = false
if w_floor ~= nil then
    local a_ref_terrain_capped = law_clamp((w_floor - state.w_ref) / dt, -alt_accel_cap, alt_accel_cap)
    if a_ref_terrain_capped > a_ref_final then
        a_ref_final = (w_floor - state.w_ref) / dt   -- uncapped once genuinely binding
        terrain_binding = true
    end
end
```

The **trigger comparison is still the capped value against capped `a_ref_final`** — this is
deliberate, not an oversight: it is what keeps every ordinary, well-warned terrain climb
(the whole point of the 1 km lookahead, "climb early") flying exactly as it does today, smoothed
at the comfort cap, because in the ordinary case the capped terrain demand never exceeds the
capped ordinary demand in the first place. Only once terrain's own capped demand is already the
larger one — meaning the lookahead's own warning time was not enough at the comfort cap — does
the **uncapped** value replace it. This is the same "two-stage, cap only lifted once genuinely
binding" shape the established-sink mechanism already uses, applied to the one other protective
climb demand in this law.

**`floor_binding` and `terrain_binding` combine by taking whichever wants more climb, not by
priority order** — both ask for the *same direction* (more lift), so there is no conflict to
arbitrate, only a maximum: `terrain_binding`'s own check (`a_ref_terrain_capped > a_ref_final`)
already does this correctly once `a_ref_final` starts from `floor_binding`'s own value rather
than from bare `a_ref_h`.

**Pedal easing is now strictly subordinate to both, not only to terrain** — this is the pedal-
ceiling-exit fix. `pedal_binding`'s own candidate gate (~1449) gains `floor_binding` alongside the
existing `terrain_binding` exclusion:

```
if not terrain_binding and not floor_binding and pedal_near_ceiling and a_ref_h > 0.0
    and measured.h_m > (f_eff + profile.pedal_no_height_margin_m)
then
    ...
end
```

**No change to the exit condition itself** (still the height-only `measured.h_m > f_eff +
pedal_no_height_margin_m` test, per "What reading the code turned up" point 3 above — re-tuning
that threshold does not fix a momentum problem). What changes is that `floor_binding` is now
evaluated at the **same frame and the same combination point**, including the exact frame the
ease's own candidate gate turns itself off. If the sink built up during the ease has, by that
frame, pushed `measured.h_m - floor_for_arrest` below the stopping margin for the now-current
`sink_now`, `floor_binding` is true that same frame and `a_ref_final` is driven by `a_required`
instead of falling through to the ordinary (uncapped-cap-removed but otherwise unaffected)
`a_ref_h` — arresting the sink the ease itself produced, rather than handing it unarrested to
whatever the ordinary shaper would have done. This is the mechanism-reconciliation point 4 above
names: one `floor_binding`, evaluated everywhere `terrain_binding`/`pedal_binding` already are,
not a new exit rule for the ease.

**Downstream, unchanged**: `a_u_d = a_u_d_ordinary` whenever `terrain_binding` is true already
reads (D.2, ~1615) — this becomes `if terrain_binding or floor_binding then a_u_d =
a_u_d_ordinary` (the `or floor_binding` is the only edit to that line), the same "ground/floor
safety wins over the break's own attitude manoeuvre" rule `terrain_binding` already enforces.
`h_ref` following measured while binding (~1506, already `if terrain_binding or pedal_binding
then`) gains `floor_binding` the same way: `if terrain_binding or floor_binding or pedal_binding
then next_state.h_ref = measured.h_m`.

**What "bounded by the physical envelope" means concretely in this law — nothing new is added
here.** `a_required`/the uncapped terrain demand flow through `a_u_goal_s` (the jerk-limited ramp,
a no-op at `lambda >= 1.0` — see Risks for the hover-regime case where it is not), into `a_u_d`,
into `e_u` and `c_dot_nominal`, into `u_c_candidate`/`u_c_rate_nominal` — and **only there** do
the four guards that were already in this file, unconditionally, before this amendment actually
bound the commanded collective: the rotor-RPM-warning ease (`collective_ease_rate_near_rpm_
warning`, applied unconditionally, a genuine decrease cue standing in for the real cockpit's
audio warning), the blade-stall rate cap (`collective_rate_cap_near_blade_stall`, rising rate
only), the engine-RPM anticipatory schedule (gentles a rising rate when engine RPM is drooped),
and the anti-windup clamp at `state.u_c`'s own ±1.0 travel limit (section H). None of these four
is touched by this amendment — they are the physical envelope the direction's own words name
("rotor RPM, blade stall, ... collective travel"), and they already run after, not instead of,
whatever set `a_u_d`. **Pedal ceiling is the direction's fourth named guard, and it is not one of
these four** — nothing in the collective-rate chain reads the pedal ceiling directly; it only
competes for priority at the `a_ref_final` combination point above, as a voluntary ease, now
strictly subordinate to `floor_binding`/`terrain_binding`. If `floor_binding` ever demands more
collective than the real aircraft's anti-torque authority can actually deliver at the pedal
stop, this law does not model that conflict as a hard clamp — it is the same accepted edge case
the low-speed-yaw amendment already named for terrain-vs-pedal ("Terrain-vs-pedal conflict is an
accepted edge case, not a solved one"), now also floor-vs-pedal, named explicitly here rather than
left implicit (Risks).

#### Updated diagram (replaces M3 diagram 2 / low-speed-yaw diagram 2's combination tree)

> **Superseded 2026-11-29** ("U21 revised, sane-values bound, controllability-first" below): the
> diagram's `FBIND`/`TBIND` boxes no longer carry the raw uncapped demand (both are now clamped to
> `±protective_accel_cap_mps2`, with `next_state.w_ref` additionally clamped to
> `±protective_w_cap_mps`); the `TB` decision also gains a routine AGL-goal-following branch (U21
> revised) folded in by `math.max` *after* this tree resolves, never competing with it. The
> `PB`/`SPEEDUP` edge itself (`"no, height <= F_eff + margin..."`) was briefly stale against the
> debug pass's own widening of the speed-up trigger past this height-margin condition
> (plan-aligner's own alignment.md Finding B, 2026-11-29) — **restored to match this diagram
> exactly** by the same day's later fix round (user direction, "(a)": keep the 2026-11-28 order),
> so this one edge needs no further correction. Read everything else in this diagram as the
> pre-2026-11-29-fix-round design.

```mermaid
flowchart TB
  AH["a_ref_h: ordinary shaper<br/>(altitude goal vs h_ref)<br/>capped at alt_accel_cap (unchanged)"] --> FB{"floor_binding?<br/>margin to floor_for_arrest &lt;<br/>sink^2 / (2 * alt_accel_cap)"}
  FB -- "yes" --> FBIND["a_ref_final = a_required<br/>(uncapped kinematic demand)<br/>h_ref follows measured.h_m<br/>a_u_d = a_u_d_ordinary"]
  FB -- "no" --> TB{"terrain w_floor's capped<br/>demand > current a_ref_final?"}
  TB -- "yes" --> TBIND["a_ref_final = terrain's UNCAPPED demand<br/>h_ref follows measured.h_m<br/>a_u_d = a_u_d_ordinary"]
  TB -- "no" --> PB{"pedal near ceiling AND<br/>a_ref_h &gt; 0 AND<br/>height &gt; F_eff + margin?"}
  PB -- "yes" --> PBIND["a_ref_final = ease demand (unchanged)<br/>h_ref follows measured.h_m"]
  PB -- "no, height &lt;= F_eff + margin<br/>and still near ceiling" --> SPEEDUP["speed-up override (unchanged)"]
  PB -- "no" --> ORD["a_ref_final = a_ref_h (ordinary)"]
  FBIND --> ENV["physical envelope guards (unchanged):<br/>rotor-RPM-warning ease, blade-stall rate cap,<br/>engine-RPM schedule, anti-windup @ +-1.0"]
  TBIND --> ENV
  PBIND --> ENV
  SPEEDUP --> ENV
  ORD --> ENV
```

`floor_binding` is checked **first**, above terrain, only because it is cheap to check and both
outcomes feed the same `a_ref_final` seed terrain's own check compares against — not because
floor safety outranks terrain safety (they do not conflict; see "combine by taking whichever
wants more climb" above). Pedal easing is the only contender actually subordinated by priority,
and only to these two.

#### Tuning constants (revision)

**Removed, not widened** (never shipped — see "What reading the code turned up" point 1):
`floor_binding_accel_cap_mps2`. No replacement constant is added; the formula (`a_required`) is
the only "value," and it is computed, never configured.

> **Superseded 2026-11-29** ("U21 revised, sane-values bound, controllability-first" below): "No
> replacement constant is added... computed, never configured" no longer holds —
> `protective_accel_cap_mps2`/`protective_w_cap_mps` are exactly the replacement constants this
> paragraph said would not exist, added once an uncapped `a_required` of 1458 m/s² (debug
> 2026-11-29, defect 2) showed "needed means needed" cannot mean "no sane bound at all."

**Non-finite check (standing rule).** `sink_now`/`stopping_margin_m`/`margin_now`/`a_required`
are all derived from `measured.h_m`/`measured.w_mps`, already finite-checked at the law's own
boundary (`run_active_frame`'s merge) before `law_update` ever sees them; `margin_now`'s own
`math.max(..., 0.1)` guards the division the same way `law_terrain_w_floor`'s existing division
guards already do — no new boundary-float path.

#### Co-moving fields (revision)

Trigger (6a) re-checked, same basis M3/low-speed-yaw used, because `floor_binding` joins
`terrain_binding`/`pedal_binding` as a third field written at the same combination point and read
by the same downstream consumers (D.2's `a_u_d` pick, the `h_ref`-follows branch). Construction
sites grepped at the tip, same list M3/low-speed-yaw already grepped: `law_init_at_take` (only
creation — gains `floor_binding = false`, same posture as `terrain_binding = false`/`pedal_
binding = false` at ~978/~985), `law_apply_goal`/`law_update` copy with `pairs`, `fc_law = nil` at
`request_release`/`check_envelope` failure/the two park/arm sites/`on_stop`/`reset`. `floor_
binding` is **not** given a falling-edge "return" state the way `terrain_binding` has `terrain_
return` (U27 below) — this pass's own scope is arresting the sink, not easing the climb-out
afterward.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `floor_binding` (NEW) | internal | every `law_update` step | recomputed fresh; `false` at take |
| `a_ref_final` | internal | `floor_binding` true | `= a_required` (uncapped); `h_ref = measured.h_m`; `a_u_d = a_u_d_ordinary` |
| `terrain_binding` | internal | `floor_binding` true, terrain's capped demand not yet larger | **unaffected** — `floor_binding`'s own value becomes the new baseline terrain compares against, so terrain still wins if its own (now also uncapped-once-binding) demand is larger |
| `pedal_binding` | internal | `floor_binding` **or** `terrain_binding` becomes true | `false` this step — both ground-safety demands strictly subordinate it, never the reverse (the gate's own `and not floor_binding` is the only new condition; `terrain_binding`'s existing exclusion is unchanged) |
| `h_ref`, `a_u_d` | internal | `terrain_binding` **or** `floor_binding` | `h_ref = measured.h_m`; `a_u_d = a_u_d_ordinary` (existing M3 row, `or floor_binding` added) |

#### Tests

- **Both named xfails become real, passing assertions.**
  `test_a_developed_sink_at_a_low_margin_entry_crosses_the_floor` (break case) and
  `TestPedalCeilingNeverCrossesTheRealFloor::test_real_aircraft_height_never_drops_below_the_floor`
  (pedal-ease-exit case, 55 m entry) lose their `xfail` marker and are renamed to reflect the
  outcome. **Measure the residual first, do not guess the tolerance**: with the cap genuinely
  removed (not raised to 5.0), the residual should be materially tighter than the old 5.0-cap
  fix's own <0.5 m figure, bounded now only by toy-plant discretization/loop-lag — assert whatever
  the probe actually measures with headroom, not a number carried over from the superseded design.
- **Add the 80 m pedal-ceiling entry** (`TestPedalCeilingNeverCrossesTheRealFloor`'s own docstring
  names both 80 m and 55 m as measured during this pass's own diagnosis, but only 55 m is coded) —
  same driver, `h_m=80.0`, same sustained `pedal_total=0.38` forcing; both must now clear the
  floor.
- **The non-break general case, as an explicit test, not only a probe.** The established-sink
  fix's own Q1 investigation ran the ordinary (non-break) 70 m/−8 m/s case directly against
  `law_apply_goal({alt_m = floor, alt_ref = "agl"})` and measured it — but never turned that into
  a committed test. Add it (mirroring `TestLV2ReworkRealAircraftNeverCrossesTheFloor`'s own
  driver, no heading-rate override, no bank): −6/−8/−10 m/s at 70 m entry, and the 250 m/−10 m/s
  non-engagement check (`floor_binding` stays false throughout, confirming the mechanism is a
  no-op when nowhere near the floor).
- **The break sweep from the unbuilt fix's own Tests section**: −6/−8/−10 m/s at 70 m entry, 220
  km/h, through `_run_lv2_floor_integrated`; −6 already clears today and must stay clearing; −8/
  −10 must now clear.
- **Terrain-uncapped regression**: a scenario where the lookahead's own warning time is
  deliberately shortened (a steep point close in, or a late-arriving grid) so the comfort-capped
  terrain demand alone would not reach `w_floor` in time — confirm the uncapped branch engages
  and the aircraft clears the point, where it would not have under the old, always-capped
  formula. Pair with an ordinary, well-warned climb (today's existing terrain tests) to confirm
  **no change** there — the trigger comparison stays capped-vs-capped, so a well-warned climb
  must produce bit-identical `a_ref_final`/`w_ref` trajectories to before this amendment.
- **Routine-command no-op, explicit, not assumed.** Run a "climb 300" and a "speed 250" from level
  cruise, nowhere near any floor or terrain — `floor_binding`/`terrain_binding` stay false
  throughout and the resulting trajectory is bit-identical (or within floating-point tolerance) to
  the pre-amendment trajectory, confirming the routine shaper caps (`alt_accel_cap_mps2`, `speed_
  accel_cap_mps2`, `heading_accel_cap_deg_s2`, the low-speed schedule) are untouched for ordinary
  flying — this is the direction's own "(b)" distinction made into a regression lock, not left
  to the structural "no-op whenever margin is large" argument alone.
- **Pedal-subordination regression (extends the existing "Terrain subordination" test)**: a
  scenario where `floor_binding` and the pedal-near-ceiling condition are both true at once —
  `pedal_binding` stays false, the aircraft arrests the sink, and the pedal is left to pin at the
  true physical stop (the accepted floor-vs-pedal edge case, named in Risks, watched not solved).
- **No regression**: full `TestLV2*`/`TestM3*`/`TestBreakHeightFloor`/`TestPedalCeiling*` classes
  and the full non-slow suite, confirmed by running them, not assumed from the structural argument
  — same discipline the established-sink fix's own (unbuilt) Tests section already specified.

#### Risks & Unknowns

- **`goal_jerk_hover_mps3`/`goal_jerk_edge_mps3` could throttle the uncapped demand near hover.**
  `a_u_goal_s = a_ref_h` directly only at `lambda >= 1.0` (forward flight); below that, `a_u_goal_s`
  is jerk-limited toward `a_ref_final` at `goal_jerk*dt` per frame. Every scenario in this plan's
  own Tests (70–250 m entries at 150–220 km/h, and the pedal-ceiling scenario's own test rig) sits
  at `lambda = 1`, so this does not show up there — but the low-speed-yaw amendment's own pedal-
  ceiling *scenario* (sortie 2, decelerating through a hover-adjacent regime) is exactly where
  `lambda < 1` and this would matter. Not fixed here (the user's own list of caps to bypass named
  the four shaper/schedule caps, not the jerk ramp) — flagged, and the card should watch whether a
  floor/terrain emergency pull commanded near hover is visibly blunted by the ramp. If it is, that
  is a follow-up decision (bypass the ramp too for `floor_binding`/`terrain_binding`), not assumed
  away.
- **Floor-vs-pedal is now a named accepted edge case, mirroring the existing terrain-vs-pedal
  one.** If `floor_binding` genuinely needs more collective than the real aircraft's anti-torque
  authority can deliver at the pedal stop, nothing in this law models that as a hard limit — the
  aircraft climbs (or arrests sink) and the pedal pins at the true physical stop. Accepted per the
  user's own "1 - ok" (the emergency pull in any flight), named explicitly here rather than left
  implicit in "bounded by the physical envelope."
- **A step in `a_ref_h`/`a_ref_final` is now possible on the frame `floor_binding` first fires**
  (going from the small comfort-capped value to the full `a_required` in one step) — this is
  exactly the "emergency pull of about 1.5 g... in any flight" the user accepted ("1 - ok"), not a
  new concern, but the card should note whether it reads as a jolt in the collective rather than a
  firm, continuous pull.
- **U26's accepted residual is now measured against a different (uncapped) mechanism than the one
  it was originally answered against** — see the U26 pointer above; the residual is expected
  smaller, not larger, so this is not expected to change the answer, but Tests measures it rather
  than assuming so.
- **Toy-plant caveat, unchanged from every prior amendment in this plan**: `plant_w_gain`/`plant_
  w_damping` remain a simplified stand-in for real DCS vertical dynamics — the live card is the
  real verification, especially for whether the uncapped collective demand is something the real
  aircraft (and its RPM/blade-stall guards) actually tolerates as designed.

#### Decisions Requiring User Input

**Settled by the main loop, 2026-11-28 (not put to the user — both follow from words already given):**
- **U27 = YES, against the recommendation below.** The user's direction was *"Ask for *needed*
  acceleration/lift, in any direction and in any situation"*, then *"(b) Needed means needed"* —
  "any situation" includes near hover, which is exactly where the low-speed yaw amendment's
  pedal-ceiling case lives. So every protective demand (`floor_binding`, `terrain_binding`, and the
  pedal-ceiling ease's own arrest) also bypasses the jerk-limited ramp; routine goal changes keep it.
  Add a near-hover (`lambda < 1`) floor/terrain test to prove the bypass.
- **U28 = recommendation (no separate return state)** — internal, no behaviour the user asked about.

- **U27: should `floor_binding`/`terrain_binding` also bypass the jerk-limited ramp
  (`goal_jerk_hover_mps3`) near hover, where it currently sits between the uncapped demand and
  `a_u_d`?** Recommend: no, not in this pass — the direction named the shaper/schedule caps
  specifically (`alt_accel_cap_mps2`, `speed_accel_cap_mps2`, `heading_accel_cap_deg_s2`, the
  low-speed schedule), not the jerk ramp, and every scenario this pass can test sits at `lambda =
  1` where the ramp is already a no-op; revisit only if the card shows a near-hover floor/terrain
  event visibly blunted by it (Risks).
- **U28: does `floor_binding` need its own ease-down "return" state (mirroring `terrain_return`)
  once it releases, so an emergency arrest does not snap straight back to the ordinary shaper?**
  Recommend: no, not in this pass — `terrain_return` exists because a terrain-driven climb is the
  *routine* case the look-ahead is built for (crossing ridges is expected, frequent, and should
  feel smooth); `floor_binding` firing at all is the rare, already-accepted "emergency pull" case,
  where a firm return to level tracking is consistent with "not hitting the ground is priority"
  rather than something to additionally smooth. Revisit if the card shows a jarring hand-back once
  `floor_binding` clears.

## LV-3 amendment (2026-11-27)

Architect pass. Branch `fix/bl16-flight-epoch-bound` (pushed as `origin/feature/bl16-lift-vector-
law`), tip `a9afa8da`. LV-2 is built and approved, **not yet flown**. Inputs read in full:
`explore-notes.md` "LV-3 explore (2026-11-27)" (the specification; the user's words govern);
this plan's A–K, Implementation Plan item 4, Tests, Risks, and the LV-1 and LV-2 amendments;
`alignment.md` E1–E17; `docs/acceptance/2026-11-24-sortie-feedback.md` (row 10 and its trace note)
and `2026-11-27-sortie-feedback.md`; `plans/flight-control/explore-notes.md` "Mode-1 hover";
`body-layer/ROADMAP/BL-16.md` "Later — mode 1 hover". Code read at the tip:
`flight_control.lua` (`law_apply_goal`, `law_init_at_take`, `law_update`, `law_outputs`,
`est_sample`, `run_active_frame`, getters), `flight_profile.lua` in full, `flight_desired.lua`
(`reseed_from_measured`, `write_internal`), body-layer `clamp_speed`. **Trace read**:
`refly6_flight_trace.log` (sixth re-fly, the 60 km/h runaway, t = 330–363), from the
`DCS-petrobrain-epochfix` worktree where the gitignored logs live.

**Value against effort (1a).** Proportionate. The all-speed yaw damper is the cheapest piece and
fixes the one flown defect (the runaway); the hover pieces are what "any speed" (Q1) costs and are
already confirmed by the user. Hover *commands* (translate, fixed-spot hold, move up/down) stay in
BL-16 "Later — mode 1 hover" and are out of scope; a position term at `λ = 0` is where they plug in.

### What reading the code and the trace turned up (step 3a), before designing

1. **The 60 km/h "left-yaw runaway" was a sideslip build-up first, and a yaw only at the end.**
   Sixth re-fly, t = 337–363, decelerating 108 → 60 km/h on heading hold:

   | t (s) | ground speed (km/h) | along nose / sideways | sideslip `aoss` | yaw rate ψ̇ (°/s) | bank | ball | pedal cmd |
   |---|---|---|---|---|---|---|---|
   | 337 | 108 | 108 / 13 | 7° | −0.5 | 0° | 0.03 | +0.19 |
   | 346 | 86 | 80 / 30 | 21° | −0.6 | +2° | 0.00 | −0.07 |
   | 354 | 74 | 55 / 49 | 42° | −2.0 | +4.5° | 0.05 | +0.23 |
   | 358 | 82 | 28 / 77 | 68° | −8.8 | +12° | 0.16 | +0.56 |
   | 361 | 108 | −15 / 107 | 65° | −0.9 | +29° | 0.47 | +1.00 |

   For about 20 s the nose barely moved (ψ̇ −0.2 to −2 °/s) while the aircraft slid right through
   the air, ball centred, under the 2–5° of right bank that heading hold kept asking for (bank-to-
   turn, the forward law). The nose did not follow the bank. The violent yaw (−10 °/s) came only
   once the sideslip passed about 55°. **No wind in this segment:** `aoss` equals `atan(sideways/
   along-nose)` from the ground velocity to within 0.5° throughout, so air and ground velocity were
   the same. (The 2026-11-24 sortie note's "wind … ~40° crab" reading of its own row 10 may need the same
   check; that trace was not re-read here.) What follows from
   it:
   - The user's cue, *"nose moving sideways… the yaw movement"*, is the nose **not following the
     flight path**. "Yaw the bank does not explain" catches exactly this: the 2–5° bank implies
     +1 to +2 °/s of right yaw at that speed (`g·tan φ / V`, 2–4.5° at 24–21 m/s), the nose did
     −0.6 to −2, so the unexplained yaw was 2–4 °/s from the start of the slide, while the ball
     read nothing. **Unexplained yaw rate is the rate of change of sideslip**, so the damper
     below must not be washed out (high-pass filtered): a washout would filter out exactly this
     slow, 20 s build.
   - The `λ` source did not decide this case (U12): ground and air speed were equal.
   - **Probable contributor, unconfirmed:** pitch stayed nose-up 2–4° while the along-nose ground
     speed fell from 75 to below the 60 goal. If `LoGetIndicatedAirSpeed` is the total airspeed
     including the sideways part (ground speed stayed ~74 km/h), the speed loop kept decelerating
     the nose-forward component as the slide grew. The trace does not carry IAS, so this cannot be
     checked; LV-3 adds IAS and TAS to the trace (Risks).
2. **The right-pedal limit (+0.5) bounds only the `t_y` integrator, not the pedal command.**
   `law_update` clamps `t_y` to `[pedal_limit_negative, pedal_limit_positive]`; `law_outputs` adds
   the ball proportional term and `turn_coord_pedal` on top and clamps the sum only to ±1. In the
   runaway `t_y` sat at +0.5 while the command reached +1.0. The confirmed reading ("the existing
   absolute limits, right +0.5, still apply on top") assumes otherwise. U13.
3. **The existing heading shaper cannot meet "45° in ≤ 10 s" at hover.** At `omega_heading` 0.3 a
   45° step reaches 2° of the goal in ~17 s (simulated, the law's own shaper equations). `ω` 0.7
   with an 8 °/s rate cap and the hover accel cap (6 °/s² × `schedule_gain_min` 0.3 = 1.8 °/s²)
   gets there in ~9.7 s with zero overshoot. Also, `r_max` comes from `law_turn_rate_at_bank` and
   is meaningless near zero airspeed (0 below 1 m/s, then the 30 °/s fallback; 29 °/s at 7 m/s).
4. **The shapers can step their acceleration, so a commanded change steps the attitude target.**
   Each shaper is second-order: on a new goal its acceleration jumps straight to the (scheduled)
   cap. At 60 km/h a "speed 0" steps `a_f,d` by ~1.1 m/s², i.e. ~6° of pitch target in one law
   step, which the inner loop then flies at its own fast rate. That is what the user means by *"not
   the angles but how fast they change"*. Simulated: slewing that goal acceleration (not the
   reference) cuts the peak jerk of `a_f,d` from ~33 to ~1 m/s³ with the same settle time and no
   overshoot (D, "Low-speed gentleness"). A jerk limit **inside** the shapers instead overshoots
   badly (31° on a 45° heading step) because nothing brakes it; rejected.
5. **"Pedal leads collective at the same moment" is already built.** The torque feed-forward
   `k_pedal_from_collective_rate · u_c_rate · rotor_dir` is integrated into `t_y` in the same law
   step that moves collective. No change; LV-3 only keeps the hover band from cutting it (E).
6. **Latent leak:** `flight_desired.write_internal({heading_deg})` sets `hdg_mode = "heading"` but
   never clears `bank_hold_deg`. Harmless today (no settle path runs from a held bank); live as
   soon as LV-3's held-bank conversion (F) uses it.
7. **`in_band_speed` can never be true at a speed goal of 0** (`speed_band_frac × 0`).
8. **The estimator already computes a placeholder `λ`** (hard-coded 25 → 50 km/h on `v_g`, read by
   nothing, `est_reset` sets it to 0). LV-3 replaces it with the profile's breakpoints.
9. **`low_slow_rpm` (G) was never built** — the LV-2 amendment deferred it to LV-3; its card row
   relied on `ROTOR_RPM_DUMMY_PCT`, which no longer applies now that rotor RPM is read live. U17.

**Constants checked (widened 4a rule).** Grepped `flight_profile.lua` in full, `flight_control.
lua`'s `fc_limits`/`FC_LIMIT_BOUNDS`, and `body-layer/config/defaults.toml` for hover, yaw, pedal,
blend, drift, jerk, VRS and speed constants. **Reused:** `turn_settle_deg_s` (the "not turning"
test for learning the hover pedal), `k_turn_coord_pedal` (the hover yaw-rate feed-forward, as
is), `k_pedal_from_collective_rate` (the pedal lead), `k_speed_error` (the ground-speed term),
`heading_accel_cap_deg_s2 × schedule_g` (hover yaw acceleration), `schedule_gain_min`/
`schedule_full_speed_kmh` (unchanged, IAS-based), `vrs_*` (unchanged), `pedal_limit_*`
(unchanged, U13), `ball_centre`. **Replaced:** the estimator's hard-coded 25/50 `λ`. **No existing
constant governs** the 80 km/h blend top, the yaw damper, the hover yaw integrator, the hover
heading bandwidth and rate cap, the drift hold, the hover pedal band or the low-speed goal slew;
all new, all in the profile. `HELI_SURFACE_AGL_MAX_M`/`on_ground_agl_threshold_m` (10 m) still
refuse a take at or below 10 m AGL; hover card rows stay above it.

**Investigator not invoked (step 3).** Two DCS facts are unconfirmed: whether
`LoGetIndicatedAirSpeed` includes the sideways component, and whether `LoGetAngleOfSideSlip`'s
sign and units hold in wind. Neither is needed by the design below (the damper reads Euler yaw
rate and bank, which LV-0 confirmed); both are logged and watched on the card. A desk search would
give at best a forum claim; the trace answers both on the first LV-3 card flight.

### Design Overview (diagrams)

**1. Who owns what.** Grey is unchanged. LV-3 adds no wire field and no body-layer change.

```mermaid
flowchart LR
  subgraph BL["body-layer (unchanged)"]
    CMD["'speed 0', 'turn heading', ...<br/>clamp_speed already 0..280"]
  end
  subgraph LUA["Export.lua"]
    FD["flight_desired.lua<br/>take rule mirror: no bank hold at hover<br/>write_internal also clears bank_hold_deg"]
    PROF["flight_profile.lua<br/>NEW: blend 25 / 80 km/h, yaw damper,<br/>hover yaw loop, hover heading, drift hold,<br/>pedal band, goal slew"]
    EST["estimator<br/>lambda from profile (was hard-coded 25/50)<br/>V_g, V_g,f, V_g,r, psi-dot (kept)"]
    LAW["law_update<br/>speed measure blend, drift hold,<br/>heading split, goal slew,<br/>yaw damper, hover yaw loop,<br/>hover pedal reference, held-bank end"]
    OUTS["law_outputs (every frame)<br/>pedal sum, then hover band"]
  end
  CMD --> FD -- "by stamp" --> LAW
  PROF --> EST
  PROF --> LAW
  EST -- "measured.lambda, V_g,f, V_g,r" --> LAW --> OUTS
  LAW -- "held bank ended at hover:<br/>settle write-back" --> FD
  EST -- "getters: lambda, take speed" --> FD
```

**2. One blend, three regimes.** `λ` from horizontal ground speed (vector length): 0 at or below
25 km/h, 1 at or above 80, linear between (U12). Above 80 km/h everything is LV-2 except the yaw
damper.

```mermaid
stateDiagram-v2
  direction LR
  Hover: Hover, at or below 25 km/h (lambda = 0)
  Blend: Blend, 25 to 80 km/h
  Forward: Forward, at or above 80 km/h (lambda = 1)
  Hover --> Blend
  Blend --> Forward
  Forward --> Blend
  Blend --> Hover
  note right of Forward
    LV-2 law unchanged, plus the yaw damper
    speed = IAS, bank owns heading,
    ball loop owns steady pedal
  end note
  note right of Blend
    every term weighted by lambda
    goal-driven changes slewed (gentler as lambda falls)
    feedback untouched
  end note
  note right of Hover
    speed = ground speed along the nose
    pedal turns to heading (yaw-rate loop), bank does not turn
    bank (lateral cyclic) counters crosswind drift, sideways ground speed held at 0
    pedal within +-0.3 of the learnt hover pedal only during a commanded heading change
    holding heading: any pedal, full range
    a turning bank ends here, heading holds (drift bank stays)
  end note
```

**3. The pedal channel.** One integrator, three overlays, one band. The yaw damper's reference
slides from "the rate the bank implies" (forward) to "the commanded rate" (hover), so one term is
both the all-speed damper and the hover yaw-rate loop's proportional part.

```mermaid
flowchart LR
  BALL["ball - centre"] --> TI
  YR["psi-dot (Euler)"] --> EY["unexplained yaw<br/>e = psi-dot - expected<br/>expected = lambda * rate bank implies<br/>+ (1 - lambda) * r_d"]
  BANK["bank, V_t"] --> EY
  RD["r_d (heading shaper)"] --> EY
  UC["u_c_rate"] --> TI
  EY --> TI["t_y integrator<br/>+ lambda * k_ball * ball<br/>+ (1 - lambda) * k_yaw_i * (-e)<br/>+ torque FF (pedal leads collective)<br/>clamped to pedal limits (as today)"]
  EY --> YD["yaw damper overlay<br/>-k_yaw_damp * e, capped<br/>every speed, no washout"]
  BALL --> BP["ball P overlay, x lambda"]
  RD --> TC["turn_coord_pedal (kept)<br/>= hover yaw-rate feed-forward"]
  TI --> SUM["pedal sum"]
  YD --> SUM
  BP --> SUM
  TC --> SUM
  SUM --> BAND["hover band<br/>ref +- w(lambda), w = 0.3 at hover,<br/>2.0 at 80 km/h (never binds)"]
  REF["pedal_hover_ref<br/>follows the output while not turning,<br/>frozen during a heading change,<br/>shifted by the torque FF"] --> BAND
  BAND --> OUT["pedal command"]
```

**4. Low-speed gentleness: slow the goal, not the feedback.** Only the shapers' own accelerations
are slewed, below 80 km/h. The references (`v_ref`, `h_ref`) are not touched, so they still cannot
overshoot; every correcting term is added after the slew.

```mermaid
flowchart LR
  G["goal: speed / altitude"] --> SH["shaper (kept)<br/>a_ref, v_ref, h_ref"]
  SH -- "a_ref (goal-driven)" --> SL["slew, below 80 km/h only<br/>jerk J(lambda): 0.5 m/s3 at hover,<br/>5 at 80, off above"]
  SL --> SUMD["desired accel a_d"]
  FB["feedback (fast, unchanged)<br/>k_speed_error, k_vs_error, k_alt_error<br/>trim integrators, collective integrator,<br/>inner attitude loop, ball, yaw damper"] --> SUMD
  SUMD --> FF["pitch / bank / collective targets<br/>and, through u_c_rate, the pedal lead"]
```

**5. The runaway, before and after.** What the trace shows, and which term now sees it.

```mermaid
flowchart TB
  A["decelerating 108 -> 60 km/h,<br/>heading hold, bank-to-turn"] --> B["heading creeps left -> r_d right -><br/>2-5 deg right bank"]
  B --> C{"nose follows the bank?"}
  C -- "fast flight: yes (weathervane, ball sees slip)" --> OK["coordinated turn"]
  C -- "slow: no" --> D["aircraft slides right, nose stays put<br/>sideslip 7 -> 42 deg in 17 s<br/>ball centred (blind at low airspeed)"]
  D --> E["LV-1/LV-2: nothing reacts<br/>(pedal flies only the ball)"]
  E --> F["sideslip > 55 deg: yaw -10 deg/s, runaway"]
  D --> G["LV-3: bank implies +1..+2 deg/s,<br/>nose does -0.6..-2 -> 2-4 deg/s unexplained<br/>-> damper adds right pedal from the start,<br/>nose follows the flight path"]
  G --> H["and below 80 km/h the bank's share<br/>of heading shrinks with lambda"]
```

**6. A held bank as the aircraft slows (U15).**

```mermaid
stateDiagram-v2
  direction LR
  Held: hdg_mode = bank (forward, full)
  Fading: bank share x lambda, 25-80 km/h<br/>pedal yaw share capped at hover rate
  Ended: hdg_mode = heading on the heading reached<br/>(written back to desired)
  Held --> Fading: ground speed below 80
  Fading --> Held: back above 80
  Fading --> Ended: lambda reaches 0 (25 km/h)
  Held --> Ended: heading-type command (unchanged, Q3)
  Fading --> Ended: heading-type command
```

### A. Estimator: `λ` from the profile

- New profile fields `lambda_hover_kmh = 25.0` (the user's hover threshold, 2026-11-19) and
  `lambda_forward_kmh = 80.0` (the user's 2026-11-27 *"down to 80 km/h as implemented now"*).
- One pure helper, `law_lambda(v_g_mps, profile)`, linear between the two, clamped to [0, 1];
  **a non-finite or missing input returns 1.0** (the forward law, today's behaviour — the same as
  "unknown", never a plausible-looking hover). `est_sample` calls it; the hard-coded 25/50 goes.
  `est_reset` sets `est.lambda = nil` (was 0.0, which read as "hover"); `run_active_frame` merges
  `measured.lambda` only when primed, and every law function reads `measured.lambda or 1.0`.
- Input: `est.v_g` (horizontal ground speed, vector length), as the plan and the user's hover
  definition have it (U12).
- Trace gains `ias`, `tas`, `v_m`, `yaw_e`, `yaw_damp_pedal`, `pedal_hover_ref`, `a_f_goal_s`,
  `a_u_goal_s` (the runaway diagnosis needed IAS and could not have it). Status gains nothing new
  (`fc_est_lambda` already exists).

### B. Speed and drift: what "speed" means near hover (C, U2)

- **One blended measured speed** `V_m = λ·IAS + (1 − λ)·V_g,f` (ground speed along the nose,
  signed: backwards is negative). It replaces `measured.ias_mps` in exactly four places:
  the speed-error term of `a_f,d` (`k_speed_error·(v_ref − V_m)`), `in_band_speed`, the take's
  `v_ref` seed and the take's default `speed_goal_mps`. So "speed 0" means stopped over the ground,
  in wind too. The shaper itself is unchanged. `desired.ias_kmh` keeps its name and wire shape; near
  hover it carries `V_m` (no wire change, U2's "speed = ground speed near hover").
- `flight_desired.reseed_from_measured` seeds `desired.ias_kmh` from a new getter
  `flight_control.get_take_speed_kmh()` (`V_m`), falling back to IAS as today if the getter is
  missing.
- **Speed band floor:** `in_band_speed` uses `max(speed_band_frac · goal, speed_band_min_mps)`,
  `speed_band_min_mps = 1.0` (profile; 3.6 km/h), so a "speed 0" can be in band.
- **Drift hold** (C, kept from the plan): `a_r,d = λ·a_r,turn + (1 − λ)·(−k_drift_hold·V_g,r)`, with
  `a_r,turn` today's `V_t·r_d` (or the held-bank relation). Lateral cyclic stops sideways ground
  motion near hover; a position is not held (drift at speed 0 accepted, user answer 4).
  `k_drift_hold = 0.3` per s (1 m/s sideways asks 0.3 m/s², about 1.7° of bank).

### C. Heading near hover: the pedal yaws, the bank does not turn

**Corrected 2026-11-28 (user, verbatim):** *"not \"never bank\". Countering cross wind requires
bank. Sideways hover translate requires bank. Do not bank to turn to heading, use pedals, that is
true."* The rule is about **turning to a heading** only: near hover the pedal turns the nose and
the bank takes no share of the heading job. Bank stays fully available for everything else — the
drift hold (B, lateral cyclic against sideways ground speed, which is how a crosswind is countered)
and, later, sideways hover translate (BL-16 "Later"). Nothing below limits bank for those.


- The heading shaper's bandwidth, rate cap and accel cap blend with `λ`:
  `ω = λ·omega_heading + (1 − λ)·hover_omega_heading` (0.3 → 0.7);
  `rate_limit = λ·r_max + (1 − λ)·hover_yaw_rate_max_deg_s` (8 °/s at hover); the accel cap stays
  `heading_accel_cap_deg_s2 × schedule_g` (1.8 °/s² at hover). A 45° change at hover: within 2° in
  ~9.7 s, peak 8 °/s, no overshoot, a soft S. A break (`rate_override_deg_s`) keeps LV-2's own
  bandwidth and caps; below 80 km/h its `rate_limit` is blended the same way, so a break entered
  slow at hover-ish speed becomes a calm pedal turn (U6 holds).
- `r_d` goes to two places: the bank (through `a_r,turn`, weight `λ`) and the pedal (through the
  yaw loop, weight `1 − λ`, D). Nothing else changes in step 1.

### D. Pedals: yaw damper at every speed, yaw-rate loop near hover

**The unexplained yaw** `e = ψ̇ − ψ̇_exp`, with
`ψ̇_exp = λ·law_turn_rate_at_bank(φ, max(V_t, yaw_damp_v_floor_mps)) + (1 − λ)·r_d`
(reuses the existing helper; `ψ̇` is the estimator's Euler yaw rate). In forward flight `ψ̇_exp` is
the rate the bank implies, so in steady coordinated flight `e ≈ 0` and the term is silent; near
hover it is the commanded rate.

- **Yaw damper overlay (all speeds):** `yaw_damp_pedal = clamp(−k_yaw_damp·e, ±yaw_damp_max)`,
  recomputed every law step, never integrated, added at `law_outputs` — the same "position
  overlay" shape as `turn_coord_pedal` and the ball P term. Sign: nose yawing left of what the bank
  implies (`e < 0`) → right pedal (positive command). **No washout**, because unexplained yaw rate
  is the sideslip rate (finding 1). A small standing bias in forward flight (the bank-implied rate
  is approximate in a climbing or descending turn) is absorbed by the ball integrator: the pedal
  sum and the ball are unchanged at steady state, so no crossed controls.
- **Reconciling plan F / finding 2, in writing.** Finding 2 forbids a **heading or yaw-rate loop
  in forward flight** because bank owns heading there and a pedal loop on heading would fight it.
  The damper has no heading reference and no rate goal of its own: its forward-flight reference is
  whatever the measured bank already implies. It cannot hold a heading, cannot command a turn and
  reads zero in any coordinated turn, so the reason behind finding 2 still holds. What changes is
  "the pedal flies only the ball": the user asked for yaw-based pedal in all flight to damp the
  yaw oscillation seen "even when flying the ball". A deliberate change, not a reversal.
- **The ball's share is `λ`-weighted** (integral and proportional): at low airspeed the ball reads
  nothing (finding 1), so it fades as the yaw loop takes over.
- **Hover yaw-rate integral:** `ṫ_y += (1 − λ)·k_yaw_rate_i·(−e)` alongside `λ·k_ball·(ball −
  centre)` and the unchanged torque feed-forward. The integral learns the anti-torque pedal (the
  "hover-stable" value) and the extra pedal a steady yaw rate needs; `turn_coord_pedal`
  (`k_turn_coord_pedal·r_d`, kept as is) is the hover yaw-rate feed-forward.
- **Pedal leads collective**: the existing torque feed-forward, unchanged (finding 5). The growing
  right-pedal need in transitional lift and below is left to the integrator on yaw and the ball,
  per the user (*"this can be done with the control law from vertical speed and yaw"*). No
  speed-scheduled pedal trim.

  > **Superseded 2026-11-30** ("Fly it like the pilot (2026-11-30)", section C(a), U30). The
  > user's hand-flown sortie 10 measured a separate speed term in the pilot's feet: +0.23 right
  > pedal per 100 km/h lost, independent of the collective (regression over 214 → 10 km/h, R²
  > 0.91, `aircraft-layer/research/2026-11-30-pilot-reference-technique.md` §3). A speed-driven
  > anti-torque pedal feed-forward (`k_pedal_from_speed`, 0.0023 per km/h of the law's blended
  > speed `v_m`) now leads the yaw and ball integrators, which still trim the rest. Setting the
  > constant to 0 restores this paragraph's behaviour. The torque feed-forward's coefficient is
  > also `λ`-blended there (0.35 in forward flight, 0.6 at hover).
- **In a break (LV-2, above 80 km/h):** on roll-in the bank leads the yaw, so `e < 0` for a right
  break and the damper adds pedal **into** the turn while the nose catches up; on roll-out the yaw
  outlives the bank and the damper pushes against it. Both act only while the nose and the bank
  disagree, both are capped at `yaw_damp_max`, and the ball loop still owns the steady pedal. It
  can only reduce, not add, yaw overshoot on roll-out; the LV-2 overshoot figures (~5.5° / 7–10°)
  are the baseline the card compares against. Setting `k_yaw_damp = 0` gives the LV-2 law back
  bit-exactly above 80 km/h (tested), for a comparison row.
- **Bit-exact at take:** `yaw_damp_pedal` is computed at take from the same measured frame and
  backed out of `t_y`'s seed together with the (now `λ`-weighted) ball P term — the established
  pattern (`t_y = command.pedals − t_y_p_at_take − yaw_damp_at_take`).

### E. The hover pedal band (±0.3, user)

**Corrected 2026-11-28 (user, verbatim):** *"\"pedal within +-0.3 of hover pedal\" -> applies to
commanded heading change. To maintain current heading in hover, any pedal settingn is allowed."*
So the band **binds only while a commanded heading change runs** (`|r_d| ≥ turn_settle_deg_s`).
While holding heading the clamp is not applied at all (the absolute pedal limits, U13, still are).
The bullets below are read with that gate: `pedal_hover_ref` still follows the pedal while holding
and freezes at the start of a heading change, and the clamp in the second bullet runs only during
the change. Test: holding heading at hover with a large yaw disturbance, the pedal goes beyond
ref ± 0.3 unclamped; during a commanded 45° change it stays inside.


- New law state `pedal_hover_ref`. Each law step: while the heading is not being changed
  (`|r_d| < turn_settle_deg_s`), it follows the pedal command (so it is "the value where hover is
  stable" whenever the aircraft is holding heading); while a heading change runs it is **frozen**,
  except that it moves with the torque feed-forward (`+ k_pedal_from_collective_rate · u_c_rate ·
  rotor_dir · dt`), so the band never cuts the pedal lead on collective.
- At `law_outputs`, after summing: `pedal = clamp(sum, ref − w, ref + w)` with
  `w = hover_pedal_band + λ·(hover_pedal_band_forward − hover_pedal_band)` (0.3 at hover, 2.0 at
  80 km/h and above, where it can never bind). The existing absolute limits stay where they are
  today (U13).
- At take `pedal_hover_ref = command.pedals`, so the take frame is inside the band (bit-exact).
- If the band binds, a hover heading change is slower than 10 s; that is the user's trade
  (*"we'll refine after testing if necessary"*), visible in the trace.

### F. Held bank and take at low speed (U15)

- **Take rule:** unchanged except that at `λ = 0` (25 km/h and below) a take with `|φ̄| ≥ 5°` holds
  heading, not the bank — in hover a bank is a sideways translation, not a turn (*"Bank in hover is
  not the way to change heading"*). Mirrored in `flight_desired.reseed_from_measured` via a new
  getter `flight_control.get_lambda()` (falls back to today's rule if missing).
- **A held bank while slowing:** between 80 and 25 km/h it keeps going with its bank share
  weighted by `λ` (flatter as speed falls) and its pedal share's rate capped at
  `hover_yaw_rate_max_deg_s` (without the cap, `g·tan(30°)/V_t` at 2 m/s is 160 °/s). Q3 still
  holds — a speed command does not end it. **When `λ` reaches 0 it ends**: `law_update` sets
  `bank_hold_deg = nil`, `heading_goal_deg = psi_ref`, and the existing heading shaper decays `r_ref`
  to zero (no snap). `run_active_frame` writes the heading back with the existing settle write-back
  (`prev_bank_hold ~= nil and fc_law.bank_hold_deg == nil` → `write_internal({heading_deg})`), and
  `write_internal`'s heading branch also clears `bank_hold_deg` (finding 6).

### G. Low-speed gentleness: slow the goal, keep the feedback fast

User: *"It's not the pitch/bank angles themselves but how fast they change. Same for collective and
pedals. While fast response may be needed to correct and stabilize, flight state changes should be
more gradual than in fast flight."* (This refines E16's "gentleness is in the size of each
correction": the corrections stay fast and small; the commanded change of state is what slows.)

- The speed and altitude shapers' accelerations (`a_ref_v`, `a_ref_h`) pass through a slew into new
  state `a_f_goal_s`/`a_u_goal_s` before they enter section C:
  `a_goal_s += clamp(a_ref − a_goal_s, −J·dt, J·dt)`, with
  `J = goal_jerk_hover_mps3 + λ·(goal_jerk_edge_mps3 − goal_jerk_hover_mps3)` below 80 km/h and
  **no slew at all at `λ = 1`** (`a_goal_s = a_ref`, so LV-2 is bit-identical above 80 km/h).
  First cut 0.5 m/s³ at hover (about 2.6 °/s of goal-driven pitch change) and 5 m/s³ at the 80 km/h
  edge (never binds in practice there).
- Everything after the slew is unchanged: `k_speed_error`, `k_vs_error`, `k_alt_error`, the trim
  and collective integrators (their errors are computed against the slewed `a_d`, so they do not
  wind up against it), the inner attitude loop, the ball, the damper. The references `v_ref`/`h_ref`
  are not slewed, so they keep their no-overshoot guarantee.
- **Collective and pedal follow for free:** the collective's goal-driven part comes from `a_u,d`
  and `n_d` (both slewed), and the pedal lead follows `u_c_rate`. **Bank and hover yaw** are already
  rate-shaped by the heading shaper's accel cap (a turn onset at 60 km/h is a bank-rate step of
  ~6 °/s, at hover a yaw-acceleration step of 1.8 °/s²); no further slew is added there.
- At take `a_f_goal_s = a_u_goal_s = 0`.
- **Altitude through a stop** is held by the unchanged collective integrator on vertical
  acceleration (`e_u`), which also supplies the extra collective of transitional lift and the
  reduction in ground effect, with no model (user answer 3). U14 asks about the deceleration
  collective nudge below 80 km/h.

### Tuning constants (all in `flight_profile.lua`; no `tuning.py` equivalent in aircraft-layer Lua)

| field | first cut | why |
|---|---|---|
| `lambda_hover_kmh` | 25.0 | user's hover threshold (2026-11-19) |
| `lambda_forward_kmh` | 80.0 | user: *"down to 80 km/h as implemented now"* |
| `k_yaw_damp` | 0.03 pedal per °/s | the runaway's 2–4 °/s unexplained yaw → 0.06–0.12 right pedal from its first seconds, where the ball gave 0; at hover an 8 °/s rate error asks 0.24, inside the cap and the band |
| `yaw_damp_max` | 0.25 | bounds a break roll-in transient (bank leading yaw by 10 °/s would ask 0.3) |
| `yaw_damp_v_floor_mps` | 5.0 | keeps `g·tan φ / V` finite near hover, where its weight is ~0 anyway |
| `k_yaw_rate_i` | 0.03 per (°/s)·s | 1 °/s of steady yaw-rate error moves the trim 0.03/s, the order of the ball integral's response |
| `hover_omega_heading` | 0.7 rad/s | 45° within 2° in ~9.7 s (finding 3) |
| `hover_yaw_rate_max_deg_s` | 8.0 | peak of a calm 45° S-turn; also caps a held bank's pedal share |
| `k_drift_hold` | 0.3 1/s | 1 m/s sideways → ~1.7° of bank |
| `speed_band_min_mps` | 1.0 | lets "speed 0" be in band (finding 7) |
| `hover_pedal_band` | 0.3 | user, confirmed (command domain, −1…+1) |
| `hover_pedal_band_forward` | 2.0 | band width at 80 km/h and above: never binds |
| `goal_jerk_hover_mps3` | 0.5 | ~2.6 °/s goal-driven pitch change at hover |
| `goal_jerk_edge_mps3` | 5.0 | at the 80 km/h edge; the slew is off above it |

Every field is Lua-edited data (no `lo`/`hi`, same trust level as every other profile field). **No
new boundary float** enters from outside the process: LV-3 reads no new telemetry for the law (IAS
and TAS are already read; adding them to the trace is diagnostic). The one non-finite path is `λ`
itself, handled in A (non-finite → 1.0).

### Co-moving fields

Trigger (6a): the regime is derived (`λ`, never stored), but new law state moves with it, and
`hdg_mode`/`bank_hold_deg` are written both externally (`apply_set`, `law_apply_goal`) and
internally (take, the new held-bank end). Construction sites grepped at `a9afa8da`:
`law_init_at_take` (the only place law state is created); `law_apply_goal`/`law_update` copy with
`pairs`, so a field exists only if `law_init_at_take` creates it; `fc_law = nil` at
`request_release`, `check_envelope` failure, the two park/arm sites in `run_flight_control`,
`on_stop`, `reset`. Estimator: `est_reset` (`est_sample` on a gap). Desired: `clear_desired`,
`reseed_from_measured`, `reseed_from_overlay`, `convert_turn_to_heading_for_m2`, `apply_set`,
`write_internal`.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `a_f_goal_s`, `a_u_goal_s` (NEW) | internal | take (voice or unpark) | both 0; outputs bit-exact |
| same | internal | `λ` reaches 1 (≥ 80 km/h) | equal to the raw shaper accel every step (no slew); falling below 80 starts from that value, no step |
| `yaw_damp_pedal` (NEW) | internal | take | the take-frame value, backed out of `t_y`; sum equals `command.pedals` |
| `pedal_hover_ref` (NEW) | internal | take | `= command.pedals` |
| same | internal | heading change starts (`|r_d|` ≥ settle) | frozen, moved only by the torque feed-forward |
| same | internal | heading change ends | follows the pedal command again from the next step |
| `t_y` | internal | any `λ` | ball share `λ`, yaw share `1 − λ`; clamp to `pedal_limit_*` as today |
| `bank_hold_deg`, `heading_goal_deg`, `turn_mode` (law) | internal (NEW) | `λ` reaches 0 with a held bank | `bank_hold_deg = nil`, `heading_goal_deg = psi_ref`, `turn_mode = false`; `r_ref` decays through the shaper |
| `desired.hdg_mode`, `heading_deg`, `bank_hold_deg` | internal (write-back) | same | `"heading"`, heading reached, **`bank_hold_deg = nil`** (`write_internal` fix) |
| same | internal | take at `λ = 0`, `|φ̄| ≥ 5°` | `"heading"`, `bank_hold_deg = nil` (law and `reseed_from_measured` agree) |
| `v_ref`, `speed_goal_mps` (law), `desired.ias_kmh` | internal | voice take | seeded from `V_m`, not IAS |
| same | external | unpark with a mode-2 speed | seed used as given, interpreted as `V_m` (same number near forward flight) |
| `est.lambda` | internal | `est_reset`, first frame | `nil`; the law reads 1.0 until primed |
| every law field above | internal | release, envelope, park, stop, reset | `fc_law = nil`; next take rebuilds all |

### Implementation plan (LV-3, one batch)

1. **Toy plant first, failure reproduced.** A new low-speed driver in `test_flight_control_law.py`:
   ground velocity in 2D, airspeed = ground velocity − wind, heading with yaw dynamics (pedal →
   yaw acceleration, a pedal trim that rises with collective, yaw damping, a weathervane term ∝
   airspeed² × sideslip), side force and ball ∝ airspeed² × sideslip (blind near hover), bank →
   lateral acceleration, a power-required curve that rises below translational lift, optional
   ground effect. **Pass gate for the plant itself:** the current law (LV-2) reproduces the
   runaway — decelerating 108 → 60 km/h on heading hold, sideslip passes 30° with the ball inside
   ±0.05. A plant that cannot fail this way cannot show the fix. Every LV-3 test runs against the
   **shipped** `flight_profile.lua` values (reviewer memory: the shared `_PROFILE` table is a stale
   baseline for several fields).
2. **Yaw damper, all speeds** (D, minus the hover parts). The smallest change that addresses the
   flown defect. `λ` still 1 everywhere.
3. **The regime**: `λ` from the profile (A), `V_m` and the speed band floor (B), drift hold (B), the
   heading split and hover heading shaper (C), the `λ`-weighted ball, the hover yaw integral and
   the band (D, E), the held-bank end and take rule with the `write_internal` fix (F), the two
   getters.
4. **Low-speed goal slew** (G).
5. **Trace fields** (A) and the card.

Checks: `fast-tests.sh aircraft-layer` per stage; body-layer untouched. Performance and security
once, after stage 5 (one batch). Lua budget: `law_update` has 8 upvalues and `run_active_frame` 34
(of 60), measured with `luac5.1 -l`; LV-3 adds at most two to each. `flight_control.lua` has 122
top-level locals (of 200); LV-3 adds no module-level local beyond the two getters on `M`.

### Tests (real-Lua toy plant)

- **`λ` helper:** 0 at ≤ 25, 1 at ≥ 80, linear between; NaN, ±inf and nil → 1.0.
- **Runaway reproduced, then fixed:** the stage-1 scenario with `k_yaw_damp = 0` → sideslip > 30°
  (the plant gate); shipped profile → sideslip stays under 10°, `ψ̇` never below −5 °/s, ball
  centred.
- **Damper sign:** nose yawing left of the bank-implied rate drives the pedal positive (right).
- **Above 80 km/h, unchanged:** with `k_yaw_damp = 0`, every LV-1/LV-2 scenario is bit-identical to
  the tip; with the shipped damper, a steady coordinated 30° turn shows `|yaw_damp_pedal|` < 0.02
  and the ball centred; a 180 km/h break stays within LV-2's measured overshoot and
  `|yaw_damp_pedal| ≤ yaw_damp_max`.
- **Stop 150 → 0:** altitude in band throughout (power curve on); speed monotonic, no reversal
  past −2 km/h; above 80 km/h the pitch rate matches LV-2; below it the goal-driven pitch-target
  rate stays ≤ ~3 °/s; no output step as `λ` crosses 80 and 25 (largest per-step change bounded).
- **Accelerate 0 → 150:** smooth through the blend, the same bound.
- **Hover heading change 45° and 90°, both ways:** 45° within 2° in ≤ 10 s, overshoot ≤ 3°, bank
  within 3°, pedal inside `ref ± 0.3`; with a plant needing more than 0.3, the turn is slower and
  the pedal still never leaves the band.
- **Band does not cut the lead:** a collective step in hover with no heading change moves the pedal
  by the full torque feed-forward, past 0.3 if needed.
- **Speed 0 in a 5 m/s crosswind:** ground speed settles under 1 m/s; heading held by pedal; bank
  carries the drift hold; "speed 0" reaches `in_band_speed`.
- **Ground effect and transitional lift:** with the plant's ground-effect and power-curve terms on,
  altitude stays in band through the stop and in a low hover, with no model in the law.
- **Take at 20 km/h:** bit-exact (with the ball off-centre and a non-zero unexplained yaw at take,
  per the implementer memory on bit-exact tests); a 10° bank at take holds heading, not the bank;
  `speed_goal_mps` is `V_m`.
- **Held bank slowing through 25 km/h:** ends once, heading held on the heading reached, no snap;
  `test_flight_control_lua.py` checks the write-back and `desired.bank_hold_deg == nil`.
- **Low-speed slew:** at `λ = 1` `a_goal_s` equals `a_ref` exactly; below 80 its per-step change never
  exceeds `J·dt`.
- **Harness hygiene:** new fields and getters in the extraction tuples and the parity tests.

### LV-3 card rows (SAU H, K, T off before every take; branch named in the card)

1. **Ordinary flight, damper check** at 150 km/h: heading hold and a 30° turn each way. Ball
   centred as before, no new oscillation in yaw or pedal.
2. **The runaway row:** from 150 km/h, "speed 60", hold 30 s. Nose stays on the flight path (trace
   `aoss` under ~10°), no left yaw, pedal moves right as collective comes in.
3. **Stop:** from 150 km/h at ≥ 100 m AGL, "speed 0". No jerk; pitch changes gentle below 80;
   altitude held; settles over the ground; slow drift accepted.
4. **Hover heading:** "turn heading" +45°, −45°, +90° at speed 0. Calm, ≤ 10 s per 45°, wings stay
   level, nose does not overshoot; note whether the pedal band ever seems to limit it.
5. **Hover in wind** if the mission has any: speed 0 into, across and with the wind.
6. **Low hover** at ~15 m AGL (above the 10 m take threshold, inside ground effect): altitude held.
7. **Away:** "speed 150" from the hover. Smooth through 25–80 km/h.
8. **Voice take at ~20 km/h** (accepted; holds ground speed and heading; a banked take holds
   heading).
9. **Break at 180 km/h** with the damper (compare against the LV-2 card, U16).

### Risks & unknowns (LV-3)

- **The DCS Mi-24P's hover pedal need is unknown.** With the full pedal range (U13, 2026-11-28)
  no software cap stands in the way any more; what remains is the aircraft's own right-pedal margin
  at hover, which the user describes as small (*"not much right rudder left for additional right
  yaw"*, 2026-10-26). A right hover turn, a collective increase, or a gust from the left can then
  run the pedal into its physical stop — visible in the trace as the pedal output at +1.0 with a
  left yaw it cannot stop. Row 3 (hover heading change, both directions) watches for it; the
  near-stop collective-rate guard is the only protection built, and a slower right turn at hover
  is the first remedy if the card shows it.
- **IAS may include the sideways component** (finding 1). If row 2's trace shows IAS ≈ total ground
  speed while sliding, the speed loop decelerates the wrong component during a slide; a
  `cos(sideslip)` correction would then need `aoss` confirmed in wind. Not built; the damper should
  keep sideslip small enough (cos 10° = 0.985) that it does not matter.
- **The damper's forward-flight reference is approximate** in climbing or descending turns
  (`g` not `g + a_u`); the bias is a few percent and the ball integrator absorbs it. If row 1 shows
  a standing ball offset, switch to `g + a_u` (one line).
- **Wind at low speed** (U12): `λ` on ground speed means a strong tailwind puts low airspeed under
  the forward law; the damper covers the yaw side. A strong headwind means pedal-turning at
  60–80 km/h airspeed, uncoordinated but gentle.
- **The toy plant's weathervane and ball model is a guess.** It is good enough to reproduce the
  flown failure (the stage-1 gate) and no more; every number is a first cut, as throughout.
- **LV-2 unflown** (U16): flying LV-2 on the LV-3 build mixes the two changes.

### Second-order effect

The `λ = 0` regime with a pedal yaw loop and a ground-velocity hold is the slot BL-16's "Later —
mode 1 hover" plugs into: translate is a non-zero `V_g,f`/`V_g,r` goal, "hold" a position term on
the same `a_f`/`a_r`. The all-speed yaw damper also meets the SAU stage, whose heading channel damps
yaw too: the SAU plan must decide which of the two owns yaw damping when H is on.

### Decisions Requiring User Input (LV-3)

- **U12: What `λ` is computed from.** — recommend: horizontal **ground speed** (vector length), as
  the plan and your hover definition have it, one blend for every channel; why: the runaway was
  flown in no wind (sideslip matched the ground track to 0.5°), so the source did not decide it,
  and ground speed is what makes "speed 0" stop over the ground. The alternative is two blends —
  airspeed for the pedal/bank split, ground speed for the speed and drift references — better in
  strong wind, one more thing to tune; keep it for if a windy card shows trouble.
- **U13: Where the absolute pedal limits apply.** Today +0.5 right bounds only the integrator; the
  ball and turn overlays add on top (the runaway's command reached +1.0 with the integrator at
  +0.5). Your confirmed reading assumed the limit bounds the total. — recommend: leave the
  absolute limits where they are for LV-3 and apply the new ±0.3 hover band to the total; why:
  capping the total at +0.5 changes forward flight and break behaviour that LV-1/LV-2 were flown
  or built with, and would have capped the runaway's recovery at half. Find out on row 3 whether
  hover needs more than +0.5, then decide what the +0.5 should mean.
- **U14: The "slowing down is less collective" nudge below 80 km/h.** Your 2026-11-20 rule
  (*"Slowing down is always pitch back and also less collective"*) is built as a feed-forward that
  lowers collective while decelerating. Below roughly the minimum-power speed, slowing further
  needs **more** power (your own 2026-11-27 words: *"In transitional lift and slower the need for
  collective… increases"*), so the nudge then works against the altitude hold. — recommend: fade
  the nudge with `λ` (full at ≥ 80 km/h, gone at ≤ 25); why: altitude must hold through the stop,
  and the integrator would otherwise spend the stop undoing the nudge.
- **U15: A held bank as the aircraft slows, and a banked take at hover.** — recommend: the held
  bank continues through 80–25 km/h, flattening with `λ` (speed commands still do not end it, Q3),
  and ends at 25 km/h with heading held on the heading reached; a take at 25 km/h or slower holds
  heading even with ≥ 5° of bank; why: in a hover a bank is a sideways slide, not a turn (*"Bank in
  hover is not the way to change heading"*), and without an end the pedal would chase the bank's
  implied rate (160 °/s at 2 m/s).
- **U16: Fly the LV-2 card before LV-3 is built, or on the LV-3 build?** — recommend: before; why:
  the yaw damper also acts in breaks, so a break flown on LV-3 tests two changes at once. If you
  would rather fly once, the LV-3 build ships `k_yaw_damp = 0` as a one-line profile edit for the
  LV-2 rows.
- **U17: The low-slow-RPM "accelerate" class (plan G).** Never built; its card row depended on the
  RPM dummy that is now live RPM, and your LV-3 answers do not mention it. — recommend: take it out
  of LV-3 and record it as an open BL-16 item; why: today's rotor-RPM warning already eases
  collective, a deliberate forward acceleration out of a low hover needs its own look at obstacles
  and height, and nothing on the LV-3 card can exercise it safely.

**Answered 2026-11-28 (user, verbatim):**

> U12 - ground speed (also sideways component)
> U13 - why is there a limit? We should allow full range.
> U14 - yes
> U15 - yes with notes about when bank is required
> U16 - start LV-3 anyway
> U17 - make it it's own item inside BL-16
>
> OK to build LV-3

- **U12:** `λ` from horizontal ground speed, the full vector length including the sideways
  component (as recommended).
- **U13: full pedal range.** The +0.5 right limit was a software cap the main loop and architect
  derived from the user's 2026-10-26 remark that at slow speed *"there's not much right rudder left
  for additional right yaw"* — a description of the aircraft's own margin, never a request to cap
  the command. It removed half the travel the aircraft has. So `pedal_limit_positive = 1.0` and
  `pedal_limit_negative = −1.0` (full axis), applied to the pedal output; the near-right-stop
  collective-rate guard (`pedal_near_limit_margin`, `collective_rate_cap_near_pedal_limit`) stays,
  now measured against the real stop. The ±0.3 hover band (E, corrected 2026-11-28) still applies
  during a commanded heading change only. Where the plan above says "existing absolute limits stay
  where they are" or "+0.5", read full range.
- **U14:** yes — the deceleration collective nudge fades with `λ`.
- **U15:** yes — and per the 2026-11-28 correction to C, the held bank that ends at 25 km/h is the
  bank used **to turn**. Bank needed to counter crosswind drift (the drift hold, B) or, later, for
  sideways translate is not ended or limited by this; a take at 25 km/h or slower holds heading
  with pedal, and the drift hold keeps whatever bank the wind needs.
- **U16:** build LV-3 now, without waiting for the LV-2 card. The card's break rows can fly with
  `k_yaw_damp = 0` as a comparison if needed.
- **U17:** the low-slow-RPM "accelerate" class leaves LV-3 and becomes its own open item inside
  `[[BL-16]]` (the entry's "Open, within BL-16" list).

## M3 amendment (2026-11-28)

Architect pass. Branch `fix/bl16-flight-epoch-bound` (pushed as `feature/bl16-lift-vector-law`),
tip `5154e45c`. LV-3 is built, not flown. **The specification is the user's own words**:
`explore-notes.md` "M3 terrain floor explore (2026-11-28)" to the end, including the answers to
`alignment.md`'s M3 Q1–Q6, and the main loop's later direction (user, verbatim, 2026-11-28): *"Even
if I fly at 200 km/h, it takes a couple of seconds to travel 200m. Elevation polling can be 1 Hz or
even 0.5 Hz."* Inputs read in full: those notes; `alignment.md` "M3 terrain floor — goal check"
(E1–E10, Findings 1–4); `aircraft-layer/research/2026-11-28-bl16-m3-terrain-ahead-and-visibility.md`,
`2026-10-05-elevation-cost-probe-results.md`, `2026-09-29-bridge-call-cost-at-scale.md`,
`2026-09-29-bridge-terrain-probe-results.md`; this plan's A–K and the LV-1..LV-3 amendments; the old
`plans/flight-control/plan.md` Stage 3 (~L1895) and M3 (~L3045), history only. Code read at the tip:
`flight_control.lua` (`fc_limits`/`FC_LIMIT_BOUNDS`, `law_apply_goal`, `law_init_at_take`,
`law_update`'s altitude, speed and shortfall blocks, `read_measured`, the unpark seed),
`flight_profile.lua`, `flight_desired.lua` (`desired`, `reseed_from_measured`, `reseed_from_overlay`,
`apply_set`, `write_internal`), body-layer `belief/flight_control.py` (`FLOOR_AGL_M`,
`MAX_CLIMB_VS_MPS`, `clamp_altitude`, `flight_control_limits`), `belief/crew_console.py`'s
`axes_set_altitude`/`axes_step_altitude`/`axes_hold_altitude`/`axes_level_flight`,
`config/rules/flight.lua`'s altitude rules, `belief/flight_authority.py`'s carried-value check, the
BL-B111 `probe_points` path (`schema/line_of_sight.py`, `collector/command_sender.py`,
`api/server.py`), and the toy-plant drivers in `tests/test_flight_control_law.py`.

**Superseded by this amendment** (originals stay; each carries a pointer): the 40 m floor
everywhere it appears (diagram 4, G's "height gives" bullet, LV-2's card text); LV-2 section D's
separate `break_floor_agl_m` and its U11 answer (*"only breaks"*), now one floor by the user's later
*"one floor is better, use 50 m"*; `max_climb_vs_mps` (5 m/s) both ways; and, in the old
`plans/flight-control/plan.md`, M3's AGL-trend × `FLOOR_LOOKAHEAD_S` look-ahead and the "Climbing for
terrain." callout (E7 there).

### Goal

In mode 1, Petrovich never flies into terrain and the pilot still decides how low they go: one
floor, 50 m above bare ground, lowered only by an AGL height the pilot gave; a grid of terrain points
ahead of the nose lets him climb early enough to clear each point by the time he reaches it, slowing
down first when the climb does not fit; and he says nothing about any of it.

### Value against effort (1a)

Proportionate, now that the route is settled. Terrain heights at a point are **proven and cheap**:
`land.getHeight` through the Hook's scripting bridge is bit-identical to the mission-editor surface
(`2026-09-29-bridge-terrain-probe-results.md` Finding 1), ~1–9 µs a point, with ~0.5 ms fixed bridge
overhead (`2026-10-05-elevation-cost-probe-results.md`, `2026-09-29-bridge-call-cost-at-scale.md`);
16 points at 1 Hz is noise. The Hook → collector → body-layer → lease → Lua path is the shipped
BL-B111 shape. The real work is in the law, and most of it is owed regardless: the old 5 m/s cap goes
(user), and with it the altitude channel needs a power-based limit and a working "speed gives"
absorber, which section J promised and nobody built (finding 3 below).

### What reading the code turned up (step 3a), before designing

1. **No ordinary-flight floor exists in the law.** `limits.floor_agl_m` (40) is read in exactly one
   place, the unpark seed clamp (`flight_control.lua` ~L2892). G's "height gives, bounded by … the
   40 m floor" was never implemented, and a barometric goal has no floor at all. Today the only
   ordinary floor is body-layer's `clamp_altitude` on a *spoken* AGL height. So M3 is a floor in the
   law for the first time, not a 40 → 50 edit.
2. **The AGL hold sags on a slope, today, by `V·slope·6 s`.** The altitude shaper runs in the AGL
   frame, but its rate `w_ref` is compared with world vertical speed (`k_vs_error·(w_ref − w)`), and
   there is no integral on height. Over steadily rising ground the reference stays at the goal with
   `w_ref = 0`, so the steady climb is bought by height error: `k_vs·w = k_alt·Δh`, so
   `Δh = w·k_vs/k_alt = w·6 s`. **At 200 km/h up a 10 % slope (5.6 m/s) he sits ~33 m below the
   commanded AGL height; at 120 km/h on 5 %, ~10 m.** A barometric goal over rising ground has the
   same 6 s factor. This is the existing reactive AGL hold, never flown over a slope (old Flight M-B
   is unflown). It bears on E4 and on U21.
3. **Section J's absorber re-seat was never built, so "speed gives" fights the speed loop.** The
   shortfall chain pitches back (`theta_speed_give`), but `v_ref` stays at the commanded speed, so
   as speed falls `k_speed_error·(v_ref − V)` pushes the nose back down through `Δθ_ff` and the trim.
   With a 5 m/s cap this rarely mattered: the cap kept most climbs inside the collective's reach.
   With the cap gone (settled), a sustained shortfall is the normal case for a big climb, and
   "speed gives first, commanded speed resumes afterwards" needs J for the speed absorber.
4. **With no cap, nothing stops the altitude reference running away.** The shaper's own peak climb
   rate for a step is `err·ω/e` (500 m at `omega_alt` 0.5: ~92 m/s unconstrained; the accel cap
   brings it to ~20 m/s). The aircraft cannot follow, `h_ref` leads by tens of metres, and the
   position term winds up. "The limit is available power" therefore needs the reference held within
   reach of what the aircraft actually does while the lift is capped (C below).
5. **"Explicit" needs no flag** (U18). Every path that writes an AGL altitude goal is one of the cases
   the user named as explicit: `altitude <n>` (radar or no reference), `climb/descend <n>` in an AGL
   reference, `hold altitude`, `level flight`, the take (`reseed_from_measured` sets `alt_m = AGL`;
   `law_init_at_take` uses the stopping height of the current AGL: Q3, "maintain current altitude"),
   and the unpark carry of a mode-2 height (E10). Petrovich never chooses an AGL goal himself. So
   `F_eff = min(50, AGL goal)` for an AGL goal and 50 for a barometric one, derived each law step from
   the altitude goal the law already holds. Explicitness then travels with the goal by construction,
   across speed/heading/turn commands, park/unpark and the take seed (alignment Finding 2), and the
   desired state and its wire need no new field.
6. **`probe_points` cannot carry this as it is.** It answers `land.isVisible` (`"<seq>|<i>:<0|1|>"`),
   not heights; it is a single last-wins setter owned by BL-B111's expected-area checks, so a second
   user would overwrite them; and it is capped at 6 points by a fixed-shape template. M3 adds a
   **sibling op on the same mechanism**, `terrain_points`: same listener, same coalescing, same
   envelope-key pattern, `land.getHeight` only, its own cap and its own answer key.
7. **Relay points, not a floor.** The brief's fallback relayed a floor computed in body-layer. That
   puts the law in two places and makes routing latency a control error: a climb rate computed from a
   2 s old altitude and speed is wrong by however much both changed. Points in world coordinates do
   not go stale geometrically: Lua re-projects them against its *current* position, altitude and
   speed every law step, so age only shortens the reach (by `V·age`, ~110 m at 200 km/h and 2 s) and
   lets the grid lag the nose in a turn. The law then stays in one place whatever the sampler is.
8. **The recon note's lateral vector is the left one.** With heading `ψ` clockwise from north and
   `x` north / `z` east, the nose is `(cos ψ, sin ψ)` and the **right** is `(−sin ψ, cos ψ)`
   (heading 0 → east; heading 90 → south). The note's `(sin ψ, −cos ψ)` points left. Harmless for a
   symmetric ±200 m grid; it matters for the trace and the card's side check.
9. **The toy plants do have vertical dynamics**, contrary to the brief: several drivers integrate
   `w` from collective deflection (`plant_w_gain` 15 m/s² per unit) and `h` from `w`. What they lack:
   **terrain** (`h_m` is ASL over flat ground), **a power ceiling** below collective saturation (15
   m/s² of authority means the collective almost never saturates in a climb), and any **speed → climb
   capability** coupling. Test strategy below.

**Constants checked (widened 4a rule).** Grepped `flight_profile.lua` in full, `fc_limits`/
`FC_LIMIT_BOUNDS`, `api/server.py`'s lease bounds, and `body-layer/config/defaults.toml` for floor,
climb, descent, look-ahead, range, stale/age and ease terms. **Reused:** `FLOOR_AGL_M`/`floor_agl_m`
(value 40 → 50, meaning widened from "spoken-AGL clamp" to "the floor"), `BREAK_MAX_HEIGHT_LOSS_M`
(100), `VRS_IAS_THRESHOLD_KMH`/`VRS_MAX_DESCENT_MPS` (kept), `alt_accel_cap_mps2 × schedule_g` (the
floor's approach rate), `omega_alt`, `k_vs_error`/`k_alt_error`, `k_theta_speed_give`/
`speed_give_capacity`/`k_phi_give`, `on_ground_agl_threshold_m` (10 m, still refuses a take at or
below it), `alt_band_*` (end of the ease-down return). **Removed:** `MAX_CLIMB_VS_MPS`/
`max_climb_vs_mps` (tuning, limits, `FC_LIMIT_BOUNDS`, `fc_limits`, `api/server.py` bounds — removed,
not widened, the project's convention), `profile.break_floor_agl_m` (one floor). **No existing
constant governs** the look-ahead geometry, the lead, the look-ahead's minimum speed, terrain-data
age, the reference's lead over measured vertical speed, the speed-give floor or the ease-down rate;
all new, listed under Tuning constants. The nearest age constant, `ATTACK_RUN_RELATIVE_MAX_AGE_S`
(2 s, two crew polls), is a different concept and too tight for a ~1–3 s route.

**Investigator not invoked (step 3), deliberately.** The primary route rests on `land.getHeight`
through the scripting bridge, already proven live (three notes above). Two things remain inferred:
the `x` north / `z` east frame for the composed points (the project's working convention, already
used by every position read) and that `land.getHeight` and `LoGetAltitudeAboveSeaLevel` share one
vertical datum. Both are checked on the first card row by a control point: the grid's point 0 is the
ground **beneath** the aircraft at compose time, and `(ASL − AGL)` from telemetry at that moment must
match its height to within a metre over open ground (a swapped `x`/`z` or a datum offset shows at
once over sloping ground). `LoGetAltitude(x, z)` is not used (note at the end).

### Affected Modules / Files

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — `F_eff`, floor beneath, one break
  floor, look-ahead floor into the altitude shaper, `h_ref` follow while binding, ease-down return,
  power governor (cap removed), speed absorber (J), `asl_valid`, lease `terrain` parse into
  `fc_terrain`, projection into `measured.terrain`, unpark seed clamp removed, status/trace fields.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — new loop constants; `break_floor_agl_m`
  removed.
- `aircraft-layer/dcs-export/petrobrain-line-of-sight-hook.lua` — `terrain_points` op and `"terrain"`
  envelope key (`land.getHeight` only).
- `aircraft-layer/src/schema/line_of_sight.py` (`TerrainAnswers`, `MAX_TERRAIN_POINTS`),
  `collector/line_of_sight_receiver.py`, `collector/command_sender.py` (`send_terrain_points`, lease
  `terrain` passthrough), `api/server.py` (`POST /command/terrain_points`, lease `terrain` validation,
  `max_climb_vs_mps` bound removed); `aircraft-layer/CLAUDE.md`.
- `body-layer/src/belief/terrain_ahead.py` — **new**, pure: grid composition, answer join, relay
  encoding, age drop.
- `body-layer/src/belief/flight_control.py` — `FLOOR_AGL_M` 50, `MAX_CLIMB_VS_MPS` removed,
  `clamp_altitude` without the floor, limits dict; the four `TERRAIN_*` tuning constants (here or in
  `terrain_ahead.py`, the implementer's call; one home).
- `body-layer/src/body.py`, `src/aircraft_client.py` — compose and send per poll, read the
  answers, relay in the lease.
- `body-layer/config/defaults.toml` (regenerated), `body-layer/CLAUDE.md`.
- Tests: `aircraft-layer/tests/test_flight_control_law.py`, `test_flight_control_lua.py`, the API,
  schema, parity and local-order tests; `body-layer/tests/test_flight_control.py`,
  `test_flight_authority.py`, a new `test_terrain_ahead.py`, `test_body_flight_control.py`.
- `body-layer/ROADMAP/BL-16.md` (M3), `body-layer/ROADMAP/BL-B138.md` (range input),
  `docs/acceptance/<date>-bl16-m3-card.md`.
- **Not touched:** `flight_desired.lua`, the `flight` op, `ai_pilot_wheel.lua`, speech, rules.

### Design Overview (diagrams)

**1. Who owns what.** Grey seams unchanged; `NEW` marks what M3 adds. Body-layer owns the floor
number and the grid geometry (the user-facing, configurable numbers, `tuning.py` → `defaults.toml`)
and composes the points; the Hook is a height oracle; Lua owns every decision.

```mermaid
flowchart LR
  subgraph BL["body-layer"]
    TUN["tuning.py<br/>FLOOR_AGL_M 50 (on the wire)<br/>TERRAIN_LOOKAHEAD_M 1000<br/>TERRAIN_STEP_M 200, HALF_WIDTH 200"]
    CMD["altitude commands<br/>clamp_altitude: no floor any more"]
    CMP["belief/terrain_ahead.py NEW<br/>1 + 15 points along the nose<br/>from telemetry x, z, heading<br/>joins answers by seq, drops old ones"]
    LEASE["flight_lease, every poll<br/>limits + terrain points NEW"]
  end
  subgraph COL["collector (aircraft-layer)"]
    API["POST /command/terrain_points NEW<br/>GET /line_of_sight/latest .terrain NEW"]
  end
  subgraph HOOK["LOS Hook, scripting bridge, 1 Hz"]
    GH["terrain_points op NEW<br/>land.getHeight per point<br/>failed point = missing, never 0"]
  end
  subgraph LUA["Export.lua"]
    FT["fc_terrain NEW<br/>latest grid + receipt time<br/>(every mode, outside fc_law)"]
    LAW["law_update, mode 1 only<br/>F_eff from the altitude goal<br/>vertical-speed floor from points ahead<br/>power governor, speed absorber"]
    PROF["flight_profile.lua<br/>lead, min speed, max age,<br/>ease-down, speed-give floor"]
  end
  FOG["BL-B138, later:<br/>range = min(TERRAIN_LOOKAHEAD_M, fog)"] -.-> CMP
  TUN --> CMP
  TUN --> LEASE
  CMP -- "points + seq" --> API --> GH
  GH -- "heights by index" --> API -- "polled" --> CMP
  CMP --> LEASE --> FT --> LAW
  CMD -- "set: alt_m, alt_ref (wire unchanged)" --> LAW
  PROF --> LAW
```

**2. How the floor and the look-ahead reach the vertical goal.** Everything right of the shaper is
new; the shaper, the VRS cap and the collective loop are kept.

```mermaid
flowchart TB
  G["altitude goal, by stamp<br/>AGL n, or barometric"] --> FE["F_eff = min(50, n) for an AGL goal<br/>50 for a barometric goal<br/>derived every step, never stored"]
  G --> TA["target AGL = goal (baro converted, kept)<br/>raised to F_eff over the ground beneath"]
  FE --> TA
  BRK["break active"] --> BF["break floor = max(F_eff, entry - 100 m)"] --> TA
  TA --> SH["altitude shaper (kept): w_shaper"]
  PTS["points ahead: along-nose d > 0, fresh,<br/>ground speed along the nose >= v_min<br/>R_i = T_i + c   (c = F_eff, or the AGL goal: U21)"] --> SEL{"R_i above the<br/>goal's own height?"}
  SEL -- "no: falling ground,<br/>or below the goal" --> IGN["ignored"]
  SEL -- yes --> WI["w_i = (R_i - A) / max(d_i / V_f - lead, tau_min)<br/>clear it on arrival, a little early"]
  WI --> WF["w_floor = max over i"]
  SH --> MX["w_ref = max(w_shaper, w_floor)<br/>approached at the accel cap (no step)<br/>while the floor binds: h_ref follows measured AGL"]
  WF --> MX
  MX --> EZ["ease-down cap on the return (U20)<br/>VRS cap below 50 km/h (kept)"]
  EZ --> GOV["power governor (replaces the 5 m/s cap)<br/>w_ref within a lead of measured w<br/>while the lift is capped"]
  GOV --> AU["a_u,d, then collective (kept)"]
```

**3. The effective floor across commands, take, unpark and hand-back.** Nothing is stored, so
nothing can be carried wrong or forgotten: at every arrow the floor is whatever the altitude goal
now implies.

```mermaid
stateDiagram-v2
  direction LR
  Off: Off (player flies), no floor
  M1: Mode 1, F_eff = min(50, AGL goal), or 50 for baro
  M2: Mode 2 (ED AI flies), floor and look-ahead inactive, desired altitude kept
  Off --> M1: voice take, goal = current AGL
  M2 --> M1: unpark, goal = carried height, no clamp
  M1 --> M1: altitude n / climb / descend / hold, F_eff follows the new goal
  M1 --> M1: speed / heading / turn / break, goal untouched, F_eff unchanged
  M1 --> M2: park
  M1 --> Off: hand-back, release, envelope
  M2 --> Off: hand-back
```

**4. When the climb does not fit, speed gives first.** The commanded speed itself is never changed,
so the readback and the desired state stay true; only the reference the law chases yields.

```mermaid
flowchart TB
  D["vertical demand<br/>(goal, floor, look-ahead)"] --> C{"collective can deliver it?<br/>no shortfall: not at its stop,<br/>rotor RPM above the warning,<br/>stall and pedal guards quiet"}
  C -- yes --> OK["climb as demanded,<br/>commanded speed held"]
  C -- no --> S1["1. speed gives<br/>pitch back (kept) AND the speed reference<br/>yields to measured speed, NEW (section J)<br/>never below the speed-give floor (U19)"]
  S1 --> S2["2. turn gives: shallower bank (kept)"]
  S2 --> S3["3. height gives: he climbs slower<br/>(governor keeps the reference in reach)"]
  S1 -. "shortfall ends" .-> R["speed reference returns to the<br/>commanded speed through its S-curve"]
  BRK["break, or terrain floor binding:<br/>height is not available to give"] -.-> S1
```

**5. The terrain route and its latency.** One poll is 1 s; the Hook ticks at 1 Hz. A grid is
typically 1–3 s old when the law first uses it, which the user accepted (*"Elevation polling can be
1 Hz or even 0.5 Hz"*). The points are world coordinates, so age shortens the reach and lags a turn;
it does not bend the geometry.

```mermaid
sequenceDiagram
  participant B as body-layer (1 s poll)
  participant C as collector
  participant H as LOS Hook (1 Hz)
  participant L as Export.lua law
  B->>C: POST /command/terrain_points (seq, 16 points x,z)
  C->>H: UDP op terrain_points (coalesced, last wins)
  H->>H: land.getHeight x16 (~0.1 ms)
  H->>C: envelope key "terrain" (seq, then height by index)
  B->>C: GET /line_of_sight/latest (next poll)
  B->>L: flight_lease (limits, terrain: seq + x,z,h list)
  L->>L: new seq stamped at receipt (model time), projected against the current position every law step
```

### A. One floor, no spoken-height clamp

- **`FLOOR_AGL_M` = 50.0** (`tuning.py`, status `user`, the user's *"one floor is better, use
  50 m"*), still sent as `limits.floor_agl_m`; `fc_limits.floor_agl_m` startup default 50.0.
  Docstring rewritten: the floor of normal flight, above bare ground.
- **`profile.break_floor_agl_m` is removed.** The break floor becomes
  `max(F_eff, break_entry_h_m − break_max_height_loss_m)` (same formula, one floor), and LV-2
  section C's height margin reads it unchanged.
- **`F_eff`**, derived in `law_update` every step: `alt_goal_ref == "agl"` → `min(limits.floor_agl_m,
  alt_goal_m)`; `"baro"` → `limits.floor_agl_m`. Never stored.
- **The floor beneath**: after the baro conversion, `alt_goal_agl = max(alt_goal_agl, F_eff)`. A
  no-op for an AGL goal (its floor is itself, or 50 below it); for a barometric goal whose AGL
  equivalent falls below 50 m, the target is 50 m over the ground beneath (*"the 40 m floor is
  especially for barometric mode, we don't want to fly to terrain"*). Uses `measured.h_m` as today
  (radar when valid, else `LoGetAltitudeAboveGroundLevel`: *"for radar alt, use the telemetry AGL"*).
- **`clamp_altitude`**: the AGL floor clamp goes; an AGL goal is clamped only to `≥ 0` (a negative
  height is not an altitude). `"altitude 20"` reads back *"20 meters."* and is flown at 20 m
  (*"Allow player to command any altitude and then accept it"*). `flight_authority.py`'s carried-
  value check follows `clamp_altitude` and needs no edit.
- **The unpark seed clamp goes** (`flight_control.lua` ~L2892): a mode-2 height is carried as given
  (E10, no jump at the unpark). Its ceiling-only speed clamp is untouched.

### B. The look-ahead: clear each point by the time he reaches it (Q1 → A)

**Points (body-layer, `belief/terrain_ahead.py`, pure).** From the telemetry position `(x, z)` and
true heading `ψ`: point 0 directly beneath (the control point, not used by the law's floor), then
rows at `TERRAIN_STEP_M, 2·step, …, TERRAIN_LOOKAHEAD_M` along `(cos ψ, sin ψ)`, each with columns
at `0, ±step, …, ±TERRAIN_HALF_WIDTH_M` along the right vector `(−sin ψ, cos ψ)`: 1 + 5 × 3 = 16
points at the user's numbers (*"a rectangular shaped grid: 1 km ahead of aircraft, 200 m to both
sides"*). Boresight, not track (*"for simplicity use boresight as ahead"*); same at any light level
(Q6). A geometry that would exceed `MAX_TERRAIN_POINTS` (32, protocol constant) coarsens its rows,
never silently drops the far ones. A new `seq` per compose; composed every poll the lease is sent
(warm at a take, the estimator's own "every mode" posture; the law reads it in mode 1 only).

**Range is one input** (`TERRAIN_LOOKAHEAD_M`, body-side): `[[BL-B138]]` later clips it to
`min(TERRAIN_LOOKAHEAD_M, fog visibility)` in the composer, with no Lua change (Q5 → deferred; until
then he looks the full configured range in fog, the user's accepted gap, alignment Finding 4/E6).

**What the law does with them** (`law_update`, mode 1, a new pure helper beside it). Each law step,
from fresh points (received within `terrain_max_age_s`): along-nose distance `d_i` from the
**current** position, terrain height `T_i`, clearance height `R_i = T_i + c` with `c = F_eff` (or
the AGL goal, U21), current altitude `A = measured.asl_m`, ground speed along the nose `V_f =
measured.v_g_f`:

> **Superseded 2026-11-29** ("U21 revised, sane-values bound, controllability-first" below): this
> one formula split into two — ground avoidance (`c = F_eff` only, uncapped-but-sane) and the AGL-
> goal terrain-following U21 named (`c = AGL goal`, now routine/capped). The description below is
> the pre-revision design; read it with that split in mind.

- Only points with `d_i > 0`, and only when `V_f ≥ terrain_min_speed_mps`: at hover and in a pedal
  turn nothing ahead is urgent, so nothing lifts him and the height does not pump as the nose sweeps
  (E8). Backward flight is not covered (the grid is ahead only; Risks).
- Only points whose `R_i` stands above **the goal's own height** (`goal_asl = A − h + alt_goal_agl`):
  falling ground, or a point already below where the shaper is taking him, says nothing. This keeps a
  commanded descent over flat ground free, and keeps the look-ahead from inventing a target.
- `w_i = (R_i − A) / max(d_i / V_f − terrain_lead_s, terrain_tau_min_s)`: the vertical speed that
  reaches `R_i` on arrival, with the arrival brought forward by the lead so the climb is established
  before it is needed (*"climb early"*). `w_floor = max_i w_i`.
- On a steady slope `s` at speed `V` this settles at `w = V·s`, the user's own *"climb needed ≈ speed
  × slope"*, riding `V·s·lead` above the clearance height (11 m at 200 km/h, 10 %, lead 2 s: every
  row agrees, so there is no hunting between rows).
- **Positive `w_floor`** climbs him early; **negative `w_floor`** bounds a descent toward a ridge
  that stands above the goal, so he arrives at its clearance height rather than diving and climbing
  again.
- A hill he is not moving toward contributes nothing (`d_i ≤ 0`, or `V_f` below the minimum); a hover
  behind a ridge stays behind it (Q1).

### C. The vertical channel: floor, ease-down, power governor

- **Floor into the shaper.** `w_ref = max(w_shaper, w_floor)`, approached at `alt_accel_cap ×
  schedule_g` so a new grid or a passing point never steps the reference; the lead covers the ramp.

  > **Superseded in part, 2026-11-28** ("Floor protection — needed means needed" below): the
  > comfort-capped ramp above stays the *trigger test* (it decides whether `terrain_binding` fires
  > at all), but once it fires, the acceleration actually commanded is uncapped — "needed means
  > needed" applies to terrain exactly as to the established-sink floor. This was the amendment's
  > own finding: this ramp passed a protective demand through the routine `alt_accel_cap`
  > unconditionally, which the new direction does not allow.

  **While the floor binds, `h_ref` follows `measured.h_m`**: without that, an AGL-frame reference
  integrating a world climb rate would run ahead of the measured AGL on every upslope (finding 2's
  frame mismatch, the other way round) and add a climb nobody asked for. When it releases, the shaper
  continues from the measured state: no step.
- **Ease down past the crest (Q4).** The return after a terrain-driven climb is the ordinary shaper
  from the current climb, which turns it into a descent through its S-curve, never a push-over,
  bounded below by any ridge still ahead (B). How gently is U20: measured on the shaper with today's
  profile, a 100 m return at cruise peaks at ~10.6 m/s down (50 m: ~6.6 m/s; 200 m: ~16 m/s);
  U20 adds `terrain_ease_down_mps` on the return only. The return state `terrain_return` is set the
  step the floor stops binding, and cleared when altitude is back in band, on a new altitude goal
  (an ordinary command flies ordinarily), or by any `fc_law = nil`.
- **No numeric vertical-speed cap** at normal speed, either way (*"no number limit, limit comes from
  available power"*; *"At faster speeds there is no descent rate limit"*): the `max_climb_vs_mps`
  clamp goes. **Decision 31's VRS guard stays** (below 50 km/h, ≥ −4 m/s).

  > **REVISED for routine flight, 2026-11-30** ("Sortie 12 design batch", section 1, below). User,
  > after sortie 12: *"In normal flight descend rate should be capped to something sensible that can
  > be easily recovered from. Definately not more than 10 m/s."* Routine flight now has a rate band
  > (sink target 8 m/s, hard ceiling 10 m/s, climb target 8 m/s). Protective demands keep their own
  > caps, and "the limit is available power" still holds for a protective climb.
- **Power governor** (finding 4). While the lift length is capped (`shortfall > 0`, or collective at
  +1), `w_ref ≤ w + w_ref_lead_max_mps`; while collective is at −1, `w_ref ≥ w − w_ref_lead_max_mps`.
  The reference then tracks what the aircraft can actually do, which is the user's limit made
  literal, and the margin keeps the collective asking, so the shortfall persists and speed gives.
  It replaces the cap in the same line of `law_update`.

### D. Speed gives first, then resumes (settled 5; section J built for speed)

- **Trigger:** the existing shortfall (collective at its stop, the rotor-RPM warning ease, the
  blade-stall and pedal-limit guards, the engine-RPM schedule). No power model: feedback only, as
  throughout.
- **Action**, in the same block as `theta_speed_give` (which is kept): while `shortfall > 0`, the
  speed reference **yields**: `v_ref = min(v_ref, max(V_m, v_floor))`, `dv_ref = min(dv_ref, 0)`, so
  the speed error no longer pushes the nose down against the pitch-back. `v_floor` is
  `speed_give_floor_kmh` (U19). `speed_goal_mps` and `desired.ias_kmh` are never touched: what he
  read back is still the goal.
- **Resume:** once the shortfall ends, the speed shaper brings `v_ref` back to `speed_goal_mps`
  through its S-curve and braking ceiling (unchanged): *"commanded speed resumes afterwards."*
- **Which climbs it applies to** is U22, and it maps onto one number: the governor's lead (C).
  While the terrain floor binds, the lead is `w_ref_lead_max_mps`, so the collective keeps asking,
  the shortfall persists and speed gives. For a commanded climb with no terrain in the way, U22
  "terrain only" sets the lead to 0: the reference sits at what the aircraft achieves, `e_u` falls
  to ~0, the shortfall ends, speed is held and he climbs as fast as the power left allows (height
  gives). U22 "every climb" uses the same lead in both cases (U3's ordinary order). **Answered
  2026-11-28: every climb** (*"if we do not get climb rate at current speed, then change speed"*) —
  the lead is `w_ref_lead_max_mps` for ordinary commanded climbs too; no terrain-only branch. Transient
  shortfalls in turns and breaks are untouched either way: LV-1's `theta_speed_give` stays as built.

  > **U22 REVISED for routine flight, 2026-11-30** ("Sortie 12 design batch", section 2, below).
  > User, after sortie 12: *"in terrain avoidace case, yes. But there was no terrain to avoid here.
  > In normal flight law, both. ... Max is not the point, balance is and reaching derired values."*
  > Speed now yields only while a floor or terrain protection binds, or in a break. In routine
  > flight climb and acceleration share the power. The mapping "one number, the governor's lead"
  > above was also wrong about the mechanism: what trades the speed is the `v_ref` yield and
  > `theta_speed_give`, not the lead (finding 1 there).
- **Break and terrain together:** while `w_floor` binds, LV-2's `height_available_frac` is 0 (the
  height a break would give is wanted for the ground ahead), so a break near rising ground gives
  speed, then turn rate, instead of height.
- **Steeper than he can climb:** with speed at its floor and power at its limit, the floor is not
  guaranteed. The look-ahead's early start makes this rare (at 100 km/h, 1 km is 36 s), and the pilot
  sees the terrain too (*"the player can see the terrain just as well"*). Risks.

### E. The data path (primary: Hook `land.getHeight`)

- **Hook** (`petrobrain-line-of-sight-hook.lua`): a `terrain_points` op on the 7797 listener,
  `{"op": "terrain_points", "seq", "points": [[x, z], ...]}`, at most `MAX_TERRAIN_POINTS`, coalesced
  to one setter call per frame (last wins), evaluated in the same scripting chunk after the probes:
  `land.getHeight({x = px, y = pz})` per point, `pcall`-wrapped; a failed or non-finite height
  answers **empty (missing)**, never 0, because 0 reads as low ground and would suppress a climb.
  Answer key `"terrain": "<seq>|<i>:<h>;..."` in the envelope, beside `"probes"`. The bridged chunk is
  a string literal, so its `luac5.1 -p` and `GETGLOBAL` checks run on the extracted literal
  (`aircraft-layer/CLAUDE.md`).
- **Collector/API:** `POST /command/terrain_points` (shape, count ≤ `MAX_TERRAIN_POINTS`, every
  coordinate `math.isfinite` and inside ±10⁷ m, else 400) → `command_sender.send_terrain_points`;
  `schema/line_of_sight.py` gains `TerrainAnswers.from_wire` (each height `math.isfinite`, else that
  index is `None`; a malformed key drops `terrain` alone, never the snapshot, the `probes` posture).
- **Body-layer:** composes (B), sends, reads the next snapshot's answers, joins by `seq` to the
  points it sent, and relays the newest answered grid in the lease as
  `"terrain": "<seq>|x,z,h;x,z,h;..."` (missing heights omitted). A grid older than
  `TERRAIN_RELAY_MAX_AGE_S` by the collector's own receive time is not relayed (empty field). The
  beneath control point is logged against `(ASL − AGL)` at compose time (the card's first row).
- **Lease** (`POST /command/flight_lease`): the `terrain` field is validated on its own (length,
  pattern, finite numbers); a bad `terrain` drops terrain only, **never the lease or its limits**,
  whose whole-message rejection is a safety property of its own.
- **Lua:** a new `seq` is parsed into module-level `fc_terrain` (points + receipt `LoGetModelTime`),
  outside `fc_law`, reset at `on_stop`/`reset(epoch)`; each height re-checked `h == h` and
  `|h| < 1e5`. `read_measured` gains `asl_valid`: the look-ahead is used only when ASL was actually
  read (today a failed ASL read falls back to the AGL value, the wrong datum for `A`).
  `run_active_frame` projects the fresh points into `measured.terrain = {{d, T}, ...}` (nil when
  stale, absent, or `asl_valid` is false), so `law_update` stays pure and the toy plant can feed it
  directly. With no fresh grid the law keeps only the floor beneath: today's reactive behaviour,
  silent (no callouts), visible in the status line and trace.
- **Kill switch** `profile.terrain_lookahead_enabled` (true): one profile edit flies the floor
  without the look-ahead if the data path misbehaves on the card.
- **Why body-layer composes, not the Hook or the collector** (local, reversible, decided here):
  BL-B111's shape is exactly "body-layer composes, Hook answers", the geometry is then typed Python
  with the user's numbers in `defaults.toml` where BL-B138 can clip them, and the Hook stays a height
  oracle. The collector could close the loop on the Windows box with less latency, but this layer
  holds no interpretation logic (`aircraft-layer/CLAUDE.md`); that is the next step only if a card
  shows latency mattering.

### F. Not changed

Mode 2 entirely (E10: the AI wheel's altitude is never clamped, the floor and look-ahead run in the
mode-1 law only). The `desired` table and the `flight` op (no new field, finding 5). The AGL source.
No speech at all: no callout is added and none existed to remove (E9, *"drop all call-outs"*). The
LV-3 hover regime, goal slew and yaw channel.

### Tuning constants

| constant | where | first cut | status |
|---|---|---|---|
| `FLOOR_AGL_M` (value change, was 40) | `tuning.py`, wire `floor_agl_m` | 50.0 m, lo 0, hi 500 | user |
| `TERRAIN_LOOKAHEAD_M` | `tuning.py` (composer) | 1000 m, lo 0, hi 3000 | user (*"1 km (configurable)"*) |
| `TERRAIN_STEP_M` | `tuning.py` | 200 m, lo 50, hi 1000 | user |
| `TERRAIN_HALF_WIDTH_M` | `tuning.py` | 200 m, lo 0, hi 1000 | user |
| `TERRAIN_RELAY_MAX_AGE_S` | `tuning.py` | 5.0 s, lo 1, hi 30 | judgement (~3 polls past the slowest normal route) |
| `terrain_lead_s` | `flight_profile.lua` | 2.0 s | judgement (time to set up a climb at the accel cap) |
| `terrain_tau_min_s` | `flight_profile.lua` | 1.0 s | judgement (bounds `w_i` for a point almost reached) |
| `terrain_min_speed_mps` | `flight_profile.lua` | 3.0 m/s (~11 km/h) | judgement (below it, nothing ahead is urgent: E8) |
| `terrain_max_age_s` | `flight_profile.lua` | 5.0 s | judgement (model time since receipt of the newest seq) |
| `terrain_lookahead_enabled` | `flight_profile.lua` | true | kill switch |
| `w_ref_lead_max_mps` | `flight_profile.lua` | 2.0 m/s | judgement (replaces `max_climb_vs_mps`) |
| `speed_give_floor_kmh` | `flight_profile.lua` | 100 km/h | judgement, U19 |
| `terrain_ease_down_mps` | `flight_profile.lua` | 10.0 m/s | user, U20 (*"put it at most 10. Slow speed limits apply"*; the VRS guard still caps below 50 km/h) |
| `MAX_TERRAIN_POINTS` | protocol constant, schema + Hook, parity test | 32 | not behaviour |

**Removed:** `MAX_CLIMB_VS_MPS`/`max_climb_vs_mps`, `profile.break_floor_agl_m`. The split follows
the existing one: the numbers the user set and may configure (floor, range, step, width) live in
`tuning.py` and render in `defaults.toml`; loop values live in the profile.

**Non-finite paths (standing rule).** Terrain heights: `math.isfinite` in `TerrainAnswers.from_wire`
and again in Lua; a non-finite height is a **missing point**, never 0. Composed coordinates: checked
before sending (a non-finite telemetry position composes no grid that poll); re-checked by the API.
The lease `terrain` string: API and Lua, failing to "no terrain". `asl_m`: `asl_valid` gates the
look-ahead. New `tuning.py` values: `lo`/`hi` bounds as usual; `floor_agl_m` keeps its
`FC_LIMIT_BOUNDS` entry. Every path lands on "no look-ahead, floor beneath only", never on a
plausible-looking default.

### Co-moving fields

Trigger (6a) checked: the altitude goal is written externally (`set`, the unpark carry) and
internally (the take seed), and M3 adds law state that must move with it. The floor itself is
**derived, never stored**, which is the point of finding 5. Construction sites grepped at `5154e45c`
as for LV-3: `law_init_at_take` (only creation), `law_apply_goal`/`law_update` copy with `pairs`,
`fc_law = nil` at `request_release`, `check_envelope` failure, the two park/arm sites, `on_stop`,
`reset`. `fc_terrain` lives outside `fc_law`, like the estimator.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `F_eff` | derived each step | any | `min(floor, AGL goal)` or `floor` for baro; nothing to carry |
| `alt_goal_m`, `alt_goal_ref` | internal (take) | voice take | stopping height of current AGL, `"agl"`; `F_eff` = min(50, it) |
| same | external (desired seed) | unpark | carried value as given, **no clamp**; `F_eff` follows it |
| same | external (`set`) | altitude command | new goal; `F_eff` follows; `terrain_return = false` |
| same | — | speed/heading/turn/break `set` | untouched (no `alt_m` in the message), so `F_eff` unchanged |
| `terrain_return` (NEW) | internal | take (any) | `false` |
| same | internal | floor stops binding | `true` |
| same | internal | altitude in band, new altitude goal, `fc_law = nil` | `false` |
| `h_ref`, `w_ref` | internal | floor binds | `h_ref = measured.h_m`, `w_ref` rising toward `w_floor` at the accel cap |
| same | internal | floor releases | shaper continues from them: no step |
| `v_ref`, `dv_ref` | internal | shortfall begins/continues | `v_ref ≤ max(V_m, v_floor)`, `dv_ref ≤ 0`; `speed_goal_mps` untouched |
| same | internal | shortfall ends | free; shaper returns `v_ref` to `speed_goal_mps` |
| `break_entry_h_m` floor | derived | break active | `max(F_eff, entry − 100)` |
| `fc_terrain` (NEW, module) | external (lease) | new `seq` | parsed, receipt time stamped; bad field leaves the previous grid to age out |
| same | internal | `on_stop`, `reset(epoch)` | empty |
| every law field above | internal | release, envelope, park, stop, reset | `fc_law = nil`; next take rebuilds all |

### Implementation plan (one batch)

1. **One floor and the vertical channel, no terrain yet.** A (floor 50, `F_eff`, floor beneath, one
   break floor, `clamp_altitude`, unpark seed), C's cap removal and power governor, D's speed
   absorber (U19, U22 as answered). Toy plant first: a driver with a **capped climb authority** (a
   power ceiling below collective saturation) that reproduces the problem — with `v_ref` not
   yielding, a 300 m climb at 200 km/h shows the speed loop fighting the pitch-back — before the fix.
   body-layer and aircraft-layer checks.
2. **Terrain data path, in shadow.** E end to end (Hook op, schema, collector, API, composer, relay,
   lease field, `fc_terrain`, projection), with `w_floor` computed and put in the status line and
   trace but **not applied**.
3. **The look-ahead applied.** B and C (floor into the shaper, `h_ref` follows while binding, ease-
   down return, U20/U21), the break interaction, the hover gate.
4. **Trace, status, docs, card.** Status: `fc_floor_eff_m`, `fc_terrain_n`, `fc_terrain_age_s`,
   `fc_terrain_w_floor`, `fc_terrain_binding`, `fc_speed_giving`. Trace: the same plus `v_ref`,
   `h_ref`, `w_ref`, `terrain_return`. `aircraft-layer/CLAUDE.md` (LOS Hook op, lease field),
   `body-layer/CLAUDE.md` (flight_control entry), `[[BL-16]]` (M3 status), `[[BL-B138]]` (one line:
   `TERRAIN_LOOKAHEAD_M` is the single input its fog clip changes), `defaults.toml` regenerated.

Built back to back, so **one performance pass and one security pass after stage 4**. The security
surface is a new inbound Hook op and a new lease field, both bounded and failing to "no terrain".
Lua budget: `flight_control.lua` is at 122 top-level locals of 200; M3 adds `fc_terrain` and one
parse helper. `law_update` gains at most two upvalues (the helper and nothing else).

### Tests

**Lua, real-Lua toy plant** (`test_flight_control_law.py`, `test_flight_control_lua.py`):

- `F_eff`: AGL 20 → 20; AGL 300 → 50; baro → 50; a baro goal whose AGL equivalent is 20 is flown at
  50 m over the ground beneath; a break at 70 m AGL never goes below 50, after "altitude 40" never
  below 40.
- The look-ahead helper alone: hover (`V_f` < min) → no demand; a steady 10 % slope at 200 km/h →
  `w_floor ≈ V·s`, every row within 0.2 m/s of the others; points behind dropped; a ridge 200 m to
  the side counts; a non-finite height is dropped (and a 0 m height is **not** a substitute); a stale
  grid gives no demand; points whose clearance is below the goal give no demand; a ridge above the
  goal during a descent bounds the descent rate.
- **A new terrain driver**: ground height `g(x, z)` under a moving aircraft (ramp, ridge, crest then
  second ridge), `h_m = ASL − g`, the capped climb authority from stage 1, and the grid delivered
  **2 s late** at 1 Hz. Asserts: baro hold toward a rise never below 50 m and back to the goal after
  (E1); low cruise into a ridge clears it, speed falls and comes back, `speed_goal_mps` unchanged
  (E2); over the crest no push-over and the descent within U20's cap (E3/Q4); a long 10 % upslope
  with "altitude 60" stays within the U21 answer's band, not 150 m (E4); "altitude 30" clears a rise
  at 30 (E5); hover 300 m behind a ridge with ±90° pedal turns: height within band, no climb (E8);
  the reference never leads measured AGL by more than its band while the floor binds (finding 2's
  frame trap).
- Take and unpark: bit-exact first frame unchanged; unpark with a mode-2 25 m radar height seeds 25
  (no clamp); a take at 25 m AGL holds ~25.
- No cap: `max_climb_vs_mps` absent from `fc_limits`/`FC_LIMIT_BOUNDS`; a 300 m climb with authority
  to spare is not held to 5 m/s; with authority capped, `w_ref − w ≤ w_ref_lead_max_mps`; the VRS
  test stays green.
- U22 "every climb" (answered 2026-11-28): an **ordinary commanded climb with no terrain data**
  ("climb 300" at 220 km/h) driven through capped climb authority makes `v_ref` yield toward
  `speed_give_floor_kmh`, never below it, and return to the commanded speed once the shortfall
  ends — so a regression to "terrain only" fails a test.
- Regression: with no terrain data and the floor not binding, every pre-M3 scenario whose climbs
  never reached 5 m/s is bit-identical (the cap and the floor were not involved).
- Harness hygiene: new fields, `fc_terrain`, getters in the extraction tuples and parity tests;
  `MAX_TERRAIN_POINTS` parity Lua ↔ Python.

**Python:** composer geometry (heading 0 → rows north, columns east/west; heading 90 → rows east,
right column south), coarsening past the cap, seq join, relay encoding and age drop, non-finite
telemetry; `clamp_altitude(20, "agl") == 20`, `clamp_altitude(-5, "agl") == 0`; limits dict (no
`max_climb_vs_mps`, floor 50); API validation of `terrain_points` and of the lease `terrain` field
(a bad one leaves `limits` applied); `TerrainAnswers` parse (empty, missing indices, non-finite,
malformed).

**What the plant cannot show**, so the card must: the DCS frame and datum (`x`/`z`, `land.getHeight`
vs `LoGetAltitudeAboveSeaLevel`); whether slowing down actually buys climb in the DCS Mi-24P (the
plant has no speed-dependent climb capability); real rotor-RPM and engine behaviour at the power
limit; radar AGL over forest against bare ground; the real route's latency and jitter; transitional
lift at low speed.

### Card rows (mode 1, SAU handled at take by M4 once built, else H, K, T off; branch named in the card; the LOS Hook must be deployed)

1. **Data check, first:** status shows `fc_terrain_n` ≈ 15 and age ≤ 3 s in flight; the logged
   beneath control point matches `(ASL − AGL)` within ~1 m over open ground; along a valley wall the
   high column is on the correct side in the trace.
2. **"Altitude 20"** over flat ground: reads back *"20 meters."*, flown at 20 m.
3. **Barometric hold toward rising ground (E1):** a baro goal that brings the ground within 50 m:
   climbs early, never below 50 m, back to the baro goal afterwards; silent.
4. **Low cruise into a ridge at 200 km/h, 50 m (E2):** climbs early; on a steep one, nose back and
   speed falls (to no less than U19's floor), commanded speed back after the crest.
5. **Past the crest (E3/Q4):** eases down; note how gentle it feels against U20.
6. **Long upslope with "altitude 60" (E4):** stays near 60 (U21), not far above; note the sag if U21
   was answered no.
7. **"Altitude 30" toward a rise (E5)**, then "speed 150" and a heading change: still clears at 30;
   park and unpark: still 30, no jump (E10).
8. **"Hold altitude" at 25 m** (*"Holding 25 meters"*, flown at 25, Q2); **a take at 25 m** with no
   height: holds ~25 (Q3).
9. **Hover 300 m behind a ridge (E8):** pedal turns ±90°: no climb, no pumping; then "speed 20"
   toward it: a gentle climb only as he closes.
10. **Break at 70 m AGL (E7):** never below 50.
11. **"Climb 300" at 220 km/h:** no 5 m/s cap; if the climb rate is not there at 220, speed falls
    (toward U19's ~100 km/h floor, never below) and returns to 220 afterwards (U22, every climb); no
    overshoot at the top. **"Descend
    200" at cruise:** no rate cap; then **"speed 40", "descend 100":** at most 4 m/s (VRS kept).
12. **Mode 2 near terrain (E10):** nothing from M3 while parked.
13. **Forest:** 50 m AGL over forest edge: note radar AGL against the terrain beneath (Risks).
14. **Pause** during a terrain climb, then unpause: no jump; the grid ages out and refreshes.
15. **Silence throughout (E9).**

### Risks & unknowns

- **Frame and datum are inferred** until card row 1: a swapped `x`/`z` probes the wrong ground, a
  datum offset biases every clearance. The beneath control point is there to catch both before
  anything depends on them.
- **Routing latency** (~1–3 s, user-accepted): the reach shortens by `V·age`, and in a hard turn the
  grid lags the nose (a 15 °/s turn and a 3 s old grid: 45° off; the ±200 m columns cover part of it).
  If row 4 or a turn near terrain shows it biting, the collector-local loop (E) is the next step.
- **The LOS Hook must be running.** Without it there is no look-ahead, silently; the floor beneath
  still holds. Whether the user's deploy script copies `Scripts/Hooks/` is unconfirmed; the card
  must say so either way.
- **Steeper than the aircraft can climb at the speed floor**: not guaranteed (D). U19's choice
  decides how much margin a cliff gets.
- **Removing the 5 m/s cap changes every altitude command**, not only terrain: big climbs go to
  available power, and big climbs also trade speed down to U19's floor when the rate is not there
  (U22, every climb — so "climb 300" at 220 km/h may cost speed); big descents at speed are fast
  (~16 m/s peak for 200 m). Row 11.
- **Radar over trees**: if the radar altimeter reads to the canopy, the floor beneath flies higher
  than 50 m over bare ground (conservative); the look-ahead uses bare ground (`land.getHeight`; trees
  are not scenery objects and no `land.*` call sees them). The user's *"My 40 m floor includes tree
  avoidance"* is why the floor rose to 50; below 50 m the trees are the pilot's.
- **The ±200 m corridor** lifts him for a peak 200 m beside the track, by the user's own choice of
  grid; on a narrow valley floor that may read as an unneeded climb.
- **Backward and sideways flight at speed** are outside the grid (ahead only). At hover speeds the
  gate makes this moot; sideways translate (BL-16 "Later") will need its own look.
- **Fog** (`[[BL-B138]]`): until it lands he anticipates terrain he could not see (E6 deferred by
  the user).
- **The governor's lead and the lead time are first cuts**; too small a governor lead lets the
  shortfall vanish and speed stop giving early, too large lets the reference wind up.
- **The AGL shaper's frame mismatch (finding 2) remains for goals above the floor** unless the
  routine altitude hold also looks ahead, which the 2026-11-29 revision gives it — see "U21
  revised (2026-11-29)" below. (Debug 2026-11-29, `debug-2026-11-29.md`: this line read backwards
  after that revision — U21 is not a yes/no the plan still carries; it names which mechanism now
  does the looking-ahead.) The plan does not re-frame the shaper itself (a larger change to flown
  behaviour than M3 needs).

### Second-order effect

The floor becomes a function of the altitude goal, so **any future feature that sets an AGL goal on
Petrovich's own initiative** (BL-16 "Later" hover move up/down, an attack-run height) silently lowers
the floor with it, and must state its own floor; the vertical-speed floor is the slot those and
BL-B138's range clip plug into. Building J for the speed absorber also changes what LV-2's ordinary
chain does under any sustained shortfall, so the LV-2 card's break rows fly on it. When this plan
merges, step 10 applies to the old `plans/flight-control/plan.md` M3 (REVISED pointer, done here) and
to `[[BL-B138]]` (range input).

### Note: `LoGetAltitude(x, z)` in-process (not planned)

If the user's grep of `Scripts/Export.lua` later confirms it returns bare terrain height at a point,
the sampler can move into Export.lua (fill `fc_terrain` locally at 1 Hz from the same 16 points),
removing the Hook op, the composer and the lease field; the law and every test of it are unchanged,
because `measured.terrain` is the only seam. **Optional probe, testing-aid path only:** a flag file
`aircraft_layer_terrain_probe.flag` makes Export.lua log once a second, `pcall`-wrapped,
`LoGetAltitude(x, z)`, `LoGetAltitude(z, x)` and `ASL − AGL` at the ownship position over sloping
ground; the call that matches `ASL − AGL` settles both existence and argument order. Not needed for
M3.

### Decisions Requiring User Input (M3)

**Answered 2026-11-28 (user, verbatim, after the diagram review):** *"U20, put it at most 10. Slow
speed limits apply. U22 - if we do not get climb rate at current speed, then change speed. Others as
recommended. I'll update the deploy script."*

- **U18: yes** (as recommended) — floor = min(50, AGL goal), 50 for barometric.
- **U19: ~100 km/h** (as recommended) — the speed-give floor. **SUPERSEDED by "M3 revision R1"
  (R1-a):** at most ~50 km/h below the commanded speed, never below 100.
- **U20: ease-down cap 10 m/s** (not the recommended 5), and the slow-speed limits still apply on
  top — Decision 31's VRS guard (below 50 km/h, 4 m/s down) is not loosened by it.
- **U21: yes** (as recommended) — the look-ahead clears the commanded AGL height (`c = AGL goal`);
  barometric goals get the 50 m floor only. **SUPERSEDED by "U21 revised, sane-values bound,
  controllability-first" (2026-11-29):** this one mechanism split into ground avoidance (`c =
  F_eff` only, uncapped-but-sane) and the AGL-goal case named here (kept, now routine/capped).
- **U22: speed gives for every climb, not terrain climbs only** (not the recommended "no"). If the
  climb rate is not available at the current speed, the speed reference yields (down to U19's
  floor) for an ordinary commanded climb too — the governor's lead is not zero for ordinary climbs.
  Diagram 4's order (speed, turn, height) applies to every vertical demand. **REVISED for routine
  flight, 2026-11-30 ("Sortie 12 design batch", section 2):** speed yields only for floor or
  terrain protection and in a break; routine climbs share the power with the speed change.
- **Deploy:** the user updates their deploy script to copy `Scripts/Hooks/` (the LOS Hook). The card
  still names the Hook as required.

- **U18: "Explicitly commanded" = every AGL height goal.** Every AGL goal in the system comes from
  you: "altitude n", climb/descend, hold, level flight, the take (your Q3), the mode-2 height carried
  at unpark (E10). So the floor is simply `min(50, AGL goal)`, or 50 for a barometric goal, with no
  flag to carry or lose. — recommend: yes; why: it is exactly your list, and it travels with the goal
  through every command, park and unpark by construction. The cost: a future feature where
  Petrovich picks a low AGL height himself must state its own floor (Second-order effect).
- **U19: How far speed gives.** — recommend: down to about **100 km/h**, then he simply climbs
  slower; why: your *"slow down a bit"*, and below roughly that speed a helicopter of this class
  climbs worse, not better (more power to hover). The alternative: let a terrain climb that still
  does not fit keep slowing, toward a hover, since with ground ahead clearing it matters more than
  climb rate (a slower helicopter gets more time per metre). First cut either way; row 4 measures it.
- **U20: How gently "ease down" past a crest.** Today's altitude shaper, starting from the climb,
  comes back down from a 100 m terrain climb peaking at about 10 m/s (6–7 m/s from 50 m, 16 m/s from
  200 m). — recommend: cap the return after a terrain climb at **5 m/s**, the rate every LV card
  descended at under the old cap; why: "ease down" was your choice over "straight down"; ordinary
  descents you command keep no limit.
- **U21: Should the look-ahead also protect the height you commanded, not only the floor?** Today
  an AGL hold sags on a slope by speed × slope × 6 s: "altitude 100" up a 10 % slope at 200 km/h is
  flown at about 67 m (finding 2). With the floor-only reading the look-ahead acts only on ground
  rising more than 50 m above the ground beneath him, so on shorter rises the sag stays. —
  recommend: yes, clear the commanded AGL height (one term, `c = AGL goal`); why: "altitude
  100" means 100 over the ground he is crossing, and it removes the sag with the same grid; a
  barometric goal still gets only the 50 m floor. No would keep your words literally (the floor only)
  and leave the sag for the card to show.
- **U22: Does a commanded climb also trade speed, now the 5 m/s cap is gone?** "Altitude 500" at
  220 km/h, nothing in the way. — recommend: **no, terrain climbs only**: a commanded climb keeps the
  commanded speed and climbs as fast as the remaining power allows (height gives); why: you asked for
  a speed and a height and nothing is in the way, while with terrain ahead the clearance comes first.
  The alternative is your U3 order (speed, turn, height) for every climb: faster to the height, at
  the cost of slowing to U19's floor on every big climb.

## M3 revision R1 (2026-11-28)

Built M3 (`ad949ef7`..`e458d1ce`, reviewed, security and performance approved) is unflown. This
revision changes one behaviour and folds in the non-blocking review items. One batch.

**User, verbatim:** *"Do the efficiency clean ups. About climb in normal flight. Trade speed for
lift when necessary, but slowing to 100 km/h is overkill. Instead slow down enough to get lift, but
speed delta should typically not exceed 50 km/h."*

### R1-a. U19 revised: speed gives at most ~50 km/h below the commanded speed

- **Supersedes U19's "~100 km/h"** in the Answered block, section D, the Tuning table, Tests and
  card rows 4 and 11.
- Section D's yield is unchanged in shape — `v_ref = min(v_ref, max(V_m, v_floor))` while
  `shortfall > 0`, so he slows only as long as the lift is short ("slow down enough to get lift") and
  returns through the speed shaper afterwards. Only `v_floor` changes:
  `v_floor = max(speed_goal − speed_give_max_delta_kmh, speed_give_floor_kmh)`.
- **New profile constant `speed_give_max_delta_kmh` = 50** (user). "Typically" = this is a tunable
  default, not a hard law.
- **`speed_give_floor_kmh` stays, at 100, as an absolute lower bound** (main-loop assumption, stated
  to the user): below roughly the minimum-power speed slowing further costs climb rather than giving
  it, so he never trades speed below it; a commanded speed at or below 100 gives no speed at all —
  height gives instead (diagram 4's order). Worked: commanded 220 → 170; 160 → 110; 140 → 100;
  ≤ 100 → no speed give.
- Tests: the U22 ordinary-climb test asserts the new floor (220 → 170 km/h), plus a case where the
  absolute floor binds (e.g. 130 → 100) and one where commanded ≤ 100 gives none. Card rows 4 and 11:
  "speed falls by at most ~50 km/h (not below 100)".

### R1-b. Performance cleanups (`performance-m3.md`)

- Finding 1: `run_active_frame`'s per-frame terrain projection
  (`flight_control.lua` ~3453–3467) allocates a table per point every frame while only `law_update`
  reads it at ~30 Hz. Reuse preallocated parallel arrays with a count field (the file's own
  `est_ring_*` shape), and/or project only when `law_due()` is true. Behaviour unchanged.
- Finding 2: `body.py`'s `_compose_and_relay_terrain` and the expected-area-check path each `GET
  /line_of_sight/latest` per poll. Fetch once per poll and share. Behaviour unchanged.

### R1-c. Security hardening (`security-m3.md`, findings 1–2, low)

- Bound the `flight_lease` terrain relay's `x`/`z` magnitudes (non-finite or out of range → point
  dropped, never 0), like `h`'s `|h| < 1e5`.
- Enforce the 32-point cap (`MAX_TERRAIN_POINTS`) the server comment claims, at both the collector
  endpoint and the Lua parse.

## Low-speed yaw authority amendment (2026-11-28)

Architect pass. Video game add-on context: this amendment concerns Petrobrain, a DCS World
flight-simulation add-on for the Mi-24P; "pedal", "hover" and "SPUU-52" below are simulated
cockpit systems in a game, nothing here touches real hardware. Branch `fix/bl16-flight-epoch-
bound` (pushed as `feature/bl16-lift-vector-law`). M3/R1 are built, security- and performance-
reviewed; sortie 2 (2026-11-28) flew LV-3 and lost yaw again — the fourth loss in five days.
**The specification is the user's own words, already settled through `/explore`**:
`alignment.md`, "Goal check — 2026-11-28 — low-speed yaw authority" (CONCERNS, E1–E12, Findings
1–5, five questions) and `explore-notes.md`, "Low-speed yaw authority explore (2026-11-28)" (the
five answers). Inputs read in full: both of those; `docs/acceptance/2026-11-28-sortie-
feedback.md` (sorties 2–3, the pedal-cap answers, the SPUU-52/channel-B correction, the stops
decision); `aircraft-layer/research/2026-11-28-mi24p-hand-flown-trim-and-transitions.md`;
`aircraft-layer/research/2026-11-28-mi24p-pedal-stops.md` (all three probe runs); this plan's LV-1
through M3/R1 amendments in full; `debug-2026-11-24c.md` finding 1 (the write-bias mechanism).
Code read at the tip: `flight_control.lua` in full (the vertical channel ~1260–1430, the
collective/shortfall chain ~1537–1817, the pedal integrator and hover band ~1907–2104,
`learn_write_bias`/`command_for` ~3526–3585, `run_active_frame`'s estimator merge ~3628–3657);
`flight_profile.lua` in full.

**Investigator not invoked (step 3).** Every DCS fact this amendment leans on is already
measured and recorded in `research/`: the SPUU-52 power switch (arg 270) is the sole cause of the
right-pedal cap, flat with airspeed 14–140 km/h, two independent probe runs; the real system's
air-density compensation (the P/t switch, the knob) moves nothing measurable in DCS. Nothing new
needs reconnaissance; what remains (whether the cap itself moves with OAT/altitude) is a live-
measurement question this amendment's own live-correction mechanism answers by flying, not by
research.

### What reading the code turned up (step 3a), before designing

1. **The near-pedal-limit guard already exists, but points at the wrong number and does the wrong
   thing.** `law_update` (~1649–1658) caps a *rising* `u_c_rate` at `collective_rate_cap_near_
   pedal_limit` (0.3/s) once `state.t_y` nears `profile.pedal_limit_positive` — which U13
   (2026-11-28) set to **1.0** (full axis range), so the guard never trips at the aircraft's real
   ≈0.57–0.68 ceiling. It also reads `state.t_y` (the integrator alone), never the total commanded
   pedal (`t_y` + ball + `turn_coord_pedal` + `yaw_damp_pedal`, already computed as the local
   `pedal_output_now` at ~1958). And even repointed, it only *caps the rate of rise* — "it never
   forces collective down" (its own comment) — the opposite of E6's "ease the collective... accept
   a slight descent." This is Finding 1 of `alignment.md`, confirmed in code.
2. **The shortfall chain that E6/E7 need already exists, built for a different cause.** Once
   `u_c_rate` is capped below what the collective integrator wanted (`u_c_rate_nominal`), `shortfall
   = max(0, u_c_rate_nominal − u_c_rate)` (~1708) already feeds `theta_speed_give`/`phi_scale`
   (bank/pitch easing) and, via `state.dbg_shortfall` read back next frame (`collective_was_
   capped`, ~1401), already lets `w_ref` fall behind rather than keep demanding climb the collective
   cannot deliver, and already lets `v_ref` **give down** (M3/R1's speed-give). This is the exact
   "height gives last, by construction" chain M3 built for a terrain climb and the RPM/blade-stall
   guards; U22 already generalised it to "every climb trades speed," not only terrain. **E6 does
   not need a new chain** — it needs the collective guard to actually *produce* a shortfall (by
   easing, not merely capping a rise) against the *real* ceiling. **E7 needs one new piece**: the
   existing chain only ever gives speed *down* (less speed, more lift); E7 asks for the opposite
   direction entirely (more speed, to regain pedal margin) — nothing in the codebase does this.
3. **`learn_write_bias` already guards the saturated-write/saturated-arg case, but not a pin short
   of it.** It skips learning when `|written| ≥ 0.999` or `|arg| ≥ 0.999` (~3546, ~3551) — exactly
   the case debug-2026-11-24c's finding 1 warns about (a saturated write makes the write-bias
   relation unreadable). But the real pedal stop pins the arg at ≈0.57–0.68, **far short of
   0.999**: a written command of, say, −0.7 (not saturated) against an arg pinned at −0.567 (not
   saturated either) passes both guards and would be learned as a ≈0.13 bias — wrong, because the
   gap is the physical stop, not a write-domain offset. **This is a real, previously undetected
   trap** — the research note's own correction ("the main loop's earlier reading... was wrong") was
   about which mechanism causes the cap, not about this interaction with the learner, which nothing
   has yet guarded against.
4. **M3's `law_terrain_w_floor`/`terrain_binding` pattern is the right shape for E6, not a new
   one.** `terrain_binding` already forces `a_ref_final` away from the ordinary shaper's own
   demand, already makes `h_ref` follow `measured.h_m` while it binds (so the altitude PD does not
   accumulate a debt that snaps back hard once it releases), and already yields to nothing else —
   "ground/terrain safety never yields to the attitude manoeuvre." A pedal-ceiling floor is the
   same shape, pointed the other way (forcing **less** climb, where terrain's forces **more**), and
   must be strictly subordinate to it: if both bind at once (a climb that terrain needs, with no
   pedal margin to give), terrain wins, exactly as `applied_break_drop` already yields to
   `terrain_binding` today. This is the answer to the open assumption "how much height may slight
   descent take": the pedal-ceiling floor is suppressed the moment `terrain_binding` is true, and
   is itself gated off once height reaches `F_eff` — at that point there is nothing left to give,
   and E7 (speed-up) takes over.
5. **The sortie-2 slide (λ stuck at 1.0) is the primary reaction-speed defect, not the damper.**
   The all-speed yaw damper (D in the LV-3 amendment, "no washout") already reacts within one law
   step to unexplained yaw; the hover yaw-rate integral already takes over near hover. Finding 2
   of `alignment.md` shows why neither engaged during the slide: `λ` is computed from **total**
   ground speed (U12's answer, "also sideways component"), and the slide's sideways component kept
   total ground speed above 76 km/h while the aircraft was actually moving **backwards** along the
   nose. The explore answer reverses U12 for this one purpose (**"1 - yes"** to "λ by forward speed
   only"). No change to the damper or the hover yaw loop themselves is needed — E3/E4's "within a
   second or two" is a consequence of the regime actually engaging, which the λ fix restores.

**Constants checked (widened 4a rule).** Grepped `flight_profile.lua` in full and `body-layer/
config/defaults.toml` for every pedal/ceiling/ease/speed-give/recovery-shaped constant. **Reused,
unchanged:** `collective_ease_rate_near_rpm_warning` (−0.3/s — the pedal-ceiling ease reuses this
exact constant rather than adding a near-duplicate one: both are "an active ease because an
envelope cue says stop asking for more," the RPM warning's own justification applies verbatim),
`w_ref_lead_max_mps`, `terrain_ease_down_mps`, `speed_give_floor_kmh`/`speed_give_max_delta_kmh`
(pattern reference only — this amendment's speed-up is the mirror-image direction, a new
constant, below), `write_bias_bound`/`write_bias_tau_s`/`write_bias_settle_s`/`write_bias_
settle_band` (pattern reused, not the values — the ceiling learner is deliberately slower, see
Tuning). **Superseded, not reused:** `pedal_near_limit_margin`/`collective_rate_cap_near_pedal_
limit` — the margin-based, rate-cap-only guard is replaced entirely by an active ease against the
live-learned ceiling, same posture as the 2026-11-25 rotor-RPM-warning fix that replaced its own
"margin-based freeze-only guard... entirely." `pedal_limit_positive`/`pedal_limit_negative` are
**not** touched (U13's full-range answer stands; this amendment adds a *separate*, live-learned
ceiling concept, not a return to a software pedal cap). **No existing constant governs**: the
believed pedal ceiling itself, its learning rate/bound, the near-ceiling margin, or the recovery
speed-up — all new, below.

### Design Overview (diagrams)

**1. Who owns what — new pieces only; grey is unchanged.**

```mermaid
flowchart LR
  subgraph EXPORT["Export.lua"]
    CAL["pedal calibration (NEW)<br/>per frame, in command_for:<br/>p_meas = -arg1103<br/>at ceiling? -> learn fc_pedal_ceiling<br/>else -> learn_write_bias (as today)"]
    MEAS["run_active_frame<br/>merges fc_pedal_ceiling into measured<br/>(same spot as measured.lambda)"]
    LAW["law_update<br/>vertical channel: pedal-ceiling w-floor (NEW)<br/>collective guard: ease, not cap (CHANGED)<br/>speed channel: recovery speed-up (NEW)"]
    STATUS["status trace: fc_pedal_binding (NEW)<br/>same wiring as fc_terrain_binding"]
  end
  subgraph BODY["body-layer"]
    EDGE["decide_pedal_binding_speech (NEW)<br/>same shape as decide_flight_speech,<br/>edge-watched, once per rising edge"]
    SAY["'Unable to maintain hover.'"]
  end
  CAL --> MEAS --> LAW --> STATUS
  STATUS -- "fc_pedal_binding" --> EDGE --> SAY
```

**2. The vertical channel, with the new ceiling floor alongside the existing terrain floor.**
Terrain can only ask for *more* climb (a floor from below); the pedal ceiling can only ask for
*less* (a ceiling from above); terrain always wins when both are live.

```mermaid
flowchart TB
  SHAPER["ordinary shaper: a_ref_h<br/>(altitude goal vs h_ref)"] --> PICK1{"terrain w_floor<br/>wants MORE climb?"}
  TERR["law_terrain_w_floor<br/>(unchanged)"] --> PICK1
  PICK1 -- "yes" --> TBIND["terrain_binding = true<br/>a_ref_final = terrain's demand<br/>h_ref follows measured.h_m"]
  PICK1 -- "no" --> PICK2{"pedal near ceiling AND<br/>a_ref_h wants to climb AND<br/>NOT terrain_binding AND<br/>height > F_eff + margin?"}
  PICK2 -- "yes" --> PBIND["pedal_binding = true<br/>a_ref_final = ease demand (NEW)<br/>h_ref follows measured.h_m"]
  PICK2 -- "no, height <= F_eff + margin<br/>and still near ceiling" --> SPEEDUP["speed-up override (NEW, E7):<br/>v_ref pushed toward pedal_recovery_speed_kmh<br/>(terrain floor/look-ahead stay in force)"]
  PICK2 -- "no" --> ORD["a_ref_final = a_ref_h<br/>(ordinary)"]
  TBIND --> OUT["w_ref, h_ref"]
  PBIND --> OUT
  SPEEDUP --> OUT2["v_ref"]
  ORD --> OUT
```

**3. The pedal calibration split — one shared "at the stop?" gate decides which learner runs.**

```mermaid
flowchart LR
  ARG["observed arg 1103"] --> PMEAS["p_meas = -arg (command domain)"]
  PMEAS --> ATCEILING{"abs(p_meas) >= believed_ceiling<br/>- pedal_ceiling_margin,<br/>arg settled, abs(arg) < 0.999?"}
  ATCEILING -- "yes: we are at the real stop" --> CEIL["learn_pedal_ceiling<br/>(NEW, same settle/anchor/EMA shape<br/>as learn_write_bias)"]
  ATCEILING -- "no: ordinary tracking" --> BIAS["learn_write_bias (unchanged)"]
  CEIL --> FCC["fc_pedal_ceiling[sign]"]
  BIAS --> FCB["fc_write_bias.pedals"]
```

### A. The live-corrected pedal ceiling (resolves alignment.md's open assumptions 1–3)

- **Domain and seed.** The ceiling is expressed in the **command/law domain for pedals**
  (`LAW_DIR.pedals = 1.0`, so law domain and command domain coincide for this axis — no conversion
  needed, and this *is* alignment.md's open assumption 2's answer: the ~0.32 write offset and the
  physical stop are two independent mechanisms, confirmed by the research note's own numbers
  (0.32 vs. 0.107) and kept independent here by construction, not merged). Seeded from the
  stops-**off** probe reading, since Petrovich already always flies with the stops off (sortie-
  feedback "stops decision 2", built): `pedal_ceiling_seed_positive = 0.678` (right — the critical
  side, per Findings). `pedal_ceiling_seed_negative = −0.678` (left — **no stops-off left-pedal
  measurement exists**; this is a symmetric guess from the right-side number, flagged in Risks).
- **Learning (resolves assumption 3, "measured live vs. a profile number").** New module state
  `fc_pedal_ceiling = { positive = seed, negative = seed }` (cleared at every take, same sites as
  `fc_write_bias`). Each frame, inside `command_for`'s existing per-axis loop, for the `pedals` axis
  only: compute `p_meas = SIGN.pedals * arg = -arg` from the same `read_axis` call `learn_write_
  bias` already makes. **One shared gate decides which learner runs** (diagram 3): if `p_meas`'s
  sign-appropriate ceiling entry is within `pedal_ceiling_margin` of the law's own intended pedal
  this frame (`law_out.pedals`, i.e. the law itself is asking for at least as much as it currently
  believes is available) **and** the arg has settled flat (same anchor/settle-band/settle-s
  mechanism `learn_write_bias` already has, reused as-is — one anchor per axis is enough since the
  two learners are mutually exclusive per frame) **and** `abs(arg) < 0.999` (a real physical pin,
  not our own write saturating): update that ceiling entry by the same bounded EMA shape as
  `learn_write_bias` (`b + k*(observed - b)`, `k = min(1, dt/pedal_ceiling_tau_s)`, clamped to
  `[pedal_ceiling_bound_lo, pedal_ceiling_bound_hi]`), toward `abs(p_meas)`. Otherwise, run `learn_
  write_bias` exactly as today, unchanged. **This is the fix for finding 3 in "What reading the
  code turned up"**: a pin short of ±0.999 can no longer be misread as a write-bias offset, because
  the "at ceiling" branch now claims that sample before the bias learner ever sees it.
- **Threading into the law, keeping `law_update` pure.** `fc_pedal_ceiling` is merged into
  `measured` once per frame, in `run_active_frame`, the same spot `measured.lambda` already is:
  `measured.pedal_ceiling_positive = fc_pedal_ceiling.positive`, `measured.pedal_ceiling_negative
  = fc_pedal_ceiling.negative` — set unconditionally (not gated on `fc_est.primed`, since the
  ceiling is seeded from the profile the moment the module loads, never `nil`). `law_update` reads
  `measured.pedal_ceiling_positive or profile.pedal_ceiling_seed_positive` (same "unknown falls
  back to the safe default" posture every other `measured.*` read in this law already has).
- **The margin used by the near-ceiling guard and by the "at ceiling" gate above is the same
  constant, `pedal_ceiling_margin`** — one number, not two independently-tuned ones.

### B. Replacing the near-limit guard with an active ease (resolves E6, Finding 1)

- **What is compared, and where (resolves alignment.md's open assumption 1, "total vs. integrator
  alone").** The total commanded pedal — `t_y` + ball P + `turn_coord_pedal` + `yaw_damp_pedal` —
  is the same quantity already computed as the local `pedal_output_now` at ~1958, but that runs
  *after* the collective/vertical-channel sections this amendment gates. Cached every frame as
  `next_state.pedal_total = pedal_output_now` (new, persisted, same one-frame-lag pattern
  `collective_was_capped` already uses against `state.dbg_shortfall`); the vertical-channel section
  reads **last frame's** `state.pedal_total`.
- **The guard, replaced.** At the point `a_ref_h` is computed (section vertical channel, ~1334),
  before the terrain `w_floor` combination: `pedal_near_ceiling = abs(state.pedal_total or 0.0) >=
  (ceiling − pedal_ceiling_margin)` where `ceiling = measured.pedal_ceiling_positive` when
  `state.pedal_total >= 0` else `measured.pedal_ceiling_negative`'s magnitude. `pedal_binding_
  candidate = pedal_near_ceiling and a_ref_h > 0.0` ("need still growing" — no growing collective
  demand, nothing to ease). This becomes a **third** contender in the `a_ref_final` combination
  (diagram 2), subordinate to terrain exactly as Finding 4 requires: evaluated only when `not
  terrain_binding`, and only while `measured.h_m > f_eff + pedal_no_height_margin_m` (otherwise
  section C, speed-up, takes over instead of easing further).
- **The ease itself**, when the candidate is true: `a_ref_pedal = min(a_ref_h, a_ref_terrain_or_
  ordinary, −k_collective_ease_accel)`, i.e. a demand for descent at least as strong as
  `collective_ease_rate_near_rpm_warning`'s own already-proven magnitude translated into the
  vertical channel (first cut: `a_ref_pedal = law_clamp(collective_ease_rate_near_rpm_warning /
  dt_nominal, -alt_accel_cap, 0.0)` is too fragile to `dt`; the simpler, dt-independent form is
  used instead — `a_ref_pedal = -profile.pedal_ceiling_ease_accel_mps2`, a new, small, named
  constant rather than reusing the rate constant across two different physical quantities, see
  Tuning). `a_ref_final = a_ref_pedal` when it is more negative than whatever the ordinary/terrain
  combination already chose; `next_state.pedal_binding = true`.
- **`h_ref` follows measured while it binds — E6's "altitude hold not winding it back."** The
  existing `if terrain_binding then next_state.h_ref = measured.h_m else ...` branch (~1415)
  becomes `if terrain_binding or pedal_binding then`. This is the direct fix for the complaint in
  Finding 1 ("collective still rises... level flight with collective already low is untouched" —
  the existing guard never forced a real ease, so nothing ever needed this): without it, the
  altitude PD would accumulate the full climb debt while easing and snap collective back up hard
  the moment pedal margin returned, which is exactly what "not winding it back" rules out.
- **Descent accepted down to `F_eff` — never further, by construction.** The `pedal_binding_
  candidate` gate above already turns itself off once `measured.h_m <= f_eff + pedal_no_height_
  margin_m`; from that point the vertical channel reverts to the ordinary (or terrain) demand —
  it does not keep easing — and section C's speed-up is what runs instead. The pedal-ceiling floor
  therefore never asks for descent past the floor; it stops asking before it gets there.

  > **Superseded 2026-11-28** ("Floor protection — needed means needed" below): false. This is
  > `TestPedalCeilingNeverCrossesTheRealFloor`'s own defect — "reverts to the ordinary demand"
  > ignores whatever sink `w_ref` built up during the ease, which the ordinary accel cap cannot
  > then arrest in time (measured: 80 m entry → −24 m, 55 m entry → +3.5 m against the 40 m
  > floor). The fix adds `floor_binding` as a third, superior contender at this same combination
  > point, evaluated every frame including the one the ease exits on — not a change to the exit
  > condition itself, which stays height-only.
- **The shortfall chain carries the rest for free.** Once `u_c` is actually easing (not merely
  rate-capped), `c_dot_nominal`/`u_c_candidate` fall with it, `u_c_rate_nominal` for the frame
  after is smaller, and the existing `shortfall`/`effective_shortfall` → `theta_speed_give`/
  `phi_scale` chain (bank/pitch easing) and `collective_was_capped` → `w_ref_lead_max_mps` chain
  both engage exactly as they already do for a terrain- or RPM-limited climb — **no new code in
  either**, confirming item 2 of "What reading the code turned up."

### C. The speed-up fallback — one mechanism with the deferred U17 (resolves E7)

- **Trigger**: `measured.h_m <= f_eff + profile.pedal_no_height_margin_m` **and** `pedal_near_
  ceiling` (same test as B) **and** `a_ref_h > 0.0` (still want more lift than the margin allows).
  This is deliberately the same condition family B uses, just past the point where easing further
  is allowed — one state machine, not two independently-triggered ones.
- **The override**: `next_state.v_ref = math.max(next_state.v_ref, math.min(state.speed_goal_mps,
  profile.pedal_recovery_speed_kmh / 3.6))` only while the trigger holds — mirroring M3/R1's own
  `v_floor` mechanic exactly, direction reversed (that one pulls `v_ref` **down** toward a floor
  for more lift; this one pushes it **up** toward a recovery speed for more pedal margin).
  `desired.ias_kmh`/`speed_goal_mps` are never touched — what the player reads back (or hears) is
  still the commanded goal; once the trigger clears, the ordinary speed shaper pulls `v_ref` back
  down through its own S-curve, the same "no extra code needed to resume" M3/R1 already relies on.
  The `math.min(state.speed_goal_mps, ...)` guards the case where the commanded goal is already
  below the recovery speed for some other reason than this override (never push faster than what
  was actually asked, only faster than what a too-low "speed 0"/hover command would otherwise
  hold).
- **This is built now because the thing U17 was waiting for now exists.** U17 ("the low-slow-RPM
  'accelerate' class") was deferred because *"a deliberate forward acceleration out of a low hover
  needs its own look at obstacles and height"* — M3's terrain floor and look-ahead, built since,
  is exactly that look: the `terrain` grid (1 km ahead, ±200 m, boresight) and `F_eff` stay in
  force unconditionally during this speed-up (section B/C of the M3 amendment is untouched), so
  accelerating forward out of a tight hover is already governed by the same obstacle safety a
  deliberate U17 build would have needed to add from scratch. `pedal_recovery_speed_kmh = 60.0`
  (first cut): the pilot's own trim data puts the right-pedal need at roughly half the hover value
  by 50–70 km/h (hand-flown note, §1).
- **E8 (hover turns respect the margin) uses the same ceiling, more lightly.** A right hover turn
  consumes pedal through `turn_coord_pedal`/the hover yaw integral, not through collective — B's
  ease does nothing for it (there is no `a_ref_h > 0` to ease against). Instead: the hover heading
  shaper's own rate cap (`hover_yaw_rate_max_deg_s`, LV-3 section C) is scaled down by the fraction
  of pedal margin actually remaining: `rate_cap_eff = hover_yaw_rate_max_deg_s * clamp(margin_frac,
  pedal_turn_rate_floor_frac, 1.0)`, where `margin_frac = (ceiling − abs(state.pedal_total)) /
  ceiling`-shaped (clamped to [0, 1], `nil`/non-finite → 1.0, the law's standing "unknown is safe"
  rule). A right hover turn with little margin left simply runs slower (E8's own wording); it never
  needs collective easing, which is why this sits beside, not inside, section B.

### D. Learning diagnostics and trace

- Trace gains `p_ceil+`, `p_ceil-` (the two learned ceilings), `pedal_total`, `pedal_binding`,
  `a_ref_pedal` (when active) — the same "never read by any `law_*` function" diagnostic posture
  every other `dbg_*` field has.
- `GET /flight_control/latest` gains `fc_pedal_binding` (bool, same `bool_or_null` wiring as `fc_
  terrain_binding`) and, for the card, `fc_pedal_ceiling_positive`/`fc_pedal_ceiling_negative`
  (the live-learned numbers, so a flight can be checked against the probe's own measured −0.678
  without re-reading the trace).

### E. Speech — "Unable to maintain hover." once per episode (resolves the fifth explore answer)

- **Wire**: `aircraft-layer/src/schema/flight_control.py`'s `FlightControlState` gains `pedal_
  binding: bool | None` (parsed the same way as the existing `in_band_altitude` field, from the
  new `fc_pedal_binding` wire key).
- **Body-layer, reusing the existing edge-watch channel rather than inventing one** (per the task's
  own instruction): `belief/flight_authority.py` gains `decide_pedal_binding_speech(prev, new) ->
  FlightAuthorityDecision | None`, the exact shape of `decide_flight_speech` — fires only on a
  `False -> True` **edge** of `pedal_binding` (never on every poll it stays `True`, never on the
  falling edge, so the line is spoken once per episode, not repeated — the explicit requirement).
  `says="Unable to maintain hover."`, `urgent=False` (this is Petrovich narrating his own flying,
  not a forced loss of the player's stick — it does not pre-empt whatever else is queued the way
  "You have controls!" does). `None`/`None` on either side (no sample yet) is "no edge to observe,"
  same guard `decide_flight_speech` already has. `body.py`'s poll loop calls it alongside `decide_
  flight_speech` and feeds its result into the same `_print`/`SpeechWorker` path every other
  `FlightAuthorityDecision` already uses — no new speech channel.
- **This is the one line E10 names as the exception.** Giving height or overriding speed otherwise
  stays silent, per the 2026-11-20 "the aircraft just does less... silently" rule; this is the
  explicit, user-named exception (explore answer 5), and only this one event gets a line.

### F. What this amendment does not touch

- **E1/E2 (decel pitch profile, no running through target)** are not given a separate mechanism.
  The hypothesis, stated plainly rather than assumed: sortie 2's +8…+15° sustained pitch and the
  backwards overshoot to −58 km/h are read as **consequences of the same sideslip runaway** A–E
  fix (once the aircraft is sliding at 65–73° sideslip under full collective, the pitch/speed
  telemetry reflects an aircraft fighting an uncoordinated flight condition, not a independently
  mistuned decel schedule) plus the already-built LV-3 section G goal-slew. The sortie-2 replay
  test (Tests, below) checks this directly; **if pitch/speed overshoot persists once E3/E4 hold**,
  that is a separate `k_speed_error`/pitch-schedule finding for a follow-up pass, out of this
  amendment's scope — flagged as a Risk, not silently absorbed.
- **E12 / Finding 5 (hand-back stops-on unconditionally)** — the explore answer declined the
  conditional fix the main loop recommended ("turn stops on regardless"). No mechanism change;
  the left-yaw risk at the exact instant of hand-back (the pedal cap tightening from −0.678 to
  −0.567 under a pedal that needed more) is **accepted, named here as the user's own decision**,
  and watched on the card rather than built around.
- **The hover pedal band (LV-3 section E, ±0.3 during a commanded heading change)** is untouched —
  it binds on a different axis of the problem (how far the pedal may move from its own recent
  hover-stable value during a turn) than the ceiling here (where the axis physically stops).

### Tuning constants (`flight_profile.lua`; no `tuning.py` equivalent in aircraft-layer Lua)

| field | first cut | why |
|---|---|---|
| `pedal_ceiling_seed_positive` | 0.678 | stops-off measured right-pedal cap (two probe runs) |
| `pedal_ceiling_seed_negative` | −0.678 | **unmeasured** stops-off left; symmetric guess, risk below |
| `pedal_ceiling_margin` | 0.05 | shared by the near-ceiling ease trigger and the "at the stop" write-bias-skip gate — one number |
| `pedal_ceiling_tau_s` | 5.0 | slower than `write_bias_tau_s` (3.0): a wrong ceiling correction is higher-stakes than a wrong bias |
| `pedal_ceiling_bound_lo` | 0.3 | a learned ceiling this low would mean almost no pedal travel — treat as implausible, cap the damage |
| `pedal_ceiling_bound_hi` | 1.0 | never learn past the write/axis end itself |
| `pedal_ceiling_ease_accel_mps2` | 0.5 | first cut: a gentle, steady descent demand, smaller than `alt_accel_cap`'s own schedule-ignorant ceiling, refined from the card |
| `pedal_no_height_margin_m` | 5.0 | how close to `F_eff` counts as "no height to spare" before easing hands off to speeding up |
| `pedal_recovery_speed_kmh` | 60.0 | pilot's own trim: right-pedal need is roughly half the hover value by 50–70 km/h |
| `pedal_turn_rate_floor_frac` | 0.3 | a hover turn never slows to a full stop purely from pedal margin, only to 30% of its nominal rate |

Every field is Lua-edited data (no `lo`/`hi`, same trust level as every other profile field, per
LV-3's own note on this). **The one non-finite path**: `measured.pedal_ceiling_positive`/
`_negative` — a non-finite or missing value falls back to `profile.pedal_ceiling_seed_positive`/
`_negative` (the law's standing "unknown is the safe default" rule, same as `λ`). `margin_frac`
(section C) clamps to `[0, 1]` and defaults to `1.0` (no restriction) on a non-finite input, same
posture.

### Co-moving fields

Trigger (6a) checked, same basis the M3 amendment used: `pedal_binding`/`fc_pedal_ceiling` hang off
the same externally-written `alt_goal_m`/`F_eff` chain M3's own table already covers (an altitude
goal is written externally by `set`/the unpark carry, internally by the take seed), and this
amendment adds new internal state that must move correctly with it — the exact condition that put
`terrain_return`/`h_ref`/`w_ref` in that table despite being internal-only. Construction sites
grepped at the tip, same as LV-3/M3: `law_init_at_take` (only creation of law state), `law_apply_
goal`/`law_update` copy with `pairs`, `fc_law = nil` at `request_release`/`check_envelope` failure/
the two park/arm sites/`on_stop`/`reset`. `fc_pedal_ceiling` lives outside `fc_law`, like `fc_
write_bias` and `fc_terrain` (module state, not per-take law state) — cleared at the same sites
`fc_write_bias`/`fc_write_bias_anchor` already are.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `pedal_total` (NEW) | internal | every `law_update` step | cached for next frame's near-ceiling test; `nil` before the first step (take) reads as 0.0 |
| `pedal_binding` (NEW) | internal | near ceiling, `a_ref_h > 0`, `not terrain_binding`, height above `F_eff + margin` | `true`; `h_ref = measured.h_m` this step |
| same | internal | `terrain_binding` becomes true | `false` this step — terrain strictly subordinates it, never the reverse |
| same | internal | height reaches `F_eff + pedal_no_height_margin_m` | `false` — section C (speed-up) takes over, easing stops asking |
| same | internal | take (voice or unpark) | `false` |
| `fc_pedal_ceiling.positive`/`.negative` (NEW, module) | internal (learner) | arg settles at/near the believed ceiling, `abs(arg) < 0.999` | EMA-updated toward `abs(p_meas)`, bounded to `[0.3, 1.0]` |
| same | — | take | **unchanged** — the physical stop is a property of the aircraft/mission, not the take; only `fc_write_bias`/its anchor reset at take, this does not |
| `h_ref`, `w_ref` | internal | `terrain_binding` **or** `pedal_binding` | `h_ref = measured.h_m`; (existing M3 row otherwise unchanged) |
| `v_ref` | internal | speed-up trigger (C) begins | `v_ref = max(v_ref, min(speed_goal_mps, pedal_recovery_speed_kmh/3.6))` |
| same | internal | speed-up trigger ends | free; ordinary shaper returns `v_ref` to `speed_goal_mps` (no code change) |
| `fc_write_bias.pedals` | internal (learner) | "at ceiling" gate is true this sample | **not updated this sample** — claimed by the ceiling learner instead (the Finding-3 fix) |

### Implementation plan (one batch)

1. **Toy plant extended first, failure reproduced.** Add a right-pedal physical stop to the LV-3
   toy plant (clamp the simulated arg, not the law's command, at a configurable ceiling) and a
   **sortie-2 replay scenario**: decelerating 160 → 50 km/h on heading hold with a growing left-yaw
   disturbance torque (ramped, to stand in for the real aircraft's own anti-torque need as collective
   rises), `λ` computed from **total** ground speed (today's code) — this must reproduce sideslip
   exceeding 55° and the pedal command pinning at the simulated stop, the plant-gate precondition
   for showing the fix. A second run with the disturbance alone (no deceleration) checks E8's hover-
   turn case.
2. **λ from forward ground speed only** (the one-line fix to `law_lambda`'s input: `measured.v_g_f`
   in place of `measured.v_g`, both already computed by the estimator). Re-run the replay scenario;
   this alone should keep sideslip well under 30° (the damper/hover-yaw-loop now engaging on the
   slide) — if it does not, that is new information for section F before anything else is built.
3. **The live-corrected ceiling and the bias-learner fix** (section A): `fc_pedal_ceiling`, the
   shared "at ceiling" gate inside `command_for`, the `measured.*` merge in `run_active_frame`.
   Toy-plant test: a simulated stop at a different value than the seed is learned within a few
   seconds of holding full deflection against it; a non-saturated hold against the stop is **not**
   misread as a write-bias change (the Finding-3 regression test).
4. **The near-ceiling ease and the h_ref-follow extension** (section B). Toy-plant test: the
   replay scenario with λ fixed but the ease **disabled** still eventually pins the pedal and loses
   yaw (proves the ease, not just λ, matters — alignment.md Finding 4's "both halves belong in
   scope"); with it enabled, collective eases, height sags toward but not past `F_eff`, and the
   left-yaw growth stays controllable throughout.
5. **The speed-up fallback and E8's turn-rate scaling** (section C). Toy-plant test: a "speed 0" at
   50 m AGL (so `F_eff` = 50, no height to spare) with the same disturbance — Petrovich accelerates
   toward `pedal_recovery_speed_kmh`, the terrain grid stays active and bounds the acceleration the
   same way it would any other climb-limited speed change, and `v_ref` returns to 0 once the
   disturbance (and the ceiling pressure) clears. A separate hover-turn test checks the rate cap
   scales down without ever invoking the ease.
6. **Trace and status fields** (section D), then the wire/body-layer speech wiring (section E):
   `FlightControlState.pedal_binding`, `decide_pedal_binding_speech`, the `body.py` poll hookup.

Checks: `fast-tests.sh aircraft-layer` and `fast-tests.sh body-layer` per stage (the speech piece in
stage 6 touches body-layer only). Performance and security once, after stage 6 (one batch — this is
built back-to-back with no blocked stage in between). Lua budget: re-measure `law_update`'s upvalue
count and `flight_control.lua`'s top-level local count with `luac5.1 -l` after stage 4, same
discipline LV-3 and M3 both recorded.

### Tests (real-Lua toy plant, extending the existing driver)

- **Sortie-2 replay, the headline test**: decel 160 → 50 km/h, heading hold, growing left-yaw
  disturbance, simulated pedal stop. With today's code (λ on total ground speed, no ceiling ease):
  sideslip exceeds 55° (plant gate). With the full amendment: sideslip stays under ~15°, the pedal
  command tracks the disturbance within ~1–2 simulated seconds (E3/E4's own numeric bar), height
  sags but never below `F_eff`, and (if the disturbance is sized so pedal genuinely cannot keep up
  at any reasonable descent) speed rises toward `pedal_recovery_speed_kmh` rather than the aircraft
  losing yaw.
- **Ceiling learner**: holding a simulated stop at a different value than the seed converges within
  `pedal_ceiling_tau_s`-scaled time, bounded to `[pedal_ceiling_bound_lo, pedal_ceiling_bound_hi]`;
  a transient (not-settled) pin does not move it; a saturated write (`|written| ≥ 0.999`) is
  ignored by both learners, as today.
- **Write-bias/ceiling mutual exclusion (Finding 3's regression test)**: a sustained, non-saturated
  write against a simulated stop short of ±0.999 moves the ceiling, **not** `fc_write_bias.pedals`;
  an ordinary unsaturated, un-pinned write (today's write-bias scenario, debug-2026-11-24c's own
  fixture) still moves the bias, not the ceiling.
- **Ease vs. cap-only**: with `pedal_ceiling_ease_accel_mps2` forced to 0 (ease disabled, rate-cap-
  only behaviour), the replay scenario still loses yaw; with it at the shipped value, it does not —
  isolates B's own contribution from A's.
- **Terrain subordination**: a scenario where `terrain_binding` and the pedal-near-ceiling condition
  are both true at once — `pedal_binding` stays `false`, the aircraft climbs for terrain, and the
  pedal is left to pin at the true physical stop (the accepted edge case from section B, watched,
  not solved).
- **`F_eff` bound**: the ease stops demanding further descent once height reaches `F_eff +
  pedal_no_height_margin_m`; `h_ref` never required below that floor by this mechanism alone.
- **Speed-up resume**: once the disturbance and ceiling pressure clear, `v_ref` returns to `speed_
  goal_mps` through the ordinary shaper with no step.
- **E8, hover turn**: a commanded right hover turn under a simulated pedal margin shortage reaches
  `pedal_turn_rate_floor_frac` of its nominal rate and completes (slower), never invoking the ease
  (no `a_ref_h > 0`in this scenario) and never pinning past the ceiling.
- **Harness hygiene**: new fields (`pedal_total`, `pedal_binding`, `fc_pedal_ceiling.*`) in the
  extraction tuples and parity tests; `FlightControlState.pedal_binding` round-trips through
  `from_dict`/`to_dict` in `aircraft-layer/tests/test_schema.py`; a body-layer unit test for `decide_
  pedal_binding_speech`'s edge behaviour (rising-edge-only, `None`/`None` no-edge guard, mirroring
  the existing `decide_flight_speech` test shape).

### Flight card (SAU off per M4; stops off per the built sequence; branch named in the card)

1. **The sortie-2 repeat**: from 160 km/h, "speed 50," hold heading, 30 s. Watch: sideslip stays
   small (trace `aoss`), pedal moves within 1–2 s of any nose deviation, no backward overshoot.
2. **Pedal-ceiling live check**: hold a hover heading change into a stiff crosswind or a deliberate
   right turn until the trace shows `fc_pedal_binding = true`; confirm `fc_pedal_ceiling_positive`
   settles near the probe's own −0.678-equivalent (0.678 in command domain) within a few seconds,
   and does **not** drift while flying ordinarily unpinned.
3. **No height to spare**: "speed 0" at 50 m AGL with the same disturbance as row 1. Watch for
   "Unable to maintain hover." spoken once, and a forward acceleration toward ~60 km/h bounded by
   the terrain grid — note whether it ever gets close enough to something ahead to be
   uncomfortable (the accepted-risk edge case, not a pass/fail on its own).
4. **Height to spare**: repeat row 3 at 300 m AGL — collective should ease and height should sag a
   little rather than the aircraft accelerating at all (confirms the margin trigger, not the speed-
   up, is what's firing first).
5. **Hover turn**: a commanded 90° right turn at hover under a margin-starved pedal — note whether
   it visibly slows and completes, versus pinning.
6. **Hand-back near hover**: take controls back while Petrovich is using more pedal than the
   stops-on cap allows. Confirm (not fix) Finding 5's accepted risk — note how it actually feels,
   for the record, since the user declined the conditional mitigation.

### Risks & Unknowns

- **The learned ceiling could converge wrong if the "at ceiling" gate's margin is too tight or too
  loose.** Too tight: ordinary near-trim flying near the seed value gets misread as "at the stop"
  and both learners starve. Too loose: a transient high-pedal moment (a gust) gets treated as the
  stop. `pedal_ceiling_margin` (0.05) is a first cut, watched on card row 2.
- **The left-pedal ceiling is unmeasured with the stops off** (section A). The symmetric −0.678
  seed may be wrong in either direction; the live learner self-corrects on the first flight that
  genuinely pins left, but until then a left-yaw-correcting manoeuvre (unusual — most of this
  amendment is about running out of *right* pedal) could ease collective on a wrong premise.
- **Terrain-vs-pedal conflict is an accepted edge case, not a solved one** (section B, Finding 4,
  the Terrain-subordination test). If a climb genuinely needed for terrain coincides with no pedal
  margin, Petrovich climbs and lets the pedal pin at the true stop — the same category of accepted
  risk as Finding 5's hand-back case, named here rather than silently built around.
- **`pedal_ceiling_ease_accel_mps2` (0.5) and `pedal_recovery_speed_kmh` (60.0) are first-cut
  numbers**, like every other constant in this amendment's lineage — refined from the card per the
  project's standing posture, not claimed correct in advance.
- **E1/E2 may not fully resolve** as a byproduct of the sideslip fix (section F) — flagged, not
  silently absorbed; a residual pitch/speed-overshoot finding would be a separate, smaller follow-
  up pass.
- **SAU/M4 confound on the next live flight.** Sortie 2 itself was confounded by the M4 SAU-off
  sequence not firing (a separate, already-identified bug, out of this amendment's scope) — the
  card above assumes M4 is fixed before this amendment is flown; if not, the SAU heading channel's
  own pedal-hydraulics interaction will muddy row 1 the same way it did sortie 2.

### Second-order effect

The pedal-ceiling/speed-up mechanism is the first place this project forces a *speed increase*
against a lower commanded goal rather than only ever giving speed down for lift — the same
direction BL-16 "Later — mode 1 hover" will eventually need for a deliberate departure-from-hover
manoeuvre, and the U17 backlog item this amendment absorbs is formally closed by it (not deferred
further). The live-corrected-ceiling pattern (seed from a measurement, correct from the observed
pin, bounded, slow-tau) is now a second instance of exactly the shape `write_bias` already used —
worth reaching for again rather than inventing a third shape the next time a DCS envelope limit
turns out to be condition-dependent and unmeasurable in advance (the SPUU-52 density compensation
itself is one candidate, if a future mission at very different altitude/OAT shows the 0.678 seed
drifting materially).

### Pedal-ceiling domain correction (2026-11-28, plan check)

**Overrides section A's and section B's comparisons.** Main-loop correction from `alignment.md`,
"Plan check — 2026-11-28 — low-speed yaw authority", Finding 1, confirmed in code: the law's own
pedal (`law_out.pedals` / `state.pedal_total`, from `pedal_output_now`) is **before** the write bias;
`command_for` adds `write_bias.pedals` (~0.32) **after** `law_domain`. The ceiling is measured at the
arg (`p_meas = SIGN.pedals * arg`), i.e. **after** the bias — the physical pedal. `LAW_DIR` only
covers sign, so section A's "no conversion needed" is wrong for this axis.

- **Compare like with like, in the physical domain:** the "near the ceiling?" test in the gate
  (section A) and in the ease (section B), and the speed-up trigger (section C), use the **intended
  physical pedal** `law_out.pedals + fc_write_bias.pedals` (equivalently, the law-domain ceiling
  `ceiling − fc_write_bias.pedals`) against `fc_pedal_ceiling`. Diagram 3 already draws this; the
  prose is what changes.
- **Clamp the law at the reachable ceiling:** the law's own pedal (integrator and total) is bounded
  at `fc_pedal_ceiling − fc_write_bias.pedals` on each side (in place of U13's ±1.0 for mode 1), so
  the integrator cannot wind past a stop it can never reach.
- **The bias learner never learns at a pin:** `learn_write_bias` is skipped whenever the gate says
  "at the stop", not only at |arg| ≥ 0.999 (section A's split — now with a consistent gate).
- **Test:** every Stage 3/4 toy-plant test runs with the real `write_bias_seed.pedals = 0.32` and a
  plant that pins the arg at −0.678; assert the ease engages and the integrator stops at the
  reachable ceiling, not ~0.32 later.

**E1/E2 (decel pitch, not running through the target)** stay a tested byproduct of this amendment;
if the card shows them failing once yaw is held, the follow-up is `[[BL-B142]]` (minted 2026-11-28,
plan check Finding 2).

**Superseded 2026-11-30** (`debug-2026-11-30-s7.md`, sortie 7, defect 1): this section's own
domain claim — "the ceiling is measured at the arg, i.e. after the bias" — is backwards. `p_meas =
SIGN.pedals * arg` converges to the LAW-domain pedal (`learn_write_bias`'s own definition, `bias =
written - p_meas`, forces this), the same domain `state.pedal_total` is already in — so `fc_pedal_
ceiling` and `state.pedal_total` were already comparable with no bias term, and adding the write
bias a second time (at the near-ceiling read and the `t_y` integrator clamp) made the ceiling read
roughly half its real value, holding collective down against a stop that was not actually close
(sortie 7's 30 km/h descent). See the debug doc for the fix, the corrected tests, and whether this
also explains sortie 3's C1.

### Decisions Requiring User Input

**Answered 2026-11-28.** Reviewed as the throwaway artifact
https://claude.ai/artifact/4mBkhmQBTqx65FrLART8Cw (diagrams plus a change table); the user answered
the two decisions put there without comment on the design. User, verbatim: *"U24 - 60 for now"*,
*"U25 - ship now"*. **U23** was not put to the user — an internal constants question with no
behavioural content — and is settled by the main loop with its recommendation (two constants in
two unit-spaces, shared justification).

- **U23: Is `collective_ease_rate_near_rpm_warning`'s reuse (vs. a dedicated pedal-ceiling ease
  constant) the right call?** Section B reuses the RPM-warning's existing ease rate for the vertical-
  channel acceleration demand (`pedal_ceiling_ease_accel_mps2`, a new constant in different units,
  but tuned first-cut to feel the same severity) rather than sharing the literal RPM-warning
  constant end-to-end. — recommend: keep them as two constants in two unit-spaces (rate vs.
  acceleration) with a shared *justification* rather than one shared literal; why: the RPM-warning
  guard acts directly on `u_c_rate` (a lever rate), the pedal-ceiling guard acts on `a_ref_h` (a
  vertical acceleration reference) — forcing them to share one literal number across two different
  physical quantities would be a coincidence, not a real shared mechanism, and would silently
  decouple the moment either is retuned.
- **U24: `pedal_recovery_speed_kmh` = 60, or the pilot's measured band (50–70) as a range tied to
  the aircraft's actual margin at the moment the trigger fires?** — recommend: the single value
  (60) for this pass; why: a margin-tied formula is more "correct" but has no measured relationship
  yet between pedal margin and the speed that restores it — the single value is what the card can
  actually check and refine, consistent with every other first-cut constant in this plan's
  lineage.
- **U25: Should E8's hover-turn rate scaling (section C's `pedal_turn_rate_floor_frac`) ship in this
  same batch, or wait for a flown hover-turn-under-margin case to justify it?** It is the one piece
  of this amendment not directly evidenced by a flown failure (no sortie has yet reported a hover-
  turn pedal exhaustion) — it answers a named player expectation (E8) rather than a measured defect.
  — recommend: ship it now, cheaply, since it reuses the same `margin_frac` computation section B/C
  already need and adds no new trigger surface; why: leaving a named expectation unanswered when the
  mechanism to answer it is nearly free is worse than the small risk of an untested first-cut
  constant (`pedal_turn_rate_floor_frac`), which the card's row 5 watches directly.

## U21 revised, sane-values bound, controllability-first (2026-11-29)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; "floor", "collective", "pedal" and "terrain" below are simulated Mi-24P systems in a game,
nothing here touches real hardware. Debugger pass, `plans/flight-lift-vector/debug-2026-11-29.md`
has the full root-cause/evidence account; this section records the plan-level amendment it
produced, each item traced to the user's own words. Branch `fix/bl16-flight-epoch-bound` (pushed as
`feature/bl16-lift-vector-law`), tip `de083993`.

**U21 revised — ground avoidance is ground avoidance.** `explore-notes.md`, "Ground avoidance is
ground avoidance — U21 revised" (answer "a"). The look-ahead's clearance height `c` used to be
`F_eff` *or the commanded AGL height* (U21 = yes, above) for the SAME uncapped, "needed means
needed" mechanism — which let an ordinary altitude-goal step, or a break's own deliberate height
give, read as a ground-avoidance emergency (sortie 1's 19→72 m/s ramp sinking under an unchanged
goal; sortie 2's 88.8 m/s jump on an ordinary climb command, both on flat terrain). The fix splits
U21's one formula into two mechanisms:

- **Ground avoidance (protective)**: `c = F_eff` only, compared against the ground beneath the
  aircraft now (`ground_asl + F_eff`, which cancels to a pure terrain-elevation test — the
  commanded altitude goal never enters it). This is what feeds the uncapped-but-sane
  `terrain_binding` branch, ranked below aircraft limits/controllability but above the routine
  profile.
- **AGL-goal terrain-following (U21's original purpose)**: `c = ` the commanded AGL height,
  compared against `goal_asl` as before — kept, but now explicitly ROUTINE: folded into `a_ref_h`
  at the ordinary `alt_accel_cap_mps2`/speed-schedule cap, never the uncapped branch. "Altitude
  100" still climbs early for rising ground, within routine limits — U21's own "altitude 100... up
  a 10% slope... stays near 60, not far above" (L3769/3811) still holds, now for the right reason.

**The M3 Risks line "the AGL shaper's frame mismatch (finding 2) remains for goals above the floor
unless U21 is yes" (above, §Risks & unknowns) reads backwards after this** — fixed in place: it is
not a yes/no the plan still carries, it names which of the two mechanisms above now does the
looking-ahead.

**Sane values, always (root `CLAUDE.md`).** The U21 fix alone does not bound the *magnitude* once a
genuine ground/floor demand fires — "needed means needed" removing the comfort cap left no ceiling
at all before the sortie's own 1458 m/s² / 59–89 m/s figures (plan-aligner, `alignment.md`,
"Whole-plan check — 2026-11-29", Findings 1–2). Two new `flight_profile.lua` constants bound the
uncapped branches (`floor_binding`, `terrain_binding`) to a physically plausible first cut, applied
to `a_ref_final` and to `w_ref` itself:

| constant | first cut | role |
|---|---|---|
| `protective_accel_cap_mps2` | 5.0 | reuses the measured value of the superseded (never-shipped) `floor_binding_accel_cap_mps2` — 5x the ordinary comfort cap, shown to close the −8/−10 m/s established-sink cases to <0.5 m residual |
| `protective_w_cap_mps` | 12.0 | a notch above `terrain_ease_down_mps` (10.0), this law's own existing "fast but sane" figure for the opposite (descending) direction |

Re-measured (debugger probe, not reasoned about): the power governor's own one-frame lag
(`w_ref_lead_max_mps`, designed against a *capped* reference) no longer produces any visible
reversal once the reference itself is sane — confirmed in both a realistic established-sink
scenario and a deliberately extreme one (70 m/−10 m/s and 42 m/−15 m/s entries); collective moves
gradually in both, no full-up-then-full-down flip. This closes `alignment.md`'s Finding 2 as a
consequence of Finding 1's own fix, not a separate change.

**Section C (speed-up) is not gated behind `terrain_binding`/`floor_binding`.** `alignment.md`'s
own finding 2 suggested gating it the same way section B's ease is gated; the user's answer
(`explore-notes.md`, "Pedal capped: speed first, then climb") inverts this instead:

> "in state where pedal is capped and therefore acceleration is needed, there can be no significant
> climb before sufficient (50-60 km/h) forward speed is achieved. Commanding a climb would add
> collective when right pedal is already capped leading into uncontrollable left yaw and loss of
> control."

So **controllability ranks above the protective need** (root `CLAUDE.md`'s own order): below
`pedal_recovery_speed_kmh` (60, U24) with the pedal near its ceiling, the speed-up runs
*regardless* of `terrain_binding`/`floor_binding` — it is what makes the climb they are asking for
safe to deliver once speed is up — and a new suppression (`pedal_capped_low_speed`, the same gate
generalised past section C's own height-margin-only condition) still decides whether the speed-up
fires and whether `h_ref` must follow measured (the wind-up guard). This is the one place in the
law where an otherwise-winning, genuinely-uncapped protective demand is still reduced.

> **Superseded 2026-11-29 (fix round, user direction, "(a)": keep the 2026-11-28 order).**
> `plan-aligner`'s own alignment.md Finding B (2026-11-29 plan check, "the speed-up trigger was
> widened past 'no height to spare,' and the plan does not say the user approved that specific
> widening") flagged exactly the generalisation above as undisclosed. Asked directly, the user
> confirmed the *original* order: *"Ease collective first (a slight sink); speed up only when
> there is no height to spare."* So **section C's speed-up trigger is restored to the height-
> margin-only condition** (`pedal_near_ceiling and a_ref_h > 0.0 and measured.h_m <= f_eff +
> pedal_no_height_margin_m`) — `pedal_capped_low_speed` is no longer part of it. A hover with
> plenty of height and a right pedal near the stop (the goal-check's own E7/E8 case Finding B
> named) now eases (section B) rather than flying forward. `pedal_capped_low_speed` still gates
> the `h_ref`-follow/wind-up guard (unchanged — not part of this restoration) and, separately, the
> graded climb suppression below is keyed on the broader `pedal_low_speed_regime` (not `pedal_
> capped_low_speed`), so "no climb while pedal capped" and "the collective rise graded by
> remaining pedal margin" are unaffected by this restoration.

**Refined the same day, `[[BL-B144]]`** (said about the later hover "move up" case, but the
principle is this mechanism's own): *"Increase collective/climb slowly in hover. If there's enough
pedal authority available, we can climb. Maybe not as fast as we'd like, but within limits of how
much pedal authority is available."* So "no significant climb" is not a binary cutoff at `pedal_
near_ceiling` — it is the climb (positive) portion of `a_ref_final` scaled by `pedal_margin_frac`
(already computed for section C's own turn-rate scaling, E8), applied whenever `ias_kmh <
pedal_recovery_speed_kmh`, regardless of `pedal_near_ceiling`:

```
if pedal_low_speed_regime and a_ref_final > 0.0 then
    a_ref_final = a_ref_final * pedal_margin_frac
end
```

A negative (descend/ease) demand passes through **unscaled** — pedal authority is never the
limiting factor for reducing collective, only for adding it. `margin_frac = 0` (at the physical
stop) reduces to the old binary "no climb at all"; `margin_frac = 1` (full margin) is a no-op, so
an ample-margin low-speed climb (hover "move up" with no yaw disturbance) is unaffected — measured
directly: at a pedal command 0.3 short of a 0.678 ceiling (`margin_frac ≈ 0.5575`), the climb at
20 km/h is scaled by exactly that fraction relative to the full-margin case, and the same margin
no longer scales anything once speed passes 60 km/h. The downstream `a_u_d`'s own `k_vs_error`
feedback term is untouched either way — a developed sink still pulls a small, bounded correction
toward "stop sinking further" regardless of pedal margin, which is what "no significant climb"
permits, not "no correction of any kind."

> **Superseded 2026-11-29 (sortie-3 batch — see "Sortie 3 fixes (2026-11-29)" below).** This
> text's own `if pedal_low_speed_regime and a_ref_final > 0.0 then a_ref_final = a_ref_final *
> pedal_margin_frac end` scaled EVERY positive upward demand below 60 km/h, linearly from zero
> pedal — including altitude hold and sink arrest, not only a genuine commanded climb. Flown
> directly into a floor-crossing sink at 30 km/h (sortie 3, C1). The limit is now scoped to a
> commanded climb only (`state.climb_commanded`) and graded only near the physical stop
> (`pedal_climb_margin_band_frac`), not linearly from zero — see the new section for the exact
> replacement and the user's own answers.

**Known, accepted tradeoff, not a new engineering gap**: in a genuinely extreme combination (an
established high sink, a tight margin, and very low speed all at once), waiting for speed to build
can still mean crossing the floor before the climb resumes — measured in the debugger's own probe.
This is accepted per the user's own words above (losing anti-torque authority is worse than a
continued, stable descent), the same "genuine physical limit" class U26 already accepts, not
something this fix tries to close further.

### Tests (added by the debug pass; full list and measured numbers in `debug-2026-11-29.md`)

- Ground-only terrain gate: flat terrain produces no demand regardless of an altitude-goal step or
  a break's own sink; a real ridge still produces a bounded, sane one.
- Routine AGL-goal terrain-following: an upslope under a held AGL goal still climbs early, capped
  at the ordinary comfort rate, never the uncapped branch.
- `floor_binding`/`terrain_binding` magnitude: bounded to `protective_accel_cap_mps2`/
  `protective_w_cap_mps`, both in a direct one-step check and the existing closed-loop floor-never-
  crossed suite (re-measured at the new 40° break bank, below).
- Section C unconditional vs. `floor_binding`: the speed-up still fires while `floor_binding` is
  true and the pedal is capped+slow; `w_ref` stays at or below 0 until speed crosses the recovery
  threshold, then the climb resumes.
- Toy-plant, controllability-first: collective stays near trim while slow and pedal-capped despite
  an established sink and a floor demand present; climbs once past the recovery speed.
- **Added, fix round 2026-11-29 (the speed-up trigger's restored height-margin condition)**:
  capped+slow with height to spare eases (`pedal_binding`) and does not speed up; capped+slow at
  or below `f_eff + pedal_no_height_margin_m` speeds up with no collective rise, isolated from
  `floor_binding`/`terrain_binding` so the height-margin trigger itself is exercised alone, not
  only entangled with the floor-binding case above.
- Graded climb (`[[BL-B144]]`): full pedal margin climbs at the ordinary rate even below the
  recovery speed; a partial margin scales the climb by exactly `pedal_margin_frac`; the same
  margin stops scaling anything once speed crosses the recovery threshold.
- SAU-off `blind_write`: the four channel-off presses (H/K/T/B) write even on an unknown or a
  stale-matching readback — "regardless of readback or earlier state."
- **Added, fix round 2026-11-29 (SAU hand-back `blind_write`)**: `p_sau_h/k/t_channel_on`
  (hand-back) now carry the same fix — the real shipped registry entries have `blind_write =
  true`, and a hand-back presses H/K/T on even through a readback timeout; `p_spuu_power` stays a
  plain toggle, confirmed `blind_write is False`.
- `decide_pedal_binding_speech` stays silent above `PEDAL_BINDING_SPEECH_MAX_KMH` — **25.0 as of
  the review's required fix 1** (was 80 at this section's own original writing; see root
  `CLAUDE.md`'s own standing warning on checking the *rendered* `defaults.toml`, not this line) —
  compared against ground speed (`measured_ground_speed`, mirroring `fc_est_v_g`), not IAS; still
  speaks on a genuine low-speed rising edge, silent on an unknown ground speed.

### Decisions Requiring User Input

None — U21's revision, the sane-values bound, and the controllability-first priority are all the
user's own direction, given directly to the debugger mid-task (see `debug-2026-11-29.md`). The one
open item is named there as a question, not decided here: whether a full yaw-coupled regression
(collective capped + a developing sideslip, the counterpart to `_SORTIE_TWO_REPLAY_DRIVER`) is
worth building as a follow-up, since this pass only showed collective/torque stays small while
capped, not that the yaw channel itself was driven and stayed controlled. **Fix round
2026-11-29**: minted as `[[BL-B145]]` (`body-layer/ROADMAP/BL-B145.md`) rather than left as a
dropped, untracked deferral — the existing toy-plant harness has no torque-to-yaw-rate coupling
plant to build the regression against without new modelling work.

**Fix round 2026-11-29, continued (two more questions answered mid-task, same day):**

1. **The speed-up trigger's widening past "no height to spare"** (plan-aligner's own alignment.md
   Finding B) — answered "(a)": restore the 2026-11-28 order. See "Section C (speed-up) is not
   gated behind `terrain_binding`/`floor_binding`" above, its own `Superseded 2026-11-29` note.
2. **The SAU hand-back channel-on presses' readback-timeout exposure** (open item 1 above) —
   answered "yes," scoped to H/K/T on only, `p_spuu_power` explicitly excluded.


## Sortie 3 fixes (2026-11-29)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; "floor", "collective", "pedal", "terrain" and "SAU" below are simulated Mi-24P systems in a
game, nothing here touches real hardware. Debug report:
`plans/flight-lift-vector/debug-2026-11-29-s3.md`. Explore note:
`explore-notes.md`, "Pedal limit applies to climbs only; VRS by speed; SAU press-and-release
(user, 2026-11-29)" — the user's own answers are the spec. Branch `feature/bl16-lift-vector-law`,
tip `bd4e00e9` (sortie 3's own flown code).

**Item 1 — the pedal-margin climb limit is commanded-climb-only, and graded only near the stop.**
Supersedes the "graded by pedal margin on every upward demand" text above (marked there). A new
persistent flag, `state.climb_commanded` (set in `law_apply_goal` on a new `alt_m`, cleared by
`law_update` once `in_band_altitude`), scopes the limit to the plain shaper's own positive demand
while an actual commanded climb toward a higher goal is in progress — altitude hold, sink arrest
under an unchanged goal, floor/terrain/routine-terrain protection and the pedal-ceiling ease all
keep full authority unconditionally. The scaling itself (`climb_pedal_scale`) is 1.0 (no
reduction) until the remaining pedal margin enters `pedal_climb_margin_band_frac` (0.1, new), then
ramps linearly to 0 exactly at the stop — no longer linear from zero pedal. Also: `pedal_capped_
low_speed` only pulls `h_ref` down to measured height while `state.climb_commanded` is true (the
wind-up guard this was always for) — under a plain hold it no longer erases the hold error every
frame, which is what let sortie 3's C1 sink continuously with no recovery ever demanded.

**Item 2 — a second speed-up trigger, "cannot hold altitude," fires at any height.** Additive to
the pre-existing height-margin trigger. "Cannot hold altitude" is read concretely: an established
sink (`sink_now > 0`), the collective already fully committed (`collective_was_capped`), and the
pedal genuinely pinned (`pedal_margin_frac <= pedal_truly_pinned_margin_frac`, 0.02 — tighter than
item 1's own graded band). All three together push `v_ref` to the recovery speed regardless of
height, for translational lift — the same floor the existing trigger uses.

**Item 3 — VRS descent limit, two-tier, keyed on IAS.** User, verbatim: *"vortex ring protection
on airspeed"* (confirming the keying, not ground speed) and *"4 m/s should be safe down to 25
km/h, 2 m/s between 0-25 km/h. You can make it a gradual transition."* Two new wire fields,
`vrs_tight_ias_kmh` (25.0) and `vrs_tight_max_descent_mps` (2.0), alongside the existing
`vrs_ias_threshold_kmh`/`vrs_max_descent_mps`: unchanged (4.0) down to 25 km/h, then a linear taper
to 2.0 at zero IAS. The IAS reading itself (`measured.ias_mps`) is now checked with `law_is_finite`
(NaN and ±inf) plus a non-negative floor, not only the old hand-rolled NaN check — "sane values,
always" applied to the one input a safety cap now reads directly.

**Item 4 — SAU momentary buttons: press, hold 0.5 s, release, once, no repeats.** The effector
engine was writing only `performClickableAction(cmd, 1.0)` — a press with no release — on a
momentary button (`default_square_button`). The held-down arg then read back as "already
pressed," which the debug pass had misdiagnosed as a readback timeout; the 60 s `SAU_TAKEOVER_
RETRY_WINDOW_S` re-fire mechanism built against that misdiagnosis is **removed outright** (`body.py`),
since it would now only ever repeat the whole press sequence against a trigger that already
completed reliably. The real fix is in the sequence files themselves (`controls-to-petrovich.md`,
`controls-to-player.md`): each momentary channel is now a press row, a `wait_s(0.5)` row and a
release row — the existing `WaitRow`/`SwitchRow` sequence-engine machinery, the same production
mechanism the "launch" voice command's own press-and-release demonstrated the shape of, not a new
thread-based mechanism. `blind_write` stays set on every one of the eight momentary entries
(H/K/T/B off, H/K/T on) — still needed for a genuine readback failure (not the misdiagnosed case),
where an unknown readback would otherwise skip the row outright.

### Tests (added this pass; full list in `debug-2026-11-29-s3.md`)

- `TestSortie3C1AltitudeHoldFullAuthority` (aircraft-layer): a plain altitude hold at 30 km/h with
  the pedal at 0.62/0.678 (inside the old linear band, outside the new graded one, and never a
  commanded climb) arrests an induced sink and recovers to the goal — shown red on the pre-fix
  universal scaling (ends ~81 m instead of recovering to 200 m), green after.
- `TestPedalLowSpeedGradedClimb`/`TestAltitudeCannotBeHeldSpeedsUpAtAnyHeight` (aircraft-layer):
  the climb-only scope (`climb_commanded` on/off), the graded-near-the-stop band, and the new
  "truly pinned + sinking + collective capped" speed-up trigger, each isolated.
- `TestVrsDescentCapTwoTier` (aircraft-layer): the 25 km/h boundary (still 4 m/s), zero IAS (2
  m/s), the midpoint (3 m/s, confirming the transition is linear not a second step) — shown red on
  the pre-fix single-tier cap, green after.
- `test_momentary_sau_button_is_pressed_then_released_once_no_repeats` (body-layer): press lands
  immediately, release only after the 0.5 s hold (sim time), and the run never repeats either
  write on later polls.
- Updated: `test_shipped_controls_to_petrovich_sequence_turns_every_sau_channel_off`/`..._player_
  sequence_targets_the_sau_channels` now assert the press/wait/release row shape rather than one
  row per channel.
- Removed (premise retired along with the mechanism): the three `sau_takeover_retry_until_sim`
  retry-window tests in `test_body.py`.

### Decisions Requiring User Input

None — items 1–4 are the user's own direction, given directly in `explore-notes.md`'s own
section. Open question carried forward, not decided here: whether the SAU channel-on hand-back
presses (`controls-to-player.md`) should also get `blind_write` revisited now that a release
exists (not asked; flagging only).

## BL-B146 — right-break wobble, and BL-B145 closed (2026-11-30)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; "pitch", "bank", "collective", "pedal" and "torque" below are simulated Mi-24P systems in a
game, nothing here touches real hardware.

**BL-B146 (pitch/bank wobble).** User, 2026-11-30, verbatim: *"Bank overshoot in a break is
acceptable, it was not that significant. Wobble (especially pitch, but also bank) must be
fixed."* So `break_max_bank_deg`/the turn-rate demand are UNCHANGED (no cap/retune) — this item is
the oscillation alone.

Root cause, found from `logs-2026-11-29/s4-break-*` (right break, t=45.2): `law_update`'s
anti-windup gate (section H) shared ONE combined condition across both trim integrators —
`phi_i` (bank) and `theta_i` (pitch) both froze whenever EITHER axis's own attitude error passed
`trim_hold_attitude_err_deg` (10°). A break deliberately drives `phi_d` fast, so `|phi_d − bank|`
routinely exceeds 10° for seconds at a time during roll-in/roll-out — and that alone froze
`theta_i`, even when the pitch error itself was under a degree. Confirmed directly in the trace:
`theta_i` sat pinned at a single value for 1–2 s stretches repeatedly through the whole break
(e.g. frozen from t=45.81 to t=47.14 while pitch error ranged 0.08°–11.69°), leaving pitch with
only the feed-forward/rate terms to hold it — matching the observed ±10° pitch swing about a
`theta_d` that itself only drifts a few degrees. Fix: each axis's trim now holds on its OWN
attitude error only (`phi_not_following`/`theta_not_following`, no longer one shared
`attitude_not_following`).

**Not closed by this alone: the right/left asymmetry** (pitch wobble ~3× larger to the right,
sink −8.3 vs −6.2 m/s). The gate bug is symmetric between directions, so it cannot be the whole
explanation. The toy-plant harness has no pitch/bank-to-torque coupling, so it cannot settle
whether a real, DCS-side torque/rotor-direction effect (the asymmetry the user's own torque fact
implies — "as collective increases, more right pedal is needed") accounts for the remainder — a
re-flown right and left break is the real check, `#needs-flight` (`body-layer/ROADMAP/BL-B146.md`).

**BL-B145 closed, off the same request.** User, 2026-11-30, verbatim: *"might want to add simple
main-rotor torque mechanism, it is an essential part of helicopter flight controlling after
all."* Added a shared toy-plant mechanism (`aircraft-layer/tests/test_flight_control_law.py`,
`_TORQUE_COUPLING_LUA`): collective (`u_c`, up) drives a left yaw reaction, the right pedal
(tail-rotor thrust) counters it, bounded by the real learned pedal ceiling the plant already
clamps against — "more right pedal as collective rises" (user, 2026-11-20). A small lateral/roll
side effect from tail-rotor thrust is included (`K_TAIL_ROLL`), default 0, unexercised by any
test. First cut, unmeasured against a real torque-vs-collective curve (none exists) — qualitatively
right-shaped only. Used to close `BL-B145`'s own open item (a yaw-coupled regression for the
controllability-first mechanism): low and slow, pedal held near the cap, a commanded climb far
above the entry height — collective stays small, and the real torque it now drives keeps yaw rate
well short of a departure, the physical pedal never exceeds its own stop.

**Consolidation flagged, not done.** This project's toy plants already carry two older, ad hoc
torque stand-ins — `_SORTIE_TWO_REPLAY_DRIVER`'s own time-ramped `disturbance_accel` (never
collective-driven) and the ball-only `k_yaw_from_collective_rate` coupling in
`TestAmendmentProductionValuesTogether` — each backing an already-measured, passing test with
numbers tied to its own plant. Migrating either to the new shared mechanism would change those
tests' own numbers; left as follow-up rather than attempted in this pass.

### Tests

- `TestAntiWindupGatesAreNotSharedAcrossAxes` (aircraft-layer): a large, deliberately unrelated
  bank error no longer freezes the pitch trim — shown red on the pre-fix shared gate, green after.
- `TestTorqueCoupledControllabilityFirst` (aircraft-layer): closes `BL-B145` — see above.

### Decisions Requiring User Input

None for this section — the scope narrowing (bank overshoot acceptable, oscillation is the fix)
and the torque-mechanism request are both the user's own direction, given directly mid-task. The
right/left asymmetry is named as an open item above, not decided here — `#needs-flight`.

> **Superseded in part 2026-11-30 — see "Fly it like the pilot (2026-11-30)" below.** Sortie 6
> (flown with this gate split) still rang ±13° in pitch in a right break at 224 km/h, and `theta_i`
> barely moved through it (0.16 → 0.08). The gate split stays — it is a correct fix in its own
> right — but it was not the wobble's cause. The wobble is the break's collective chasing measured
> vertical acceleration through the aircraft's collective → pitch coupling; the fix is the
> set-and-hold break collective below. The "toy plant has no torque-to-pitch/collective coupling"
> gap named above is closed there too (section D).


## Fly it like the pilot (2026-11-30)

**Revised 2026-11-30 after sortie 10** (the user's second hand-flown reference,
`aircraft-layer/research/2026-11-30-pilot-reference-technique.md`), before review or build. What
changed against the first version (`c12818f7`, plus the main loop's addendum `d0f716cb`):
(1) the break drop also shrinks with the height to spare at entry, folded into the one release
fraction, so a low-altitude break is the ordinary height-holding turn (U32); (2) the one-way
collective rule is folded into A with a concrete window; (3) a non-break heading change is proven
never to pick up break behaviour; (4) the collective → pedal coefficient is 0.35 through all
forward flight, blended by `λ` to 0.6 at hover, and the two `collective_coupling_*_kmh`
breakpoints are gone; (5) a speed-driven anti-torque pedal feed-forward is added (U30 answered by
measurement; LV-3's *"no speed-scheduled pedal trim"* superseded); (6) a vertical feed-forward
gives the collective the pilot's kick-then-settle shape (new item 4), with the vertical reference's
acceleration cap at speed put to the user (U31); (7) every schedule, test and card block spans
200–280 km/h; (8) the toy plant takes sortie 10's numbers; (9) the card is rewritten; (10) the
sortie-10 hover inputs are used as guidelines and test expectations for hover trim, hover heading
turns and drift hold (new section F, user direction) — the hover law already matches them, so no
hover constant changes, but tests and a card block now check against them.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; "break", "collective", "stick", "pedal", "torque" and "sink" below are simulated Mi-24P
systems in a game, nothing here touches real hardware.

**Sources.** `explore-notes.md`, "Fly it like the pilot: break collective, collective coupling, yaw
while slowing (2026-11-30)" and "Break-turn answers and combat speed" — the user's words and the
three proposals, all confirmed (verbatim *"Yes for this. I'll get you slow flight logs, me hand
flying, in a moment."*, at `497ea816`). `docs/acceptance/2026-11-30-sortie-feedback.md`, sorties
6–10; sorties 9 and 10 are the user's hand-flown references, SAU off. The investigator's sortie-10
reading (above). `debug-2026-11-30-s7.md` defect 2 (the forward-flight yaw gap).
`debug-2026-11-30-vertical-overshoot.md` (the `w_ref` braking-distance ceiling, already on the
branch at `236a31a7`). `body-layer/ROADMAP/BL-B146.md`.

**Speed bands, from the user (sortie 10, verbatim):** *"Normal speed is >=200 km/h. Fast cruise
about 280 km/h. 100-200 km/h is mostly when intentionally flying slower to observe what is ahead"*;
breaks *"normally flown when breaking off an attack run, therefore at higher speeds >= 200 km/h.
Possibly at slower speeds as well, but not below 100 km/h."* **Out of scope:** approaches and
landings (*"Petrovich need not fly approaches or landings"*, user correction), and the escape
acceleration after a break (*"let's not build that"*).

**Goal.** Make Petrovich move the collective the way the pilot does, and move stick and pedal with
it. Four changes. (1) In a break, set the collective low and hold it, by as much as the height to
spare allows. (2) Whenever the collective moves at speed, move stick and pedal with it. (3) While
slowing, feed right pedal in with the falling speed and hold the nose with the feet. (4) In a
climb or descent at speed, kick the collective toward where the new vertical speed needs it, then
settle.

**No goal check on file for this amendment.** The latest goal checks in `alignment.md` are the
LV-2 rework and low-speed yaw ones. The explore sections and the user's confirmation stand in for
the "why". Plan-aligner should trace against those two goal checks' break and yaw expectations
(BE1–BE8, E1–E12), which this amendment changes in mechanism, not intent, and against the user's
sortie-8 complaint for item 4 (*"collective response is very very slow leading to significant
overshoot and oscillating correction"*).

### What reading the code and the traces turned up (step 3a), before designing

1. **"Released" never meant "leave the collective alone".** LV-2 rework D.2 blends `a_u_d` to 0
   by `break_release`. The collective law still runs `c_dot = k_collective × (a_u_d − a_u)`, so
   with `a_u_d = 0` it **holds the vertical acceleration at zero**. At 224 km/h `a_u` swings with
   pitch (1° ≈ 1 m/s of vertical speed, sortie 6), and pitch follows collective ~1.4 s later: the
   sortie-6 loop (collective 0 ↔ 0.5, pitch ±13°, period ~4.5 s). On top, `u_c_ff = k_lift_ff ×
   (n_d − 1)` adds collective for the bank, and `n_d` follows `a_r_d = v × r_d`, which swings with
   the heading-track term. The pilot does neither (sorties 9 and 10).
2. **`break_collective_drop_frac` 0.25 is half of what the user asked.** It is applied in command
   units (`u_c` spans −1..+1, 2.0 = full travel), so 0.25 is 12.5 % of travel. The user's 20–30 %
   is 0.4–0.6.
3. **Sortie 10 measures both ends of "the drop shrinks as the height left shrinks"** (research
   note §1, 8 breaks). Alt-to-spare breaks (L1, R5, L10, R11) lower the collective by 0.26–0.61
   and accept 6–20 m/s of sink. Low-altitude breaks raise it or barely touch it (R2 −0.11 → +0.53,
   L6 flat, R7 −0.19) and sink only 2.5–4 m/s. **Zero re-dips in 7 of 8**, including R11 (62°
   bank, −20.6 m/s): held flat, then one continuous raise at roll-out. The alt-to-spare drops land
   on the schedule below (L1 0.26 at 150 km/h against 0.275; R5 0.61 at ~210–225 against 0.55).
4. **Break and normal turn are different techniques** (research note §6). Normal turns L20/R23
   (33–46° bank) hold the collective within 0.02 or drift it slowly over 25 s, with no sink (L20
   `v_u` within ±0.5 m/s). Even the mildest break moved it ~0.19 and sank several m/s. In the law
   a break exists only when the goal carries `turn_rate_deg_s` (`law_apply_goal`, the branch that
   snapshots `break_entry_h_m`); a plain heading goal, `goal.turn` and `bank_hold_deg` never do.
5. **The existing pedal feed-forward has the right shape.** `k_pedal_from_collective_rate ×
   u_c_rate × rotor_dir` is integrated into `t_y`, so it moves the pedal by `k × Δu_c`, keyed on the
   *applied* `u_c_rate` (after every guard). It is read twice: `d_t_y` and the `pedal_hover_ref`
   nudge. Its 0.6 came from one LV-1 climb, speed unrecorded. Sortie 9 measures 0.35–0.36 at
   205–240 km/h in both directions; sortie 10 gives 0.32–0.39 at 193–213 km/h and, over the whole
   214 → 10 km/h slow-down, a regression coefficient of **0.354** (R² 0.91) once speed is a
   separate term.
6. **There is a separate speed term in the pilot's feet** (research note §3): `pedal_law = 0.354·u_c
   − 0.00228·vg_kmh + 0.280`, R² 0.91 — **+0.23 right pedal per 100 km/h lost, independent of the
   collective**. Sortie 7 (Petrovich slowing 105 → 54 km/h) needed ~0.76 more right pedal and got
   it ~15 s late; the regression explains ~0.22 of that, the rest is the left yaw and false drift
   of finding 8, which item 3(b) addresses.
7. **There is no stick term at all.** Sortie 9: accelerating at ~207 km/h, collective +0.97 with
   stick −0.3 (forward) at the same moment; break roll-in/roll-out 0.4–0.5 per unit (includes the
   pull, an upper bound). Sortie 10's stick numbers are confounded by re-trimming in sustained
   climbs (−0.27 to +0.15) and do not move this. Collective → pitch is ~3× stronger at 227 km/h than
   at 150 (sortie 9 probes); linear in speed that is ~1.45× the 227 value at 280.
8. **The drift hold made the left yaw worse** (sortie 7): bank went **left** to −8° while `r_d`
   asked +6.7 °/s right. With λ at 0.4–0.6, `(1 − λ) × k_drift_hold × (−v_g_r)` read the nose
   yawed left of the track as a sideways drift and banked against it. Holding the nose (item 3)
   removes the false drift; the drift hold is not changed.
9. **The collective's shape in a climb at speed is kick-then-settle, and the law has neither half**
   (research note §2, §5, and the 1-s series from `rows.pkl` at T+12:15, 204 km/h). Collective
   0.34 → 0.92 in ~4 s, vertical speed 0.6 → 9.1 m/s in 5 s (vertical acceleration 2.5–2.7 m/s² at
   the start); then the collective **held flat at 0.93 for 17 s**; level-off 0.93 → −0.08 in ~5 s
   (decelerating 1.4–2.8 m/s²), no overshoot. Over the climb, `u_c − trim ≈ 0.09 × (w + 1 s × ẇ)`
   within ~0.08: a first-order lag of ~1 s with ~0.09 collective per m/s. Descending at 202 km/h
   (T+12:55) the same shape at ~0.036 per m/s (−0.42 for −11.7 m/s). Petrovich's collective moves
   only through `k_collective × (a_u_d − a_u)` (0.08 per m/s² of error, ~0.05–0.1/s), and the
   existing acceleration path through `k_lift_ff × (n_d − 1)` is ~0.005 per m/s² (`k_lift_ff` 0.05
   divided by g) — sized for the bank's `1/cos`, ~20× too small for a climb. And the vertical
   reference itself is capped at `alt_accel_cap_mps2` = 1.0 m/s², so it needs ~9 s to reach the
   pilot's 9 m/s; the pilot needed ~5. The overshoot fix on the branch stopped the reference
   winding up; it did not change either of these.
10. **`aoss` is not used anywhere below.** It read 21° in steady straight flight with the ball
    centred (sortie 7). User: not trustworthy.
11. **Hover data from sortie 10 is a guideline for the inputs, not for the gains** (research note
    §4a, smoothed 4 s means). User, verbatim: *"I think that my hover data could be valueble
    information for what control inputs are needed to maintain hover, as well as how I fly the hover
    heading turns. My control inputs are a bit erratic that is true, but they do present a guideline
    of what is needed, even if it should be smoother (as it is with SAU) when Petrovich flies."*
    Trim: collective ~0.5, right pedal ~0.5, stick ~0.35 aft / ~0.3 right, nose +3…+6°, wings level.
    Hover turns: pedal only, collective held, bank within ~2°, ±0.1 pedal from trim for 5–10 °/s.
    Translations: ~5–10° bank for ~5 m/s sideways; ~+2–4° nose-up and ~0.15 aft stick for ~4–6 m/s
    backward. Slowing 100 → 30 km/h: collective +0.67, pedal +0.56. Leaving hover: collective to
    ~0.85, nose −6…−14°, pedal **rising** 0.37 → 0.54. Loop gains and damping stay unsized (SAU off,
    the inputs oscillate at a few seconds). Section F compares these with the law.
12. **Constants checked (widened rule).** Grepped `flight_profile.lua` and `flight_control.lua` for
    collective, pedal, yaw, break, vertical-reference and speed-band constants. Reused:
    `break_collective_drop_frac` and its speed schedule, `break_release` and its band/lead,
    `limits.break_max_height_loss_m` and `f_eff` (for the height scale), `k_pedal_from_collective_
    rate`, `lambda_hover_kmh`/`lambda_forward_kmh` (the pedal blend), `k_yaw_rate_i`,
    `k_yaw_damp`/`yaw_damp_max`, `turn_settle_deg_s`, `t_roll`, `alt_accel_cap_mps2`,
    `schedule_full_speed_kmh`, `state.measured_ias_kmh`, `a_ref_is_plain_shaper`, and the power
    governor's own `collective_was_capped`/`_floored`. New: the stick coefficient and its
    breakpoints, the forward-flight pedal coefficient, the speed-pedal coefficient, the yaw-hold
    band edges, the vertical feed-forward's three coefficients, its bounds and rate, and the
    vertical cap at speed. No existing constant governs any of the new ones.

### Design Overview (diagrams)

**Item 1 — collective in a break, before and after.**

```mermaid
flowchart LR
  subgraph BEFORE["Before (sortie 6)"]
    B1["bank goes in"] --> B2["u_c_ff = k_lift_ff*(n_d-1)<br/>collective UP for the bank"]
    B3["a_u_d released to 0"] --> B4["c_dot = k_c*(0 - a_u)<br/>integrator chases measured a_u"]
    B2 --> B5["collective"]
    B4 --> B5
    B5 -->|"~1.4 s"| B6["nose up / down<br/>(collective->pitch coupling)"]
    B6 -->|"1 deg ~ 1 m/s at 224 km/h"| B7["sink swings -> a_u swings"]
    B7 --> B4
  end
  subgraph AFTER["After"]
    A0["height to spare at entry<br/>s_h = (h_entry - F_eff) / 100 m, 0..1"] --> AR
    AM["margin to the break floor now<br/>(existing band + sink lead)"] --> AR["w_hold = break_release * s_h<br/>(ONE release fraction)"]
    A1["break commanded:<br/>snapshot u_c_entry"] --> A2["u_c_hold = u_c_entry - drop(entry IAS) * s_turn<br/>s_turn = |r_ref| / break rate ceiling"]
    A2 --> A3["candidate = w_hold * u_c_hold<br/>+ (1 - w_hold) * ordinary height-holding law"]
    AR --> A3
    A3 --> OW["one-way window: after s_turn peaks,<br/>until roll-out, collective may only rise"]
    A4["terrain / floor / pedal binding"] -->|"w_hold = 0, window off"| A3
    A5["RPM warning, blade stall,<br/>engine schedule, travel"] -->|"rank 1: still cap / may lower"| OW
    OW --> UC["collective"]
  end
```

Nothing in the held share reads `a_u`, pitch or sink, so the loop through the aircraft is cut.
With height to spare (`s_h = 1`) the collective goes down as the roll-in's shaped turn rate builds,
stays, and comes back to `u_c_entry` as the turn rate winds down. Low (`s_h → 0`), the break is the
ordinary height-holding turn at the break's rate: the collective comes **up** for the bank, as R2
did, and the one-way window stops it ringing.

**Item 1 — break phases, with who wins.**

```mermaid
stateDiagram-v2
  [*] --> ENTRY: break goal (body-layer) -- snapshot u_c_entry, h, IAS
  ENTRY --> ROLLIN: r_ref builds (s_turn rises) -- drop goes in, scaled by s_h
  ROLLIN --> HELD: s_turn peaks -- one-way window opens
  HELD --> HELD: collective held (or rises), nose dips once, sink accepted
  HELD --> RECOVERING: margin to floor shrinks (break_release falls)
  RECOVERING --> HELD: margin back (collective stays where it rose to)
  HELD --> ROLLOUT: s_turn falls -- window closes, collective back to u_c_entry
  RECOVERING --> ROLLOUT
  ROLLOUT --> ORDINARY: heading in band -- break clears, goal = height reached
  HELD --> PROTECT: terrain / floor / pedal binding
  RECOVERING --> PROTECT
  PROTECT --> ORDINARY: ordinary law, full authority, unclamped
  note right of HELD: low entry (s_h ~ 0) -- HELD is the ordinary height-holding turn
  note right of PROTECT: rank 1 limits (RPM, stall, travel) cap every state
```

**Item 1 — what decides the collective in a break, by entry height** (at ≥ 220 km/h, `f_eff` = 50 m,
budget 100 m; the drop is 0.55 there, half that at ≤ 150 km/h).

| entry AGL | `s_h` | at roll-in | sink accepted (sortie 10) |
|---|---|---|---|
| ≥ 150 m | 1.0 | full drop, held | 6–20 m/s (L1, R5, L10, R11) |
| ~100 m | 0.5 | about half the drop | between |
| ~80 m | 0.3 | small drop (≈ R7's 0.19) | 3–4 m/s (R7) |
| ≤ ~55 m | ~0 | collective **up** for the bank, height held | 2.5–4 m/s (R2, L6) |

**Item 2 and 3(a) — collective and speed → stick and pedal feed-forward (all regimes).**

```mermaid
flowchart LR
  U["applied u_c_rate<br/>(after every guard, any cause:<br/>break drop, climb kick (item 4),<br/>speed change, recovery)"] --> P["pedal: k_ped(lambda) * u_c_rate * rotor_dir<br/>0.35 at lambda=1 (≥ 80 km/h, sorties 9, 10)<br/>0.6 at lambda=0 (hover, LV-1, unchanged)"]
  U --> S["stick: -k_stick(IAS) * u_c_rate<br/>0 below 120, 0.3 at 210, cap 0.4 (≥ 240, so also 280)"]
  V["speed change, per frame<br/>v_m = lambda*IAS + (1-lambda)*ground speed"] --> SP["pedal: -0.0023 * dv_m/dt * rotor_dir<br/>+0.23 right per 100 km/h lost (sortie 10)"]
  U -. "not built (trigger on card)" .-> R["roll: lagged ~1 s"]
  P --> TY["t_y integrator (pedal)<br/>ball / yaw loops trim the rest"]
  SP --> TY
  S --> TP["t_p integrator (stick)<br/>attitude loop trims the rest"]
  P --> HR["pedal_hover_ref nudge<br/>(same helper, same value)"]
  SP --> HR
```

**Item 3 — pedal channel while slowing, before and after.**

```mermaid
flowchart TB
  subgraph PEDAL["d_t_y (pedal integrator)"]
    BALL["lambda * k_ball * ball<br/>(ball blind here)"]
    YAW["w_yaw * k_yaw_rate_i * (-yaw_e)<br/>yaw_e = psi_dot - rate the bank explains<br/>integrated = P on unexplained heading = 'hold the nose'"]
    FF["collective FF (item 2) = 'pedal in with the collective'"]
    SPD["speed FF (item 3a) = 'pedal in as the speed falls'<br/>before the nose moves"]
  end
  W0["before: w_yaw = 1 - lambda<br/>0 above 80 km/h, ~0.5 at 55"] -.-> YAW
  W1["after: w_yaw = (1-lambda) + lambda * band(IAS) * holding<br/>band = 1 below 100 km/h, 0 above 130<br/>holding = no commanded heading change, no turn/held bank/break"] --> YAW
  BANK["heading -> bank loop (unchanged)<br/>owns the track"] -->|"bank-implied rate is 'explained':<br/>pedal never counters it"| YAW
```

**Item 4 — the collective in a climb at speed, before and after.**

```mermaid
flowchart LR
  subgraph NOW["Before"]
    N1["climb goal"] --> N2["w_ref ramps at 1.0 m/s^2<br/>(~9 s to 9 m/s)"]
    N2 --> N3["a_u_d error"] --> N4["c_dot = 0.08 * error<br/>collective creeps 0.05-0.1/s"]
  end
  subgraph AFTER4["After"]
    G1["climb goal"] --> G2["w_ref ramps at the cap<br/>(U31: 2.0 m/s^2 at ≥ 200 km/h)"]
    G2 --> G3["target = lambda * (k_w * w_ref + k_a * a_ref)<br/>k_w 0.09 up / 0.036 down per m/s, k_a 0.09 per m/s^2<br/>clamped -0.5..+1.0"]
    G3 --> G4["follower moves at ≤ 0.8/s<br/≥ the kick"]
    G4 -->|"its change, only while the routine shaper flies<br/>(no binding, no break, governor not clamping)"| G5["collective"]
    G6["c_dot integrator (unchanged)"] -->|"trims the rest = the settle"| G5
    G5 --> G7["stick / pedal FF follow (item 2)"]
  end
```

Expected shape at 200 km/h, climb 100 m (with U31 yes): kick of ~0.2–0.3 in the first ~0.4 s,
collective near the climb value (~+0.8 above trim at ~9 m/s) by ~5 s, held while climbing,
level-off back to trim in ~5 s with no overshoot — the pilot's T+12:15 trace.

**Speed bands and which mechanism acts where.**

```mermaid
flowchart LR
  H["0-25 km/h<br/>hover (lambda = 0)<br/>hover law unchanged, checked vs pilot trim/turns (F)<br/>pedal coeff 0.6, no vertical FF"] --> T["25-80<br/>transition (lambda blends)<br/>pedal 0.6 -> 0.35, vertical FF fades in"]
  T --> SL["80-130<br/>slow flight<br/>yaw hold full below 100, fades to 130"]
  SL --> OB["130-200<br/>deliberate slow observation<br/>breaks possible (≥ 100), drop about half at ≤ 150"]
  OB --> NO["200-280<br/>normal / fast cruise<br/>breaks, full drop at ≥ 220, vertical cap 2.0 (U31)"]
  SP2["speed pedal FF: every band where speed changes"] -.-> T
  SP2 -.-> NO
```

**Ownership (unchanged boundaries).** Body-layer decides *that* a break, climb, speed or heading
happens (goals on the wire). Aircraft-layer `flight_control.lua` owns every number in this
amendment: the entry snapshot, the height scale, the hold, the one-way window, the feed-forwards,
the yaw-hold weight. `flight_profile.lua` holds every constant. No new wire field, no body-layer
change.

### A. Set-and-hold break collective (item 1)

> **REVISED 2026-12-03** ("BL-B150 — fast breaks", Stage 3, below): set-and-hold stays. The fixed
> 100 m budget (Decision 29, U32) becomes one third of the entry height with a firm 100 m ground
> clearance; the release fade and the sink-driven bank ease are replaced.

The user, verbatim (`explore-notes.md`, "Break-turn answers and combat speed"): *"when I fly I
lower it, leave it and then bring back when leveling off. If need be, I may raise it during the
break turn to avoid sinking too much, but I don't oscillate it."* and *"200-250 km/h range is
normal in combat flight."* (The main loop's addendum `d0f716cb` carried these; folded in here.)

- **Snapshot at entry.** New state field `break_entry_u_c`, set from `state.u_c` in
  `law_apply_goal` in the same branch, on the same condition, as `break_entry_h_m`/
  `break_entry_ias_kmh` (`goal.turn_rate_deg_s ~= nil`). **A break commanded while a break is
  already active carries `break_entry_u_c` forward**, because `state.u_c` is already lowered then
  and re-snapshotting it would stack a second drop. (`break_entry_h_m` re-snapshots today; not
  changed here — it makes the height scale below shrink on a re-break, which is the right way.)
- **Drop by speed.** `break_drop` keeps its formula (entry IAS speed schedule). Profile changes:
  `break_collective_drop_frac` 0.25 → **0.55** (sortie 9 mean; sortie 10's R5 0.61; inside the
  user's 20–30 % of travel = 0.4–0.6); `break_drop_speed_high_kmh` 180 → **220** (sortie 9 entries
  222–229). `break_drop_speed_low_kmh` 110 and `break_drop_speed_scale_min` 0.5 are unchanged (user:
  *"about half"* at 100–120 km/h; sortie 10's L1 0.26 at 150). Result: 0.275 at ≤ 150 km/h, 0.40
  at 190, 0.55 from 220 through 280. The comment is corrected to say "command units, 2.0 = full
  travel".
- **Height to spare at entry — the drop shrinks with it (new, sortie 10 finding 3).**
  `s_h = clamp((break_entry_h_m − f_eff) / limits.break_max_height_loss_m, 0, 1)`, derived every
  frame (never stored) in the same height frame `break_floor` already uses. **It multiplies
  `break_release`** — `break_release = clamp(height_margin_m / effective_band_m, 0, 1) × s_h` — so
  there is still **one** release fraction, read by every existing reader: the hold weight below,
  D.2's `a_u_d` blend, the shortfall routing and `recovery_phi_scale`. Full drop needs the whole
  100 m budget above the 50 m floor (entry ≥ 150 m AGL); at ~80 m it is ~0.3, at ~55 m ~0 (U32).
  At `s_h = 0` the break is BE7's case from the first frame: the ordinary height-holding turn at the
  break's rate, collective up for the bank, bank eased by the shortfall if the collective cannot
  hold height (*"more collective, slower turn. Not hitting the ground is priority."*). **Why this
  and not only the existing margin:** `break_release` alone is ~1 until the last 30–48 m above the
  budget floor, so an 80 m entry would take the full drop and then catch it — dive then catch, the
  opposite of the pilot's low-altitude breaks (sink 2.5–4 m/s from the start). Non-finite
  `break_entry_h_m` or a non-positive `break_max_height_loss_m` → `s_h = 0` (the safe side: no drop,
  height held), never a plausible default.
- **Shape over the turn.** `s_turn = clamp(|r_ref| / break_rate_ceiling, 0, 1)`. `r_ref` is the
  break shaper's own critically-damped reference and `break_rate_ceiling` the ceiling the heading
  step already computes. It ramps in over ~`t_roll` (2 s) and winds down as the heading goal nears,
  and never reads measured bank or heading error, so the sortie-6 swing in `r_d`/`phi_d` cannot
  reach the collective. `u_c_hold = clamp(u_c_entry − break_drop × s_turn, −1, 1)`. The pilot's
  drop took 0.5–3 s (sortie 9) and peaked 4.6–10.8 s after roll-in (sortie 10).
- **Hold weight.** `w_hold = break_release` (now including `s_h`), and **0 whenever
  `terrain_binding`, `floor_binding` or `pedal_binding`** (rank 1 and 2 before the routine
  manoeuvre). The collective candidate becomes `w_hold × u_c_hold + (1 − w_hold) × (ordinary
  candidate)`. The ordinary candidate is today's (`u_c_ff_total + u_c_i + c_dot_nominal × dt`, with
  D.2's blended `a_u_d`), so at `w_hold = 0` the collective law is **bit-identical to today**. At
  `w_hold = 1` neither the integrator nor the lift feed-forward contributes. `u_c_i` is still backed
  out of the applied `u_c` every frame, so it never winds up and every hand-over is bumpless.
- **One-way in the turn (the user's "I don't oscillate it").** New state field
  `break_s_turn_peak`, the largest `s_turn` seen in this break. The **window** is open while
  `is_break and break_s_turn_peak ≥ 0.95 and s_turn ≥ break_s_turn_peak − 0.02` — after the roll-in
  has peaked and before the roll-out has started. (Two shape thresholds on a smooth shaper
  reference, literals with a comment, not behaviour constants. A break too short for `r_ref` to
  reach 0.95 of its ceiling has no hold phase and no window.) In the window, a negative candidate
  rate is clamped to 0 **immediately after `u_c_rate_nominal`, before the guard chain**, so:
  - rank 1 still lowers: the RPM-warning ease (`collective_ease_rate_near_rpm_warning`) and the
    blade-stall cap act after the clamp, unchanged;
  - rank 2 is never clamped: any of `terrain_binding`/`floor_binding`/`pedal_binding` closes the
    window (and zeroes `w_hold`), so the ordinary law runs unclamped;
  - the clamp adds no shortfall (`max(0, nominal − rate)` with nominal < 0 and rate 0 is 0).

  So mid-turn the collective may **rise** (the `(1 − w_hold)` share arresting a sink as the margin
  shrinks, or a low break holding height) but cannot come back down until roll-out: one-way, as
  measured in 7 of 8 sortie-10 breaks. The last ≤ 5 % of the drop (≤ 0.03) can fall inside the
  window and be held back; that is inside the hold test's 0.05 tolerance. In a low break the window
  can hold a slight climb in the turn; that errs to the safe side.
- **Every guard still applies** to the blended rate: RPM-warning ease, blade-stall cap, the
  engine-RPM schedule, the ±1 anti-windup, the output rate limit. The shortfall routing
  (`effective_shortfall = shortfall × (1 − break_release)`) and `recovery_phi_scale` are unchanged
  in formula and now see the height scale through `break_release`.
- **Roll-out.** As `s_turn` falls the window closes and the drop comes out, so the collective
  returns toward `u_c_entry` while the bank comes off (sortie 9 back to 0.5–0.6; sortie 10 restores
  0–1.25). The break clears when the heading is in band, as today. Then the ordinary law, with
  Decision 29 REVISED's goal (height reached), arrests the remaining sink, helped by item 4's
  feed-forward. How briskly is U29.
- **D.2 stays.** `a_u_d` is still blended by `break_release` (which now includes `s_h`). It
  matters only in the `(1 − w_hold)` share: near the budget, or on a low entry, it is what holds or
  arrests the height.
- **A normal heading change never picks up any of this.** `break_entry_u_c`, `s_h`, `w_hold` and
  the window exist only when `is_break` (`rate_override_deg_s` and `break_entry_h_m` both set, which
  only a goal with `turn_rate_deg_s` does). A plain heading goal, `goal.turn` and `bank_hold_deg`
  clear `break_entry_u_c` with the other entry fields (Co-moving Fields). Tested below and flown in
  card block D.
- **Size and test across 200–280 km/h.** Every break test in this amendment runs at 200, 225, 250
  and 280 km/h entry (the user's normal band and fast cruise), plus 150. `break_drop` is flat at
  0.55 from 220 up. Near 280 the retreating-blade-stall margin (`limits.retreating_blade_stall_
  ias_kmh` − 20 km/h) is close: above it the collective may not rise, so the roll-out restore at
  ~280 depends on the speed the break bleeds (sortie 10: 10–18 km/h). The 280 test asserts the
  restore still completes, or reports that it does not.

### B. Collective → stick and pedal feed-forward (item 2)

> **REVISED 2026-12-03** ("BL-B150 — fast breaks", Stages 1 and 6, below): the stick term is
> rebuilt from the reference flights (not zero below 120 km/h, lowering treated separately, the
> stick leads the lever), and "Roll: not built" is built as Stage 6. The pedal term stands.

- **Pedal: one forward-flight coefficient, blended to hover by `λ`.** `k_ped(λ) = λ ×
  k_pedal_from_collective_rate_fast + (1 − λ) × k_pedal_from_collective_rate`, with
  `k_pedal_from_collective_rate_fast` = **0.35** (sortie 9 0.35–0.36 at 205–240 km/h; sortie 10
  0.32–0.39 at 193–213 and **0.354** over 214 → 10 km/h, R² 0.91) and `k_pedal_from_collective_rate`
  0.6 unchanged at hover (LV-1; the low-speed yaw amendment's tests are sized against it; sortie
  10's hover turns hold the collective, so they do not exercise it, and its 100 → 30 km/h
  slow-down is consistent with the blend — section F). **The previous version's `collective_coupling_slow_kmh`
  / `_fast_kmh` (100/200, a sortie-10 slot) are removed**: the regression holds 0.35 down to the
  `λ` blend, so the existing blend replaces two new breakpoints. **No double count with the speed
  term (C(a)):** the regression fitted both together and gave the collective 0.354 with speed
  separate, which is exactly the pair used; the 0.6's own speed is unrecorded, so it stays only
  where the regression has no clean data. One helper, `law_pedal_feedforward_rate(...)`, returns
  the collective part plus C(a)'s speed part and is read at **both** existing sites (`d_t_y` and the
  `pedal_hover_ref` nudge). The collective part keeps its `measured.collective_enabled` guard.
- **Stick: new term, same shape, into the pitch integrator.** `d_t_p += −k_stick(IAS) ×
  u_c_rate`, law-domain pitch positive = aft (collective up → stick forward). `k_stick(IAS) =
  k_stick_from_collective × clamp((IAS − stick_coupling_zero_kmh) / (stick_coupling_ref_kmh −
  stick_coupling_zero_kmh), 0, stick_coupling_max_scale)`. First cut: `k_stick_from_collective` =
  **0.3** at `stick_coupling_ref_kmh` = **210** (sortie 9 acceleration, the cleanest case);
  `stick_coupling_zero_kmh` = **120**, so 150 km/h gets 1/3 of the 210 value (the measured 3× pitch
  coupling 150 → 227); `stick_coupling_max_scale` = **1.33** (≤ 0.4, under sortie 9's 0.4–0.5 break
  upper bound). Added inside `d_t_p` *before* `t_p`'s anti-windup check, so a saturated stick does
  not wind up. Same `collective_enabled` guard. The attitude loop trims whatever the coupling really
  needs, so a wrong-sized feed-forward costs a slower settle, never a standing error.

  > **REVISED 2026-11-30** ("Sortie 12 design batch", section 3, below): `k_stick_from_collective`
  > 0.3 → 0.1 until measured, and the term adds nothing while it would push the nose away from its
  > target. The last sentence above was wrong: in sortie 12 the over-sized term cost an 11° pitch
  > overshoot, not only a slower settle. The pedal coefficient above also gains a second slope for
  > collective above 0 (section 4 there).
- **280 km/h and the cap.** Linear in speed, the schedule would want ~0.53 at 280 (pitch coupling
  there ~1.45× the 227 value, extrapolated). **The cap stays 0.4**: its only evidence is the
  ~225 km/h upper bound, and nothing measured above 241 km/h supports more. The 280 km/h break and
  collective-step tests (Tests, below) say whether the attitude loop covers the rest. **If, at
  280 km/h in the coupled plant, the break's pitch swing breaks the symmetry bound or the
  collective-step pitch excursion bound under the 0.4 cap, the implementer reports it with the
  numbers and does not raise the cap**; the decision goes back to the user with the card's 280
  block.
- **Why rate into the integrator and not a value overlay:** the pilot's stick and pedal stay where
  they were moved, because the new collective needs a new trim. `k × u_c_rate` into the integrator
  gives exactly `k × Δu_c`, **self-bounded by collective travel** (≤ 2k). This is not the unbounded
  rate-bias class `debug-2026-11-27.md` removed (that integrated a demand for as long as it lasted).
- **Roll: not built.** At the law's own collective rates the late left roll is a slow disturbance
  the bank loop catches. **Trigger to build it** (as a ~1 s-lagged `t_r` term of the same shape):
  card block E or F shows a bank excursion > 5° during a collective-only move. Item 4's kick makes
  the collective faster than before, so block E is where it would show. Collective down rolls
  right: in a right break the drop adds to the roll-in, in a left break it opposes it. Watch the
  right break's bank overshoot on the card.
- **Expected break asymmetry, by design:** the drop's pedal feed-forward gives ~0.19 left pedal
  (0.35 × 0.55). In a right break that subtracts from the turn's right pedal; in a left break it
  adds. Sortie 9's pilot pedal was 0.2 right (right break) against 0.7 left (left break), the same
  pattern; sortie 10's alt-to-spare left breaks peaked −0.46 to −0.58 against R5's −0.21.
- **Non-finite IAS.** `ias_kmh` is `measured.ias_mps × 3.6` with no finite check at that local
  today. The stick schedule checks `law_is_finite(ias_kmh)`; NaN/inf → **coefficient 0** (the
  "missing" path; ball, yaw and attitude loops still act), never a plausible default. `λ` is
  already derived from a checked speed; a non-finite `λ` gives the pedal coefficient 0 the same way.

### C. Hold the nose while slowing (item 3)

- **(a) Pedal in with the falling speed (new — U30 answered by sortie 10's regression).** Inside
  `law_pedal_feedforward_rate`: `−k_pedal_from_speed × (v_m_kmh − state.pedal_v_prev_kmh) / dt ×
  rotor_dir`, with `k_pedal_from_speed` = **0.0023 per km/h** (sortie 10: `b` = −0.00228, R² 0.91,
  214 → 10 km/h). Same direction as collective-up: less speed, more right pedal. Integrated into
  `t_y` like the collective term, it moves the pedal by exactly `k × Δv_m` (the per-frame
  differences telescope; no differentiated or filtered derivative, so IAS noise adds only `k ×` the
  noise, ~0.005 for 2 km/h). **Self-bounded** by the speed range: 0 → 280 km/h is 0.64 of pedal,
  and the integrator is clamped at the learnt pedal ceiling as today.
  - **Which speed signal: `v_m`, the law's own blended speed** (`λ × IAS + (1 − λ) × forward
    ground speed`, already computed every step). Anti-torque from the fin and tail rotor depends on
    the air over them, so airspeed where it is valid; near hover IAS reads unreliably and ground
    speed is what the law already uses there ("speed 0 means stopped over the ground"). The
    regression used ground speed over a 214 → 10 km/h slow-down; in that flight's wind the two
    agree well enough that the coefficient carries over. New stored field `pedal_v_prev_kmh`, seeded
    at take to the take frame's `v_m` (so the first step adds nothing).
  - **Glitch bound:** a per-step `|Δv_m|` above 10 m/s² × `dt` (≈ 1 g, beyond any level-flight
    speed change of the aircraft) counts as a glitch and adds 0. A non-finite `v_m` or
    `pedal_v_prev_kmh` adds 0 and re-seeds the previous value. Both are the "missing" path, never a
    plausible default.
  - **Supersedes LV-3 D's *"No speed-scheduled pedal trim"*** (dated note there). The user's
    direction then was *"this can be done with the control law from vertical speed and yaw"*; the
    pilot's own feet, measured, carry a separate speed term that the feedback loops can only follow
    after the nose has moved. One constant switches it off (`k_pedal_from_speed = 0`) if the user,
    reviewing the diagrams, prefers the old direction.
  - **Plus the collective part** (B) at `k_ped(λ)`.
- **(b) Hold the nose: widen the existing hover yaw-rate integral's weight; no new loop.** Today
  `d_t_y` has `(1 − λ) × k_yaw_rate_i × (−yaw_e)`. Integrated into `t_y`, that already *is* a
  proportional pedal on the heading change the bank does not explain — "hold the nose on a point
  and correct as soon as it moves" — but it is zero above 80 km/h and about half strength at 55.
  The weight becomes `w_yaw = (1 − λ) + λ × band(IAS) × holding`, where
  - `band(IAS)` = 1 at or below `yaw_hold_full_kmh` = **100** (the user's band top), falling
    linearly to 0 at `yaw_hold_off_kmh` = **130** (first cut). Above 130 the forward-flight pedal is
    today's. A non-finite IAS → `band` = 0.
  - `holding` = 1 only while the law holds a heading: `|r_ref| < turn_settle_deg_s` (the **shaper
    reference**, not `r_d`, which includes the track-error term and was +6.7 °/s exactly when the
    hold was needed), no `turn_mode`, no `bank_hold_deg`, no active break. In any commanded turn,
    `w_yaw` falls back to `1 − λ`, as today.
  - **Gain: `k_yaw_rate_i` reused** (0.03 per degree of unexplained heading), first cut. If the
    sortie-7 toy-plant replay cannot hold the nose within 5° with it (and with (a) on), a separate
    `k_yaw_hold` is added. Sortie 10 cannot size a gain (its heading wanders ±1–4 °/s, SAU off,
    research note §3), so the replay and card block G are the sizing sources; its pedal *levels*
    while slowing are a check (section F). `k_yaw_damp` is unchanged.
- **Why it does not fight the heading → bank loop.** The two loops act on different errors. The
  bank loop owns the *track*: `r_d` from `psi_ref − psi`, turned into bank. The pedal holds only
  the *unexplained* yaw, `yaw_e = psi_dot − (rate the measured bank explains)` above λ = 1. Any turn
  the bank produces is "explained", so the pedal never counters it. In any steady state `yaw_e` is a
  rate that must be zero anyway, so the ball integrator and this integral share one equilibrium and
  cannot settle crossed. LV-3's finding-2 reasoning (*"a pedal loop on heading would fight the
  bank"*) is about a loop on `psi_ref − psi`, which this is not. Its remaining risk is a standing
  bias in the bank-implied rate in a climbing or descending turn; the `holding` gate removes that
  case.

### D. Vertical feed-forward — kick, then settle (item 4, new)

- **What it is.** A model-inverse feed-forward from the vertical reference to the collective,
  fitted to sortie 10 (finding 9): steady collective ≈ `k_w × w`, and the ~1 s lag of vertical
  speed behind collective is covered by `k_a × ẇ` with `k_a ≈ 1 s × k_w`.
  `vff_target = λ × (k_w(w_ref) × w_ref + k_vff_a × a_u_goal_s)`, clamped to
  `[vff_min, vff_max]`, where `k_w` = `k_vff_climb` **0.09** per m/s when `w_ref ≥ 0` and
  `k_vff_descent` **0.036** per m/s below (T+12:15 climb and T+12:55 descent, ~204 km/h),
  `k_vff_a` = **0.09** per m/s², `vff_max` = **1.0** and `vff_min` = **−0.5** (half travel up: sortie
  10's largest held climb offset is ~0.8–0.9; −0.5 is above the −0.42 measured for −11.7 m/s).
  `w_ref` is the reference after the braking ceiling and every routine clamp; `a_u_goal_s` is the
  existing goal-acceleration state (jerk-ramped below `λ = 1`).
- **The kick is rate-limited, as the pilot's was.** A stored follower `u_c_vff` moves toward
  `vff_target` at most `collective_ff_rate_max_per_s` = **0.8/s** (sortie 10's fastest kick, 0.81/s).
  At a climb goal at speed, `a_u_goal_s` steps to the cap, so the follower ramps ~0.2 in ~0.25 s
  (the kick), then climbs with `w_ref` and holds while it holds (the settle is the integrator
  trimming whatever the fit missed). At level-off the braking reference brings it back down at the
  same shape (sortie 10: 0.93 → −0.08 in ~5 s).
- **How it enters: its change, into the collective candidate, only while the routine shaper
  flies.** `u_c_candidate += Δu_c_vff` (this frame's follower minus last frame's) when
  `a_ref_is_plain_shaper and not is_break and not collective_was_capped and not
  collective_was_floored`; otherwise the follower still tracks but its change is not added. Because
  the integrator `u_c_i` is backed out of the applied `u_c` every frame, the added change lands in
  it, so every gate change is bumpless — nothing steps when a floor or terrain binding starts, a
  break begins, or the governor clamps. Ranked per "Sane values, always":
  - **rank 1:** the increment is inside the candidate rate, before the RPM-warning ease, the
    blade-stall cap, the engine-RPM schedule and the ±1 clamp, so every limit still caps it;
  - **rank 2:** a protective demand (`terrain_binding`, `floor_binding`, `terrain_routine_binding`,
    `pedal_binding`) closes the gate, so protection runs exactly as today (tests unchanged);
  - **governor:** while the collective was capped or floored, the power governor holds `w_ref` near
    measured vertical speed; the follower falling with it must not pull the collective down while
    the aircraft is out of power, hence the gate;
  - **break:** the held collective is the break's own feed-forward; recovery is feedback's job.
- **Bound, stated** (the rate-vs-value lesson, `debug-2026-11-27.md`): one gated-on stretch adds at
  most the follower's range, 1.5; repeated gating can leave up to that in the integrator, which the
  vertical feedback (`k_collective`) then trims, and the ±1 clamp bounds the total. A test toggles
  the gate through a climb and checks it.
- **Why not raise `k_lift_ff`** (the existing acceleration path through `n_d`): it also scales the
  bank's `1/cos` lift feed-forward, which item 1 removed from the held break for causing the
  sortie-6 loop, and it would need ~20× for the climb. A separate term keeps the two apart.
- **Non-finite:** `w_ref` and `a_u_goal_s` are internal, but the target is checked with
  `law_is_finite`; a non-finite target leaves the follower where it is and adds nothing.
- **The vertical reference's cap at speed — U31.** With `alt_accel_cap_mps2` = 1.0 the reference
  reaches 9 m/s in ~9 s; the pilot took ~5 (2.5–2.7 m/s² at the start, 1.4–2.8 at level-off). New
  `alt_accel_cap_fast_mps2`, applied above `schedule_full_speed_kmh` (150, where today's schedule
  reaches 1) and reached at `alt_accel_cap_fast_kmh` = **200** (the user's normal band), linear
  between: **2.0** if U31 is yes, **1.0** (today, bit-identical) if no. The braking ceiling
  (`√(2 × cap × |err_h|)`) reads the same cap, so the level-off brakes at the pilot's rate too. The
  terrain-routine path reads it as well (brisker routine terrain climbs at speed, still below the
  protective 5 m/s²). Hover and slow flight are unchanged.
- **Below 80 km/h** the `λ` factor fades the feed-forward out; the hover vertical channel is
  unchanged (sortie 10's hover held height only to ±1–2 m/s and has no climb in it to fit).

### F. Hover — the pilot's inputs as guidelines and test expectations (sortie 10 §4a)

What the law does in a hover today (LV-3, low-speed yaw amendment), against the user's smoothed
inputs. **Guidelines, not gains**: they set what the law's own integrators should settle at and
how big its hover-turn inputs should be; the user wants it flown smoother than the reference. The
hover *commands* (hold, step, translate) are `BL-B144`, queued after the BL-16 merge, and not
planned here; mode 1's speed-0 goal plus a heading goal is what the card can fly now.

| pilot guideline (sortie 10) | the law today | verdict |
|---|---|---|
| **Trim**: collective ~0.5, right pedal ~0.5, stick ~0.35 aft / ~0.3 right, nose +3…+6°, wings level | learnt, not set: integrators seeded bit-exact at take, then the ball/yaw-rate integral finds the anti-torque pedal and the lift vector finds the attitude; `pedal_hover_ref` tracks the held pedal | consistent; becomes a **test and card expectation** (below), no constant |
| **Hover turn is pedal only**: collective held, bank within ~2° | LV-3 C: near hover the pedal yaws and the bank does not turn; `a_r_d` at `λ = 0` is the drift hold only; collective holds height | matches |
| **±0.1 pedal from trim for 5–10 °/s** (≈ 0.013–0.02 per °/s; more on the left) | `k_turn_coord_pedal` 0.02 per °/s of `r_d` (0.16 at the cap) plus the yaw-rate integral; `hover_yaw_rate_max_deg_s` 8 °/s (inside 5–10); `hover_pedal_band` ±0.3 about `pedal_hover_ref` during a commanded turn | inside the guideline; the feed-forward is at the top of the pilot's range. **No change**; the test bounds the turn's pedal excursion |
| **Translate: ~5–10° bank for ~5 m/s sideways** (left needs more) | `k_drift_hold` 0.3 m/s² per m/s ≈ 1.7° per m/s, so ~8.5° at 5 m/s, through the same lift vector | consistent for the drift hold; commanded translations are BL-B144 |
| **Backward ~4–6 m/s: ~+2–4° nose-up, ~0.15 aft stick** | the longitudinal speed term at `λ = 0` | consistent in direction; commanded translations are BL-B144, no check here |
| **Slowing 100 → 30 km/h: collective +0.67, pedal +0.56** | after this amendment: collective feed-forward (≈ 0.45 blended × 0.67 ≈ 0.30) plus speed feed-forward (70 km/h × 0.0023 ≈ 0.16) ≈ **0.46** before any feedback | the two feed-forwards cover ~80 % of what the pilot's feet did; the ball/yaw integrators trim the rest. A **test expectation** |
| **Leaving hover: collective to ~0.85, nose −6…−14°, pedal rising 0.37 → 0.54** | after this amendment: collective term ≈ +0.38 × 0.6 ≈ +0.23, speed term ≈ −0.21 for 20 → 113 km/h, net ≈ +0.02 | **short by ~0.15**: the speed term, fitted on a slow-down, cancels the collective term here while the pilot's pedal kept rising through translational lift. Feedback trims it; card block J watches the nose on departure (Risks) |

**What this amendment changes in the hover law: nothing.** At `λ = 0` the vertical feed-forward is
faded out, the pedal–collective coefficient stays 0.6, the yaw-hold weight is already 1, and the
speed term is still (speed not changing). It adds checks:

- **Toy plant, hover hold** (`TestHoverTrimGuideline`): a take at 20 km/h, speed goal 0, 30 s:
  settles with bank within ±3°, nose up 0…+8°, height rate within ±1 m/s, no input oscillation
  above ±0.05 after 10 s (smoother than the reference, as the user asked). Trim *levels* are the
  plant's, so the plant's hover trim is set to the guideline (collective ~0.5, pedal ~0.5) and the
  test asserts the law finds it within ±0.1.
- **Toy plant, hover heading turn** (`TestHoverTurnGuideline`): ±90° at hover. Yaw rate ≤ 8 °/s;
  pedal within ±0.2 of `pedal_hover_ref` (the guideline's ±0.1, doubled for the plant's fit, inside
  the ±0.3 band); collective within ±0.05; bank within ±2°.
- **Slowing 100 → 30 km/h** (inside `TestSlowingHoldsTheNose`): with the feedback loops zeroed,
  the two feed-forwards move the pedal by 0.4–0.5 when the plant's collective rises by 0.67.
- **Card block J** (below).

#### F-addendum: leaving the hover needs full right pedal (main loop, 2026-11-30)

*Main-loop addendum, not the architect's text.* User, verbatim, on reviewing the v3 diagrams:
*"Acceleration from hover - this is case where collective is raised and therefore more torque is
created. Full right pedal is often needed and must be available to Petrovich."*

- **The speed-pedal term applies on slowing only, from the start** (not as the card-triggered
  follow-up the Risks section had). While the blended speed is rising it contributes 0, so it can
  no longer take right pedal away during a departure while the collective term adds it. Slowing
  keeps the sortie-10 size (0.0023 per km/h). The pilot's departure pedal (0.37 → 0.54 and beyond)
  is then the collective term plus feedback, never reduced by a speed term.
- **Full right pedal must be reachable in a departure.** The real right stop with the stops off is
  law-domain 0.678 (write +1.0 less the 0.32 write bias; `debug-2026-11-30-s7.md`), and Petrovich
  turns the stops off at take. Nothing in this amendment or the existing law may stop right pedal
  short of that live ceiling while accelerating out of the hover:
  - `hover_pedal_band` (±0.3 about `pedal_hover_ref`) binds only during a commanded heading change;
    a departure on a held heading is not one. The implementer confirms this in code and test.
  - The pedal integrator clamp is the live ceiling itself (after the domain fix), not ceiling − bias.
  - The near-ceiling collective ease (`pedal_binding`) stays the controllability backstop: it acts
    only when the pedal is genuinely at the stop and still short ("aircraft limits and
    controllability first"), never before full right pedal has been used.
- **Test** (`TestHoverDepartureFullRightPedal`): toy plant with departure torque needing more right
  pedal than 0.6; speed goal 0 → 150 km/h on a held heading. Asserts: the pedal reaches within
  `pedal_ceiling_margin` of the live ceiling; no law limit below the ceiling binds on the way; the
  speed term is 0 throughout the acceleration; the nose stays within ±5° once the pedal has caught
  up; `pedal_binding` fires only if the plant demands more than the stop.
- **Card block J (departure):** the pedal may go to full right; record the nose swing and whether
  the pedal reached the stop.

### G. Toy plant — from sorties 9 and 10 (closes BL-B145's "unmeasured" and BL-B146's plant gap)

A shared `_COUPLED_FLIGHT_PLANT_LUA`, extending `_TORQUE_COUPLING_LUA` (not a third torque
stand-in). Every coefficient names its source and is a fit, not a model:

| effect | plant term | from |
|---|---|---|
| collective → yaw | `−K_TQ × (u_c − u_c_trim)`, **symmetric**, replacing today's `max(0, u_c)` | sortie 9, 150 km/h probe, −10.6 °/s at 2.5 s for Δ0.9 |
| pedal → yaw | `K_PEDAL_TAIL` set so `K_TQ / K_PEDAL_TAIL` = 0.35 | sorties 9 and 10 (0.354 regression) |
| collective → pitch | pitch acceleration `K_CP(V) × Δu_c`, first-order lag τ ≈ 0.7 s; ~6–8 °/s² per unit at 150 km/h, ~20 at 227, linear in V, **~29 at 280 (extrapolated, flagged)** | sortie 9 probes (+10 °/s at 1.6 s; +31 °/s at 2 s) |
| collective → vertical speed | first-order, τ ≈ 1 s, steady ~11 m/s per unit up (0.09 per m/s) and ~28 m/s per unit down (0.036) at ~204 km/h | sortie 10, T+12:15 climb, T+12:55 descent |
| pitch → vertical speed | `w += V × sin(Δθ)` | sortie 6: 1° ≈ 1 m/s at 62 m/s |
| collective → roll | roll acceleration `−K_CR(V) × Δu_c` after 1 s; ~12 °/s² per unit at 150, ~5 at 227 | sortie 9 probes, −18 / −8 °/s |
| fin anti-torque falling with speed | yaw disturbance equal to 0.0023 pedal per km/h below the trim speed, through `K_PEDAL_TAIL` | sortie 10 regression `b` (the pilot's feet cancel exactly this) |
| hover trim | at rest the plant balances at collective ~0.5, pedal ~0.5, nose ~+4°, wings level | sortie 10 §4a |

**Gate before any law change:** the shipped law, in this plant, must reproduce **sortie 6's
right-break ringing** (pitch ±8° or more, ≥ 3 cycles, period 3–6 s at 224 km/h) and **sortie 7's
slowing drift** (≥ 15° of left nose movement), and its climb at 200 km/h must show the slow creep
(collective < 50 % of the steady-climb value 3 s after the goal). If it cannot, the plant cannot
prove the fix: stop and report, do not tune the plant until the law looks good. If the
sortie-10-sized fin term does **not** reproduce sortie 7's drift, report that too (it means sortie
7's drift had another cause, finding 6). The two older stand-ins (`_SORTIE_TWO_REPLAY_DRIVER`'s
ramped disturbance, `TestAmendmentProductionValuesTogether`'s ball-only coupling) stay as they are.

**Direction, mid-build (main loop, 2026-11-30), loosening the gate above.** User, verbatim:
*"While there is definite benefit in the test simulation, do not spend too much effort in it. We
cannot hope to match DCS simulation and should not try to. Instead it should be a tool to test
that behaviour is about correct with a model that is simplified. DCS testing will then bring real
data."* So the gate is **qualitative**, not a fit: the shipped law should show each of sortie 6
(pitch rings in a break at speed), sortie 7 (yaw lags while slowing) and sortie 8 (the climb is
slow and overshoots) in the **right direction and rough size**, not the sortie 9/10 coefficients
closely matched. Where one effect cannot be reproduced cheaply with a simple, qualitative plant,
write that down as "not modelled in toy plant, DCS flight is the check" and continue with A–G
rather than stopping — stop only if the plant shows the new law making something **worse**, or the
plan itself is ambiguous. No parameter sweeps, no fitting scripts, and no coupling terms beyond
what A–G's own tests need.

### Tuning constants (`flight_profile.lua`; Lua-edited data, no loader bounds outside body-layer — each comment names its source and sane range, and the law clamps the derived quantity)

| constant | value | source |
|---|---|---|
| `break_collective_drop_frac` | 0.25 → **0.55** (command units) | sortie 9 mean (0.39, 0.73), sortie 10 R5 0.61; user 20–30 % of travel = 0.4–0.6; range 0–0.8 |
| `break_drop_speed_high_kmh` | 180 → **220** | sortie 9 entry speeds |
| (height scale `s_h`) | no new constant | `limits.break_max_height_loss_m` (100) and `f_eff` (50); U32 |
| `k_pedal_from_collective_rate` | 0.6, unchanged, now the hover end (`λ = 0`) | LV-1 row 4 |
| `k_pedal_from_collective_rate_fast` | **0.35** at `λ = 1` | sortie 9; sortie 10 0.32–0.39 and 0.354 (R² 0.91); range 0.2–0.6 |
| `k_pedal_from_speed` | **0.0023** per km/h | sortie 10 regression, R² 0.91; 0 = off; range 0–0.005 |
| `k_stick_from_collective` | **0.3** | sortie 9 acceleration, 207 km/h |
| `stick_coupling_ref_kmh` / `_zero_kmh` | **210** / **120** | 210: sortie 9; 120: fit to the 3× pitch coupling 150 → 227 |
| `stick_coupling_max_scale` | **1.33** (k ≤ 0.4, also at 280) | below sortie 9's break upper bound 0.4–0.5; not raised without report |
| `yaw_hold_full_kmh` / `yaw_hold_off_kmh` | **100** / **130** | 100: user's band; 130: first cut; sized by replay and card G |
| `k_vff_climb` / `k_vff_descent` | **0.09** / **0.036** per m/s | sortie 10, ~204 km/h; range 0–0.15 |
| `k_vff_a` | **0.09** per m/s² | ~1 s lag × `k_vff_climb`, sortie 10 fit; range 0–0.2 |
| `vff_max` / `vff_min` | **1.0** / **−0.5** | sortie 10's largest held climb offset ~0.9; descent −0.42 at −11.7 m/s |
| `collective_ff_rate_max_per_s` | **0.8** | sortie 10's fastest kick, 0.81/s |
| `alt_accel_cap_fast_mps2` | **2.0** if U31 yes, else 1.0 | sortie 10: 2.5–2.7 m/s² at climb start, 1.4–2.8 at level-off |
| `alt_accel_cap_fast_kmh` | **200** | user's normal band (sortie 10) |

**Removed from the previous version:** `collective_coupling_slow_kmh` / `_fast_kmh` (the `λ` blend
replaces them, B).

### Co-moving Fields

Trigger: the break's entry fields are written by an external goal (the break command) and cleared
by internal logic; item 4's follower and item 3's previous speed are stored and must be seeded and
carried at every construction site. Built by grepping every site of `break_entry_h_m` and
`measured_ias_kmh` in `flight_control.lua` at `5dc6df3e` (`law_apply_goal` ~705/710, ~736–746;
`law_init_at_take` ~1018–1028; the settle clear ~2626–2629; the per-frame cache ~2587).

| Field | Written by | Transition / site | Must hold true after |
|---|---|---|---|
| `break_entry_u_c` | external (break goal) | `law_apply_goal` heading branch, `turn_rate_deg_s ~= nil`, **no break active** | `= state.u_c` |
| `break_entry_u_c` | external (break goal) | same branch, **break already active** | carried forward unchanged (no stacked drop) |
| `break_entry_u_c` | external (ordinary heading goal) | heading branch, `turn_rate_deg_s == nil` (~705/710, ~745/746) | `nil`, with `break_entry_h_m`/`_ias_kmh` |
| `break_entry_u_c` | external (continuous turn) | `goal.turn` branch | `nil` |
| `break_entry_u_c` | internal | `law_init_at_take` construction (~1025) | `nil` |
| `break_entry_u_c` | internal (decide) | settle clear, heading in band (~2626) | `nil`, the same frame `rate_override_deg_s` clears |
| `break_s_turn_peak` | every site above | same six | `0.0` wherever `break_entry_u_c` is set fresh **or carried** (a re-break re-peaks against its own shaper), `nil` wherever it is cleared |
| `break_s_turn_peak` | internal | every `law_update` frame in a break | `= max(previous, s_turn)` |
| `u_c_vff` | internal | `law_init_at_take` | `= vff_target` computed from the take frame's state (`w_ref`, `a_u_goal_s` = 0, `λ`), so the first step adds nothing |
| `u_c_vff` | internal | every frame, gate open or closed | follower moved toward `vff_target` at ≤ 0.8/s; its change added to the candidate only when the gate is open |
| `pedal_v_prev_kmh` | internal | `law_init_at_take` | `=` the take frame's `v_m` in km/h |
| `pedal_v_prev_kmh` | internal | every `law_update` frame | `=` this frame's `v_m` (re-seeded, adding nothing, on a non-finite or glitch step) |
| `u_c_i` | internal | every frame, hold or not | `= u_c − u_c_ff_total` (bumpless hand-back from the hold; item 4's change lands here) |
| `t_y` / `t_p` | internal | every frame | every feed-forward is inside `d_t_*`, before the anti-windup check |

**Bit-exact at take** (`TestBitExactAtTake`, Decision 24): no new term is a value overlay at
output; every new term is a rate added to an integrator or to the collective candidate, and each
stored follower is seeded so its first step is zero. A take test with `measured.w_mps`, IAS and
`v_g_f` away from their defaults proves it.

`w_hold`, `s_h`, `s_turn`, `u_c_hold`, the window flag, `vff_target` and `w_yaw` are derived every
frame and never stored. Their `dbg_*` copies are trace-only.

### Implementation plan (one batch; the vertical-overshoot fix is already on the branch at `236a31a7`)

1. **Plant first (G).** Build the coupled plant; show the sortie-6 ringing, the sortie-7 drift and
   the slow climb red against the shipped law. Gate as stated.
2. **Item 1 (A).** Entry snapshot, height scale folded into `break_release`, hold blend, one-way
   window, profile changes. Trace fields `dbg_break_hold_w`, `dbg_u_c_hold`, `dbg_s_turn`,
   `dbg_s_h`, `dbg_one_way` in `format_trace_line`.
3. **Item 2 (B).** The `λ`-blended pedal helper at both sites, the stick term. Trace field
   `dbg_stick_ff_rate`.
4. **Item 3 (C).** The speed-pedal term inside the same helper, then the `w_yaw` widening. Trace
   fields `dbg_pedal_speed_ff`, `dbg_w_yaw`. Size `k_yaw_rate_i` / `k_yaw_hold` against the replay.
   Dated supersede note on LV-3 D is already in this plan.
5. **Item 4 (D).** The follower, its gated change into the candidate, and the cap at speed at the
   value U31 decides (1.0 until answered, which is bit-identical). Trace fields `dbg_vff_target`,
   `dbg_u_c_vff`, `dbg_vff_gate`.
6. **Hover checks (F).** The two hover guideline tests; no law change.
7. Run the toy-plant suite and the aircraft-layer checks, then write the card.

### Tests (`aircraft-layer/tests/test_flight_control_law.py`, real-Lua toy plant)

- **Item 1:**
  - `TestBreakCollectiveSetAndHold`: alt-to-spare right break (entry 300 m AGL) in the coupled
    plant at **200, 225, 250 and 280 km/h**. Collective drops by `break_drop` and then varies by
    ≤ 0.05 while held. Pitch shows one swing: ≤ 2 excursions beyond ±3° about `theta_d`, amplitude
    ≤ 8° at ≤ 250 km/h (the pilot's accepted nose drop; sortie 10 ≤ 15° hand-flown), ≤ 12° at 280
    (report, do not tune, if exceeded). Sink ≤ 13 m/s at ≤ 250. Collective returns within 0.05 of
    `u_c_entry` by roll-out end (at 280: or reports the blade-stall cap stopped it). Red on the
    shipped law (step 1), green after.
  - `TestBreakDropScalesWithHeight`: same break at 225 km/h entered at 300, 100, 80 and 55 m AGL.
    The collective's lowest point below entry is ≥ 0.5, ≈ half, ≤ 0.25, and ≤ 0 (rises) in that
    order; peak sink falls monotonically with entry height and is ≤ 5 m/s at 80 and 55 m; the floor
    is never crossed.
  - `TestBreakOneWayInTheTurn`: sortie-6 replay with the budget tightened so `break_release < 1`
    mid-turn: the collective is monotonic (non-decreasing within 0.01) from window open to window
    close; a forced RPM warning inside the window still lowers it; a `floor_binding` inside the
    window runs unclamped.
  - `test_rebreak_mid_break_does_not_stack_the_drop`.
  - `test_hold_weight_zero_is_bit_identical`: `w_hold = 0` reproduces today's law exactly.
  - `test_normal_heading_change_is_not_a_break`: a 60° heading change at 225 km/h without
    `turn_rate_deg_s` (and the same with `goal.turn` and with `bank_hold_deg`):
    `break_entry_u_c` nil, `dbg_break_hold_w` 0, window never open, collective within ±0.1 of its
    start, sink ≤ 1 m/s.
  - Existing BE6/BE7/terrain-override/floor tests (`TestLV2Rework*`,
    `TestLV2ReworkRealAircraftNeverCrossesTheFloor`) stay green. Add one where the hold yields to
    `floor_binding` mid-break and the floor is never crossed.
- **Right/left symmetry** (`TestBreakSymmetryUnderTorquePlant`): right and left breaks at 225 and
  280 km/h, same entry, yaw and roll coupling on. Pitch-swing amplitude ratio right/left ≤ 1.5
  (sortie 6 was ~3), peak sink within 2 m/s, peak sideslip proxy (`yaw rate − bank-implied rate`)
  within 1.5×. The pedal asymmetry (B) is asserted in its direction, not suppressed. **At 280, a
  failure under the 0.4 stick cap is reported, not fixed by raising the cap.**
- **Item 2:**
  - Direct state: `Δt_y = 0.35 × Δu_c` at 210 km/h (`λ = 1`) and `0.6 × Δu_c` at `λ = 0`.
    `Δt_p = −0.3 × Δu_c` at 210, 0 at 110, 0.4 cap at 250 and at 280.
  - `pedal_hover_ref` nudge reads the same value as `d_t_y`.
  - `collective_enabled = false` → neither collective term (the speed term still acts).
  - NaN IAS → stick 0; NaN `λ` → pedal coefficient 0.
  - Coupled plant, collective step +0.5 at 210 and at 280 km/h, constant goals: peak pitch
    excursion ≤ half of the `k_stick = 0` comparison row, heading excursion ≤ 3°.
- **Item 3:**
  - Direct state: steady collective, `v_m` 200 → 100 km/h → `Δt_y = +0.23` (± the ball/yaw loops,
    isolated by zeroing them); a glitch step and a NaN `v_m` add 0.
  - `TestSlowingHoldsTheNose`: sortie-7 replay (decel 105 → 55 km/h, heading held, fin term and
    collective torque on). Nose within 5° of the start heading, yaw rate within 1.5 °/s. Shipped law
    drifts ≥ 15° (red). Also a 200 → 100 → 30 km/h run: nose within 5°.
  - `test_yaw_hold_off_in_commanded_turn`: a 30° heading change at 90 km/h gives `w_yaw = 1 − λ`.
  - `test_yaw_hold_off_above_band`: at 200 km/h the yaw-hold weight is today's.
  - `test_climbing_turn_no_crossed_controls`: at 90 km/h, `t_y` does not wind against the ball.
- **Item 4:**
  - `TestClimbKickThenSettle`: climb 100 m at 200 km/h in the coupled plant, with the cap at 2.0
    and at 1.0. Collective ≥ 50 % of its steady-climb value 3 s after the goal (shipped law red);
    held within ±0.1 while `w_ref` is steady; level-off with `h` overshoot ≤ 5 m and no second
    reversal of the collective; stick and pedal feed-forwards follow (pitch ±3°, heading ±3°).
    Same for descend 100 m.
  - `test_vff_gate_bumpless`: a floor binding, a break and a governor clamp each start mid-climb:
    no collective step > 0.02 at the gate change.
  - `test_vff_gate_toggling_bounded`: the gate toggled every 2 s through a 30 s climb: `u_c`
    stays within 0.2 of the no-toggle run.
  - `test_vff_off_below_lambda`: at 20 km/h the target is 0; at λ = 0 the vertical channel is
    bit-identical to today.
  - `test_protective_paths_unchanged`: the M3 terrain, floor and pedal-binding tests stay green
    unchanged.
  - `test_cap_at_speed_bit_identical_when_off`: `alt_accel_cap_fast_mps2 = alt_accel_cap_mps2`
    reproduces today's reference exactly.
- **Hover (F):** `TestHoverTrimGuideline`, `TestHoverTurnGuideline`, and the slowing feed-forward
  check, as stated in section F.
- **Bit-exact at take** with `w_mps`, IAS and `v_g_f` away from their defaults.

### Flight card blocks (branch `feature/bl16-lift-vector-law`; SAU per the built M4 sequence; read the new `dbg_*` trace fields)

| block | flown | pass looks like (sorties 9 / 10 / 7 as the yardstick) |
|---|---|---|
| A | right then left break with height to spare (≥ 300 m AGL), at ~200, ~250 and ~280 km/h | collective visibly down at roll-in and **still** while banked (may come up, never down again); one slow nose dip ≤ ~8° (≤ ~12° at 280); sink ≤ ~13 m/s; collective back up on roll-out; no wobble either way |
| B | right then left break, ~150 km/h, height to spare | about half the drop; same calm pitch |
| C | right break at ~200 km/h entered at ~80 m AGL, then a left one at ~60 m | small or no drop; collective may come up; sink ≤ ~4 m/s; turn eases if it must; never below the floor |
| D | at ~225 km/h, an ordinary 60° heading change (not a break) | collective nearly still, no sink — `dbg_break_hold_w` stays 0 |
| E | at ~200 km/h: "climb 100", then "descend 100", speed unchanged | collective kicks at once, then holds; levels off without overshoot or a second correction; nose ±3°, heading ±3°, bank ±5° (the roll-term trigger) |
| F | 200 → 250 → 200 km/h, then 250 → 280 | the same three bounds |
| G | straight, heading held, 200 → 100 → 30 km/h | right pedal walks in steadily as speed falls; nose within ±5° of its start heading; no left yaw building (sortie 7 drifted ~20°) |
| H | at ~90 km/h, heading change of 30° | a smooth turn, ball centred, no pedal fighting the bank |
| I | after each break in A–C: height lost from roll-out to level | number for U29 (sortie 9: ~50 m, ~7.5 s; sortie 10: 5.7–14.6 s, 4–27 m) |
| J | from G's 30 km/h: speed 0 (hover, ~20–30 m AGL), hold 30 s; heading +90°, then −90°; then speed 150 | hold: wings level ±3°, nose a few degrees up, height steady, inputs calmer than the reference; turns: pedal only (collective still, bank ≤ ~2°), ≤ 8 °/s, pedal a little either side of trim; departure: nose stays within ±5° of heading while the pedal catches up (Risks) |

### Risks & Unknowns

- **The plant is a fit, not a model.** Coefficients come from two reference flights with SAU off,
  flown "a bit wobbly" (user). The step-1 gate (reproduce the flown defects first) is the guard.
  Proof is the card, `#needs-flight`.
- **280 km/h is extrapolated.** Nothing measured above ~246 km/h. Pitch coupling (~29 °/s² per
  unit) and the blade-stall margin (≈ 295 km/h IAS) both bite there; the stick cap is not raised
  without a report.
- **"Low altitude" is assumed to mean the 100 m budget is not all there** (U32). The sortie-10
  trace has no AGL, so the low-alt breaks' real heights are unknown; card block C measures it.
- **Stick coefficient evidence is thin and confounded** (finding 7). The attitude loop trims any
  error, so the failure mode is "less help", not a new disturbance.
- **The vertical feed-forward makes the collective faster everywhere at speed.** Items 2's stick
  and pedal feed-forwards key on the applied rate, so they scale with it — intended — but block E
  is where an under-sized stick term or the unbuilt roll term would show. A kick throttled by the
  engine-RPM schedule registers as a shortfall and lets speed give: that is a real power limit when
  it happens, not a spurious one, and at normal rotor RPM the schedule does not bind.
- **The vertical fit is one climb and one descent at ~204 km/h.** At 280 the climb collective per
  m/s may differ; the integrator trims it, and block E is flown at 200 only.
- **U31 changes the routine terrain climb too** (it reads the same cap), toward brisker; protective
  climbs are unchanged.
- **`u_c_entry` assumes the break starts from roughly level flight.** A break called mid-climb
  holds `climb collective − drop`; the release budget and the floor still protect.
- **Post-roll-out sink arrest** is now the routine law plus item 4: with U31 yes the arrest brakes
  at up to 2.0 m/s², close to sortie 9's ~1.7 m/s² — the card's block I measures it; U29 decides.
- **Speed-pedal term is a regression over one slow-down**, collective and speed correlated in it
  (research note caveat). R² 0.91 leaves little room, and a wrong size costs settle time only.
  **Leaving the hover it points the wrong way relative to the pilot** (section F: it cancels the
  collective term while the pilot's pedal kept rising, ~0.15 short). The yaw integral and damper
  trim it; if card block J shows the nose swinging more than ~5° on departure, the follow-up is to
  apply the speed term on decelerations only, not to drop it. *(Superseded 2026-11-30, F-addendum:
  the speed term is slowing-only from the start, and full right pedal must be reachable.)*
- **Second-order effect:** with the collective no longer regulated through the break, the M3
  terrain look-ahead and floor become the *only* vertical feedback during a released break. They
  already override (D.2) and now also zero `w_hold` and close the window. Any future manoeuvre
  class (an attack run's dive?) inherits a ready "set and hold, height-scaled, protective
  overrides" pattern, and every future vertical goal at speed inherits the kick-then-settle
  collective instead of a third regime.

#### Plan-check resolution (main loop, 2026-11-30)

*Main-loop addition, not the architect's text.* `alignment.md`, "Plan check — 2026-11-30 — Fly it
like the pilot", finding 1: `alt_accel_cap` is one local read by the routine shaper **and** by the
protective triggers (`floor_binding`'s `stopping_margin_m`, `terrain_binding`'s
`a_ref_terrain_capped`). Raising it to 2.0 m/s² at speed (U31) would make both protective triggers
fire later, closer to the ground, in exactly the 200–280 km/h band. **Resolution: decouple.** U31's
speed-scheduled cap applies to the routine shaper only (`a_ref_h`'s clamp and the item-4
feed-forward's reference). The floor and terrain **triggers** keep the unscheduled
`alt_accel_cap_mps2 × schedule_g` they use today, so protection fires no later than it does now
("Sane values, always": protective before routine). Test: a sustained descent toward the floor at
~250 km/h with U31 active engages `floor_binding` at the same height as with U31 off. Card: block E
adds a descent of ≥ 150 m at ~250 km/h ending near ~100 m AGL (`floor_binding` must not fire
late). Finding 2 (the F-addendum's full-right-pedal claims) is for the implementer to confirm in
code and test, as the F-addendum already says.

### Decisions Requiring User Input

**Answered 2026-11-30.** Reviewed as the throwaway artifact
https://claude.ai/artifact/N1hLFYWR2eRadPd29mdUbq (version 4, with the A- and F-addenda). User,
verbatim: *"full is in how much DCS allows right pedal"* / *"1 - OK."* / *"U29-U32 - as
recommended"*. So: the amendment is **approved**; U29 is measured first (card block I); U30 stays
closed by measurement (built); **U31 yes** (2.0 m/s² at ≥ 200 km/h); **U32 yes** (height to spare =
the 100 m budget above the 50 m floor). "Full right pedal" means **the live right ceiling DCS
allows** (`fc_pedal_ceiling`, learnt at the stop), not a fixed number: the F-addendum's "reachable"
is against that live ceiling.

- **U29: After a break rolls out sinking ~12 m/s, how briskly should he level off?** Still open.
  Recommend: **measure first** (card block I), then decide between the routine arrest (now with
  item 4's feed-forward and, if U31 is yes, braking at up to 2.0 m/s²) and the pilot's (sortie 9:
  ~1.7 m/s², ~50 m, ~7.5 s). Sortie 10 is a loose sanity range only — 5.7–14.6 s, 4–27 m after
  roll-out (R5, L10, R11), wide scatter. Why: the routine number moves with this amendment.
- **U30: Add a speed-driven anti-torque pedal feed-forward (more right pedal as speed falls,
  independent of collective)?** (Posed in the first version of this amendment, revising LV-3's *"No
  speed-scheduled pedal trim"*, to be decided after sortie 10.) **Answered 2026-11-30 by
  measurement, not by the user:** sortie 10's regression over 214 → 10 km/h, R² 0.91, gives
  +0.23 right pedal per 100 km/h lost, separate from the collective. Built as C(a), off with one
  constant. Closed; the user reviews it with the diagrams.
- **U31: Let the vertical reference accelerate at up to 2.0 m/s² at ≥ 200 km/h, instead of
  1.0?** Recommend: **yes** — the pilot used 2.5–2.7 m/s² entering a climb and 1.4–2.8 leveling
  off at 204 km/h; at 1.0 a 9 m/s climb takes ~9 s to establish against the pilot's ~5, which is
  much of what *"very very slow"* felt like. Why ask: it is how brisk he feels in every climb and
  descent at speed; hover and slow flight are untouched.
- **U32: In a break, does "height to spare" mean the whole 100 m budget above the 50 m floor
  (entry ≥ 150 m AGL), with the drop shrinking linearly to none at ~50 m?** Recommend: **yes** —
  it reuses the two numbers you already set (≤ 100 m lost, never below 50 m) and reproduces your
  sortie-10 low breaks if they were flown at ~55–80 m. Why ask: the trace has no height above
  ground, so only you know where "low altitude, cannot sink much" begins.

### Altitude tolerance (user direction, 2026-11-30)

User, verbatim: *"Altitude tolerances: goal is to maintain set altitude, but a temporary 10%
deviation of AGL is acceptable."* Given during review of this batch, right after *"2.3 m is
insignificant"* about the −8 m/s floor-arrest row
(`TestLV2ReworkRealAircraftNeverCrossesTheFloor`, +2.24 m → −0.02 m).

- **Holds and level-offs:** the target stays the set altitude. A temporary excursion within
  **±10 % of the set AGL** is acceptable: ±10 m at 100 m, ±30 m at 300 m. It is not a defect,
  and nothing needs to be tuned to remove it. A sustained offset, or an excursion beyond 10 %, is a
  defect. This is the pass line for card block E (climb/descent overshoot) and for the cruise h_ref
  jumps.
- **Main-loop reading, not the user's words:** a break is a manoeuvre, not a hold. Its own budget
  stays as before (≤ 100 m lost, never below the 50 m floor, U32). The 10 % applies once the
  break rolls out and he levels off.
- **Floor arrest:** measured against the 40 m floor, 10 % is 4 m, so the −0.02 m crossing is within
  tolerance. The relaxed test expectation stands.
- **The floor too, answered 2026-11-30** (plan check CONCERNS, Finding 1). User, verbatim:
  *"10% also for the floor, temporarily. About the 2 cm: anything in centimeter range is utterly
  insignigficant. We have to be extremely low for even individual meters to matter."* So a
  temporary dip below a protective floor (`floor_binding`, the 50 m break floor, terrain clearance)
  of up to 10 % of that floor's height is acceptable: 5 m at 50 m, 4 m at 40 m. A sustained dip, or
  more than 10 %, is still a defect. Centimetre-level misses are never findings. Metre-level misses
  matter only when he is extremely low.
- **Terrain following, user direction 2026-11-30 (not yet built; waits for the sortie-12 results).**
  *"for terrain following, apply the 10% rule. If terrain elevation change affects desired AGL by
  <=10%, ignore it. When the effect passes 10%, then climb/descend to match the desired alt. Since
  terrain is not completely flat, this should be smoothed out with the probe ahead behaviour, trying
  to maintain set AGL, but up to 10% temporary deviation is allowed."* And: *"I'll fly the test
  first, wait for results before building terrain following change"*.
  So the routine terrain branch (U21, `terrain_routine_binding`) gets a **deadband of 10 % of the
  set AGL**:
  - terrain ahead that would push AGL off the set value by ≤ 10 % is ignored;
  - past 10 %, he climbs or descends to restore the set AGL;
  - the look-ahead probe smooths it, so he still aims at the set AGL, with temporary deviation
    allowed up to 10 %.

  This replaces the current trigger, which fires on any relief at all (the sortie-11 debug found
  it firing on 1 mm, `debug-2026-11-30-s11.md`). Floor and terrain protection are unchanged: they
  stay protective, not routine.

  > **Designed 2026-11-30** in "Sortie 12 design batch", section 6, below. Reading the code showed
  > that a deadband on the look-ahead trigger alone would not do what the user asked, because the
  > height hold itself follows the ground beneath. U37 and U38 there.

## Sortie 12 design batch (2026-11-30)

Architect pass. Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game. "Collective", "pitch", "pedal", "sink" and "terrain" below are
simulated Mi-24P systems in a game. Nothing here touches real hardware.

Branch `feature/bl16-lift-vector-law`, planned at tip `8c505a51`. The user, on this batch: *"it's
very important to get the control law for Mode 1 correct."*

**Sources, read in full.** `debug-2026-11-30-s12.md` (causes A–F, the trace gaps, two measurement
cards). `docs/acceptance/2026-11-30-sortie-feedback.md`, "Sortie 12" parts 1–3, the explore
answers, the routine descent rate, the collective scale and the descent-rate scope: **the user's
words there are the specification.** This plan's "Fly it like the pilot", "Altitude tolerance", the
M3 amendment and R1, "U21 revised" and "Sortie 3 fixes". `alignment.md` (E1–E10 of 2026-11-20, the
M3 E1–E10). `aircraft-layer/research/2026-11-30-pilot-reference-technique.md`.
`debug-2026-11-30-s11.md`. Code at the tip: `law_update` and its helpers, `law_init_at_take`,
`law_apply_goal`, `format_trace_line`, `flight_profile.lua`. Graph and agent memory were queried
first; the hits that bear on this are named where they apply.

**Where this sits.** Three steps, in this order:

1. A debugger fixes causes A (terrain pull-down) and B (near-zero-g upset). Not planned here.
2. `[[BL-B147]]` splits `law_update` into helpers, behaviour-preserving.
3. This batch. It is written against the post-split shape, so it names helpers and blocks, not
   line numbers.

**What this batch assumes step 1 delivered.** The implementer checks each item first and reports
any that is missing. A missing item is built here only where this text says so.

| assumed from step 1 | if missing |
|---|---|
| a floor or terrain branch can only raise the vertical demand | stop and report; do not build this batch on the old branch |
| the tilt feed-forwards cannot divide by a small `g + a_u_d`; `phi_d` is clamped to the bank limit in force | stop and report |
| routine `a_u_d` is bounded (about ±0.3 g) | section 1 adds the bound it needs (the sink wall is clamped to +0.3 g) |
| the ball terms are weighted down at low measured load factor | report; not built here |
| the governor's "capped" clamp cannot turn a climb reference into a descent | built here in any case (section 2, the exact form) |

**Earlier user directions this batch reverses. Both are reversed by the user's own later words.**

| earlier | now | scope |
|---|---|---|
| M3-C: *"no number limit, limit comes from available power"*, *"At faster speeds there is no descent rate limit"* | routine sink target 8 m/s, hard ceiling 10 m/s; routine climb target 8 m/s | routine flight only |
| U22: *"if we do not get climb rate at current speed, then change speed"* (every climb trades speed) | speed yields only for floor or terrain protection, and in a break | routine flight only |
| U20: the return after a terrain climb is capped at 10 m/s | now inside the routine band (8 m/s), so the U20 cap no longer binds | kept in code, a no-op at these values |

**No goal check is on file for this batch.** The explore answers and the user's sortie-12 words
stand in for the "why". Plan-aligner should trace against E6, E7 and E8 of the 2026-11-20 goal
check and against M3's E2–E4. M3's E3 (*"at cruise speed there is no descent-rate limit"*) is
changed by the user's later direction, as the table above says.

### Goal

In routine flight Petrovich climbs and descends at the pilot's rates with the collective held near
the pilot's lever positions, reaches a commanded height and a commanded IAS together, moves the
nose and the pedals without overshoot, and flies level over gentle terrain. Protection keeps its
own rank and its own authority.

### Value against effort (step 1a)

Items 1–5 and 7 are proportionate: each is a bounded change to one channel, and together they
answer six of the seven sortie-12 issues. **Item 6 (the terrain deadband) is the expensive one.**
A deadband on the look-ahead trigger alone is a few lines, but it would not give the user what
they asked for (finding 6 below). The version that does is a new hold mode with a frame switch, on
a vertical channel that passed its terrain flight on 2026-11-30. It is planned last, behind one
constant that restores today's behaviour, so the rest of the batch can be flown and judged without
it (U41).

### What the code and the traces show (step 3a)

The diagnosis's causes A–F are taken as read. These findings add to it or correct it.

1. **The governor's lead is not what trades speed for climb.** The diagnosis proposed "governor
   lead 0" for routine flight. Reading the block: the lead (`w_ref_lead_max_mps`, 2 m/s) only
   keeps the reference within reach, which keeps the collective on its stop. What freezes the
   speed is the yield (`v_ref = min(v_ref, max(v_m, v_floor))`, `dv_ref = min(dv_ref, 0)`) and
   `theta_speed_give`, both keyed on any `shortfall > 0`. With a lead of 0 the collective would
   also hunt on and off its stop. So the governor stays, and the reversal of U22 is made at the
   yield.
2. **Once the collective is out of travel, pitch is the only thing that divides the power.**
   Forward acceleration comes from tilt (about 0.17 m/s² per degree) whether or not there is power
   to spare. The vertical loop has nothing left to move. Each degree of nose-down also costs about
   1 m/s of climb at 200 km/h. So with nothing arbitrating, the speed channel takes all it asks
   for and the climb gets the rest, which can be less than zero. The balance therefore has to act
   on the speed channel's demand. Scaling the vertical reference changes nothing in that state.
3. **The pilot's own climb-plus-acceleration is on file.** Sortie 10, T+2:40 (research note §5):
   177 → 227 km/h in about 26 s (0.53 m/s²) while climbing at +8.5 m/s, collective kicked and then
   held near maximum. One point, SAU off. It says the pilot kept nearly the whole climb and took a
   modest acceleration. It sizes nothing alone, but it is the yardstick for card block M2.
4. **The speed feed-forward reads `a_ref_v`, not `dv_ref`.** `a_f_goal_s` follows the shaper's
   `a_ref_v` (clamped at `speed_accel_cap`, 1.9), while `v_ref` advances at `dv_ref` (capped at
   `limits.max_accel_mps2`, 2.0 from body-layer). Any scaling of the acceleration has to be applied
   to both, or the nose and the speed reference disagree.
5. **An 8 m/s sink meets U31's braking and the floor trigger badly near the floor.** The routine
   reference brakes at up to 2.0 m/s² (U31). The floor trigger fires when the height above the
   floor is less than `sink² / (2 × 1.0)`. For a goal `g` metres above the floor, the routine
   braking curve is inside the trigger whenever the height still to lose is more than `g`. So at
   ≥ 200 km/h a routine descent to a goal within 16 m of the floor ("altitude 50", "altitude 30")
   would fire `floor_binding` every time. That is a protection firing with no real need, and it
   hands the arrest to the slower integrator-only path that undershot in sortie 12b.
6. **The height hold follows the ground whatever the look-ahead does.** For an AGL goal the
   reference is in the AGL frame and the feedback reads radar AGL (`k_alt_error × (h_ref − h_m)`).
   An 8 m bump under the aircraft is an 8 m height error, and the hold answers it (0.4 m/s² of
   demand). A deadband on the look-ahead trigger would stop it firing on 1 mm of relief, but the
   aircraft would still follow every bump. "Ignore it" needs the hold itself to stop reading the
   ground while the ground stays inside the band.
7. **At or below 50 m the protective look-ahead does the terrain following.** Its clearance is
   `F_eff`, and for an AGL goal at or below 50 m `F_eff` is the goal itself. Any point ahead
   higher than the ground beneath then fires `terrain_binding` at protective authority. So the
   routine deadband would never be seen at low level, where the terrain matters most (U38).
8. **The in-band test already equals the deadband.** `alt_band = max(10 % × goal, 10 m)`. A
   release threshold for item 6 cannot reuse it, or the mode would enter and leave on the same
   number.
9. **The pedal evidence is not all one way.** The s12 settled-sample regression gives 0.53–0.65
   pedal per unit collective above 0. The pilot's own level-off at 205 km/h (research note §2,
   T+12:15, collective +0.93 → −0.08) used 0.39. The first is 5374 settled samples of what the
   trim needed; the second is one hand-flown transient, SAU off. The plan follows the first and
   says how the re-fly checks it (section 4, U39).
10. **A two-slope feed-forward must be written as a position map.** If it is coded as "slope ×
    collective rate" with the slope picked by side, every crossing of the knee inside one frame
    leaves a small error, and the errors do not cancel. Written as `f(u_c now) − f(u_c before)`
    it is exact and bounded by collective travel, like today's single slope.
11. **Constants checked (widened rule).** Grepped `flight_profile.lua`, `fc_limits` and the law
    for rate, cap, floor, share, jerk, integral and band terms.
    - **Reused:** `alt_accel_cap_mps2` and `alt_accel_cap_fast_*` (U31), `protective_accel_cap_mps2`,
      `protective_w_cap_mps`, `vrs_*`, `w_ref_lead_max_mps`, `speed_give_floor_kmh`,
      `speed_give_max_delta_kmh`, `k_theta_speed_give`, `speed_give_capacity`, `k_phi_give`,
      `speed_accel_cap_mps2`, `limits.max_accel_mps2`, `goal_jerk_edge_mps3`,
      `goal_jerk_hover_mps3`, `k_speed_error`, `k_theta_trim`, `trim_hold_attitude_err_deg`,
      `k_theta_i`, `k_stick_from_collective` and its schedule, `k_pedal_from_collective_rate` and
      `_fast`, `k_vff_*`, `vff_min` (−0.5, a change from trim, not a lever position),
      `terrain_lead_s`, `terrain_tau_min_s`, `terrain_min_speed_mps`, `alt_band_*`.
    - **Kept, now a no-op at these values:** `terrain_ease_down_mps` (10) and the `terrain_return`
      flag. Removing them is a tidy-up for later, not this batch.
    - **No existing constant governs:** a routine rate target either way, a sink ceiling, a
      collective floor, a power share, a shortfall persistence time, an integrator error clamp for
      `t_p`, a speed integral, a nose-up jerk, a second pedal slope, or a terrain deadband. All new,
      listed under Tuning constants.
12. **Lua limits at the tip.** `law_update`: 176 locals of 200, 12 upvalues of 60, 134 register
    slots of 250. `format_trace_line`: 87 slots of 250. One construction site for the law state
    (`law_init_at_take`); `law_apply_goal` and `law_update` copy with `pairs`.

**Investigator not invoked (step 3).** Nothing here depends on an unverified DCS internal. Every
new term reads signals the law already reads.

### Affected Modules / Files

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — the vertical reference block (rate
  band, floor-aware descent, governor form, sink wall), the collective guard chain (routine
  floor), the speed shaper (balance, protective-only yield, nose-up jerk), the pitch trim and
  stick integrators, the pedal feed-forward helper, the terrain-follow hold, `law_init_at_take`
  and `law_apply_goal` (three new stored fields), `format_trace_line`.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — every new constant, each with a
  comment naming its source and sane range.
- `aircraft-layer/tests/test_flight_control_law.py`, `test_flight_control_lua.py` — tests below;
  **both** hand-written profile tables get every new field (implementer memory,
  `bl16-two-hand-profile-fixtures-mirror-new-fields`).
- `aircraft-layer/CLAUDE.md` (the `flight_control` bullet), `body-layer/ROADMAP/BL-16.md`,
  `docs/acceptance/<date>-bl16-s12-design-card.md`.
- **Not touched:** body-layer code, the wire, `flight_desired.lua`, the Hook, speech, mode 2, the
  break's set-and-hold collective, the hover law at `λ = 0`.

### Design Overview (diagrams)

**1. Who owns what, and how the four channels talk.** Nothing new crosses a subproject boundary.

```mermaid
flowchart LR
  subgraph BL["body-layer (unchanged)"]
    GOAL["goals on the wire:<br/>altitude, speed as IAS, heading, break"]
    LIM["limits: floor 50 m, VRS caps, bands"]
  end
  subgraph PROF["flight_profile.lua"]
    K["every new number in this batch,<br/>each with its source"]
  end
  subgraph LAW["flight_control.lua, mode 1 law"]
    ARB["ARBITRATION, in one place<br/>1 aircraft limits and controllability<br/>2 protective: floor, terrain, pedal ceiling<br/>3 routine"]
    V["VERTICAL<br/>owns the height and climb-rate reference<br/>and the collective"]
    S["SPEED<br/>owns the speed reference<br/>and the forward acceleration asked for"]
    P["PITCH<br/>owns the nose target<br/>and the stick trim"]
    Y["PEDAL<br/>owns the pedal trim<br/>and the pedal output"]
  end
  GOAL --> V
  GOAL --> S
  LIM --> ARB
  K --> LAW
  ARB -- "which rank flies the vertical" --> V
  V -- "out of power? how much of the climb is he getting?" --> ARB
  ARB -- "routine: acceleration takes a share<br/>protective: speed yields" --> S
  S -- "forward acceleration" --> P
  V -- "collective actually moved" --> P
  V -- "collective actually moved" --> Y
  S -- "speed falling" --> Y
```

**2. The vertical channel, top to bottom.** `NEW` marks this batch.

```mermaid
flowchart TB
  G["altitude goal"] --> SH["altitude shaper, kept<br/>accelerates at up to 2.0 m/s2 at speed"]
  SH --> BAND["NEW routine rate band<br/>climb at most 8 m/s<br/>sink at most 8 m/s<br/>slower close above the floor<br/>VRS caps below 50 km/h, kept"]
  FL["floor arrest: sinking and too close"] --> PICK
  TE["terrain ahead inside the floor clearance"] --> PICK
  PE["pedal at its ceiling"] --> PICK
  BAND --> PICK{"who flies the vertical?<br/>a protection whose need is real,<br/>otherwise routine"}
  PICK -- "protective" --> PW["up to 5 m/s2 and 12 m/s, unchanged"]
  PICK -- "routine" --> RW["reference stays inside the band"]
  PW --> GOV["power governor, kept<br/>reference stays within reach of what he achieves<br/>NEW: never turns a climb into a descent"]
  RW --> GOV
  GOV --> AUD["vertical acceleration asked for<br/>NEW routine sink wall: pulls back above 10 m/s"]
  AUD --> COL["collective<br/>NEW routine floor: not below 25 % lever<br/>rotor RPM, blade stall and engine guards still act last"]
```

**3. When the collective runs out: balance in routine flight, yield for protection.**

```mermaid
flowchart TB
  Q{"collective at its stop,<br/>or held back by a guard for over 1 s?"}
  Q -- "no" --> FULL["climb and acceleration both at full rate"]
  Q -- "yes" --> R{"floor or terrain protection binding,<br/>or a break?"}
  R -- "yes" --> YLD["UNCHANGED: speed yields<br/>nose back, speed reference falls to measured,<br/>at most 50 km/h below the commanded speed, never below 100"]
  R -- "no: routine" --> BAL["NEW balance<br/>f = share of the wanted climb rate he is getting<br/>acceleration is allowed the same share of its own rate<br/>never below 20 %"]
  BAL --> B1["speed reference keeps moving<br/>height reference follows what he achieves"]
  B1 --> B2["power comes back, for example at the level-off:<br/>both return to full rate"]
  YLD --> Y2["protection ends: speed returns through its shaper"]
```

Worked, at 200 km/h with the collective on its stop: if the power gives 70 % of both, he climbs at
about 5.6 m/s and accelerates at about 1.3 m/s². If he is getting only 3 of the wanted 8 m/s, the
acceleration is cut to 37 %, the nose comes up about 6°, and that buys about 6 m/s of climb back.

**4. Pitch on a speed change.**

```mermaid
flowchart LR
  SC["speed command"] --> SR["speed shaper"]
  SR --> J["jerk limit on the acceleration asked for<br/>nose-down onset: 5 m/s3, unchanged<br/>NEW nose-up onset: 1.5 m/s3"]
  J --> TD["nose target"]
  TD --> PD["stick = trim + gain x nose error - rate damping, kept"]
  TD --> TI["stick trim integrator<br/>NEW: sees at most 3 deg of nose error"]
  UC["collective actually moved"] --> FF["collective to stick feed-forward<br/>NEW: 0.1, was 0.3<br/>NEW: adds nothing while it would push<br/>the nose away from its target"]
  FF --> TI
  TI --> PD
```

**5. Pedal with the collective.** One map from collective position to pedal, with a knee at 0.

```mermaid
flowchart LR
  U["collective before and after this step"] --> F["pedal map f<br/>below 0: 0.35 per unit, unchanged<br/>NEW above 0: 0.6 per unit<br/>hover end: 0.6 both sides, unchanged"]
  F --> D["pedal moves by f after minus f before<br/>exact, bounded by collective travel"]
  D --> TY["pedal trim integrator"]
  D --> HR["hover pedal reference, same value"]
  BALL["ball and yaw loops"] --> TY
```

**6. Speed held on IAS.**

```mermaid
flowchart LR
  E["speed reference minus measured<br/>IAS above 80 km/h, ground speed near hover"] --> PT["proportional: nose down when slow, kept"]
  E --> IT["NEW integral into the nose trim<br/>about 10 s"]
  FR["frozen while: the speed reference is moving,<br/>the nose target is at its limit,<br/>speed is yielding or sharing power,<br/>a break is on, near hover"] --> IT
  PT --> TD2["nose target"]
  IT --> TD2
```

**7. Terrain following with the 10 % rule (AGL goals only).**

```mermaid
stateDiagram-v2
  direction LR
  FOLLOW: FOLLOW - today's behaviour. Height read from the ground beneath. Look-ahead climbs early.
  HOLD: HOLD (new) - level flight. Height read from a frozen ground datum. AGL may drift within 10 %.
  [*] --> FOLLOW: take, new altitude goal, break roll-out
  FOLLOW --> HOLD: AGL within 3 % of the set value, nothing ahead beyond 10 %, nothing binding
  HOLD --> FOLLOW: AGL off the set value by more than 10 %
  HOLD --> FOLLOW: a point ahead where he would be more than 10 % low
  HOLD --> FOLLOW: any protection binds, a break starts, ASL unreadable
```

Entering FOLLOW shifts the height reference by the drift it had accepted, so nothing steps: the
shaper sees a height error of up to 10 % and removes it through its usual S-curve. Entering HOLD
takes the ground beneath as the datum, so nothing steps there either.

**8. What the player should see, before and after.**

| command | sortie 12 | after this batch |
|---|---|---|
| descend 300 → 100 at 200 km/h | collective to minimum, 14 m/s, bottomed at 49 m | about 8 m/s, collective near 35 % lever and never below 25 %, level-off inside ±10 m |
| climb to 500, speed 250 | collective on the stop for 22 s, no acceleration until level | climbs at up to 8 m/s and accelerates at the same time; if power runs out, the same share of each |
| descend 500 → 300, speed 200 | acceleration stops part-way | accelerates through the descent; sink stays under 10 m/s |
| 250 → 150 | nose to +18° | nose comes up over about 1.3 s to about +7°, overshoot ≤ 3° |
| 150 → 250 | OK | unchanged |
| climb level-off at 150 km/h | nose 8° right, 12° left bank | heading within ±3°, bank within ±5° |
| "speed 250" | settles at 240 IAS | 250 ± 3 km/h IAS within about 30 s |
| "altitude 100" over ±8 m rolling ground | follows each bump | flies level; AGL reads 92–108 |
| "altitude 100" toward a 30 m rise | climbs when the look-ahead fires on any relief | climbs early for it, as today |

### 1. Routine descent and the vertical rate band

User, verbatim: *"In normal flight descend rate should be capped to something sensible that can be
easily recovered from. Definately not more than 10 m/s."* / *"descend rate - I fly about 8-10 m/s
at 200 km/h. That's about 30% of collective that I use."* / *"8 m/s in general unless slow speed
regime rules override it. Break turn is allowed to break this rule momentarily."*

**"Routine" in this section** means: no `floor_binding`, no `terrain_binding`, no `pedal_binding`
and no active break. Routine terrain following (`terrain_routine_binding`) is routine. One derived
flag, `routine_vertical`, computed where the bindings are resolved and read by every item below.

- **Rate band on the reference.** New pure helper `law_routine_rate_band(...)` returns
  `w_lo, w_hi`, and `w_ref` is clamped to `[w_lo, w_hi]` whenever `routine_vertical` is true,
  right after the braking-distance ceiling. **The braking-distance ceiling itself keeps today's
  scope, the plain shaper only.** The sortie-11 debug pass tried widening it to routine terrain
  following and it broke the early-climb case (at zero height error the ceiling is zero). Only the
  band is new for routine terrain following.
  - `w_hi = routine_climb_rate_mps` (8.0; section 2).
  - `w_lo = −routine_descent_rate_mps` (8.0), at every speed. The VRS clamp below 50 km/h stays
    where it is and stays a separate, later clamp, so the slow-speed rules override as the user
    said (4 m/s down to 25 km/h IAS, 2 m/s at zero).
  - **Slower close above the floor (finding 5).** `w_lo` is also bounded by
    `−√(2 × floor_approach_cap_frac × alt_accel_cap × max(h_m − F_eff, 0))`, with
    `floor_approach_cap_frac` 0.9 and `alt_accel_cap` the unscheduled cap the floor trigger itself
    uses. The routine reference then never plans a sink that the floor trigger would call too fast
    for the height left. It binds only within about 36 m of the floor. Far above the floor it is
    inactive.
- **Hard ceiling on the measured sink (the "sink wall").** In `routine_vertical`, with
  `sink_limit` = the limit in force (8, or the VRS cap) and `margin` =
  `routine_descent_rate_max_mps − routine_descent_rate_mps` (2):
  - `a_u_d += min(k_sink_ceiling × max(0, sink − sink_limit − margin), 0.3 g)`, `k_sink_ceiling`
    1.0 per second. Two m/s past the wall asks for 2 m/s² up.
  - while `sink > sink_limit + margin`, the collective may not go lower (candidate rate ≥ 0).

  The reference already pulls him back between 8 and 10 through the ordinary feedback. The wall is
  for a sink the reference did not ask for, such as the nose going down for an acceleration.
- **Collective floor.** In `routine_vertical`, the candidate rate is clamped to ≥ 0 while
  `u_c ≤ routine_collective_min` (−0.5, 25 % lever). It sits where the break's one-way clamp sits:
  after the nominal rate, **before** the guard chain. So the rotor-RPM ease can still lower through
  it (rank 1), it adds no shortfall, and a collective that is already lower (after a break) is not
  pushed up, only stopped from going lower. `collective_was_floored` becomes "at this floor" in
  routine flight (−1 otherwise), so the governor keeps the reference within reach of an aircraft
  that is held at the floor.
- **A break** is outside `routine_vertical`, so its held collective and its accepted sink are
  untouched. After roll-out the routine rules apply again: he may not lower further and the wall
  helps the arrest.
- **Not built: the vertical feed-forward during `floor_binding`** (the diagnosis's "arrest
  authority" item). With cause A fixed, the sink bounded and the floor-aware descent in, a routine
  descent should no longer reach `floor_binding`. Trigger to build it: the card's low-descent row
  dips more than 10 % below the floor.

Sane-values check: the band, the wall and the collective floor are routine rank. Each yields to a
protective binding (which leaves `routine_vertical`) and to every rank-1 guard (which acts after
them). None adds a new way to push the collective up past a guard.

### 2. Climb and speed change together

User, verbatim: *"in terrain avoidace case, yes. But there was no terrain to avoid here. In normal
flight law, both. It's a balance of course, you can't have max climb and max acceleration, but you
can have good climb and good acceleration at the same time. Max is not the point, balance is and
reaching derired values."*

- **A routine climb-rate target** (`routine_climb_rate_mps`, 8.0; `w_hi` above). This is what
  leaves power for the acceleration: the pilot climbed 8.5–10.5 m/s at about 200 km/h with the
  collective at 0.8–0.9, not on the stop. First cut until card block M2 measures it (U34).
- **"Out of power" is defined once.** `power_limited = u_c ≥ 0.999`, or a shortfall that has
  lasted `power_limited_persist_s` (1.0 s). New stored field `shortfall_s`: it grows by `dt` while
  `shortfall > 0` and is 0 otherwise. A short engine-schedule shortfall while the engines spool is
  therefore not "out of power" (cause D). The routine governor and the vertical feed-forward gate
  read `power_limited`.
- **Protection is unchanged, bit for bit.** While `terrain_binding` or `floor_binding` holds, and
  in a break, the governor, the yield (`v_ref`, `dv_ref`), `theta_speed_give` and the bank ease
  read the raw `shortfall > 0` exactly as today. The pedal "cannot hold altitude" trigger also
  keeps the raw condition (controllability rank).
- **Speed yields only for protection.** The yield and `theta_speed_give` are gated on
  `terrain_binding or floor_binding or is_break`. In routine flight `theta_speed_give` is 0 and
  `v_ref` is never pulled back. The bank ease under a large shortfall (`phi_scale`) is kept as it
  is in every case.
- **The balance (new, routine only).** New pure helper `law_power_balance(...)` returns
  `accel_scale`:
  - not `power_limited`, or not `routine_vertical`: 1.
  - otherwise, with `w_target` = the rate the routine reference wants for the height still to go
    (the braking ceiling inside the band, signed), `deficit = max(0, w_target − w measured)` and
    `span = max(|w_target|, routine_balance_min_span_mps)` (4.0):
    `f = clamp(1 − deficit / span, 0, 1)`, and
    `accel_scale = clamp(f × share / (1 − share), routine_accel_min_share, 1)` with
    `share = routine_power_share_accel` (0.5, an even split) and `routine_accel_min_share` 0.2.
  - `w_target` is used, not `w_ref`, because the governor holds `w_ref` near the measured rate, so
    `w_ref` no longer says what was wanted (finding 1). While routine terrain following binds,
    `w_target` is the larger of that and the look-ahead's own rate, inside the band.
- **Where the scale goes (finding 4).** Only on the accelerating side: `a_ref_v` is clamped to
  `[−speed_accel_cap, +speed_accel_cap × accel_scale]` and `dv_ref` to
  `≤ min(dv_cap, limits.max_accel_mps2 × accel_scale)`. Slowing down is never limited, because it
  helps the climb. `a_f_goal_s` follows through its jerk limit, so the nose moves smoothly when the
  scale changes.
- **In level flight too.** With `w_target` 0, an acceleration that makes him sink 2 m/s at full
  collective gives `f` = 0.5, so the nose eases up until he holds height. That is E6 (*"Accelerating
  tilts forward and raises collective, so the aircraft does not sink"*).
- **The governor, exact form.** In routine flight, while `power_limited`:
  `w_ref = min(w_ref, max(w + w_ref_lead_max_mps, 0))`, applied only when `w_ref > 0`. A climb
  reference can be cut to zero and no lower; a descent reference is not touched. The floored side
  is unchanged apart from reading the routine collective floor.
- **Both values are reached.** Neither reference freezes. When the climb levels off, the collective
  comes off its stop, `power_limited` ends and the acceleration returns to full rate. When the
  speed is reached, the nose comes back and the climb gets the power.
- **Why this is stable, and what would show if it is not.** The balance is a feedback from climb
  achieved to acceleration allowed. Its static loop gain at 200 km/h is about 1.4 (1.9 m/s² per
  8 m/s of climb, times about 5.8 m/s of climb per m/s²), through the nose-up jerk limit and the
  aircraft's pitch response. That is a comfortable margin on paper, not a measurement. If the card
  shows the nose nodding at a few seconds' period in a power-limited climb with acceleration,
  the first knob is `routine_balance_min_span_mps` (larger is softer).

### 3. Pitch on deceleration (cause C)

> **REVISED 2026-12-03** ("BL-B150 — fast breaks", Stage 1, below): the drop rule
> (`stick_ff_oppose_err_deg`) and the `k_stick_from_collective` schedule are removed. The stick
> counter becomes a speed table with a part that stays and a part that fades.

User: 250 → 150, *"initial pitch up is too strong"*; 150 → 250, *"OK"*.

- **Conditional integration on `t_p`.** `d_t_p = k_theta_i × clamp(theta_d − pitch,
  ±pitch_i_err_clamp_deg)`, 3.0°. The proportional term still sees the whole error. Only the trim
  stops charging on a target that is far ahead.
- **Not applied to `t_r`.** The diagnosis suggested the same for roll. Turns and breaks passed on
  sortie 11 with `t_r` as it is, and nothing in sortie 12 points at roll (debugger memory,
  `symmetric-fix-wider-than-evidence`). Trigger to build it: a bank overshoot on the card that
  tracks `t_r`.
- **The collective → stick feed-forward never pushes away from the target.** With
  `e = theta_d − pitch` (positive = nose must come up, aft stick positive): when
  `stick_ff_rate × e < 0` and `|e| > stick_ff_oppose_err_deg` (2.0°), this step's increment is 0.
  The dropped part is not made up later; the attitude trim covers it.
- **`k_stick_from_collective` 0.3 → 0.1.** In sortie 12a the term put in +0.42 and the trim took
  it all out within 4 s; the new state needed about +0.05…+0.1 for a collective change of about
  0.8. With the schedule's 1.33 the largest value is 0.133. Card block M1 measures the real size.
- **A slower nose-up onset.** `a_f_goal_s` changes toward less acceleration (nose coming up) at
  `goal_jerk_nose_up_mps3` 1.5 m/s³; changes toward more acceleration (nose going down) keep
  `goal_jerk_edge_mps3` 5.0, so 150 → 250 is unchanged. Both blend to the hover jerk with `λ` as
  today. A 1.9 m/s² deceleration then comes in over about 1.3 s, not 0.4 s (U36). No protective
  path goes through this ramp: a protective pitch-back uses `theta_speed_give` and the `v_ref`
  yield.

Expected size: the surplus in `t_p` at the moment the nose reaches its target falls from about 0.3
to under 0.1, which at 0.03 per degree is an overshoot of about 3° where sortie 12 had 11°.

### 4. Pedal at the climb level-off (cause E)

- **Two slopes, one map.** New pure helper `law_pedal_from_collective(u_c, lambda, profile)`:
  `f = k_down × min(u_c − knee, 0) + k_up × max(u_c − knee, 0)`, with
  `k_down = λ × 0.35 + (1 − λ) × 0.6`, `k_up = λ × k_pedal_from_collective_rate_fast_up + (1 − λ) ×
  0.6`, `k_pedal_from_collective_rate_fast_up` 0.6 and `knee = pedal_collective_knee_u_c` 0.0. The
  feed-forward this step is `(f(u_c after) − f(u_c before)) × rotor_dir`, computed once and read at
  both existing sites (`d_t_y` and the `pedal_hover_ref` nudge). At hover both slopes are 0.6, so
  the hover behaviour is unchanged. `k_pedal_from_collective_rate_fast_up = 0.35` restores today's
  law exactly.
- **The knee is at collective 0, not at "level trim".** The regression split its samples at 0,
  and level trim was 0 at 150–200 km/h. At 250 km/h trim is +0.2 and there is no data above it, so
  a speed-scheduled knee would be a guess.
- **Confidence is medium, and the evidence is mixed** (finding 9). How the re-fly confirms it:
  1. Card block F: climb level-off at 150 and 200 km/h. Pass: heading within ±3°, bank within ±5°.
  2. In the same trace, the new pedal fields: during the level-off the feed-forward should carry
     at least two thirds of the pedal change, and the ball integrator's share should be small.
     Today the feed-forward carries about half.
  3. The settled-sample regression is re-run on the re-fly trace. If the slope above 0 comes out
     at 0.5–0.65 again with Cause A gone, the number stands.
  4. If the nose now swings **left** at the level-off, 0.6 is too much: fall back toward the
     pilot's 0.39.
- **Side effect on breaks.** A break's collective drop that starts above 0 now takes out 0.6 per
  unit for that part (about 0.08 more left pedal for a drop from +0.3). Breaks passed on sortie
  11, so the card flies one each way (block I).

### 5. Speed is IAS (cause F)

User: *"speeds (except hover) are IAS, not TAS or ground speed."*

- The loop already closes on IAS above 80 km/h. Nothing about the signal changes.
- **A real integral on the speed error.** New pure helper `law_speed_trim_rate(...)` adds
  `−λ × k_speed_i × clamp(v_ref − v_m, ±speed_i_err_clamp_mps)` to `d_theta_i`, with `k_speed_i`
  0.15 °/s per m/s and the clamp at 3.0 m/s. Against the proportional term (1.58° per m/s) that is
  an integral time of about 10 s. The existing `−k_theta_trim × e_f` term stays.
- **Frozen (adds 0) while any of these holds:**
  - the speed reference is moving: `|dv_ref| > speed_i_dv_ref_max_mps2` (0.2);
  - `theta_d` is at its clamp and the term would push further;
  - speed is yielding for protection, or `accel_scale < 1`;
  - a break is active;
  - `v_ref − v_m` is not finite.

  The existing gates still apply after it: `theta_not_following` and the ±15° bound on `theta_i`.
- **Near hover it fades out with `λ`**, so the hover law is bit-identical at `λ = 0`.
- **Old deposits.** With `theta_speed_give` now 0 in routine flight (section 2), nothing leaves a
  standing nose-up bias in `theta_i` any more, and the integral removes what protection leaves.
- **Wording check, no behaviour:** grep the readbacks, `aircraft-layer/CLAUDE.md` and
  `body-layer/CLAUDE.md` for the speed goal's description and make them say IAS above hover speed
  and ground speed near hover.

Sections 3 and 5 move the same two integrators (`t_p`, `theta_i`) and are tested together.

### 6. Terrain following: the 10 % rule

User, verbatim: *"for terrain following, apply the 10% rule. If terrain elevation change affects
desired AGL by <=10%, ignore it. When the effect passes 10%, then climb/descend to match the
desired alt. Since terrain is not completely flat, this should be smoothed out with the probe
ahead behaviour, trying to maintain set AGL, but up to 10% temporary deviation is allowed."*

**Design: a HOLD mode beside today's FOLLOW mode** (diagram 7). Only for an AGL goal with a
readable ASL. A barometric goal is always FOLLOW, which is today's law.

- `D = terrain_follow_deadband_frac × AGL goal` (0.10). `D = 0` keeps the law in FOLLOW always:
  today's behaviour, bit for bit, and the batch's off switch for this item.
- **FOLLOW** is today's routine vertical channel, unchanged: height read from radar AGL, the
  routine look-ahead climbing early with its `a_ref_h ≥ 0` gate.
- **HOLD** reads the height from a frozen ground datum. Stored `ground_ref_asl` = the ground
  beneath at the moment HOLD began. The tracking height becomes
  `h_track = h_m + (ground beneath now − ground_ref_asl)`, which is the height above the datum, and
  it replaces `h_m` in one place only: the routine position feedback
  `k_alt_error × (h_ref − h_track)`. The reference and the measured rate are then in one fixed
  frame, so he flies level and the ground can rise and fall under him. The routine look-ahead
  branch is not evaluated in HOLD.
- **Everything protective keeps the true radar AGL**: `F_eff`, the floor trigger, the floor-aware
  descent bound, the break floor, the protective look-ahead, and `in_band_altitude`.
- **HOLD → FOLLOW** when any of:
  - `|h_m − AGL goal| > D` (the ground beneath has taken him more than 10 % off);
  - the existing look-ahead helper, called with the baseline `asl_m + D`, returns a demand: a
    fresh point ahead over which, flying level, he would be more than 10 % low;
  - `terrain_binding`, `floor_binding` or `pedal_binding`; a break; ASL or AGL not finite.

  On the switch, `h_ref` is shifted by `−(ground beneath now − ground_ref_asl)`. That keeps
  `h_ref − measured` continuous and hands the shaper the accepted drift as a height error, which it
  removes through its S-curve: *"climb/descend to match the desired alt"*.
- **FOLLOW → HOLD** when all of: `|h_m − AGL goal| ≤ terrain_follow_release_frac × D` (0.3, so 3 %
  of the set AGL; finding 8), the look-ahead helper at baseline `asl_m + D` returns nothing,
  `routine_vertical`, the plain shaper is flying (no routine terrain binding), and no commanded
  climb is in progress. `ground_ref_asl` is set to the ground beneath, so nothing steps.
- **Falling ground** is handled by the first HOLD → FOLLOW rule (he finds himself more than 10 %
  high and descends at the routine rate). There is no look-ahead for falling ground today and none
  is added.
- **A new altitude goal, a take and a break roll-out all start in FOLLOW**, so a commanded climb or
  descent is flown exactly as today and HOLD begins only once he has settled.
- **The routine rate band applies to FOLLOW too** (section 1). A slope steeper than 8 m/s of climb
  at his speed (14 % at 200 km/h) then lets the AGL shrink until the protective look-ahead takes
  over at the floor clearance. Rank order as intended; a change from M3, where routine following
  had no rate limit.
- **Low level (finding 7, U38).** With an AGL goal at or below 50 m the protective look-ahead does
  the following and fires on any relief. If U38 is yes, its trigger ignores points that stand no
  more than `floor_relief_deadband_frac × F_eff` (0.10, so 5 m at 50 m) above the ground beneath.
  Its demand, once it fires, is unchanged: clear the point by the full `F_eff`. This is the user's
  *"10% also for the floor, temporarily"* applied to the terrain clearance, and "a need must be
  real". If U38 is no, low-level flight stays as flown on the M3 card and the 10 % rule is seen
  only above 50 m.

New helper `law_terrain_follow(...)` holds the mode logic and returns the mode, the tracking
offset and the `h_ref` shift. It decides *when*; the shaper it feeds is unchanged.

### 7. Trace fields

All appended at the **end** of the trace line, after `vff_gate=`, so existing parsers keep working.
Each is a `dbg_*` or existing state field; none is read by the law.

| field | what |
|---|---|
| `h_m`, `alt_goal_m`, `alt_ref`, `speed_goal` | measured AGL and the goals (the diagnosis had to integrate `v_u` for heights) |
| `terrain_binding` | the protective terrain branch (was inferred from four side effects) |
| `a_u_goal_s`, `dv_ref` | the shaper outputs |
| `shortfall`, `shortfall_src` | the shortfall and which guard made it: bit flags, 1 RPM ease, 2 blade stall, 4 engine schedule, 8 travel stop |
| `ped_ball_p`, `ped_ball_i`, `ped_ff`, `ped_yaw_damp` | pedal components: ball proportional, ball integral increment, feed-forward increment, yaw damper |
| `n_meas` | the measured load factor step 1's ball weight uses (omit if step 1 logs it already) |
| `routine_v`, `w_target`, `power_limited`, `accel_scale` | sections 1 and 2 |
| `sink_wall`, `uc_floor` | the wall and the collective floor acting this step |
| `stick_ff_dropped`, `speed_i_rate`, `speed_i_frozen` | sections 3 and 5 |
| `tf_mode`, `tf_offset` | section 6: `hold`/`follow`, and the accepted ground drift in metres |

About 24 new arguments: `format_trace_line` goes from 87 to about 111 register slots of 250.

### Tuning constants (`flight_profile.lua`; each comment names its source and sane range; the law clamps the derived quantity)

| constant | first cut | source |
|---|---|---|
| `routine_descent_rate_mps` | 8.0 | user: *"8 m/s in general"*; range 2–10, clamped to ≤ the max below |
| `routine_descent_rate_max_mps` | 10.0 | user: *"Definately not more than 10 m/s"* |
| `k_sink_ceiling` | 1.0 per s | first cut: 2 m/s past the wall asks 2 m/s²; range 0–2; output clamped to 0.3 g |
| `routine_collective_min` | −0.5 (`u_c`; 25 % lever) | user's 30 % lever = −0.4, plus 0.1 of room for feedback (diagnosis); U35 |
| `routine_climb_rate_mps` | 8.0 | sortie 10: 8.5–10.5 m/s at ~200 km/h with the collective at 0.8–0.9; first cut until block M2; U34 |
| `floor_approach_cap_frac` | 0.9 | first cut: 10 % inside the floor trigger's own stopping test (finding 5); range 0.5–1.0 |
| `power_limited_persist_s` | 1.0 | diagnosis first cut; engine spool-up transients in s12c lasted under 1 s at a time |
| `routine_power_share_accel` | 0.5 | user: *"balance"*; first cut, an even split; range 0.2–0.8; U33 |
| `routine_accel_min_share` | 0.2 | first cut: "neither goes to zero"; 0.38 m/s², about 2° of nose |
| `routine_balance_min_span_mps` | 4.0 | first cut: half the climb target; larger is softer |
| `pitch_i_err_clamp_deg` | 3.0 | diagnosis first cut |
| `stick_ff_oppose_err_deg` | 2.0 | diagnosis first cut |
| `k_stick_from_collective` | 0.3 → **0.1** | s12a: needed +0.05…+0.1 of trim for Δ`u_c` ≈ 0.8; measured by block M1 |
| `goal_jerk_nose_up_mps3` | 1.5 | diagnosis 1.0–1.5; the pilot's pitch changes take seconds (research note §7); U36 |
| `k_pedal_from_collective_rate_fast_up` | 0.6 | s12 settled regression, 0.53–0.65 above 0; 0.35 = today; U39 |
| `pedal_collective_knee_u_c` | 0.0 | the regression's split point; level trim at 150–200 km/h |
| `k_speed_i` | 0.15 °/s per m/s | sized for ~10 s against the 1.58° per m/s proportional term; range 0–0.5; 0 = off |
| `speed_i_err_clamp_mps` | 3.0 | first cut: the size of the offset seen (about 10 km/h) |
| `speed_i_dv_ref_max_mps2` | 0.2 | first cut: about a tenth of the acceleration cap |
| `terrain_follow_deadband_frac` | 0.10 | user: *"apply the 10% rule"*; 0 = today's behaviour |
| `terrain_follow_release_frac` | 0.3 | first cut: back inside 3 % before HOLD resumes (finding 8) |
| `floor_relief_deadband_frac` | 0.10 if U38 is yes, else 0 | user: *"10% also for the floor, temporarily"* |

**Changed:** `k_stick_from_collective`. **Kept, no longer binding:** `terrain_ease_down_mps`.

There is no loader outside body-layer, so these are Lua-edited data. For each, the law treats a
non-finite or out-of-range value as the conservative end: a rate target falls back to its
maximum-bounded clamp, a share to its clamp limits, a deadband to 0 (today's behaviour).

**Non-finite inputs (standing rule).** No new value is parsed from outside the process. The new
terms read `measured.ias_mps`, `w_mps`, `h_m`, `asl_m` and `pitch_deg`. Each helper checks its
inputs with `law_is_finite` and takes the "missing" path: the balance returns 1 only when
`power_limited` is false and otherwise its minimum share; the speed integral adds 0; the stick and
pedal feed-forwards add 0; the terrain mode goes to FOLLOW; the sink wall adds 0 and leaves the
existing loops in charge.

### Co-moving Fields

Trigger checked: `tf_mode` tracks a mode, the altitude goal that resets it is written externally,
and two more stored fields must be seeded. Built by grepping the construction and goal sites at
`8c505a51`: the one state construction in `law_init_at_take`; `law_apply_goal`'s altitude branch
(where `terrain_return` and `climb_commanded` are written today); the break settle in `law_update`
(which rewrites `alt_goal_m`); every `fc_law = nil` (release, envelope, park, stop, reset).
`law_apply_goal` and `law_update` copy the state with `pairs`, so a field survives any step that
does not write it. **The split may add sites; the implementer re-greps after it.**

| Field | Written by | Transition / site | Must hold true after |
|---|---|---|---|
| `tf_mode` (NEW) | internal | `law_init_at_take` | `"follow"` |
| `tf_mode` | external (altitude goal) | `law_apply_goal`, any `alt_m` | `"follow"`, `ground_ref_asl = nil` |
| `tf_mode` | internal | break settle (goal = height reached) | `"follow"`, `ground_ref_asl = nil` |
| `tf_mode` | internal | break begins, any protective binding, ASL or AGL not finite | `"follow"`, and `h_ref` shifted by the accepted drift in the same step |
| `tf_mode` | internal | settled inside the release band, nothing ahead | `"hold"`, `ground_ref_asl` = ground beneath this step |
| `tf_mode` | — | speed, heading, turn `set` | untouched |
| `ground_ref_asl` (NEW) | internal | every site above | a finite number whenever `tf_mode` is `"hold"`, `nil` otherwise |
| `h_ref` | internal | HOLD → FOLLOW | `h_ref − h_m` equals the previous step's `h_ref − h_track` |
| `shortfall_s` (NEW) | internal | `law_init_at_take` | `0.0` |
| `shortfall_s` | internal | every `law_update` step | previous + `dt` if this step's `shortfall > 0`, else `0.0` |
| `v_ref`, `dv_ref` | internal | shortfall, routine | not pulled back; `dv_ref ≤ max_accel × accel_scale` |
| `v_ref`, `dv_ref` | internal | shortfall, protective or break | as today: `v_ref ≤ max(v_m, v_floor)`, `dv_ref ≤ 0` |
| every field above | internal | release, envelope, park, stop, reset | `fc_law = nil`; the next take rebuilds all |

`routine_vertical`, `w_target`, `power_limited`, `accel_scale`, `h_track` and the band are derived
every step and never stored. **Bit-exact at take** holds: every new term is a rate into an
integrator, a clamp on a reference, or an increment that is zero on the first step.

### `law_update` locals after the split

Rule for this batch: **each item's arithmetic lives in a pure helper, and the function that hosts
it gains at most the helper's return values.** Estimated additions to the hosting functions:

| item | new helper | locals added to its host |
|---|---|---|
| 1 | `law_routine_rate_band` | 3 (`routine_vertical`, `w_lo`, `w_hi`) |
| 2 | `law_power_balance` | 3 (`power_limited`, `w_target`, `accel_scale`) |
| 3 | none (two guards inside the pitch block) | 1 |
| 4 | `law_pedal_from_collective` | 0 (replaces the current call) |
| 5 | `law_speed_trim_rate` | 1 |
| 6 | `law_terrain_follow` | 2 (`h_track`, the `h_ref` shift) |
| 7 | none | 2 (`shortfall_src`, the pedal increments) |

About 12 in all, spread over the post-split functions. The implementer records `luac5.1 -l -p`
locals and upvalues for every law function before and after, and stops to report if any function
passes 150 locals or 45 upvalues. Five new helpers are five new upvalues wherever they are called.

### Tests (`aircraft-layer/tests/test_flight_control_law.py`, real-Lua toy plant)

The toy plant is simple and qualitative. These tests check direction and rough size. None is a
DCS match, and no plant coefficient is tuned to make a law number look good.

- **Item 1:**
  - Descent 300 → 100 at 100, 150, 200 and 250 km/h: `w_ref ≥ −8` throughout; measured sink ≤ 10;
    `u_c ≥ −0.5` throughout; level-off within ±10 m; no `floor_binding`. Red on today's law at
    200 km/h (reference peaks near 20 m/s).
  - Descent 300 → 50 and 300 → 30 at 200 and 250 km/h: `floor_binding` never true; lowest height
    ≥ 0.9 × the floor.
  - Sink wall: a forced nose-down during a descent takes the sink past 10: the collective does not
    lower, `a_u_d` rises, sink returns under 10.
  - At 40 km/h the VRS cap (4 m/s) still rules, and at 0 km/h 2 m/s.
  - Rank: a forced rotor-RPM warning lowers the collective through the routine floor; a
    `floor_binding` during a descent runs with today's authority; a break still holds its dropped
    collective below −0.5.
  - A break rolled out sinking at 12 m/s: collective never goes lower afterwards, arrest completes.
- **Item 2:**
  - Climb 300 → 500 at 200 km/h with a plant that has power to spare: `w_ref ≤ 8`, collective off
    its stop, `v_ref` reaches 250 during the climb.
  - Same with a power ceiling that cannot give both: both references advance the whole time; climb
    fraction and acceleration fraction within 0.2 of each other once settled; climb rate never
    negative; both goals reached. Red on today's law (`v_ref` creeps at about 0.2 km/h per second).
  - `law_power_balance` alone, as a table: not limited → 1; deficit 0 → 1; climbing 4 of 8 → 0.5;
    0 of 8 → 0.2; level, sinking 2 → 0.5; descending slower than wanted → 1; NaN → 0.2 only when
    limited.
  - A 0.5 s engine-schedule shortfall in routine flight changes neither `v_ref` nor `w_ref`.
  - Protective unchanged: the M3 terrain-climb test still shows `v_ref` yielding toward
    `speed_goal − 50 km/h` and never below 100; M3's "every climb" test (`climb 300` at 220 km/h
    with capped authority) is **rewritten** to assert the opposite for routine flight and is named
    as rewritten in `implementation.md`.
  - Governor: capped while climbing with `w_ref` +5 and `w` −8 gives `w_ref` 0, not −6; a descent
    reference is untouched.
  - Level acceleration at full collective with the plant sinking: the nose eases, sink ≤ 2 m/s.
- **Items 3 and 5, together:**
  - 250 → 150 in the coupled plant: peak pitch within 4° of the peak of `theta_d` (sortie 12: 11°);
    `theta_d` changes by ≤ 1° per step at onset. Red on today's law.
  - 150 → 250: pitch trace within 1° of today's law for the first 3 s (the accepted behaviour).
  - Direct: with a 10° nose error `d_t_p` equals `k_theta_i × 3`; the stick feed-forward is 0 when
    it opposes a 5° error and unchanged when it agrees.
  - Speed integral: plant with a trim pitch that changes with speed; hold 130, 200 and 250 km/h:
    IAS within ±3 km/h of the goal after 40 s, overshoot ≤ 5 km/h. Today's law sits about 10 low.
  - Each freeze condition, one at a time, holds the integral term at 0.
  - `λ = 0`: pitch and speed channels bit-identical to today.
- **Item 4:**
  - Direct: `Δt_y` for collective 0 → +0.5 is 0.30; for 0 → −0.5 it is −0.175; for −0.2 → +0.2 it
    is 0.07 + 0.12; a thousand small crossings of the knee leave `t_y` where it started.
  - `λ = 0`: 0.6 both sides. `_fast_up = 0.35`: bit-identical to today.
  - Coupled plant with a torque curve steeper above 0: climb level-off heading within ±3°. Red on
    today's law in that plant.
- **Item 6:**
  - Rolling ground ±8 m under an "altitude 100" cruise at 200 km/h: after settling, `tf_mode` is
    `hold`, ASL varies by ≤ 2 m, AGL stays within 90–110, collective varies by ≤ 0.05.
  - A 30 m step up 800 m ahead: FOLLOW before arrival, AGL never below 90 over the step, back to
    HOLD after.
  - Ground falling 30 m: FOLLOW once AGL passes 110, descends at ≤ 8 m/s, settles at 100.
  - The switch is bumpless: no step in `a_u_d` above 0.6 m/s² and none in `u_c` above 0.02 at
    either transition.
  - Relief sitting at the band edge: no more than one mode change per 5 s.
  - A new altitude goal, a break and a `floor_binding` each force FOLLOW in the same step.
  - Barometric goal, non-finite ASL, and `terrain_follow_deadband_frac = 0`: always FOLLOW,
    bit-identical to today.
  - If U38 is yes: "altitude 40" over ±3 m relief never sets `terrain_binding`; over a 10 m rise it
    does, and clears it by 40 m.
- **Item 7:** the trace line parses with every new field present; an old-format parser test still
  passes on the leading fields.
- **Standing:** bit-exact at take with `w_mps`, IAS and `v_g_f` away from their defaults; the
  sortie-12 Cause A regression table from step 1 stays green; every M3, break, hover and low-speed
  yaw test stays green unless listed above as rewritten.

### Implementation order (one batch)

0. **Check the ground.** Confirm step 1 and the split have landed, tick the "assumed from step 1"
   table, record the `luac5.1` counts, re-grep the construction sites.
1. **Trace fields (item 7).** No behaviour. Everything after it can then be read in a trace.
2. **Item 1.** `routine_vertical`, the band, the floor-aware bound, the sink wall, the collective
   floor.
3. **Item 2.** `shortfall_s`, `power_limited`, the protective-only yield, the balance, the governor
   form. The M3 "every climb" test is rewritten here.
4. **Item 3**, then **item 5**, then their joint tests.
5. **Item 4.**
6. **Item 6**, last, with `terrain_follow_deadband_frac` as its switch.
7. Docs (`aircraft-layer/CLAUDE.md`, `[[BL-16]]`), the IAS wording check, the card.

Built back to back: **one performance pass and one security pass after stage 7.** The split and
step 1 are separate batches with their own passes.

### Flight card blocks (branch `feature/bl16-lift-vector-law`; SAU per the built M4 sequence; air start)

Pass line throughout: ±10 % of the set AGL, temporarily, floors included. Blocks A–G and I are
flown over flat ground or water so terrain following cannot confuse them. Block D is flown high.

| block | flown | pass looks like |
|---|---|---|
| A | at ~200 km/h: "altitude 300", then "altitude 100"; repeat at ~250 and ~120 | sink about 8 m/s, never above 10; lever near 35 %, never below 25 %; level-off inside ±10 m; no second correction |
| A2 | at ~200 km/h from 300: "altitude 50", then "altitude 30" | slows the descent in the last ~35 m; never more than 10 % under the set height |
| B | at ~200 km/h: "altitude 100" → "altitude 500" | climb about 8 m/s, collective off the stop, level-off inside ±10 % |
| C | "altitude 500" from 300 at ~150, and during the climb "speed 250" | accelerates while climbing; nose stays down; no long pause; both reached |
| C2 | "altitude 300" from 500 at ~130, and during the descent "speed 200" | accelerates through the descent; sink under 10 m/s |
| D | **at ≥ 600 m AGL**: climbing to 800 at ~170, near the top "altitude 600" | tops out and comes down at about 8 m/s; no push-over, no bank; hand on the controls |
| E | 250 → 150, then 150 → 250, then 200 → 130 | nose comes up over about a second, no overshoot past a few degrees; 150 → 250 as on sortie 12 |
| F | at ~150 and ~200 km/h: climb 200 m and level off | heading within ±3°, bank within ±5° at the level-off |
| G | hold "speed 130", "speed 200", "speed 250" for 40 s each | IAS on the number, ±3 km/h |
| H | "altitude 100" over rolling ground; toward a clear rise; over falling ground; then "altitude 40" over gentle relief | flies level over gentle relief (AGL 90–110); climbs early for the rise; descends after the fall; at 40 m as U38 decides |
| I | one right and one left break at ~225 km/h, height to spare | as sortie 11: one slow nose dip, no wobble; note any new yaw |
| M1 | no flying: the settled-sample regression is re-run on this card's trace for stick trim and pedal against collective, by speed | sizes `k_stick_from_collective` and checks both pedal slopes; see U40 for the flown version |
| M2 | **hand-flown, mode off**: at ~200 and ~250 km/h climb 200 m as you normally would, holding speed; then once more accelerating 200 → 250 during the climb | your routine climb rate and lever position, and how you split climb and acceleration |

### Risks & Unknowns

- **The balance rule is new and its stability is argued, not measured** (section 2). The toy plant
  can show direction only. Block C is the check; the softening knob is named.
- **`routine_climb_rate_mps` 8 is a first cut from one flight.** Too low and climbs feel slow; too
  high and the collective is back on the stop and the balance does all the work. Block M2.
- **The collective floor is not a sink guarantee.** Where 25 % lever gives less than 8 m/s (slower
  speeds, nose high), he descends slower than 8. That is the safe side.
- **The reference steps from 8 to 4 m/s when IAS falls through 50 km/h in a descent.** Today's
  step there is larger (unlimited to 4). Not changed; visible in block A only if flown slow.
- **The pedal slope rests on a regression taken while Cause A was disturbing the collective**, and
  one pilot data point disagrees (finding 9). Four checks are named in section 4.
- **The knee at collective 0 is wrong at 250 km/h if the real knee follows trim** (+0.2 there).
  Block M1's regression by speed would show it.
- **Not building the `t_r` clamp** leaves a possible bank overshoot of the same kind as the pitch
  one. Trigger named in section 3.
- **Item 6 changes a channel that passed its terrain flight.** Guards: FOLLOW is today's code path
  unchanged; every protective path keeps true AGL; one constant turns HOLD off.
- **In HOLD the aircraft does not react to ground rising under it until 10 % is used up.** At
  "altitude 60" that is 6 m. The floor trigger still watches true AGL, and with a level flight path
  it needs an established sink to fire, so a slow rise under a level aircraft is caught by the
  HOLD → FOLLOW rule, not by the floor. Accepted by the user's *"10% also for the floor,
  temporarily"*.
- **Routine following now has the 8 m/s climb band.** On a sustained slope steeper than that he
  loses AGL until protection takes over at the floor clearance.
- **Radar AGL over forest** moves the HOLD/FOLLOW tests by the canopy height where the radar reads
  the canopy. Unmeasured, as in M3.
- **U38 is the first tolerance on a protective trigger itself** (added 2026-12-01 at the plan
  check's request). Ground avoidance now ignores a point standing no more than 10 % of `F_eff`
  above the ground beneath: 5 m at 50 m, 4 m at "altitude 40", 3 m at "altitude 30". At or below
  50 m `F_eff` is the goal itself, so this is the least margin anywhere in the envelope, and the
  tolerance is a fixed fraction of a small number. Its demand, once it fires, is unchanged (clear
  by the full `F_eff`), and it stays a pure terrain-elevation test, never the goal. Accepted by the
  user's *"10% also for the floor, temporarily"*. What would show it is wrong: a dip below 90 % of
  a low set AGL over small relief on card block H. `floor_relief_deadband_frac = 0` restores the
  M3 trigger bit for bit.
- **The step-1 assumptions.** If step 1 did less than the table says, parts of this batch rest on
  unbounded values. Stage 0 exists for that.
- **Unverified:** every first-cut constant; `aoss` reading 9–10° in settled flight (diagnosis, not
  pursued, not used here).

### Second-order effect

The routine band and the balance become what any later goal flies through: an attack-run
alignment, the hover commands of `[[BL-B144]]`, a route to waypoints (`[[BL-B143]]`). A later
feature that needs a faster climb or descent than 8 m/s must say it is protective or state its own
rate. HOLD/FOLLOW also gives a future low-level route a ready "fly level over small relief" mode.
When this batch merges, step 10 applies to `plans/flight-control/plan.md` (history only) and to
`[[BL-B144]]`, whose hover "move up/down" should be checked against the routine band.

### Decisions Requiring User Input

**Answered 2026-12-01.** Reviewed as the throwaway artifact
https://claude.ai/artifact/RRYDAkW6338FwYE9oVVKzg. User, verbatim: *"U40 - B / Others as
recommended."* So:
- U33–U39 and U41 are as recommended.
- U40: **option (b)**, the collective-step calibration flag. It is built with this batch as a
  testing aid: a separate commit, off by default, no normal-flight behaviour change. Petrovich flies
  the collective-only steps, so the user does not need to hand-fly block M2. Main-loop reading of
  "B": the flag replaces the hand-flown measurement as the sizing source for U33/U34. Block M1's
  settled-sample regression still runs on the re-fly trace.
- **Routine climb rate, user, verbatim, 2026-12-01:** *"Last I checked, I climbed at 8-10 m/s at
  ~220 km/h. You can use that as general guideline."* This confirms U34's 8 m/s routine climb
  target as the general guideline. The pilot's own range is 8–10 m/s at ~220 km/h, consistent with
  sortie 10's 8.5–10.5 m/s at ~200 km/h. The U40(b) flag's steps refine it if needed.

- **U33: When the power cannot give both the climb and the acceleration, each gets the same share
  of what it asked for** (for example 70 % of the climb rate and 70 % of the acceleration), and the
  acceleration never drops below 20 %. — recommend: yes, an even split as the first cut; why: it is
  your *"balance ... reaching derired values"* made into one rule, it cannot starve either one, and
  one number (`routine_power_share_accel`) leans it toward climb or speed after block C. Your own
  sortie-10 climb at T+2:40 kept nearly the whole climb (8.5 m/s) and took a modest acceleration
  (0.5 m/s²), which may mean you would lean it toward climb.
- **U34: Routine climb target 8 m/s at every speed, until block M2 measures yours.** — recommend:
  yes; why: sortie 10 shows 8.5–10.5 m/s at about 200 km/h with the lever at 80–90 %, and a target
  below the maximum is what leaves power for the acceleration.
- **U35: The collective floor in a routine descent is 25 % lever, a little under your 30 %.** —
  recommend: yes; why: the feed-forward aims at about 35 % for 8 m/s and the feedback needs some
  room below it. The cost: where 25 % gives less than 8 m/s he descends slower. Say if you want
  30 % exactly.
- **U36: The nose comes up for a deceleration over about 1.3 s (it took 0.4 s on sortie 12); the
  nose-down for an acceleration stays as it is.** — recommend: yes; why: you called the pitch-up
  too strong and the 150 → 250 OK, and your own pitch changes take seconds.
- **U37: Terrain following becomes two modes: level flight over a frozen ground datum while the AGL
  stays within 10 %, and today's following once it does not.** — recommend: yes; why: a deadband on
  the look-ahead alone would not stop him following every bump, because the height hold reads the
  ground beneath (finding 6). The alternative is the small version (stop the look-ahead firing on
  tiny relief, keep following the ground): cheaper, safer, and not what you described.
- **U38: At or below 50 m, should the ground-avoidance look-ahead also ignore relief of up to 10 %
  of the floor (5 m at 50 m)?** — recommend: yes; why: without it, low-level flight never shows the
  10 % rule, because the protective look-ahead fires on any relief there; you said *"10% also for
  the floor, temporarily"*. No keeps low-level flight exactly as flown on the M3 card.
- **U39: Build the second pedal slope (0.6 above collective 0) now, at medium confidence?** —
  recommend: yes; why: 5374 settled samples say the trim needs it, and the re-fly checks it four
  ways; one constant restores today's law. Against: your own level-off used 0.39.
- **U40: The two measurement cards.** (a) Block M2, hand-flown climb and climb-with-acceleration —
  recommend: fly it with this card or before it; why: it sizes U33 and U34 the way your descent
  number sized the sink. (b) Collective-only steps flown by Petrovich need a calibration flag that
  freezes his vertical loop (a testing aid, main loop) — recommend: not yet; first re-run the
  settled-sample regression on the re-fly trace (block M1), and build the flag only if that is
  inconclusive.
- **U41: Fly items 1–5 and item 6 on one card?** — recommend: one card, blocks A–G and I over flat
  ground first, block H (terrain) last; why: item 6 cannot disturb the flat-ground blocks, and one
  constant turns it off if block H misbehaves.

## Full law review decisions (2026-12-01)

From `review-2026-12-01-mode1-full-law.md` (finding 1b, Q2, re-review R3). User answers, verbatim,
2026-12-01: *"1 - in very hard acceleration with full collective, yes. But we're not building
that, so for Petrovich, slow speed only suffices. 2 - ramp, please 3 - agreed"*

- **U42 (1b): the pedal-ceiling collective ease acts only below `pedal_recovery_speed_kmh` (60 km/h
  IAS).** Above it, a "pedal at the stop" reading is treated as a wrong belief, not a reason to hold
  the collective back. The real case at speed (very hard acceleration on full collective) is not a
  manoeuvre Petrovich flies.
- **U43 (Q2): the routine sink limit ramps** from the VRS value at 50 km/h IAS (4 m/s) linearly to
  the routine band (8 m/s) at 80 km/h IAS, instead of stepping at 50. The 80 km/h end is the
  user's sortie-8 line, *"80 km/h is not hover speed, not vortex ring territory yet either"*. The
  slower VRS rules below 50 km/h are unchanged.
- **U44 (R3): a held output releases the take.** When `write_outputs` holds an axis because its
  target is non-finite for longer than about 1 s (first cut), mode 1 hands control back with a
  stated reason, instead of holding the axis while the status reads "active".
- **U45 (finding 3 vs U36): keep the nose feed-forward on `dv_ref` for both directions.** The plan
  check (`alignment.md`, 2026-12-01) found that finding 3's fix also moves the 150 → 250 side, which
  U36 had promised to leave alone: peak nose-down ~13° instead of ~11° (toy plant), speed lag ~9
  instead of ~25 km/h. Asked, with the recommendation to keep it; user, 2026-12-01: *"keep it"*. If
  150 → 250 flies too aggressive, tame that side on its own; do not restore `a_ref_v`.

## Sortie 14 design pass (2026-12-01)

Petrobrain is a hobby add-on for the DCS World video game; everything here is the simulated Mi-24P
in that game. This section is a plan amendment. No law code was changed; every number comes from
scratch copies of the law at `69462245` on the sortie-12 toy plant (`_S12_PLANT_LUA`, shipped
profile). The toy plant shows direction and rough size, not DCS numbers.

**Already decided, built separately, assumed here** (fix 2; user, verbatim, 2026-12-01: *"as
recommeded"*; source `docs/acceptance/2026-11-30-sortie-feedback.md`, Sortie 14):

- **U46:** the climb/speed power share eases continuously from collective 0.8 (constant
  `routine_power_soft_collective`; off value 1.0 restores the relay).
- **U47:** routine acceleration lowered from 2.0 to 1.4 m/s² (law `speed_accel_cap_mps2` and
  body-layer `MAX_ACCEL_MPS2`), what the aircraft delivered level in DCS (~1.3 m/s², sortie 14).

### Goal

Bring back the just-in-time terrain climb that passed M3, and make the two protective gates that
flicker (floor protection at a low goal, floor protection inside a break) hand the collective over
without a step or a one-way drift, with block H and every break-floor test still passing.

### Value against effort (step 1a)

All three are worth building and none is large. Item 2 turned out smaller than its brief: the cause
is one bookkeeping rule in the vertical feed-forward, not the floor trigger. Item 3 is one condition.
Item 1 is the real work (one new helper, one new state term, about 40 lines), and it replaces a
branch rather than adding beside it.

### What the code and the prototypes show (step 3a)

Existing constants that already govern these, reused rather than duplicated: `terrain_lead_s` (2.0 s,
named for the collective's lag), `terrain_min_speed_mps`, `alt_accel_cap_routine`, the routine band
(`routine_climb_rate_mps`), `w_ref_lead_max_mps`, `collective_ff_rate_max_per_s`,
`floor_relief_deadband_frac` (U38's 10 % for terrain relief), `terrain_follow_deadband_frac`
(HOLD/FOLLOW). Three new constants are proposed below; no existing one fits them.

Three findings that change the briefs:

1. **The M3 reference law also overshoots the crest.** The law at `6f77c712` holds the low side
   (lowest 99.7 m at "altitude 100") but tops out at 112–125 m after a 30 m rise, and 148 m after a
   100 m rise. So "as it was" is not the target; the 10 % rule on both sides is.
2. **Finding 6's wind-up is not what holds the aircraft down.** The vertical feed-forward follower
   is. After any gust at "altitude 50" the current law ends **stuck at 47.0–47.9 m with floor
   protection on for 95 % of the next 34 s**. Tying `w_ref` to the aircraft at the hand-back changed
   nothing measurable (and raised the overshoot after a strong gust from 54.5 to 60.5 m), so it is
   not proposed. Re-basing the follower across a protective closure fixes it alone.
3. **A trigger change alone is unsafe**, as the implementer found: the 10 % dip line without the
   follower fix ends stuck at 43.7 m after a 6 m/s gust.

### Design Overview (diagrams)

**Before** (law at `69462245`). The three marked boxes are this pass.

```mermaid
flowchart TD
  G["altitude goal (AGL)"] --> SH["routine shaper<br/>a_ref_h"]
  SH --> F{"sinking, and height above the floor<br/>under the stopping distance?"}
  F -- yes --> FB["FLOOR protection<br/>REPLACES the demand<br/>binds on any sink below the floor (item 2)"]
  F -- no --> T
  FB --> T{"ground ahead needs more?"}
  T -- yes --> TB["TERRAIN protection (raises only)"]
  T -- no --> R
  TB --> R{"routine look-ahead:<br/>shaper not braking?"}
  R -- yes --> RB["routine following<br/>closes after one step (item 1)"]
  R -- no --> W
  RB --> W["integrate w_ref<br/>braking ceiling, rate band"]
  W --> FF["vertical feed-forward follower<br/>always tracks; its change is added<br/>only while the gate is open"]
  FF --> X["a gate that flickers adds<br/>only the drops (items 2, 3)"]
  X --> BR{"break?"}
  BR -- yes --> BH["hold blend, one-way window<br/>window closes at roll-out:<br/>a protective raise is taken back (item 3)"]
  BR -- no --> L
  BH --> L["LIMITS, always last"]
```

**After.** Rank order unchanged: limits last, protection only raises, routine below both.

```mermaid
flowchart TD
  G["altitude goal (AGL)"] --> SH["routine shaper, in the AGL frame<br/>damps w_ref minus w_tf"]
  GR["ground on the track,<br/>next 4 s of flight"] --> TF["w_tf: the ground's rise rate<br/>rises only, slewed at the routine cap<br/>0 in HOLD, in a break, for a baro goal"]
  TF --> SUM
  SH --> SUM["w_ref = shaper rate + w_tf<br/>one routine cap on the sum"]
  SUM --> F{"sinking, and height above the<br/>arrest line under the stopping distance?<br/>(line = floor, or floor minus U48's dip)"}
  F -- yes --> FB["FLOOR protection<br/>max(shaper, needed): raises only"]
  F -- no --> T
  FB --> T{"ground ahead needs more?"}
  T -- yes --> TB["TERRAIN protection (unchanged)"]
  T -- no --> W
  TB --> W["braking ceiling on the AGL part<br/>rate band on the sum"]
  W --> FF{"protection bound this step<br/>or the step before?"}
  FF -- yes --> RB["follower re-based to its target<br/>nothing added"]
  FF -- no --> AD["follower's change added (as today)"]
  RB --> BR{"break?"}
  AD --> BR
  BR -- yes --> BH["hold blend, one-way window<br/>open from the roll-in peak to the break's end"]
  BR -- no --> L
  BH --> L["LIMITS, always last"]
```

**The just-in-time climb, as a timeline** (30 m rise, "altitude 100", 200 km/h).

```mermaid
sequenceDiagram
  participant Gd as Ground ahead
  participant Law as Vertical law
  participant Ac as Aircraft
  Note over Law: HOLD, flying level
  Gd->>Law: a point ahead would leave him over 10 % low
  Law->>Law: HOLD to FOLLOW (as built)
  Gd->>Law: the rise enters the 4 s window
  Law->>Ac: w_tf ramps up: collective comes in before the slope
  Note over Ac: lag of about 2 s: the climb starts at the foot
  Gd->>Law: the crest enters the window
  Law->>Ac: w_tf ramps down: collective eases before the crest
  Note over Ac: arrives level at the top, AGL within 10 %
  Law->>Law: FOLLOW to HOLD once settled (as built)
```

**Floor protection in a break, after.** The collective only steps up.

```mermaid
stateDiagram-v2
  [*] --> RollIn: break commanded
  RollIn: Roll-in (collective lowered to the hold)
  Held: Held (no lowering until the break ends)
  Arrest: Floor arrest (collective raised as needed)
  RollIn --> Held: turn rate reaches its peak
  Held --> Arrest: sink too fast for the height left
  Arrest --> Held: sink inside the line, collective stays where the arrest left it
  Held --> [*]: heading reached, routine law lowers at routine rates
```

### Item 1 — the just-in-time terrain climb (finding 2)

**Mechanism of the defect.** The routine look-ahead asks for `(point + goal − altitude) / tau`, a
rate that contains the goal. It needed the `a_ref_h >= 0` gate to stop a commanded climb reading as
terrain (sortie 11), and that gate closes it one step after it starts, because its own climb makes
the shaper brake. The frame is also mixed: `w_ref` is a rate over the world, `h_ref` a height over
the ground, so on a slope the two disagree by the ground's own rise rate.

**Design.** Holding an AGL over rising ground means flying the ground's vertical rate. So the
reference gets that rate as its own term, and the shaper works in the AGL frame.

- New pure helper `law_terrain_rise_rate(terrain, ground_asl, v_f, profile)`. It returns
  `v_f × (ground at v_f × T ahead − ground beneath) / (v_f × T)`: the ground's mean rise rate over
  the next `T` seconds of flight. The ground at that distance is interpolated between the two grid
  rows around it; if the grid ends sooner, the farthest row and its own distance are used. Rises
  only (never negative). 0 below `terrain_min_speed_mps`, with no fresh grid, or for any non-finite
  input.
- `T = terrain_follow_window_s`, **4.0 s** (new constant; first cut = 2 × `terrain_lead_s`, so the
  window's mean lead equals the collective's measured lag of about 2 s; range 2–6; off value 0).
- Only points near the track count: `|lateral offset| ≤ terrain_follow_half_width_m` (**100 m**, new
  constant; half the grid's 200 m column spacing; U49). `run_active_frame`'s projection adds the
  lateral offset as a third element of each point; a point without one counts as on the track.
- New state `w_tf`: slewed toward the helper's value at `alt_accel_cap_routine`, clamped to the
  routine band. Its target is 0 in HOLD, in a break and for a barometric goal.
- The shaper damps the AGL part, `w_ref − w_tf`. `w_ref` gains `w_tf`'s change each step, and the
  sum of the shaper's and the terrain's acceleration is clamped to the routine cap. The braking
  ceiling bounds the AGL part. `h_ref` integrates the AGL part. The rate band, the VRS caps, the
  governor and the vertical feed-forward keep reading the whole `w_ref`, so the collective
  feed-forward for the climb comes for free.
- The old routine branch, its `a_ref_h >= 0` gate and `terrain_routine_binding`'s `h_ref` snap are
  removed. `a_ref_is_plain_shaper` no longer excludes routine following. The trace keeps
  `terrain_routine` as `w_tf > 0`, and gains `w_tf`.
- "A goal is not terrain" holds by construction: the helper never reads the goal.
- The window sums to the real rise (a moving average of the ground's rate), which is why it does
  not overshoot the way prototypes A and B did.
- Protection's look-ahead is unchanged.

**Prototype numbers** (lowest / highest AGL; goal 100 unless stated).

| scenario | now | M3 law `6f77c712` | design, T = 4 s | T = 2 s |
|---|---|---|---|---|
| 30 m over 300 m (10 %), 200 km/h | 72.9 / 106.0 | 99.7 / 124.7 | **91.5 / 111.0** | 97.2 / 104.5 |
| 30 m over 600 m (the xfail test) | 79.0 / 105.4 | 99.8 / 119.6 | **92.0 / 105.5** | 96.0 / 102.9 |
| 30 m over 1200 m | 89.2 / 103.6 | 99.8 / 112.5 | **95.0 / 102.7** | 97.4 / 101.5 |
| 30 m over 300 m, 120 km/h | 76.2 / 105.8 | 99.8 / 124.5 | **91.7 / 107.5** | 96.5 / 104.0 |
| goal 200, 60 m over 600 m, 250 km/h | 151.4 / 211.6 | 199.1 / 239.0 | **185.3 / 213.2** | 195.2 / 205.8 |
| 30 m cliff | 70.2 / 106.2 | 95.2 / 130.5 | **90.2 / 119.7** | 78.4 / 108.1 |
| 100 m over 1000 m | 58.6 / 103.5 | 99.0 / 148.3 | **89.1 / 119.0** | 95.7 / 119.0 |
| 200 m over 1000 m (20 %, over the 8 m/s band) | 51.7 / 161.6 | 98.8 / 196.6 | 69.7 / 165.1 | 74.0 / 165.1 |
| rolling ±15 m over 1500 m | 77.0 / 123.1 | 91.5 / 128.7 | 89.6 / 118.2 | 91.0 / 118.1 |
| descent 200 → 100 on a steady 5 % upslope, height after 120 s | 85.4 | 105.8 | **100.0** | 100.0 |
| climb 128 → 265 over rolling ground, 150 km/h (sortie 11's shape), highest | 272.7 | 310.6 | 277.0 | 274.4 |
| 8 m bump (stays in HOLD) | 92.0 flat | — | 92.0 flat | 92.0 flat |
| goal 50, 30 m over 600 m (protective look-ahead does this one) | 49.8 / 69.5 | 49.9 / 69.6 | 49.8 / 69.5 | — |

- The toy plant's lag is about 1 s, so it prefers T = 2. DCS's lag is about 2 s, which is what
  T = 4 is sized for. The re-fly decides; one constant.
- A rise over 50 m still brings the protective look-ahead in early (it starts up to 16 s out),
  which is where the 119 m at the crest comes from. Unchanged, and far below the M3 law's 148.
- After a crest he may settle a few metres low (93–96 m): HOLD begins once the rise left is under
  10 %. That is the 10 % rule as built and as passed in block H.
- The high side after falling ground (118 m) is today's behaviour: falls are followed by feedback
  only. Rises only is a stated first cut.

**Off value.** `terrain_follow_window_s = 0` gives no routine early climb at all (feedback and the
protective look-ahead only). It does not restore the gated branch, which is removed as the defect.

**Tests** (red on the law at `69462245`, green after; toy plant).

- `test_altitude_100_over_a_30_m_rise_stays_within_10_percent`: remove the strict xfail (78.9 → 92.0).
- New: the same three rises stay under 110 m at 600 m and 1200 m and under 115 m at 300 m (the
  10 % slope; measured 111.0), and over 90 m in all three.
- New: descent 200 → 100 over a 5 % upslope ends within 10 % of 100 (now 85.4).
- New: a commanded climb over flat ground keeps `w_tf` at exactly 0, and the climb over rolling
  ground tops out no more than 5 % past the goal plus the terrain's own swing (now 272.7; design
  277.0; M3 law 310.6).
- New, on the helper: a point outside the half-width, a non-finite `d`, height or lateral offset,
  a speed under the minimum and a non-finite ground each give 0; a grid that ends before the window
  uses its farthest row.
- New: `w_tf` is 0 in HOLD, in a break and for a barometric goal, and never negative.
- New: window 0 gives `w_tf` 0 on every step.
- Rewritten (asserts on the removed branch):
  `TestU21RevisedGroundOnlyTerrainGate::test_a_genuine_upslope_fires_the_routine_branch_capped_never_the_protective_one`
  becomes "a genuine upslope raises `w_tf`, never past the band's top, and terrain protection stays off".
- Re-recorded, each because the state gained fields: the BL-B147 golden, item 6's off-values digest
  and the calibration's off-by-default digest. Shown matching at the commit before.
- Both hand-profile fixtures get the new constants.

### Item 2 — floor protection at a goal at or below the floor (finding 6)

**Mechanism.** The follower `u_c_vff` tracks its target on every step, but its change is added to
the collective only while the gate is open, and the gate is closed on a floor-protection step.
During a bind `w_ref` integrates the floor's demand, so the target rises and the rise is dropped.
On release the braking ceiling cuts `w_ref` back, the target falls, and the fall is added. Each
bind and release lowers the collective a little, the aircraft sinks, and floor protection binds
again.

**Design, two parts and one decision.**

- **(a) Re-base the follower across a protective closure.** On a step where the plain shaper is not
  flying (floor, terrain or pedal binding), and on the first step after, the follower is set to its
  target and nothing is added. One new state flag, `vff_rebase`. Power-limited, floored and break
  closures behave as today. The wider form (re-base on every closure) was prototyped and rejected:
  it failed `test_power_limited_climb_shares_the_power` (climb dipped to −0.58 m/s).
- **(b) `max` instead of replace** in the floor branch: `a_ref_final = max(a_ref_h, needed)`. One
  line. A protective branch then only raises, as the terrain branch already does.
- **(c) U48: an arrest line a little under the floor.** Outside a break, floor protection triggers
  on, and aims at, `F_eff × (1 − floor_dip_tolerance_frac)`. New constant, off value 0. The routine
  shaper still holds the floor itself, so the band between is the routine law's.

**Prototype numbers** ("altitude 50", 200 km/h).

| | now | (a) + (b) | + dip 5 % | + dip 10 % | dip 10 % alone |
|---|---|---|---|---|---|
| 10 min hold: floor protection on / toggles | 54.2 % / 660 | 5.7 % / 14 | **0 % / 0** | 0 % / 0 | 0 % / 0 |
| same, lowest | 47.41 | 49.61 | 49.94 | 49.94 | 49.94 |
| same at "altitude 30": toggles | 617 | 270 | 0 | 0 | 0 |
| gust −3 m/s for 6 s: lowest / 30 s later | 47.6 / **47.6** | 48.9 / 49.8 | 47.2 / 49.7 | 44.8 / 49.8 | 44.8 / 49.8 |
| gust −6 m/s for 6 s: lowest / 30 s later | 47.0 / **47.0** | 48.4 / 49.8 | 46.3 / 49.1 | 44.4 / 49.4 | 43.7 / **43.7** |
| same, floor-protection steps of 1200 | 1137 | 292 | 77 | 81 | 1040 |
| same, fastest lever drop | 1.41 /s | 1.11 /s | 0.60 /s | 0.53 /s | 1.33 /s |
| descent 300 → 50 with 4 m/s extra sink: lowest | 49.5 | 49.6 | 47.3 | 47.2 | — |
| gust −6 m/s at "altitude 100" (routine law alone): lowest / highest | 88.8 / 106.3 | same | same | same | same |

- (a) + (b) remove the defect. What is left without the dip is 14 short protective episodes in ten
  minutes of plain level flight, each with no real sink behind it.
- The step in the goal acceleration at release stays at most the routine cap (2 m/s², bounded by
  the sortie-14 fix 1 and finding 4 clamps). It moves the collective's rate, not the collective.

**Tests.**

- New, red now: after a 3 m/s and a 6 m/s gust at "altitude 50" the height is back within 1 m of 50
  thirty seconds later (now 47.6 and 47.0).
- New, red now: ten minutes at "altitude 50" has at most 30 floor-protection edges and stays above
  49 m (now 660 and 47.4). With U48 at yes: zero edges.
- New, red now: across one bind-and-release with the collective otherwise still, the follower's net
  contribution is 0.
- New: on a bind step `a_ref_final` is never under `a_ref_h` (red now with a small sink under the
  floor and the shaper wanting up).
- Must stay green: `test_power_limited_climb_shares_the_power`, every
  `TestLV2ReworkRealAircraftNeverCrossesTheFloor` case, the three sortie-14 tests.
- Re-recorded for (a): the golden and the calibration digest; for (b): item 6's off-values digest.
- U48 at yes rewrites five tests that assert the arrest line is the floor:
  `TestFloorProtectionGeneralCase::test_a_plain_altitude_command_to_the_floor_arrests_a_developed_sink`
  (three cases), `TestFlyLikeThePilotU31DecouplesTriggersFromRoutine::test_floor_binding_engages_at_the_same_height_regardless_of_u31`
  and `TestS12RoutineDescentBand::test_floor_binding_runs_with_protective_authority`. Each keeps its
  assertion against the new line, and gains an off-value twin against the floor.

### Item 3 — break hold against floor protection (3c)

> **REVISED 2026-12-03** ("BL-B150 — fast breaks", Stages 2 and 3, below): U50's one-way window
> stays, but a rank-1 nose guard may lower through it, and the height-lost budget is no longer a
> protective line (the eased bank now stays eased, so there is no second raise for it to hold).

**Mechanism.** Floor protection in a break raises the collective, releases, and the hold then wants
its own lower value back. The one-way window blocks that only between the roll-in peak and the
start of the roll-out. After that the collective is lowered at 0.8 /s (fix 3a) while the aircraft
is still near the floor, the sink builds and floor protection binds again.

**Design.** The window stays open from the roll-in peak to the end of the break: drop
`and s_turn >= break_s_turn_peak - 0.02` from `one_way_window`. One condition, no new state. User,
on file: *"If need be, I may raise it during the break turn to avoid sinking too much, but I don't
oscillate it."* The hold's own return at roll-out is a raise and needs no window. Protective steps
still close the window, so every raise is untouched, and the rank-1 guards still lower through it.
Items 2 (a) and (b) apply here too and supply the rest.

**Prototype numbers** (break from 300 m, floor 200 m; "bank sink" follows the bank and ends at
roll-out).

| break | now: lowest / collective at the end / fastest drop | design: the same three | highest in the 20 s after, now → design |
|---|---|---|---|
| sortie 14 shape, 217 km/h, 90°, constant 6 m/s | 200.2 / 0.63 / 0.80 /s | 200.2 / 0.64 / **0.27 /s** | 200.2 → 200.2 |
| 217 km/h, 90°, bank sink 9 | 202.0 / 0.25 / 0.80 | 204.6 / 0.22 / 0.27 | 202.9 → 208.2 |
| 217 km/h, 180°, bank sink 9 | 199.5 / 0.16 / 0.80 | 199.7 / 1.00 / 0.27 | 209.4 → **231.8** |
| 217 km/h, 180°, bank sink 12 | 196.9 / 0.90 / 0.64 | 199.6 / 1.00 / 0.27 | 206.4 → 219.5 |
| 280 km/h, 180°, bank sink 12 | 192.9 / 1.00 / 0.28 | 199.5 / 1.00 / 0.28 | 203.7 → 213.5 |
| 217 km/h, 120°, 2 s lag | 199.8 / 0.46 / 0.37 | 200.0 / 0.84 / 0.27 | 202.3 → 204.6 |
| from 120 m (floor 50) | 50.1 / 0.29 / 0.29 | 50.1 / 0.71 / 0.29 | 57.1 → 67.5 |
| weak collective, entered in a descent (review's plant) | 175.3 (floor 189) | 175.4 | 178.6 → 202.8 |

- The fastest drop left (0.27 /s) is the roll-in's own lowering.
- The count of binds does not fall (20 → 42 in the sortie-14 shape); each one is now a step up and
  a hold, which is the user's description.
- **The cost is a climb after roll-out** when the arrest needed a lot of collective: up to about
  30 m over the floor after a 180° break (U50).
- **Rejected:** letting the hold lower the collective while the aircraft climbs. It cut the climb
  after roll-out to 17 m or less, and failed five break-floor tests at every threshold tried
  (0, 2 and 4 m/s), one by 17 m.
- Whole suite on the one-condition change alone: green, no digest changes.

**Tests.**

- New, red now: in a 180° break that needed floor protection, the collective is not lowered between
  the first bind and the end of the break (now 1.00 → 0.16; design 1.00).
- Must stay green: fix 3a's and 3b's tests, every `TestLV2ReworkRealAircraftNeverCrossesTheFloor` case.

### Affected Modules / Files

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`
  - new `law_terrain_rise_rate`; `law_altitude_shaper` (item 1; item 2 b and c);
  - `law_update` (item 2 a at the follower; item 3 at `one_way_window`);
  - `law_init_at_take` (`w_tf = 0.0`, `vff_rebase = false`);
  - `run_active_frame` (lateral offset in the projected grid);
  - `format_trace_line` (`w_tf`).
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — `terrain_follow_window_s`,
  `terrain_follow_half_width_m`, `floor_dip_tolerance_frac`. Each comment names its source and off
  value. aircraft-layer has no tuning loader, so they are ordinary profile fields.
- `aircraft-layer/tests/` — the tests above, in the two 2026-12-01 modules and
  `test_flight_control_law.py`; both hand-profile fixtures.
- `aircraft-layer/CLAUDE.md` — the M3 paragraph's sentence on the routine look-ahead.
- body-layer: no change. The grid, its relay and its refresh rate stay as they are.

### Co-moving Fields

Built by grepping every write of `w_ref`, `h_ref`, `u_c_vff` and `tf_mode` at `69462245`.

| Field | Written by | Transition / site | Must hold true after |
|---|---|---|---|
| `w_tf` (NEW) | internal | `law_init_at_take` (the one construction) | `0.0` |
| `w_tf` | internal | every `law_altitude_shaper` step | finite, `0 ≤ w_tf ≤` band top, moved at most `alt_accel_cap_routine × dt` |
| `w_tf` | internal | HOLD, a break, a baro goal, no fresh grid | target 0; it slews there, never steps |
| `w_tf` | external (altitude goal) | `law_apply_goal`, any `alt_m` | untouched (the goal is not terrain) |
| `w_ref` | internal | every step | changed by the clamped sum; `w_ref − w_tf` is what the shaper damps and `h_ref` integrates |
| `w_ref`, `h_ref` | internal | calibration re-seed (`law_update`, `cal_u_c`) | as today; `w_tf` keeps the shaper's value for that step |
| `h_ref` | internal | floor, terrain or pedal binding | `measured.h_m` (as today); routine following no longer snaps it |
| `vff_rebase` (NEW) | internal | `law_init_at_take` | `false` |
| `vff_rebase` | internal | every `law_update` step | `not a_ref_is_plain_shaper` of this step |
| `u_c_vff` | internal | a step with `vff_rebase` set or the plain shaper off | equals its target; nothing added to the candidate |
| every field above | internal | release, envelope, park, stop, reset | `fc_law = nil`; the next take rebuilds all |

Bit-exact at take holds over flat ground: `w_tf` is 0 and the follower's first step adds 0.

### Implementation Plan (one batch, Opus implementer; one performance and one security pass after stage 4)

Base: the branch tip that already carries U46 and U47.

1. **Item 2 (a) and (b).** Follower re-base and `max`. Smallest, and items 1 and 3 rest on it.
2. **Item 3.** The one condition.
3. **Item 1.** Helper, `w_tf`, the projection's lateral offset, the two constants, the trace field.
   Mechanism first with the window at 0, then the value 4.0 in its own commit.
4. **U48 (answered yes).** The arrest line and the five rewritten tests. Its own commit.
5. Checks; Lua locals re-measured (`luac5.1 -l -l`); the `GETGLOBAL` list compared with the base.

Lua limits, measured on the scratch copy with every part applied: one new main-chunk local (the
helper), 168 → 169 of 200. `law_update` adds none. `law_altitude_shaper` trades three removed
locals for three new ones.

Non-finite inputs: the helper checks every point's distance, height and lateral offset, the ground
beneath and the speed with `law_is_finite`, and a failed check is "no rise" (0), the same as a
missing grid. The three constants are read with `law_profile_num` and fall back to their off value.

### Flight card additions (branch `feature/bl16-lift-vector-law`)

- **Block H again**, plus a real slope at "altitude 100": the collective should come in before the
  foot of the slope and ease before the crest. Trace: `w_tf`, `terrain_routine`.
- **Level flight over flat ground:** `w_tf` should read 0. A steady non-zero value means the radar
  height and the grid disagree about the ground.
- **"Altitude 50" for a few minutes:** `floor_binding` should stay false, and no slow sag.
- **A left and a right break:** collective steps up at most, never down, until the heading is reached.
  Note the height gained after roll-out.

### Risks & Unknowns

- **Toy plant only.** Every number shows direction. The window is sized for a 2 s lag that the toy
  plant does not have.
- **Grid coarseness.** Rows are 200 m apart and the grid refreshes about once a second; at 200 km/h
  the window ends 222 m ahead. The interpolation is as good as that. A stale grid gives no early
  climb, which is today's behaviour.
- **Radar height against the grid.** "Ground beneath" is ASL minus radar height; the points ahead
  are bare-ground heights. If the radar reads objects or trees, the rise reads too high and `w_tf`
  stays positive (about 4.5 m high per 3 m of disagreement). Watch item on the card.
- **Turns.** In a turn the grid's centre line leaves the track and the early climb fades out.
  Protection still sees all of it.
- **Barometric goals** get no routine early climb; the protective look-ahead is their early climb.
- **Climb after roll-out** (item 3), up to about 30 m in the toy plant.
- **Short breaks** whose turn rate never reaches 95 % of its ceiling open no window; fix 3a's
  0.8 /s bound is all they have. Not seen in a flight.
- **Not addressed: the weak-collective break** (13.6 m under its floor, every variant). Traced: the
  break was entered in a descent with the lever already low, the hold took it to the bottom stop,
  and the arrest then needs 7 s to bring the collective up (0.2–0.4 /s). The trigger assumes the
  deceleration is available at once. A reaction-time term in the break's trigger would start it
  about 2 s sooner. Left out: the user accepts about 100 m lost in a break, and sortie 14's real
  breaks ended 1–10 m under. Revisit if a flight loses clearly more.
- **Interaction with U46/U47.** They touch the power share next to item 1's `w_target` line. Build
  on the tip that has them, and re-run item 1's table once.
- **Unverified:** the three constants' first-cut values.

### Second-order effect

A low-level route (`[[BL-B143]]`) and an attack-run alignment both fly through this channel; with
the early climb working at 100 m and floor protection quiet at 50 m, "altitude 50 along a route"
becomes flyable without a second mechanism.

### Decisions Requiring User Input

- **U48: May floor protection wait until he is a little under the floor before it takes over?**
  Holding "altitude 50", any sink at all below 50 m calls protection today. With this, the normal
  law holds 50 and protection steps in at 47.5 m (5 %) or when the sink is too fast to stop by
  then. — recommend: yes, at 5 %; why: it stops protection firing with no real sink (0 episodes
  against 14 in ten minutes), and a gust then dips to about 46–47 m and comes back, inside your
  *"10% also for the floor, temporarily"*. No keeps the line at 50 and is still fixed for the
  sag: a gust dips to about 48.5 m. At 10 % the dip reaches about 44.5 m.
- **U49: Should the early climb look only at the ground on his track, or also 200 m to each side?**
  — recommend: the track only (within 100 m); why: along a valley the M3 law climbed for the
  higher flank and held him above the set height over the valley floor. Ground avoidance still
  watches the full 400 m width at the floor clearance. Say if you would rather he climbs for the
  flanks too.
- **U50: After a break where he had to pull collective to hold the floor, he keeps it until the
  turn is finished, then lowers it normally. He may climb up to about 30 m after roll-out. Accept
  for the next flight?** — recommend: yes; why: it is your *"I may raise it ... but I don't
  oscillate it"*, and the alternative (lowering while climbing during the roll-out) went under the
  break floor in five tests. If the climb is too much in DCS, the next step is a slower, bounded
  lowering after roll-out only.

**Answers (user, 2026-12-01):** *"OK for U48-50. Go ahead and build."* U48 yes at 5 %, U49 track
only (±100 m), U50 yes; the diagrams are approved as drawn. All three are the recommendations, so
the plan stands unchanged and stage 4 (U48) is built.

### Amendment: terrain trigger against the early climb (2026-12-01)

Petrobrain is a hobby add-on for the DCS World video game; this is the simulated Mi-24P's mode 1
flight-control law in that game. Design only: no law code was changed. Source: the re-review's
new required fix 1 (`review-2026-12-01-s14-design-pass.md`, "Re-review (fix round)"). Every number
is from scratch copies of the law at `32daeccd` on the toy plant (`_S12_PLANT_LUA`, shipped
profile, 200 km/h unless stated). The toy plant shows direction and rough size only.

**Goal.** Terrain protection binds whenever the ground ahead needs a climb and the routine law
would fall short of it, however hard the routine law is already pulling.

#### The cause, confirmed

- The trigger (`flight_control.lua:2251`) compares the terrain demand and the routine demand after
  clamping both to `alt_accel_cap` (1.0 m/s²). Once the routine side is at or over +1.0 the strict
  `>` cannot fire.
- `w_tf`'s slew puts the routine side there for its whole ramp. Measured on the reviewer's case
  ("altitude 50", slope 0.5, 100 m ridge first seen at 300 m): 131 steps (4.4 s) with the ground
  asking for more climb rate than the reference had and protection off. All 131 were steps on
  which `w_tf` was rising.
- In that time the reference gained 1.6 m/s in the first second and took 4.8 s to reach 10 m/s.
  Protection gives 5 m/s² and 12 m/s.
- **The same lockout exists without `w_tf`, and is older than this pass.** A commanded climb pins
  the shaper's own demand on the cap for as long as the goal is far above, and the routine band
  then holds the reference at 8 m/s. A ridge that needs more than 8 m/s gets no protection for the
  rest of the climb. The base `54df7caa` shows it: 75–716 locked steps in every case of the
  table's second block. So the fault is in the comparison, and `w_tf` is one of two things that
  reach it.

#### The U21-revised flat-ground test

`TestU21RevisedGroundOnlyTerrainGate::test_flat_terrain_with_a_developed_sink_produces_no_terrain_demand`.

- **The requirement is real.** `docs/acceptance/2026-11-29-sortie-feedback.md`: *"In the last
  flight, no terrain avoidance was needed"*, recorded there as "Flat terrain must produce no
  terrain demand". Plan U21 revised: ground avoidance is a pure terrain-elevation test.
- **Its `terrain_binding is False` line holds by the same saturation.** The fixture seeds `w_ref`
  at −8 m/s. The 0.5 m irregularity 900 m ahead gives `w_floor` = −3.04 m/s, a bound on the
  descent. The reference is below it, so the terrain side asks for +5 m/s². It does not bind only
  because the shaper is already arresting at the cap (+1.0 against +1.0). This is the same on the
  base, where no `w_tf` exists. The reviewer's slew patch took 1.0 off the right side, and the
  line failed.
- **Its other line is the real catch**: `w_floor ≤ 0`, the ground does not ask for a climb. The
  test's own docstring says so.
- **In the shipped profile the requirement is met for real, by U38.** Relief under 10 % of the
  floor clearance (5 m) gives no `w_floor` at all. Measured: relief 0.5 m and 4.9 m, sinks 3, 5
  and 8 m/s, `w_floor` nil and no bind. The test's hand profile has U38 off.
- **This amendment leaves the descent-bound side (`w_floor ≤ 0`) exactly as it is**, so the test
  passes unchanged and for the same reason as today. That side has its own gap (Risks).

#### The design

One added condition on the trigger. No new state, no new constant, no new branch.

```
bind  =  capped(terrain) > capped(routine)                      -- today's test, kept as it is
      or (w_floor > 0  and  w_floor > min(w_ref + a_ref_final × dt, w_hi))   -- new
```

- `w_floor > 0`: some ground ahead, plus the floor clearance, stands above the aircraft's present
  altitude. He must climb. This is a pure terrain-elevation fact (U21 revised), and it never reads
  the goal.
- `min(w_ref + a_ref_final × dt, w_hi)`: the rate the routine reference would have at the end of
  this step. `a_ref_final` is the routine demand with `w_tf`'s slew in it (and floor protection's
  demand, if that bound). `w_hi` is the top of the routine band, already computed in
  `law_altitude_shaper`.
- So the new clause reads: the ground needs a climb rate that the routine law will not have by
  the end of this step. That is "routine is short", measured as a rate. It no longer depends on
  how hard routine is pulling.
- The installed demand is unchanged: `max(a_ref_final, a_ref_terrain)`, held to
  `protective_accel_cap_mps2`, with the reference held to `protective_w_cap_mps`. The branch still
  only raises. Limits stay last.
- The `w_hi` term matters. Without it (variant A in the table) protection lets go the moment the
  reference catches `w_floor`, the routine band then drops the reference back to 8 m/s, and
  protection binds again: 36–126 on/off edges in one commanded climb, against 2–6 with it.
- "A goal is not terrain" and "flat ground needs no avoidance" hold: the clause needs
  `w_floor > 0`, which a goal step or a sink over level ground cannot produce.

```mermaid
flowchart TD
  A["w_floor from the ground ahead<br/>(unchanged)"] --> B{"today's test:<br/>capped terrain demand ><br/>capped routine demand?"}
  B -- yes --> BIND["TERRAIN protection binds<br/>demand = max(routine, terrain)<br/>caps 5 m/s² and 12 m/s (unchanged)"]
  B -- no --> C{"NEW: ground needs a climb (w_floor > 0)<br/>and routine's rate after this step,<br/>inside its band, is below w_floor?"}
  C -- yes --> BIND
  C -- no --> R["routine demand stands"]
  BIND --> L["LIMITS, always last"]
  R --> L
```

**Rejected.**

- The slew patch (take `w_tf`'s slew off the right side). It fails the flat-ground test and two
  off-value digests, still leaves 15–45 locked steps at a 200–300 m reveal, and does nothing for
  the commanded-climb case.
- The same clause without `w_floor > 0` (variant B). It fails the flat-ground test: it turns a
  descent bound over level ground into a 5 m/s² demand.
- Dropping the clamps from today's test. It changes the descent side too, for no measured gain.

#### Measured, before and after

Lowest AGL / steps locked out / protection on-off edges. "Locked" is a step where the ground asked
for more acceleration than the reference got and `terrain_binding` was false.

| case | base `54df7caa` | tip `32daeccd` | design |
|---|---|---|---|
| **Late ridge**, "altitude 50", slope 0.5, 100 m, seen at 300 m | 23.9 / 0 / 2 | **18.6 / 131 / 4** | **23.9 / 0 / 2** |
| same, slope 0.7 | 10.9 / 0 / 2 | 9.8 / 124 / 4 | 10.9 / 0 / 2 |
| same, slope 0.5, seen at 200 m | 1.5 / 0 / 2 | −2.8 / 170 / 4 | 1.5 / 0 / 2 |
| same, slope 0.5, seen at 400 m | 46.8 / 0 / 6 | 46.8 / 0 / 6 | 46.7 / 0 / 2 |
| "altitude 100", slope 0.5, seen at 300 m | 60.2 / 0 / 14 | 63.8 / 131 / 16 | 59.9 / 0 / 4 |
| "altitude 100", slope 0.7, seen at 300 m | 56.8 / 0 / 10 | 59.0 / 120 / 12 | 56.0 / 0 / 2 |
| 250 km/h, "altitude 50", slope 0.5, seen at 300 m | −6.7 / 0 / 2 | −7.7 / 164 / 4 | −6.7 / 0 / 2 |
| descent 200 → 50 onto a 60 m ridge seen at 300 m | 42.4 / 0 / 4 | 32.6 / 130 / 2 | 42.4 / 0 / 2 |
| **Commanded climb** 50 → 250, 300 m ridge, slope 0.5, goal given 800 m before it | 27.4 / 716 / 10 | **20.9 / 750 / 2** | **83.1 / 0 / 6** |
| same, slope 0.7 | 21.9 / 546 / 6 | **3.7 / 660 / 2** | **68.9 / 0 / 2** |
| same, slope 0.7, goal given 300 m before | 64.3 / 75 / 16 | 42.3 / 362 / 2 | 67.7 / 0 / 2 |
| climb 100 → 400, slope 0.7, goal given 800 m before | 43.9 / 657 / 2 | 37.0 / 659 / 2 | 91.3 / 0 / 6 |
| straight flight, full grid, 8 ridges (slope 0.3–1.0) | 0 locked | 0–2 locked | 0 locked, lowest AGL within about 3 m of the tip |
| commanded climb 50 → 150 over a 6 m bump (4 start points) | — | 0 locked | identical to the tip |

- After the reveal the reference now gains 5.2 m/s in the first second and reaches 10 m/s in 2.0 s
  (tip: 1.6 m/s and 4.8 s).
- **The late-ridge cases come back to the base's figures. They do not get better than the base.**
  A ridge seen at 200 m at "altitude 50" still touches the ground in the toy plant, on base, tip
  and design alike: the collective is on its stop, so it is the plant's power that decides. Only a
  flight can size that.
- The commanded-climb rows are a gain over the base, not a restoration.
- Negative AGL is the toy plant flying through its own ground. Read it as "hit".

#### Other protective triggers

Checked every comparison that decides a protective or controllability branch on the vertical
axis, and searched the file for any other clamp-against-clamp test (there is one, this one).

| trigger | reads | can a routine term saturate it? |
|---|---|---|
| terrain protection | capped terrain demand against capped routine demand | **Yes**: `w_tf`'s slew, and the shaper's own demand in a commanded climb. Fixed here for a climb need. |
| terrain protection after floor protection bound | the same test, routine side now holding the floor's demand (up to 5 m/s²) | Yes, the same way: a floor demand ≥ 1.0 hid a larger terrain demand. The new clause covers it. |
| floor protection | measured sink and measured height against the arrest line | No. It reads no demand. |
| break floor and release fraction | measured height and sink | No. |
| sink wall, power governor | measured sink, collective position, last step's shortfall | No. |
| pedal ease | "collective still wants a climb" (`a_ref_h > 0`), pedal near its stop, under 60 km/h | No lockout. `w_tf`'s slew makes `a_ref_h > 0` true, so the ease can now start from a terrain-following climb. That is rank 1 over routine, and it never runs while terrain or floor protection binds. With this fix, terrain protection binds first when the ground needs it. |
| low-speed "speed up, no height" | the same `a_ref_h > 0` | No lockout; same note. |
| commanded-climb pedal scale | plain shaper and `climb_commanded` | No trigger. It scales `w_tf`'s slew too, which is routine. |
| heading and pedal channel | no demand-against-demand comparison | No. |

#### New constants

None. The clause reads `w_floor`, `state.w_ref`, `a_ref_final`, `dt` and `w_hi`, all in scope.
Step 3a: `alt_accel_cap`, `alt_accel_cap_routine`, `protective_accel_cap_mps2`,
`protective_w_cap_mps`, `routine_climb_rate_mps` (through `w_hi`) and `terrain_tau_min_s` already
govern this; nothing new is needed.

#### Off values

- **Every off-value digest and the BL-B147 golden stay bit-exact. Nothing re-records.** Measured:
  the full aircraft-layer suite on the scratch copy with the clause is 1687 passed, 1 xfailed, the
  same as the tip, with no test edited.
- The clause has no switch of its own. It is a correction to a protective trigger, and a switch
  would be a way to turn protection's rank off.
- `terrain_follow_window_s = 0` still removes the routine early climb. It does not remove the new
  clause, which also serves the commanded-climb case.

#### Tests and their bounds

All on the toy plant, shipped profile, in `test_flight_control_law_s14_2026_12_01.py`.

1. **Late reveal (new; red on the tip).** "Altitude 50", 200 km/h, ridge at 1500 m, slope 0.5,
   100 m high; the grid reads flat until the ridge is 300 m ahead (the reviewer's probe shape).
   - On no step is `dbg_terrain_w_floor > 0`, above the new `w_ref`, with `terrain_binding` false.
     Tip: 131 such steps. Design: 0.
   - `w_tf` rises on at least 100 of the steps after the reveal, so the scenario does exercise the
     slew (measured 133).
   - `w_ref` is at least 4 m/s one second after the reveal and at least 9 m/s two seconds after
     (measured 5.2 and 10.2; tip 1.6 and 3.2).
   - Lowest AGL at least 22 m (measured 23.9, the base's figure; tip 18.6).
2. **Commanded climb toward a ridge (new; red on the tip and on the base).** "Altitude 50",
   ridge slope 0.7, 300 m high at 1500 m, full grid, "altitude 250" given at 700 m.
   - Lowest AGL at least 50 m (measured 68.9; tip 3.7; base 21.9).
   - At most 10 `terrain_binding` edges (measured 2). This is the guard on the `w_hi` term: with
     it removed the count is 74. *(Superseded 2026-12-01 by the amendment's review: 74 was the
     designer's variant A, a different formula; the built clause with `w_hi` deleted gives 52.)*
3. **Flat ground, shipped profile (new; green on the tip, a guard).** One step at 100 m over a
   grid with 0.5 m and 4.9 m of relief, sinks 3, 5 and 8 m/s: `dbg_terrain_w_floor` is nil
   and `terrain_binding` false. This is the user's "flat terrain, no demand" resting on U38, not
   on the cap.
4. **The existing flat-ground test stays as written and stays green.** It is the guard on
   `w_floor > 0`: with that removed it fails (variant B). Its docstring gains two lines saying
   which of its assertions rests on what.
5. **A goal is not terrain: no new test.**
   `test_flat_terrain_with_an_altitude_goal_step_produces_no_terrain_demand` covers it and stays
   green unedited: `w_floor` is negative there, so the clause is not reached.
6. **Must stay green with no edit:** every digest and the golden; the eight straight-line ridges;
   `test_a_genuine_upslope_raises_w_tf_within_the_band_never_the_protective_branch`;
   `test_a_real_ridge_the_routine_climb_cannot_clear_engages_protection_within_the_sane_caps`;
   every `TestLV2ReworkRealAircraftNeverCrossesTheFloor` case; the gust tests, including the strict
   xfail.

#### Lua locals budget

No new local anywhere. Measured on the scratch copy (`luac5.1 -l -l`): main chunk 169 of 200,
`law_altitude_shaper` 73, both the same as the tip. The `GETGLOBAL` list is unchanged.

#### Non-finite inputs

No new boundary value. A NaN `w_floor`, `w_ref` or `a_ref_final` makes the new comparison false,
which is today's trigger; ±inf does not (corrected 2026-12-01 by the implementer): `w_ref = −inf`
or `a_ref_final = +inf` (the `min` then returns `w_hi`) can still fire the clause, and neither
value is reachable from the clamped paths that build them. `+inf` for `w_floor` binds, as it does
today, and the demand and the reference are held to the protective caps. The implementer confirms `w_hi` is finite on every
path out of `law_routine_rate_band`; if it can be NaN, the clause uses the unbanded rate.

#### Implementation

One stage: the clause, its comment (what it guards, and why `w_hi` is in it), the tests above,
and the Cause-A comment at `:2241` corrected. That comment says "a routine demand alone can never
set it off"; this stays true, and it should now also say that a routine demand can no longer hold
it off. Then the reviewer's late-reveal probe once more. One performance and one security pass
with the batch it ships in.

#### Risks

- **Toy plant only.** Direction and rough size. The late-ridge outcome is set mostly by the
  plant's collective authority.
- **More protective time in a commanded climb toward a real ridge.** Protection now holds through
  that climb (about 930 of 1800 steps in the 50 → 250 case, against 370). While it binds, `h_ref`
  follows the measured height, the routine band and the routine collective floor are off, and the
  vertical feed-forward follower is re-based. All of that is existing bind behaviour. After the
  ridge the climb to the goal resumes from the measured height; the toy plant ends 6–11 m above
  250 at 60 s.
- **A short protective kick at the start of a commanded climb near real relief.** If `w_floor` is
  a little above the reference when a climb is commanded, protection binds for the one or two
  steps routine would have needed anyway. Not seen in the 6 m bump cases (identical to the tip).
  Bounded by 5 m/s² for two steps.
- **The descent-bound side is not fixed here.** With `w_floor ≤ 0` the old capped test still
  decides, and two things follow, both on the base as well:
  - A real ridge below the aircraft, met while the shaper is already braking at the cap, gets the
    routine 2 m/s² until the ridge stands above him. Then the new clause takes over. In the one
    case probed (descent 200 → 50 onto a 60 m ridge seen at 300 m) the design is back at the
    base's 42.4 m.
  - Ground that is nearly flat but over U38's 5 m binds protection on a routine descent that
    needs none: a 6 m step 1500 m ahead held protection on for 19 s of a 300 → 100 descent and
    made it 6 s slower (33 s against 27 s to reach 110 m). A 4 m step: none. This is "a need must
    be real" not fully met for descents. It wants its own design (the bound is a constant-rate
    line to the farthest point), and its own backlog entry.
- **The braking ceiling is not in the clause.** Near the goal the ceiling can hold the routine
  reference under `w_floor` for one step before the old test binds. One step, as today.
- **Out of scope, unchanged:** the post-gust overshoot at "altitude 50" (review fix 1 (ii)). Over
  flat ground `w_floor` is nil and the clause is never reached; the gust tests and the strict
  xfail are unchanged.

#### Second-order effect

A low-level route (`[[BL-B143]]`) turns toward ground it has not seen and gives altitude changes
on the way. Both are the cases this clause covers, so route flying no longer depends on the
terrain being seen before the climb starts.

#### Decisions Requiring User Input

None. The design follows the rank order already decided ("sane values, always", 2026-11-29) and
changes no behaviour the user has ruled on. Two things for the user to know, not to decide:

- The fix also closes a lockout that is older than this pass (a commanded climb toward a ridge).
  It is the same one condition, so it adds no work.
- The slowed descent over nearly flat ground (Risks) is a separate small defect. It is not needed
  for the next flight.

### Decisions after the combined break test (user, 2026-12-01)

The implementer's combined break-and-ridge test (`implementation-s14-design-pass.md`, "Terrain
trigger amendment") found that the clause also ends a terrain lockout inside a break (a crest
strike becomes +18 m clearance in the worst toy-plant case), and that the break's end then
re-pins the goal at the height protection climbed to (about 124 m AGL), so he follows a ridge at
that height (top 137-155 m). It also found U50's accepted 67.5 m does not reproduce on this tip:
77-82 m after a break near a 50 m floor, clause on or off.

- **U51 — goal at the break's end: keep the height reached, even when protection raised it.**
  User, verbatim: *"Since a break turn anyway changes altitude, when the turn ends, just maintain
  whatever altitude we currently have. It is then Players responsibility to command desired
  altitude. Keep the terrain avoidance."* Decision 29 revised stands unchanged; the clause stays
  on inside breaks. The combined test's bounds are set at what the tip measures with the clause.
- **U52 — U50's cost re-measured: 77-82 m after a break near a 50 m floor (was shown as 67.5 m).**
  User: *"that is OK"*.
- **U53 — the post-gust climb at "altitude 50" (review fix 1 (ii), 57.4 m in the toy plant):**
  user chose *"A"*: fly it as built and watch it on the card. The strict xfail at 55 m stays as
  the record; if DCS shows more than 55 m after a floor catch, a gradual hand-back is the next
  design item.

  > **U52 superseded 2026-12-03** ("BL-B150 — fast breaks", below): the fixed 100 m budget it was
  > measured against is replaced by one third of the entry height and a 100 m ground clearance.
  > The 77-82 m figure is re-measured in that amendment's Stage 3. U51 stands and gains a speed
  > twin (Stage 5 there).

## BL-B150 — fast breaks: pitch-up at speed (2026-12-03)

> **Stages 2–6 WITHDRAWN 2026-12-03; Stage 1 stays (merged).** Replaced by "BL-B150 — simple break
> (2026-12-03)" at the end of this file. U60 is closed unanswered (its subject is withdrawn).
>
> **Decision REVISED 2026-12-15 (BL-B154 merge):** this law (`law_update`, "today's law") was
> removed entirely at `[[BL-B154]]` Stage 8. U60's subject — "Stage 2 (a) amended" — no longer has
> code to apply to; left closed unanswered as above, now for that reason too. See
> `plans/flight-law-one-law/plan.md` section 1.28.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game. The Mi-24P, its controls and its flight law are simulated; nothing here touches real hardware.

Plan only. Branch `fix/bl-b150-fast-break`. Inputs, in order of authority: `explore-notes.md` from
"BL-B150 explore — fast breaks (2026-12-03)" to its end (**EN**; the user's words are the
specification, later sections win); `alignment.md`, "Goal check — 2026-12-03 — BL-B150" (**GC**:
FB1–FB15, findings 1–7); `reference-flight-2026-12-03.md` (**RF**);
`debug-2026-12-03-fast-break.md` (**DBG**, shapes A–G, G dropped); `BL-B150.md`, `BL-B146.md`.
Folds in `[[BL-B146]]` (the right-break wobble).

Words used below: **lever** = collective; **stick** = pitch cyclic unless "roll stick"; control
units are −1..+1 as logged (full lever travel is 2.0); **allowance** = the height a break may
spend; **firm line** = the 100 m ground clearance.

### Goal

A break called at 200–280 km/h that the pilot does not have to watch: speed kept or gained, height
spent inside one third of the entry height, 100 m kept over real ground, no pitch-up, no plunge,
no oscillation; and every collective move in all flight countered by stick (and pedal, and roll).

### Value against effort (step 1a)

A controllability defect in the pilot's normal combat band, so the core is not optional. Two parts
are the least value for their cost and are staged so they can be dropped without touching the
rest: the collective-to-roll counter (Stage 6; the user called it an improvement, not a cause) and
the curved terrain grid (Stage 4; it is the only honest answer to "ahead on the curved path", but
it only matters over rising ground in a turn). Nothing else here is new machinery where an
existing mechanism could be changed: eight profile constants and one wire limit are removed, and
the break keeps its set-and-hold lever, its one-way window and its release fraction.

### What reading the code turned up (step 3a)

Read at `b0b46960`: `flight_control.lua` (`law_apply_goal`, `law_init_at_take`,
`law_heading_shaper`, `law_altitude_shaper`, `law_speed_shaper`, `law_update`, `law_outputs`, the
settle write-back in `run_active_frame`), `flight_profile.lua`, `flight_desired.lua`
(`reseed_from_measured`, `write_internal`), body-layer `belief/flight_control.py`,
`belief/terrain_ahead.py`. Graph and memory were queried first (`gq.sh`, `memory-search.py`); the
memories that shaped this plan are named where used.

Existing constants that govern the same things (the grep the role requires):

| concept | existing constant (value) | what this plan does with it |
|---|---|---|
| stick with the lever | `k_stick_from_collective` 0.1, `stick_coupling_zero_kmh` 120, `_ref_kmh` 210, `_max_scale` 1.33 | **removed**, replaced by one table (Stage 1) |
| drop rule | `stick_ff_oppose_err_deg` 2.0 | **removed** (Stage 1) |
| pedal with the lever | `k_pedal_from_collective_rate` 0.6, `_fast` 0.35, `_fast_up` 0.6, knee 0 | unchanged |
| fastest feed-forward lever move | `collective_ff_rate_max_per_s` 0.8 | reused as the lowering bound (Stage 1) |
| break budget | wire `break_max_height_loss_m` 100 (`BREAK_MAX_HEIGHT_LOSS_M`, body-layer tunable) | **removed**, replaced by a fraction and a clearance (Stage 3) |
| break release fade | `break_height_give_band_m` 30, `break_recovery_lead_s` 4.0 | **removed**, replaced by a stopping distance (Stage 3) |
| sink-driven bank ease | `k_phi_recovery_ease` 0.1, floored at `max_turn_bank_deg / break_max_bank_deg` (20°) | **removed**, replaced by a latched cap (Stage 3) |
| shortage bank ease | `k_phi_give` 4.0, `speed_give_capacity` 0.05, `phi_ff_min_scale` 0.3 | kept; floor 0 under the firm line in a break |
| break bank | `break_max_bank_deg` 40 | unchanged (entry bank stays 40°, EN assumption) |
| routine vertical authority | `alt_accel_cap_mps2` 1.0, `alt_accel_cap_fast_mps2` 2.0 from 200 km/h | reused to size the gentle arrest |
| protective authority | `protective_accel_cap_mps2` 5.0, `protective_w_cap_mps` 12 | unchanged, real ground only in a break |
| floor dip | `floor_dip_tolerance_frac` 0.05 (U48; a break was excluded) | now also applied to the firm line in a break |
| nose limits | `theta_min_deg` −15, `theta_max_deg` +15 | unchanged outside a break; a break gets its own lower bound |
| pitch loop | `k_theta` 0.03, `k_q` 0.01, `pitch_i_err_clamp_deg` 3.0 | gains unchanged; a nose-up rate bound added (Stage 2) |
| speed give | `speed_give_max_delta_kmh` 50, `speed_give_floor_kmh` 100, `k_theta_speed_give` 0.5 | kept; no longer applied in a break except under the firm line |
| speed cap | wire `max_ias_kmh` 280 (`MAX_IAS_KMH`) | unchanged; applied at two more sites (Stage 5) |
| blade stall | `RETREATING_BLADE_STALL_IAS_KMH` 335 − margin 20 | unchanged: no raise above 315 km/h |
| jerk toward nose-up | `goal_jerk_nose_up_mps3` 1.5 (does not bind since U47) | unchanged |
| terrain grid | `TERRAIN_LOOKAHEAD_M` 1000, `TERRAIN_STEP_M` 200, `TERRAIN_HALF_WIDTH_M` 200 | kept; rows follow the turn (Stage 4) |

Facts the design rests on, each checked in the code:

- **The break's protective line is the budget.** `floor_for_arrest = break_floor = max(F_eff,
  entry − 100)`. Every fast-break raise in sortie 15 fired on it at 242–295 m over the ground.
- **The eased bank returns** because `recovery_phi_scale` is recomputed from sink and release
  every step. Nothing latches it.
- **The speed loop fights the break** (GC finding 2): `speed_yields` includes `is_break`, and the
  shaper pulls a gained speed back to the pre-break goal with nose-up.
- **The break's end writes height to the law only** (`alt_goal_m = measured.h_m`, unconditional).
  The settle write-back to `flight_desired` carries the heading and nothing else, so "descend 30"
  steps from the pre-break height, and a height spoken mid-break is overwritten.
- **A take with no speed spoken is uncapped** (`v_m_at_take`; `reseed_from_measured`).
- **The pitch output is `t_p + k_theta × (theta_d − pitch) − k_q × theta_dot`**: 12° of nose below
  target is +0.36 of aft stick. That is the "+0.2 aft at the start of a raise".
- **The terrain grid is a straight box** ahead of the nose as it was at the poll (about 1 Hz), 1 km
  by ±200 m. At 250 km/h and 40° of bank the turn radius is about 590 m, so the path leaves the box
  about 480 m ahead (7 s), sooner once the 1–2 s relay delay has turned the nose 10–25°.
- **Roll for the lever was planned and not built** (section B, 2026-11-30).

### Affected Modules / Files

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — the law: Stages 1, 2, 3, 5, 6; the
  break-settle write-back and the take seed (Stage 5); trace fields.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — constants added and removed (table
  below).
- `aircraft-layer/src/api/server.py` — bounds for the two new wire limits, the old one removed.
- `aircraft-layer/tests/test_flight_control_law.py` — tests per stage.
- `body-layer/src/belief/flight_control.py` — `BREAK_MAX_HEIGHT_LOSS_M` replaced by
  `BREAK_HEIGHT_LOSS_FRAC` and `BREAK_GROUND_CLEARANCE_M` (`tuning.py`, with `lo`/`hi`);
  `flight_control_limits()`.
- `body-layer/src/belief/terrain_ahead.py`, `body-layer/src/body.py` — the grid follows the turn
  (Stage 4).
- `body-layer/config/defaults.toml` — regenerated; check the rendered file, not the `#:` comment.
- `aircraft-layer/CLAUDE.md` (the `flight_control` paragraph), `body-layer/ROADMAP/BL-B150.md`,
  `docs/acceptance/` (three cards) — documentation.
- Not changed: `flight_desired.lua` (its `write_internal` already takes `alt_m` and `ias_kmh`), the
  wire shape of `/command/flight`, speech, mode 2.

### Design Overview (diagrams)

**1. Who decides what in a break, and in which order.** A higher row always wins over a lower one.

```mermaid
flowchart TD
  R1["1. Stay controllable<br/>nose not running away, stick off its stop,<br/>rotor, blade stall, pedal"]
  R2["2. Real ground: 100 m<br/>under him and ahead on the turn"]
  R3["3. Height allowance<br/>one third of entry height, gentle"]
  R4["4. Speed kept<br/>200 or more when slow"]
  R5["5. Turn rate"]
  R1 --> R2 --> R3 --> R4 --> R5

  R1 -.-> A1["lever stops rising, then eases down<br/>stick never asked to pull the nose up fast"]
  R2 -.-> A2["bank to 30 first and kept<br/>then lever, smooth, countered<br/>not enough: bank to level"]
  R3 -.-> A3["bank to 30 first and kept<br/>then lever with routine authority<br/>starts at stopping distance, not a wall"]
  R4 -.-> A4["speed is a floor, not a target<br/>gain is never taken off with nose-up"]
  R5 -.-> A5["40 deg bank while height remains"]
```

**2. A 250 km/h break from 300 m: today and planned.**

```mermaid
flowchart TB
  subgraph TODAY["Today (sortie 15)"]
    direction LR
    T1["0 s roll-in<br/>bank 52<br/>lever down 0.55<br/>nose -6"] --> T2["4 s, 23 m lost<br/>protection fires<br/>lever +0.5, bank to 30"]
    T2 --> T3["5 s release<br/>bank back to 48<br/>nose -12, sink 10"]
    T3 --> T4["9 s fires again<br/>lever 0.3 to 1.0<br/>stick AFT +0.2"]
    T4 --> T5["12 s<br/>nose +48<br/>speed 245 to 137"]
    T5 --> T6["15 s break ends<br/>lever cut 1.5 per s<br/>nose -42, 70 m more lost"]
  end
  subgraph PLAN["Planned"]
    direction LR
    P1["0 s roll-in<br/>bank 40 to 48<br/>lever down 0.30 (today 0.55), held<br/>nose low, speed kept"] --> P2["5 to 7 s in<br/>allowance near<br/>bank eases to 30, stays"]
    P2 --> P3["then lever up<br/>slow, stick forward first<br/>nose within a few deg"]
    P3 --> P4["5 deg from the heading<br/>break ends, bank still 20 to 25<br/>lever back up, at most 0.8 per s down"]
    P4 --> P5["from that step<br/>flies a height or speed spoken mid-break<br/>else holds what he has, speed max 280"]
  end
```

**3. Who owns the speed goal.**

```mermaid
flowchart LR
  B["BEFORE<br/>the pilot's spoken speed<br/>or the speed at take, max 280"] --> D["DURING THE BREAK<br/>a floor only:<br/>entry speed, or 200 if entry was slower<br/>from 200 up speed is not sought<br/>a gain that happens is kept, even past 280<br/>height wins when the allowance runs out"]
  D --> E{"spoke a speed<br/>during the break?"}
  E -- yes --> A1["AFTER<br/>the spoken speed, from the step the break ends<br/>(in the roll-out, bank still 20 to 25)"]
  E -- no --> A2["AFTER<br/>the speed he has, max 280<br/>written where 'speed up' reads it"]
  A2 --> O["above 280?<br/>slow return, 0.3 m/s2<br/>no nose-up pull, lever not cut"]
```

**4. What goes in with the lever.**

```mermaid
flowchart TD
  I["Law wants to move the lever"] --> Q{"up or down?"}
  Q -- up --> U1["stick forward at once, sized by speed<br/>part stays as new trim, part fades in 3 s"]
  U1 --> U2["lever follows about 0.4 s behind at speed<br/>so the stick leads"]
  U2 --> U3["right pedal with the lever, as today<br/>right roll stick about 1.5 s later"]
  Q -- down --> D1["no stick with the lever<br/>from level flight the nose goes UP at 150+, from a climb it does not"]
  D1 --> D2["lever falls at most 0.8 per s at 150+<br/>pitch loop holds the nose"]
  D2 --> D3["small aft trim arrives over 3 s<br/>left pedal with the lever, left roll stick later"]
```

**5. The four-axis table: every cell.** "Loop" = no anticipating term; the axis's own loop corrects
after the error shows, for the reason given.

| moved ↓ / corrected → | pitch stick | roll stick | pedals | collective |
|---|---|---|---|---|
| **collective** | **anticipated, rebuilt** (Stage 1): by speed, lead plus trim; lowering separate | **anticipated, new** (Stage 6): 0.12 per 1.0, about 1.5 s late | **anticipated, unchanged**: 0.35 below lever 0, 0.6 above; RF's 0.21–0.37 sits at or under it, and pedals were not part of the defect (DBG §8) | n/a |
| **pitch stick** | n/a | **loop**: aft rolls left 4–12 °/s per 1.0 from 100 km/h, right at 50; the law's stick moves are 0.1–0.3, so 1–4 °/s, and the sign flips with speed | **loop** (ball): yaw response "small" (RF); the speed-drop pedal term stays | **bounded, not anticipated**: aft stick at speed is G (3.3 G per 1.0 at 250), so the nose-up rate is bounded (Stage 2); the lift demand and speed nudge stay |
| **roll stick** | **loop, watched**: right drops the nose 3–14 °/s per 1.0, left lifts it 1–9; direction-dependent, no trend with speed, one step per cell. Card compares the nose in the left and right roll-in (the BL-B146 asymmetry) | n/a | **anticipated, unchanged**: from turn rate (`k_turn_coord_pedal`) | **unchanged**: through the lift demand; held down in a break |
| **pedals** | **loop**: under 5 °/s per 1.0 at 100–300 | **loop**: first opposite, reversed by 2–3 s; a fixed-sign term would be wrong (RF) | n/a | **unchanged**: only at the pedal limit, below 60 km/h (U42) |

Nothing waits on a measurement before the build. Three sizes are first cuts that only the first
build's own flight can check: the stick counter in a sinking raise at 245 km/h and above, the sign
rule for lowering, and everything below 50 km/h.

### Stage 1 — The lever is countered, in all flight (FB12; GC finding 6; shape C)

User: *"changes in collective always need corrective adjustmens in cyclic pitch control (and
pedals). The amount changes with speed."* and *"the axis effects are pretty much the same in banks
and climb/descend, just affects the transtaled coordinate frame."* So: one size, by speed, on body
axes, the same in a bank or a climb. No term for turning or climbing.

**Raising.** Forward stick per 1.0 of lever raised, linear between knots, flat outside them:

| IAS km/h | measured ratio (RF) | today | **total** | of which stays (trim) | of which fades (lead) |
|---|---|---|---|---|---|
| 0 | not measured | 0 | 0.05 | 0.03 | 0.02 |
| 50 | 0.09 | 0 | 0.09 | 0.05 | 0.04 |
| 100 | 0.10 | 0 | 0.10 | 0.06 | 0.04 |
| 150 | 0.16 | 0.02 | 0.16 | 0.08 | 0.08 |
| 200 | 0.22 | 0.08 | 0.22 | 0.10 | 0.12 |
| 250 and above | 0.29 (0.25 at 300) | 0.12–0.13 | 0.29 | 0.13 | 0.16 |

- **Measured:** the total at 50–250 (RF, "forward stick to cancel"). It is the ratio of two
  hands-off steps at one instant, not a flown counter.
- **First cut:** the 0 km/h row (nothing flown below 50; a small value, not a gate to zero); the
  split between "stays" and "fades". The part that stays is today's flown value at 200 and above
  (sortie 12 cut it from 0.3 to 0.1 after an 11° overshoot, and sortie 14's card passed with it)
  and about half the measured ratio below. RF's trim slope says more could stay at 250–300 (0.23–
  0.28) and is unclear at 150–200; the smaller figure is taken everywhere because the larger one
  was the sortie 12 defect.
- **One step per cell cannot support:** the dip at 300 (held flat at 0.29 instead); any lead time
  other than at 250; the stay/fade split; a sinking raise at 245 km/h and above (DBG: nobody has
  flown a prompt counter there).
- **The part that stays** goes into the stick trim (`t_p`) as today: `−k_stay × lever rate`.
- **The part that fades** is a new state, `stick_lead`: it takes `−k_fade × lever rate` and decays
  with `stick_lead_fade_s` (3.0 s; first cut: sortie 12a's trim took a surplus out "within 4 s",
  RF's kick develops over 1.5 s). It is added in `law_outputs`, not integrated into `t_p`, so it
  leaves nothing for the trim to take out afterwards. Bounded by lever travel (at most 0.32).
  It starts at 0, so the take stays bit-exact.

**The lead: stick before the lever.** RF: at 250 the pilot's stick went forward 0.5–1 s before the
lever (one speed, a few raises). The law knows its own intent one step before the lever moves, so
the lead is made by holding the lever back, not by guessing ahead: the stick terms read the
**intended** lever rate (after every guard), and the lever itself follows that rate through a
short lag, `collective_raise_smooth_s` (0.4 s at 200 km/h and above, 0 at 100 and below, linear
between; first cut, set under the measured 0.5–1 s because it also delays a protective raise:
0.4 s at 13 m/s of sink is about 5 m). Raises only. A lowering, and every rank-1 ease, is not
delayed (built: a lowering that arrives while a raise is still owed takes the owed part off first, at most about
0.4 s, so the lever can hold still for that long on a reversal; the stick lead is unaffected). This is also the user's *"not in a fast jerk. Smooth fast so that I have time to counter
the effects it causes."* The shortfall that drives the speed and bank give is computed before the
lag, so the lag is never mistaken for a power shortage. Pedals read the lever as it actually
moves (RF: the pilot's pedal moves with the lever, 0 to +0.5 s).

**Lowering, treated separately.** RF: lowering from level flight pitches the nose **up** at 150
and above (peak +2 / +5 / +8 °/s at 150 / 200 / 250, for 2–3 s), almost nothing at 100, slightly
down at 50; lowering 0.36 at 226 km/h from a steep climb gave no nose-up. Today's term is the
mirror of the raise, so it adds **aft** stick as the lever comes down, which at 150+ from level
flight adds to the nose-up.

- **No stick lead on a lowering, in either direction.** A mirror has the wrong sign from level
  flight at 150+; a forward lead would be wrong from a climb. What decides the sign is not known
  from one step per cell (angle of attack is the candidate; GC: *"the same law in a different
  starting state gives both"*). The pitch loop holds the nose through the transient: +5 to +8 °/s
  is inside what its rate term handles.
- **The trim part still arrives, late.** The lasting trim is a static fact (less lever, a little
  more aft stick; sortie 12: +0.05…+0.1 for 0.8 of lever). On a lowering it goes into `t_p` over
  `stick_lead_fade_s`, after the transient, through one pending-trim state.
- **The lever never falls faster than `collective_ff_rate_max_per_s` (0.8 /s) at 150 km/h and
  above,** outside rank 1 (`collective_lower_bound_kmh` 150: where RF's nose-up starts). The RPM
  ease, the nose guard (Stage 2) and the travel stop are not bound by it. This is shape F's
  bounded lowering, made general: the break-end cut was 1.3–1.5 /s. The pilot's fastest measured
  drop is 1.1 /s; routine flight rarely asks for more than 0.8 (the feed-forward follower is
  already limited to it).
- **Trigger to build a lowering lead:** a card row where the nose rises more than 5° on a
  lowering with the build as above.

**The drop rule goes** (`stick_ff_oppose_err_deg`). What it protected: sortie 12's 250 → 150
deceleration, where a 0.3 permanent term pushed the nose and the trim then had to remove it. What
replaces it: the permanent part stays at the size that fixed sortie 12; the larger part fades by
itself; a lowering adds no aft stick with the lever. What it cost: in the break raises it removed
47–84 % of the counter exactly when the nose was low and the lever was rising.

**Removed:** `k_stick_from_collective`, `stick_coupling_ref_kmh`, `stick_coupling_zero_kmh`,
`stick_coupling_max_scale`, `stick_ff_oppose_err_deg`, and the `stick_ff_dropped` trace field.

**Non-finite:** a non-finite IAS gives both coefficients 0 and the lag 0 (the "missing" path; the
loops still act). A non-finite lever rate adds nothing to any of the three states.

**Tests** (`test_flight_control_law.py`; law-level where possible, since the toy plant has no
angle of attack and cannot rank this defect: it is a sanity model, not tuned against):

- *Fails today:* a raise at 250 km/h with the nose 6° under its target puts forward stick in from
  the first step (today the drop rule zeroes it).
- *Fails today:* the counter is not zero at 100, 50 and 0 km/h.
- *Fails today:* a lowering from level at 200 km/h adds no aft stick in the first second.
- *Fails today:* 0.2 s into a raise demand at 250, at least half the lead is in while the lever
  has moved less than 40 % of the way.
- *Fails today:* a non-rank-1 lowering at 250 km/h is at most 0.8 /s with the hold weight at 0.
- 10 s after a raise, only the "stays" part remains; the pending trim after a lowering is
  delivered in full; totals match the table at each knot and midway.
- The RPM ease still lowers at once; the shortfall is unchanged by the lag.
- Kept green: 250 → 150 and 150 → 250, the power-limited climb, the level-off, hover and
  low-speed yaw tests, bit-exact at take. The `stick_term_is_zero_below_the_zero_breakpoint` test
  is rewritten (its premise is removed); say so in the implementation notes.
- Built 2026-12-03: the power-limited climb stays green only with the counter switched off in that test (no pitch
  response to the lever in the toy plant), as do a few vertical tests; `review-bl-b150-s1.md` has the list and the
  same tests with a coupled plant.
- Non-finite IAS and lever rate.

**Card A (branch `main` since the 2026-12-03 merge; air start; no break above 200 km/h on this card).**
Re-fly rows GC finding 6 names, plus the new ones:

| row | fly | shows |
|---|---|---|
| A1 | 250 → 150, then 150 → 250 (sortie 12 row) | no nose bob; first nose-up not "too strong" |
| A2 | climb 300 m at 200 and level off; climb and speed change together (sortie 14 rows) | no new bob at the start or the level-off |
| A3 | "altitude" steps up and down at 150, 200, 250, level | nose within about ±3° on a raise; on a lowering note the nose (trigger above) |
| A4 | descent 300 m at 200 and level off | the lowering at the start and the raise at the end |
| A5 | hover departure to 100, and 100 → hover | unchanged from the LV-3 card |
| A6 | break left and right at 150 and 200 only | unchanged or calmer; not the fix yet |

### Stage 2 — The nose comes first (rank 1; shapes D and E; FB1)

> **WITHDRAWN 2026-12-03** (user: *"Let's simplify and build break as a level turn with 40 deg bank and
> acceleration to 200 km/h."*). Not built further; text kept for the record. See "BL-B150 — simple break
> (2026-12-03)" at the end of this file.

Root `CLAUDE.md`: aircraft limits and controllability rank above any protective need. Two bounds,
both in all flight, both silent in every flight that passed so far.

> **(a) REVISED 2026-12-03, after the build** ("Stage 2 (a) amended", below, before Stage 3). The
> sentence above is **wrong for (a)**: replayed over the flown traces it limits the stick in 4–9 %
> of ordinary flight at 150 km/h and above, including a row the user passed. "6 °/s" is what the
> stick asks for; the nose would do about 2–2.5. The text of (a) below is kept as it was decided
> and built. (b) stands as built.

**(a) The stick is never asked to pull the nose up fast at speed.** The pitch loop is a rate
command in disguise: it asks for `k_theta / k_q` = 3 °/s per degree of error. The positive
(nose-up) error it sees is clamped so the asked-for nose-up rate is at most
`nose_up_rate_max_deg_s`: **6 °/s at 200 km/h and above**, 30 °/s (today's effective range) at 100
and below, linear between. The trim integrator already has its own clamp. Nose-down authority is
not touched: against a rising nose the stick still reaches full forward.

- Why 6: DBG §2, every calm raise peaked at 9 °/s or less and every upset at 13 or more; RF, a
  held aft step at 250 diverges (30 °/s at 2 s, 49 at 3 s) and a quarter of a stick unit is 0.8 G.
  First cut, under the calm figure.
- What it does at a raise in a break: with the nose 7–12° under its target the aft stick falls
  from +0.2…+0.36 to at most +0.06, and with Stage 1's lead the net stick is forward from the
  first step. This is EN's *"the aft stick at the start of a raise: it must not add to the raise"*.
- What else it changes: a commanded slow-down at 200+ raises the nose a little later (the same
  direction as the user's *"initial pitch up is too strong"*). Decided, U56 (user: *"yes"*): in
  all flight, not limited to breaks.

**(b) The lever gives way to the nose.** A new rank-1 guard beside the RPM ease, active at
`nose_guard_min_kmh` (150) and above, reading the nose's rate against the horizon (the same rate
the pitch loop uses; the body rate reads about 8 °/s in a steady 50° banked turn and would trip it
falsely: architect memory, `body-rates-vs-euler-rates-in-turns`):

| condition | lever |
|---|---|
| nose rising faster than 10 °/s, **or** stick further forward than −0.5 | may not rise |
| nose rising faster than 13 °/s, **or** stick further forward than −0.8 | eases down at 0.3 /s |

- Sources: 10 and 13 °/s from DBG §2 (calm ≤ 9, upset ≥ 13). −0.5: the pilot's own prompt counter
  to a full raise at 201–211 km/h used −0.50 and held the nose; calm law raises needed −0.3 or
  less. −0.8 and 0.3 /s are first cuts (0.3 /s is the RPM ease's rate, slow enough not to kick).
- It lowers through the one-way window, as the RPM ease does. It counts as a shortfall (trace bit
  16), so the existing chain hands the need on: in a break, bank gives (Stage 3).
- It makes *"full collective … can be used. But the resulting forces on the aircraft must be
  correctly countered"* true: full lever is reachable only while the counter is holding.
- Cost, stated and not asked (it follows the standing rule): an arrest near real ground can take
  longer when the nose is already running away.

**No separate G limiter.** FB1's 1.85 G is checked on the card and in the trace. RF: *"the bound
belongs on nose-up rate, more than on G"*; where 1.8–1.9 G was reached the nose was already high,
so the two cannot be told apart as causes (EN).

**Tests:**

- *Fails today:* at 250 km/h, nose 12° under target, no rate: aft stick from the attitude term is
  at most 0.06 (today 0.36). At 80 km/h it is unchanged.
- *Fails today:* nose rising 12 °/s at 240 with a raise demanded: lever rate ≤ 0. At 15 °/s, or
  stick at −0.85: lever eases at 0.3 /s, inside the one-way window too.
- Below 150 km/h the guard is silent. A steady 50° banked turn with a body pitch rate of 9 °/s and
  no nose movement against the horizon does not trip it.
- Nose rising 20 °/s: the stick still reaches −1.0. The guard's shortfall reaches the bank ease.
- Non-finite pitch rate or IAS: guard off, bound at the slow-speed value (the "missing" path).

**Card:** flown with Stage 3 (Card B). The trace shows the guard bit; a break where it never
lights is the expected result.

### Stage 2 (a) amended (2026-12-03, after the build)

> **WITHDRAWN 2026-12-03** (user: *"Let's simplify and build break as a level turn with 40 deg bank and
> acceleration to 200 km/h."*). Not built further; text kept for the record. See "BL-B150 — simple break
> (2026-12-03)" at the end of this file.

Design only. Input: `implementation-bl-b150-s2.md` ("Where the plan was wrong", items 1–5), the
built law at `232ce600`, and the flown traces (`logs-2026-11-30/s12a`, `logs-2026-12-01/s14a–c`,
`s15a`). Each figure below is marked **measured** (read from a trace by a scratch script, nothing
committed), **toy plant** (the test plant; qualitative, not tuned on) or **inferred**.

The trace figures are an open-loop replay: they say what a rule would have taken off the stick
that was flown. They cannot say how the aircraft would then have moved.

**What the bound is for.** One thing (EN): *"The aft stick at the start of a raise (+0.2 in both
upsets): it must not add to the raise."* Measured at the three raises that upset (s15a 178.0 and
247.7, s14c 132.4): the nose was 5–8° under its target, so the attitude term alone was 0.16–0.24
of aft stick through the first second, while Stage 1's counter for the same raise is 0.18–0.21
forward (table value × the raise flown). Left alone, the attitude term takes the counter back out. That is the defect (a) exists
to stop. Everything else (a) does was a side effect.

**What the build showed.**

| # | finding | status |
|---|---|---|
| 1 | The built bound limits the stick in 5.0 / 0.3 / 8.6 / 6.8 / 3.8 % of ordinary flight time at 150 km/h and above (s12a / 14a / 14b / 14c / 15a), and 30–36 % of break and protection time. The implementer's 0.5–9.0 % by step count is confirmed | measured |
| 2 | It would have acted for 3.9 s at the end of sortie 15's 200 → 250 acceleration (up to 0.11 of stick), a row the user **passed** (S2) | measured |
| 3 | The nose does about 0.43 of what the stick asks: s14b slow-down, 8.3° of error (25 °/s asked), 10.8 °/s flown; s12a, 10° (30 asked), 13.2 flown. So "6 °/s" asked is about 2–2.5 °/s flown, more as the trim follows | measured ratio; the 2–2.5 is inferred |
| 4 | In a break the nose is falling at 3–7 °/s for a third of the time the bound acts (roll-in, and the 5 s swing before each raise). There the bound cuts the stick that is stopping the fall: 11–14 % of all break and protection time | measured |
| 5 | A 250 → 200 slow-down overshoots about 1° more | toy plant only |
| 6 | No slow-down from 200 km/h or more has been flown since U47 cut the routine deceleration from 2.0 to 1.4 m/s². Both flown ones (s12a *"too strong"*, s14b) are on the older law | measured (absence) |

Finding 4 is the one that matters most for Card B: a nose held less firmly in the roll-in goes
lower, sinks more and gains speed, which is what the user ruled out at 250 (*"no need to
accelerate, we're fast already"*). Inferred, not flown.

**Options, with what each would have done in the flown traces** (mean aft stick taken off in the
first second of the three upset raises; share of ordinary flight time it acts in):

| | shape | upset raises (attitude term was 0.16 / 0.24 / 0.18) | ordinary flight | the passed 200 → 250 row | cuts the stick that stops a falling nose | verdict |
|---|---|---|---|---|---|---|
| 1 | **As built**: all flight, 6 °/s asked | −0.10 / −0.18 / −0.12 | 0.3–8.6 % | 3.9 s | yes | does the job, at a cost nobody agreed to |
| 2 | As built, plus release while the nose falls | −0.10 / −0.15 / −0.11 | 0.3–7.9 % | 3.4 s | almost never | still changes passed rows |
| 3 | All flight, sized for 6 °/s **flown** (16 asked) | −0.01 / −0.06 / −0.02 | 0–4.2 % | 0.4 s | no | too weak at the raise |
| 4 | **Raise-linked, plus release while the nose falls** | −0.07 / −0.13 / −0.08 | 0–2.3 % (0.6 % in s15a, 0 in s12a and s14a) | **0.0 s** | almost never | **recommended** |
| 5 | Option 4 plus option 3 as a ceiling outside a raise | −0.08 / −0.14 / −0.10 | 0–5.5 % | 1.2 s (0.04 at most) | almost never | the user's choice, U60 |
| 6 | Bound by the **measured** nose-up rate (attitude term fades from 4 to 10 °/s) | 0 for the first 0.8 s, then what the rate term already does | 0–6.3 % | not checked | no | acts too late; it is the guard's job |
| 7 | Bound the net stick, trim included | not replayed | — | — | — | rejected: the trim is the stick that holds level flight (+0.07 at 250, +0.17 at 200), so a cap on the net is a different limit at each speed and cuts level trim first |
| 8 | Leave (a) out: Stage 1's counter, Stage 3 and guard (b) only | 0 | 0 | 0 | no | rejected: the counter (0.18–0.21) and the attitude term (0.16–0.24) cancel in the first second, and the counter's size in a sinking raise at 245 km/h and above is unmeasured. The guard then acts only once the nose is already rising 10 °/s |

All figures in this table are measured by replay. Option 4's weight was rebuilt from the flown
lever rate with Stage 1's table; in the built law the lead arrives about 0.4 s before the lever,
so the real figure at the raise is the same or better (inferred).

Where option 4 still acts in ordinary flight: s14b's 150 → 240 acceleration (1.5 s, 0.04 at
most; the row that failed as *"bounces pitch up and down"* and was fixed by U46/U47) and the
recoveries after sortie 15's two upsets. In the rows checked that passed (sortie 15: 200 → 250,
the climbs 125 → 300 and 138 → 300; sortie 14c: the climbs 133 → 300 and 203 → 300) it does
nothing. Other rows were not checked one by one.

**The amended rule (a′).** `law_pitch_stick` keeps its shape: one helper, three readers. Two
changes inside it.

1. **The bound follows the counter.** The asked-for nose-up rate is
   `free + (bound − free) × w`, with `w = clamp(|stick_lead| / nose_up_bound_lead_full, 0, 1)`.
   `bound` is today's `nose_up_rate_max_*` by speed (6 °/s from 200 km/h). `free` is the same
   speed interpolation toward `nose_up_rate_free_deg_s`, which ships at 30 (today's slow-speed
   value at every speed: no bound outside a raise). `stick_lead` is Stage 1's fading lead: it is
   already sized by speed, already leads the lever, and already fades over 3 s, which is how long
   a raise goes on lifting the nose (RF: a kick over 1.5 s). No new state.
   - `nose_up_bound_lead_full` **0.06**, first cut from the traces: the three upset raises carry
     0.08–0.10 of lead after one second, calm protective raises 0.02–0.07, the passed 200 → 250
     acceleration 0.026. Range 0.03–0.10. It was **not** chosen on the toy plant (below).
2. **A falling nose is always stopped.** The error the bound allows grows by
   `nose_up_bound_fall_release_s` (**1.0** s) × the rate at which the nose is falling: 1° more for
   each 1 °/s. Continuous at zero rate, so nothing switches. First cut from the traces: with the
   nose falling 3–7 °/s and 3–8° under its target, 1.0 leaves those steps unbound (break and
   protection time with the stick cut while the nose falls: 11–14 % as built, 0.4–0.9 % with it).
   Range 0.5–2.0. The stick is never more aft than the unbounded law and never less aft than the
   built one.

Not changed: the rate term, nose-down authority, the trim integrator and its 3° clamp, the guard
(b), the anti-windup estimate (it reads the same helper and the same `state.stick_lead`, so the
three readers still agree).

**Off values.** `nose_up_bound_lead_full` missing, non-finite or ≤ 0: `w` = 1, the built all-flight
bound. `nose_up_bound_fall_release_s` 0, missing or non-finite: no release. Both off is the law at
`232ce600`, bit for bit; that is the comparison the implementer runs. `nose_up_rate_free_deg_s`
missing, non-finite or ≤ 0: the slow-speed value (no bound outside a raise).

**Non-finite.** A non-finite `stick_lead`: `w` = 0 (no bound; Stage 1 already keeps it finite). A
non-finite or missing nose rate: no release. A non-finite speed: the slow-speed rate, as built.
The weight and the release are computed from values clamped to their ranges, so neither can
produce a stick outside what the two existing laws would give.

**Constant check (step 3a).** Grepped `flight_profile.lua` for rate and time constants on the
pitch stick: `k_theta`, `k_q`, `k_theta_i`, `pitch_i_err_clamp_deg` (3.0), `nose_up_rate_max_*`,
`stick_lead_fade_s` (3.0), `goal_jerk_nose_up_mps3` (does not bind since U47). None already does
either job. `stick_lead_fade_s` is reused as the bound's memory through `stick_lead` itself.

**What the pilot would notice.**

- **As built:** every slow-down from 200 km/h or more starts with the nose coming up at about
  2–3 °/s where it did 8–13 before, so full braking arrives about 2 s later; the nose returns
  more slowly at the end of an acceleration to 250, so the speed runs a little past before it
  settles; in a break the nose is held less firmly while it drops in the roll-in. Inferred from
  the measured ratio; none of it flown.
- **Amended:** nothing in ordinary flight. In the 3 s around a quick or large lever raise at
  speed, the stick does not pull the nose up; the nose comes up with the raise itself and the
  trim. A slow-down is as it is on `main` today.

**U56 does not cover the result as built.** It was asked as *"a little gentler"* and on the
statement that the bound was silent in flights that passed; the answer was *"yes"*. Both halves
of the premise were wrong (findings 2 and 3). The amended rule drops the part U56 added (all
flight) unless the user asks for it again with the real figures: U60.

**The three altered tests** (run on a scratch build of (a′) with 0.06 and 1.0, then discarded;
toy plant):

| test | in its original form under (a′) | so |
|---|---|---|
| `test_climb_with_power_to_spare_reaches_speed_during_the_climb` (uncoupled, counter on) | **passes** | goes back to its original plant |
| `test_power_limited_climb_shares_the_power` (uncoupled, counter off by Stage 1) | **passes**: with the counter off there is no lead, so there is no bound | goes back to Stage 1's form |
| `test_level_acceleration_does_not_switch_the_power_balance_on_and_off` (uncoupled, counter on) | **fails**: 4 flips, bound 2 | stays on the coupled plant (U61) |

Why the third still changes: its plant has no pitch response to the lever, so the counter pushes
the nose with nothing to cancel, and the bound is in force exactly while the counter is. It is the
same reason Stage 1 switched the counter off in several vertical tests. On the coupled plant it gives
2 flips and still catches its own defect (the implementer's mutation: 6 and 10 flips). A sweep of
the two new constants on the original plant passes at some values and fails at others with no
pattern (0.03 with 2.0 passes, 0.06 fails at every release, 0.10 passes), so nothing is to be
tuned on it. The whole suite on the scratch build, with the three tests as the build left them:
only Stage 2 (a)'s own six unit tests fail, because they assert the all-flight clamp with no lead.

**Tests for the implementer.**

- Stage 2 (a)'s existing class runs against the off values (the built bound, unchanged numbers).
- *Fails on the build:* at 250 km/h, nose 12° under, no lead, no rate: 0.36 of aft stick. With
  0.06 or more of lead: 0.06. With 0.03: midway (0.18).
- *Fails on the build:* at 250 km/h, full lead, nose 8° under and falling 6 °/s: the attitude term
  is 0.24 (unbounded); falling 2 °/s: 0.12; not moving: 0.06. Rising: 0.06.
- Monotonic: for any lead, speed and rate, the stick lies between the built law's and the
  unbounded law's. Non-finite lead, rate, speed and each constant.
- Both constants off: bit-identical to `232ce600` over the implementer's six runs.
- The two tests above return to their original plant; the third keeps the coupled plant if U61
  is yes.

**Effect on Stage 3 and Card B.**

- 3.7's *"it passes through Stage 2 (a) like any other (6 °/s at most at 200 and above), and the
  lever does not move for it"*: with no raise there is now no bound on that return. It is a few
  degrees toward a target, so the ask is small either way. The speed give under the firm line
  comes with a raise, so it is still bounded.
- The roll-out, where the lever comes back up with the nose low (a slow break, U57's mid-break
  "altitude 400"): a raise is in, so the bound is. The pull-out is then about 2–2.5 °/s at first
  with the trim adding about 1.5–2 °/s each second: from −20° to −5° in about 3 s, not the 2.5 s the
  Risks section gives (inferred from finding 3). B4 and B6 remain the check.
- The roll-in: the release keeps the nose hold as it is today, which 3.7's speed and sink
  arithmetic assumed.
- Guard (b): it reads the same helper. The stick is the same or more aft than as built, so its
  stick clause can only light later, never earlier. Its rate clause is untouched. The
  implementer's item 6 (a guard shortfall asks for nose-up through the speed give) is bounded by
  (a′) whenever the guard lit on a raise, which is the case it was built for.
- Card B row B13 (A1 and A2 again) no longer carries a change from Stage 2 (a): with U60 answered
  as recommended it should match Card A. New on B1: in the trace, the first second of any raise
  in a break shows the stick at or forward of where it was before the raise.
- Card A's row A1 (250 → 150 on `main`, no bound) is now the only evidence there will be on
  whether a slow-down is still too strong since U47. It decides U60's second half.

**Co-moving fields.** None added. `stick_lead` gains readers, not writers: `law_pitch_stick`
reads it for the weight in the same three calls that already read it for the output, all from
the same `state`. Every construction site Stage 1 listed still starts it at 0, where the weight
is 0.

**Risks.**

- The weight and the release are first cuts from five flights' traces, replayed open loop. Card B
  is the first closed-loop evidence.
- A slow lever creep (0.05 /s, as in an acceleration) carries about 0.02–0.03 of lead: the bound
  is then a third to a half on, which binds only past about 6–7° of nose error. Seen once in the
  traces (s14b, 0.04 of stick).
- With the counter table set to zero there is no lead and so no bound. That is the Stage 1 off
  state, not a flying configuration; said here so it is not a surprise in a test.

### Stage 3 — The break itself (FB1–FB8, FB13, FB14; shapes A, B, F; GC findings 2, 3, 4, 5, 7)

> **WITHDRAWN 2026-12-03** (user: *"Let's simplify and build break as a level turn with 40 deg bank and
> acceleration to 200 km/h."*). Not built further; text kept for the record. See "BL-B150 — simple break
> (2026-12-03)" at the end of this file.

Kept as built: the roll-in to 40° (peaks of 48–56° accepted), the lever lowered at roll-in by
speed and held (`break_entry_u_c`, `s_turn`; its size at 230 km/h and above is changed, 3.2a), the
one-way window (U50), level flight at the height reached (U51).

**3.1 Two lines instead of one.**

| | allowance (gentle, rank 3) | firm line (rank 2) |
|---|---|---|
| what | height he himself loses since entry | 100 m over the ground, under him and ahead |
| size | `A = min(entry AGL / 3, entry AGL − 100)`, never below 0. Taken once, at entry. Plain third: 267 m from 800 | `break_ground_clearance_m` 100 when entry AGL is 100 or more; below that, `F_eff` as today (50 m, or the commanded height if lower) |
| measured in | his own height (ASL change), so rising ground does not eat it and falling ground does not hide it (GC finding 4). AGL change is the fallback when ASL is not valid | AGL beneath, and the terrain points ahead with 100 m clearance |
| authority | routine (`alt_accel_cap` at that speed: 2.0 m/s² at 200+) | protective, as today (up to 5 m/s²), with the 5 % dip of U48 |
| acts when | the stopping distance at 85 % of routine authority reaches what is left | as today: stopping distance at the comfort cap reaches the margin, or a point ahead needs a climb |

- 0 m at 100, 20 at 120, 50 at 150, 67 at 200, 100 at 300, 167 at 500 (GC's table).
- Entry height is the AGL he is **at** (cached from the last measurement, as `break_entry_ias_kmh`
  already is), not the height reference: a break called mid-climb starts from where he is.
- The budget leaves `floor_for_arrest`. It stays as the routine shaper's floor, which is the
  gentle limit: no new regulator.
- This revises, for breaks, M3's "one floor, use 50 m", Decision 29's fixed budget, U32 and U52.

**3.2 Where the gentle limit starts (FB7, EN "not a wall").** Let `d` = sink² / (2 × 1.7 m/s²)
(1.7 = 85 % of the 2.0 routine authority at 200+, and the arrest the pilot flew on the same sink:
EN) and `x = d / height left`. `x` is how much of what is left a comfortable arrest needs.

- `x` below 0.8: nothing. Steep bank, held lever.
- `x` from 0.8 to 1.0: the bank cap goes from 40° to 30° (3.3). Decided, U54 (user: *"ease bank
  first"*).
- `x` from 1.0 to 1.2: the hold gives way to the ordinary vertical law (`break_release` 1 → 0),
  which arrests onto the allowance with routine authority. At 1.2 the arrest needed is 2.0 m/s²,
  the routine cap.
- At 250 km/h from 300 m, sinking 13 m/s: `d` = 50 m, so the bank starts easing with about 62 m
  left, 38 m spent, roughly 5 s in with today's roll-in drop. Today protection fires with 23 m
  spent and 5 m/s². With the smaller drop of 3.2a the onset is later: 5 to 7.5 s (3.2a).
- **From 500 m and 800 m (corrected 2026-12-03).** The earlier text said a 90° break at 250 from
  500 m finishes without easing. By this section's own onset it does not: sortie 15's sink grew at
  about 2.9 m/s² (23 m in 4 s), and the break lasts about 14 s (below). If the sink keeps growing
  like that, `x` reaches 0.8 at about 6 s from 500 m (167 m) and 8 s from 800 m (267 m). If it
  levels off near 13 m/s, at about 10 s from 500 m, and not at all from 800 m. Which of the two
  happens is not in the logs: no trace runs past 5 s of a held break. So from 500 m expect an
  ease later than from 300 m; from 800 m perhaps none. From 150–200 m it eases early and gently.
  That is the allowance working, and the card says so.
- **The recipe also shrinks from the start** (PE1, GC finding 3): the lever drop scales with
  `A / break_full_drop_allowance_m` (100 m: today's fixed budget is the 300 m row), replacing the
  `(entry − F_eff) / 100` scale. At `A` = 0 there is no drop and no release: the break is a level
  turn, steeper than an ordinary one (FB14, BE7).
- **FB7 by arithmetic (corrected 2026-12-03; the earlier "last third at 30°" was wrong).** To be
  confirmed on the card, not in the toy plant. A 90° break at 250 km/h from 300 m, stepped through
  the heading shaper as built (`break_omega_heading` 1.0, `t_roll` 2.0 s, the break ending 5° from
  the heading), turn rate = g × tan(bank) / speed:

  | | turn rate, steep / eased | no ease | ease at 5 s | ease at 6 s | ease at 7.5 s |
  |---|---|---|---|---|---|
  | bank on the cap (40°, then 30°) | 6.8 / 4.7 °/s | 13.8 s | 17.3 s, about 11 s of it at 30° | 16.8 s, about 9.5 s | 16.2 s, about 7.5 s |
  | bank as flown (48°, then 34°: sortie 15 rode that far over) | 9.0 / 5.5 °/s | 11.0 s | 13.7 s, about 7.5 s of it at 34° | 13.1 s, about 6 s | 12.1 s, about 4 s |

  Each time is to the break's end; add about 3.5 s until the bank is off. The same shaper flies
  the ordinary 20° turn in about 32 s. So with today's drop (ease at 5 s) the eased part is
  **about two thirds of the break, not its last third**: 14–17 s in all, 7.5–11 s of it near 30°.
  With the smaller drop (ease at 5 to 7.5 s) it is 12–17 s with 4–11 s near 30°. Either way it is
  about half the time of an ordinary turn, which is what FB7 asks. A 180° break (B12) is 30–37 s,
  all but the first 5–7 s eased.

**3.2a A smaller roll-in drop at 250 km/h (U59).** Asked as *"should the roll-in collective drop
be smaller at 250? He'd sink slower and hold the steep bank longer."* The user chose option A,
stated to them as *"yes, smaller drop at 250. He sinks slower and holds the steep bank longer.
It's one more change on the break flight."* (user: *"6 - A"*).

How the drop works today: `break_collective_drop_frac` (0.55 of the −1..+1 lever) × a speed scale
that is 0.5 at 165 km/h and below, rises in a line to 1.0 at `break_drop_speed_high_kmh` (220),
and is flat above. That part is not touched. Added: one more factor, 1.0 up to
`break_drop_fast_from_kmh` (**230**), falling in a line to `break_drop_fast_scale` (**0.55**) at
`break_drop_fast_kmh` (**250**), flat above.

| entry IAS km/h | 165 and below | 200 | 220–230 | 240 | 250 and above |
|---|---|---|---|---|---|
| drop today | 0.275 | 0.45 | 0.55 | 0.55 | 0.55 |
| **drop planned** | 0.275 | 0.45 | 0.55 | 0.43 | **0.30** |

- **Below 230: unchanged, on purpose.** The 0.55 was sized on hand-flown breaks entered at
  222–229 km/h (sortie 9: 0.39 and 0.73; sortie 10: 0.61), and the user's 200 km/h reference
  breaks did lower the lever while banked (−0.05 → −0.32 and −0.08 → −0.32). The taper starts
  just above the fastest entry the 0.55 was measured at. The drop therefore peaks at 220–230 and
  is smaller on both sides; that shape is what the data has, not a design aim.
- **At 250: 0.30, a first cut. Honest range 0 to 0.55.** The only hand-flown 250 km/h breaks are
  the user's two (RF): the left one did not lower the lever at roll-in (0.37 in, up to 0.55 while
  banked) and the right one lowered it by up to 0.68 (0.59 → −0.09). Their mean is 0.34; 0.30 is
  that, rounded toward the user's "smaller". Two breaks cannot support a finer number.
- **Above 250: flat at 0.30.** Nothing ties a drop to a sink there. The user's 300 km/h breaks
  lowered the lever a long way (0.95 → 0.13–0.22), but level flight at 280–290 takes 0.9–1.0, so
  those are not the same case. B2 at 270–280 notes the lever.
- **What it changes, and how sure that is.**
  - *Sink:* less, by an amount the logs cannot give. A 40° bank with the lever not moved at all
    loses g × (1 − cos 40°) = 2.3 m/s² of vertical lift (3.5 at 50°), and sortie 15 measured about
    2.9 m/s² with the 0.55 drop and the bank peaking at 52°. So the bank alone accounts for most
    of the measured sink, and the drop's own share cannot be separated in those traces. Expect a
    modest change, not a halving.
  - *Easing onset (3.2):* between about 5 s (the drop made no difference) and about 7.5 s (the
    sink scales with the drop, 2.9 → 1.6 m/s²); about 5.5–6 s if the bank's share is as above.
  - *Share of the turn at 40°:* from the table in 3.2, 4–5 s steep becomes 5–7 s, and the break is
    up to about 1 s shorter. Small. The steep bank is not held to the end by this change alone.
  - *G and nose at roll-in:* the lever comes down 0.30 instead of 0.55, so the load in the roll-in
    stays a little higher (nearer the 1.3 G a 40° turn needs) and the nose-up that a lowering
    gives at 250 (Stage 1, "Lowering") is about half. The raise at roll-out is 0.30 instead of
    0.55 too, so the stick counter it needs is 0.09 instead of 0.16 (0.29 per 1.0, Stage 1).
  - *Speed:* less height is traded for speed, so the gain past 250 is smaller. Not below entry:
    the lever is higher, not lower.
- **With `break_full_drop_allowance_m`:** the factors multiply. Drop = 0.55 × speed scale × fast
  scale × min(`A` / 100, 1). At 250 km/h: 0.30 from 300 m and above, 0.15 from 150 m, none at
  `A` = 0. Nothing else in 3.1–3.5 reads the drop.
- **Off value:** `break_drop_fast_scale` = 1.0 is today's size at every speed, bit for bit.
- **No new state.** It is read from `break_entry_ias_kmh`, which is already carried on a re-break
  (Co-moving Fields), so a reversed break keeps the drop it entered with. A non-finite or missing
  entry speed takes today's path (no drop), never a default speed.
- **What decides it:** Card B row B1, which now records the sink at 5 s, the time the bank starts
  to ease, the lowest point and the load in the roll-in. If the ease still comes at about 5 s,
  the drop is not the lever for it (the bank is) and the constant can go back to 1.0 or down to
  0 without any other change.

**3.3 The eased bank stays (shape A).** One new per-break state, `break_bank_cap_deg`: starts at
`break_max_bank_deg` (40), only ever goes down, to `break_eased_bank_deg` (30; user: *"stay. 30
degrees sounds good"*, asked about 250; 30 at every speed as a first cut, judged on B2: *"2 - ok"*), moved at most `break_bank_ease_rate_deg_s` (10 °/s; first cut: 10° in a
second, half the roll-in rate). It sets the heading shaper's rate ceiling and the bank target
limit, so the heading reference does not run ahead of an eased turn. It replaces
`recovery_phi_scale`. The measured bank rides a few degrees over the cap, as it does over 40°
today; "about 30" was 34° in sortie 15.

- It is eased by the gentle limit (3.2), and at once by the firm line (3.4).
- It ends with the break. A new command starts its own turn.

**3.4 The firm line, in the pilot's order.** User: *"Ease the bank first, then raise collective up
to maintain altitude"*, *"not in a fast jerk"*, *"urgent terrain avoidance wins always"*.

1. Bank to 30°: the cap starts down when the margin to the firm line is within 1.25 × the stopping
   distance (the same 0.8 ratio as 3.2), or the step a terrain point ahead binds.
2. Then the lever, with protective authority, smoothed and countered by Stage 1, under Stage 2's
   guard.
3. If the lever cannot deliver (a shortfall from any rank-1 guard, or the lever on its stop) while
   the firm line still binds: the bank comes off further, to level if needed. This is the existing
   shortage ease (`k_phi_give`) with its floor at 0 in this case only. It recovers to the 30° cap
   when the line lets go, so the turn can finish. **Never for the allowance** (EN: *"Not to level
   bank, I still want to turn"*).
4. A few degrees of nose at most: Stage 2 (a) already bounds it.

**3.5 Smooth through 100–150 m (GC finding 5).** The allowance is 0 at 100 m and grows a metre per
metre to 50 at 150, so the recipe fades continuously into the level turn. The firm line itself
does step (100 m from 100 m AGL up, `F_eff` below: the user's answer to GC Q2), but it is not the
first responder: at 105 m the break is a level turn held by the routine law, and the firm line
acts only on a dip of more than 5 m under 100 with sink (the U48 dip), in the order of 3.4. A test
fixes this: entries at 95, 105 and 120 m over flat ground give no protection edge and a lever
trace that changes steadily with the entry height.

**3.6 Reversed and repeated breaks (GC finding 7, FB13).**

- A break called **during** a break carries everything forward: the allowance and what is spent,
  the bank cap (an eased bank stays eased), the entry lever (as today). Today the entry height is
  re-taken, which hands out a fresh budget and the full bank with the lever already raised: the
  second raise again.
- A break called **after** one ended is a fresh break from the state he is in: a fresh third of
  the AGL he now has. A chain is bounded by the 100 m line (300 → 200 → 133 → 100).
- Tests: break left, eased, lever raised, then break right mid-turn; and a break called on the
  step the previous one ends, with the lever still returning.

**3.7 Speed in the break (GC finding 2; FB2, FB3; amended 2026-12-03).** User, after the diagram
review: *"Much of the break altitude loss comes from trading alt for speed. At 250 km/h, there's
no need to accelerate, we're fast already."* So in a break the speed goal is a **floor, and
nothing above it is sought**:

- floor = the entry IAS, or `break_speed_aim_kmh` (200) if he entered slower, for entries at
  `break_speed_aim_min_entry_kmh` (100) and above; below 100 as today (the entry speed). Fixed at
  entry, carried on a re-break, never raised during the break.
- **A fast entry (200 and above) does not seek speed and spends no height on it.** The only
  forward acceleration the speed loop may ask for in a break is what closes a shortfall under the
  floor. At or above the floor it asks for none: the nose target is the attitude for zero forward
  acceleration at that bank and speed, which is as low as holding the speed takes and no lower.
  Between 200 and 250 the same holds (plan reading, not the user's words: from 200 up he is fast
  enough): a 220 km/h entry holds 220.
- **A gain that happens is not fought** (user, on the 250 km/h gains: *"those are fine"*). Above
  the floor the speed error is taken as zero, so there is never a deceleration demand, no
  nose-up to take speed off and no G, past 280 included. The pilot's spoken goal is not touched
  until the break ends.
- **No ratchet.** The earlier wording, "above the floor the reference follows the aircraft", could
  be built as one: if the reference also copied the aircraft's acceleration, a nose-down that is
  no longer needed would be kept and the speed would keep climbing. Stated exactly: above the
  floor the speed reference equals the measured speed (so nothing steps when the break ends) and
  its rate is **zero**, and the floor does not move. A nose that went down to regain the floor
  therefore comes back to the zero-acceleration attitude once the floor is reached. That is a few
  degrees of nose-up toward a target, not a pull: it passes through Stage 2 (a) like any other
  (6 °/s at most at 200 and above), and the lever does not move for it. (REVISED 2026-12-03,
  "Stage 2 (a) amended": with no raise in progress there is no bound on this return; it stays a
  few degrees.)
- **A slow entry (100 to under 200) still aims for 200,** nose-down, bought with height (user:
  *"yes"* to "aim for at least 200, nose down, while the height allowance lasts"). At 200 the
  asking stops as above; what he gains beyond it by sinking is kept.
- **The nose bound in a break (`break_theta_min_deg`, U55 revised).** A fast entry does not need
  the deeper bound: sortie 15 held 247 → 245 km/h for 9.8 s with the nose between −6° and −12°,
  inside the ordinary −15°. The user's −20 to −27° at 250 came with a quarter to a third of the
  height lost turned into speed, which is what the direction above rules out. So:
  - entry at 200 km/h and above: **−15°** (`theta_min_deg`, unchanged), whatever the allowance;
  - entry at `break_theta_seek_full_kmh` (150) and below: **−25° with 150 m or more of allowance,
    −15° with 50 m or less**, linear between, following what is left (as reviewed);
  - entry between 150 and 200: linear between the two by entry speed (175 km/h with full
    allowance: −20°).

  Source for −25: RF's breaks from 100–150 km/h ran −22 to −35°; the part beyond −25 was flown
  with height beyond a third and is not adopted. First cut.
- When the gentle limit acts (`x` ≥ 0.8) the floor stops asking: height wins and he arrives
  slower. The card expects this from 150–200 m (100 → 200 km/h costs about 118 m of height).
- `speed_yields` no longer includes a break. The speed give and its pitch-back act in a break only
  under the firm line (rank 2 over rank 4), and the nose-up they ask for is bounded by Stage 2.
  This is the changed U3 order: turn rate gives before speed.
- With no height to spend (`A` = 0) the ordinary law shares the power between holding height and
  the floor: what power gives, no more.
- **What this does and does not cut.** Share of the height lost that became speed, from the logs
  (main-loop check, energy at true airspeed): the user's 250 left 33 %, 250 right 25 %, 200 left
  10 %, 200 right 42 %, 150 right 71 %, 100 left 33 %, 100 right 97 %; about none at 300. So this
  cuts a hand-flown kind of loss. It does **not** explain sortie 15: Petrovich lost 78 m in the
  first 9.8 s at 250 with the speed flat, so his loss was not traded for speed. What acts on his
  is the bank ease (3.2, 3.3) and the smaller roll-in drop (3.2a).
- **Arithmetic with both changes.** The onset figures of 3.2 and 3.2a stand (ease at 5 to 7.5 s,
  12–17 s for 90°, 4–11 s of it near 30°): they come from sortie 15, where no height went to
  speed, so there is nothing for this change to take out of them. What it removes is the way
  they could have got worse: each degree of nose-down at 250 km/h is about 1.2 m/s of sink, so a
  nose allowed to −25° instead of −15° could add up to 12 m/s and bring the ease forward.

**3.8 The end of the break (shape F).**

- The lever's fall is bounded by Stage 1 (0.8 /s). The vertical feed-forward follower is re-based
  on the step the break ends (the existing re-base, one more closure), so its catch-up is not
  added on top.
- The nose target no longer sits at −15° chasing a lost speed, because the speed he has becomes
  the goal (Stage 5). Stage 3 alone already avoids it: above the floor there is no deceleration
  demand (3.7).
- **The three edges, from the code** (`law_heading_shaper`, the `in_band_heading` block at the end
  of `law_update`, the write-back in `run_active_frame`):
  1. *The roll-out starts* when the heading shaper's own demand turns against the turn: with
     `break_omega_heading` 1.0 that is at about twice the turn rate in degrees to go (13° at 40°
     and 250 km/h, 9° once eased). No state marks it. `s_turn` starts down from its peak and the
     held lever starts back.
  2. *`is_break` clears* on the step the measured heading is within `heading_band_deg` (5°) of
     the goal: the rate override and every `break_*` field go to nil and the height goal is
     written (U51). The write-back to `flight_desired` that the code calls the "break settle" is
     this same frame, not a later one. It comes 1–2 s after edge 1, with the bank reference still
     at 20–25° at 250 km/h (stepped through the shaper; 19° at 200).
  3. *The turn is over* (`r_ref` under `turn_settle_deg_s`, 0.3 °/s) about 3.5 s after edge 2.
     Nothing about a break is keyed to it.
- **Which edge does what (U57).** A height or speed spoken mid-break takes effect on **edge 2**.
  The held height and speed, for whichever of the two was not spoken, are measured and written
  on **edge 2** as well. One edge for both: it is inside the roll-out by construction (edge 1
  always comes first when there is a bank to roll out of; a break of under 5° ends on its first
  step with no bank at all), it is never before the roll-out, and it is 3.5 s before the
  roll-out has finished. Edge 1 would start about a second sooner but needs a new detector and
  two owners of the lever and the nose while the break's hold is still in force; not taken. Edge
  3 is "after it has finished", which the user ruled out.
- U50 stays: a raise during the break is allowed and is not taken back before the break ends.
  What changed around it: there is no second raise for it to hold (3.3), and rank 1 may lower
  through it (Stage 2).

**Bounds for the card, each with its source.**

| bound | value | source |
|---|---|---|
| nose while banked | not above the horizon | RF, all nine reference breaks; first cut (GC FB1) |
| load | at most about 1.85 G | RF, the user's 250 km/h breaks; first cut |
| speed, entry 200+ | never more than 10 km/h under entry; near entry, not climbing toward 280. A small gain is fine and is noted, not failed | RF: 0–1 km/h under; first cut (GC FB2); user 2026-12-03 |
| nose, entry 200+ | not below about −15° | 3.7; sortie 15 held speed at −6 to −12° |
| height spent, to the lowest point | at most one third of entry AGL (+10 %, the standing tolerance) | user, 2026-12-03 |
| ground | 100 m (a brief dip of 5 %) | user, 2026-12-03; U48 |
| eased bank | about 30°, to the end | user, 2026-12-03 |
| lever | no reversal after a raise; never on its stop with the stick on its stop | user; DBG §6 |

**Tests** (law-level and toy-plant sanity; no gain is tuned against the plant):

- *Fails today:* a 250 km/h break from 300 m over flat ground never sets floor protection while
  above 100 m AGL.
- *Fails today:* once eased, the bank limit does not rise again before the break ends.
- *Fails today:* rising ground under a break (AGL shrinking, own height constant) eases nothing;
  falling ground does not hide a loss.
- *Fails today:* a break called mid-break keeps the allowance, the spent height and the bank cap.
- *Fails today:* a gain from 250 to 285 in a break gives no deceleration demand; a lever shortfall
  under the gentle limit lowers neither the speed reference nor the nose.
- *Fails today:* a slow break (150 in, 300 m) aims for 200 with the nose bound from 3.7; at
  `A` = 0 the bound is −15°.
- *Fails today (3.7):* a 250 km/h entry with any allowance never has a nose target under −15°;
  at or above the floor the speed loop's acceleration demand is exactly 0 and the reference's
  rate is 0. No ratchet: he dips to 240, regains 250, and the floor is still 250, the nose target
  is back at the zero-acceleration attitude at no more than 6 °/s, and the speed does not climb
  on from a nose left down. A 220 entry holds 220, not 250. A 150 entry stops asking at 200. A
  175 entry with full allowance is bound at −20°.
- *Fails today (3.2a):* the drop at entry 165, 200, 220, 230, 240, 250 and 280 km/h is 0.275,
  0.45, 0.55, 0.55, 0.43, 0.30, 0.30 at full allowance, and half of each at `A` = 50; with
  `break_drop_fast_scale` = 1.0 every break test is bit-identical to before this part; a reversed
  break keeps the drop of its entry speed; a non-finite entry speed gives no drop.
- The allowance table at 100, 120, 150, 200, 300, 500, 800 m. `x` at 0.7, 0.9, 1.1, 1.3.
- The firm line: 100 m under and ahead with entry at 150; `F_eff` with entry at 90; a shortage
  under it takes the bank below 30°, a shortage under the allowance does not.
- Entries at 95, 105, 120 m (3.5). Left is the mirror of right. Outside a break the law is
  bit-identical.
- Rewritten, and named as such: the break-floor tests that assert the 100 m budget is protective,
  `TestLV2ReworkReleaseCollectiveOffset`'s release cases, the BE6 bank-ease tests, U52's bound.
- Non-finite entry AGL or ASL, or a non-positive fraction: allowance 0 (level turn, height held).
  A non-finite clearance is refused at the wire and the default 100 stands.

### Stage 4 — The ground ahead, along the turn (FB5)

> **WITHDRAWN 2026-12-03** (user: *"Let's simplify and build break as a level turn with 40 deg bank and
> acceleration to 200 km/h."*). Not built further; text kept for the record. See "BL-B150 — simple break
> (2026-12-03)" at the end of this file.

`compose_terrain_grid` gains the turn rate and ground speed (from two consecutive ownship samples;
body-layer already has both). The five rows are placed along the arc he will fly at that rate,
over the shorter of 1 km and 80° of turn, each row with its three columns across the local track.
At zero turn rate the grid is today's, point for point. In Lua the look-ahead uses the straight
distance to a point instead of its distance along the nose while a break is active, so a point
well off the nose is not treated as closer than it is.

- No new wire field, no Hook change: the points are still world coordinates.
- A non-finite or absurd turn rate (over 30 °/s) gives the straight grid.
- The routine early climb (`w_tf`) reads only points within 100 m of the nose line (U49) and so
  sees fewer rows in a turn. It is already 0 in a break; in an ordinary turn protection still
  covers the arc. Noted, not changed.
- Tests: zero rate is identical; rows lie on the arc at 250 km/h with 30° and 40° of bank and at
  150 km/h with 40°; non-finite input.

### Stage 5 — After the break, and 280 everywhere (FB8–FB11, FB15; GC finding 1)

> **WITHDRAWN 2026-12-03** (user: *"Let's simplify and build break as a level turn with 40 deg bank and
> acceleration to 200 km/h."*). Not built further; text kept for the record. See "BL-B150 — simple break
> (2026-12-03)" at the end of this file.

- **He holds the speed he has.** On the step the break ends, where U51 already writes the height:
  speed goal = the measured speed, at most 280. User: *"hold whatever we end up, I can always
  command a new speed"*, slower or faster.
- **One value for every reader.** The existing break-settle write-back to `flight_desired`
  (`write_internal`) gains the height and the speed beside the heading, so "speed up", "slow
  down", "descend 30", a park and an unpark all step from what he flies. The law's applied stamps
  are synced on the same step so the write is not read back as a new command.
- **What the pilot said during the break wins, from the roll-out** (U57, decided; user: *"start
  flying to it during roll-out, but not before roll-out"*; and 2026-11-20 *"Latest player command
  always wins"*). Edges as in 3.8.
  - *Before edge 2, never.* While `is_break`, `law_apply_goal` does not write a spoken height or
    speed into `alt_goal_m` / `speed_goal_mps`. It parks the value in the law state
    (`break_cmd_alt_m` with its reference, `break_cmd_spd_mps`); a second one replaces the first.
    This matters for height: a released break hands the vertical channel to the ordinary law
    (3.2), which would otherwise start for the spoken height in the bank. `flight_desired`
    already holds what he read back and is not changed; the applied stamps are synced so the
    command is not re-applied each frame.
  - *On edge 2,* each parked value is applied through the same branch an ordinary height or
    speed command takes (so `climb_commanded`, the FOLLOW mode and the rest move with it), in
    place of the measured value. The part not spoken is written from the measurement as above.
    The write-back skips a parked part.
  - *If the break ends another way* (a turn or plain heading command; a break called during a
    break does not end it), the parked values are applied on that step too. A take drops them
    with the rest of the state.
  - *Why the routine law starting in a bank of 20–25° is safe.* It is the ordinary law, and
    Stages 1 and 2 are in all flight. A spoken climb is a raise at routine authority (2.0 m/s²,
    8 m/s), lagged 0.4 s and countered (Stage 1), added to the roll-out's own return of the
    lever (0.30 at 250, 3.2a) through the one follower re-based on this step (first bullet of
    3.8); the nose guard (Stage 2 b) holds the lever if the nose runs. A spoken slower speed is a
    nose-up bounded at 6 °/s (Stage 2 a). A spoken lower height lowers the lever at most 0.8 /s
    (Stage 1). The firm line: until edge 2 the spoken value is not flown, so the 100 m line is
    untouched by it; from edge 2 the break's line ends, as it does for every break, and the
    ordinary floor protects (50 m, or the commanded height if lower), with the bank already
    coming off. Nothing spoken ranks above rank 1 or 2.
- **280 whatever set the speed.** Spoken and stepped speeds and the unpark carry are capped today.
  Added: a take with no speed spoken (the law's seed and `get_take_speed_kmh`, which the desired
  state's reseed reads), and the break end above.
- **The return from above 280 is slow.** While the speed reference is above the cap the
  deceleration asked for is at most `overspeed_return_decel_mps2` (0.3 m/s²: 287 → 280 in about
  6 s, under 2° of nose; first cut for *"smoothly (slowly)"*). The reference starts at the measured
  speed, so nothing steps. The lever is not cut.
- **He says nothing** (FB15). The only speech that reads these values is the unpark carry line,
  which fires on a mode edge and not on this write.
- Non-finite measured speed or height at the end: that part is not written and the earlier goal
  stands.

**Tests:** *fails today:* break ends at 268, goal 268 and `desired.ias_kmh` 268; break ends at 287,
goal 280 with the reference at 287; `desired.alt_m` equals the law's height; a take at 290 holds
280. *Fails today (U57):* a height spoken mid-break leaves `alt_goal_m` and the height reference
unchanged on every step `is_break` holds, a released break (`break_release` 0) included; on the
step `is_break` clears the goal is the spoken height and not the measurement, with the bank
reference still above 15° at 250 km/h, and the height reference does not step; the same for a
spoken speed; `desired` still holds the spoken values after the write-back; a turn command
mid-break applies a parked height on that step; a break called mid-break carries it; a take
drops it; two heights spoken mid-break, the second wins; a spoken climb applied at edge 2 keeps
the lever rate, the stick counter and the nose-up rate inside the Stage 1 and 2 bounds; a
non-finite parked value counts as not spoken. Also: the write is not re-applied as a
command; deceleration above the cap is at most 0.3; a body-layer test that a speed step after the
write-back starts from the new `fd_ias`.

### Stage 6 — The lever and roll (EN "Measure before building")

> **WITHDRAWN 2026-12-03** (user: *"Let's simplify and build break as a level turn with 40 deg bank and
> acceleration to 200 km/h."*). Not built further; text kept for the record. See "BL-B150 — simple break
> (2026-12-03)" at the end of this file.

RF: a raise rolls left, nothing at first, −12 to −13 °/s per 1.0 after 3 s, the same from 50 to 300
km/h; roll stick gives 60–80 °/s per 1.0. So about 0.18 of right roll stick per 1.0 of lever, late.
`k_roll_from_collective` **0.12** (two thirds of the ratio: first cut, the bank loop has ample
authority for the rest) into the roll trim, fed by the lever's actual rate through a lag of
`roll_coupling_lag_s` (1.5 s; sortie 9 "about 1 s later", RF "after 3 s"). One size at every speed
(RF), the mirror on a lowering (sortie 9; RF measured the raise only). 0 switches it off.

- Tests: a 0.5 raise puts in 0.06 of right roll stick over about 3 s; mirror; off value; bit-exact
  at take; non-finite lever rate.
- Card: A3's steps again, watching bank (under 3°); left and right breaks at 200.

### Tuning constants (`flight_profile.lua`; Lua-edited data, as every constant there)

This subproject has no `tuning.py` loader, so each gets a comment naming its source and range and
would want the X-T26 mechanism if one existed here. The two body-layer constants go through
`tuning.py` with bounds.

| constant | value | source | stage |
|---|---|---|---|
| `stick_counter_kmh` / `_total` / `_stay` (three rows of one table) | table above | measured (RF) / first cut | 1 |
| `stick_lead_fade_s` | 3.0 | first cut | 1 |
| `collective_raise_smooth_s`, `_zero_kmh`, `_full_kmh` | 0.4, 100, 200 | first cut under RF's 0.5–1 s | 1 |
| `collective_lower_bound_kmh` | 150 | measured (RF: where the nose-up starts) | 1 |
| `nose_up_rate_max_deg_s`, `_slow_deg_s`, `_full_kmh`, `_slow_kmh` | 6, 30, 200, 100 | first cut from DBG §2 and RF | 2 |
| `nose_up_bound_lead_full` | 0.06 (0.03–0.10; ≤ 0 = bound in all flight, as first built) | first cut from the traces ("Stage 2 (a) amended") | 2 |
| `nose_up_bound_fall_release_s` | 1.0 (0.5–2.0; 0 = off) | first cut from the traces | 2 |
| `nose_up_rate_free_deg_s` | 30 (= no bound outside a raise; 16 if U60 is answered B) | U60 | 2 |
| `nose_guard_rate_hold_deg_s`, `_ease_deg_s` | 10, 13 | measured (DBG §2) | 2 |
| `nose_guard_stick_hold`, `_ease` | 0.5, 0.8 | measured (pilot, `ref10`) / first cut | 2 |
| `nose_guard_ease_rate_per_s`, `nose_guard_min_kmh` | 0.3, 150 | first cut | 2 |
| `BREAK_HEIGHT_LOSS_FRAC` (body-layer, wire `break_height_loss_frac`) | 0.333 (0.1–0.6) | user | 3 |
| `BREAK_GROUND_CLEARANCE_M` (body-layer, wire `break_ground_clearance_m`) | 100 (50–300) | user | 3 |
| `break_gentle_arrest_frac` | 0.85 | measured (pilot 1.7 m/s²) | 3 |
| `break_ease_start_ratio`, `break_release_end_ratio` | 0.8, 1.2 | first cut | 3 |
| `break_eased_bank_deg` | 30 | user at 250; first cut at other speeds (user: "ok" as a first cut) | 3 |
| `break_bank_ease_rate_deg_s` | 10 | first cut | 3 |
| `break_full_drop_allowance_m` | 100 | plan (today's budget) | 3 |
| `break_drop_fast_from_kmh`, `break_drop_fast_kmh`, `break_drop_fast_scale` | 230, 250, 0.55 (drop 0.30 at 250; range 0–1.0, 1.0 = off) | first cut from RF's two 250 km/h breaks (0 and 0.68); user chose smaller | 3 |
| `break_speed_aim_kmh`, `break_speed_aim_min_entry_kmh` | 200, 100 | user / PE5 | 3 |
| `break_theta_min_deg`, `_full_allowance_m`, `_base_allowance_m`, `break_theta_seek_full_kmh` | −25, 150, 50, 150 (entries from 200 up use `theta_min_deg`, −15) | first cut from RF; user 2026-12-03 | 3 |
| `overspeed_return_decel_mps2` | 0.3 | first cut | 5 |
| `k_roll_from_collective`, `roll_coupling_lag_s` | 0.12, 1.5 | measured ratio / first cut | 6 |

Removed: the five in Stage 1; `break_height_give_band_m`, `break_recovery_lead_s`,
`k_phi_recovery_ease`; wire `break_max_height_loss_m` and `BREAK_MAX_HEIGHT_LOSS_M`.

The two wire limits are checked finite and in range at the API (`server.py`) and again against
`FC_LIMIT_BOUNDS`; a missing one keeps the Lua default, so a new Export with an old body-layer
flies the defaults. The law reads both through `law_is_finite`.

### Co-moving Fields

Built from every site that writes `break_entry_h_m` (five: lines 915, 950, 982, 1282, 4027 at this
tip) plus the two sites that write law state from outside `law_update` (the desired-state apply
and the settle write-back). `law_update` and `law_apply_goal` copy the whole state, so a field is
lost only where it is assigned.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `rate_override_deg_s` | external (break command) | any | as today |
| `break_entry_h_m` (now the measured AGL) | internal | fresh break | set from the cached measured AGL |
| | | break during a break | **carried** (today: re-taken) |
| | | turn command, plain heading, take, break end | nil |
| `break_entry_asl_m` (new) | internal | every site above | same as `break_entry_h_m`, at every site |
| `break_allowance_m` (new) | internal | fresh break | computed once; carried on a re-break; nil elsewhere |
| `break_bank_cap_deg` (new) | internal | fresh break | `break_max_bank_deg` |
| | | break during a break | carried |
| | | `law_update`, in a break | never above the previous value |
| | | turn command, plain heading, take, break end | nil; every reader falls back to `break_max_bank_deg` |
| `break_entry_ias_kmh`, `break_entry_u_c`, `break_s_turn_peak` | internal | all | as today (`break_entry_ias_kmh` is now also carried on a re-break, so the floor and nose bound of 3.7 and the drop of 3.2a do not move) |
| `break_cmd_alt_m` (+ its reference), `break_cmd_spd_mps` (new; parked values, nil = not spoken) | external (a spoken height or speed arriving while a break is active) | `law_apply_goal`, `is_break` true | set to the spoken value; `alt_goal_m` / `speed_goal_mps` **not** written; applied stamps synced |
| | | `law_apply_goal`, not a break | never set; the goal is written at once, as today |
| | | break during a break | carried |
| | | break end (edge 2 of 3.8: `is_break` clears in `law_update`) | applied through the ordinary command branch, then nil |
| | | turn command or plain heading that ends the break | applied on that step, then nil |
| | | fresh break (none active), take | nil |
| `alt_goal_m`, `speed_goal_mps` | internal at break end; external by command | every step `is_break` holds | unchanged by a spoken value |
| | | break end (edge 2) | the parked value if there is one, else the measurement (speed capped at 280) |
| `desired.alt_m`, `desired.ias_kmh` and the applied stamps | settle write-back (same frame as edge 2) | break end | equal to the law's goals on the same frame; a parked part is not overwritten (it already holds the spoken value); the stamps equal, so no re-apply |
| `stick_lead`, pending trim, smoothed lever rate (new, not break state) | internal | take | 0 |
| measured AGL, ASL cache (new) | internal | take; every `law_update` | finite or nil, as `measured_ias_kmh` |

Readers of `is_break` that change meaning and must each be re-checked: `floor_for_arrest`, the
terrain clearance, `speed_yields`, the speed shaper's goal, the bank target limit, the heading
shaper's rate ceiling, `vff_rebase`, the speed-trim freeze.

### Implementation Plan

Law work follows the standing model rule for mode 1 (design and diagnosis on the stronger model,
build on Opus or Sonnet). One commit per numbered part; each new behaviour has an off value.

1. **Stage 1** — counter table, fading lead, raise lag, lowering rule and bound; drop rule and the
   old schedule removed. Its own batch, its own performance and security pass, **Card A flown
   before Stage 3 is merged** (U58, decided: three flights).
2. **Stage 2** — nose-up rate bound; nose guard; trace bit. **Then "Stage 2 (a) amended"** (one
   commit: the weight, the release, the three constants, the tests; no new local in `law_update`,
   the change is inside `law_pitch_stick`), after U60 and U61 are answered. Then re-measure the Lua locals (`luac5.1 -p
   -l`): `law_update` 162/200 and the main chunk 173/200 after Stage 1, and Stage 3 is the larger one.
   `[[BL-B151]]` (module-level `fc_*` grouping, trigger about 190) or a `law_update` split comes first if it is near.
3. **Stage 3** — in this order, each its own commit: (i) cached AGL/ASL, allowance, wire limits;
   (ii) the firm line out of the budget; (iii) release from the stopping ratio; (iv) the bank cap;
   (v) the firm order and the level-bank case; (vi) re-break carry; (vii) speed in the break and
   the nose bound; (viii) the end of the break; (ix) the smaller drop at 250 (3.2a), last so its
   off value can be compared against (i)–(viii).
4. **Stage 4** — the grid along the turn (body-layer, plus the one Lua distance change).
5. **Stage 5** — the held value, the write-back, 280 at the take, the slow return.
6. **Stage 6** — roll. Last, droppable.

Stages 2–5 are one batch (one performance pass, one security pass) and Card B. Stage 6 rides on
the next flight after that.

**Trace fields** (DBG §6 asked for them; all diagnostic only): the allowance, height spent and
`x`; which line acted (gentle or firm) and its margin; `break_bank_cap_deg`; `is_break` as its own
field; the three Stage 1 states and the coefficients in use; the nose-guard level; the nose bound
in use; the speed floor; the body pitch rate beside the Euler rate (`thetadot` is in the trace
today; add the body rate only if `chore/ref-flight-telemetry` has not already).

**Card B (breaks; branch named in the card; air start; SAU as the built sequence).**

| row | fly | must show |
|---|---|---|
| B1 | break left and right at 250 from 300 m | the bounds table; no second raise; guard bit dark. Speed near 250 through the turn (a small gain is fine; he does not push for more). Nose no lower than about −15°. **Judges the smaller drop (3.2a):** note the sink at 5 s, when the bank starts to ease (expected 5 to 7.5 s), the lowest point and the load in the roll-in |
| B2 | the same at 150, 200 and 270–280 | as B1, speed near entry at 200 and 270–280, at 150 toward 200 as in B6; **at 150 and 200 judge the 30° eased bank** (a first cut there); at 200 the lever drop is as before; at 280 note the lever and the nose |
| B3 | break at 250 from 500 m and from 800 m | speed near 250 at both; from 500 an ease later than in B1, from 800 perhaps none (3.2); no deeper dive and no more speed because the height is there |
| B4 | break at 250 from 150 m and from 120 m | early gentle ease; lowest point at or above 100 m |
| B5 | break from 105 m and from 95 m | both level, steeper than a turn; no lurch at either |
| B6 | slow break: 100 and 150 km/h from 300 m; 100 km/h from 150 m | toward 200, then no further push; from 150 m arriving about 140–160 and holding it |
| B7 | break left, then "break right" mid-turn; a second break straight after one | as calm as one |
| B8 | break toward rising ground | bank off first, then lever; 100 m kept |
| B9 | after B1: "speed up", "descend 30" | steps from the held values |
| B10 | "altitude 400" said mid-break; "speed 200" said mid-break | nothing while the bank is held; the climb or slow-down starts as the bank comes off (about 5° before the heading, bank still 20–25°), not after wings level; no nose bob, guard bit dark |
| B11 | take the controls at 290 with no speed spoken | settles slowly to 280 |
| B12 | 180° break at 250 from 300 m | the long case: eased, allowance kept |
| B13 | Card A rows A1 and A2 again | still pass with Stage 2 in (since "Stage 2 (a) amended": expected to match Card A, as the bound no longer acts outside a raise) |

### Risks & Unknowns

- **The counter in a sinking raise at 245 km/h and above is unmeasured** (DBG). The plan does not
  rest on it: the bank eases before the lever rises, the raise uses routine authority for the
  allowance, and the guard stops the lever if the nose runs. If B1 shows the guard lighting on
  ordinary breaks, the counter is undersized there; report the numbers, do not raise a constant
  blind.
- **Stage 1 reaches every climb and deceleration.** That is why it is flown alone.
- **The lag on a raise sits inside the vertical loop.** Small against that loop's speed, and off
  below 100 km/h, but it is new phase lag. The toy plant can show a ringing loop even though it
  cannot size anything; a ring there stops the stage.
- **The nose-up bound slows a wanted pull-out.** 6 °/s from −20° is about 2.5 s. The stopping-ratio
  onset is early enough for it by arithmetic only; B4 and B6 are the check. (REVISED 2026-12-03,
  "Stage 2 (a) amended": 6 °/s is what the stick asks; with a raise in progress the nose does
  about 2–2.5 °/s at first, so about 3 s. Outside a raise there is no bound.)
- **A slow break dives.** At −20° and 200 km/h the sink can reach 19 m/s. The braking ratio bounds
  it (it acts on sink², so a steep dive is caught early), and the nose bound shrinks with the
  allowance; but this is the case most likely to overshoot the third. B6.
- **A spoken height or speed starts in a bank of 20–25°** (U57). It is the ordinary law under
  Stages 1 and 2, and it adds to the roll-out's own lever return. B10 is the check; if it bobs,
  the fallback is edge 3 for a spoken climb only, and that goes back to the user.
- **The smaller drop may change little.** The bank alone accounts for most of sortie 15's sink
  (3.2a). B1 says; either answer is one constant.
- **A fast break capped at −15° of nose could run short of speed** if holding 250 in a 40–48°
  bank with the lever 0.30 down takes more. Sortie 15 says not (−6 to −12° with 0.55 down). The
  speed bound in B1 (10 km/h under entry) catches it.
- **The firm line steps at 100 m of entry height.** By the user's answer. Behaviour is made smooth
  around it (3.5); a metre still decides whether 100 m or 50 m is protected.
- **Own-height spent against an AGL height reference.** Over sloping ground the gentle target
  moves in the reference's frame. Tolerated: the reference is bounded in a released break
  (sortie 14 fix 3b). Watch B8.
- **The grid is still about a second old.** Stage 4 bends it along the turn at the rate seen at
  the poll; a break that has just begun is covered a second late. The beneath-him check has no
  such delay.
- **The toy plant cannot reproduce this defect** (no angle of attack, no divergence, no bank
  sink). Tests here prove the law does what the plan says, not that the aircraft is calm. Only
  the cards do that.
- **Blade stall above 315 km/h** forbids a raise. A break that gains past it under the firm line
  goes to bank-off. Not expected from 280 entries (RF peaked at 296 from 291).
- **`released-demand-is-not-a-held-actuator`** (architect memory): 3.2 hands the vertical channel
  back to the ordinary law by weight, which is a regulator on purpose there. In the held part the
  lever is still set, not regulated.
- **Not covered:** breaks below 100 km/h (as today, EN); the right/left nose difference in the
  roll-in is watched, not built (four-axis table).

### Second-order effect

A break that ends with one height and one speed that every reader agrees on is what `[[BL-B144]]`
(hover commands) and the attack-run alignment need from mode 1: they step from the held values.
The all-flight counter also changes the base those items are tuned on, so they should not be
planned against sortie 14's traces.

### Each expectation and finding, traced

| | where |
|---|---|
| FB1 no upset (and BL-B146) | Stages 1, 2; 3.3; 3.8; bounds table; B1, B2 |
| FB2 fast break keeps speed, and does not seek more | 3.7; B1, B2, B3 |
| FB3 slow break aims for 200 | 3.7; B6 |
| FB4 one third, gentle | 3.1, 3.2; B3, B4, B12 |
| FB5 100 m, curved path | 3.1, 3.4; Stage 4; B8 |
| FB6 the correction | 3.3, 3.4; Stage 1; U54 |
| FB7 still a break | 3.2 (arithmetic corrected), 3.2a; B1, B3 |
| FB8 roll-out | 3.8; Stage 5; B9, B11 |
| FB9 280 everywhere | Stage 5; B11 |
| FB10 what he commands wins, from the roll-out | 3.8 (edges), Stage 5; B10; U57 |
| FB11 one held value | Stage 5; B9 |
| FB12 every lever change countered | Stage 1; Card A |
| FB13 breaks in a row | 3.6; B7 |
| FB14 low breaks | 3.2, 3.5; B5 |
| FB15 nothing new to hear | Stage 5 |
| finding 1 (speed copied from height) | Stage 5 |
| finding 2 (speed loop fights the break) | 3.7 |
| finding 3 (early limit, 30° every time) | 3.2 |
| finding 4 (third over slopes) | 3.1 |
| finding 5 (100 m line as the second raise) | 3.4, 3.5 |
| finding 6 (all flight) | Stage 1 as its own stage; Card A |
| finding 7 (reversed, repeated) | 3.6 |
| shape G | dropped by the user; no recovery rule. Its requirement (no big speed loss) is FB2 |
| break entry bank | stays 40° (EN assumption) |
| roll-in drop at 250 | smaller, 3.2a (U59); judged on B1 |
| breaks under 100 km/h | deferred, as today (EN assumption; PE5) |
| G limit by number | deferred: checked, not limited (Stage 2) |
| roll-stick to pitch | deferred to the loop, watched (four-axis table) |

### Decisions Requiring User Input

**Answered 2026-12-03 (user, verbatim):** *"U54 - ease bank first"*; *"U55 - ok"*; *"U56 - yes"*;
*"U57 - start flying to it during roll-out, but not before roll-out"*; *"U58 - yes"*; U59 (asked as
"6"): first *"6 - yes"* (ambiguous, asked back), then *"6 - A"*, A being *"yes, smaller drop at
250. He sinks slower and holds the steep bank longer. It's one more change on the break flight."*
The diagrams: *"diagrams approved"*. Later the same day: *"Much of the break altitude loss comes
from trading alt for speed. At 250 km/h, there's no need to accelerate, we're fast already."*

All of U54–U59 are decided. None is open. Each item below keeps its question as asked, with the
outcome first. (2026-12-03, after the Stage 2 build: U56 is reopened as **U60**, and **U61** is
new; both are at the end of this section. U61 is answered (yes), U60 is open.)

These continue the plan's series (the last used was U53): **U54–U59**. Each had a
recommendation, and none repeats a question the notes already answer.

- **U54 — DECIDED: bank first** (*"ease bank first"*). **When the height allowance (not real
  ground) is running out, does the bank ease to 30° first, or does he keep the steep bank and
  raise the lever into a flat steep turn, easing only if the lever runs out?** — recommended:
  **bank first**, as planned (3.2); why: your stated order, and it does not depend on the stick
  counter holding a big raise at 250, which nobody has flown. Cost, corrected 2026-12-03 (it was
  put to the user as "about its last third at 30°", which was wrong): a 250 km/h break from 300 m
  flies about two thirds of its 14–17 s at 30° with today's roll-in drop, and somewhat less with
  the smaller one (3.2, 3.2a). It is still about half the time of an ordinary turn. The other
  order keeps the turn steeper and can be switched to after Card B if the counter proves itself.
- **U55 — DECIDED** (*"ok"*), **then REVISED 2026-12-03 for fast entries** by the direction
  quoted above (*"At 250 km/h, there's no need to accelerate"*), **and confirmed by the user the
  same day** (asked −15° at 200 and above, or −25° at every speed: *"1 - A"*): the −25° to −15° bound now
  applies to entries of 150 km/h and below, fades by entry speed to 200, and an entry at 200 or
  above keeps the ordinary −15° (3.7). The decision as reviewed stays below for the record.
  **How far may the nose go down in a break?** — recommended: **−25° with 150 m or more to
  spend, shrinking to −15° at 50 m or less**; why: your fast breaks ran −20 to −27°; −15° always
  would leave a slow break short of 200; your −28 to −35° were flown with more height than a third.
- **U56 — REOPENED 2026-12-03 as U60** ("Stage 2 (a) amended"): it was answered on two statements
  that the build showed to be wrong (silent in passed flights; 6 °/s as the nose's rate). The
  decision as given stays below for the record.
  **U56 — DECIDED: yes, in all flight** (*"yes"*). **The stick will not ask the nose to rise
  faster than 6 °/s at 200 km/h and above, in all flight.** A commanded slow-down at speed then
  starts a little gentler. — recommended: **yes**; why:
  it is what stops the aft stick at the start of a raise, and it is the direction of your sortie 12
  remark. Say if you want a slow-down to stay as it is; the bound can be limited to breaks.
- **U57 — DECIDED, sharper than asked** (*"start flying to it during roll-out, but not before
  roll-out"*): flown from the step the break ends, which is inside the roll-out with the bank
  still at 20–25° (3.8, Stage 5); never before; not held back until the wings are level. The 1–2 s
  after the roll-out begins was put to the user: *"3 - ok"*. **A
  height or speed you say during a break takes effect at roll-out, not in the bank.** —
  recommended: **yes**; why: he does not slow or climb mid-escape; the 100 m line protects
  meanwhile. The alternative was to act at once on a height and at roll-out on a speed.
- **U58 — DECIDED: three flights** (*"yes"*). Card A after Stage 1 alone (no break above 200 on
  it); Card B after Stages 2–5; the roll term on whatever flight comes next. — recommended:
  **yes**; why: Stage 1
  changes every climb and slow-down, so it should be the only new thing on its flight. Fewer
  flights is possible (A and B together) at the cost of not knowing which stage a bad row belongs
  to.

- **U59 — DECIDED: smaller** (*"6 - A"*). **Should the roll-in collective drop be smaller at
  250?** Asked by the main loop as "6", with the recommendation to keep it and decide from the
  break flight; the user chose the smaller drop now. Planned in 3.2a: 0.30 at 250 km/h and above
  (0.55 today), unchanged at 230 and below, off value = today's size, judged on B1.

**Open since the Stage 2 build (2026-12-03): U60.** U61 is answered. U60 is not answered in words; the user
reported *"Normal flight after Stage 1 PASSES"* (2026-12-03). The amendment is **not built**: the
build was stopped on the user's word (*"hold, don't build yet"*), and the whole of Stages 2-6 is under
question (explore notes, "Step back").

- **U60: Outside a lever raise, should the stick be limited in how fast it brings the nose up at
  200 km/h and above?** U56 said yes, but on wrong figures: the limit as built makes a slow-down
  from 250 start about 2 s later (nose up at 2–3 °/s where it did 8–13), and it changes the end
  of the 200 → 250 acceleration you passed on sortie 15.
  - **A — no limit outside a raise** (recommended). The limit acts only in the 3 s around a quick
    lever raise, where the upsets were. Slow-downs and accelerations stay as they are on `main`.
    Why: Card A's 250 → 150 row has not been flown since the gentler deceleration (U47) went in;
    if it is still too strong there, B is one number.
  - **B — A, plus a mild limit in all flight:** the nose never comes up faster than about 6 °/s
    for real at 200 and above. It would trim the peak of a hard slow-down (sortie 12's 13 °/s,
    sortie 14's 11) and leave the rows you passed alone (0.04 of stick for about a second at the
    end of 200 → 250).
  - **C — as built.** Not recommended: it also weakens the hold on a nose that is dropping.
- **U61 — DECIDED: yes** (*"U61 - ok to rewrite."*). **One existing test keeps a changed test aircraft.** recommend: yes; why: of the three
  tests the build altered, two go back to exactly what they were. The third (level 150 → 240
  without the power share switching on and off) flies a test aircraft whose nose does not react
  to the lever at all, so the new forward stick for a raise has nothing to cancel there. It stays
  on the test aircraft with the measured reaction (0.25 of stick per unit of lever), its pass
  mark unchanged (2 switches), and it still fails when its defect is put back.

Stated, not asked: the lever lag also delays a raise against real ground by about 0.4 s (rank 1
over rank 2); the guard can lengthen an arrest when the nose is already running; Stage 6 can be
dropped.

---

## BL-B150 — simple break (2026-12-03)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game. The Mi-24P, its controls and its flight law are simulated; nothing here touches real hardware.

Plan only, mostly removal. Branch `fix/bl-b150-fast-break`, read at `3835b2e5` (line numbers below
are that tip's). Replaces Stages 2–6 of the section above; Stage 1 (the countered collective) stays.
The specification is the user's words (`docs/acceptance/2026-12-03-sortie-feedback.md`, "Step back"
and "Simple break, and what the law must be"):

> Let's simplify and build break as a level turn with 40 deg bank and acceleration to 200 km/h. If
> not able to maintain, bank gives first. This simple version now, refine later.

> A break is not really a different rule set, it's just a faster turn with acceleration when needed.

Word choice from here on: **collective**, not "lever". Control units are −1..+1 as logged (full
collective travel is 2.0).

### Goal

A break is three ordinary goals set at once (heading ±90° or 180°, height = the height he has,
speed = at least 200 km/h) flown by the ordinary law, with one difference: the turn may use 40° of
bank and rolls in faster. Everything else that was break-only is removed.

### Value against effort (step 1a)

Proportionate: about 11 branch sites, 4 state fields, 7 profile constants, 1 wire limit and about
25 tests go; about 25 lines come in. No new rule, no new limiter. The larger law change is
`[[BL-B154]]` and is not designed here.

### Design Overview (diagram)

```mermaid
flowchart LR
    CMD["'break turn left/right', 'break away'"] --> G["three ordinary goals, set once at entry"]
    G --> H["heading: +-90 or 180 deg"]
    G --> A["height: the height he has now (level)"]
    G --> S["speed: 200 km/h if his goal is lower, else unchanged"]
    H --> BRK["break-only, kept: bank up to 40 deg, faster roll-in"]
    BRK --> LAW["the ordinary law"]
    A --> LAW
    S --> LAW
    LAW --> SHORT{"collective cannot rise as asked?"}
    SHORT -- "yes: bank eases first" --> LAW
    SHORT -- no --> OUT["stick, collective, pedals"]
    PROT["floor, terrain, aircraft limits: unchanged, the ordinary ones"] --> LAW
```

### 1. What a break is made of

| part | value | where it comes from |
|---|---|---|
| heading | current ±90°, or −180° (break away) | body-layer, unchanged (`axes_break_turn` / `axes_break_away`) |
| bank | up to 40° (`break_max_bank_deg`); the target rides a few degrees over it, as every turn's does | kept |
| roll-in | `break_omega_heading` 1.0, full turn rate reached in `t_roll` = 2.0 s | kept: the ordinary shaper (0.3) peaks at about 10 °/s for 90° and never reaches the 40° rate at 150 km/h (11.3 °/s) |
| height | goal = the height he has when the break is applied, AGL, never under the floor already in force | new, Lua side (below) |
| speed | goal = 200 km/h if his goal is lower; a goal of 200 or more is left alone | new, Lua side; `break_speed_goal_kmh = 200` in `flight_profile.lua` |
| vertical, speed, pitch, collective, pedals | the ordinary law | removal |

**Where the height and speed are filled in: Lua, not body-layer.** The route body-layer → Lua takes
1–3 s; a height measured in body-layer would be a stale control value (architect memory
`relay-facts-not-control-quantities-across-latency`). So:

- New pure helper `law_break_goal(state, goal, limits, profile)` in `flight_control.lua`, called
  from `apply_desired_changes_to_law` only, when the goal carries `turn_rate_deg_s`. It returns the
  goal with two parts added, each only if the message did not carry that part itself:
  - `alt_m = max(height reference in AGL, floor in force)`, `alt_ref = "agl"`. The height reference
    is the same `h_ref_agl` expression `law_apply_goal` already computes (move it to a shared local
    function). **Floor in force** = `min(limits.floor_agl_m, state.alt_goal_m)` for an AGL goal,
    `limits.floor_agl_m` for a barometric one. The clamp is needed because the law derives its floor
    as `min(50, AGL goal)`: without it a break called during a dip under the floor would lower the
    floor. A break at a commanded 30 m stays at 30 m. Not finite: the part is left out and the
    height goal stands.
  - `ias_kmh = profile.break_speed_goal_kmh` when `state.speed_goal_mps × 3.6` is below it. Not
    finite, or the constant missing or ≤ 0: left out.
- `law_apply_goal` then runs unchanged on the three parts, through its ordinary height and speed
  branches (so `climb_commanded`, `terrain_return` and FOLLOW move as for any command).
- **One value for every reader:** on the same frame, `apply_desired_changes_to_law` writes the
  added parts to the desired state (`flight_desired.write_internal`, which already takes `alt_m`,
  `alt_ref`, `ias_kmh`) and sets `fc_applied_stamp_alt` / `_spd` to the stamps that write produced,
  so they are not applied a second time. "Speed up", "descend 30", park and unpark then step from
  what he flies. The unpark carry of a standing break (line 6179) calls `law_apply_goal` directly
  and is not expanded: the desired state already holds the break's height and speed.
- He says nothing new ("Breaking left." as today).

**At the end.** The break ends as today: heading within 5°, `rate_override_deg_s` cleared, the
desired state's turn rate cleared (write-back kept). **The three goals stand** (U62): he rolls out
on the heading, at the entry height, and keeps accelerating to 200 if he is not there yet. The
end-of-break height rewrite (`alt_goal_m = measured.h_m`, lines 4150–4162) is removed: in a level
turn there is no "height reached" to adopt, and it was written to the law only, never to the
desired state. A height or speed spoken during the break is an ordinary command and is flown at
once, as in any turn (the withdrawn U57 held it to the roll-out).

Stepped through the shaper as built (90°, bank on the cap; the toy plant's bank lag is not in it):

| speed | turn rate at 40° | radius | full rate at | break ends (within 5°) | bank reference then |
|---|---|---|---|---|---|
| 150 | 11.3 °/s | 210 m | 2.0 s | 9.3 s | about 15° |
| 200 | 8.5 °/s | 375 m | 2.0 s | 11.5 s | about 20° |
| 250 | 6.8 °/s | 585 m | 2.0 s | 13.9 s | about 24° |
| 280 | 6.1 °/s | 735 m | 2.0 s | 15.3 s | about 26° |

A 100 → 200 acceleration at the ordinary 1 m/s² takes about 28 s, so a slow break ends long before
200. That is why the speed goal has to stand for "acceleration to 200" to mean anything (U62).

### 2. "If not able to maintain, bank gives first"

I agree with the main loop's reading with one sharpening: "maintain" is the level turn, and the
signal the law has for "cannot" is that **the collective cannot rise as asked** (it is on its stop,
or a rank-1 guard holds it: rotor RPM, blade stall, engine spool). That is `shortfall` (line 3636).
It fires before height is lost, which is the point.

The existing ordinary chain already does it; no new rule:

1. **Bank eases at once.** `phi_scale = 1 − k_phi_give × (shortfall − speed_give_capacity)`,
   floored at `phi_ff_min_scale` (4.0, 0.05, 0.3: unchanged). At 40° the floor is about 12°. In a
   break today this is multiplied by `(1 − break_release)`, which switches it off while there is
   height to spend; that factor goes, so the ordinary ease acts.
2. **Then the acceleration eases, only if he is actually sinking** (`law_power_balance` →
   `accel_scale`; a level turn has `w_target` 0, so a sink counts as "climb not got").
3. **Height gives last.** Nothing forces it; the floor and terrain protection are below it.

Two things to say plainly:

- **Between collective 0.8 and the stop the order is not strict.** The power share starts easing
  the acceleration from `routine_power_soft_collective` (0.8) if he is sinking, while the bank ease
  starts only at a shortage. Making it strict would take one more break-only site (no power share
  in a break). Not done: the estimate below puts a 150 → 200 break at about 0.55, under the band.
- **The ease is not latched.** `phi_scale` is recomputed every step, so the bank can come back
  when the shortage ends. In the old break that return caused a second raise (the upset). Here the
  bank returns into a law that is already holding height, not into a released sink, so the raise
  it asks for is the routine one. Watched on the card, not designed around.

### 3. Removal list

`is_break` after this plan means only `state.rate_override_deg_s ~= nil`, and is read at **two**
sites: the heading shaper's break branch (rate ceiling at 40°, `break_omega_heading`, roll-in
acceleration; lines 1963–1983) and `law_bank_target_limit_deg` (the bank target bound, lines
731–735, two calls at 3847). Both are what "40° of bank, faster" is.

| goes (`flight_control.lua`) | lines | what replaces it |
|---|---|---|
| state `break_entry_h_m`, `break_entry_ias_kmh`, `break_entry_u_c`, `break_s_turn_peak` (set, carried, cleared) | 996–1005, 1030–1067, 1368–1376, 4138–4145 | nothing; `rate_override_deg_s` alone marks a break |
| `break_floor`, and the height goal raised to it | 2081–2086 | the ordinary floor `f_eff` |
| `break_release`, `s_h` | 2093–2133 | nothing |
| break leaves HOLD (`exit_now`) and has no terrain rise rate | 2141, 2169 | the height goal set at entry already starts FOLLOW; ordinary terrain following |
| `floor_for_arrest = break_floor` | 2248–2249 | the ordinary line (floor less the 5 % dip) |
| `routine_vertical … and not is_break` | 2530 | a break is routine vertical flight: rate band, sink wall, routine collective floor, power share |
| governor's break branch | 2660–2677 | the routine governor (`power_limited`) |
| `a_u_d = (1 − break_release) × …` | 3213–3214 | the ordinary demand: he holds height in the turn |
| `break_drop`, `s_turn`, `u_c_hold`, `w_hold`, the hold's lowering clamp | 3302–3378, `u_c_candidate` | `u_c_candidate = u_c_candidate_ordinary`; Stage 1's lowering bound (0.8 /s at 150 km/h and above) already covers the clamp |
| `vff_gate … and not is_break` | 3440 | ordinary feed-forward |
| one-way window | 3489–3495 | nothing: no hold to protect |
| `effective_shortfall` | 3652–3655 | `shortfall` |
| `speed_yields … or is_break` | 3695 | speed yields under floor/terrain protection only; routine power share otherwise |
| `recovery_phi_scale` | 3739–3750 | the ordinary `phi_scale` (section 2) |
| speed integral frozen in a break | 3827 | ordinary freeze rules |
| `yaw_holding_heading … and not is_break` | 3977 | the `r_ref` test beside it, as at the end of any turn |
| end-of-break height rewrite and FOLLOW reset | 4146–4162 | the goals set at entry stand |
| `break_rate_ceiling` (heading shaper's second return) | 1871, 1983, 2032 | nothing (only `s_turn` read it) |
| `is_break`, `break_release` in `law_altitude_shaper`'s return | 2778, 3071 | `local is_break = state.rate_override_deg_s ~= nil` in `law_update` |
| trace fields `break_hold_w`, `u_c_hold`, `s_turn`, `s_h`, `one_way` and their `dbg_*` (also `dbg_break_drop`, `dbg_break_release`, `dbg_recovery_phi_scale`, `dbg_effective_shortfall`) | 1447, 5301, 5366 | nothing |
| limit `break_max_height_loss_m` (default and bound) | 287, 333 | nothing |

| goes (elsewhere) | what replaces it |
|---|---|
| `flight_profile.lua`: `break_height_give_band_m`, `break_recovery_lead_s`, `break_collective_drop_frac`, `break_drop_speed_scale_min`, `break_drop_speed_low_kmh`, `break_drop_speed_high_kmh`, `k_phi_recovery_ease` | nothing |
| `aircraft-layer/src/api/server.py`: the `break_max_height_loss_m` bound (line 668) | nothing |
| `body-layer/src/belief/flight_control.py`: `BREAK_MAX_HEIGHT_LOSS_M` and its entry in `flight_control_limits()` | nothing; `body-layer/config/defaults.toml` regenerated (check the rendered file) |

**Stays, and why.** `break_max_bank_deg` 40 and `break_omega_heading` 1.0 (the break itself);
`rate_override_deg_s`, the wire's `turn_rate_deg_s`, `BREAK_TURN_RATE_DEG_S` in the rule file and
`desired.turn_style` (they mark the break and carry it across a park; the 40 °/s figure only binds
below about 42 km/h, where the hover blend already rules); the settle clear and its write-back; the
unpark carry. Constants shared with ordinary flight (`k_phi_give`, `speed_give_*`,
`k_theta_speed_give`, `t_roll`) are untouched.

**Constants (step 3a).** One new: `break_speed_goal_kmh = 200` (`flight_profile.lua`; source: the
user's words, and 2026-11-30 *"200-250 km/h range is normal in combat flight"*; sane range 100–280;
it changes behaviour, so it would be a tuning constant if it lived in body-layer). Grepped for an
existing constant of the same unit and concept: `MAX_IAS_KMH` 280 (the cap; 200 is under it),
`speed_give_floor_kmh` 100 (unrelated: the yield floor). None governs a break's speed.
Non-finite: checked in `law_break_goal` with `law_is_finite`; treated as "part not present".

### 4. Protections

Unchanged and the ordinary ones: the floor (50 m, or the commanded height if lower, with its 5 %
dip line), the terrain look-ahead, the sink wall, VRS caps, rotor RPM, blade stall, engine spool,
the bank target bound, Stage 1's counter, lag and lowering bound. "Entry height minus 100 m" is no
longer a protective line or anything else. Against real ground the ordinary protection eases the
bank through the same `phi_scale` when the collective runs short.

### 5. The risk at speed, plainly

A level 40° turn needs 1.31 g. The break used to lower the collective at roll-in; now it raises
it, at the speed where the upset was. Stage 1's counter meets that raise and **has not been
confirmed in a turn above 200 km/h**.

What the law asks for at 250 km/h, from the code:

- **How it rises.** The load feed-forward is negligible (`k_lift_ff` 0.05 × 0.31 = 0.015). The
  raise comes from the integrator, `k_collective` 0.08 × (wanted − measured vertical acceleration).
  A 40° bank with no added lift is 2.3 m/s² short, so about **0.18 /s**; with a few m/s of sink and
  a few metres of height error added by the feedback terms, about **0.3 /s** at most. Then Stage 1:
  lagged 0.4 s, countered with 0.29 of stick per unit.
- **How much.** Level trim at 250 is 0.34 (reference flights). Collective in a level bank was not
  flown, so this is an estimate: about **+0.2 to +0.4**, ending near 0.55–0.75. (Power for 1.3 g at
  250 is roughly +150–250 kW; a climb of 8 m/s at 200 costs 0.72 for about 670 kW. The user's own
  250 left break went 0.37 → 0.55 while banked.) The 2026-12-01 traces hold no level banked flight
  at speed to check it against.
- **Against the upset.** Sortie 15's raises peaked at **1.1 /s** (0.35 → 0.96 in about 1.7 s) under
  floor protection asking 5 m/s². The level turn asks a quarter of that rate and about half the
  travel. The pilot's own raise at 285 km/h was 0.66 /s with the stick led forward, and the nose
  stayed.
- **What bounds it.** No constant bounds a raise rate as such. The routine vertical demand is
  bounded (2 m/s² from 200 km/h, `a_u_d_up_max_g` overall), and the integrator gain turns that into
  a rate. So: not violent by the numbers, but bounded by gain, not by a limit.

Where it can still go wrong:

- **Low and fast.** If the roll-in sink reaches the floor line, protection asks 5 m/s² and the
  1.1 /s raise is back. That is the ordinary protection, unchanged by direction. The card flies
  low breaks at 150 first and no low break at 250.
- **280 and above.** Level flight already takes 0.9–1.0. The bank eases almost at once and the
  break is little more than an ordinary turn. Correct by the user's rule, but not a break.
- **The bank overshoots** (48–56° seen before, accepted): 1.5–1.8 g for a moment, so the ask is
  briefly larger than the figures above.

If the 250 row shows a nose kick or a sink at roll-in, the simplest change of shape is a slower
roll-in for breaks: `break_omega_heading` 1.0 → about 0.6 (existing, break-only, one number). Not a
limiter. Not done now, so that the card measures the plain version.

### 6. Tests (`aircraft-layer/tests/`, real-Lua toy plant; fast set while working)

The classification is by name and premise; the Implementer reads each before acting and reports
any that turn out to belong in another row.

**Go: their premise is withdrawn by the user** (height spent on purpose, the lowered and held
collective, the release fraction, the break's own floor, sink-driven easing, the height adopted at
the end): `TestBreakHeightFloor`, `TestLV2HeightGivesFirst`, `TestLV2BreakFloorIsBreakOnly`,
`TestLV2ReworkReleaseCollectiveOffset`, `TestLV2ReworkSpeedScaledDrop`,
`TestLV2ReworkBE7NoMarginFromEntry`, `TestLV2ReworkRecoveryBeforeTheFloor`,
`TestLV2ReworkTerrainOverride`, `TestLv2ReworkRollOut`, `TestLv2ReworkBE6BankEase`,
`TestLV2ReworkSinkSignalCorrection`, `TestFlyLikeThePilotBitIdenticalOutsideABreak`,
`TestFlyLikeThePilotBreakSetAndHold`,
`test_a_break_holds_its_dropped_collective_below_the_routine_floor`,
`test_after_a_break_the_collective_goes_no_lower_and_the_arrest_completes`,
`test_speed_integral_is_frozen_in_a_break`; in the s14 file
`test_a_break_never_steps_the_collective_down_faster_than_a_lever_moves`,
`test_floor_protection_in_a_break_from_a_real_sink_starts_level`,
`test_a_break_that_needed_floor_protection_keeps_the_collective_to_its_end`,
`test_in_a_break_w_tf_aims_at_zero`.

**Rewritten** (same subject, new premise: a break is a level turn under the ordinary protections):

| test | becomes |
|---|---|
| `TestLV2ReworkRealAircraftNeverCrossesTheFloor` (3) | one test: a break entered at 60 m at 150 and 200 km/h never crosses the ordinary floor line |
| `test_a_break_near_the_floor_over_flat_ground_ends_inside_u52` | a break near the floor ends within 10 % of its entry height (U52's 85/95 m figure is withdrawn) |
| `test_a_ridge_on_the_roll_out_of_a_break_near_the_floor` | terrain protection in a 40° turn acts as in an ordinary turn |
| `test_u48_the_line_is_under_the_floor_outside_a_break_only` | the dip line is the same in a break |
| `test_new_goal_break_and_floor_binding_force_follow_in_the_same_step` | the break case goes through its height goal |
| `test_gate_excludes_break_and_capped_or_floored_collective` | the break clause dropped |
| `TestRateOverrideClearing.test_heading_goal_with_a_rate_sets_both_fields` | one field |
| `TestLV2ReworkBankAndLiftLength` | lift length near sec 40° at any height |
| `TestBlB147SplitIsBehaviourPreserving`, trace-label lists, hand profiles | golden lines of break steps re-recorded; **every non-break line must be byte-identical** (say which changed in the commit message) |

**Kept as they are** (must stay green): `TestBreakTurnChannel`, `TestLV2BreakBankRateCap`,
`TestLV2BreakShaperBandwidth`, `test_bank_target_in_a_break_is_clamped_to_the_break_bank`,
`test_not_suppressed_during_a_break_u5_reverted`, `TestUnparkCarriesAStandingBreak`,
`TestLv2ReworkAntiWindupCombinedOutput`, the other two `TestRateOverrideClearing`, all of body-layer's
break tests except the limit's.

**New, few:**

1. **Off-break is bit-identical.** Stage 1's method: every state field at `%.17g` over its five
   non-break scenarios, recorded on `3835b2e5` and compared after. A break scenario must differ.
2. **Level.** 90° left and right at 150, 200, 250: height stays within 10 % of entry (expect a few
   metres), bank reference reaches the 40° rate, the collective is not lowered at roll-in, the
   mirror holds. Coupled plant at 250.
3. **The raise at 250 is the routine one.** Peak collective rate in test 2 at 250 stays under
   0.6 /s (the pilot's own hand raise; expect about 0.3). The figure found goes in
   `implementation.md`. A pin, not a limiter.
4. **Bank gives first.** Collective authority cut in the plant: the bank eases on the first
   shortage step, before the height error passes 10 %; the allowed acceleration is unchanged until
   he sinks; height recovers.
5. **The three goals.** `law_break_goal`: from a climb the height goal is the reference height and
   the reference does not step; under the floor in force it is the floor; a goal of 150 becomes
   200, 250 stays 250; non-finite inputs leave the part out; parts carried by the message are not
   overwritten. Through `run_active_frame`: the desired state holds the same height and speed on
   that frame and they are not applied a second time; a speed spoken mid-break is flown at once; an
   unpark with a standing break is not re-levelled.
6. **After.** The goals stand at the end; no state field named `break_*` exists; the trace line has
   none of the removed labels.
7. body-layer: `flight_control_limits()` no longer carries `break_max_height_loss_m`.

### 7. The card (branch `main` after merge; air start; write-up only, not published)

In order. Take the controls at once if the nose rises by itself or he sinks hard. Bring back the
flight trace and the debug log.

| row | set up | say | expect |
|---|---|---|---|
| 1 | 150 km/h, 300 m, level | "break turn left", then right | about 40° of bank, height within 30 m, 90° in about 10 s, speed rising toward 200 during and after |
| 2 | 200 km/h, 300 m | left, then right | as row 1, about 12 s, speed stays 200 |
| 3 | 150 km/h, climbing 200 → 500 m | break either way mid-climb | he stops climbing and turns level within about 20 m of where the break was called; stays there after |
| 3a (added after review, 2026-12-04) | 200 km/h, descending from 600 m | break either way mid-descent, above 300 m | he stops descending and turns level; the collective comes up quickly but smoothly, the nose stays down, about 15 m lost (toy plant: 0.60 /s flown) |
| 4 | 150 km/h, 80 m | left, then right | level, never under 50 m, no sudden collective |
| 5 | 200 km/h, 80 m | either way | as row 4 |
| 6 | 250 km/h, 300 m or more | left, then right | level turn, about 14 s, the collective comes up smoothly (about a quarter of its travel at most), the nose stays down, speed stays near 250 |
| 7 | any break at 200 | during it: "speed 250" or "altitude 400" | he starts for it at once, still turning |
| 8 | after any break | nothing | holds the new heading, the entry height, and 200 or his own faster speed |

Not on the card: a low break at 250, and 280 and above.

### Co-moving Fields

Built by grep of every site that writes `rate_override_deg_s`, `alt_goal_m`, `speed_goal_mps` and
the desired state's stamps. One field is written from outside (the break command) and cleared from
inside (the settle).

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `fc_law.rate_override_deg_s` | external (goal), internal (settle) | break applied (`apply_desired_changes_to_law`) | set; `alt_goal_m` = entry height (≥ floor in force), `alt_goal_ref` "agl", `speed_goal_mps` ≥ 200 km/h, all on the same frame |
| `desired.alt_m` / `alt_ref` / `ias_kmh` and `fc_applied_stamp_alt` / `_spd` | internal (`write_internal`) | break applied | equal to the law's goals; applied stamps equal the desired stamps, so the next frame applies nothing |
| `fc_law.rate_override_deg_s`, `desired.turn_rate_deg_s`, `desired.turn_style` | internal | heading in band (line 4136, write-back 6294) | all cleared together; height and speed goals untouched |
| same | external | ordinary heading or turn command (lines 995, 1029) | cleared; height and speed goals untouched |
| same | internal | take (`law_init_at_take`, line 1367) | nil; then the unpark carry (6179) may set it again from the desired state, with no height or speed write |
| removed fields | n/a | every site in section 3 | `grep 'break_entry_\|break_s_turn_peak\|break_release\|break_floor'` over the two Lua files returns nothing |

### Affected Modules / Files

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — the removals, `law_break_goal`, the
  write-back.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — seven constants out, one in.
- `aircraft-layer/src/api/server.py` — one bound out.
- `aircraft-layer/tests/test_flight_control_law.py`, `…_law_s14_2026_12_01.py`,
  `test_flight_control_lua.py` — section 6.
- `body-layer/src/belief/flight_control.py`, `body-layer/config/defaults.toml`, its test — the
  limit out.
- `aircraft-layer/CLAUDE.md` (the `flight_control` paragraph), `body-layer/ROADMAP/BL-B150.md`.
- Not changed: `flight_desired.lua`, the wire shape, the rule file, speech, mode 2,
  `crew_console.py`.

### Implementation Plan

One batch, so one performance and one security pass after stage 3.

1. Record the off-break digest on `3835b2e5` (test 1). Remove everything in section 3; the two
   `is_break` sites remain. Delete the "go" tests. Suite green except the listed rewrites.
2. `law_break_goal`, the write-back and stamp sync, `break_speed_goal_kmh`. New tests 2–6, the
   rewrites, body-layer's limit.
3. Re-measure the Lua local counts (`luac5.1`; `law_update` was 162/200 after Stage 1 and should
   fall). Docs. Card rows from section 7.

### Risks & Unknowns

- Section 5: the raise in a turn above 200 km/h is unflown.
- The toy plant is a sanity model. "Height within a few metres" is its figure, not DCS's.
- An existing user config or an older body-layer that still sends `break_max_height_loss_m`: check
  what the limits parser and the tuning loader do with an unknown key, and say so in
  `implementation.md` (both sides deploy together, so this is a check, not a design).
- A break from a hover now starts a departure to 200 km/h (the rate is already blended to a pedal
  turn there). Ordinary acceleration, sane values; said here so it is not a surprise.
- A barometric height goal becomes an AGL one at a break. Only AGL is commanded today.
- The earlier break answers this replaces "for now": one third of entry height, the 100 m
  clearance, the 30° eased bank, the lowered collective, −25° nose, U57. They can come back as
  refinements, each as an input to the law (`[[BL-B154]]`), not as a branch.
- The 2026-12-03 goal check (`alignment.md`, FB1–FB15) was written for the withdrawn design. The
  plan check should trace this section to the user's two quoted messages instead.

### Second-order effect

Makes `[[BL-B154]]` easier: the law then has one path for vertical, speed, shortage and
protection, with no break state for any of them to consult, so the rule inventory it starts from is
shorter by the tables in section 3, and a break is already expressed the way that item wants
everything expressed, as required changes in heading, height and speed.

### Decisions Requiring User Input

- **U62 — DECIDED: yes** (*"U62 - yes. OK to build break."*; on the tests: *"OK to modify and remove related
  tests."*). **After a break, do the three goals set at entry stand?** He rolls out on the new heading,
  at the height he had when you called it, and holds 200 km/h (or your own faster speed), still
  accelerating to 200 after the turn if he is not there. — recommend: **yes**; why: it is the
  ordinary law with no end-of-break rule, and "acceleration to 200" otherwise stops when the turn
  does (a 90° break at 100 km/h is over in 7 s, 200 takes 28 s). It replaces two earlier answers
  given for the old break: *"hold whatever we end up, I can always command a new speed"* (speed)
  and holding the height the break ended at. The build assumes yes; the other answer is a small
  addition at the break's end.

Stated, not asked: a height or speed spoken during a break is flown at once; between collective
0.8 and its stop the acceleration can ease before the bank does (section 2); a break from a hover
departs to 200 km/h; U60 is closed with the stage it belonged to.

