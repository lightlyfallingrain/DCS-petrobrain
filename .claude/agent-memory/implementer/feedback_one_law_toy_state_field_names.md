---
name: one-law-toy-state-field-names
description: One-law toy on_step reads - a misspelt state field reads nil and a min/max over it prints inf silently (st.lines vs st.dbg_lines); assert the probe ever counts
metadata:
  type: feedback
---

In a `T.run_case` `on_step(p, st, cmd)` probe, the collective's three lines are `st.dbg_lines`
(`left`/`rpm`/`stall`), not `st.lines`. `plans/flight-law-one-law/bench/stage6_toy.lua` reads
`st.lines`, so its `stall_min` was `inf` on every case and nobody noticed because it is not printed
(found 2026-12-11, amendment 13 build). The speed plan is `st.ref_spd` (`x` m/s, `v` its rate
m/s^2, the 0.8 cap), the goal flown `st.speed_goal_flown_mps` (nil until the first step).

**Why:** a guarded read (`if type(x) == "table"`) of a wrong name never errors in Lua, so a
"never the smallest line" assertion over it is green for the wrong reason.

**How to apply:** for any negative-space toy assertion (a line never binds, a counter stays 0),
run one probe that makes it fire (e.g. move `limits.retreating_blade_stall_ias_kmh` to 300 and
take at 290: the counter must go non-zero) before trusting the green. Related:
[[bench-diff-by-recording-lua-driver-outputs]].
