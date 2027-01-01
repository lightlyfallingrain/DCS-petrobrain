# BL-22: review of the brisk start out of the hover

DCS World video game add-on; simulated SA342, no real hardware. **Role:** reviewer. **Revision:** `f38942484`.
**Verdict: APPROVED for the runs at 500 m AGL. The low passes wait for B1 and the conditions below.**

## Required before the low passes

**B1. A brisk trip can end without a recovery order** (`flight_test.py`, `GoalWatch._on_trip`).
- It reads `latest()` again before speaking. If that read fails, the watch stops and says nothing, not
  even "NOT SENT". Reproduced. He flies on to 100 unwatched.
- *Outcome:* use the speed from the row that tripped.

## Answers

| Question | Result |
|---|---|
| `speed_row` | As designed; inert without the fields. Continuous in plan speed and at 80 km/h. Only the plan's own rate carries over a goal change |
| `lead_speed_mps` 4.0 | Acceptable, keep. Only the speed plan's wait reads it; heading and height have their own. He may trail 1 m/s more |
| "Speed 0" at 47 km/h | Confirmed, 86.5 in my run. At the order the plan is at 59 km/h and gaining 3.0 m/s². It sheds that at 0.7 m/s³, so gains for 4.7 s, to 85; he follows, then slows at only 0.54 m/s². With 3 times the jerk he still reaches 83 |
| `--brisk` limits | Right: 94.5 % and lamp, 25° nose, 5 m of height |
| `--brisk` recovery | The right order, but late for the same reason: ordered 60 at about 50, he peaks at 86 |
| Hover turn, pedals | Right turn peaks at 0.75 to 0.9 pedal. With the stop at 0.6 he still gets out, banking 17° |
| Mi-24P, Mi-8 | Neither has the new fields; their branch is unchanged |

## For the flight

- The order of the runs is right. **Pedal stop at 0.65 or less: leave out the right hover turn.**
- "Speed 0" comes from a second terminal; the first keeps watching. Expect about 90 km/h first.
- A trip of the normal watch in the hover says "100", which is now a brisk start. Bench with a hover at
  93 %: lamp dark.
- **Low passes, only if** the 500 m runs lost under 2 m, stayed under 93.5 % and had no trip:
  - **Use `--floor 0`.** The default trips; `--floor 30` wants 130 m to settle. Then
    height loss is the only height guard: 10 m AGL from 15.
  - Descend at 100 km/h, then slow: in the hover he sinks at 1.5 m/s. Give `--timeout` enough.
  - Keep about 1 km clear ahead: he cannot stop short.

## Later

- "Move forward" and 10 km/h goals in the hover are brisker too: nose -5° (was -2.8°).
- The ground's speed limit sheds speed as late as "speed 0" does: no rising ground until that is fixed.

## Limits

My runs use the bench's rough plant, without ground effect. Recorder identity and flight control
tests: not repeated.
