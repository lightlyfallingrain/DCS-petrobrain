# Flight feedback, 2026-12-14: sideways drift at 80 to 150 km/h (BL-B154)

DCS World video game add-on; the simulated Mi-24P. Branch `feature/bl-b154-one-law`.

## The question put to the user

From the card 12 trace (2026-12-11, `docs/acceptance/logs-2026-12-11/b154-card12a/`, calm, over the sea):
he flies nose on heading, wings level, ball centred, while moving sideways of the nose.

| IAS | forward ground speed | sideways (right) | track off the nose | `ol_beta_rest` | ball | bank |
|---|---|---|---|---|---|---|
| 150 km/h | 42.3 m/s | 5.5 m/s | 7.4° | 7.4° | -0.02 | +0.5° |
| 100 km/h | 27.3 m/s | 8.0 m/s | 16.3° | 16.3° | -0.1 | +0.5° |
| 80 km/h | 21.6 m/s | 7.3 m/s | 18.8° | 18.8° | 0.0 | 0.0° |
| 60 km/h | 16.4 m/s | 4.7 m/s | 16.0° | 18.8° (held) | 0.0 | -0.7° |

Asked: *"at 80–100 km/h he flies with the nose on heading but moving 16°–19° right of it. Is that how the
Hind really sits?"*

## The user's answer (verbatim)

> *"No. In a cross wing that pushed to right, that is possbile, but not in calm weather."*

## Reading (main loop, not yet explored)

The sideslip at rest (`beta_rest_a / V² + beta_rest_b` plus the D10-8 trim that centres the ball) makes the
centred ball the target. In calm air that gives 7° to 19° of sideways track. The user says a calm Hind does
not fly like this, so the ball-centred sideslip is the wrong target, or the ball is the wrong reference, at
these speeds. Also affects amendment 15's D15-6 (fades this sideslip out below 80 km/h) and U108. To explore
with the user before any plan.
