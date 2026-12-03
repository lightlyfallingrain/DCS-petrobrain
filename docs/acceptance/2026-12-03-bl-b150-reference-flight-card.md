# BL-B150 reference flight: fast breaks and single-control steps (2026-12-03)

Petrobrain is a hobby add-on for the DCS World video game; everything here is the simulated Mi-24P.

Published card: https://claude.ai/artifact/RbKXsf4z9FfV6wK89wLDak. This file is the source.

**Why:** user, 2026-12-03: *"I should really fly measured telemetry for both the fast bank and single axis
changes before we implement any more flight control changes."* No flight-law change is built until
this is flown and read. "Fast bank" is read as the fast break turn (main-loop assumption).

**Branch:** `chore/ref-flight-telemetry` (testing aid: logs speed, height and body rates while
hand-flying; the law is untouched). `git checkout chore/ref-flight-telemetry`, deploy as usual,
restart DCS. Collector and body-layer are not needed. Do not say "take".

**Setup:** debug flag file on (`Scripts\aircraft_layer_flight_debug.flag`). Move the old
`Logs\aircraft_layer_flight_trace.log` away first. Air start, no wind, flat ground or sea,
600–800 m AGL. SAU H, K, T and B off. Check after a minute: the last trace line contains `m_ias=`
with a number, not `nil`.

**Every step:** trimmed and steady 3 s; move ONE control about as listed, in under half a second; keep all others
still 2 s; put it back; recover; steady again. If the nose passes +20°, lower the collective and recover.

| block | do | record |
|---|---|---|
| **1 (prize) fast break** | At ~250 then ~220 km/h, right and left: (a) height to spare, as you fly it; (b) holding height or stopping the sink, collective up to full if needed, countered | Which breaks felt right; where you ran short of a control |
| 2 collective, hands still | 150, 200, 250 km/h: +0.3 travel, then -0.3 | Any you had to cut short |
| 3 collective, countered | 250 km/h: to 0.9–1.0 level, then while sinking 8–10 m/s. Optional 270–280 | Could you hold the nose within a few degrees; did you need the stick first, with or after the lever |
| 4 one control | 150, 200, 250: stick forward, stick aft, roll right, roll left, pedal right, pedal left, about 0.15 of travel each | Any that rolled or pitched unexpectedly |
| 5 flight state | ~200: collective +0.3 and -0.3 in a 30 degree right bank, 30 degree left bank, 5 m/s climb, 5 m/s descent | Which state needed the most correction |

**Expect:** collective up alone: nose up, yaw left at once, roll left ~1 s later (sortie 9: pitch
about three times as strong at 227 as at 150). Block 4 has no expectation, it is unmeasured.

**Not testable here:** Petrovich's flying. Nothing in his law has changed.

**Order if time is short:** 1, 3, 2, 5, 4. Split over flights as you like; say where you stopped.

**Bring back:** `aircraft_layer_flight_trace.log` and `aircraft_layer_debug.log`, SAU state, wind, load
(fuel and weapons), and one line per block. Anything that surprises you is worth more than anything on this list.
