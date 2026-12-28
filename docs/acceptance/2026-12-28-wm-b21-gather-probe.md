# WM-B21 gather probe — flight card

Petrobrain is a single-player DCS World video game add-on; nothing here controls real hardware.

Branch `feature/wm-b21`. Plan: `plans/wm-b21/plan.md`, stage P1. Probe:
`aircraft-layer/dcs-export/petrobrain-wm-b21-gather-probe-hook.lua`.

## What it settles

Whether world-model can gather its data from DCS during flight without a stutter you can feel:
terrain-type cost, building search per snail cell (city, village, desert, your position), road
snapping, airfield list, and how 2 ms gathering calls feel at 1 and 4 per second. Only you can
answer the last one.

## Setup

DCS only; no Petrobrain services needed.

1. Copy the probe file to `Saved Games\DCS\Scripts\Hooks\`.
2. Start any **Syria** mission, air start, ideally near a town.

## Fly

Fly normally, straight and level or gentle turns, about 500 m AGL. On-screen messages mark each part:

| Message | Time | Pay attention to |
|---|---|---|
| "measuring, about 4 min" | about 20 s | any hitch (measurements, one call every 0.25 s) |
| "quiet 30 s" | 30 s | baseline: how smooth is it with nothing running |
| "PHASE A, 1 call/s" | 60 s | any stutter compared with quiet |
| "quiet 20 s" | 20 s | — |
| "PHASE B, 4 calls/s" | 60 s | any stutter compared with quiet and A |
| "finished" | — | stop; delete the probe file from `Hooks\` |

"Petrobrain probe stopped: …" means it ended early on a slow call; note when it appeared.

## Bring back

1. In your own words, for each phase: felt nothing / a stutter (how often, how long).
2. `Saved Games\DCS\Logs\dcs.log` (lines `PetrobrainWmB21Probe`).
3. `Saved Games\DCS\Logs\petrobrain-wm-b21-probe.log` (positions, road points, airfields).
4. Anything surprising.
