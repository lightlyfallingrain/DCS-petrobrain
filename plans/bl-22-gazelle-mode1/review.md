# BL-22 stage 3: review before the slow steps (80 km/h to the hover)

DCS World video game add-on; simulated SA342, no real hardware. **Role:** reviewer. **Revision:** `df9f6e17e`.
**Verdict: APPROVED for the planned flight.** No required fix. T1 and T2 are resolved.

## Checked

| Question | Result |
|---|---|
| `k_dv_table` | Right. Flown pedals 0.10, 0.01, -0.05 at 100, 120, 150 km/h (recomputed): 1 km/h slower gives 0.004 right pedal, faster the same left |
| Pitch cell | Sign and unit right; the table gives 123, 108, 73. My fits of the same pulses spread over 96 to 179, 114 to 182 and 65 to 141 by window, so the true effect may be up to 1.5 times the shipped one, more at 150. Steady in the bench with the law's cell at 0.4 of the truth |
| Voice path | The matcher reads "speed zero" to "speed one zero zero" as meant. Goals of 80 to 0 through the real `Export.lua` are flown to a hover on my rough plant, with 0.05 nudges, a 22° left turn and back to 100: torque 83 %, pedal 0.56, height within 1 m, no hand-back |
| `settle`, watch at 0 | Work: speed 0 and ground speed 0 are read as numbers. In wind the airspeed stays over 5 km/h and `settle` times out |
| T1, T2, 90 % trip | Right. Trip before, during and after the phrases: "speed one zero zero" is always last |
| Way out of the hover | Bench: gets to 100 km/h from hovers needing up to 93 % torque, height within 1.2 m. At 94 % and more it does not. The 90 % trip leaves room |
| Mi-24P, Mi-8 | No value or shared law changed; the PA restore runs only with `ap_master` |

## For the flight

- **The watch ends with each command**, also after "not settled", and leaves him at that speed
  unwatched. Send the next goal at once, or 100.
- **A trip during `steps` only releases the nudge**; it does not ask for 100. Send the goal yourself.
- **Hand back at 100 km/h, not in the hover.** There he holds about 0.56 right pedal and 0.70
  collective; centred controls would yaw the nose left at once. The PA did not hold
  an off-trim stick in the first flight. Before the hover, the player has the collective and right
  pedal near those positions, in case the law hands back itself.
- If "speed 100" is ignored at the torque line: order a lower height first.

## Later

- Pitch effect and damping trade off in the fit: longer pitch steps would separate them.
- `settle` under 25 km/h could read ground speed, for wind.

## Limits

Under 97 km/h nothing is flown by him; under 15 km/h trims and torque are guesses, in my plant too.
Recorder identity and flight control tests: not repeated. Full suites wait (user decision).
