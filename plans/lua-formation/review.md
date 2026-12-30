# Lua formation controls

Reviewer verdict **APPROVED** at `0b641f1f57a4a49b9318d13cd10e1c23c40d5d05`. Code under review is `fb258e4cc2e83f6ac67d26517f052469a1467e2f`.

## Verification

- The terrain-floor correction refreshes a custom-follow waypoint whenever the current floor exceeds the cached commanded altitude. The Lua fixture moves the lead over a static 15 m terrain step and verifies commands at 460 m and 475 m BARO. Returning the lead to lower terrain preserves the normal deadband. The new test fails against the previously reviewed hook.
- Independently ran the wingman schema and hook tests on the corrected revision (131 passed), Lua 5.1 syntax and Git whitespace checks. The revision changes only the terrain-floor logic, its regression test and the implementation report after the first verdict.
- The first review covered E1–E5, including preset sharing, scoped recipients, mission cleanup, lead identity and cycle validation, detach through task completion, rejoin, legacy messages and paired-element behavior. The formation, radio, lifecycle and flight-control tests passed 146 tests at the first review and their source is identical at this revision. Live DCS was outside this review.

Next action is performance and security review.
