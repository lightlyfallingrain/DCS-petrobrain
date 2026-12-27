# Historical flight samples

These references were replayed with Lua 5.1. Each line is a sample from the
corresponding test scenario on the revision's law and profile.

| File | Source revision | Scenario |
|---|---|---|
| `frame-loop.txt` | `e167bb94` | Historical frame-loop harness with the one-law flag enabled and `min_take_ias_kmh` set to 0. Row labels are write marker and frame number. |
| `ground.txt` | `9785728bb` and `e41def36` | Ground-following run, replayed identically on both revisions. |
| `climb.txt` | `e41def36` | Two climbs at or above 80 km/h. |
| `ball-trim.txt` | `e41def36` | Sideslip with ball trim enabled. |
| `ball-trim-disabled.txt` | `2e7fcebc` | Sideslip before ball trim was added. |
| `slow-flight.txt` | `e41def36` | Slow-flight request while the old law still bounded its speed target at 100 km/h. |
