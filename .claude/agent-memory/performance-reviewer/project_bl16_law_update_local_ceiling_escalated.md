---
name: bl16-law-update-local-ceiling-escalated
description: law_update's Lua-5.1 200-local ceiling hit 171-176/200 (85-88%) after BL-16 "Fly it like the pilot"; BL-B147 split it back to 150/200 (75%, verified by luac5.1 bytecode); BL-B150 Stage 1 (one of six planned stages) grew it again to 162/200 (81%) and the main chunk to 173/200 (86.5%), 2026-12-03 -- re-check after BL-B150 Stage 2
metadata:
  type: project
---

**GROWING AGAIN, 2026-12-03** (`plans/flight-lift-vector/performance-bl-b150-s1.md`, BL-B150 Stage
1 — "the lever is countered, in all flight"): `luac5.1 -p -l` re-measured after the new
`law_stick_counter`/`law_raise_lag_s`/`law_lever_follow` helpers and the `u_c_want` rebasing landed
in `law_update`. `law_update`: 5+157=**162/200 (81%)**, up from 150/200 (75%) — **+12 locals from
one stage**. Main chunk (module-level locals): **173/200 (86.5%)**, up from 169/200 (84.5%) —
**+4**, exactly the three new top-level helpers plus the new `LEVER_TRAVEL` constant.
`law_altitude_shaper` and `law_speed_shaper` unchanged (73 and 24 locals) — this stage didn't touch
them, confirming the growth is localized as expected. Neither count has crossed a stated trigger
yet (`[[BL-B151]]`'s own ~190 for the main chunk; `[[BL-B147]]`'s 171-176 split point for
`law_update`, not yet reached again) — verdict was MONITOR, not a change request. **But five more
BL-B150 stages (2-6) are planned against this same file**, and this stage's growth rate (+12/+4)
matches the pattern that forced the BL-B147 split (139→145→153→153→171-176 over several batches).
**Re-measure after BL-B150 Stage 2** (the next and largest remaining stage), before Stage 3 lands —
if `law_update` crosses roughly 175-180/200, that is the split-again trigger, not merely a note.

---

**RESOLVED 2026-12-01** (`plans/flight-lift-vector/performance-batch-2026-12-01-predod.md`): the
user took the split (BL-B147, `0e16dcb4`/`bf59e456`) before the next law amendment landed, exactly
as this review recommended below. Re-measured with `luac5.1 -p -l` (real bytecode disassembly's
own local-slot count per function — not a source grep, and `luac5.1 -p` compiling clean confirms
every function in the file is under the ceiling, not only the ones hand-checked):
`law_update` 5+145=**150/200 (75%)**, `law_altitude_shaper` 13+73=86/200 (43%, this is where the
s12/s14 design-pass growth and the new `law_terrain_rise_rate` term landed instead of back into
`law_update`), `law_speed_shaper` 14+24=38/200. Main chunk (module-level locals): 169/200 (84.5%,
unchanged this batch, matches the Q-b commit's own stated count, tracked by `[[BL-B151]]`) — now
the figure closest to its own ceiling, worth re-checking first on the next pass.
**Lesson for next time:** `luac5.1 -p -l <file>.lua` is a faster and more trustworthy local-count
check than a source-level grep of `local` statements (which undercounted `law_update` as 127 where
bytecode said 150) — prefer it when `luac5.1` is available on the review host.

---

Original escalation (2026-11-30 pass), kept for the trend history:

`flight_control.lua`'s `law_update` (aircraft-layer) grew from 153/200 named-local-declarations
(2026-11-30 base pass, `plans/flight-lift-vector/performance-batch-2026-11-30.md`) to 171/200 by my
own count, 176/200 by the implementer's count, after the "Fly it like the pilot" feature plus its
fix round (`b0afed44..685c0c4a`). That single batch added more locals (+18 to +23) than the three
prior batches combined (139 -> 145 -> 153 -> 153 -> 171-176) — driven by several new near-
independent conditions (height-scaled break release, routine/fast altitude-cap split, pedal-margin
climb scale, braking-distance ceiling, two speed-up triggers, VRS taper).

**Why this matters beyond the usual runtime-cost checklist:** the 200-local limit is a Lua 5.1
*compile-time* hard failure, not a slowdown — crossing it breaks the build the moment the next
addition lands, mid-feature, with no graceful degradation. The prior pass's 90% (180/200) MONITOR
threshold is nearly spent after one batch.

**Decision this review made:** escalated to Architect as a split recommendation (verdict
"APPROVED — MONITOR, with one change request"), rather than just noting MONITOR again. The
candidate split points are the sub-computations that already read mostly from
`state`/`measured`/`profile` and write to `next_state` or a handful of named locals: heading/turn
shaper, altitude/terrain/floor-protection block, speed shaper + its two speed-up triggers,
pedal-ceiling/margin block — the same shape `law_terrain_w_floor`/`law_turn_rate_at_bank` (already
extracted helpers) use.

**For the next performance pass on this file:** re-measure the local count first thing (same
methodology: named `local` statements in the function body + 5 params, both ends of the diff
range) — if it has grown again without the split happening, that is no longer a MONITOR, it is
overdue.
