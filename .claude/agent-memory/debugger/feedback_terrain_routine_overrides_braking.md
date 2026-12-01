---
name: terrain-routine-overrides-braking
description: BL-16 flight_control.lua -- a capped "routine" branch can still mask the shaper's own braking phase via math.max, even when it never exceeds the same comfort cap; check the override condition, not just the cap value.
metadata:
  type: feedback
---

In `flight_control.lua`'s `law_update`, a branch explicitly described as "capped at the ordinary
comfort rate, never into the uncapped branch" (U21's routine terrain-following, sortie-8's braking
ceiling) can still defeat another mechanism even while staying inside its own stated cap, because
the interaction is through `math.max`/an override, not through the cap's magnitude. The sortie-8
ceiling fix (`a_ref_is_plain_shaper`-gated) assumed "capped" meant "harmless"; it didn't account
for a capped branch re-asserting the SAME cap every frame regardless of what the ordinary shaper's
own (correctly-computed, sometimes negative/braking) demand already was.

**Why:** widening a ceiling/cap's own scope (my first attempted fix) did not fix the sortie-11
overshoot — it only reduced it (355→338 m against a 300 m goal). The actual fix had to be at the
override's own gate (`a_ref_h >= 0.0`, i.e. "only override while the ordinary shaper itself still
agrees"), not at the downstream ceiling that bounds the result of the override.

**How to apply:** when a debug task in this law involves two mechanisms both described as
"capped at the comfort rate" interacting via `math.max`/`math.min`, check whether one can
override the OTHER's sign/direction (not just its magnitude) before concluding the cap itself
needs widening. A toy-plant reproduction with a non-crippled plant gain (15.0, this file's own
usual value, not an artificially weak one) isolates the reference/law's own defect from plant-lag
overshoot that exists independently of the bug being investigated — a crippled plant gain can make
an unrelated, pre-existing toy-plant limitation look like part of the bug under test.

See `[[project_m7_direction]]` for the broader "don't trust the first reading" pattern this also
confirms — the ceiling-widening fix looked plausible and partially worked, which made it easy to
stop there.
