# BL-22 stage 3: Gazelle Mode 1 (alignment)

## Goal check

Goal Aligner, `6f9c7454e`. **CONCERNS**: goal sound; one reading, one gap, one user question.

**Purpose.** Petrovich flies the SA342M (PA off) well enough at 100 to 150 km/h that the orchestrator can fly the missing measurements down to the hover, which the user cannot hold by hand. End goal: the nimble scout. Right route (Mi-8 precedent).

U = user requirement, V = evidence, I = inference.

- **E1 (U)** Mi-24P and Mi-8 Mode 1 unchanged.
- **E2 (U)** 100 to 150 km/h: heading, height, speed taken and held without hunting, settled enough for debug-flight manoeuvres.
- **E3 (U, V)** Power used up to the torque lamp; once lit, collective down. Torque never dwells at 100 %; alarm lamp 303 (102 %+) never lights.
- **E4 (U)** PA channels off whenever he flies.
- **E5 (V, I)** Rotor stays regulated (378 to 389 rpm measured); the RLT lamp at low collective is not read as low rotor.
- **E6 (I)** Take and handback without a jolt; roll responds about 2.5 times the Mi-8's, so a given stick mismatch upsets more.
- **E7 (U)** SA342M, SA342L and SA342Minigun all fly on the one Gazelle model. No type flies on another aircraft's fallback limits.
- **E8 (I)** Only existing callouts and refusals.
- **E9 (U, deferred)** Nimble scout: about 30° bank, 50 km/h change in under 8 s, tuned slow flight and hover.

### Findings

- **F1 (E3).** *"Up to 100% ok, if the light lits, back off collective"*: the lamp blinks at 95 %, steady at 100 %. Triggering on the steady lamp reacts at the ceiling and overshoots (probe peak 104 %), breaking "up to 100 %". Both statements fit only if blinking counts as lit and 100 % is the ceiling. Orchestrator reading holds so qualified. The findings' "under 95 %" is a margin for measurement flights, not the profile limit.
- **F2 (E2, E9).** Measurements need him below 100 km/h on untuned values, where the hand-flown probe upset (54° bank, 39° nose down). So 100 to 150 is the checked range, not a goal limit: step speed down, with `flight_test.py`'s hover guards. The skill still says "under 60 km/h ends it"; reconcile with the tool.
- **F3 (E4, E6).** Settled by Q1. A player flying with PA on hands over with it on; switching it changes the feel exactly at the change of hands.
- **F4 (E7).** Missing type entries silently fall back to Mi-24P limits (notes).

### Deferred

- Player behaviour below 100 km/h, and whether this profile ships before the hover is measured: treated as a measurement branch state; decide at plan check.
- Loaded weight (not logged), E9.

### Answered by the user (2027-01-01)

- **Variants:** *"Use the model developed now for all three."*
- **Q1, PA on at the take:** Petrovich switches the PA master off himself, and back on at handback if it was on before.
