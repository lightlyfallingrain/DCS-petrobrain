# BL-B154: one flight law for mode 1 (plan)

Petrobrain is a hobby add-on for the DCS World flight-simulation video game. The Mi-24P, its controls and
its flight law are simulated game systems; nothing here touches real hardware.

Architect pass, 2026-12-04, on `feature/bl-b154-one-law` at `0533f111`. Design and plan only; no product code.
Specification: the user's words in `docs/acceptance/2026-12-03-sortie-feedback.md` from "Step back" to the end;
`explore-notes.md`; `alignment.md` (OL1 to OL22, findings 1 to 7, "Settled by the user"). Analysis: `inventory.md`.
Every number is marked **measured** (read from a log by a scratch script, this pass or the inventory),
**inferred**, **first cut** (no measurement yet), or **existing** (already in `flight_profile.lua`).

---

## Part 1: for the pilot

### Goal

Petrovich flies with one law: from the speed, height and heading you asked for he works out how the lift
vector and the yaw force must change, and moves all four controls together by small corrections against what
the aircraft is actually doing; limits and ground are numbers that law is given, not separate rules.

### What changes in how he flies

Today he computes where each control should *be*, from angles and slow trims, and about a hundred side rules
catch what that gets wrong. In the new law he computes how much each control should *move*, every step, from
the difference between the acceleration he wants and the acceleration he measures. A collective movement is
solved together with the stick and pedal movement that balances it. Nothing is remembered from one
manoeuvre to the next: where the controls rest is simply where they are when nothing needs to change.

### What you will notice

- **Collective and stick move together.** On a raise the stick goes forward and the right pedal goes in with it,
  not after the nose has started. On a lowering the pedals go with it and the stick follows the nose within a
  tenth of a second.
- **No nose kick on a raise at 250.** In sortie 15 the stick sat 0.15 to 0.2 aft of where it needed to be for the
  first 0.8 s of the raise (measured). That lag is what the new law removes.
- **Quiet hands in steady flight.** The controls should be nearly still when level, with small quick corrections.
- **Changes start and end softly, all at once.** "Altitude 300, speed 250, heading 090" is one blended manoeuvre.
  A new command mid-change continues from what he is doing, with no step.
- **When power runs short he gives a little of what is steady.** Holding 250 and climbing, speed may sag up to
  10 % (25 km/h) and comes back. Heading hold does not give.
- **When controls run short the collective stops rising, then comes down.** You would see a raise pause or ease,
  not a kick.
- **Ground avoidance looks the same as an ordinary climb, just prompter.** Nothing else changes character while it works.
- **Nothing new to hear.**
- **What may be worse at first:** height and speed holds may be a little looser than today until the values are
  tuned from flights; the pedals at speed are the least changed part and the right yaw at level-off may persist
  until Stage 2.

### What you must do

1. Review the diagrams below and answer U63 to U67.
2. Fly one measurement flight before the new law flies at all (Stage 0, about 15 minutes, hands on the controls
   plus a short written-step run). It decides three numbers the logs cannot give.
3. Then one short card per stage. `main` keeps flying today's law unless you put a flag file in place before the flight.

### Diagram 1: the law in one picture

*From what you asked for to four control movements, with the aircraft's own motion fed back at every step.*

```mermaid
flowchart TD
  CMD["Your commands<br/>speed, height, heading"] --> SC["Smooth change<br/>one S-curve per goal<br/>value, rate, acceleration"]
  LIM["Limits and ground<br/>numbers only"] --> SC
  LIM --> SHARE
  SC --> WANT["Wanted acceleration<br/>forward, sideways, up"]
  WANT --> SHARE["If lift is short<br/>what is steady gives"]
  SHARE --> DIR["Lift direction<br/>nose and bank to aim for"]
  SHARE --> LEN["Lift length<br/>up acceleration"]
  DIR --> ANG["Wanted turning<br/>of nose, bank, yaw"]
  ANG --> SOLVE["Solve all four<br/>control movements together"]
  LEN --> SOLVE
  LIM --> SOLVE
  SOLVE --> OUT["Stick, roll stick,<br/>collective, pedals<br/>each moved a little"]
  OUT --> AC["Aircraft"]
  AC --> TEL["Measured<br/>accelerations, rates,<br/>control positions"]
  TEL --> WANT
  TEL --> ANG
  TEL --> SOLVE
  TEL --> LEFT["Control left<br/>on each axis"]
  LEFT --> SOLVE
  LEFT --> SC
```

### Diagram 2: a collective raise at 250, step by step

*The stick and pedal go in with the collective; the nose is corrected before it has moved; the raise waits if the stick is running out.*

```mermaid
sequenceDiagram
  participant G as Goal
  participant L as Law
  participant C as Controls
  participant A as Aircraft
  G->>L: more lift wanted, for example ground ahead
  L->>L: lift short by X, solve the movement
  L->>C: collective up a little, stick forward 0.29 of it, right pedal 0.23 of it
  C->>A: all three move in the same step
  A-->>L: nose acceleration, lift gained, yaw, 0.1 s later
  L->>L: nose rising faster than wanted? add forward stick now
  L->>L: forward stick left over 0.5? keep raising
  L->>C: next small movement
  Note over L,C: stick left under 0.5, the raise holds
  Note over L,C: stick left under 0.3, the collective comes down
```

### Diagram 3: what gives when something runs out

*Two different shortages. Short of lift: what is steady lends up to 10 %. Short of control: the collective waits or comes down.*

```mermaid
flowchart TD
  S["Each step"] --> Q1{"Enough stick and pedal left<br/>to stop what is going wrong?"}
  Q1 -->|"no, under 0.3 left"| DOWN["Collective comes down<br/>changes wait"]
  Q1 -->|"marginal, under 0.5"| HOLD["Collective may not rise<br/>changes slow"]
  Q1 -->|yes| Q2{"Enough lift for everything asked?"}
  Q2 -->|yes| ALL["All changes proceed<br/>at their pace"]
  Q2 -->|no| Q3{"Is the ground the reason?"}
  Q3 -->|yes| GRD["Height keeps its demand<br/>bank eases, speed lends up to 10 %"]
  Q3 -->|no| RTN["Held values lend up to 10 %<br/>changes in progress slow together<br/>heading hold does not give"]
  DOWN --> BACK["Comes back by itself<br/>when the shortage ends"]
  HOLD --> BACK
  GRD --> BACK
  RTN --> BACK
```

### Diagram 4: where protections enter

*Every protection hands the law a number: a bound on a change, a ceiling on the collective, or a climb that is needed. None of them moves a control itself.*

```mermaid
flowchart LR
  subgraph B1["Bounds on the smooth change"]
    P1["Speed never aimed above 280"]
    P2["Sink rate by speed, vortex ring"]
    P3["Climb and sink 8 m/s"]
    P4["Nose and bank limits"]
    P5["Height goal from radar altitude following"]
  end
  subgraph B2["A climb that is needed"]
    P6["Floor"]
    P7["Ground ahead"]
  end
  subgraph B3["Collective ceiling"]
    P8["Rotor RPM"]
    P9["Engines spooling"]
    P10["Blade stall near the speed limit"]
    P11["Control left on nose, bank, yaw"]
  end
  B1 --> SC["Smooth change"]
  B2 --> WANT["Wanted up acceleration<br/>the larger of routine and needed"]
  B3 --> SOLVE["Solve"]
  SC --> WANT --> SOLVE
```

### Diagram 5: how the two laws share the aircraft

*One switch, read before the flight. Everything around the law is shared, so take and hand-back are the same code for both.*

```mermaid
flowchart TD
  FLAG["Flag file present<br/>before the mission starts?"] -->|no| OLD["Today's law<br/>default on main"]
  FLAG -->|yes| NEW["New law<br/>its own file"]
  subgraph SH["Shared, unchanged"]
    EST["Telemetry and estimator"]
    GOAL["Goals and commands"]
    LIMS["Limits"]
    TER["Terrain data and helpers"]
    TAKE["Take, hand-back, park, SAU"]
    OUTS["Output stage<br/>rate limit, bad-value hold, write"]
  end
  EST --> OLD
  EST --> NEW
  GOAL --> OLD
  GOAL --> NEW
  LIMS --> OLD
  LIMS --> NEW
  TER --> OLD
  TER --> NEW
  TAKE --> OLD
  TAKE --> NEW
  OLD --> OUTS
  NEW --> OUTS
```

### Diagram 6: stage order

*Each box is one build, one card, one go or no-go. `main` flies today's law until the last box.*

```mermaid
flowchart LR
  S0["0 Measure<br/>one flight, no new flying"] --> S1["1 Hold level,<br/>take, hand back"]
  S1 --> S2["2 One change at a time<br/>150 to 250"]
  S2 --> S3["3 Changes together,<br/>power short"]
  S3 --> S4["4 Ground: floor,<br/>ground ahead,<br/>radar altitude"]
  S4 --> S5["5 Breaks"]
  S5 --> S6["6 250 to 280,<br/>the 280 cap"]
  S6 --> S7["7 Slow flight<br/>and hover"]
  S7 --> S8["8 Old law removed,<br/>new is the default"]
  S0 -.->|"no-go: stay with today's law,<br/>tidy it instead"| ALT["Cheaper path C"]
  S2 -.->|"no-go"| ALT
```

### Decisions Requiring User Input

- **U63: Build the new law beside today's, chosen by a flag file you place before a flight, with today's law the
  default on `main` until every stage has passed, and today's law and its tests deleted at the end?** recommend:
  yes; why: it lets each card fly the whole new law in a small part of the flying, and nothing reaches you unasked.
- **U64: Limits for ordinary flight: nose within −15° to +15°; he never asks the nose to move faster than about
  10 °/s or the bank faster than about 20 °/s; in a break the same nose limits with 40° of bank?** recommend: yes as
  first cuts; why: 10 °/s is just above the calm nose rates in passed flights (9 °/s measured) and well under the
  18 °/s of the upset; you have given no number for these yet (alignment W3).
- **U65: In a break, when power runs short: bank eases first and the acceleration to 200 keeps going (as you first
  said), or both ease together?** recommend: bank first; why: below 200 the speed is the thing in danger, and a
  flatter turn costs less lift. This is the re-examination you asked for on 2026-12-04.
- **U66: Until the slow-flight stage, with the new law chosen: a take below 100 km/h is flown by today's law for that
  whole take, and "speed" below 100 while on the new law is flown as 100 with "unable"?** recommend: yes; why: the new
  law has no slow-flight content before Stage 7, and the two laws must never swap in the air.
- **U67: Fly the measurement flight (Stage 0) before any new-law flying?** recommend: yes; why: three things the
  logs cannot show decide whether the design holds at 250 and above (below, "What the logs cannot show").

---

## Part 2: the design

### Value against effort (step 1a)

- **The challenge.** A second complete law (about 1500 to 2000 Lua lines with tests), an estimator extension, a
  replay harness, eight stages and seven flight cards. The method is sensitive to loop delay and to how well the
  control effect is known (toy check below: clean between 0.7 and 1.5 of the true effect, a slow wobble or a fast
  buzz outside it).
- **Why the value is smaller than it looks, right now.** Ordinary flight passes today and the simple break has
  already removed about twenty of the rules that made sortie 15. The open flying defects are few (fast break
  not yet re-flown, right-break wobble, right yaw at level-off). The new law does not mainly buy better flying
  next week. It buys predictability and a law where the next wish (hover commands `[[BL-B144]]`, rates as goals,
  another helicopter) is a target and a table, not another rule.
- **Cheaper alternatives.** (C) Tidy today's law in place: one meaning of "out of power", protection as one input,
  one S-curve generator. And one fix this pass's log check points at directly: today's pitch loop is slow and
  lightly damped (natural frequency 1.4 rad/s, damping 0.23, inferred from `k_theta` 0.03, `k_q` 0.01 and the
  measured 65 °/s² per 1.0 of stick) and its stick was 0.15 to 0.2 behind for 0.8 s of the sortie 15 raise
  (measured). Raising `k_q` and strengthening the raise counter is days of work. (A) Replace one axis at a time
  inside today's law: rejected by the goal check (finding 3) because two forms meet inside one function.
- **Advice.** The user has set this direction in words and has started the workflow, so it is built, and built
  fully. The plan keeps two cheap exits: after Stage 0 (the measurement flight) and after Stage 2. Either no-go
  falls back to path C, and the estimator signals, harness and measurements carry over.

### What reading the code and memory turned up (steps 2, 3a)

- **The seam already exists.** `flight_control.lua` drives the law through three pure functions over a state table:
  `law_init_at_take`, `law_update` (30 Hz), `law_outputs` (every frame). A second law is a second set of those three.
- **The simple break is merged.** V3, V4, V32, V37 to V41, H16, P9, O7 and O8 of the inventory are already gone
  (`grep` for `one_way`, `break_hold`, `break_release`: 0 hits). A break today is `state.rate_override_deg_s ~= nil`.
- **Existing constants that govern what this plan designs** (grepped in `flight_profile.lua`): `omega_heading` 0.3,
  `omega_alt` 0.5, `omega_speed` 0.5, `law_zeta`, `t_roll` 2.0, `heading_accel_cap_deg_s2` 6.0,
  `alt_accel_cap_mps2` 1.0 (`_fast` 2.0 at 200), `speed_accel_cap_mps2` 1.4, `goal_jerk_*` (0.5, 5, nose-up 1.5),
  `schedule_gain_min` 0.3 to `schedule_full_speed_kmh` 150, `theta_min/max_deg` ±15, `break_max_bank_deg` 40,
  `break_omega_heading` 1.0, `break_speed_goal_kmh` 200, `routine_climb/descent_rate_mps` 8,
  `routine_descent_rate_max_mps` 10, `routine_collective_min` −0.5, `protective_accel_cap_mps2` 5,
  `protective_w_cap_mps` 12, `a_u_d_up/down_max_g`, `w_ref_lead_max_mps` 2, `rotor_rpm_warning_pct` 88,
  `collective_ease_rate_near_rpm_warning` −0.3, `spooled_rpm_pct` 93, `engine_rpm_gentle_floor_pct` 74,
  `collective_rate_gentle_min_per_s` 0.2, `retreating_blade_stall_margin_kmh` 20, `collective_ff_rate_max_per_s` 0.8,
  `stick_counter_*` tables, `k_pedal_from_collective_rate*`, `lambda_hover_kmh` 25, `lambda_forward_kmh` 80,
  `hover_yaw_rate_max_deg_s` 8, `floor_dip_tolerance_frac` 0.05, `terrain_follow_*`, `speed_give_max_delta_kmh` 50,
  `law_hz` 30, estimator windows `w_v_s` 0.1, `w_a_s` 0.2, `w_a2_s` 0.1; module `OUTPUT_RATE_LIMIT_PER_S` 4.0;
  `fc_limits.max_ias_kmh` 280, `floor_agl_m` 50. The new law **reuses these values** wherever the table below
  says "existing"; it adds a matrix, a pace pair and the control-left thresholds.
- **Memory.** "A limiter is silent only if replayed" (architect): applied below, and it changed the design (the
  first danger measure tried bound in passed flights; the one adopted does not). "Body rates against Euler rates
  in turns" (architect): the solve works in body rates with the turn kinematics written out. "`law_clamp` passes
  NaN" (security, `[[AC-B24]]`): the new file does not use `law_clamp` for a boundary value.
- **Lua limits.** Main chunk of `flight_control.lua` 175 of 200 locals, `law_update` 147 of 200, 27 of 60 upvalues
  (`[[BL-B151]]`).

### 1. The law's form

Notation: `f, r, u` forward, right, up in the level heading frame; `θ, φ, ψ` nose, bank, heading; `p, q, r_b` body
roll, pitch, yaw rate; controls `s` (stick, + aft), `l` (roll stick, + right), `c` (collective, + up), `d` (pedal,
+ left), cockpit units −1 to +1. A hat is a measured value after the common filter. A star is a wanted value.

**1.1 Signals: what is read, how often, how late**

| Signal | From | Rate | Filter | Noise after filter | Delay |
|---|---|---|---|---|---|
| Body rates `p, q, r_b` | `LoGetAngularVelocity`, raw | each law step (30 Hz set, 27 to 28 achieved, **measured**) | none | 0.06 / 0.13 / 0.06 °/s (**measured**, quiet flight) | |
| Angular acceleration | difference of the rates over `N = 3` steps (0.1 s) | 30 Hz | box, `N = 3` | 0.05 to 0.17 pitch, 0.13 to 0.65 roll, 0.09 to 0.14 yaw °/s² at 50 to 275 IAS, all samples with still controls (**measured**) | 0.05 s |
| Velocity, world | `LoGetVectorVelocity` | 30 Hz | existing `w_v_s` | | |
| Linear acceleration `â_f, â_r, â_u` | difference of velocity | 30 Hz | outer stage: existing windows (about 0.2 s); lift row: `N = 3` | 0.03 to 0.04 m/s² (`N = 3`, **measured**) | 0.05 to 0.1 s |
| Attitude | `LoGetADIPitchBankYaw` | 30 Hz | none; mean over the outer window where the outer stage adds to it | | |
| Control positions `ŝ, l̂, ĉ, d̂` | cockpit arguments 1100 to 1103 | 30 Hz | **the same box, `N = 3`, shifted by the control-to-acceleration lag** | | written command to cockpit 0.08 to 0.11 s (**measured**, includes one law step); cockpit to acceleration 0 to 2 steps (**measured**: best fit at lag 2 for pitch, lag 0 for roll and yaw) |
| IAS, heights, ball, rotor and engine RPM | as today | 30 Hz | as today | | |

"Filtered alike" is the rule that makes an incremental law stable: the acceleration it compares against and the
control position it adds to must describe the same instant. Both pass the same box of the same length, and the
control position is delayed by the measured lag (first cut: 2 steps pitch, 1 step lift, 0 roll and yaw; confirmed
by Stage 0's written steps). The **non-finite rule**: each of these is checked with `law_is_finite` where the
estimator stores it. A non-finite value makes that signal "missing" for the step: the row that needs it solves
zero movement (the control stays where it is), and the existing output hold (`output_hold_release_s`, 1 s) hands
back if it lasts. It never becomes a default that reads as plausible.

**1.2 The smooth change (one generator, used three times)**

For each goal `x ∈ {speed, height, heading}` the generator holds `(x_ref, v_ref, a_ref)` and each step moves them
toward the goal under four bounds: value, rate `v_max`, acceleration `a_max`, jerk `j_max`.

```
v_des = clamp( sign(e) * sqrt(2 * a_max * |e|),  -v_max, +v_max ) + goal_rate      e = x_goal - x_ref
a_des = clamp( (v_des - v_ref) / T_a,  -a_max, +a_max )
a_ref += clamp( a_des - a_ref,  -j_max*dt*pace, +j_max*dt*pace )
v_ref += a_ref * dt * pace ;   x_ref += v_ref * dt * pace
```

- `T_a` is one time constant per goal, `1 / omega` of the existing `omega_speed`, `omega_alt`, `omega_heading`
  (the break row uses `break_omega_heading`).
- The square-root term is the braking profile: the reference is never asked to go faster than it can still stop.
- `goal_rate` lets a moving goal be followed (radar altitude following hands a height goal and its rise rate).
- **Pace.** `pace` is 1 normally. Two things lower it, down to `pace_min`: (a) the aircraft is *not following*, which
  means it moves away from the reference or faster than it (never merely "not there yet"); (b) control left on any
  axis is under the hold threshold (1.8). It recovers at `pace_recover_per_s` when neither holds. Pace scales only
  the *change asked for*. The correction of unwanted movement (1.3) and a climb that is needed (section 3) are
  never scaled.
- **Lead bound.** `x_ref` and `v_ref` may run ahead of the measured value by at most a set amount per goal. A
  reference that cannot be followed waits. This one property replaces six of today's rules (section 2).
- **Two paces.** Normal and break are two rows of `(v_max, a_max, j_max)`. The low-speed schedule
  (`schedule_gain_min` to `schedule_full_speed_kmh`) scales `a_max` and `j_max` as today: gentler when slow.
- **At a take** `(x_ref, v_ref, a_ref)` start at the measured value, rate and acceleration, so the flight state is
  held. **A new command** changes `x_goal` only; the three reference values carry on.

**1.3 Wanted acceleration (the lift vector that is asked for)**

```
a_f* = a_ref(speed)        + k_v * (v_ref(speed) - V)
a_u* = a_ref(height)       + k_w * (v_ref(height) - w) + k_h * (x_ref(height) - h)
a_r* = V * psi_dot*        psi_dot* = v_ref(heading) + k_psi * (x_ref(heading) - psi)      (forward flight)
a_u* = max( a_u*, a_need )                                                                (section 3)
```

The `k` terms are the correction of unwanted movement: fast, never pace-scaled. There is no integral term: an error
that persists keeps a non-zero wanted acceleration, and the control keeps moving until it is gone.

**1.4 Sharing when lift is short**

Lift needed, in g: `n* = sqrt( (g + a_u*)² + a_f*² + a_r*² ) / g`. Lift available: `n_av = n̂ + G_lift * (c_ceiling − ĉ) / g`
with `c_ceiling` from section 3. If `n* ≤ n_av` nothing happens. Otherwise the shortage is taken from the three
wanted accelerations in proportion to each one's **slack**, a number from 0 to 1:

| What is asked | Slack |
|---|---|
| A change in progress, normal pace | 1 (they slow together: this is "pace slows when not following", applied to all three) |
| A held speed or held height | the unused share of its 10 % (`deviation_frac`, 0.10, the user's number): 1 when on the value, 0 when 10 % off |
| A held heading | 0 (*"Heading I'd like to keep quite stable"*) |
| A turn in progress (bank) | 1 in ordinary flight; in a break 1 (U65: bank gives first) |
| Break acceleration toward 200 | 0 while under 200 (U65) |
| `a_need` (floor, ground ahead) | 0, and everything else has slack 1 while it binds |

A held speed lending to a climb is `a_f*` going negative within its slack: the nose comes up a little, speed sags at
most 10 %, and the `k_v` term brings it back when lift returns. The slack table is the "when" of the law and is
kept in one function, apart from the actions.

**1.5 Direction and length**

```
theta* = theta_bar - (a_f* - â_f) / (g * n̂)        bounded to the nose limits
phi*   = phi_bar   + (a_r* - â_r) / (g * n̂)        bounded to the bank limit in force
```

`theta_bar, phi_bar` are the attitude averaged over the same window as `â_f, â_r`. The denominator is floored at
0.7 g (**existing**, H14). These two lines are how the trim attitude for the present weight, speed and wind is
found: it is whatever attitude gives the wanted acceleration, with no stored trim. Lift length is `a_u*` itself
and goes to the solve as the fourth row.

**1.6 Wanted turning**

Attitude targets become wanted Euler rates, bounded by the rate limits of U64, then body rates with the turn
kinematics (so a steady turn is not fought), then wanted angular acceleration:

```
theta_dot* = clamp( K_att * (theta* - theta), ±nose_rate_max )      phi_dot* likewise with roll_rate_max
q*   = theta_dot* cos(phi) + psi_dot* sin(phi) cos(theta)
p*   = phi_dot* - psi_dot* sin(theta)
r_b* = psi_dot* cos(phi) cos(theta) - theta_dot* sin(phi)
omega_dot* = K_rate * (omega* - omega)          bounded per axis
```

First cuts `K_att` 1.0 /s and `K_rate` 4.0 /s (natural frequency 2 rad/s, damping 1; today's loop is 1.4 and 0.23).

**1.7 The solve**

Four wanted values `ν* = (q̇*, ṗ*, ṙ_b*, a_u*)`, four measured `ν̂`, four controls `û = (ŝ, l̂, ĉ, d̂)`:

```
delta_u = W * G(V)^-1 * (nu* - nu_hat)          u_cmd = u_hat + delta_u
```

`G` is the effect matrix, per 1.0 of control (**measured**, hand-flown, `N = 3` causal filter, this pass; the
inventory's table agrees):

| Row | Stick aft | Roll right | Collective up | Pedal left | Held-out check, 50 to 250 |
|---|---|---|---|---|---|
| Pitch °/s² | **+65** (64 to 70) | −4 | +8 first; see below | 0 | effect right within 0.93 to 1.05 |
| Roll °/s² | −20 (−15 to −38) | **+160** (145 to 173) | 0 | +45 | 0.88 to 1.07 |
| Yaw °/s² | 0 | +8 | −8 (−14 at 50 to −5 at 250) | **−47 at 50, −31 at 100, −27 at 150, −18 at 200, −21 at 250** | 0.59 to 1.65: needs the speed table |
| Up m/s² | +2 (0.9 at 50 to 2.9 at 250) | 0 | **+5.5** (5.1 to 6.0) | 0 | 0.88 to 1.11 |

- One table by speed for the pedal cell and the stick-to-lift cell; the other main cells are one number.
- **The collective column carries the balance, not only the first effect.** Its pitch and yaw cells are set so that
  the solved movement gives the cancelling ratios from the reference flights: forward stick 0.09 / 0.10 / 0.16 /
  0.22 / 0.29 per 1.0 of collective at 50 / 100 / 150 / 200 / 250, right pedal 0.37 / 0.21 / 0.28 / 0.24 / 0.23
  (**measured**, `reference-flight-2026-12-03.md`). For a raise both apply. **For a lowering the pedal ratio applies
  and the stick ratio is zero**: the reference flights show the nose going up from level and not from a climb, so
  there is no known direction to lead with; the measured nose acceleration moves the stick one step later.
- The pedal-to-lift cell in the fits (+1.5 to +3.3) is an artefact (the pilot moves pedal with collective) and is zero.
- `W` is a gain per row, first cut 1.0 pitch, 0.7 roll, 0.5 lift. In forward flight the yaw row is not solved on yaw
  acceleration at all (below).

**Pedals.** In forward flight the pedal's first effect explains only 5 to 23 % of the change in yaw acceleration
(**measured**), and a full yaw row would move the pedals five to eight times more than the pilot does (**measured**,
section 6). So the pedal movement at speed is: the balance movement from the collective column, plus a slow
movement toward a centred ball, plus damping of yaw the bank does not explain. That is today's pedal content
written as movements. Near hover (Stage 7) the yaw row is solved like the others, on yaw rate toward the heading
reference, blended by the existing `λ` (25 to 80 km/h).

**1.8 Bounds, and what happens at a stop**

Each control has a lower and upper bound for the step: its travel stop; for the pedals the learnt reachable stop
(Y8, Y9, kept); for the collective the ceiling of section 3 and the routine floor (`routine_collective_min`); and a
per-step movement bound for all four (first cuts below; the output stage's 4.0 /s stays behind it).

1. Solve all four. 2. Clamp each to its bounds. 3. If one clamped, fix it at its bound and solve the remaining rows
again for the free controls, keeping rows in this order when not all can be met: pitch, roll, yaw, lift. At most
three passes of a 4 by 4 elimination. The order is rank 1 of "Sane values, always" (controllability before a
protective need before the routine profile).

**Control left, and the collective ceiling from it.** For pitch, roll and (near hover) yaw:

```
need_i = û_i - (nu_hat_i / G_ii)  -  unwanted_rate_i / (G_ii * T_stop)
left_i = distance from need_i to the stop on the correcting side         (1.0 = half the travel)
```

`need` is the control position that would hold the present unwanted acceleration at zero and stop the present
unwanted rate within `T_stop` (1.0 s, first cut). "Unwanted" is movement away from the target. This is the confirmed
reading of *"most in danger"*: how fast it is going wrong against how much control is left to stop it (*"yes you
read it correcly"*). With `left = min(left_pitch, left_roll, left_yaw)`:

- `left > 0.5`: the collective may rise.
- `0.3 < left ≤ 0.5`: the collective may not rise; pace drops.
- `left ≤ 0.3`: the ceiling comes down at `k_ease * (0.3 − left)`, at most 0.8 /s (**existing** lowering bound).

That is *"if/when rate of change exceeds what cyclic/pedals can compensate, collective must come down"*, as a ceiling
of the same kind as the rotor RPM ceiling. Replayed over the logs (section 6): never under 0.5 in s11, s12a, s12b,
s14a, s14b; once for 0.6 s in a break in s14c; in sortie 15 it holds the raise at 179.5 s and starts lowering at
179.7 s, 1.8 s before the cut that was flown.

**1.9 What is integrated, and the resting trim**

Nothing in the law is an integrator except the three references. The controls themselves are the memory:
`u_cmd = û + Δu`, with `û` read from the cockpit. At rest `ν* = ν̂`, so `Δu = 0` and the controls stay where they
are: that position is the trim for the present weight, speed, wind and temperature. A control on its stop reads as
on its stop, so nothing winds up behind it. The two things still learnt about the game stay in the output stage:
the pedal's reachable stops and the written-against-shown offset.

**1.10 The fast instability at 250 and above: what it needs, and whether this meets it**

What it is, from the sortie 15 trace (**measured**, this pass): the stick that would have held the nose still moved
from +0.05 to −0.9 as the angle of attack went from −4° to +21°, about 0.036 of stick per degree. That is a
divergence with a growth time of about 0.65 s at 240 km/h and 0.96 collective (**inferred**; the inventory's 2 s is
for hands-off at a lower collective).

What it needs: (1) the nose acceleration seen and answered within about 0.2 s; (2) the stick's effect known within
about 0.7 to 1.5 of the truth; (3) the angle of attack never allowed to build, because the authority is there early
and gone late; (4) a backstop that takes lift off when the stick is running out.

Whether the design meets it:

| Need | Status |
|---|---|
| (1) delay | Total about 0.15 to 0.2 s (**measured parts**). On a delayed, unstable toy axis the pitch row holds a growth time of 0.4 s with 0.10 s of transport delay, and wobbles or diverges at 0.15 s with the effect under-estimated by half (**toy, sanity only**). Meets it with a margin of about 1.5. Thin, not comfortable |
| (2) effect | Hand-flown: within ±7 % from 50 to 250, and 57 to 65 at 273 to 276 IAS (**measured**; see the correction in section 6). Law-flown sorties fit 46 to 57 against 65 (Euler rate, small inputs): a 12 to 30 % gap **not explained**. Stage 0's written steps settle it |
| (3) early authority | Forward and aft stick have the same first effect, 60 to 70 both ways, to 275 IAS (**measured**). The "half effect forward" in the reference note is the steady nose rate, not the control power. In sortie 15, 0.7 to 1.0 of forward travel was unused until the nose had passed −3° (**measured**) |
| (4) backstop | Control left, above. Silent in passed flights, 1.8 s earlier than the flown cut in sortie 15 (**measured replay**). By itself late: at 179.5 s the collective was already at 0.93. It is a backstop, not the prevention |

Plainly: the logs show the upset began as a lagging stick with authority to spare, and that is what this form
removes. They do not show that the new law holds a full raise at 245 km/h while sinking in a bank, because the
aircraft would not fly the same path.

**What the logs cannot show:** the closed loop (anything after the first 0.2 s); the delay and gain for small, fast
*written* movements (the pedal's own lag is 0.25 s, **existing** M0-B); the frame rate in mode 1 and what a slow
frame does to the delay; vibration in the body rates above what the hand-flown flights met; the matrix while
sinking nose-low at 250 with high collective (sortie 15 is the only sample, flown by today's law); anything above
276 IAS, below 50 km/h, or in banks over 45°.

### 2. What is not a rule any more

By the inventory's section 5 groups (114 rules; the break's own rules already left with the simple break).

| Group | Where it went |
|---|---|
| **Limits the law is given** (V24, V8, V43, V44, V45, P16, H17, V33, V16, V26, O1, Y8, Y9, Y11, Y13, 280) | Stay, as numbers in one limits table, each a bound on the generator, a ceiling on the collective, or a bound on a control. Y13's flags go: pedal margin becomes `left_yaw`. Y11 (hover pedal band) is re-examined in Stage 7 |
| **Lifecycle** (H4 to H7, O2 to O12, V17, V20, Y12) | Shared code, unchanged, except V17, V20, Y12, O11, which served rules that are gone |
| **Inputs to the required change** (V1, V2, V7, V9, V11, V12, V23, V5, V6, V10) | Section 3. V3 already gone |
| **The generator's parameters** (H1, H2, H3, H9, H10, H11, P2, P10, P11, P12, V31, H13, Y1, Y4) | The rows of `(v_max, a_max, j_max)` per goal and pace, and the low-speed schedule. P12, H13, Y1, Y4 are what "speed" and "heading" *mean* near hover and stay as the `λ` blend (Stage 7) |
| **Priority at a stop** (H15, H12, P3 to P8, V18, V19, V27, V48, V39, H16) | 1.4 (short of lift) and 1.8 (short of control). The four meanings of "out of power" become one: `n* > n_av`. P5 and P6 ("no height: speed up") are a slow-flight *strategy* and are listed under special cases |
| **Absorbed by the matrix** (Y6, P19, V47, P22, Y10, Y3) | The collective column and the stick-to-lift cell. V47 (the raise lag) is not needed: nothing has to wait so that another control can lead |
| **Should disappear** (class e, and V34, P14, Y5, Y7, V42, P20) | Below |

**The 25 class (e) patches, one by one**

| ID | Rule | New law | Why |
|---|---|---|---|
| H8 | Turn mode near hover | gone | the heading rate bound by speed is a row of the generator |
| H14 | Tilt floor 0.7 g | **kept, one line** | a divisor needs a floor; it is a sane-values bound, in 1.5 |
| H18 | Bank trim hold | gone | no bank trim exists |
| H19 | Roll stick anti-windup | gone | the control position is measured |
| P1 | Speed braking ceiling | gone | the square-root profile |
| P9 | Break shortfall scale | already gone | simple break |
| P13 | Nose trim hold | gone | no nose trim exists |
| P15 | Speed integral freezes | gone | no speed integral exists |
| P17 | Pitch stick anti-windup | gone | measured position |
| P18 | Trim error clamp | gone | no trim |
| P21 | Counter bounds | gone | the per-step movement bound covers every control |
| V13 | Floor dip 5 % | **kept, a number** | the tolerance of the floor line, part of the user's 10 % rule |
| V14 | Protection only raises | gone | `max(routine, needed)` |
| V15 | Terrain trigger | gone | no trigger: the needed climb is computed every step and is continuous. To be shown by replay (it had 52 edges once) |
| V21 | Vertical braking ceiling | gone | the square-root profile |
| V22 | Band hands back real acceleration | gone | the generator's own `a_ref` is what was asked |
| V25 | Sink wall | gone | sink beyond the reference is unwanted movement, corrected at full strength |
| V28 | Governor in a break | already gone | simple break |
| V29 | Governor, low side | **kept as the lead bound** | one property, all three goals, both directions |
| V30 | Height reference follows | **kept as the lead bound** | the same property |
| V35 | Feed-forward gate | gone | no separate feed-forward to gate |
| V36 | Its re-base | gone | |
| V40 | Hold lowering bound | already gone | simple break |
| V46 | Collective anti-windup | gone | measured position |
| Y2 | Ball by load | **kept, in the estimator** | below 0.5 g the ball reads nothing; that is a fact about the instrument |

Twenty gone (four already), five survive as four things: a divisor floor, a tolerance number, the lead bound, an
instrument validity weight. V34, P14, Y5, V42 and P20 go for the reasons in 1.3, 1.7 and 1.8. Y7 (slowing to pedal)
is covered by the ball movement and is to be *shown* in Stage 2, not assumed. **Each "gone" needs a test that
says so** (section 6).

**Still a special case, honestly**

| Special case | How it enters |
|---|---|
| Terrain: floor, ground ahead, radar altitude following | Three inputs (section 3). The hold-or-follow mode (V5, five ways out and one in) stays a small state machine inside the terrain helper; it changes a goal, never a control |
| Engine spool, rotor RPM, blade stall | Three of the four terms of the collective ceiling |
| Take | The references start at the measured value, rate and acceleration; the controls start where they are; a take in over 5° of bank keeps it (H5), an inherited rate is not cut (H4) |
| Park, unpark, hand-back, SAU | Shared code, unchanged |
| Stops | The pedal's learnt stops and the written-against-shown offset, in the output stage |
| What speed and heading mean near hover | The `λ` blend: IAS or ground speed, bank or pedal for heading, drift hold |
| "No height: speed up" (P5, P6) | A change of the speed goal when `left_yaw` is out and there is no height. Stage 7, re-explored then |
| Turn mode and "level off" (H7) | A goal with a rate and no end value |
| Vortex ring | A table of sink bound by speed |
| The 280 cap | A bound on the speed goal wherever it comes from, a take at 290 included |
| Bad values | The existing hold and hand-back |

### 3. Protections as input

| Protection | What it hands the law | Why it does not kick |
|---|---|---|
| Floor (V1, V2, V12) | `a_need = w² / (2 * height left above the floor line)` when sinking, bounded by `protective_accel_cap_mps2` (5, **existing**) | Computed every step from the same formula, so it grows from zero as the floor nears; it enters as `max(a_u*, a_need)`, a meeting of two continuous values |
| Ground ahead (V11) | the climb rate that clears each point ahead, as an upward acceleration toward it, same bounds; relief under 10 % ignored (**existing**) | Same, and the look-ahead sees a hill seconds early, so the demand ramps |
| Radar altitude following (V5, V9, V23) | the height goal (frozen ground height inside 10 %, following outside) and its rise rate `goal_rate` | It only changes the goal the height S-curve is already following |
| Vortex ring (V24, V8) | sink bound by IAS: 2 m/s near 0, 4 at 50, 8 at 80 (**existing**) | A bound on `v_max`, approached at the generator's acceleration and jerk |
| Rotor RPM (V43) | collective ceiling moves down at 0.3 /s under 88 % (**existing**) | A ceiling moves; lift available shrinks; 1.4 shares it out smoothly |
| Engines spooling (V45) | collective ceiling may rise at most 0.2 /s at 74 % to free at 93 % (**existing**) | Same |
| Blade stall (V44) | no rise of the ceiling within 20 km/h of the limit speed (**existing**) | Same |
| Nose and bank limits (P16, H17) | bounds on `theta*`, `phi*`; rate bounds of U64 | The targets stop moving before the limit; `K_att` approaches it without overshoot by construction |
| 280 | bound on the speed goal | A goal changes; the S-curve does the rest |
| Control left | collective ceiling (1.8) | A ceiling |

Every protective demand passes through the same solve, with the balancing stick and pedal, under the same control
bounds. It is exempt from pace and from nothing else.

**Sortie 15 in the new form.** With the simple break the entry-minus-100 m line and the lowered collective no longer
exist, so the same event would be: a 40° break at 245 km/h, lift short. Step by step: `n*` at 40° of bank and level
is 1.31 g; at 245 km/h that is within the collective. If it were not, the bank eases first (slack 1), the speed lends
up to 10 %. Suppose a needed climb of 5.3 m/s² arrives as it did at 178.0 s: `n* = (9.81 + 5.3) / cos 40° / 9.81 =
2.0 g`. Not available (about 1.5 to 1.6 at that collective and ceiling), so the bank eases toward level, where 1.54 g
is needed. The collective rises at the engine ceiling's rate, at most 0.8 /s. With each 0.027 of collective per step
go 0.008 forward stick and 0.006 right pedal. The measured nose acceleration (it was +10 °/s² at 178.5 s) is answered
in the next step with 0.15 more forward stick: need was +0.05 to −0.04 at that time against the +0.2 flown. The nose
stays near its target, the angle of attack does not build, and control left stays above 0.8. Had it fallen under 0.5
the raise would hold; under 0.3 it would come down. The one-way window, the engine schedule deciding the size of a
raise by accident, and the bank returning after protection are all absent: nothing holds the collective, and the
bank returns only as lift becomes available.

### 4. Stop handling and priority, on paper

In order of action within each case. "With it" means in the same solved step.

| Case | Collective | Stick | Roll stick | Pedals | What gives |
|---|---|---|---|---|---|
| **Raise at 250 for a needed climb** | 1. up at the ceiling's rate (engines, at most 0.8 /s) | 1. forward 0.29 per 1.0, with it. 2. more or less each step from the measured nose acceleration | holds bank; cancels the roll the stick brings (−20 per 1.0) | 1. right 0.23 per 1.0, with it. 2. ball | nothing, unless lift is short: then bank, then up to 10 % of speed |
| **Hill ahead at 250, forward stick already near its stop** | 1. may not rise while control left is under 0.5. 2. comes down under 0.3 | 1. holds the nose with what is left | bank eases to level (lift short and ground: slack 1) | follows the collective | the climb itself waits: controllable comes before ground. Speed lends: the nose target comes up within the nose limit, which also takes load off the forward stick. The hill is met as early as the look-ahead allows, so this state should not arise from the law's own doing |
| **Turn, climb and acceleration at the rotor RPM limit** | at the ceiling; the ceiling moves down 0.3 /s if RPM falls under 88 % | nose target from `a_f*` after sharing | bank from `a_r*` after sharing | balance and ball | all three changes slow together (slack 1 each); a held value among them lends up to 10 %; they resume as the ceiling rises. *"All at once. Full collective as near as rotor RPM limit allows"* |
| **Lowering from a climb** | 1. down, at most 0.8 /s from 150 km/h | no lead; follows the measured nose (from a climb: little) | holds | 1. left 0.23 per 1.0, with it | nothing |
| **Lowering from level at 250** | same | no lead; the nose starts up (measured +8 °/s peak hands-off), so forward stick from the first step it is seen | holds | same | nothing. One step late by design; shown in Stage 2 |
| **Left yaw at hover** (Stage 7) | 1. may not rise under 0.5 of right pedal left. 2. comes down under 0.3 | holds, stable | holds, stable | 1. right, toward the learnt stop | the climb. With no height to give: the speed goal is raised (P5, P6, kept as a strategy) |
| **Vortex ring approach** (slow, sinking) | holds the sink at the bound (2 to 4 m/s) | accelerates if the speed goal says so | holds | balance | the descent rate: the bound is on the reference, so he never asks for the sink that leads there. Recovery is out of scope |

### 5. How it lives beside today's law

- **A second law in its own file**, `aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua`, exposing the same three
  functions as today's (`init_at_take`, `update`, `outputs`) over its own state table. Its own 200-local budget; each
  of its functions planned under 120 locals and 40 upvalues, so `[[BL-B151]]` is not made worse. `flight_control.lua`'s
  main chunk grows by at most 3 locals (175 → 178, under the 190 trigger): the module reference, the armed flag, the
  kind chosen at the take.
- **Selected before the flight by a flag file**, `Scripts\aircraft_layer_one_law.flag` in Saved Games, read once at
  load, the existing mechanism of the flight trace flag. It is persistent (not spent on reading): present means the
  new law for every take of that session. Chosen over a profile field because the user's deploy script copies
  `Petrobrain/` whole, so a profile edit would be overwritten or, worse, shipped; the flag file is outside what is
  deployed. **No flag, no new law**: the default path does not call into the new file at all.
- **Chosen at the take, never swapped in the air.** The kind is fixed for the whole take. Until Stage 7 a take below
  100 km/h IAS uses today's law even with the flag (U66). The status line and the trace carry `law=rules|one`.
- **Shared, by reference, not copied:** the estimator (extended, below), `read_measured`, goals (`law_apply_goal`,
  `law_break_goal`, the desired stamps), `fc_limits`, the terrain relay and its helpers (`law_terrain_w_floor`,
  `law_terrain_rise_rate`, `law_terrain_follow`), take, release, park and SAU handling, and the output stage
  (`command_for`, the two learners, `write_outputs`). Helpers reach the new file through one table the way modules
  already reach each other under AC-B12; the goal fields keep their names so `law_apply_goal` works on either state.
- **The estimator gains signals; it loses none.** Angular acceleration, lift-row acceleration and the filtered
  control positions are added and are ignored by today's law. Proven by the existing bit-for-bit digest of today's
  law with the flag absent.
- **What `main` flies:** today's law, until Stage 8. Each stage merges at DoD as usual, flag-gated, so an unflown
  stage cannot be flown by accident.
- **Behaviour as actions and params.** Actions: `advance_reference`, `wanted_acceleration`, `share_lift`,
  `direction`, `wanted_turning`, `solve`. Each does one thing with explicit parameters. State params are named
  read-only queries: `control_left`, `lift_available`, `collective_ceiling` (with its reason, for the trace),
  `following`. The "when" is two tables kept together: slack (1.4) and the pace rows.
- **Constants.** `aircraft-layer` has no tuning loader (root `CLAUDE.md`); the new constants go in
  `flight_profile.lua` under a `one_law` block, each with a source comment and a stated range, and would want the
  X-T26 mechanism.

**New constants**

| Constant | First value | Source | Range |
|---|---|---|---|
| `G` main cells: 65, 160, 5.5; pedal table −47 / −31 / −27 / −18 / −21 | | measured, hand-flown | ±30 % |
| Collective balance: stick 0.09 to 0.29, pedal 0.37 to 0.23 by speed | | measured, reference flights | 0 to 0.5 |
| `filter_n` | 3 steps | measured noise | 2 to 6 |
| lag alignment pitch / lift / roll, yaw | 2 / 1 / 0 steps | measured lag scan; Stage 0 confirms | 0 to 4 |
| `W` pitch / roll / lift | 1.0 / 0.7 / 0.5 | first cut; toy window 0.7 to 1.5 | 0.3 to 1.5 |
| `K_att`, `K_rate` | 1.0, 4.0 /s | first cut | 0.5 to 2, 2 to 6 |
| `k_v`, `k_w`, `k_h`, `k_psi` | 0.3, 0.3, 0.05, 0.3 | existing `k_speed_error`, `k_vs_error`, `k_alt_error`, `k_heading_track` | as today |
| `nose_rate_max`, `roll_rate_max` | 10, 20 °/s | first cut, U64 | 5 to 20, 10 to 40 |
| pace rows: normal and break | existing caps; break `a_max`, `j_max` × 3.3 | existing `break_omega_heading` ÷ `omega_heading` | |
| `pace_min`, `pace_recover_per_s` | 0.3, 0.5 | first cut | 0.1 to 1, 0.1 to 2 |
| lead bounds speed / height rate / heading | 3 m/s, 2 m/s, 5° | height: existing `w_ref_lead_max_mps`; others first cut | |
| `deviation_frac` | 0.10 | user, 2026-11-30 and 12-04 | fixed by the user |
| `left_hold`, `left_ease`, `T_stop`, `k_ease` | 0.5, 0.3, 1.0 s, 2.0 /s | replayed over eight sorties | 0.3 to 0.7, 0.1 to 0.5, 0.5 to 2 |
| per-step movement: sticks, pedals / collective | 2.0 /s / 0.8 /s | pilot's largest raise 0.66 /s (measured); existing 0.8 | up to the output stage's 4.0 |
| `min_take_ias_kmh` (until Stage 7) | 100 | user, A4 | |

### 6. Proof without flying, and what the log check showed

Scripts in the session scratchpad (`b154arch/`), world-model's numpy; logs read-only in the root checkout.

**Run in this pass**

| Check | Result |
|---|---|
| Effect matrix, fitted on four speeds, tested on the fifth (50 to 250, hand-flown) | Pitch 0.93 to 1.05 of the predicted effect, roll 0.88 to 1.07, lift 0.88 to 1.11. **Yaw 0.59 to 1.65: fails without the speed table** |
| The same at "300" | **Corrects the inventory.** Those flights have a median IAS of 273 to 276 km/h. Three of four files fit as well as 250 (R² 0.65 to 0.73, stick effect 57 to 65). The pooled R² of 0.00 came from one file's handful of samples at over 1000 °/s². The one-step form holds to about 275 IAS |
| Solved movement against the pilot's, held-out matrix | Stick: correlation 0.82 to 0.93, pilot moves 0.71 to 0.81 of the solved amount. Roll stick 0.67 to 0.73, 0.45 to 0.57. **Collective 0.56 to 0.62, 0.32 to 0.40. Pedal 0.30 to 0.58, 0.12 to 0.19.** So a full-strength solve suits pitch, is about twice the pilot in roll, three times in collective and five to eight times in pedal: hence `W` and the pedal treatment in 1.7 |
| Fore and aft stick, first effect | Equal, 60 to 70 both ways at every speed to 275 IAS |
| The airframe's own change over one window, in control units | Stick 0.02 to 0.03, roll 0.04, collective 0.04 to 0.07, pedal 0.03 to 0.09: what a one-step-late correction is always behind by |
| Noise with vibration (no "quiet" filter) | 0.0008 to 0.0026 of stick: not a limit |
| One-step fit on law-flown sorties (s11, s12c, s14b, s15a) | R² 0.76 to 0.85; stick effect **46 to 57 against 65**. With the reference matrix R² 0.68 to 0.73. The gap is unexplained (Euler against body rate, small inputs, or the collective moving with the stick) |
| Danger as "angle needed to stop against angle left to the nose limit" | **Rejected.** It exceeds 1 in 0.5 to 0.9 % of every passed sortie, whenever the nose target sits near ±12 to 15° |
| Control left (1.8), pitch and roll, eight sorties, 1541 s of mode 1 | Under 0.5: 0.00 % in s11, s12a, s12b, s14a, s14b; 0.48 % in s14c (one 0.6 s episode in a break, hold only); s12c only in its loss of control; s15a both upsets. Under 0.3: only s12c's loss of control and s15a's upsets |
| Sortie 15 timeline | Stick needed to hold the nose: +0.08 to −0.04 at 178.3 to 179.0 s while +0.23 to +0.12 was flown; −0.34 at 179.2; −0.5 at 179.4; beyond the stop from 180.35. Control left under 0.5 at 179.5, under 0.3 at 179.7 |
| Toy axis, pitch row, sanity only | Holds a 0.4 s growth time at 0.10 s transport delay with the effect right. Clean for an assumed effect between 0.7 and 1.5 of the truth; under 0.6 with the instability a slow wobble (4° at growth time 0.4 s); at 1.8 a fast buzz. At 0.15 s delay and half effect: diverges. Today's position form on the same toy diverges at any instability |

**Where it fails or is not shown:** yaw at speed as a solved row (replaced by the ball movement); the size of
collective and pedal movements at full strength; the 12 to 30 % effect gap on law-flown data; the closed loop.

**For the build (Stage 0 and on)**

1. **One-step replay tool** (`aircraft-layer/tools/`, a new directory; reads a trace path given on the command line; not part of the
   test suite because the logs are not in the repository): runs the new law's `update` on each logged step of every
   reference flight and sortie and reports, per control, the movement it would ask beside what the pilot or today's
   law did, and the acceleration change that followed. One flight held out of every fit.
2. **Whole-sortie replay**: the same tool stepping through a sortie, plotting what the new law would ask beside what
   was asked, with control left, pace, slack and the collective ceiling's reason. One step ahead only; it is not a
   simulation.
3. **Unit tests** (real Lua, as today): the generator (S in value and rate, braking profile, lead bound, a new goal
   mid-change without a step, pace); sharing (each slack row); direction; the solve (identity on the matrix, each
   bound, each stop order, three passes at most); control left; every protection as a continuous input (no edge in
   `a_need` across a recorded terrain profile); non-finite in every signal gives zero movement and the hold.
4. **Off-values**: flag absent gives today's law bit for bit (the existing digest); each `W` at 0 freezes that
   control; `left_hold` and `left_ease` at 0 switch the ceiling off.
5. **"Gone" tests**: for each rule section 2 calls gone, the scenario that brought the rule, run on the new law
   without it (windup at a stop, the reference running away at full collective, sink beyond the band, the tilt at
   low g, the ball at low g).
6. **Toy plant**: sanity only, the user's rule. It gets the coupled raise and an unstable nose term so the tests
   above have something to hold; no tuning on it.

### 7. Stages and cards

Performance and security passes once per batch of stages built together, before DoD (root `CLAUDE.md`). Every card
names `main` and the flag file. Cards 1 to 3 are flown above 300 m over flat ground.

| Stage | Build | Card, and go or no-go |
|---|---|---|
| **0 Measure** | Estimator signals and trace fields (frame time, written command beside cockpit position, body rates, `law=`), the selection seam with no new law behind it, the replay tool, a written-step aid for all four controls (the existing collective-step aid's pattern, one-shot flag) | One flight. (a) Hand-flown: collective steps of 0.3 at 250 and at 270 to 280, level and sinking, stick held and stick countering (the flight the diagnosis asked for). (b) Written steps of ±0.05 on each control at 150 and 250. **Go** if: written-step effect within 0.7 to 1.5 of the matrix; total delay under 0.2 s; frame rate known. **No-go** returns to path C |
| **1 Hold and take** | The whole law (all of section 1), floor as input, flag-gated | Take level at 150, 200, 250; hold 60 s each; take in a 20° bank; hand back; seat change. **Go**: held within 10 %, any wobble dies out, controls nearly still, nothing jumps at take or hand-back |
| **2 Single changes** | Tuning from card 1 only | Height ±100 m, speed 150 ↔ 250, heading 30° and 90°, one at a time, at 150 to 250. A lowering from level at 250. **Go**: S-shaped, no nose kick, ball near centre, 100 km/h in about 20 s, 8 m/s |
| **3 Together** | Sharing and pace exercised | Vignette B (three commands 2 s apart); a reversal mid-climb; held 250 with "altitude 500" (speed may sag 25 km/h and returns); turn, climb and acceleration at full collective |
| **4 Ground** | Ground ahead and radar altitude following as inputs | Today's terrain rows: floor, look-ahead, the 10 % rule, early climb, "altitude 50", late ridge; then vignette A |
| **5 Breaks** | The break pace and 40° | Breaks at 150, 200, 250, left and right, in a row; a low break at 250 |
| **6 250 to 280** | The 280 bound everywhere | Hold 270; a take at 290; a raise at 270 |
| **7 Slow flight and hover** | The `λ` content, yaw row, pedal authority, vortex ring; `min_take_ias_kmh` removed | Needs its own reference flight below 50 km/h first. Today's hover rows. Then `[[BL-B144]]` on top |
| **8 Removal** | Default flips, today's law and its tests deleted, the flag retired, the rule count redone | OL21 table re-flown row by row |

**Measured first, and what blocks on it**

| Measurement | Blocks |
|---|---|
| The 250 and 270 to 280 collective-step flight (hand-flown, sinking included) | Stage 1's go; the collective column above 250; the answer to "does a prompt stick hold a raise" |
| Written steps on four controls at 150 and 250 | `W`, the lag alignment, the pedal's delay; Stage 1 |
| Frame rate and vibration in mode 1 | whether the angular rows must run every frame (the form allows it) |
| Slow-flight effect (reference flight below 50 km/h) | Stage 7 only |
| Rotor RPM calibration ("unconfirmed" in the code) | the RPM ceiling's number; Stage 3 |

### Affected Modules / Files

- `aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua` — new: the law.
- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — the flag read, the kind chosen at take, dispatch of the
  three functions, estimator additions, trace and status fields, the helper table. Today's law untouched until Stage 8.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — the `one_law` block.
- `aircraft-layer/dcs-export/Export.lua` — load the new module.
- `aircraft-layer/tests/` — new test files for the new law; the syntax, local-order and digest tests extended.
- `aircraft-layer/tools/` — new directory: the replay tool (a development tool, outside the test suite).
- `aircraft-layer/CLAUDE.md`, `body-layer/ROADMAP/BL-B154.md` — currency, per stage.
- `body-layer/src/belief/flight_authority.py` — only if U66 is accepted: a speed command under 100 km/h is refused
  with the existing "Unable" family of lines while the status line reports `law=one`. Removed again in Stage 7.

### Implementation Plan

1. Stage 0: seam, signals, trace, tools; digest proves no change. Measurement card.
2. Stage 1: the whole law behind the flag; unit, off-value and "gone" tests; replay over all logs; card 1.
3. Stages 2 to 6: one card each; changes between cards are values and the inputs named in the stage table.
4. Stage 7: slow flight, after its own explore and reference flight.
5. Stage 8: removal.

### Co-moving Fields

Built from the construction sites of the law state (`grep -n 'fc_law = '`: take 5791, goal apply 5280 and 5835,
update 5928, and the clears at 5481, 5662, 6066, 6093, 6396) and of `fc_mode`.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `fc_law_kind` (new) | internal, at take | take | set once from the flag and the take speed; never changes while `fc_law ~= nil` |
| `fc_law` (state shape differs by kind) | internal | take | built by the `init_at_take` of `fc_law_kind`, never the other |
| `fc_law`, `fc_law_kind`, `fc_law_last_update_t` | internal | every clear (release, reset, stop, re-arm: five sites) | all three cleared together; a state of one kind is never passed to the other kind's `update` or `outputs` |
| goal fields (`hdg_mode`, heading, `alt_goal_m`, `alt_goal_ref`, `speed_goal_mps`, `rate_override_deg_s`) | external (commands, via `law_apply_goal`) | any command | names and meaning identical in both kinds; the new law's references `(x_ref, v_ref, a_ref)` are **not** rebuilt, only `x_goal` moves |
| `rate_override_deg_s` (break marker) | external; cleared internally in band | break begins, break ends | the pace row and the bank limit both follow it in the same step; no third field records "in a break" |
| `alt_goal_ref` (agl or baro) | external | a height command changes the frame | the height reference is re-expressed in the new frame at the same height, rate and acceleration |
| terrain hold-or-follow mode | internal (terrain helper) | hold ↔ follow | only the height goal and `goal_rate` change; no control bound, pace or slack reads the mode |
| references at take | internal | take, unpark take with a seed | start at measured value, rate, acceleration; a seeded goal sets `x_goal` only |
| pedal stops, write offset | internal (output stage) | every step | shared by both kinds; the new law reads them, never writes them |

### Risks & Unknowns

- **The closed loop is unproven until flown.** Everything measured here is one step ahead.
- **Delay margin is about 1.5, not 3.** A slow frame, or the pedal's 0.25 s lag, eats it. If Stage 0 shows more
  than 0.2 s, the angular rows move to every frame, or the plan stops.
- **The effect gap on law-flown data (46 to 57 against 65).** If the truth for small written movements is 50, the
  first values are 30 % strong; inside the toy's clean window, at its edge.
- **A lowering at speed is one step late by design.** The nose will move before the stick does. Whether that is
  small enough is for Stage 2.
- **Pedals are the weakest part.** At speed the form adds little over today's; the right yaw at level-off may not improve.
- **Sharing by slack is new and untested against the pilot's expectation.** It is the part most likely to need a
  second conversation after Stage 3.
- **Hover is deferred, not solved.** Twelve of today's rules hang on the 25 to 80 km/h blend, and nothing is measured below 50.
- **Two laws for several weeks.** Today's law still gets fixes; each must be asked "does the new one need this as a
  rule, or is it already covered". Scope creep if not asked.
- **The flag is persistent.** A forgotten flag flies the new law on an ordinary sortie. Mitigation: `law=one` on the
  status line and in the trace; the card says to delete it.
- **`[[BL-B152]]` and `[[AC-B24]]`**: the new law bounds every solved movement per step and rejects non-finite
  values at the estimator, which covers its own paths; the take-time reads those entries name are shared code and stay open.
- **What would stop it:** Stage 0 no-go (effect or delay outside the window); Stage 2 showing a wobble that keeps
  its size at 250 with no value in range that removes it; or the user finding ordinary flight worse than today's
  after Stage 3 with no path to better.

### Second-order effect

`[[BL-B144]]` (hover commands) and rates as goals become goal rows of the generator, not new rules, but only after
Stage 7; until then they stay on today's law. `[[BL-B151]]` is relieved when Stage 8 deletes about 1200 lines. A
second helicopter becomes a matrix, a limits table and a pace table. The open amendments in
`plans/flight-lift-vector/plan.md` that assume today's form are to be scanned when this merges (process step 10).

### Decisions Requiring User Input

U63 to U67, in Part 1.
