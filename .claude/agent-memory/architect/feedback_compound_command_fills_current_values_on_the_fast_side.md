---
name: compound-command-fills-current-values-on-the-fast-side
description: A flight command that means "the value he has now" (a break's level height) is filled in on the Lua side where the goal is applied, not in body-layer; and any law-written AGL height goal must be clamped to the floor in force, because the law's floor is min(50, AGL goal)
metadata:
  type: feedback
---

When a spoken command expands into several ordinary goals and one of them is "what he has right
now" (BL-B150 simple break, 2026-12-03: height = the height at entry), fill that part in Lua at
`apply_desired_changes_to_law`, from the law's own reference, and write it back to the desired
state with the applied stamps synced. Do not have body-layer send its measured value.

**Why:** I first chose body-layer (five lines in `axes_break_turn`, no Lua change) because it was
the smaller diff. It is the mistake [[relay-facts-not-control-quantities-across-latency]] already
names: the route is 1-3 s, so a measured height sent as a goal is stale by climb rate x latency.
My own memory search caught it, late. Second trap found on the way: `f_eff = min(floor, AGL goal)`,
so a goal the law writes for itself during a dip under the floor would lower the floor. A
commanded 30 m must stay 30 m, a dip to 45 m under a 100 m goal must not become a 45 m floor.

**How to apply:** for any internally written height goal, clamp to
`min(limits.floor_agl_m, current AGL goal)`. For any goal the law writes on its own, also write
the desired state on the same frame (`flight_desired.write_internal`) and set
`fc_applied_stamp_*` to the stamps that write produced, or the next frame re-applies it as a
command. `write_internal` stamps with `fd_last_seq`. The unpark carry calls `law_apply_goal`
directly; keep expansions out of `law_apply_goal` so a carried command is not expanded twice.
