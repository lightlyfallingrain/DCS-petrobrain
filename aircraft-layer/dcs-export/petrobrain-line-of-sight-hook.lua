--[[
Aircraft Layer -- DCS-driven, cone-scoped line-of-sight Hook script
(design: `plans/dcs-driven-los/plan.md`).

Deploy: copy this file to `Saved Games\DCS\Scripts\Hooks\` on the Windows
box, alongside every other Petrobrain Hook script. This is the canonical,
version-controlled copy; the deployed copy is not tracked by this repo,
same discipline as every other Hook-state script.

**REQUIRES the same `autoexec.cfg` opt-in as every other `dostring_in`-
using Hook script** -- see `petrobrain-mission-telemetry-hook.lua`'s own
header and `aircraft-layer/WORKFLOW.md`. Without it, `dostring_in` silently
returns `("Invalid state name", false)` every poll and this script is a
no-op -- watch `dcs.log` for `PetrobrainLineOfSight` lines to confirm.

**Two independent engine calls, computed once per sightline and published
as two separate fields, never pre-ANDed**:
`world.searchObjects`/`world.VolumeType.SEGMENT` for buildings
(`building_clear`), `land.isVisible` for terrain (`terrain_clear`).
Confirmed terrain-only, not building-aware (`aircraft-layer/research/
2026-09-29-bridge-terrain-probe-results.md` Finding 12/16/19). Keeping the
two fields separable means a live misbehaviour is attributable to one
half, not "LOS was wrong" in general.

**Both AI units AND static objects are enumerated** (evidence
`aircraft-layer/research/2026-10-06-unit-id-join-results.md`). "Static" in
DCS means placed without AI or waypoints, *not* decorative: in the
measured mission statics were 278 of 404 objects (68.8%) -- 112 infantry,
31 T-55, 34 T-72B/B3 and eight `ZSU-23-4 Shilka`, killable, and in the
Shilka's case shooting. `coalition.getGroups()` -> `grp:getUnits()` and
`coalition.getStaticObjects` are walked for the same three coalition
sides, with the *same* alive/bubble/wedge/not-ownship filters applied
through one shared `considerCandidate` helper (one filter implementation,
so the two populations cannot drift), into the *same* `candidates` list.
**A static is indistinguishable from a unit on the wire** -- same
`<unit_name>:<building01>:<terrain01>` entry shape, same join key.

**The join key is `getName()`, deliberately** (same research note): names
are unique and non-null on both sides (units 50/50, statics 94/94), and
`Unit:getObjectID()` -- which does match the `LoGetWorldObjects` key --
**does not exist on `StaticObject`** (`<NONE>`, 94/94). There is no
integer key spanning both populations.

**`units_in_bubble`/`units_in_wedge` on the wire count units *and*
statics** (the field names are kept for wire/parser compatibility; the
Hook's own `dcs.log` line and the scripting-state `env.info` line below
report the breakdown under `objects_*`/`statics_*` names).

**The query set is the look-direction wedge, not the player bubble**: the
bubble (10 km) bounds *candidates*; `PB_LOOK_HOUR`/`PB_LOOK_FOV_DEG`
(mission-scripting globals, set by the inbound look-direction command
below) bound *which of those candidates this poll actually computes a
sightline for*. A unit outside the wedge is simply absent from the payload
-- the tri-state join on the body-layer side
(`naked_eye_source._resolve_los_by_unit_name`) reads that as `None` ("not
looked at"), which is both correct and cheap: ~10 units/poll reached this
gate in the measured sortie, not the ~172-195 the whole bubble would cost.

**`MAX_SIGHTLINES_PER_CALL` is a blow-up guard, not a policy**: at the
measured per-sightline cost (~25 microseconds peak, buildings + terrain)
even the full bubble is a few milliseconds, so this cap should essentially
never bite under a correctly-sized wedge. If `sightlines_computed <
units_in_wedge` ever shows up in the log, the wedge is wrong, not the
budget -- see `sightlines_computed`/`units_in_wedge` on the wire schema
(`aircraft-layer/src/schema/line_of_sight.py`). Whether it bites with
statics enumerated (roughly triple the candidate population; the
unit-only measurement was median 43 / max 71 per result with
`bridge_call_ms` ~1 ms) is **unmeasured**; the instrumentation answers it:
  * the candidate count *before* the cap is on the wire as
    `units_in_wedge` (units + statics), and `sightlines_computed <
    units_in_wedge` is exactly "the cap bit";
  * the Hook's own `dcs.log` line parses those counters out of the result
    and states `cap=<n> cap_hit=<0|1>` explicitly, with a separate
    `LOS cap bit` line naming how many candidates were dropped, so it is
    greppable rather than inferred from a truncated `result_head=`;
  * an `env.info` line from inside the scripting state carries the
    units-vs-statics breakdown, which cannot cross the `dostring_in`
    boundary without changing the wire format (one scalar return).
    `static_enum_failures` and `unit_enum_failures` on that line are the
    guard against either enumeration failing *silently* -- without the
    first, a broken `coalition.getStaticObjects` would look exactly like
    unit-only enumeration; without the second, a broken
    `coalition.getGroups` would just make the candidate count smaller,
    which biases `cap_hit` toward 0 and so reads as good news. Every
    enumeration call in the chunk is `pcall`'d so that a failure degrades
    to fewer candidates rather than no poll at all; a counter is the price
    of that choice, not an extra.
The **nearest-first sort is load-bearing**: `table.sort` by `rangeM`
before the cap means truncation drops the *far* candidates, which is the
right failure direction.

**The sort key puts firing units first.** A unit firing at any range must
get a sightline (emitter visibility, `plans/emitter-visibility/plan.md`),
and this cap is nearest-first -- a scene with >=128 candidates inside the
look-wedge would otherwise truncate a distant firing unit before it ever
gets one. `PB_ACTIVE_FIRING_UNITS` is a plain name set maintained in real
time by `petrobrain-firing-events-hook.lua`'s own event handler (that
file's header has the full reasoning for why it lives there and not in a
collector round trip) -- a global in the same `"scripting"` mission state
this file already reads `PB_LOOK_HOUR`/`PB_LOOK_FOV_DEG` from, so reading
it here needs no new transport. `candidates` is sorted by `(not firing,
rangeM)`: every currently-firing unit sorts ahead of every non-firing one,
regardless of range, and sorts by range *within* that group.
`PB_ACTIVE_FIRING_UNITS or {}` is a true no-op when that Hook script is
not loaded (or has never seen an event) -- the sort is then by range
alone.

**The cap and the bubble radius are spliced into the bridged chunk from
`MAX_SIGHTLINES_PER_CALL` and `PLAYER_BUBBLE_RADIUS_M`, not re-typed**, so
each has exactly one definition. The bridged chunk lives in a string
literal and therefore cannot see this file's own `local`s, so both are
prepended as `local <NAME> = <value>` lines at **module load time**.
Neither is the runtime-value splice the `SET_LOOK_TEMPLATE` safety
argument below is about: both values are module-level numeric constants in
this very file, never anything inbound. The conversions differ because the
types do -- `%d` for the integer cap, `%.17g` for the float radius, which
is the shortest width that round-trips an IEEE-754 double exactly (`%d`
would silently truncate a non-integral radius, and `tostring`/`%.14g` are
not guaranteed exact).

**The look-direction command channel -- a validated `string.format`
splice, not digit dispatch.** `SET_LOOK_TEMPLATE` below is a module-level
constant with **exactly two `%d` substitutions and nothing else** -- this
channel sets *two* already-validated integers (`hour`, `fov_half_deg`) in
one coalesced `dostring_in` call (at most one setter call per frame). The
safety argument is identical for each substitution point: Lua 5.1's
`string.format("%d", x)` is a thin wrapper over C `sprintf` and can only
ever emit an optional leading `-` followed by decimal digits, for *any*
finite integer `x` -- there is no way for a `%d` conversion to emit a
quote, `]==]`, `end`, `;`, or anything else that could close the template
early or open a new statement. Adding a *third* substitution point, or
changing either of these two from `%d` to `%s` or any other specifier, is
what would make this genuinely unsafe -- don't.
`aircraft-layer/tests/test_line_of_sight_hook_lua.py` asserts this file's
`SET_LOOK_TEMPLATE` literal contains exactly two `%d` conversions and no
other `%` specifier, as a mechanical guard against exactly that edit.

**The clamp feeding that splice is the actual safety property, and it
must be total**: `_safeClampInt` below explicitly tests for non-number
input, NaN (`x ~= x`, the standard Lua self-inequality test -- every
IEEE-754 comparison against NaN is false, so the idiomatic `math.max(lo,
math.min(hi, x))` clamp silently passes a NaN straight through) and
`math.huge`/`-math.huge` *before* any ordinary min/max comparison, then
rounds to the nearest integer. The whole decode-clamp-format-dostring_in
sequence for an inbound look-direction datagram is wrapped in `pcall`
(`_applyLookDirection`), so an unanticipated error leaves the previous
`PB_LOOK_HOUR`/`PB_LOOK_FOV_DEG` globals in place rather than silently
corrupting them -- never a half-applied update.

**`tonumber("nan")`/`tonumber("inf")` behaviour on DCS's own bundled Lua/
CRT is unverified** -- it is platform-dependent (C99 `strtod`-conformant
runtimes parse those strings case-insensitively; older MSVC CRT does
not). `_safeClampInt` is written to be correct under *either* behaviour:
if `tonumber` ever does produce a Lua NaN/Inf here, the explicit guards
above catch it before the clamp; if it instead returns `nil` (the string
failed to parse as a number at all), the `type(x) ~= "number"` check at
the top of `_safeClampInt` catches that case just as well. A debug print
of `tonumber("nan")`/`tonumber("inf")` from this Hook's own log line would
settle which path DCS takes.

**Where the look-direction state lives -- forced, not chosen**: a global
in the *mission-scripting* state (`PB_LOOK_HOUR`/`PB_LOOK_FOV_DEG`), not
the Hook's own Lua state and not `Export.lua`'s (a separate Lua state
entirely, with no shared globals and no access to `land.*`/`world.*`).
A mission-scripting-state global persists across repeated `dostring_in`
calls (the firing-events Hook's `PB_ACTIVE_FIRING_UNITS` relies on the
same).

**The inbound look-direction listener is this Hook's own UDP socket**
(bound `127.0.0.1` only -- same box as the collector, no new network
exposure), not `Export.lua`'s `try_open_command_socket`, which lives in a
different Lua state and could not reach the mission-scripting globals this
channel needs to set.

**Sim time is stamped INSIDE the scripting state via `timer.getTime()`,
never in the Hook via `DCS.getRealTime()`** -- same replay-determinism
reasoning as every other `dostring_in`-based feed in this codebase
(`petrobrain-mission-telemetry-hook.lua`'s own header).

**Heading/bearing geometry below (`Unit:getPosition()`'s `x` forward
vector, `atan2`-derived true heading) follows the standard DCS Mission
Scripting Engine convention documented across the DCS modding community
-- it is NOT independently live-verified.**

Wire format (this script -> collector), UDP, one JSON object per poll
(matches `aircraft-layer/src/schema/line_of_sight.py`):
    {"payload": "<units_in_bubble>|<units_in_wedge>|<sightlines_computed>|"
                "<hour_used>|<fov_half_deg_used>|<dcs_model_time_s>|<entries>",
     "bridge_call_ms": <float>}
`entries` is `"<unit_name>:<building_clear01>:<terrain_clear01>:<agl_m>;..."`.
`agl_m` is one more pcall'd `land.getHeight` per candidate --
`candidate_world_alt - terrain_height`, the same cost class this script
already pays per candidate (two engine calls above). Empty (`""`) when the
call failed, never a guessed value; a consumer parsing only the first three
fields of an entry is unaffected (the field is appended, never inserted).

Reuses DCS's own shipped JSON encoder (`Scripts\JSON.lua`) and LuaSocket's
`package.path`/`cpath` extension, mirroring every other Hook script here.

**Point probes.** A second inbound op, `probe_points`, on this file's
7797 listener (no new socket): `{"op":"probe_points","seq":n,"points":
[ [x,z], ... ]}`, at most `MAX_PROBE_POINTS` points. Clamped a second time here
(`_safeClampInt`, same total NaN/Inf-guarded clamp `_applyLookDirection`
uses) and applied via `SET_PROBES_TEMPLATE` -- a module-level constant with
**exactly `2 + 2*MAX_PROBE_POINTS` `%d` conversions and no other `%`
specifier**, the same safety argument as `SET_LOOK_TEMPLATE` above (every
finite integer `%d`-formats to only digits and an optional leading `-`),
checked by `aircraft-layer/tests/test_line_of_sight_hook_lua.py`.
Coalesced to at most one setter call per frame, same drain discipline as
the look-direction op (`pollInbound` below drains every op off one socket,
applying only the latest of each per frame).

The LOS chunk evaluates up to `PB_PROBE_N` points per poll, **after** the
ordinary candidate loop. A point is clear only when both the terrain
(`land.isVisible`) and the buildings (`SEGMENT`, as `buildingVerdict`)
leave the sightline open, so a place behind a house is not "seen empty".
Probes **fail closed, unlike `terrainVerdict`
above**: a failed `land.getHeight`, `land.isVisible` or building search on a probe
point emits an empty token ("unknown"), never a guessed `1`/`0` --
`terrainVerdict`'s own `true`-on-error is correct for a unit gate (missing
a real detection is the worse failure there) and wrong here (an
unanswered probe must never read as "place seen empty"). The probe
target point is `land.getHeight` at the queried (x, z) plus
`PROBE_TARGET_HEIGHT_M` (2.0, the same +2 m the unit sightlines use) --
**terrain at the queried point, never ownship's own altitude** (this
script has no notion of "whose point" it is; that no-omniscience
boundary is enforced body-layer side, by what it is willing to ask for).

The probes answer rides the *same* single-string `dostring_in` return as
the LOS payload (one bridged chunk, one round trip), separated by `"\1"`
(ASCII SOH) -- a control byte, not a printable character, so it cannot
collide with a mission-editor unit name the way a `;`/`:` edge case could
(a documented, accepted risk for those two). `pollAndSend` below splits on
this byte *before* building the JSON envelope, so `"payload"` on the wire
is the LOS string alone and `"probes"` rides as its own, independent,
optional key (`schema.line_of_sight` module docstring's "never as an
eighth pipe-delimited field") -- a collector that does not read the key
ignores it, and a Hook that sends none reads as "no check open," both
correct.

**Terrain points.** A third inbound op on this same 7797 listener,
`terrain_points`, a sibling of `probe_points`: `{"op":
"terrain_points","seq":n,"points": [ [x,z], ... ]}`, at most `MAX_TERRAIN_
POINTS` points, `land.getHeight` only (no `land.isVisible` -- this op asks
only "how high is the ground here", never a sightline). Same coalescing,
same fixed-shape `%d`-template splice (`SET_TERRAIN_TEMPLATE`), same
fail-closed posture as the probe answers: a failed or non-finite `land.
getHeight` answers an empty token ("unknown"), never `0` (a `0 m` reading
would silently read as low ground and suppress a climb). The answer rides
as its own `"terrain"` envelope key, `"<seq>|<i>:<h>;..."`, carried on a
*second* `"\2"`-delimited segment of the same `dostring_in` return (the
probes segment stays `"\1"`-delimited; `pollAndSend` splits on both in
order) -- no `"terrain"` key reads as "no grid this poll," the same
optional-key shape `probes` has.

**Gathering (WM-M12).** A fourth inbound op, `gather`, asks for raw
`land.getHeight` and `land.getSurfaceType` on runs of 100 m lattice points
for world-model's store. It is served in its own bounded bridge call and
answered as a separate `{"gather": ..., "bridge_call_ms": ...}` datagram to
the same collector port, naming the mission's theatre; see `GATHER_CODE`
below.

**Scenery (WM-M14).** A fifth inbound op, `scenery`, asks for the scenery
objects (DCS type name and x/z) inside one box, capped at
`MAX_SCENERY_OBJECTS`; a capped answer says "truncated" and world-model asks
smaller boxes. It shares the gather slot: one of the two bridge calls per
`GATHER_MIN_INTERVAL_S`, never in an LOS poll frame; see `SCENERY_CODE`.

**Roads and airbases (WM-M15).** A sixth op, `roads`, takes `gather`'s
lattice runs and answers `land.getClosestPointOnRoads` per point; a seventh,
`airbases`, answers `world.getAirbases()` raw (name, category, position,
runways), capped. Both share the gather slot; see `ROADS_CODE` and
`AIRBASES_CODE`.
--]]

log.write("PetrobrainLineOfSight", log.INFO, "Loading - Petrobrain line of sight")

package.path = package.path
    .. ";.\\LuaSocket\\?.lua;"
    .. ".\\Scripts\\?.lua;"
    .. ".\\Scripts\\UI\\?.lua;"
package.cpath = package.cpath .. ";.\\LuaSocket\\?.dll;"

local socket = require("socket")
local DCS = require("DCS")

local JSON = loadfile("Scripts\\JSON.lua")()

--: Loopback UDP port `collector.line_of_sight_receiver.DEFAULT_PORT`
--: listens on (outbound, this script -> collector) -- must match exactly.
--: A sixth, distinct loopback port from Export.lua's listener (7790), the
--: overlay Hook's listener (7792), Export.lua's inbound command listener
--: (7793), the F10 Hook's sender (7794), and the mission-telemetry Hook's
--: sender (7795).
local LOS_SEND_HOST = "127.0.0.1"
local LOS_SEND_PORT = 7796

--: This Hook's own inbound listener (collector -> this script, carrying
--: look-direction commands) -- `collector.command_sender.
--: LOOK_DIRECTION_DEFAULT_PORT`. A distinct loopback port. Bound
--: `"127.0.0.1"` only, never `"*"`.
local LOOK_DIRECTION_LISTEN_HOST = "127.0.0.1"
local LOOK_DIRECTION_LISTEN_PORT = 7797

--: 1 Hz -- same cadence every other `dostring_in`-based feed in this
--: codebase polls at.
local POLL_INTERVAL_S = 1.0

--: `perception.association.PLAYER_BUBBLE_RADIUS_M` -- the candidate bound
--: (not the query bound; the wedge filter inside LOS_CODE is what actually
--: scopes the engine work). **This is the only definition of the bubble**:
--: it is spliced into the bridged chunk as `BUBBLE_RADIUS_M` at module
--: load, the same way the cap is, so editing it here moves the bubble.
local PLAYER_BUBBLE_RADIUS_M = 10000.0

--: A blow-up guard, not a policy -- see file header. Sized at the
--: 260-degree (`fov_half_deg=130`, attention-capture) estimate (~124 units,
--: ~3.1 ms), not the 90-degree default, so widening the query cone (a pure
--: data change) does not also require raising this guard.
local MAX_SIGHTLINES_PER_CALL = 128

--: Look-direction vocabulary bounds. `fov_half_deg=180` is a full-circle
--: query and is legal only as the honest ceiling -- never the
--: fallback/default.
local HOUR_MIN = 0
local HOUR_MAX = 11
local FOV_MIN_DEG = 5
local FOV_MAX_DEG = 180

--: The default wedge when no look-direction command has arrived yet this
--: mission-scripting-state lifetime -- 12 o'clock, 90 degrees full width.
--: Arbitrary hour choice (nothing downstream treats "no directive yet" as
--: meaningful beyond "some wedge").
--: **Do NOT splice these into the chunk**, unlike `MAX_SIGHTLINES_PER_CALL`
--: and `PLAYER_BUBBLE_RADIUS_M` -- the duplication is deliberate. These two
--: are `_safeClampInt` fallbacks for a **bad inbound value**; the chunk's own
--: `or 0`/`or 45` cover a **different** case, *no directive yet this
--: mission*. They are equal by coincidence, not by construction, so splicing
--: would couple two unrelated decisions and make retuning one silently move
--: the other.
local HOUR_DEFAULT = 0
local FOV_DEFAULT_DEG = 45

--: Bounded drain per frame for the inbound look-direction socket -- a
--: pathological flood cannot stall a frame. Only the **last** datagram
--: drained this frame is ever applied (at most one `dostring_in` setter
--: call per frame, never one per queued datagram).
local MAX_LOOK_DIRECTION_DATAGRAMS_PER_FRAME = 20

--: A runtime-value splice -- see file header for the full safety argument.
--: Exactly two `%d` conversions, no other `%` specifier, ever.
local SET_LOOK_TEMPLATE = "PB_LOOK_HOUR=%d\nPB_LOOK_FOV_DEG=%d\nreturn \"ok\""

--: "Two open checks x three points". Matches
--: `schema.line_of_sight.MAX_PROBE_POINTS` exactly (collector-side
--: validation caps `points` at this length too) -- a mismatch here would
--: let the collector accept a shape this template then cannot carry.
local MAX_PROBE_POINTS = 6

--: `land.getHeight`/`land.isVisible`'s own target-point convention
--: everywhere else in this file (`unitAGL`/the sightline loop below):
--: terrain plus a vehicle's height, never ownship's own altitude.
local PROBE_TARGET_HEIGHT_M = 2.0

--: A second runtime-value splice into the mission-scripting state, same
--: safety argument as `SET_LOOK_TEMPLATE` above (file header): every
--: finite integer `%d`-formats to only an optional leading `-` and
--: decimal digits, so there is no way for any of these conversions to
--: close the template early or open a new statement. Exactly
--: `2 + 2*MAX_PROBE_POINTS` `%d` conversions (seq, N, then MAX_PROBE_
--: POINTS (x, z) pairs, flat) and no other `%` specifier --
--: `test_line_of_sight_hook_lua.py` asserts this mechanically, the same
--: guard `SET_LOOK_TEMPLATE` already has.
local SET_PROBES_TEMPLATE = "PB_PROBE_SEQ=%d\nPB_PROBE_N=%d\n"
    .. "PB_PROBE_X_1=%d\nPB_PROBE_Z_1=%d\n"
    .. "PB_PROBE_X_2=%d\nPB_PROBE_Z_2=%d\n"
    .. "PB_PROBE_X_3=%d\nPB_PROBE_Z_3=%d\n"
    .. "PB_PROBE_X_4=%d\nPB_PROBE_Z_4=%d\n"
    .. "PB_PROBE_X_5=%d\nPB_PROBE_Z_5=%d\n"
    .. "PB_PROBE_X_6=%d\nPB_PROBE_Z_6=%d\n"
    .. "return \"ok\""

--: The coordinate clamp for an inbound probe point -- `schema.
--: line_of_sight`'s own `MAX_PROBE_POINTS`/coordinate-bound docstring has
--: the matching collector-side figure (+-2,000,000 m, comfortably wider
--: than any DCS theatre's own map extent).
local PROBE_COORD_ABS_MAX = 2000000
local PROBE_SEQ_MAX = 2147483647


--: A sibling op on the same mechanism as `probe_points` above. Matches
--: `schema.line_of_sight.MAX_TERRAIN_POINTS` exactly (collector-side
--: validation caps `points` at this length too).
local MAX_WINGMAN_RAYS = 12
local WINGMAN_RAY_MAX_ID = 281474976710655 -- 2^48 - 1, exactly representable
local WINGMAN_RAY_COORD_MAX = 2000000
local pendingWingmanRays = nil
local lastWingmanRayId = nil

local MAX_TERRAIN_POINTS = 32

--: Same target-height convention as `PROBE_TARGET_HEIGHT_M`, but unused
--: by the terrain-height query itself (`land.getHeight` answers bare
--: ground height, no target offset) -- kept only so a probe-style
--: convention is not silently reinvented under a different name.

--: A third runtime-value splice into the mission-scripting state, same
--: safety argument as `SET_PROBES_TEMPLATE` above. Exactly
--: `2 + 2*MAX_TERRAIN_POINTS` `%d` conversions (seq, N, then MAX_
--: TERRAIN_POINTS (x, z) pairs, flat) and no other `%` specifier --
--: `test_line_of_sight_hook_lua.py` asserts this mechanically, the same
--: guard `SET_PROBES_TEMPLATE` already has.
local SET_TERRAIN_TEMPLATE = "PB_TERRAIN_SEQ=%d\nPB_TERRAIN_N=%d\n"
    .. "PB_TERRAIN_X_1=%d\nPB_TERRAIN_Z_1=%d\n"
    .. "PB_TERRAIN_X_2=%d\nPB_TERRAIN_Z_2=%d\n"
    .. "PB_TERRAIN_X_3=%d\nPB_TERRAIN_Z_3=%d\n"
    .. "PB_TERRAIN_X_4=%d\nPB_TERRAIN_Z_4=%d\n"
    .. "PB_TERRAIN_X_5=%d\nPB_TERRAIN_Z_5=%d\n"
    .. "PB_TERRAIN_X_6=%d\nPB_TERRAIN_Z_6=%d\n"
    .. "PB_TERRAIN_X_7=%d\nPB_TERRAIN_Z_7=%d\n"
    .. "PB_TERRAIN_X_8=%d\nPB_TERRAIN_Z_8=%d\n"
    .. "PB_TERRAIN_X_9=%d\nPB_TERRAIN_Z_9=%d\n"
    .. "PB_TERRAIN_X_10=%d\nPB_TERRAIN_Z_10=%d\n"
    .. "PB_TERRAIN_X_11=%d\nPB_TERRAIN_Z_11=%d\n"
    .. "PB_TERRAIN_X_12=%d\nPB_TERRAIN_Z_12=%d\n"
    .. "PB_TERRAIN_X_13=%d\nPB_TERRAIN_Z_13=%d\n"
    .. "PB_TERRAIN_X_14=%d\nPB_TERRAIN_Z_14=%d\n"
    .. "PB_TERRAIN_X_15=%d\nPB_TERRAIN_Z_15=%d\n"
    .. "PB_TERRAIN_X_16=%d\nPB_TERRAIN_Z_16=%d\n"
    .. "PB_TERRAIN_X_17=%d\nPB_TERRAIN_Z_17=%d\n"
    .. "PB_TERRAIN_X_18=%d\nPB_TERRAIN_Z_18=%d\n"
    .. "PB_TERRAIN_X_19=%d\nPB_TERRAIN_Z_19=%d\n"
    .. "PB_TERRAIN_X_20=%d\nPB_TERRAIN_Z_20=%d\n"
    .. "PB_TERRAIN_X_21=%d\nPB_TERRAIN_Z_21=%d\n"
    .. "PB_TERRAIN_X_22=%d\nPB_TERRAIN_Z_22=%d\n"
    .. "PB_TERRAIN_X_23=%d\nPB_TERRAIN_Z_23=%d\n"
    .. "PB_TERRAIN_X_24=%d\nPB_TERRAIN_Z_24=%d\n"
    .. "PB_TERRAIN_X_25=%d\nPB_TERRAIN_Z_25=%d\n"
    .. "PB_TERRAIN_X_26=%d\nPB_TERRAIN_Z_26=%d\n"
    .. "PB_TERRAIN_X_27=%d\nPB_TERRAIN_Z_27=%d\n"
    .. "PB_TERRAIN_X_28=%d\nPB_TERRAIN_Z_28=%d\n"
    .. "PB_TERRAIN_X_29=%d\nPB_TERRAIN_Z_29=%d\n"
    .. "PB_TERRAIN_X_30=%d\nPB_TERRAIN_Z_30=%d\n"
    .. "PB_TERRAIN_X_31=%d\nPB_TERRAIN_Z_31=%d\n"
    .. "PB_TERRAIN_X_32=%d\nPB_TERRAIN_Z_32=%d\n"
    .. "return \"ok\""

--: Same coordinate/seq bounds as the probe points above -- one grid,
--: one coordinate domain.
local TERRAIN_COORD_ABS_MAX = 2000000
local TERRAIN_SEQ_MAX = 2147483647

--: World data gathering (WM-M12, `plans/wm-m12/plan.md`): a fourth inbound
--: op, `{"op":"gather","seq":n,"runs":[[ix,iz0,n],...]}`, in 100 m lattice
--: indices. Bounds match `schema.gather` exactly. One request is served at
--: most once, in its own `dostring_in` call, never in a frame that ran the
--: LOS poll, and never sooner than `GATHER_MIN_INTERVAL_S` after the last
--: one: the frame-cost bound lives here, whatever the client asks.
local MAX_GATHER_RUNS = 32
local MAX_GATHER_POINTS = 256
local GATHER_LATTICE_STEP_M = 100
local GATHER_INDEX_ABS_MAX = 20000 -- x 100 m = the coordinate bound above
local GATHER_SEQ_MAX = 2147483647
local GATHER_MIN_INTERVAL_S = 0.25

--: Runtime-value splice, same safety argument as `SET_LOOK_TEMPLATE`: only
--: `%d` conversions (seq, run count, then MAX_GATHER_RUNS (ix, iz0, n)
--: triples), no other `%` specifier. `GATHER_CODE` is concatenated after
--: formatting, never passed through `string.format`.
local GATHER_PREFIX_TEMPLATE = "local seq=%d\nlocal nRuns=%d\nlocal runs={"
    .. string.rep("{%d,%d,%d},", MAX_GATHER_RUNS)
    .. "}\n"

--: Raw `land.getHeight` and `land.getSurfaceType` per lattice point, in
--: request order: `"<seq>|<theatre>|<h>,<s>;..."`. A failed or non-finite
--: answer is an empty token, never a guess. `<theatre>` is
--: `env.mission.theatre` read in the same call, letters, digits and `_`
--: only, at most 64, empty when unreadable: it names the terrain the
--: heights came from, so a mission switched after the request was planned
--: cannot pass for the planned theatre.
local GATHER_CODE = "local STEP = "
    .. string.format("%d", GATHER_LATTICE_STEP_M)
    .. "\n"
    .. [[
local out = {}
for r = 1, nRuns do
    local run = runs[r]
    local x = run[1] * STEP
    for k = 0, run[3] - 1 do
        local p = { x = x, y = (run[2] + k) * STEP }
        local okH, h = pcall(land.getHeight, p)
        local okS, s = pcall(land.getSurfaceType, p)
        local ht = ""
        if okH and type(h) == "number" and h == h and h ~= math.huge and h ~= -math.huge then
            ht = string.format("%.1f", h)
        end
        local st = ""
        if okS and type(s) == "number" and s == math.floor(s) then
            st = string.format("%d", s)
        end
        out[#out + 1] = ht .. "," .. st
    end
end
local theatre = ""
local okT, t = pcall(function() return env.mission.theatre end)
if okT and type(t) == "string" then
    theatre = string.sub((string.gsub(t, "[^%w_]", "")), 1, 64)
end
return tostring(seq) .. "|" .. theatre .. "|" .. table.concat(out, ";")
]]

--: Scenery search (WM-M14, `plans/wm-m14/plan.md`): a fifth inbound op,
--: `{"op":"scenery","seq":n,"x0":m,"y0":m,"z0":m,"x1":m,"y1":m,"z1":m}`,
--: integer metres: a `world.VolumeType.BOX` from its low to its high
--: corner (D5; unflown until the first gather flight -- if BOX returns no
--: scenery, go back to a sphere). Bounds match `schema.scenery` exactly.
--: Served in the gather slot above.
--: `MAX_SCENERY_OBJECTS` bounds one call's cost: P1 measured about 11 us per
--: object kept (`world-model/research/2026-12-28-wm-b21-p1-gather-probe.md`).
local MAX_SCENERY_OBJECTS = 500
local SCENERY_COORD_ABS_MAX = 2000000
local SCENERY_Y_MIN = -1000
local SCENERY_Y_MAX = 10000
local SCENERY_SIZE_MAX = 6000
local SCENERY_SEQ_MAX = 2147483647

--: Runtime-value splice, same safety argument as `GATHER_PREFIX_TEMPLATE`:
--: seven `%d` conversions, no other `%` specifier. `SCENERY_CODE` is
--: concatenated after formatting, never passed through `string.format`.
local SCENERY_PREFIX_TEMPLATE =
    "local seq=%d\nlocal x0=%d\nlocal y0=%d\nlocal z0=%d\nlocal x1=%d\nlocal y1=%d\nlocal z1=%d\n"

--: `"<seq>|<theatre>|<status>|<type>,...|<x>,<z>,<i>;..."`: status `0`
--: complete, `1` truncated at the cap (the handler returning false stops
--: the search, P1), `E` the search raised. Type names and theatre keep
--: letters, digits and `_` only, at most 64.
local SCENERY_CODE = string.format(
    "local MAX = %d\nlocal COORD_MAX = %d\n", MAX_SCENERY_OBJECTS, SCENERY_COORD_ABS_MAX
)
    .. [[
local function clean(value)
    if type(value) ~= "string" then return "" end
    return string.sub((string.gsub(value, "[^%w_]", "")), 1, 64)
end
local count, truncated = 0, false
local out, types, typeIx = {}, {}, {}
local vol = {
    id = world.VolumeType.BOX,
    params = { min = { x = x0, y = y0, z = z0 }, max = { x = x1, y = y1, z = z1 } },
}
local okS = pcall(world.searchObjects, Object.Category.SCENERY, vol, function(obj)
    if count >= MAX then
        truncated = true
        return false
    end
    count = count + 1
    local okP, p = pcall(function() return obj:getPoint() end)
    if not okP or type(p) ~= "table" or type(p.x) ~= "number" or type(p.z) ~= "number"
        or p.x ~= p.x or p.z ~= p.z or math.abs(p.x) > COORD_MAX or math.abs(p.z) > COORD_MAX then
        return true
    end
    local okT, t = pcall(function() return obj:getTypeName() end)
    local name = okT and clean(t) or ""
    local ix = typeIx[name]
    if ix == nil then
        types[#types + 1] = name
        ix = #types
        typeIx[name] = ix
    end
    out[#out + 1] = string.format("%.0f,%.0f,%d", p.x, p.z, ix)
    return true
end)
local okT, t = pcall(function() return env.mission.theatre end)
local theatre = okT and clean(t) or ""
if not okS then
    return tostring(seq) .. "|" .. theatre .. "|E||"
end
return tostring(seq) .. "|" .. theatre .. "|" .. (truncated and "1" or "0") .. "|"
    .. table.concat(types, ",") .. "|" .. table.concat(out, ";")
]]

--: Road snapping (WM-M15, `plans/wm-m15/plan.md`): a sixth inbound op,
--: `{"op":"roads","seq":n,"runs":[[ix,iz0,n],...]}`, the same lattice runs
--: and bounds as `gather` (`GATHER_PREFIX_TEMPLATE` splices it). Served in
--: the gather slot. P1 measured about 50 us a point
--: (`world-model/research/2026-12-28-wm-b21-p1-gather-probe.md`); world-model
--: sizes the runs to its 2 ms budget.
local ROADS_COORD_ABS_MAX = 2000000

--: `land.getClosestPointOnRoads('roads', x, z)` per lattice point, in
--: request order: `"<seq>|<theatre>|<x>,<z>;..."`, whole metres; `-` for a
--: failed or out-of-bounds answer, never a guess.
local ROADS_CODE = string.format(
    "local STEP = %d\nlocal COORD_MAX = %d\n", GATHER_LATTICE_STEP_M, ROADS_COORD_ABS_MAX
)
    .. [[
local out = {}
for r = 1, nRuns do
    local run = runs[r]
    local x = run[1] * STEP
    for k = 0, run[3] - 1 do
        local ok, rx, rz = pcall(land.getClosestPointOnRoads, "roads", x, (run[2] + k) * STEP)
        if ok and type(rx) == "table" then rx, rz = rx.x, rx.y end
        local token = "-"
        if ok and type(rx) == "number" and type(rz) == "number" and rx == rx and rz == rz
            and math.abs(rx) <= COORD_MAX and math.abs(rz) <= COORD_MAX then
            token = string.format("%.0f,%.0f", rx, rz)
        end
        out[#out + 1] = token
    end
end
local theatre = ""
local okT, t = pcall(function() return env.mission.theatre end)
if okT and type(t) == "string" then
    theatre = string.sub((string.gsub(t, "[^%w_]", "")), 1, 64)
end
return tostring(seq) .. "|" .. theatre .. "|" .. table.concat(out, ";")
]]

--: Airbases (WM-M15): a seventh inbound op, `{"op":"airbases","seq":n}`,
--: served in the gather slot. Raw: every airbase DCS lists, whatever its
--: category; world-model decides which are theatre data. The caps bound one
--: answer under one UDP datagram (P1: 225 bases on Syria, one 9 ms call).
local MAX_AIRBASES = 400
local MAX_RUNWAYS = 400
local AIRBASE_NAME_MAX = 48
local RUNWAY_NAME_MAX = 16
local AIRBASES_COORD_ABS_MAX = 2000000
local AIRBASES_SEQ_MAX = 2147483647

--: Runtime-value splice: one `%d` conversion (seq), no other `%` specifier.
local AIRBASES_PREFIX_TEMPLATE = "local seq=%d\n"

--: `"<seq>|<theatre>|<status>|<name>,<category>,<x>,<z>;...|<base>,<name>,
--: <course>,<length>,<width>,<x>,<z>;..."`: status `0` complete, `1` capped,
--: `E` `getAirbases` raised. `<base>` is the 1-based index of the runway's
--: airbase in the list; `<course>` is `getRunways`' own value in radians.
--: Names keep printable ASCII without `|;,"\`; category `-1` when unreadable.
local AIRBASES_CODE = string.format(
    "local MAX_BASES = %d\nlocal MAX_RUNWAYS = %d\nlocal NAME_MAX = %d\nlocal RW_NAME_MAX = %d\nlocal COORD_MAX = %d\n",
    MAX_AIRBASES, MAX_RUNWAYS, AIRBASE_NAME_MAX, RUNWAY_NAME_MAX, AIRBASES_COORD_ABS_MAX
)
    .. [[
local function label(value, max)
    if type(value) == "number" then value = tostring(value) end
    if type(value) ~= "string" then return "" end
    value = string.gsub(value, "[^ -~]", "")
    value = string.gsub(value, '[|;,"\\]', "")
    return string.sub(value, 1, max)
end
local function coord(v)
    return type(v) == "number" and v == v and math.abs(v) <= COORD_MAX
end
local function within(v, lo, hi)
    return type(v) == "number" and v == v and v >= lo and v <= hi
end
local okT, t = pcall(function() return env.mission.theatre end)
local theatre = ""
if okT and type(t) == "string" then
    theatre = string.sub((string.gsub(t, "[^%w_]", "")), 1, 64)
end
local ok, list = pcall(world.getAirbases)
if not ok or type(list) ~= "table" then
    return tostring(seq) .. "|" .. theatre .. "|E||"
end
local bases, runways, capped = {}, {}, false
for _, ab in ipairs(list) do
    if #bases >= MAX_BASES then
        capped = true
        break
    end
    local okP, p = pcall(function() return ab:getPoint() end)
    if okP and type(p) == "table" and coord(p.x) and coord(p.z) then
        local okN, name = pcall(function() return ab:getName() end)
        local okD, d = pcall(function() return ab:getDesc() end)
        local cat = -1
        if okD and type(d) == "table" and within(d.category, 0, 9) and d.category == math.floor(d.category) then
            cat = d.category
        end
        bases[#bases + 1] = string.format("%s,%d,%.0f,%.0f", label(okN and name, NAME_MAX), cat, p.x, p.z)
        local okR, rws = pcall(function() return ab:getRunways() end)
        if okR and type(rws) == "table" then
            for _, rw in ipairs(rws) do
                if #runways >= MAX_RUNWAYS then
                    capped = true
                    break
                end
                if type(rw) == "table" and type(rw.position) == "table"
                    and coord(rw.position.x) and coord(rw.position.z)
                    and within(rw.course, -7, 7) and within(rw.length, 0, 10000)
                    and within(rw.width, 0, 1000) then
                    runways[#runways + 1] = string.format(
                        "%d,%s,%.4f,%.0f,%.0f,%.0f,%.0f", #bases, label(rw.Name, RW_NAME_MAX),
                        rw.course, rw.length, rw.width, rw.position.x, rw.position.z
                    )
                end
            end
        end
    end
end
return tostring(seq) .. "|" .. theatre .. "|" .. (capped and "1" or "0") .. "|"
    .. table.concat(bases, ";") .. "|" .. table.concat(runways, ";")
]]

--: Enumerates every live unit **and every static object** across all
--: three coalition sides within
--: `PLAYER_BUBBLE_RADIUS_M` of ownship's own true position, filters those
--: down to the ones inside the currently-commanded look-direction wedge
--: (`PB_LOOK_HOUR`/`PB_LOOK_FOV_DEG`, defaulting per `HOUR_DEFAULT`/
--: `FOV_DEFAULT_DEG` when unset), sorts the wedge survivors nearest-first
--: (load-bearing: the cap therefore truncates the *far* candidates),
--: caps at `MAX_SIGHTLINES` (spliced from `MAX_SIGHTLINES_PER_CALL` at
--: module load -- the chunk cannot see this file's `local`s), and for
--: each capped object runs both
--: the building (`SEGMENT`) and terrain (`isVisible`) sightline tests
--: true-position-to-true-position (never a believed position).
--: `timer.getTime()` is read once and stamped into the returned string,
--: for the same replay-determinism reason every other feed here uses it
--: instead of `DCS.getRealTime()`.
--:
--: Ownship identity/heading: `world.getPlayer()`, the same call the LOS
--: probes used live (`petrobrain-segment-los-probe-hook.lua`,
--: `petrobrain-elevation-cost-probe-hook.lua`). Heading is derived from
--: `Unit:getPosition()`'s forward (`x`) vector via `atan2` -- the standard
--: DCS Mission Scripting Engine convention; **not independently
--: live-verified** (file header).
--: Load-time splice of this file's own constants into the bridged chunk, so
--: each has exactly one definition (see the file header's "spliced into the
--: bridged chunk" note for why this is not the `SET_LOOK_TEMPLATE` class of
--: splice). Note the two conversions differ on purpose:
--: `MAX_SIGHTLINES_PER_CALL` is an integer count and `%d` is exact for it,
--: while `PLAYER_BUBBLE_RADIUS_M` is a **float** -- `%d` on it is wrong (it
--: would silently truncate the moment anyone writes a non-integral radius),
--: and `%.14g`/`tostring` are not guaranteed to round-trip an IEEE-754
--: double. `%.17g` is the shortest width that always does for any *finite*
--: value, so the spliced text is numerically identical to the constant
--: for any finite value assigned to it, not just for a round 10000.0 --
--: NOT for `math.huge`/`-math.huge`/NaN, which `%.17g` renders as
--: `inf`/`-inf`/`nan`, none of which are valid Lua numeral syntax, so the
--: chunk would fail to compile and every poll would return an error.
--: `PLAYER_BUBBLE_RADIUS_M` is a numeric literal assigned once and never
--: reassigned, so this is not reachable; it is the same finiteness this
--: file's own `_safeClampInt` NaN/infinity guards enforce on every
--: *inbound* value, not asserted on this one load-time constant.
local LOS_CODE = "local MAX_SIGHTLINES = "
    .. string.format("%d", MAX_SIGHTLINES_PER_CALL)
    .. "\nlocal BUBBLE_RADIUS_M = "
    .. string.format("%.17g", PLAYER_BUBBLE_RADIUS_M)
    .. "\nlocal MAX_PROBES = "
    .. string.format("%d", MAX_PROBE_POINTS)
    .. "\nlocal MAX_TERRAIN = "
    .. string.format("%d", MAX_TERRAIN_POINTS)
    .. "\n"
    .. [[
local hour = PB_LOOK_HOUR or 0
local fovHalfDeg = PB_LOOK_FOV_DEG or 45

local okP, player = pcall(world.getPlayer)
if not okP or player == nil then
    return "ERR|world.getPlayer unavailable"
end
local okPos, pos = pcall(function() return player:getPosition() end)
if not okPos or pos == nil then
    return "ERR|getPosition failed"
end
local ox, oy, oz = pos.p.x, pos.p.y, pos.p.z
local headingRad = math.atan2(pos.x.z, pos.x.x)
local headingDeg = headingRad * 180.0 / math.pi
if headingDeg < 0 then headingDeg = headingDeg + 360.0 end

-- The commanded wedge's own centre, body-relative, matching
-- `perception.gaze._gaze_for_clock_hour`'s exact convention (12 = 0,
-- positive clockwise): `((hour % 12) * 30 + 180) % 360 - 180`.
local centerAzimuthDeg = ((hour % 12) * 30 + 180) % 360 - 180

local function wrapSigned180(deg)
    local wrapped = deg % 360
    if wrapped > 180 then wrapped = wrapped - 360 end
    return wrapped
end

-- Ownship exclusion anchors, resolved once. The id is the primary test;
-- the name is the backstop, so a failed `player:getID()` alone does not
-- let ownship through as a candidate.
-- It is a backstop, not a guarantee: if **both** resolutions fail the unit
-- loop's id test admits and `considerCandidate`'s name test is a no-op, so
-- ownship gets a verdict keyed by its own name. That case is reported as
-- `ownship_unidentified=1` on the scan line below rather than fixed by
-- returning an error -- an `ERR|` would drop the whole poll for every
-- object, and body-layer's join is driven by the live object list, so a
-- self-keyed verdict is near-certainly never consulted. It rides the
-- existing line rather than logging its own, because the chunk is rebuilt
-- per poll and so has no way to log "once" without a new mission-state
-- global; at 1 Hz a dedicated warning would be pure noise.
-- Statics cannot be ownship, so neither test runs there.
local playerId = nil
local okPid, pid = pcall(function() return player:getID() end)
if okPid then playerId = pid end
local playerName = nil
local okPn, pn = pcall(function() return player:getName() end)
if okPn then playerName = pn end

local okSides, sides = pcall(function()
    return { coalition.side.NEUTRAL, coalition.side.RED, coalition.side.BLUE }
end)
if not okSides or sides == nil then
    return "ERR|coalition.side unavailable"
end

local candidates = {}
local objectsInBubble = 0
local objectsInWedge = 0
local staticsInBubble = 0
local staticsInWedge = 0
local staticEnumFailures = 0
-- The unit side's counterpart to `staticEnumFailures`, and required for the
-- same reason: every enumeration call below is `pcall`'d, so a failure
-- degrades to *fewer candidates* rather than a lost poll -- but fewer
-- candidates understates the cap pressure, so a failure that is not counted
-- reads as good news. The unit side has exactly four `pcall`'d enumeration
-- sites: `coalition.getGroups` (per side), `grp:getUnits()` (per group),
-- `unit:isExist()` and `unit:getID()` (per unit). Only the first is counted
-- here -- it is the one whose failure loses a whole side, and it is the one
-- granularity that stays comparable to `staticEnumFailures` (also per side,
-- max 3). A fifth call added below needs either a bump here or its own
-- counter; do not leave it silent.
--
-- **Comparability is why this counter looks like the statics one; it is not
-- why the other three sites need none.** Those reasons are specific (keep
-- them here, because "it mirrors the other counter" would license dropping
-- this one the moment the shapes diverge):
--   * `unit:getID()` **fails open** -- the admit test is `(not okI) or
--     playerId == nil or uid ~= playerId`, so a failure over-admits (the
--     ownship hole, reported as `ownship_unidentified`) and can never *drop*
--     a candidate. Nothing to count.
--   * `grp:getUnits()` / `unit:isExist()` can only lose **already-dead**
--     objects: the chunk runs synchronously inside one `net.dostring_in` with
--     no yield between `coalition.getGroups` returning and these calls, so
--     nothing enumerated can die mid-loop. A group erroring on `getUnits()`
--     was already invalid when `getGroups` handed it over, and a dead group
--     has no live units whether it errors or returns `{}`.
--   * a systematic unit-side fault is already visible for free on the same
--     line: `objects_in_bubble` would collapse to the statics population,
--     i.e. `statics_in_bubble == objects_in_bubble`.
-- `coalition.getGroups` is the exception on every count: a real per-side
-- failure mode, it loses a whole side, and it is **not** inferable from the
-- other fields, because a side with genuinely no units is legitimate.
local unitEnumFailures = 0

-- A `;` in a mission-author-chosen name cannot survive the wire: the
-- entries field is `;`-joined (`aircraft-layer/src/schema/line_of_sight.
-- py`'s own `entries` format) and the parser (`_parse_entry`) raises on a
-- fragment that does not rsplit cleanly, dropping every verdict in the
-- poll -- not just this one object's. Counted for the same reason
-- `staticEnumFailures`/`unitEnumFailures` are: a drop that is not counted
-- reads as "nothing to report" rather than "one object lost its verdict
-- every poll it stays in the wedge". `:` and `|` are left alone --
-- `_parse_entry` handles `:` by design (`rsplit(":", 2)`) and `|` lands
-- harmlessly inside the entries field (`from_wire`'s `maxsplit=6`) --
-- rejecting either would drop real objects for no gain.
local nameRejects = 0

-- THE single bubble/wedge/name filter, shared by both populations so they
-- cannot drift apart (a static must be treated exactly as a unit is).
-- Declared *below* every local it closes over -- Lua has no hoisting, and
-- a name used above its `local` compiles as a global that is nil at call
-- time (`aircraft-layer/CLAUDE.md`).
local function considerCandidate(obj, isStatic)
    local okUP, up = pcall(function() return obj:getPoint() end)
    if not okUP or up == nil then return end
    local dx, dz = up.x - ox, up.z - oz
    local rangeM = math.sqrt(dx * dx + dz * dz)
    if rangeM > BUBBLE_RADIUS_M then return end
    local okName, name = pcall(function() return obj:getName() end)
    if not okName or type(name) ~= "string" or name == "" then return end
    if string.find(name, ";", 1, true) then
        nameRejects = nameRejects + 1
        return
    end
    if playerName ~= nil and name == playerName then return end
    objectsInBubble = objectsInBubble + 1
    if isStatic then staticsInBubble = staticsInBubble + 1 end
    local trueBearingDeg = math.atan2(dz, dx) * 180.0 / math.pi
    if trueBearingDeg < 0 then trueBearingDeg = trueBearingDeg + 360.0 end
    local bodyBearingDeg = wrapSigned180(trueBearingDeg - headingDeg)
    local delta = wrapSigned180(bodyBearingDeg - centerAzimuthDeg)
    if delta < 0 then delta = -delta end
    if delta > fovHalfDeg then return end
    objectsInWedge = objectsInWedge + 1
    if isStatic then staticsInWedge = staticsInWedge + 1 end
    candidates[#candidates + 1] = {
        name = name,
        x = up.x, y = up.y, z = up.z,
        rangeM = rangeM,
    }
end

for _, coa in pairs(sides) do
    local okG, groups = pcall(coalition.getGroups, coa)
    if okG and groups ~= nil then
        for _, grp in ipairs(groups) do
            local okU, units = pcall(function() return grp:getUnits() end)
            if okU and units ~= nil then
                for _, unit in ipairs(units) do
                    local okE, exists = pcall(function() return unit:isExist() end)
                    if okE and exists then
                        local okI, uid = pcall(function() return unit:getID() end)
                        if (not okI) or playerId == nil or uid ~= playerId then
                            considerCandidate(unit, false)
                        end
                    end
                end
            end
        end
    else
        unitEnumFailures = unitEnumFailures + 1
    end
end

-- Static objects: placed without AI or waypoints, NOT scenery -- 278 of
-- 404 objects (68.8%) in the measured mission, including eight ZSU-23-4
-- Shilkas. Same three sides, same `considerCandidate` filter, same
-- `candidates` list, same wire shape. `isExist` is treated as advisory
-- here: if the call itself fails on a `StaticObject` the object is still
-- considered, since dropping a live Shilka is worse than carrying a dead
-- one (a dead one's verdict is simply never joined on the body-layer
-- side).
for _, coa in pairs(sides) do
    local okS, statics = pcall(coalition.getStaticObjects, coa)
    if okS and statics ~= nil then
        for _, st in ipairs(statics) do
            local okE, exists = pcall(function() return st:isExist() end)
            if (not okE) or exists then
                considerCandidate(st, true)
            end
        end
    else
        staticEnumFailures = staticEnumFailures + 1
    end
end

-- The firing-units sort key (file header): read once, outside the
-- comparator, so the lookup cost is O(1) per candidate rather than per
-- comparison. `PB_ACTIVE_FIRING_UNITS` is a global in this same
-- mission-scripting state, maintained in real time by
-- `petrobrain-firing-events-hook.lua`'s own event handler -- `or {}` makes
-- this a true no-op when that Hook script is not loaded or has not yet
-- seen an event this mission.
local firingUnits = PB_ACTIVE_FIRING_UNITS or {}
table.sort(candidates, function(a, b)
    local aFiring = firingUnits[a.name] ~= nil
    local bFiring = firingUnits[b.name] ~= nil
    if aFiring ~= bFiring then
        return aFiring
    end
    return a.rangeM < b.rangeM
end)

local function buildingVerdict(fromPoint, toPoint, strict)
    local hit = false
    local ok = pcall(function()
        world.searchObjects(Object.Category.SCENERY,
            { id = world.VolumeType.SEGMENT,
              params = { from = fromPoint, to = toPoint } },
            function(_obj)
                hit = true
                return false
            end)
    end)
    if ok then return not hit end
    if strict and hit then return false end
    return nil
end

local function terrainVerdict(fromPoint, toPoint, strict)
    local ok, visible = pcall(land.isVisible, fromPoint, toPoint)
    if not ok or (strict and type(visible) ~= "boolean") then return nil end
    return visible == true
end

-- The helicopter landed/hovering-low rule's one building block. DCS's
-- `land.getHeight` 2D-point convention carries the world z/north-south
-- coordinate in the `y` field -- the same convention `land.isVisible`
-- above uses for its 3D points, documented at the AGL call site
-- specifically because it is easy to mis-key. `nil` (never a guessed
-- value) when the pcall fails.
local function unitAGL(c)
    local ok, terrainHeight = pcall(land.getHeight, { x = c.x, y = c.z })
    if not ok or terrainHeight == nil then return nil end
    return c.y - terrainHeight
end

local parts = {}
local sightlinesComputed = 0
local observerPoint = { x = ox, y = oy + 2.0, z = oz }

for i = 1, #candidates do
    if sightlinesComputed >= MAX_SIGHTLINES then break end
    local c = candidates[i]
    local targetPoint = { x = c.x, y = c.y + 2.0, z = c.z }
    local bClear = buildingVerdict(observerPoint, targetPoint) ~= false
    local tClear = terrainVerdict(observerPoint, targetPoint) ~= false
    local agl = unitAGL(c)
    sightlinesComputed = sightlinesComputed + 1
    parts[#parts + 1] = c.name .. ":" .. (bClear and "1" or "0") .. ":" .. (tClear and "1" or "0")
        .. ":" .. (agl ~= nil and tostring(agl) or "")
end

-- Up to `PB_PROBE_N` terrain-point probes, evaluated after the unit loop,
-- never pre-ANDed with the unit sightlines above. Reads the
-- mission-scripting globals `_applyProbePoints` (below) writes.
-- `PB_PROBE_N`/`PB_PROBE_SEQ` default to 0 when no probe command has ever
-- arrived this mission-scripting-state lifetime (mirrors `PB_LOOK_HOUR`'s
-- own `or 0` read pattern).
-- `MAX_PROBES` (not `MAX_PROBE_POINTS`) -- this chunk runs in a different
-- Lua state via `net.dostring_in` and cannot see the outer file's own
-- `local`s, so the clamp bound is spliced in at module load exactly like
-- `MAX_SIGHTLINES`/`BUBBLE_RADIUS_M` above (file header's "load-time
-- splice" note). The target-point height below is the literal `2.0`, not
-- a spliced `PROBE_TARGET_HEIGHT_M`, for the same reason -- matching the
-- `+ 2.0` convention this file's own unit-sightline loop above uses
-- rather than adding a third splice for one fixed number.
local probeSeq = PB_PROBE_SEQ or 0
local probeN = PB_PROBE_N or 0
if probeN > MAX_PROBES then probeN = MAX_PROBES end
local probeParts = {}
for i = 1, probeN do
    local px = _G["PB_PROBE_X_" .. tostring(i)]
    local pz = _G["PB_PROBE_Z_" .. tostring(i)]
    local clearToken = ""
    if type(px) == "number" and type(pz) == "number" then
        local okH, groundH = pcall(land.getHeight, { x = px, y = pz })
        if okH and groundH ~= nil then
            local probeTarget = { x = px, y = groundH + 2.0, z = pz }
            -- Fail closed, unlike `terrainVerdict` above: an empty token
            -- ("unknown") on any failure, never a guessed "1"/"0" --
            -- E11/E5, see file header's "Point probes" section.
            local okV, visible = pcall(land.isVisible, observerPoint, probeTarget)
            if okV and not visible then
                clearToken = "0"
            elseif okV then
                local bClear = buildingVerdict(observerPoint, probeTarget, true)
                if bClear ~= nil then
                    clearToken = bClear and "1" or "0"
                end
            end
        end
    end
    probeParts[#probeParts + 1] = tostring(i - 1) .. ":" .. clearToken
end
-- `N == 0` ("N = 0 clears") means no check is open -- an empty string
-- here, never `"<seq>|"` with zero entries, so the Hook side
-- (`pollAndSend`) and the schema side (`ProbeAnswers.from_wire`'s
-- `if probes_raw:` guard) agree on exactly one "nothing to report" shape.
local probesPayload = probeN > 0
    and (tostring(probeSeq) .. "|" .. table.concat(probeParts, ";"))
    or ""

-- Up to `PB_TERRAIN_N` terrain-height points, evaluated after the probe
-- loop. Reads the mission-scripting globals `_applyTerrainPoints` (below)
-- writes. `PB_TERRAIN_N`/`PB_TERRAIN_SEQ` default to 0 when no terrain
-- command has ever arrived this mission-scripting-state lifetime, same
-- `or 0` pattern as `PB_PROBE_N` above. `land.getHeight` only -- no
-- `land.isVisible`, this op asks only "how high is the ground here".
local terrainSeq = PB_TERRAIN_SEQ or 0
local terrainN = PB_TERRAIN_N or 0
if terrainN > MAX_TERRAIN then terrainN = MAX_TERRAIN end
local terrainParts = {}
for i = 1, terrainN do
    local px = _G["PB_TERRAIN_X_" .. tostring(i)]
    local pz = _G["PB_TERRAIN_Z_" .. tostring(i)]
    local heightToken = ""
    if type(px) == "number" and type(pz) == "number" then
        local okH, groundH = pcall(land.getHeight, { x = px, y = pz })
        -- Fail closed, same posture as the probe loop above: a missing
        -- point ("unknown"), never a guessed `0` -- a `0 m` reading
        -- would read as low ground and suppress a climb (E11/E5's own
        -- reasoning, extended to a height rather than a clear flag).
        -- `groundH == groundH` rejects a NaN the pcall itself returned
        -- successfully (the standing non-finite rule).
        if okH and type(groundH) == "number" and groundH == groundH then
            heightToken = tostring(groundH)
        end
    end
    terrainParts[#terrainParts + 1] = tostring(i - 1) .. ":" .. heightToken
end
-- `N == 0` means no grid is open -- same "empty string, never `<seq>|`
-- with zero entries" shape as `probesPayload` above.
local terrainPayload = terrainN > 0
    and (tostring(terrainSeq) .. "|" .. table.concat(terrainParts, ";"))
    or ""

-- The units-vs-statics breakdown cannot cross the `dostring_in` boundary
-- (one scalar return, and the wire format is fixed by
-- `aircraft-layer/src/schema/line_of_sight.py`), so it goes to `dcs.log`
-- directly from the scripting state instead. The two failure counters are
-- the point of this line: without `static_enum_failures`, a
-- `coalition.getStaticObjects` that fails on every side looks exactly like
-- unit-only enumeration, and nobody would know statics were missing; without
-- `unit_enum_failures` a `coalition.getGroups` failure is invisible in
-- exactly the direction that makes `cap_hit=0` look like good news. Both
-- are per side, so both top out at 3.
-- `env` is guarded and the whole call pcall'd -- a logging failure must
-- never take the poll (or the mission) with it.
pcall(function()
    if env ~= nil and env.info ~= nil then
        env.info("PetrobrainLineOfSight scan"
            .. " objects_in_bubble=" .. tostring(objectsInBubble)
            .. " statics_in_bubble=" .. tostring(staticsInBubble)
            .. " objects_in_wedge=" .. tostring(objectsInWedge)
            .. " statics_in_wedge=" .. tostring(staticsInWedge)
            .. " candidates=" .. tostring(#candidates)
            .. " sightlines_computed=" .. tostring(sightlinesComputed)
            .. " max_sightlines=" .. tostring(MAX_SIGHTLINES)
            .. " cap_hit=" .. ((sightlinesComputed < #candidates) and "1" or "0")
            .. " static_enum_failures=" .. tostring(staticEnumFailures)
            .. " unit_enum_failures=" .. tostring(unitEnumFailures)
            .. " name_rejects=" .. tostring(nameRejects)
            .. " ownship_unidentified="
            .. ((playerId == nil and playerName == nil) and "1" or "0"))
    end
end)

-- Each bounded batch is passed as locals for this one bridge invocation.
local wingmanPayload = ""
if wingmanRays ~= nil then
    local answers = {}
    for i = 1, #wingmanRays do
        local ray = wingmanRays[i]
        local fromPoint = { x = ray[1], z = ray[2], y = ray[3] + 2.0 }
        local toPoint = { x = ray[4], z = ray[5], y = ray[6] + 2.0 }
        local building = buildingVerdict(fromPoint, toPoint, true)
        local terrain = terrainVerdict(fromPoint, toPoint, true)
        if building == false or terrain == false then
            answers[i] = "0"
        elseif building == true and terrain == true then
            answers[i] = "1"
        else
            answers[i] = "?"
        end
    end
    wingmanPayload = string.format("%.0f", wingmanRayId) .. "|" .. table.concat(answers)
    -- Weather only narrows the modeled flare observation. Keep geometric
    -- ray verdicts usable even if the simulator does not answer this query.
    local ok, thickness, visibility = pcall(function()
        return world.weather.getFogThickness(), world.weather.getFogVisibilityDistance()
    end)
    if ok and type(thickness) == "number" and thickness > 0 and thickness < math.huge
        and type(visibility) == "number" and visibility >= 0 and visibility <= 2000000 then
        wingmanPayload = wingmanPayload .. "|" .. string.format("%.3f", visibility)
    end
end

return tostring(objectsInBubble) .. "|" .. tostring(objectsInWedge) .. "|"
    .. tostring(sightlinesComputed) .. "|" .. tostring(hour) .. "|"
    .. tostring(fovHalfDeg) .. "|" .. tostring(timer.getTime()) .. "|"
    .. table.concat(parts, ";")
    .. "\1" .. probesPayload .. "\2" .. terrainPayload .. "\3" .. wingmanPayload
]]

local petrobrainLineOfSight = {}

local simulationRunning = false
local nextPollAt = 0
local sendSocket = nil
local listenSocket = nil
local pendingGather = nil
local pendingScenery = nil
local pendingRoads = nil
local pendingAirbases = nil
local nextGatherAt = 0
local lastSentHour = nil
local lastSentFovHalfDeg = nil

local function logi(message)
    log.write("PetrobrainLineOfSight", log.INFO, message)
end

-- Mirrors every other Hook script's own `dostring_in` wrapper exactly.
local function dostring(state, code)
    local callOk, result, success = pcall(net.dostring_in, state, code)
    if not callOk then
        return false, "raised: " .. tostring(result)
    end
    return success ~= false, result
end

--: Total, NaN/Inf-guarded integer clamp -- see file header for the full
--: reasoning. Never relies on `math.min`/`math.max` alone, since those
--: silently pass a NaN straight through (every IEEE-754 comparison against
--: NaN is false). Always returns an integer in `[minValue, maxValue]`: a
--: non-number, NaN, or either infinity resolves to `defaultValue`
--: (mid-range default, itself required to be in range by every call
--: site below) or the matching boundary for +-infinity respectively,
--: never a pass-through of the bad value.
local function _safeClampInt(value, minValue, maxValue, defaultValue)
    if type(value) ~= "number" then
        return defaultValue
    end
    if value ~= value then -- NaN: the standard Lua self-inequality test
        return defaultValue
    end
    if value == math.huge then
        return maxValue
    end
    if value == -math.huge then
        return minValue
    end
    local clamped = value
    if clamped < minValue then
        clamped = minValue
    elseif clamped > maxValue then
        clamped = maxValue
    end
    return math.floor(clamped + 0.5)
end

--: Decodes one look-direction datagram body, clamps both fields, and
--: issues exactly one coalesced `dostring_in` setter call -- wrapped in
--: `pcall` end-to-end (no error path leaves a stale value silently in
--: place: on any failure here, the previous `PB_LOOK_HOUR`/`PB_LOOK_FOV_DEG`
--: globals are simply left untouched, which is the correct degradation --
--: a wrong/stale wedge costs coverage, never correctness).
--: Only pushes when the resolved pair differs from the last one actually
--: sent ("pushed on change"), plus unconditionally on `onSimulationStart`
--: (`lastSentHour`/`lastSentFovHalfDeg` reset there).
local function _applyLookDirection(decoded)
    local hourRaw = decoded.hour
    local fovRaw = decoded.fov_half_deg
    local hour = _safeClampInt(hourRaw, HOUR_MIN, HOUR_MAX, HOUR_DEFAULT)
    local fovHalfDeg = _safeClampInt(fovRaw, FOV_MIN_DEG, FOV_MAX_DEG, FOV_DEFAULT_DEG)

    if hour == lastSentHour and fovHalfDeg == lastSentFovHalfDeg then
        return
    end

    local snippet = string.format(SET_LOOK_TEMPLATE, hour, fovHalfDeg)
    local ok, result = dostring("scripting", snippet)
    if ok then
        lastSentHour = hour
        lastSentFovHalfDeg = fovHalfDeg
        logi("look direction set: hour=" .. tostring(hour) .. " fov_half_deg=" .. tostring(fovHalfDeg))
    else
        logi("look direction set failed: " .. tostring(result))
    end
end

--: Clamps and applies one `probe_points` datagram
--: (`{"op":"probe_points","seq":n,"points":[[x,z],...]}`), same
--: end-to-end-`pcall`'d, "no error path leaves a stale value silently in
--: place" posture as `_applyLookDirection`. `N` is clamped to
--: `MAX_PROBE_POINTS`; unused point slots are zeroed (the LOS chunk only
--: ever reads indices `1..N`, so a zeroed-but-unread slot is never a wrong
--: answer, only an unread one).
local function _applyProbePoints(decoded)
    local pointsRaw = decoded.points
    local n = 0
    if type(pointsRaw) == "table" then
        n = #pointsRaw
    end
    if n > MAX_PROBE_POINTS then n = MAX_PROBE_POINTS end

    local args = {}
    args[1] = _safeClampInt(decoded.seq, 0, PROBE_SEQ_MAX, 0)
    args[2] = n
    for i = 1, MAX_PROBE_POINTS do
        local px, pz = 0, 0
        if i <= n then
            local point = pointsRaw[i]
            if type(point) == "table" then
                px = _safeClampInt(point[1], -PROBE_COORD_ABS_MAX, PROBE_COORD_ABS_MAX, 0)
                pz = _safeClampInt(point[2], -PROBE_COORD_ABS_MAX, PROBE_COORD_ABS_MAX, 0)
            end
        end
        args[#args + 1] = px
        args[#args + 1] = pz
    end

    local snippet = string.format(SET_PROBES_TEMPLATE, unpack(args))
    local ok, result = dostring("scripting", snippet)
    if ok then
        logi("probe points set: seq=" .. tostring(args[1]) .. " n=" .. tostring(n))
    else
        logi("probe points set failed: " .. tostring(result))
    end
end

--: Clamps and applies one `terrain_points` datagram, same shape and same
--: "no error path leaves a stale value silently in place" posture as
--: `_applyProbePoints` above.
local function _applyTerrainPoints(decoded)
    local pointsRaw = decoded.points
    local n = 0
    if type(pointsRaw) == "table" then
        n = #pointsRaw
    end
    if n > MAX_TERRAIN_POINTS then n = MAX_TERRAIN_POINTS end

    local args = {}
    args[1] = _safeClampInt(decoded.seq, 0, TERRAIN_SEQ_MAX, 0)
    args[2] = n
    for i = 1, MAX_TERRAIN_POINTS do
        local px, pz = 0, 0
        if i <= n then
            local point = pointsRaw[i]
            if type(point) == "table" then
                px = _safeClampInt(point[1], -TERRAIN_COORD_ABS_MAX, TERRAIN_COORD_ABS_MAX, 0)
                pz = _safeClampInt(point[2], -TERRAIN_COORD_ABS_MAX, TERRAIN_COORD_ABS_MAX, 0)
            end
        end
        args[#args + 1] = px
        args[#args + 1] = pz
    end

    local snippet = string.format(SET_TERRAIN_TEMPLATE, unpack(args))
    local ok, result = dostring("scripting", snippet)
    if ok then
        logi("terrain points set: seq=" .. tostring(args[1]) .. " n=" .. tostring(n))
    else
        logi("terrain points set failed: " .. tostring(result))
    end
end

--: Drains up to `MAX_LOOK_DIRECTION_DATAGRAMS_PER_FRAME` pending
--: datagrams off the one shared inbound socket, applying only the last
--: successfully-decoded datagram **of each op** this frame (at most one
--: setter call per op per frame). Polls for all three ops, not only
--: `look_direction`.
local function queueWingmanRays(decoded)
    local id = decoded.request_id
    local rays = decoded.rays
    if type(id) ~= "number" or not (id >= 1 and id <= WINGMAN_RAY_MAX_ID)
        or id ~= math.floor(id) or id == lastWingmanRayId
        or type(rays) ~= "table" or #rays < 1 or #rays > MAX_WINGMAN_RAYS then
        return
    end
    local literals = {}
    for i = 1, #rays do
        local ray = rays[i]
        if type(ray) ~= "table" or #ray ~= 6 then return end
        local coords = {}
        for j = 1, 6 do
            local value = ray[j]
            if type(value) ~= "number"
                or not (value >= -WINGMAN_RAY_COORD_MAX and value <= WINGMAN_RAY_COORD_MAX) then
                return
            end
            coords[j] = string.format("%.3f", value)
        end
        literals[i] = "{" .. table.concat(coords, ",") .. "}"
    end
    pendingWingmanRays = {
        id = id,
        prefix = string.format("local wingmanRayId=%.0f\n", id)
            .. "local wingmanRays={" .. table.concat(literals, ",") .. "}\n"
    }
end

--: Validates one `gather` (or `roads`) request: its splice arguments, or
--: nil. The caller keeps it as the pending one (a newer request replaces an
--: unserved older one). Any bad field rejects the whole request, never a
--: clamped partial: a partial answer would be stored as data for points
--: nobody asked about.
local function gatherArgs(decoded)
    local seq = decoded.seq
    local runs = decoded.runs
    if type(seq) ~= "number" or not (seq >= 0 and seq <= GATHER_SEQ_MAX)
        or seq ~= math.floor(seq)
        or type(runs) ~= "table" or #runs < 1 or #runs > MAX_GATHER_RUNS then
        return
    end
    local args = { seq, #runs }
    local total = 0
    for i = 1, MAX_GATHER_RUNS do
        local ix, iz0, n = 0, 0, 0
        if i <= #runs then
            local run = runs[i]
            if type(run) ~= "table" or #run ~= 3 then return end
            for j = 1, 3 do
                local value = run[j]
                if type(value) ~= "number" or value ~= math.floor(value)
                    or not (value >= -GATHER_INDEX_ABS_MAX and value <= GATHER_INDEX_ABS_MAX) then
                    return
                end
            end
            ix, iz0, n = run[1], run[2], run[3]
            if n < 1 then return end
            total = total + n
            if total > MAX_GATHER_POINTS then return end
        end
        args[#args + 1] = ix
        args[#args + 1] = iz0
        args[#args + 1] = n
    end
    return args
end

local function queueGather(decoded)
    pendingGather = gatherArgs(decoded) or pendingGather
end

--: `roads` takes the same runs as `gather`, so the same checks (WM-M15).
local function queueRoads(decoded)
    pendingRoads = gatherArgs(decoded) or pendingRoads
end

local function queueAirbases(decoded)
    local seq = decoded.seq
    if type(seq) ~= "number" or not (seq >= 0 and seq <= AIRBASES_SEQ_MAX)
        or seq ~= math.floor(seq) then
        return
    end
    pendingAirbases = { seq }
end

local function sendGather(answer, bridgeCallMs)
    if sendSocket == nil then
        sendSocket = socket.udp()
    end
    local encoded = JSON:encode({ gather = answer, bridge_call_ms = bridgeCallMs })
    local ok, err = sendSocket:sendto(encoded, LOS_SEND_HOST, LOS_SEND_PORT)
    if not ok then
        logi("gather send failed: " .. tostring(err))
    end
end

--: Validates one `scenery` request and keeps it as the pending one (a
--: newer request replaces an unserved older one). Any bad field, or a box
--: whose high corner is not above its low one or whose horizontal side
--: exceeds `SCENERY_SIZE_MAX`, rejects the whole request.
local function queueScenery(decoded)
    local args = { decoded.seq, decoded.x0, decoded.y0, decoded.z0, decoded.x1, decoded.y1, decoded.z1 }
    local coord = { -SCENERY_COORD_ABS_MAX, SCENERY_COORD_ABS_MAX }
    local height = { SCENERY_Y_MIN, SCENERY_Y_MAX }
    local bounds = { { 0, SCENERY_SEQ_MAX }, coord, height, coord, coord, height, coord }
    for i = 1, 7 do
        local value = args[i]
        if type(value) ~= "number" or value ~= math.floor(value)
            or not (value >= bounds[i][1] and value <= bounds[i][2]) then
            return
        end
    end
    local dx, dy, dz = args[5] - args[2], args[6] - args[3], args[7] - args[4]
    if dx < 1 or dx > SCENERY_SIZE_MAX or dz < 1 or dz > SCENERY_SIZE_MAX or dy < 1 then
        return
    end
    pendingScenery = args
end

local function runScenery()
    local args = pendingScenery
    pendingScenery = nil
    local code = string.format(SCENERY_PREFIX_TEMPLATE, unpack(args)) .. SCENERY_CODE
    local startClock = os.clock()
    local ok, result = dostring("scripting", code)
    local bridgeCallMs = (os.clock() - startClock) * 1000.0
    if not ok or type(result) ~= "string" then
        logi("scenery failed: seq=" .. tostring(args[1]) .. " result=" .. tostring(result))
        return
    end
    logi("scenery: seq=" .. tostring(args[1]) .. " bridge_call_ms=" .. string.format("%.2f", bridgeCallMs))
    if sendSocket == nil then
        sendSocket = socket.udp()
    end
    local encoded = JSON:encode({ scenery = result, bridge_call_ms = bridgeCallMs })
    local sendOk, err = sendSocket:sendto(encoded, LOS_SEND_HOST, LOS_SEND_PORT)
    if not sendOk then
        logi("scenery send failed: " .. tostring(err))
    end
end

--: One bridge call for `roads` or `airbases` (WM-M15), answered as its own
--: `{<key>: answer, "bridge_call_ms": ms}` datagram.
local function runAnswered(key, code, seq)
    local startClock = os.clock()
    local ok, result = dostring("scripting", code)
    local bridgeCallMs = (os.clock() - startClock) * 1000.0
    if not ok or type(result) ~= "string" then
        logi(key .. " failed: seq=" .. tostring(seq) .. " result=" .. tostring(result))
        return
    end
    logi(key .. ": seq=" .. tostring(seq) .. " bridge_call_ms=" .. string.format("%.2f", bridgeCallMs))
    if sendSocket == nil then
        sendSocket = socket.udp()
    end
    local encoded = JSON:encode({ [key] = result, bridge_call_ms = bridgeCallMs })
    local sendOk, err = sendSocket:sendto(encoded, LOS_SEND_HOST, LOS_SEND_PORT)
    if not sendOk then
        logi(key .. " send failed: " .. tostring(err))
    end
end

local function runRoads()
    local args = pendingRoads
    pendingRoads = nil
    runAnswered("roads", string.format(GATHER_PREFIX_TEMPLATE, unpack(args)) .. ROADS_CODE, args[1])
end

local function runAirbases()
    local args = pendingAirbases
    pendingAirbases = nil
    runAnswered("airbases", string.format(AIRBASES_PREFIX_TEMPLATE, args[1]) .. AIRBASES_CODE, args[1])
end

local function runGather()
    local args = pendingGather
    pendingGather = nil
    local code = string.format(GATHER_PREFIX_TEMPLATE, unpack(args)) .. GATHER_CODE
    local startClock = os.clock()
    local ok, result = dostring("scripting", code)
    local bridgeCallMs = (os.clock() - startClock) * 1000.0
    if not ok or type(result) ~= "string" then
        logi("gather failed: seq=" .. tostring(args[1]) .. " result=" .. tostring(result))
        return
    end
    logi("gather: seq=" .. tostring(args[1]) .. " bridge_call_ms=" .. string.format("%.2f", bridgeCallMs))
    sendGather(result, bridgeCallMs)
end

local function pollInbound()
    if listenSocket == nil then
        return
    end
    local latestLook = nil
    local latestProbes = nil
    local latestTerrain = nil
    for _ = 1, MAX_LOOK_DIRECTION_DATAGRAMS_PER_FRAME do
        local data, _err = listenSocket:receivefrom()
        if data == nil then
            break
        end
        local decodeOk, decoded = pcall(function() return JSON:decode(data) end)
        if decodeOk and type(decoded) == "table" then
            if decoded.op == "look_direction" then
                latestLook = decoded
            elseif decoded.op == "probe_points" then
                latestProbes = decoded
            elseif decoded.op == "terrain_points" then
                latestTerrain = decoded
            elseif decoded.op == "wingman_sightlines" then
                queueWingmanRays(decoded)
            elseif decoded.op == "gather" then
                queueGather(decoded)
            elseif decoded.op == "scenery" then
                queueScenery(decoded)
            elseif decoded.op == "roads" then
                queueRoads(decoded)
            elseif decoded.op == "airbases" then
                queueAirbases(decoded)
            end
        end
    end
    if latestLook ~= nil then
        _applyLookDirection(latestLook)
    end
    if latestProbes ~= nil then
        _applyProbePoints(latestProbes)
    end
    if latestTerrain ~= nil then
        _applyTerrainPoints(latestTerrain)
    end
end

--: `probes`/`terrain`, when non-empty, ride as their own JSON keys --
--: never folded into `payload` (file header's "Point probes"/"Terrain
--: points" sections; `schema.line_of_sight`'s matching docstrings).
--: Omitted from the envelope entirely when empty, so an old collector's
--: parser (which never looks for either key) and a new one (which
--: treats a missing key as "no answers") both read the same thing.
local function sendPayload(payload, bridgeCallMs, probes, terrain, wingman)
    if sendSocket == nil then
        sendSocket = socket.udp()
    end
    local envelope = { payload = payload, bridge_call_ms = bridgeCallMs }
    if probes ~= nil and probes ~= "" then
        envelope.probes = probes
    end
    if terrain ~= nil and terrain ~= "" then
        envelope.terrain = terrain
    end
    if wingman ~= nil and wingman ~= "" then
        envelope.wingman_sightlines = wingman
    end
    local encoded = JSON:encode(envelope)
    local ok, err = sendSocket:sendto(encoded, LOS_SEND_HOST, LOS_SEND_PORT)
    if not ok then
        logi("send failed: " .. tostring(err))
    end
end

local function pollAndSend()
    local startClock = os.clock()
    local code = LOS_CODE
    if pendingWingmanRays ~= nil then
        lastWingmanRayId = pendingWingmanRays.id
        code = pendingWingmanRays.prefix .. code
        pendingWingmanRays = nil
    else
        code = "local wingmanRays, wingmanRayId\n" .. code
    end
    local ok, result = dostring("scripting", code)
    local bridgeCallMs = (os.clock() - startClock) * 1000.0
    if not ok or type(result) ~= "string" then
        logi("LOS poll failed: ok=" .. tostring(ok) .. " result=" .. tostring(result))
        return
    end
    if result:sub(1, 4) == "ERR|" then
        logi("LOS poll error: " .. result)
        return
    end
    -- Split off the probes sub-wire (file header's "\1" separator) and,
    -- inside that tail, the terrain sub-wire (its own "\2" separator)
    -- before anything below touches `result` -- every observability
    -- match/log line downstream must see exactly the LOS payload, not a
    -- string with either sub-wire still appended to it.
    local losPayload, tail = result:match("^(.*)\1(.*)$")
    if losPayload == nil then
        losPayload = result
        tail = "\2"
    end
    result = losPayload
    local probesPayload, terrainPayload = tail:match("^(.*)\2(.*)$")
    if probesPayload == nil then
        probesPayload = tail
        terrainPayload = ""
    end
    local terrainOnly, wingmanPayload = terrainPayload:match("^(.*)\3(.*)$")
    terrainPayload = terrainOnly or terrainPayload
    -- Pull the observability triad out of the result's own leading fields
    -- rather than leaving it inside a truncated `result_head=`. A
    -- `string.match` pattern, not a format splice -- nothing is spliced
    -- into executable code here. On a pattern miss the counters simply
    -- read `?`, which is why `cap_hit` is reported as unknown rather than
    -- as a confident `0`.
    local inBubble, inWedge, computed = result:match("^(%d+)|(%d+)|(%d+)|")
    local wedgeN = tonumber(inWedge)
    local computedN = tonumber(computed)
    local capHit = nil
    if wedgeN ~= nil and computedN ~= nil then
        capHit = computedN < wedgeN
    end
    logi(
        "LOS poll: bridge_call_ms=" .. string.format("%.2f", bridgeCallMs)
            .. " objects_in_bubble=" .. tostring(inBubble or "?")
            .. " objects_in_wedge=" .. tostring(inWedge or "?")
            .. " sightlines_computed=" .. tostring(computed or "?")
            .. " cap=" .. tostring(MAX_SIGHTLINES_PER_CALL)
            .. " cap_hit=" .. ((capHit == nil) and "?" or (capHit and "1" or "0"))
    )
    -- Its own line, so one grep answers "did 128 ever bind this sortie"
    -- (whether the cap bites with statics enumerated is unmeasured, file
    -- header).
    if capHit then
        logi(
            "LOS cap bit: sightlines_computed=" .. tostring(computedN)
                .. " of objects_in_wedge=" .. tostring(wedgeN)
                .. " (cap=" .. tostring(MAX_SIGHTLINES_PER_CALL)
                .. ", dropped=" .. tostring(wedgeN - computedN)
                .. " farthest candidates)"
        )
    end
    sendPayload(result, bridgeCallMs, probesPayload, terrainPayload, wingmanPayload)
end

function petrobrainLineOfSight.onSimulationStart()
    logi("onSimulationStart")
    simulationRunning = true
    nextPollAt = 0
    pendingWingmanRays = nil
    lastWingmanRayId = nil
    pendingGather = nil
    pendingScenery = nil
    pendingRoads = nil
    pendingAirbases = nil
    nextGatherAt = 0
    -- Mission-scripting-state globals are cleared on a mission
    -- restart (the same reason `petrobrain-mission-telemetry-hook.lua`'s
    -- sibling feeds reset their own per-mission state here) -- forcing an
    -- unconditional re-push on the *next* look-direction command ("pushed
    -- on change, plus unconditionally on onSimulationStart"). There is
    -- nothing to re-push yet at this exact point (no command has
    -- necessarily arrived this mission), so this only resets the "last
    -- sent" bookkeeping; LOS_CODE's own `or` defaults
    -- (`HOUR_DEFAULT`/`FOV_DEFAULT_DEG`-equivalent literals) cover the gap
    -- until the first command lands.
    lastSentHour = nil
    lastSentFovHalfDeg = nil
    if listenSocket == nil then
        local sock = socket.udp()
        local ok, err = sock:setsockname(LOOK_DIRECTION_LISTEN_HOST, LOOK_DIRECTION_LISTEN_PORT)
        if ok then
            sock:settimeout(0)
            listenSocket = sock
            logi("look-direction listener bound on " .. LOOK_DIRECTION_LISTEN_HOST .. ":" .. tostring(LOOK_DIRECTION_LISTEN_PORT))
        else
            logi("failed to bind look-direction listener: " .. tostring(err))
        end
    end
end

function petrobrainLineOfSight.onSimulationFrame()
    if not simulationRunning then
        return
    end
    local pollOk, pollErr = pcall(pollInbound)
    if not pollOk then
        logi("look-direction poll failed: " .. tostring(pollErr))
    end
    local now = DCS.getRealTime()
    if now < nextPollAt then
        -- Gathering only in frames without the LOS poll, so the two bridge
        -- calls never add up in one frame.
        -- Every gathering op shares one slot: one bridge call per interval.
        if now >= nextGatherAt then
            if pendingAirbases ~= nil then
                nextGatherAt = now + GATHER_MIN_INTERVAL_S
                local airbasesOk, airbasesErr = pcall(runAirbases)
                if not airbasesOk then
                    logi("airbases failed: " .. tostring(airbasesErr))
                end
            elseif pendingGather ~= nil then
                nextGatherAt = now + GATHER_MIN_INTERVAL_S
                local gatherOk, gatherErr = pcall(runGather)
                if not gatherOk then
                    logi("gather failed: " .. tostring(gatherErr))
                end
            elseif pendingScenery ~= nil then
                nextGatherAt = now + GATHER_MIN_INTERVAL_S
                local sceneryOk, sceneryErr = pcall(runScenery)
                if not sceneryOk then
                    logi("scenery failed: " .. tostring(sceneryErr))
                end
            elseif pendingRoads ~= nil then
                nextGatherAt = now + GATHER_MIN_INTERVAL_S
                local roadsOk, roadsErr = pcall(runRoads)
                if not roadsOk then
                    logi("roads failed: " .. tostring(roadsErr))
                end
            end
        end
        return
    end
    nextPollAt = now + POLL_INTERVAL_S
    local ok, err = pcall(pollAndSend)
    if not ok then
        logi("poll failed: " .. tostring(err))
    end
end

function petrobrainLineOfSight.onSimulationStop()
    logi("onSimulationStop")
    simulationRunning = false
    pendingGather = nil
    pendingScenery = nil
    pendingRoads = nil
    pendingAirbases = nil
    if listenSocket ~= nil then
        listenSocket:close()
        listenSocket = nil
    end
end

DCS.setUserCallbacks(petrobrainLineOfSight)

logi("loaded")
