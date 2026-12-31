# Definition of done

DoD reviewed `dbf13839aec0799532b2f686a7431861568ae833` against integration baseline `4ba3a377f5aa200c30816084ad261eb9c515b64e`. **PASSED.**

Independent full suites on executable-equivalent revision `d4ff6cbf20eaea354b6049ef7e76fa65c2a2c31c` passed, including slow tests.

| Subproject | Passed | Skipped | Expected failures |
|---|---:|---:|---:|
| Aircraft layer | 2,742 | 6 | 12 |
| Body layer | 5,467 | 1 | 4 |
| Radio | 9 | 0 | 0 |

Format, lint and types passed across all three. Changed Export files passed Lua 5.1 syntax, and generated defaults were current. The final delta changes rule documentation, three Lua comment lines and the command-map manifest. `wingman.lua` compiled to identical Lua 5.4 bytecode including source and line metadata. On the final revision all 14 shipped-rule checks passed with wording and handler dry runs, the exported rule fixture matched, the command map verified 89 tokens, and 93 mark and wingman radio tests passed.

Reviewed E1–E7 and U1–U3 against the implementation and tests. The shipped Lua mark handler preserves the exact coordinate, waits for intercom Copy, and dispatches a typed grid report. Cockpit selection, preset identity and gain determine the radio paths. Player, Petrovich and peer command admission depends on actual addressed reception. Typed Player and Petrovich or peer rule commands also require a matching one-use receipt. Local playback neither adds a recipient nor controls a heard mark or accepted readback. Correctness and risk reviews are approved without outstanding findings.

The rules README, API and shipped comment document radio commands from `wingman-lost`, the live wingman's own direct actions and the required formation scopes. RA-1 and WB-B4 describe radio reception and flight-wide cover. Native DCS switch behavior was not verified in flight. No blockers remain. Next action is integration into `main`.
