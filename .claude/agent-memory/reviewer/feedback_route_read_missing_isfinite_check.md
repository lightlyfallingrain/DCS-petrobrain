---
name: route-read-missing-isfinite-check
description: BL-15 Stage 2's new route_read.py parsed .miz route x/y straight through with no isfinite check -- the ninth instance of this project's recurring unguarded-nonfinite-float category, caught this time at Reviewer before Security/DoD
metadata:
  type: feedback
---

When reviewing any new module that parses a value from outside the process (a `.miz` file, a wire
field, a config file) -- grep the new file for `float(` and check whether every value built from it
that crosses a boundary (HTTP response, stored JSON, a dataclass field another module reads) has a
`math.isfinite()` check somewhere between the parse and that boundary. Do not assume a boundary
check exists just because the plan names one for a *later* stage.

**What happened (BL-15 Stage 2, 2026-12-05):** `mission-interpreter/src/runtime/route_read.py`
built `CompactRoutePoint`s directly from `point.x`/`point.y` (parsed by the pre-existing
`miz/reader.py` with a bare `float(node.get("x", 0.0))`, no isfinite check anywhere). The plan's own
"Boundary values" section explicitly required this stage to reject a non-finite route point as
`bad_mission_file` -- not an inferred gap, a stated requirement for the stage under review. No test
exercised it either (`test_runtime_route_read.py` had no non-finite case).

**Why this matters generically**: `.claude/agent-memory/dod/project_recurring_unguarded_
nonfinite_float_before_conversion.md` tracks eight prior instances of exactly this category across
sessions and modules -- this is the ninth, and the first one caught at Reviewer rather than
Security/DoD/Debugger. The pattern generalizes past "wire boundary," past "LAN/HTTP," past "parse
side" -- a `.miz` mission file (third-party, community-authored content) is just as much an
untrusted external boundary as a network field.

**How to apply**: whenever a plan's "Boundary values" or "Sane values, always" section names a
specific isfinite/nan-check requirement for the stage you are reviewing, grep for it by name
(`isfinite`) in the new files before declaring the stage reviewed -- a zero-hit grep on a stage that
parses untrusted floats is the finding, not an absence of one. Cross-reference `memory-search.py
isfinite nan parse float` at the start of any review touching a new parser.
