# BL-21 stage 3: Mi-8 Mode 1 (alignment)

## Goal check

Goal Aligner, revision `28c0a63c9`. **Verdict: ALIGNED** after the user's answers U6 and U7 (2026-12-29).

**Purpose.** The player hands the simulated Mi-8 to Petrovich and gets a believable transport pilot: gentler than in the Mi-24P, never hurting rotor or electrics.

### Expectations (first version, 100 to 200 km/h)

U = user requirement, I = inference.

- **E1 (U)** Mi-24P Mode 1 flies and sounds exactly as before.
- **E2 (U)** In 100 to 200 km/h, heading, altitude, speed and turns are taken, held and changed smoothly, with no hunting.
- **E3 (U)** Rotor RPM never under 88 %. Full collective stays available while the rotor can carry it. His flying never trips the generators.
- **E4 (U)** SAU pitch and roll stay on throughout. He never switches them, and never clicks the Mi-24P's switches (BL-B183) in the Mi-8.
- **E5 (U)** Sink stays under 1.5 m/s at rest, rising to 3 m/s at 50 km/h over the ground. His flying never enters the vortex ring.
- **E6 (U, I)** Speed goals stop at the Mi-8's top speed (250 km/h at normal weight). Climbs are limited by power, best near 120 km/h.
- **E7 (I)** The take has no jolt, even when the player has trimmed.
- **E8 (I)** Every handback leaves the controls and the SAU as they were. Nothing is switched.
- **E9 (I)** Only the existing callouts and refusals. Nothing new is said unless the user asks.

### Assumptions that could defeat them

- **A1 Envelope edges (E2, E5).** User: any speed is tried, as in the Mi-24P (U6). Below 100 km/h the
  values are unmeasured and the vortex ring is near (runaway from about 6 m/s, 370 m lost). E3 and E5
  must hold there too; smoothness (E2) is not promised.
- **A2 SAU loss (E3, E4).** User: hand back with a callout (U7). The loss must be readable first.
- **A3 Trimmer.** Closed: no code presses it. A player's trim still shifts pitch and roll writes (E7).
- **A4 Weight (E3).** Tuned at 11 to 11.4 t (U1). Heavier, the same values may take the RPM under 88 %,
  so the RPM line must act on the measured RPM. The 13 t check stays deferred.
- **A5 Pedals** near their stop may bind before the RPM line in a hard climb.

### Deferred

Tuned slow flight and hover (U3), the 13 t check, banked load terms.
