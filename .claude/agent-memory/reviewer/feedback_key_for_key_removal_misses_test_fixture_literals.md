---
name: key-for-key-removal-misses-test-fixture-literals
description: when a value is removed key-for-key across production sites, grep test fixture literal tables too -- the removal rule's wording ("nothing in Petrobrain/, the tools or the tests reads it") does not catch a hand-written fixture table that still assigns the dead key even though nothing reads it back
metadata:
  type: feedback
---

BL-B154 Stage 8 (2026-12-15, `plans/flight-law-one-law/review-stage8.md`) removed three body-layer
tuning values (`MAX_ACCEL_MPS2`, `ROTOR_RPM_FLOOR_PCT`, `VRS_TIGHT_IAS_KMH`) key-for-key from four
production sites: the Lua `fc_limits` default table, `FC_LIMIT_BOUNDS`, body-layer's
`flight_control_limits()` dict, and the API server's bounds table. All four were clean. But
`aircraft-layer/tests/one_law_toy.lua`'s `T.LIMITS` fixture -- a hand-written mirror of
`fc_limits`, labelled as exactly that -- still assigned `rotor_rpm_floor_pct = 85.0` and
`vrs_tight_ias_kmh = 25.0`. Nothing reads them back out of that table, so no test went red; they
are inert dict entries, not a correctness bug. But they are the one place left that still tells a
reader these are live limits.

**Why:** the plan's own removal rule ("a value goes when nothing in `Petrobrain/`, the tools or the
tests *reads* it") is about reads, not writes -- a fixture that *sets* a dead key but never reads
it back satisfies the rule's letter while failing its spirit. A grep for the key name alone would
have caught this (it did, here, in review) but a grep scoped to "production sites" as the plan's
own table lists them would not.

**How to apply:** when a plan or implementation log lists the sites a removed key must vanish from,
treat that list as a floor, not a ceiling -- grep the key name project-wide afterward, including
test fixtures and toy-plant tables that mirror a production struct by hand. A hit outside the
named sites is not necessarily a required fix (here it was optional: inert, no behaviour depends on
it), but it is always worth surfacing, because the next person to read that fixture has no way to
tell "unused" from "still binding" without doing the same grep again.
