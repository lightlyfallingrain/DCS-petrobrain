# BL-21 stage 3: Mi-8 Mode 1 (alignment)

## Goal check

Goal Aligner, `28c0a63c9`. **ALIGNED** after U6, U7 (2026-12-29).

**Purpose.** The player hands the simulated Mi-8 to Petrovich and gets a believable transport pilot: gentler than in the Mi-24P, never hurting rotor or electrics.

U = user requirement, I = inference.

- **E1 (U)** Mi-24P Mode 1 unchanged.
- **E2 (U)** 100 to 200 km/h: heading, altitude, speed, turns taken, held, changed smoothly, no hunting.
- **E3 (U)** Rotor never under 88 %; full collective while the rotor carries it; generators never trip.
- **E4 (U)** SAU pitch and roll on throughout; no switching, no Mi-24P switches (BL-B183).
- **E5 (U)** Sink under 1.5 m/s at rest, 3 m/s at 50 km/h; never the vortex ring.
- **E6 (U, I)** Top speed 250 km/h; climbs power-limited, best near 120 km/h.
- **E7 (I)** No jolt at the take, even when trimmed.
- **E8 (I)** Handback leaves controls and SAU as they were.
- **E9 (I)** Only existing callouts and refusals.

Assumptions: below 100 km/h untuned, E3 and E5 must still hold (U6); SAU loss must be readable (U7); tuned at 11 to 11.4 t, RPM line acts on measured RPM (U1); pedals may bind near the stop. Deferred: tuned slow flight and hover, 13 t, banked load terms.

## Plan check

Goal Aligner, `100c512e5`. **CONCERNS**: design serves E1 to E9; four points change the build.

**Build-affecting**

- **P1 (E2, E3, I)** Fit `a_p`/`a_r` and level trims to the SAU-on flights (2 and 3); flight 1 is the bare aircraft. The RPM bench curve mixes flight 1 (0.75, 0.80, 1.0) with flight 2 (0.92), which was heavier. The 2 pt margin of `rpm_zero_pct = 90` is unproven: rebench on one flight's points, confirm live.
- **P2 (E3, E5, U6)** Bench covers only 100 to 200 km/h. Before `flight_mode1` is enabled, add: slowing to a hover while descending (sink within the 1.5 to 3 m/s line) and a hover climb at full demand (rotor at or above 88 %).
- **P3 (E7, E8, I)** Learn the trim offset at every take; the player may retrim between takes. Test the 1° acceptance beyond 0.05 and on roll, which responds faster.
- **P4 (E4, U7)** Plan contradicts itself: probe "before Stage 3 closes" versus "only the handback waits". Shipping without the handback defers a user requirement. Make the probe a Stage 3 closing gate; debug flights may go first.

**Other**

- **P5 (E5, I)** Horizontal speed over the ground loosens the limit flying downwind. Key on the lower of horizontal ground speed and horizontal airspeed.
- **P6 (E4, E9, I)** SAU already off at the take: refuse through the existing path. The handback callout must say why.
- **P7** E1 (default entries, optional fields), E6 and E4's switches: aligned.

**Open:** only if arg 783 is not confirmed, ask the user whether Mode 1 may ship without the SAU-loss handback.
