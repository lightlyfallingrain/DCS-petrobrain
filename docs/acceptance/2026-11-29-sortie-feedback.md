# Sortie feedback — 2026-11-29 (BL-16 combined card)

Branch flown: `feature/bl16-lift-vector-law` @ `7c55310d` (combined card
https://claude.ai/artifact/Gr5e3whH5tefWkWiyvqaQ6, sources
`docs/acceptance/2026-11-28-bl16-lv2-rework-card.md` and `...-lowspeed-yaw-card.md`).

Logs (gitignored, kept locally): `docs/acceptance/logs-2026-11-29/s1-aircraft_layer_debug.log`,
`s1-aircraft_layer_flight_trace.log`.

## Sortie 1 — user's words, verbatim

> SAU on/off works now - PASS
>
> Break turn
> first turn - left - ok
> second turn - right - not ok
>
> * oscillation in turn
> * twice "unable to maintain hover" even though speed was ~180

## Reading (main loop, before exploring)

- **SAU at take/hand-back (card block A): PASS.** Closes the M4 SAU-at-take bug as flown; the
  60 s retry stays as the mechanism in force.
- **Break left: ok.** **Break right: not ok**: oscillation in the turn.
- **"Unable to maintain hover" spoken twice at ~180 km/h.** The callout belongs to the
  low-speed pedal-binding path (`decide_pedal_binding_speech`, `fc_pedal_binding`). It should
  not fire at cruise speed, so either the binding flag was set at 180 km/h (right pedal at the
  live ceiling during the right break) or the speech gate does not check speed. Log analysis
  below.

## Log analysis (main loop, 2026-11-29)

Sim time ↔ wall clock: take at t=42.965 = 20:30:19, so t=0 ≈ 20:29:36.

**Trace label defect (testing aid):** in `format_trace_line` (`flight_control.lua`), seven labels
do not match their values. The format string lists `terrain_return terrain_w_floor` before the
pedal block, but the args pass the pedal fields first. Real mapping of the printed label →
value: `terrain_return`→ceiling+, `terrain_w_floor`→ceiling−, `p_ceil+`→pedal_total,
`p_ceil-`→pedal_binding, `pedal_total`→a_ref_pedal, `pedal_binding`→terrain_return,
`a_ref_pedal`→terrain_w_floor. The analysis below uses the corrected mapping.

Timeline of the second take (t=70.1), goals at t=84.7 ("speed", v_ref → 50 m/s), 107.8
(break left), 139.9 (break right). Trace ends at t=175.8 (20:32:31).

| | left break (t=107.8) | right break (t=139.9) |
|---|---|---|
| bank | to −37…−40° (design 30°), rolled out ~t=123 with +11° overshoot | 29–36°, steady until t=151.4 |
| collective | rose (u_c up to +0.77) | dropped to −0.11, held |
| sink | ~0 | −6 m/s from t=144, ~60 m lost by t=151 (by design) |
| terrain demand `w_floor` | ≤ 2 m/s | **ramps 19 → 72 m/s** (linear, ~6.5 m/s per s) |

**The upset, t=151.4 (20:32:07):** `terrain_binding` wins for the first time against the break's
own vertical demand. Since "needed means needed" (U27), the terrain branch is uncapped:
`a_ref_final = (w_floor − w_ref)/dt` gave `a_u_d` = **1458 m/s²** and `w_ref` = 59 m/s in one
frame. Collective +1.00 that frame. Next frame the power governor (`collective_was_capped`)
clamps `w_ref` back to `measured.w + lead` = −4.2 m/s, `a_u_d` collapses, and collective goes
to **−1.00 (full down)** with the aircraft already sinking 6 m/s. It stays near full down
(−1.00 → −0.4) for ~2 s, sink grows to −10 m/s, and `floor_binding` fires at t=152.3. The lift-vector
bank target also stepped for one frame (phi_d 30 → −1.5 → 19 → 30).

**Yaw:** the collective step (torque change) drove the nose right at up to +19°/s. The pedal
followed into the stop: `pedal_binding` true t=153.8 at **188 km/h** (52 m/s). That is the
first "unable to maintain hover". Then a left yaw swing to −27°/s and a bank swing
+30 → −15 → +23°. This is the "oscillation in turn".

**Second event, t=169.6 (20:32:25):** same signature. Terrain demand 40–64 m/s binds again,
collective +0.61 → −1.00 in one frame, a left roll to −34° with left pedal at the ceiling
(−0.68), then collective full up with `floor_binding` true at 56 m h_ref. Second "unable to
maintain hover" around here (pedal_binding true until t=169.5). Trace ends at t=175.8.

**Suspect, unverified:** a terrain-climb demand of 40–72 m/s at 80–200 m AGL, ramping linearly,
looks implausible unless a cliff lay ahead. Possible look-ahead/goal-height defect
(`law_terrain_w_floor`, `goal_asl` uses the unchanged `alt_goal_agl` while the break spends
height). Not yet checked against terrain.

## Sortie 2 — user's words, verbatim

Logs: `logs-2026-11-29/s2-aircraft_layer_debug.log`, `s2-aircraft_layer_flight_trace.log`. Same
branch, no code change since sortie 1.

> Normal climb has broken since last test flights

### Reading (main loop)

Take at t=18.4 (20:45:47); one goal at t=33.4, a climb. Trace ends t=54.5.

- **Same SAU defect:** the take at 20:45:47 sent only `device=19 cmd=3010 value=0`, no SAU
  channel off. (The take at 20:45:28 sent all four, then released one second later.)
- **The moment the climb goal arrives (t=33.4 → 34.3), `dbg_terrain_w_floor` jumps from −3.3
  to 88.8 m/s** at ~210 m, level, terrain unchanged. So the "terrain floor" follows the altitude
  goal, not the ground. That is the same quantity that ramped in sortie 1's right break as the
  break spent height below the unchanged goal.
- t=34–43: the climb itself looks normal (w_ref 0.8 → 9.8, v_u to +7.9 m/s, collective +0.04 →
  +0.77).
- **t=44.4: `terrain_return` goes true** (falling edge of `terrain_binding`, so the climb had
  been flown by the terrain branch). In one second collective goes **+0.77 → −0.78**, w_ref
  follows, pedal pins at +1.00, yaw rate +14 → +27°/s, then bank −56°, −101°, pitch −15° (pitch
  limit), floor_binding at t=53.5. Out of control, the same signature as sortie 1.

**Likely shared cause of sortie 1's upset and this one (to verify):** `law_terrain_w_floor` takes
`goal_asl`, so a climb toward the goal reads as a terrain-floor demand. Since "needed means
needed" (2026-11-28, `bd9a29b3`) the terrain branch is uncapped once binding, and its release
(or the governor) flips collective. "Broken since last test flights" fits: that commit landed
between the previous flights and these.

### User's direction on "needed" (2026-11-29, verbatim)

After the main loop reported that the climb upset followed the "needed means needed" change:

> "needed means needed" still holds, but I believe there's a significant error on what is actually
> needed.
>
> In the last flight, no terrain avoidance was needed. When terrain avoidance is needed, a more
> pressing need is not to exceed aircraft limits or controllability. Sane values, always.

So U27 stands; what is wrong is the **computation of the need**:

- **No real need, no demand.** Flat terrain must produce no terrain demand.
- **Real need, ranked below aircraft limits and controllability.** A real terrain need still
  ranks below staying within the aircraft's limits and staying controllable.
- **Sane values, always.** A demand of 1458 m/s² or 89 m/s of climb is never a sane value,
  whatever produced it.

## User's answers (2026-11-29, verbatim)

Questions: (1) rising ground ahead in the right turn? (2) how did the flight end? (3) what should
Petrovich say when the pedal hits the stop at cruise? (4) did the SAU panel get checked after the
second take?

> 1 - flat terrain
> 2 - exit before impending crash
> 3 - nothing
> 4 - at every take SAU off needs to be sent for every SAU channel

So: the 40–72 m/s terrain demand is a **defect** (flat terrain). The flight was exited to avoid
a crash. **No callout** for the pedal stop at cruise speed. **Every take sends SAU off for every
channel**, regardless of what the readback says.

Then, after reading that the left break peaked at 40° rather than the designed 30°:

> BTW 40 degree bank in break turn is better than 30

So the break bank target moves 30° → **40°** (`break_max_bank_deg`, plan decision "30° for
now", 2026-11-28 re-explore, superseded by this).

After the fix batch set the callout silent above 80 km/h (`PEDAL_BINDING_SPEECH_MAX_KMH`):

> "Unable to maintain hover", Silent above 80 km/h -> make it silent above 25 km/h

So the callout's gate is **25 km/h**, the hover boundary from the mode-1 hover spec.

SAU at hand-back: asked whether the hand-back's SAU-**on** presses should also skip the readback
check (`blind_write`), like the take's off presses, so a timeout cannot leave a channel off when
the pilot gets the controls back. Recommended yes. **User, verbatim:** *"yes"*

**SAU, second take (t=70.1):** only `device 19 cmd 3010 value 0` (stops off) was sent, no SAU
H/K/T off, although the release at t=61 had sent H/K/T on. Either the readback saw them
already off, or the take skipped them. The user's PASS may refer to the first take.

## Sortie 3 — re-fly card after the fix batch (user's words, verbatim)

Branch flown: `feature/bl16-lift-vector-law` @ `bd4e00e9` (flight code final). Card:
https://claude.ai/artifact/Gr5e3whH5tefWkWiyvqaQ6 (v2, source `2026-11-29-bl16-refly-card.md`).
Logs: `logs-2026-11-29/s3-aircraft_layer_debug.log`, `s3-aircraft_layer_flight_trace.log` (two
flights in the one trace).

> Test flying the fixes:
>
> * D1 - PASS
> * D2 - PASS. Right break is wobbly, but fix that later.
> * A1 - FAIL.  The first write works on SAU channels, subsequent ones do not work or are not
>   attempted
> * B1, B2 - PASS
> * C1 - FAIL. does not hold altitude, gets into slow descend near 50 km/h and ever more descent at
>   slower speeds. Will crash. See flight 2.
> * C2 - unable to test, unable to maintain hover due to C1
>
> * slow speed (<60km/h)descend - FAIL, descended way past vertical speed limit and entered vortex
>   ring state. End of first flight in log

### Reading (main loop, before analysis)

- **Passed:** D1 (the climb), D2 (the right break, though "wobbly" and deferred: "fix that
  later"), B1, B2.
- **A1:** only the first SAU write lands. Later takes or hand-backs either send nothing or send
  presses that do nothing.
- **C1:** altitude is not held below ~50 km/h, and the descent grows as speed drops. C2 could not
  be tested because of it.
- **Below 60 km/h the descent goes far past the vertical-speed limit (VRS guard ≤ 4 m/s) and
  into vortex ring state.**

## Sortie 3 — log analysis (main loop)

Two flights in one trace (sim clock resets at trace line 14180). The trace labels are correct from
`bd4e00e9` on.

**A1: the SAU buttons are momentary, and Petrovich only presses, never releases.**
- The SAU channel on/off buttons are `default_square_button`, which wraps `default_button`: class
  BTN, momentary 0/1, `use_release_message` (`aircraft-layer/research/2026-10-23-mi24p-clickable-value-ranges.md`;
  raw entry `SAU-H-OFF-PTR`, `momentary = true`).
- The effector engine writes only `performClickableAction(cmd, 1.0)`. The button is left held
  down: the first write is a press, and every later 1.0 has no new edge, so it does nothing.
- The debug log shows the four off presses re-sent **every second** for ~8 s after each take,
  because `blind_write` plus the 60 s retry loop re-fires them.
- This is also the real cause of sortie 1/2's "second take sends nothing". The held-down arg read
  1.0, which the self-check took as "already pressed" and skipped. It was not a readback timeout,
  as the debug pass concluded.
- Precedent for a press-and-release: the "launch" voice command presses Fire Shturm (6/3036) for
  0.5 s (`aa00d7f8`).

**C1 and the slow-speed descent: one cause, the pedal-margin grading built today.**
`flight_control.lua` ~L1654:

    if pedal_low_speed_regime and a_ref_final > 0.0 then
        a_ref_final = a_ref_final * pedal_margin_frac
    end

with `pedal_margin_frac = (ceiling − |physical pedal|) / ceiling` and `pedal_low_speed_regime` =
IAS < 60 km/h.
- **It scales every upward vertical demand,** not only a climb: holding altitude, arresting a sink,
  and floor protection too.
- **It is linear from zero pedal.** At 30 km/h the aircraft uses ~0.62 physical right pedal against
  a 0.678 cap, which gives margin 0.09, so any upward demand is cut to 9 %. The user's own hover log
  sat at ~0.56, giving margin ~0.17.
- **Also,** `h_ref` follows the measured height whenever `pedal_capped_low_speed`, so the reference
  descends with the aircraft and never asks for the height back.

What that produced:
- **Flight 2, C1:** at 30 km/h (t≈164–213) the sink held at −1.2 to −2.3 m/s with collective
  stuck at 0.31–0.45. h_ref went 99 → 23 m, and `floor_binding` was true from t=192.8 but cut the
  same way. The aircraft sank through the 50 m floor to ~12 m before the user commanded speed
  (t=216). The no-height-to-spare speed-up never fired, because `pedal_near_ceiling` (within 0.05
  of the cap) was not met. The same pattern repeats at t≈293–313: speed 0 → sink −4.5 m/s → 5 m
  AGL.
- **Flight 1 end, the slow descent:** a commanded descent at 40–45 km/h (t≈507). The reference
  held the VRS cap of −4 m/s, but the actual sink ran past it: −5.2, −8.6, −11.5, then −16 m/s.
  The arrest demand was cut by the same factor, so collective stayed 0.05–0.35 until VRS had
  developed, then went full up too late. The user exited at 56 m.

**Whose error:** the main loop relayed the user's hover answer (*"Increase collective/climb slowly
in hover. If there's enough pedal authority available, we can climb"*) as "the collective
increase is limited by the right-pedal authority remaining". The debugger built it on every upward
demand, linearly. The user's words were about **climbing**.

**D2:** the right break passed but is "wobbly"; deferred by the user ("fix that later").
