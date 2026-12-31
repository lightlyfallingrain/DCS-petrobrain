# Definition of done

DoD reviewed `d4ff6cbf20eaea354b6049ef7e76fa65c2a2c31c` against integration baseline `4ba3a377f5aa200c30816084ad261eb9c515b64e`. **FAILED pending correction of the Lua rule documentation.**

Independent full suites passed, including slow tests.

| Subproject | Passed | Skipped | Expected failures |
|---|---:|---:|---:|
| Aircraft layer | 2,742 | 6 | 12 |
| Body layer | 5,467 | 1 | 4 |
| Radio | 9 | 0 | 0 |

Format, lint and types passed across all three. Changed Export files passed Lua 5.1 syntax. The shipped rule checker passed all 14 files, including wording and handler dry runs. The exported rule fixture matched, generated defaults were current, and the command map verified 89 tokens.

Reviewed E1–E7 and U1–U3 against the implementation and tests. The shipped Lua mark handler preserves the exact coordinate, waits for intercom Copy, and dispatches a typed grid report. Cockpit selection, preset identity and gain determine the radio paths. Player, Petrovich and peer command admission depends on actual addressed reception. Typed Player and Petrovich or peer rule commands also require a matching one-use receipt. Local playback neither adds a recipient nor controls a heard mark or accepted readback. Correctness and risk reviews are approved without outstanding findings. RA-1 and WB-B4 describe the new reception and whole-flight cover behavior. Native DCS switch behavior was not verified in flight.

The rules README and the shipped `wingman.lua` comment still tell authors that a direct action in `wingman-lost` broadcasts to surviving wingmen. Production rejects that direct action. Explain the radio send path for external orders from that trigger. The formation API example should identify its radio recipient scope or valid own-wingman trigger scope.

Next action is to correct these descriptions, refresh and check the command-map manifest if the Lua comment changes, and verify the final delta against the tested executable rule code.
