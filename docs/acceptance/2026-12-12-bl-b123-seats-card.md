# Pilot/copilot seats — acceptance card

DCS World video game add-on (Mi-24P), single-player — the player picks the pilot (rear) or
copilot/operator (front) seat; Petrovich takes the other one, and his naked-eye visibility, his
9K113 sight access, and his effector sequences all follow from which seat he is in. Nothing here
touches real hardware.

**Branch to test: `main`.** DoD passed; this feature merges there automatically.

**Published card (use this one in flight):** https://claude.ai/artifact/X3gmeoFceVZmshj6rPCXX9 —
same content as below, laid out for reading in a cockpit. This file is the source of truth; the
card is generated from it.

## What this checks

`CrewState.seat` now follows the camera-based `apw_seat`/`player_seat` signal, each poll, never
cached. Four things follow from it: which cockpit mask gates naked-eye visibility, whether a sight
tier (9K113) is reachable at all, whether five sight-family voice commands answer or refuse, and
which seat an active attack run's spoken guidance pauses for. Everything below was unit-tested
against fakes — this card is for the one thing that cannot be: whether the real seat signal and the
real cockpit behave the way the fakes assumed.

## Not testable this flight

- **The rear-seat cockpit mask's actual numbers.** `_PILOT_MASK` in
  `perception/cockpit_mask.py` is an explicitly-marked placeholder — a copy of the measured
  co-pilot mask, not a real measurement of the rear seat's own sightlines. This flight is about
  spotting whether it looks *obviously* wrong (too permissive or too restrictive), not about
  calibrating it — that needs the user's own measurement pass later.
- **Petrovich-as-pilot reading the ASP-17V.** Settled as in-scope for a *future* pass ("read yes,
  write no"); nothing in this branch builds it, so there is nothing to test here.
- **Pilot-seat switch procedures** (what Petrovich does mechanically when the player takes the
  pilot seat, beyond the gates below) — deliberately out of scope; the user will write those as Lua
  rules later.

## Restart required

body-layer gained new keyword parameters threaded through the poll loop (`run_once(seat=...)`,
`check_visibility(station=...)`, `advance_effectors(role=...)`) and a new `_UNABLE_TEMPLATES` entry
— restart it before testing. Nothing else changed.

## Prerequisites

- A mission where you can freely swap between the pilot (rear) and copilot/operator (front) seat
  using DCS's own seat-change key, mid-flight.
- Ideally a visible contact or two to scan for, and a target you can start an attack run against
  before swapping seats.

## Test Cases

1. **Start in the rear/pilot seat (today's default — Petrovich is copilot). Confirm the 9K113 and
   voice commands work as before.** **Expect:** "observ on", "point [direction]", normal behaviour,
   no change from before this branch. **Record:** anything different from what you remember.
2. **Move to the front/operator seat.** **Expect:** Petrovich (now pilot) loses the 9K113
   immediately — binoculars still usable while not flying, naked eye only while he is actually
   flying (either BL-16 mode). **Record:** did the optic change land the instant you swapped seats,
   or was there a lag?
3. **From the front seat, say "observ on".** **Expect:** "Unable." (bare, no reason clause).
   **Record:** exact wording heard.
4. **From the front seat, say "point" at a direction, or try to launch/engage a missile target.**
   **Expect:** each answers "Unable." with no side effect — no sight slew, no missile fired, no
   confirm-band question left pending. **Record:** exact wording, and whether anything visibly
   moved or armed before the refusal.
5. **Start an attack run (target selected, guidance running) from the rear seat, then swap to the
   front seat while the run is still active.** **Expect:** the target and run state are kept; the
   o'clock alignment callouts keep coming as long as Petrovich does not also have the flight
   controls. **Record:** did the run survive the seat swap?
6. **With the run still active and you in the front seat (so Petrovich is pilot), hand Petrovich
   the flight controls** — sit in the operator seat and say "Request Aircraft Control" (mode 2 AI
   overlay), or whichever mode 1 handover applies in your setup. **Expect:** the o'clock callouts
   stop (pause, not cancel) the moment he actually has both the pilot seat and the controls, and
   resume the instant you take the controls back. **Record:** did the callouts actually stop, and
   did they resume without you having to say anything?
7. **Move back to the rear/pilot seat.** **Expect:** 9K113/binoculars/all five gated commands work
   normally again, immediately. **Record:** anything that returned and anything that stayed stuck.
8. **Fly a short naked-eye scan from the front seat** (step 2's state) and look at what Petrovich
   reports seeing against what you can actually see out the front-seat view. **Expect:** roughly
   plausible — not obviously too permissive (seeing through things he shouldn't) or too restrictive
   (missing things clearly in view). **Record:** anything that looks wrong, with enough detail
   (range/bearing, what was/wasn't called out) to act on later.

## Edge Cases to Probe

- **Swap seats rapidly, back and forth, a few times in quick succession.** **Expect:** `seat`
  tracks the current seat every poll — no stuck state, no lag beyond one poll.
- **Swap seats with no active attack run and no sight command in flight.** **Expect:** nothing
  audible happens beyond the one-time `seat-pilot`/`seat-copilot` effector trigger (today, only
  `p_spuu_power on` fires on `seat-pilot`) — a quiet, correct no-op otherwise.
- **Try "observ off" from the front seat** (it is gated the same as "observ on", U1). **Expect:**
  "Unable.", same as the other four gated commands.

## The one thing worth the most if you can get it

**Does the real `apw_seat`/`player_seat` signal actually track the camera seat reliably across a
live swap, with no lag or stuck reading?** Every gate in this feature is only as good as that one
upstream signal, and it has never been exercised live under this feature's own gates before.

## Pass Criteria

Seat swap in either direction changes the optic/command/attack-run-speech gates immediately and
correctly; the five sight-family commands always answer bare "Unable." from the front seat with no
side effects; an active attack run survives a seat swap and only pauses its speech while Petrovich
is pilot-and-flying; nothing crashes, nothing silently stays in the wrong seat's state.

## Bring back

- Anything that surprised you is worth more than anything on this list.
- Did the rear-seat naked-eye detection look obviously wrong in any way (test case 8)?
- Any lag between a seat swap and the optic/command gates changing?
- Did the attack-run pause/resume (test cases 5-6) behave as expected?
