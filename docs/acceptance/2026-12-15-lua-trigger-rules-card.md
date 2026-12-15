# Lua trigger rules — acceptance card

DCS World video game add-on (Mi-24P), single-player. Nothing here touches real hardware.

**Branch to test: `main`** (`git checkout main && git pull`). DoD passed; the feature merges there
automatically. `[[BL-B161]]`, `#needs-flight`.

**Published card (use this one in flight):** https://claude.ai/artifact/9zW7RuBkyPZVfGQcZAaDLU — This file is the
source of truth.

## What this checks

The three switch sets that ran on a controls handover or on a return to the pilot seat moved from
`.md` tables to `body-layer/config/rules/switches.lua`. Same switches, same order, same timing,
with three changes:

- `seat-pilot` turns the **adjustable stops on only when you fly**. With Petrovich flying, mode 1
  or mode 2, the stops are left as they are (U13). This is the BL-B160 crash case (card 12, B8 b).
- The handlers now run with **you in either seat**. Before, the tables ran only with you in the
  pilot seat, so a handover from the operator seat set nothing.
- The **pedal damper and its cover are still set at every return to the pilot seat**, Petrovich
  flying or not. You said you would decide that after testing (*"I will test and handle, I'll update
  the rules"*).

Fixture tests prove the rows are queued and written. They cannot show that DCS took the switch
positions, or whether a switch change jerks the controls under Petrovich.

## Setup

1. On the Mac, `git checkout main && git pull` in the repo root.
2. Check the rules load (verified 2026-12-15, prints `ok: N rule file(s) checked`):
   `cd run-scripts && ./check-rules.sh`
3. Restart body-layer. No Windows-side change: Export.lua and aircraft-layer are untouched.
4. Air start, straight and level, you in the pilot (rear) seat.

## Blocks

1. **Handover to Petrovich, pilot seat.** Say "you have controls".
   Expect: SAU H, K, T, B each pressed off (0.5 s press, then release), then the stops off.
   Record: did all four SAU channels go off, and the stops?
2. **Handover back, pilot seat.** Say "I have controls".
   Expect: SAU H, K, T on; B stays off; stops on.
   Record: anything left in the wrong position.
3. **PRIZE. Seat swap while Petrovich flies mode 1.** Give him the controls, move to the operator
   seat, then back to the pilot seat.
   Expect: back in the pilot seat, stops stay **off**; damper on, cover closed. Petrovich keeps
   flying with no step in the controls.
   Record: any jerk at either swap? Which of the stops and the damper moved?
4. **Seat swap while you fly.** Hold the controls yourself, operator seat, then back to the pilot
   seat.
   Expect: stops **on**, damper on, cover closed.
   Record: stops position after the return.
5. **Handover from the operator seat.** In the operator seat, say "you have controls", then
   "I have controls".
   Expect: the same SAU and stops sets as blocks 1 and 2. This is new: before, nothing ran from the
   operator seat.
   Record: did the sets run? Is that what you want from that seat?
6. **Mode 2.** In the operator seat, Request Aircraft Control (AI overlay), then move to the pilot
   seat.
   Expect: no SAU presses on entering mode 2 (that set runs only on entering mode 1). If Petrovich
   is still in mode 2 when you are back in the pilot seat, the stops are left alone; damper on,
   cover closed. UNVERIFIED: what DCS does to the AI overlay at that seat swap.
   Record: any switch that moved that you did not expect, and whether mode 2 survived the swap.

## Bring back

- Block 3: jerk or not, and which switches moved.
- Blocks 5 and 6: any set that ran where you did not want it, or did not run where you did.
- Did Petrovich say "Action file error." at any point?
- Anything that surprises you is worth more than anything on this list.
