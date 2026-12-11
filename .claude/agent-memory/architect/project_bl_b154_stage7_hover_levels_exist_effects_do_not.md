---
name: bl-b154-stage7-hover-levels-exist-effects-do-not
description: BL-B154 Stage 7 (slow flight and hover, DCS video game add-on) - "no flight under 50 km/h measured" means no written steps/control effects; hover trim LEVELS were hand-flown 2026-11-28 and are on file. Also the debug-flight tool's guard does not fit a hover card as it stands.
type: project
---

The one-law plan says slow flight "needs its own reference flight below 50 km/h" and the goal check says
"no flight under 50 km/h has been measured". Read narrowly, both are true; read widely, they hide data that
exists: `aircraft-layer/research/2026-11-28-mi24p-hand-flown-trim-and-transitions.md` has the user's
hand-flown hover levels (collective +0.50, right pedal -0.56 against a -0.569 cap with the adjustable stops
on, so 0.01 to 0.04 of right pedal left; nose +2 to +3.5 deg; transitions in and out). What is missing is
control EFFECT (written steps), stated air density, and anything flown with `flight_test.py`.

**Why:** a groundwork pass (2026-12-11, plan section 1.24) nearly drafted a card that re-measured levels from
nothing. The user's own rule is that a wobbly hand-flown reference sizes levels and directions, not gains.

**How to apply:** when a plan says "not measured", grep `aircraft-layer/research/` and `docs/acceptance/` for
the quantity before drafting a card, and state which part exists (levels) and which does not (effects).
For any card under 100 km/h: `flight_test.py`'s guard has a 15 m/s sink limit, no yaw-rate limit and nothing
for a pedal on its stop; its speed guard is off when a manoeuvre starts under 100 km/h. Check those constants
are still as described before relying on this. The one law takes nothing under 100 km/h (`min_take_ias_kmh`),
so such a card flies today's law underneath, and removing that constant also touches the speed-goal bound
(D13-1) and the climb-by-speed ramp in `flight_law_one.lua`.
