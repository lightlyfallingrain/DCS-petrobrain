---
name: project_bl_b154_one_law_debug_profile_keys_approved
description: BL-B154 (the one flight law) deep analysis -- APPROVED, no findings; debug_api.lua's new one_law__NAME profile keys extend the existing fail-closed debug_profile op correctly (unknown name -> nil bounds -> refused before any table index)
metadata:
  type: project
---

BL-B154 (Stages 0-8, `feature/bl-b154-one-law`, batch review at `582f2986`) added ~40 new
`one_law__NAME` keys to the collector's existing unauthenticated `debug_profile` op
(`aircraft-layer/dcs-export/Petrobrain/debug_api.lua`), each with its own `{lo, hi}` bound, routed
through a new `profile_slot(profile, key)` helper that maps `one_law__NAME` to either
`profile.one_law[NAME]` or (for the two names in `ONE_LAW_SHARED_KEYS`) `profile[NAME]` directly.

**Why this is safe despite being a large new attack-surface-shaped table**: `profile_slot` returns
`bounds = nil` for any `sub` name not present in either lookup table, and the caller
(`handle_profile_command`) checks `tbl == nil or bounds == nil` and refuses *before* ever indexing
`tbl[field]` — so an unrecognised `one_law__whatever` key cannot reach a `nil` index or write an
arbitrary field. The numeric-range check (`not finite(value) or value < bounds[1] or value >
bounds[2]`) runs `finite()` (NaN/±Inf-safe: `v==v`, `v~=math.huge`, `v~=-math.huge`) *before* the
comparison, so a NaN can't slip past the bound the way a naive `value < lo or value > hi` would
(NaN fails both comparisons, which some code mistakes for "in range" — not here, `finite` catches
it first). This whole op is accepted under this project's standing rule that an unauthenticated LAN
peer issuing a command is not a threat by itself (`feedback_lan_commands_not_a_threat`); the
reviewable question was only "does an unrecognised or out-of-range name/value still fail closed",
and it does.

**How to apply next time a profile/settings op grows a new namespace of settable keys**: check the
three things in order — (1) an unrecognised name must produce a `nil` sentinel checked *before* any
table index, not just before the ack message is composed; (2) the finite/NaN guard must run before
any numeric comparison against the bound, not after; (3) grep for whether the bound table itself
was asserted by a test (`test_debug_api_lua.py` here) rather than only described in a comment —
the BL-16 terrain-relay finding (`project_bl16_terrain_relay_xz_unbounded_magnitude`) is the
cautionary case where a comment claimed a bound the code did not actually enforce.

See also [[project_bl16_lv3_pure_lua_internal_no_wire_surface]] (same batch's reasoning for why
~6,600 lines of Lua-internal diff here carried no wire-boundary risk) and
[[project_bl_b150_simple_break_security_approved]] (the companion "bound removed everywhere at
once, not a dangling live-control gap" check applied to this batch's Stage 8 bound removals).
