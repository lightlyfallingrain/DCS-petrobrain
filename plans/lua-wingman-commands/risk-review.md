# Performance and security review

Reviewed `a71c61bfea3c05a4cf3a72d1fd45f31d28f6521f` against `7b4c4e1a9`. **APPROVED** for DoD.

- **Performance approved.** Each exchange retains one continuation and runs it once per eligible completed reply using the existing Lua instruction and memory limits. Lua runs outside the reply lock. Preset lookup uses the in-memory briefing and retune updates the radio worker's roster without synchronous HTTP on the crew poll. Follow-up speech uses the bounded worker queue. Formation layout and assignment storage are bounded by the roster and the three supported slots. The normal steering loop retains its existing send cadence.
- **Security approved.** Checked action parameters require a Lua function, bounded whole channels and frequencies, and finite bounded offsets. Formation writes require a received Flight call, current mission and live member, and the prescribed lead. Playback correlation, success, deadlines, exchange revision, mission, member identity, rule-set identity and origin tuning guard the continuation. A failed handler discards its pending retune. No new network listener, dependency or host execution capability.
- **Verification.** 63 body-layer radio, formation and sandbox tests passed. 131 adapter channel tests passed. The accepted-items ledger and diff check passed. Bounds and lock behavior were inspected in code. No live DCS timing or playback measurement.

Next action is independent DoD verification.
