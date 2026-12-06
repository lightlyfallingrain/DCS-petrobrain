# BL-B154 card 7 flight: amendment 8, the sideslip at rest as a function of speed (2026-12-06)

DCS World video game add-on: the simulated Mi-24P. Flown through the debug API by the main loop; the user flew the
take state. Code: `feature/bl-b154-one-law` at `42f5b482` (root detached; export `2026-12-06b`, confirmed by the new
`ol_beta_trim` trace field after the take). Mission over the sea, 500 m, calm, SAU off, bank limit 30 deg. Recorder
session `b154-card7` (repo root `docs/acceptance/logs-2026-12-06/b154-card7/`, git-ignored). Hand-back automatic.

## The user's words, verbatim

- *"windows up"*, *"ready"*

## Readings (go of 1.18 (7))

| Row | Result | Card 6 / before |
|---|---|---|
| 1 Take at 150 km/h (ball out: sideslip 2.0 deg against about 7 at rest) | speed 151 km/h, height 505-506 m; nose 86.5 deg at the take, 85.7..89.1 during, settled on the reference (86.4); bank at most 5.5 deg | card 5's take: nose wandered 8.5 deg over 40 s |
| 2 Vignette B again (700 m, 250 km/h, heading 190, 2 s apart) | heading **2.13 deg past**, inside 0.29 from 10 s after the roll-out; height 2.95 m past | 9.6 deg past for 30-40 s |
| 3 Back to 500 m, 150 km/h, heading 100 together | nose at most 2.14 deg off after arriving at 150 km/h; height 1.19 m past | |
| 4 Turn 90 + climb 800 + 250 km/h together | heading **1.67 deg past**; height 2.51 m past | 8.5 deg past |
| 5 250 -> 150 km/h, heading held | nose at most **1.22 deg** off after arrival, 0.81 from +10 s; early nod 0.57 deg | card 5: 6.2 deg off, 30 s to settle |
| 6 90 deg left at 150 km/h and back | left 4.58 deg past (3.61 after 10 s); back right 0.48 past | card 5: 4.36 past (accepted) |

**Trim at every hold:** -0.25 to +0.70 deg (one excursion to +1.19), so the function carries the sideslip at rest and
the learning trims fractions of a degree at 150 and 250 km/h.

Combined changes (rows 2 and 3) read early nods of 2.8 and 5.0 deg in the replay tool's speed-change line; those are
not plain speed changes (climb or descent and turn at once). The plain 250 -> 150 km/h (row 5) reads 0.57 deg.

## Verdict

- Met: the 8.5-9.6 deg overshoot of card 6 is gone (1.7-2.1 deg past, inside 1 deg by 10 s); slowing to 150 km/h
  keeps the nose inside 1.2 deg (U86's condition met); the take does not jump.
- Unchanged and accepted: the 90 deg left turn at 150 km/h (4.6 deg past; user accepted card 5's 4.4).
- Small: heights in full-power rows 2.5-3.0 m past (go 2 m).
