---
name: bl-b154-amendment12a-best-climb-speed
description: BL-B154 one flight law (DCS video game add-on), amendment 12a 2026-12-08 -- the ground's speed bound went 50/100 -> 140 -> 100 -> 135 km/h in three days; each reversal came from a bench whose climb model had since changed; best-RATE speed does not give a steeper PATH than routine climb at 100 km/h; a plan-only pass can still run the kept bench from a scratch runner
metadata:
  type: project
---

BL-B154 plan `plans/flight-law-one-law/plan.md`, section 1.22 (8) to (13). The user parked both amendment 12
protections (pedal line D12-1, stepped rotor rule D12-2..D12-7) and chose: full climbs are flown at the
best-climb speed, 135 km/h, one value (`one_law.best_climb_kmh`) read by D9-6's lower bound, a speed floor
from the ground (D12-10) and the climb's performance end by speed (D12-11).

**Why:** card 9c measured three break-offs in a full climb at 100 km/h (right pedal on its stop), clean climbs at
140 km/h and above. The user: "The root cause seems to be max climb at 100 km/h. Solution: speed 130-140 km/h."

**How to apply:**

- **A number the user "already rejected" may have been rejected under a premise that has since changed.** 140 km/h
  was turned down on 2026-12-07 because the bench ended in the ground there, with an 8 m/s climb at every speed.
  Amendment 10 (D10-1) then let the ground ask for more than 8 m/s. Before treating an earlier answer as settled
  against a new one, find what the earlier bench assumed and say it in the plan next to the superseded text.
- **Best-rate speed is not best-angle speed.** 8 m/s at 100 km/h follows 29 %; the measured 12.3 m/s (peak) at
  140 km/h follows 33 %, 9.4 m/s mean follows 25 %. Speeding up 100 -> 135 km/h costs 32 m of height and 13 s and
  buys yaw control, not a steeper path. Reckon slope = climb / speed before presenting a speed change as
  terrain clearance, and tell the user which of the two it buys (asked as U101).
- **The benches hold the climb rate the same at every speed** (`ground_perf.py`: 10 m/s at and below 200 km/h).
  Any row that ends under 135 km/h reads a climb the aircraft does not hold with the nose. `bench/floor_135.py`
  compares the two bounds: 30 % flank 43 to 44 m, 35 % flank into the ground at 135 km/h.
- **Evaluate a "does the ground ask" reading at the commanded speed, not the speed flown**, when its answer moves
  the speed: the climb the ground needs grows with speed, so reading it at the speed flown feeds itself
  (a bistable band between about 27 % and 29 % was found on paper).
- **Counting a need early by a long lead breaks on near points.** With 14 s of lead the divisor sits at
  `terrain_tau_min_s` for everything within 390 m, and a 10 m rock reads as 10 m/s. Dropped on paper.
- **Back-propagate an answered number everywhere in the same pass** (the plan-aligner's CONCERNS on amendment 9,
  [[bl-b154-amendment9-u90u91-not-backpropagated]]): this pass marked 20 places with a script that asserts each
  anchor occurs exactly once. Flown cards (8, 9) keep their text as flown.
- **Plan-only does not mean no numbers.** A scratch runner that imports the kept bench and overrides one module
  constant gave the before/after table in seconds; it was then kept under `bench/`. A compound shell command is
  refused in an isolated worktree, so write the runner with the Write tool and call it with one plain command.
