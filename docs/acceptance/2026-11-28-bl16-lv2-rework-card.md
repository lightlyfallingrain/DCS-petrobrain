# BL-16 lift-vector law, LV-2 rework — test card (2026-11-28)

**Branch to fly: `feature/bl16-lift-vector-law`** (the LV-2 rework, its BE6 amendment, and the
sink-signal correction are implemented on `lv2-rework-impl` and harvested onto the feature branch
by the main loop — confirm with `git log` that your checkout carries `flight_profile.lua`'s
`break_max_bank_deg = 30.0`, `break_collective_drop_frac`, `break_recovery_lead_s` and
`k_phi_recovery_ease` fields before flying this card).

In the repo root: `git checkout feature/bl16-lift-vector-law`, then your usual redeploy and
restarts (`Export.lua` + the whole `Petrobrain/` folder — no new deploy step). Back to `main`
afterwards with `git checkout main`.

SAU must be off while Petrovich flies (U4). **He now switches it himself on every take**: SAU H, K,
T and ALT off, adjustable stops (SPUU-52) off; on hand-back H/K/T and the stops come back on. After
each "you have controls", **glance at the SAU panel**: if any channel is still on after ~60 s,
switch it off by hand and note it — that is the M4 SAU-at-take bug still alive (keep body-layer's
terminal output for that case).

Both debug flags **on** for the whole flight: `Saved Games\DCS\Scripts\aircraft_layer_debug.flag`
and `Saved Games\DCS\Scripts\aircraft_layer_flight_debug.flag` (the per-frame flight trace).

## What changed, and why

The first LV-2 card (2026-11-27, `break_max_bank_deg = 60°`) flew and failed
(`docs/acceptance/2026-11-28-sortie-feedback.md`, first sortie): roll-in overshot to 66°, the
vertical loop demanded full collective to hold altitude at that bank, full collective pitched the
nose to +19° against full forward cyclic, IAS fell 213 → 120, and the pitch integrator wound to −1
under the saturation — nose fell to −52° once bank came off, height 190 → 45 m, below the floor.

The rework replaces "chase a height-loss trajectory, solve for whatever lift vector that needs"
with an **attitude manoeuvre**: a fixed bank, the ordinary speed loop for pitch, and an explicit
collective offset below level trim — height is the currency a break spends, never a target the
vertical loop fights to hold.

- **Bank: 30° (1.15 G), fixed, "for now"** (your own 2026-11-28 re-explore answer) — not 60°.
  Never eased by margin alone; what eases it is the BE6 amendment below.
- **Pitch: unchanged** — the ordinary speed loop, holding whatever speed was commanded before the
  break. No new mechanism.
- **Collective: a deliberate drop below level trim** (~20–30% of lever travel, `break_collective_
  drop_frac`, scaled down for a slow entry) **plus no climb/descent demand while height is to
  spare** — the aircraft is meant to actually sink, not fight to hold a sinking reference. As
  margin runs out (or the sink-rate lead widens the band early, Finding 3) collective comes back up
  and the demand fades back to ordinary height-tracking.
- **BE6 amendment: bank now also eases, together with collective, as a real sink is clawed back**
  near the floor — *"more collective, slower turn"* as one instruction, not collective-only. A
  break called with no margin from the first second (BE7, 55–70 m AGL) never develops a sink to
  arrest, so it stays flat at 30° throughout — only a break that flew most of its own budget
  released, then runs the margin down, actually eases.
- **Roll-out: levels at the height reached, no climb back** (Decision 29 REVISED) — the player
  re-commands a height if they want one.
- **Pitch-loop anti-windup fix, every regime**: the integrator now also freezes when the COMBINED
  pitch/roll output would saturate, not only its own value — this is the generic fix for the
  sortie's second failure (the wind-up that drove the nose to −52°), not break-specific.

## Setup

Air start, straight and level, safe height (300–800 m AGL unless a row says otherwise).

## Steps

**1–3. Break left and right at 120, 180 and 250 km/h** (6 breaks total). Voice "break left"/"break
right". Watch per break: bank reaches ~30° promptly, collective **visibly comes down** at entry,
nose does **not** rise, speed stays near entry, rotor RPM stays clear of 88%, height loss ≤ 100 m
and never below the floor, roll-out holds the height reached — no climb back. **For each of these
three, time the 90° break and compare it against an ordinary "turn right 90" at the same entry
speed, and record the height used by each** — this tells whether 30° reads as "a break" rather
than a slightly brisker ordinary turn. Note whether the pitch stays near the speed loop's own
target throughout (no excursion toward the old +19°/−52° pattern) — that comparison is this card's
real pass/fail criterion, more than any single number.

**4. Break away.** Voice "break away" (entry + 180°). Same watch-items as 1–3, plus: record whether
the 100 m height budget is used up before the heading is reached, and whether it feels like it
needs a steeper bank.

**5. Low-entry break — BE7, no margin from the first second.** From about 55–70 m AGL, level
flight, start a break. Watch for a level turn held flat at ~30° from the first second — not a
sink-then-recover pump, **and not an easing bank either**: this row has no sink to arrest, so
unlike rows 1–3 if they run the margin down late in the turn, bank here should stay visibly steady
throughout, not come off.

**6. Slow-entry break — the collective offset is scaled down.** From about 100–120 km/h, start a
break. Watch: the collective offset reads as about half of what rows 1–3 show (the speed
schedule), and the roll-in is gentle (U6) — report if the collective drop instead reads the same
size as the faster entries.

**7. Right break, watched for the pedal cap.** One right break, specifically watched for the
right-pedal cap (stops now off while Petrovich flies: ~0.68 right; 0.57 with stops on) at the roll-out and during any recovery — a
yaw/ball excursion here would point at the pedal cap, not a break-recipe defect (named risk, out
of this amendment's scope to fix).

## Report back

- 1–3 (six breaks): bank reached (roughly), collective visibly down or not, nose behaviour, speed
  held, rotor RPM behaviour, height lost and whether it ever crossed the floor, roll-out height (no
  climb back). The timed comparison against an ordinary 90° turn at the same speed, and the height
  each used.
- 4: same, for the break-away (180°) case, plus whether the 100 m budget ran out before the heading
  was reached.
- 5: whether bank stayed flat at ~30° throughout, with no sink-then-recover pump and no easing.
- 6: collective-offset size at slow entry vs. the faster entries.
- 7: any yaw/ball excursion at the roll-out or during recovery, specifically on the right break.
- Anything that reads like the old +19°/−52° pitch pattern, or like the bank is fighting the
  collective rather than the two moving together.

**Added after this card was written — "floor protection — needed means needed" (2026-11-28,
`plans/flight-lift-vector/plan.md`).** This card's own "never below the floor" criterion (rows
1–3, 4, 5) used to rely only on the ordinary release/recovery mechanism above; a `floor_binding`
emergency backstop now also runs every frame, demanding the needed (uncapped) vertical
acceleration if the margin to the floor ever falls below the current sink's own kinematic
stopping distance — toy-plant measurement (−6/−8/−10 m/s sinks established at a 30 m margin, 70 m
entry): the aircraft now stays clear of the floor in every case (closest: ~1.0 m margin at
−10 m/s), instead of crossing it by up to ~22.5 m as the unfixed law did. This should not change
anything you see in rows 1–7 as written (none of them establishes a hard sink before entry) —
it is a safety net, not a retune of the break recipe. If any break feels like it gets a sudden,
firm extra pull of collective partway through (the trace will show `floor_binding = true` at
that frame, a new field), that is the backstop engaging — flag when it happened and how abrupt
it felt, since this pass's own risk note says a step in the demand is possible on the frame it
first fires.
