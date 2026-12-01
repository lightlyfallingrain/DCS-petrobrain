---
name: lua-math-max-min-does-not-reject-nan
description: Lua 5.1 math.max(x, 0.0)/math.min returns a NaN x unchanged, same NaN-pass-through hazard as law_clamp but on a different builtin -- caught in BL-16 sortie-14 design pass review (dabf235c)
metadata:
  type: project
---

**Lua 5.1's `math.max`/`math.min` do not reject NaN.** `math.max(rise, 0.0)` where `rise` is NaN
returns NaN unchanged (NaN compares false against everything, so the implementation's internal
comparison never swaps it out) -- the same pass-through shape already recorded for `law_clamp` in
[[law_clamp_does_not_reject_nan]], but a different builtin, so grepping for `law_clamp(` alone does
not find every instance of this hazard class.

**Found in this project**: `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`'s
`law_terrain_rise_rate` originally ended `return math.max(rise, 0.0)`; the correct idiom, applied in
the fix (`dabf235c`, BL-16 sortie-14 design pass review, 2026-12-01) and now carrying an explicit
comment so it does not regress, is a conditional expression instead:

```lua
-- Not `math.max(rise, 0.0)`: in Lua 5.1 that returns a NaN `rise` unchanged.
return rise > 0.0 and rise or 0.0
```

**How to apply**: when auditing a Lua clamp/floor/ceiling idiom under "sane values, always", grep
for `math%.max(` and `math%.min(` alongside `law_clamp(` -- any of the three can be the NaN leak,
and the fix for all three is the same comparison-based idiom rather than trusting the builtin to
discard a non-finite argument. This is a Lua 5.1 implementation quirk, not a Lua language guarantee
-- do not assume a newer Lua or a different `math.max` implementation behaves the same without
checking.

See also [[project_law_clamp_does_not_reject_nan]] (the sibling finding for `law_clamp` itself) and
`plans/flight-lift-vector/security-batch-2026-12-01-predod.md` for the full batch this was traced
in.
