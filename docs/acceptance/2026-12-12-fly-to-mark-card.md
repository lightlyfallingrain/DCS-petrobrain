# Fly to Mark — acceptance card

DCS World video game add-on (Mi-24P), single-player — "fly to mark" steers the simulated co-pilot
toward a numbered map point; nothing here touches real hardware.

**Branch to test: `main`.** DoD passed; this feature merges there automatically.

**Published card (use this one in flight):** https://claude.ai/artifact/D9wiE6gFw3y3k8LD79fBoN —
same content as below, laid out for reading in a cockpit. This file is the source of truth; the
card is generated from it.

## What this checks

"Fly to mark N": while Petrovich has the controls (mode 1 raw axes, or mode 2 the AI overlay), he
turns the short way onto a heading for mark N, flies it, and keeps flying straight once he passes
over it. The heading re-issues itself only once the bearing has drifted 5° past the last one sent
(no spam), and declares "over mark N" at closest approach. Any other heading/turn command, a combat
break, or a hover command ends it — this is the half of `[[BL-20]]` that shipped; "scan mark"
(searching a circle around a mark) is paused on a separate branch and is **not** part of this card.

## Restart required

body-layer gained a new action namespace (`mark.fly_to`) and two new tunable constants — restart
it before testing. Nothing else changed.

## Not testable this flight

- **Scan mark / "watch mark N"** — paused, not built on this branch; out of scope.
- **What happens after overflying a mark** — explicitly "TBD and later" in the plan; he simply
  keeps flying straight on, nothing more.

## Prerequisites

- Petrovich has the controls: "you have controls" (mode 1), or sit in the operator seat and say
  "Request Aircraft Control" (mode 2 AI overlay).
- At least one mark set first — say "mark current position", fly away from it, then come back to
  test the turn.

## Test Cases

1. **Say "fly to mark 1".** **Expect:** "Turning to mark 1, heading HHH." (the short way round),
   then he steers to that heading and holds it. **Record:** did the heading in the readback match
   the direction he actually turned?
2. **Let him fly it out.** **Expect:** "Over mark 1." near closest approach, then he keeps flying
   straight on the same heading — no new command, no stopping. **Record:** how close did he
   actually pass, and did "over mark 1" come at a sensible moment (not early, not late)?
3. **Fly to a mark on a crosswind leg.** **Expect:** the heading re-issues and corrects for drift
   as the bearing to the mark changes, converging on the mark rather than drifting past it.
   **Record:** did the correction look sane, and how many heading corrections did you hear?
4. **Say "fly to mark N" (any mark ahead), then partway through say "turn left".** **Expect:** the
   turn command takes over immediately; fly-to-mark does not re-assert itself on the next heading
   drift. **Record:** did it end cleanly, with no fight for the heading?
5. **Say "fly to mark N", then partway through call a break turn** (mode 2: "break turn left";
   mode 1: same wording). **Expect:** the break happens and fly-to-mark does not re-fight it one
   poll later. **Record:** any sign of the aircraft snapping back toward the mark after the break?
6. **In a hover (HVRT) with "fly to mark N" still standing from before the hover, say "left".**
   **Expect:** the aircraft slides left and keeps sliding — the hover command is not silently
   cancelled by the standing fly-to-mark goal. **Record:** did the slide hold, or did it snap back
   toward the mark partway through?
7. **Say "fly to mark 99"** (no such mark). **Expect:** "Unable, no mark 99." **Record:** exact
   wording heard.
8. **Without the controls, say "fly to mark 1".** **Expect:** "Unable, not flying." **Record:**
   exact wording heard.

## Edge Cases to Probe

- **Say "fly to mark N" for a mark directly behind you.** **Expect:** he still turns the short way
  (≤180°), not the long way round.
- **Garble the mark number on purpose.** **Expect:** "say again," never a wrong mark and never
  silence.
- **Call "I have controls" while fly-to-mark is standing.** **Expect:** it ends — the handover
  itself is the heading/turn-equivalent event that should clear it (E10).

## The one thing worth the most if you can get it

**Required Fix 1 and the HVRT fix, both found and fixed before this card was published — did they
actually hold in real flight?** Test cases 4-6 above are exactly those two fixes: a break that
doesn't get re-fought, and a hover slide that doesn't get silently cancelled. A fixture test proved
both; a real sortie is the first time either has been tried against the real wheel/axes code.

## Pass Criteria

Fly to mark N turns the short way, converges on the mark correcting for drift, declares "over mark
N" and continues straight; any heading/turn command, break, or hover command ends it cleanly with
no re-fight; "no mark N" and "not flying" refusals are exact; nothing crashes, nothing silently
no-ops, and the pre-existing flight-control commands this same rule engine serves still work
normally.

## Bring back

- Anything that surprised you is worth more than anything on this list.
- Did the break-turn case (5) or the hover-slide case (6) show any sign of the old bug (re-fighting
  the break, or cancelling the slide)?
- How many heading corrections did a typical crosswind approach need, and did the 5° deadband feel
  right (too twitchy, too lazy, about right)?
- Anything about "over mark N" timing — too early, too late, about right?
