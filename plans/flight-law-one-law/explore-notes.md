# BL-B154 explore notes: one flight law (2026-12-03 and 04)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight simulator; the aircraft and
its controls are simulated.

The user's words in full, verbatim, are in `docs/acceptance/2026-12-03-sortie-feedback.md`, from "Step back" to the
end. That file is the specification; the quotes below are pointers into it. Analysis: `inventory.md` in this folder.

## What the user said, by subject

| subject | quote |
|---|---|
| no stack of rules | *"The behaviour should come from the physics and the flight control law."* / *"multiple rules overlap and interact in ways that make it difficult to predict what happens"* |
| what drives it | *"it should come from the required change in speed, alt, heading and the rate of change. Any change is S-curve, both absolute value change and rate change."* |
| the mechanism | *"cyclic control lift vector direction, collective controls lift vector length, pedals control yaw"* / *"we can control the deltas and read the current telemetry"* |
| at rest | *"to reach a stable state, ie level flight at zero bank"* |
| protections | *"even then that would be just input to the control law"* |
| pitch-up | *"under normal conditions the flight control law should handle that and never let it rise so fast that it causes problems"* / *"even without any extra guardrails"* |
| recovery | *"Recovery from such attitudes is out of scope, not ending up in them is in scope."* |
| balancing other axes | *"must be part of the control law"* / *"can be proactively adjusted early instead of just reacting to it late"* |
| no fixed amounts | *"I'm not so sure fixed values are the way to write the law"* / *"what amount approximately and then I have a feedback loop from what I \*see\* happen and then I adjust"* |
| limits | *"We can define numeric limits on what are allowed attitude angles, speeds, altitudes, etc. But within them, things are fluid and changing"* |
| how a pitch-up works | *"Lowering collective makes the lift vector short and therefore the resulting forces from incorrectly aligned lift vector are diminished."* (the mechanism, not to be built as a recovery) |
| pace | yes to: the pace of any change slows when the aircraft is not following and picks up when it is (*"that is a good general guideline"*) |
| what goes wrong first | *"undesired movent and rate of movement. Fast rate means a fast correction is needed. Small amount of undesired movement is not critical as long as it eventually stabilizes."* |
| pace at the start | *"by what is pressing. For Petrovich we have practically two: normal flight and break turns."* |
| starting values | *"keep the per aircraft values. drop the idea about learing during flight and the aircraft memory."* |
| the simple break | a level turn at 40 degrees, at least 200 km/h, bank gives first; the order when power runs out slowly is re-examined here |

## Main-loop readings, not the user's words

- "Direction before length": the collective lengthens the lift only as fast as the cyclic holds its direction. Offered to
  the user as the law's priority, built from their pitch-up explanation; they have not objected, and have not said yes.
- One-step check on the logs: a control's first effect is near constant from 50 to 250 km/h; what varies is what the
  airframe does after it. Adapting in flight did not predict better than a table from other speeds.

## Answers, 2026-12-04 (verbatim in the feedback file)

| question | answer |
|---|---|
| what gives first | *"The axis (or other value) that is most in danger of becoming out of control is priority. What is in control/stable gives."* No fixed order. Pitch before the rest when abnormal (it makes speed); excessive bank next (it costs height that collective cannot make up); left yaw at hover. |
| collective against a fast movement | *"if/when rate of change exceeds what cyclic/pedals can compensate, collective must come down since it controls the magnitude of forces affecting the aircraft."* This answers the goal check's A1 in general terms. |
| lowering the collective at speed | cyclic and pedals at the same time by what he expects is needed, then watch and correct (so W1: no waiting) |
| turn, climb, acceleration | *"All at once. Full collective as near as rotor RPM limit allows."* |
| low and slow, full collective, sinking | VRS: *"design Petrobrain so that we do not end up in VRS"*, recovery out of scope |

Main-loop reading of "most in danger": how fast a movement is going wrong against how much control is left to stop it.

## Not answered yet

1. (rephrased) what Petrovich does well in ordinary flight now that the new law must keep.
2. A2: the pace near ground, and no easing when the climb lags.
3. A3, what is left of it: at a held 250 with "altitude 500" and full collective, may speed sag, or does he climb slower?
4. A4: the new law flown first only above about 100 km/h, with the law chosen before the flight; is slow flight the same flying with smaller movements?
