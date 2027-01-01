# BL-22 stage 3: Gazelle Mode 1 (alignment)

## Goal check

`6f9c7454e`, **CONCERNS**, settled by answers. Purpose: Petrovich flies the SA342 (PA off) steadily at 100 to 150 km/h, so the measurements down to the hover can be flown. End goal: nimble scout. U = user, V = evidence, I = inference.

- **E1 (U)** Mi-24P and Mi-8 unchanged.
- **E2 (U)** 100 to 150 km/h: heading, height, speed held without hunting.
- **E3 (U, V)** Power up to the torque lamp; once lit, collective down; lamp 303 never lights.
- **E4 (U)** PA off whenever he flies.
- **E5 (V, I)** Rotor regulated; RLT lamp not read as low rotor.
- **E6 (I)** Take and handback without a jolt.
- **E7 (U)** SA342M, L and Minigun fly one model; no fallback limits.
- **E8 (I)** Only existing callouts and refusals.
- **E9 (U, deferred)** Nimble scout: 30° bank, tuned slow flight and hover.

User: *"up to 100% ok, if the light lits, back off collective"*; *"Use the model developed now for all three"*; PA master off at the take, on at handback if it was on.

## Plan check

Plan `150cdd8c5` at `922459cea`. **CONCERNS**: two plan changes, no blocking question.

### Holds

- **E1:** bit-identity per mechanism commit. Main merge: no cited file touched.
- **E3:** 94 % fits the reading "blinking = lit, 100 % = ceiling". The latched lamp backs the collective off; no torque reading means no raise. The unused 6 % (hover takes 78 %) is tunable in flight.
- **E7 (V):** the module's `entry.lua` gives all three one cockpit and one flight model; only the livery differs.
- **E4, E8:** the PA switch moves visibly; refusal uses the existing generic "precondition" line.
- **Limits:** bank 20 and top 180 (measured trim 177) are cautious. The bench "30° turn" must mean heading, not bank.

### Plan changes

- **P1 (E2): below 100 km/h nothing is sized for the Gazelle.** The law's hand-back and the guard use the Mi-24P's 60° bank and 30° nose. The probe's 54° upset trips neither on bank. The guard frees only debug holds, so it is useless while the law flies a goal. Left: height, the user's hands. The plan must state Gazelle-sized thresholds, slow steps at ≥300 m AGL and a stop at the first trip.
- **P2 (E4, E6): PA restore at handback is unflown.** If the PA holds the attitude it engages at, a restore after an upset could hold the upset. First flight: a handback with restore, first from trim.

### Tell the user

- A failed restore is silent (E8); only the PA lamp shows it. Put this in the test instructions.
- If the player switches the PA on while Petrovich flies, it is switched off again without a word.

### U7

The default stands: stay on the branch until slow flight and the hover are measured. Reversible, matches U4. Handing over in a PA-held hover is the untuned case. Ask at merge.
