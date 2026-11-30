---
name: project_law_clamp_does_not_reject_nan
description: flight_control.lua's law_clamp(v, lo, hi) returns v unclamped (not lo/hi) when v is NaN -- check every new clamp site for a prior law_is_finite guard, not just for "is it clamped"
metadata:
  type: project
---

`aircraft-layer/dcs-export/Petrobrain/flight_control.lua`'s `law_clamp(v, lo, hi)` is:

```lua
local function law_clamp(v, lo, hi)
    if v < lo then return lo end
    if v > hi then return hi end
    return v
end
```

Both comparisons are false when `v` is NaN (NaN compares false against everything), so
`law_clamp(NaN, lo, hi)` returns `NaN`, not `lo` or `hi`. A clamp call is **not** itself a
NaN-sanitizer in this codebase — every clamp site needs its input proven finite upstream (a
`law_is_finite` check, or arithmetic restricted to already-finite values) if it is meant to bound a
value that could be NaN.

Found while reviewing the BL-16 "fly it like the pilot" batch
(`plans/flight-lift-vector/security-batch-2026-11-30-flp.md`, 2026-11-30): the new
`alt_accel_cap_routine` fast-fraction computation clamps a fraction derived from `ias_kmh` with no
`law_is_finite(ias_kmh)` guard, while its two siblings added in the *same* diff (the stick-coupling
term and the yaw-hold band) do guard `ias_kmh` first. Traced through: a non-finite `ias_kmh` makes
`alt_accel_cap_routine` NaN, which makes the two downstream clamps that use it as a bound
(`a_ref_h`'s cap, `w_ref_ceiling`'s `math.max(alt_accel_cap_routine, 1e-6)`) silently no-op for that
frame instead of falling back to a safe bound. Judged **not a new finding** that frame because the
pre-existing `alt_accel_cap` (computed two lines earlier, unchanged by that diff) already has the
identical unguarded path and already defeats the same two downstream clamps — the new code just
inherits the existing gap rather than introducing a fresh one. Also not LAN-reachable: `ias_kmh`
comes from `measured.ias_mps`, DCS's own in-process telemetry, never network input.

**How to apply**: whenever a diff adds a `law_clamp(...)` call (or any clamp in this style anywhere
else in the codebase), check whether its first argument can be non-finite before checking whether
it's "bounded" — bounded-by-`law_clamp` and bounded-against-NaN are different claims. If the diff
adds sibling terms in the same pass that *do* guard the same upstream value (as happened here), a
sibling that doesn't is worth a one-line note even when the underlying defect is pre-existing,
since consistency within one diff is cheap to ask for.
