# BL-16 mode 1 card: "Fly it like the pilot" (2026-11-30, sortie 11+)

Published card: https://claude.ai/artifact/L9SrmFg2e8ixSCM4yGN1fm (version 2). This file is the source. It supersedes the v3 re-fly card
(`2026-11-30-bl16-refly-card.md`).

**Branch:** `feature/bl16-lift-vector-law`, tip `2bc6695c` or later. Pull it in the repo root:
`git checkout feature/bl16-lift-vector-law && git pull`. Then the usual redeploy, restart DCS, the
collector and body-layer, both debug flags on, and keep body-layer's terminal output. Air start at
≥ 300 m AGL over flat ground, about 200 km/h. Set SAU on, as you normally fly.

**What changed (plan "Fly it like the pilot"):**
- breaks lower the collective at roll-in, hold it, and restore it on roll-out, scaled by height;
- collective moves now feed stick and pedal at once;
- right pedal walks in as speed falls;
- climbs and descents kick the collective first, then settle;
- full right pedal is available on departure from a hover.

Also on this branch, approved earlier today and not yet flown:
- the phantom pedal stop is gone;
- descents no longer creep at ~80 km/h;
- SAU toggling survives a mission restart;
- climbs no longer overshoot.

**Pass line for height (user, 2026-11-30):** hold the set altitude. A temporary miss of up to **10 % of
the set AGL** is fine (±10 m at 100 m, ±30 m at 300 m). A miss that persists, or goes past 10 %, is a
defect. A break has its own budget: ≤ 100 m lost, and a dip below the 50 m floor of no more than
10 % (5 m), briefly. The 10 % applies to the floor too (user, 2026-11-30).

**Not on this card:** hover commands beyond speed 0 and pedal turns (`[[BL-B144]]`); approaches and
landings (not Petrovich's job).

**Known, accepted for this flight:** if floor protection raises the collective in the middle of a
break, it may stay up until the break ends (fails high, not low). Say if you see a break stay high
after a low-height rescue.

| block | do | expect | record |
|---|---|---|---|
| **A (prize)** | Right, then left break with height to spare (≥ 300 m AGL), at ~200, ~250 and ~280 km/h | Collective visibly down at roll-in and **stays down** while banked: it may come up, never down again. One slow nose dip, ≤ ~8° (≤ ~12° at 280). Sink ≤ ~13 m/s. Collective back up on roll-out. **No pitch wobble either way**; right looks like left | Wobble, right vs left, at each speed; biggest nose swing |
| B | Right, then left break at ~150 km/h, height to spare | About half A's collective drop; same calm pitch | Pitch calm? |
| C | Right break at ~200 km/h entered at ~80 m AGL, then a left one at ~60 m | Small or no drop; collective may come up; sink ≤ ~4 m/s; the turn eases if it must; not below ~45 m (50 m floor, 10 %) | Lowest height; did it feel cramped? |
| D | At ~225 km/h, an ordinary 60° heading change (not a break) | Collective nearly still, no sink | Any sink or collective dip |
| E | At ~200 km/h: "climb 100", then "descend 100", speed unchanged. Then at ~250 km/h a descent of ≥ 150 m ending near 100 m AGL | Collective kicks at once, then holds. Levels off within 10 % of the set height, with no second correction. Nose ±3°, heading ±3°, bank ±5°. The 250 km/h descent is brisk, and floor protection does not step in early or late | Overshoot in metres; how long to establish the climb; anything sluggish |
| E2 slow descent | At ~80 km/h, from 300 m AGL: "altitude 200" | Clearly faster than sortie 8's 1–2 m/s | Sink rate; time to reach 200 m |
| F | 200 → 250 → 200 km/h, then 250 → 280 | Same bounds as E: nose ±3°, heading ±3°, bank ±5°, height within 10 % | Any pitch or yaw kick on the speed change |
| G | Straight, heading held: 200 → 100 → 30 km/h | Right pedal walks in steadily as speed falls. Nose within ±5° of its start heading. No left yaw building (sortie 7 drifted ~20°). No sink at 30 km/h | Heading drift; height at 30 km/h |
| H | At ~90 km/h, a 30° heading change | A smooth turn, ball centred, no pedal fighting the bank | Ball; pedal |
| I | After each break in A–C: height lost from roll-out to level | A number for U29 (your reference: ~50 m in ~7.5 s) | Is the level-off brisk enough? |
| J hover | From G's 30 km/h: "speed 0" at ~20–30 m AGL, hold 30 s; heading +90°, then −90°; then "speed 150" | Hold: wings level ±3°, nose a few degrees up, height steady, inputs calmer than yours. Turns on pedal only (collective still, bank ≤ ~2°), ≤ 8 °/s. Departure: nose within ±5° of heading while right pedal goes in, up to full if needed | Height and heading in hover; turn rate; departure yaw |
| K SAU restart | Restart the mission (do not restart body-layer), then "take" and "hand back" | SAU toggles correctly without a body-layer restart | Worked without restart? |

**Bring back:** the logs, plus one line per block:
- A: wobble right vs left at each speed.
- C: lowest height.
- E: overshoot in metres.
- E2: sink rate.
- G: heading drift.
- I: level-off brisk enough?
- J: hover height and departure yaw.
- K: worked without a restart?

Anything that surprises you is worth more than anything on this list.
