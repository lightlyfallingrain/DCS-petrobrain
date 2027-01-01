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

Plan at `e5a32c77c`. **CONCERNS**: P1 and P2 resolved; four small plan changes, one question.

### Holds

- **P1:** three Gazelle-sized layers, verified (`flight_profile.lua:613-614,895`, `flight_test.py:522,577`). Speed 100 is a sound first response: forward speed exits a sink and cuts pedal need; 300 m floor.
- **P2:** restore flown from trim first; the 15° test precedes the slow steps.
- **45° hand-back:** a 20° turn would need 25° overshoot. A player's slow goal gets law and hand-back only, as on the Mi-8; acceptable on the branch (U7).

### Plan changes

- **C1 (E4, E1; stage 1):** the amendment dropped "he never writes an axis with PA on" and "without `ap_master` nothing runs". Restore both to point 4.
- **C2 (E2, E6):** breaks and bank holds reach the 30° break bank (`flight_law_one.lua:1536-1545`), leaving 15°. Bench: a 30° break roll-in at 0.7 cells peaks under 45°. Restore "a cell too low raises the loop gain".
- **C3 (E6):** from 10 to 40 km/h the law's VRS hand-back (4.5 m/s) fires before the watch's sink trip (4.8 to 6 m/s): a sink hands back with no speed command. Lower the watch there or state it as intended. Restore the dropped "speed must come down gently" to the slow steps.
- **C4 (P2; stage 1):** slow steps wait until U8 is answered and built. Point 4's 3 s retry must let a condition gate start its window.

### Ask the user (U8)

If the player never returns inside 20° bank and 10° nose, is the PA left off (silent, E8)?

### Tell the user

Silent cases: a failed restore; the PA switched off in flight. Only the PA lamp shows them.

### U7

Branch until slow flight and hover are measured. At merge, say a player's slow goal has no speed recovery.
