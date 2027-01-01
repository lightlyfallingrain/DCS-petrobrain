# BL-B189 — Lua rules can build and combine vectors

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation
video game; Petrovich is a simulated crew member, nothing here touches real hardware.

## Goal

Give rules a `vec` value: built from two locations, from a bearing/distance/altitude, from
ownship's boresight, or from ownship's current velocity; then added, subtracted, scaled,
dotted, measured for length, and compared by signed horizontal/vertical angle. All settled by
the user: pure Lua maths (no per-operation Python round trip), DCS frame (x north, z east, y up),
true bearings, and a Python-derived velocity from position deltas only.

## Scope

In: the `vec` value and its operations; two new read-only ownship readers (attitude, velocity);
`API.md`/`README.md` docs; unit and rule-level tests.
Out: any rule using `vec` for a new spoken command (no speculative scope); changing
aircraft-layer/telemetry; per-aircraft boresight offsets (boresight is the airframe's own x-axis,
matching `world_direction_from_body`'s existing convention).

## Design

### `vec` is a global, not a `tools.lua`-style per-file module

`coord`/`param` are already installed once as shared globals in `engine.py`'s `env_builder`
(`rules/engine.py` ~1195–1224), visible to every rule file without `require`. `vec` joins them
the same way, **not** through `loader.py`'s `require("tools")` path (which is deliberately
restricted to one module name and gives each importing file its own instance — wrong shape for
stateless maths everyone should share). `coord` itself already needs `setmetatable`, unavailable
to sandboxed rule code, so it is built from a trusted Lua source string (`_COORD_PRELUDE`)
compiled once via `sandbox.trusted_function` and called with the Python closures it needs.

`vec`'s own math (add, sub, scale, dot, length, normalize, angle-to) needs no Python closure at
all — it only needs the one `setmetatable` capability. So `src/rules/vec.lua` (a real file
beside `engine.py`; not in the rules directory, because the loader treats every `*.lua` there as a rule file) holds the actual math as plain, readable
Lua, returning `function(new) return api end`; `engine.py` reads it once at process start (like
`tools_source` in `loader.py`, but singleton — no per-file instance, since it is stateless) and
wraps it in a two-line trusted shim that supplies `new(x, y, z)` (the only thing requiring trust).
`vec.boresight()` and `vec.speed()` are themselves plain Lua functions inside `vec.lua` that call
the new `param.ownship_attitude()` / `param.ownship_velocity()` readers already installed as
`shared["param"]` — no new Python surface beyond those two readers.

### Vector shape

A `vec` is `{x, y, z}` (DCS x/north, z/east, y/up), always three components — "horizontal and
vertical component" in the angle-between requirement needs `y` to exist on every vector, not
just the boresight/velocity ones. `v.x`/`v.y`/`v.z` are plain, directly readable table fields
(same pattern as `coord`'s `x`/`z`).

### Constructors

- `vec.between(from_coord, to_coord [, vertical_m])` — horizontal from the two `coord` objects'
  `x`/`z` difference; `vertical_m` (default 0) is the caller's own altitude delta, since `coord`
  carries no altitude (`mark.get`/`waypoint.get` already return altitude separately).
- `vec.from_bearing(bearing_deg, distance_m [, vertical_m])` — true bearing, clockwise from
  north; `x = distance_m * cos(bearing)`, `z = distance_m * sin(bearing)`, `y = vertical_m or 0`.
- `vec.boresight()` — the airframe's nose direction as a unit vector, or `nil` before the first
  ownship sample. Pure trig from `param.ownship_attitude()`'s `heading_deg`/`pitch_deg`: bank
  does not change where the nose points (a finding, not a new assumption — rotating about the
  boresight axis cannot move that axis), so `x = cos(pitch)*cos(heading)`, `z =
  cos(pitch)*sin(heading)`, `y = sin(pitch)`.
- `vec.speed()` — ownship's ground velocity (m/s, DCS frame) from the two latest ownship
  snapshots: position delta over `t_sim` delta. No smoothing (U3). `nil` before two snapshots or
  when `t_sim` has not advanced. Hover gives a zero vector (a valid reading); `v:normalize()`
  on it fails loud like any zero vector.

### Methods

`v:add(o)`, `v:sub(o)`, `v:scale(k)`, `v:dot(o)`, `v:length()`, `v:horizontal_length()`,
`v:normalize()` (errors on a zero-length vector — `"offset"`-anchor-style fail loud, 2), and
`v:angle_to(o)` returning **two** signed numbers, `horizontal_deg, vertical_deg`: each vector's
own bearing/elevation is computed (`atan2(z, x)`, `atan2(y, horizontal_length)`); the horizontal
result is `o`'s bearing minus `self`'s, wrapped to `(-180, 180]` (positive = `o` is clockwise of
`self`, the same sign convention `signed_angular_delta_deg` in `geometry.py` already uses);
the vertical result is the plain elevation difference (already bounded, no wrap needed).

Every constructor and `v:normalize()` rejects non-finite (`NaN`/`inf`) inputs with `error(msg,
2)` — a rule-file error at the calling line, the same "fail loud" posture `coord.dcs` already
uses for its own two numbers.

### Python readers

Two new `PARAMS` entries (`rules/actions.py`), each zero-argument like every existing reader:

- `ownship_attitude` → `{heading_deg, pitch_deg, bank_deg}` or `nil` before the first ownship
  sample (`ctx.ownship_attitude`, a closure over `crew_runner.last_ownship_state` built at the
  same `body.py` call site as `look=`, ~line 10717).
- `ownship_velocity` → `{x, y, z}` m/s (DCS frame) or `nil`: latest snapshot minus the one
  before it, over their `t_sim` gap (`runner.ownship_pair = (previous, latest)`, replaced in one assignment each poll so a
  rule thread never pairs samples from different polls).

### Velocity: latest snapshot, no smoothing (U3, changed 2027-01-01)

**User decision:** no smoothing. The velocity is the delta between the two latest ownship
snapshots. No ring, no window, no tuning keys. Accepted cost: one poll step is noisy; rules that
need steadiness must average themselves.

## Stages

1. **Python readers.** Add `previous_ownship_state` + `ownship_attitude`/`ownship_velocity`
   computation to `body.py`; one `ActionContext` field, `ownship_pair` (previous, latest `OwnshipState`); two `PARAMS` entries in `actions.py`;
   wire both at the real `ActionContext(...)` construction (~10709) and leave them `None`-safe
   at the bare one (~10331, `--print-rules`).
2. **`vec.lua` + engine wiring.** Write `src/rules/vec.lua`; read it once in `engine.py`
   (singleton, not per-file); install `shared["vec"]` beside `shared["coord"]`/`shared["param"]`.
3. **Docs.** New "Vectors" section in `API.md` (constructors, methods, sign conventions); a short
   mention in `README.md`'s "Shared Lua tools" noting `vec` is a global, unlike `tools.lua`.
4. **Tests.** Python: the velocity reader (no/one/two snapshots, zero `t_sim` gap, straight and turning deltas) in
   `tests/test_rules_actions.py` or a new small file. Lua, through the real sandbox (the
   `test_rules_coord_marks.py` pattern — `RuleSet`/`run_rule` over `RuleSandbox`): construction
   from each of the four forms, add/sub/scale/dot/length/normalize, `angle_to`'s sign in all four
   quadrants and a vertical case, and that `NaN`/`inf` inputs raise.

## Risks and verification

- **`vec.lua` must stay stateless** (no file-level mutable `local`), being a process-wide
  singleton unlike `tools.lua`'s per-file instances — call out in code review; nothing automated
  catches a stray file-level `local`.
- **`t_sim`, not wall clock**, for the velocity delta: stays correct if DCS time runs faster than real time.
- Verify with `body-layer`'s fast test subset (the touched modules) plus
  `tools/check_rules.py` (dry-runs every rule file, catching a `vec.lua` load error immediately).

## Decisions Requiring User Input

- **U1** — `vec.lua` as a real singleton file (beside `engine.py`, not `tools.lua`: the loader globs `*.lua` in the rules dir), wired into `engine.py` like
  `coord` ("`vec` is a global" above), not a second `require()` module name. **Answered: yes.**
- **U2** — `angle_to`'s horizontal sign: positive = second vector clockwise of the first, matching
  `geometry.py`'s `signed_angular_delta_deg`. **Answered: yes.**
- **U3** — Velocity: no smoothing, latest two snapshots only. **Answered: yes (changed 2027-01-01).**
