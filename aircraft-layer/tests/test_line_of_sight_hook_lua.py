"""Static text checks against `dcs-export/petrobrain-line-of-sight-hook.
lua` -- `plans/dcs-driven-los/plan.md` (X-B29).

This project's aircraft-layer Hook scripts have no automated *behavioural*
test (`aircraft-layer/CLAUDE.md`'s own Testing section: "Export.lua, the
overlay Hook script/.dlg pair, and the live Export.lua<->collector<->API
path have no automated test" -- correctness there needs a real DCS
process). What *is* mechanically checkable without DCS is the text of the
one runtime-value splice this codebase has ever put into a `dostring_in`
code string (Security plan review, Finding 3/recommended, non-blocking):
`SET_LOOK_TEMPLATE` must carry exactly the `%d` conversions it is
documented to carry, and no other format specifier -- a future edit
adding a third substitution point (or changing either `%d` to `%s`) is
the change that would make the splice genuinely unsafe, and this is the
guard against it landing unnoticed.

Two `%d`, not one -- see the Lua file's own header for why this
deliberately differs from the Security review's literal "exactly one
%d" phrasing (one coalesced `dostring_in` call sets both `PB_LOOK_HOUR`
and `PB_LOOK_FOV_DEG`, required fix 2, rather than two separate calls)."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

_LUA_PATH = (
    Path(__file__).resolve().parent.parent
    / "dcs-export"
    / "petrobrain-line-of-sight-hook.lua"
)

#: Matches any `%` format directive Lua's `string.format` would consume --
#: `%%` (a literal percent) is excluded on purpose, since it is not a
#: substitution point. Only good for single-character conversions
#: (`%d`, `%s`, ...) -- `SET_LOOK_TEMPLATE` never carries anything else.
_FORMAT_DIRECTIVE_RE = re.compile(r"%[^%]")

#: `LOS_CODE`'s own conversions include `%.17g` -- a precision digit
#: between `%` and the conversion letter, which `_FORMAT_DIRECTIVE_RE`
#: above was never written to span (it would read `%.17g` as `%.`
#: followed by stray literal text). Matches a full printf-style
#: directive: optional flags, optional width, optional `.precision`,
#: one conversion letter -- or a literal `%%`.
_PRINTF_DIRECTIVE_RE = re.compile(r"%(?:[-+ #0]*\d*(?:\.\d+)?[a-zA-Z]|%)")


def _extract_template() -> str:
    text = _LUA_PATH.read_text(encoding="utf-8")
    match = re.search(r'local SET_LOOK_TEMPLATE = "((?:[^"\\]|\\.)*)"', text)
    assert match is not None, "SET_LOOK_TEMPLATE literal not found in the Lua file"
    return match.group(1)


def _extract_los_code_prefix() -> tuple[str, str, str, str]:
    """The `LOS_CODE` chunk's load-time splice -- the four string-concat
    lines that prepend `MAX_SIGHTLINES`/`BUBBLE_RADIUS_M`/`MAX_PROBES`/
    `MAX_TERRAIN` assignments ahead of the bridged `[[ ... ]]` body,
    mirroring `_extract_template`'s approach rather than inventing a
    second extraction strategy. The third line (`MAX_PROBES`,
    `plans/expected-area-look/plan.md` Stage 1) joined the first two
    2026-11-11, and the fourth (`MAX_TERRAIN`, BL-16 M3) joined all
    three -- the bridged chunk runs in a different Lua state via `net.
    dostring_in` and cannot see this file's own `local MAX_PROBE_
    POINTS`/`MAX_TERRAIN_POINTS`, so each clamp bound needs the same
    splice treatment `MAX_SIGHTLINES`/`BUBBLE_RADIUS_M` already get."""
    text = _LUA_PATH.read_text(encoding="utf-8")
    match = re.search(
        r'local LOS_CODE = "local MAX_SIGHTLINES = "\n'
        r"\s*\.\. string\.format\(\"((?:[^\"\\]|\\.)*)\", MAX_SIGHTLINES_PER_CALL\)\n"
        r'\s*\.\. "\\nlocal BUBBLE_RADIUS_M = "\n'
        r"\s*\.\. string\.format\(\"((?:[^\"\\]|\\.)*)\", PLAYER_BUBBLE_RADIUS_M\)\n"
        r'\s*\.\. "\\nlocal MAX_PROBES = "\n'
        r"\s*\.\. string\.format\(\"((?:[^\"\\]|\\.)*)\", MAX_PROBE_POINTS\)\n"
        r'\s*\.\. "\\nlocal MAX_TERRAIN = "\n'
        r"\s*\.\. string\.format\(\"((?:[^\"\\]|\\.)*)\", MAX_TERRAIN_POINTS\)",
        text,
    )
    assert match is not None, "LOS_CODE's load-time splice not found in the Lua file"
    return match.group(1), match.group(2), match.group(3), match.group(4)


def _extract_probes_template() -> str:
    text = _LUA_PATH.read_text(encoding="utf-8")
    match = re.search(
        r'local SET_PROBES_TEMPLATE = ((?:"(?:[^"\\]|\\.)*"\s*(?:\.\.)?\s*)+)',
        text,
    )
    assert match is not None, "SET_PROBES_TEMPLATE literal not found in the Lua file"
    pieces = re.findall(r'"((?:[^"\\]|\\.)*)"', match.group(1))
    return "".join(pieces)


def _extract_terrain_template() -> str:
    text = _LUA_PATH.read_text(encoding="utf-8")
    match = re.search(
        r'local SET_TERRAIN_TEMPLATE = ((?:"(?:[^"\\]|\\.)*"\s*(?:\.\.)?\s*)+)',
        text,
    )
    assert match is not None, "SET_TERRAIN_TEMPLATE literal not found in the Lua file"
    pieces = re.findall(r'"((?:[^"\\]|\\.)*)"', match.group(1))
    return "".join(pieces)


def test_set_look_template_has_exactly_two_percent_d_and_nothing_else() -> None:
    template = _extract_template()
    directives = _FORMAT_DIRECTIVE_RE.findall(template)
    assert directives == ["%d", "%d"], (
        "SET_LOOK_TEMPLATE must carry exactly two '%d' conversions and no "
        f"other format specifier -- found {directives!r}. Adding a third "
        "substitution point (or changing a %d to %s/another specifier) is "
        "the change that would make this splice genuinely unsafe."
    )


def test_set_look_template_sets_both_expected_globals() -> None:
    template = _extract_template()
    assert "PB_LOOK_HOUR=%d" in template
    assert "PB_LOOK_FOV_DEG=%d" in template


def test_lua_file_contains_the_nan_and_infinity_guards() -> None:
    """Security plan review, required fix 1: the clamp must explicitly
    test for NaN (self-inequality) and +-infinity before any ordinary
    min/max comparison -- not rely on `math.min`/`math.max` alone."""
    text = _LUA_PATH.read_text(encoding="utf-8")
    assert "value ~= value" in text, "missing the NaN self-inequality guard"
    assert "math.huge" in text
    assert "-math.huge" in text


def test_lua_file_wraps_the_look_direction_apply_in_pcall() -> None:
    """Security plan review, required fix 1: no error path may leave a
    stale value silently in place -- the decode/clamp/format/dostring_in
    sequence for an inbound datagram is wrapped end to end. Renamed
    `pollLookDirection` -> `pollInbound` when `probe_points` joined this
    listener (`plans/expected-area-look/plan.md` Stage 1)."""
    text = _LUA_PATH.read_text(encoding="utf-8")
    assert "pcall(pollInbound)" in text


def test_lua_file_coalesces_to_one_setter_call_per_frame() -> None:
    """Security plan review, Finding 5/required fix 2: drain every queued
    datagram but apply only the last one, so a burst of duplicate/retried
    directives in one frame never triggers more than one `dostring_in`
    setter call. `pollInbound` (renamed from `pollLookDirection` when the
    `probe_points` op joined this listener, `plans/expected-area-look/
    plan.md` Stage 1) is the one drain loop now applying both ops."""
    text = _LUA_PATH.read_text(encoding="utf-8")
    assert "_applyLookDirection(latestLook)" in text
    # Only one call site invokes the setter -- i.e. it is not called once
    # per datagram inside the drain loop.
    assert text.count("_applyLookDirection(") == 2  # def + the one call site


def test_los_code_prefix_has_exactly_one_percent_d_and_one_percent_17g() -> None:
    """Security deep analysis, required fix 2: `LOS_CODE` is a *second*
    code-generation site (the sibling splice test above only ever covered
    `SET_LOOK_TEMPLATE`), and it had no guard at all before this fix. A
    later edit reaching for the existing prefix pattern with a `%s` (e.g.
    to splice in a theatre name or a string flag) must not land unnoticed
    -- the chunk is rebuilt at module load from these `string.format`
    calls, so a widened conversion set changes what can be injected into a
    `dostring_in`-bridged script."""
    max_sightlines_spec, bubble_radius_spec, max_probes_spec, max_terrain_spec = (
        _extract_los_code_prefix()
    )
    assert _PRINTF_DIRECTIVE_RE.findall(max_sightlines_spec) == ["%d"], (
        "MAX_SIGHTLINES_PER_CALL's format spec must be exactly one '%d' and "
        f"nothing else -- found {max_sightlines_spec!r}."
    )
    assert _PRINTF_DIRECTIVE_RE.findall(bubble_radius_spec) == ["%.17g"], (
        "PLAYER_BUBBLE_RADIUS_M's format spec must be exactly one '%.17g' "
        f"and nothing else -- found {bubble_radius_spec!r}."
    )
    assert _PRINTF_DIRECTIVE_RE.findall(max_probes_spec) == ["%d"], (
        "MAX_PROBE_POINTS's format spec must be exactly one '%d' and "
        f"nothing else -- found {max_probes_spec!r}."
    )
    assert _PRINTF_DIRECTIVE_RE.findall(max_terrain_spec) == ["%d"], (
        "MAX_TERRAIN_POINTS's format spec must be exactly one '%d' and "
        f"nothing else -- found {max_terrain_spec!r}."
    )


def test_los_code_prefix_sets_all_globals_the_bridged_chunk_reads() -> None:
    """The bridged chunk cannot see this file's own `local`s -- that is
    *why* the splice exists -- so a guard that the splice actually sets
    the names the chunk reads (`MAX_SIGHTLINES`, `BUBBLE_RADIUS_M`,
    `MAX_PROBES`, `MAX_TERRAIN`) is load-bearing, not decoration: a typo
    here would silently leave the chunk reading a nil global."""
    text = _LUA_PATH.read_text(encoding="utf-8")
    assert 'local LOS_CODE = "local MAX_SIGHTLINES = "' in text
    assert '.. "\\nlocal BUBBLE_RADIUS_M = "' in text
    assert '.. "\\nlocal MAX_PROBES = "' in text
    assert '.. "\\nlocal MAX_TERRAIN = "' in text
    # And the bridged body actually reads every name back.
    assert "MAX_SIGHTLINES" in text
    assert "BUBBLE_RADIUS_M" in text
    assert "MAX_PROBES" in text
    assert "MAX_TERRAIN" in text


def test_set_probes_template_has_exactly_fourteen_percent_d_and_nothing_else() -> None:
    """`plans/expected-area-look/plan.md` Stage 1: `SET_PROBES_TEMPLATE`
    must carry exactly `2 + 2*MAX_PROBE_POINTS` (== 14, for
    `MAX_PROBE_POINTS == 6`) `%d` conversions and no other format
    specifier -- the same safety argument, and the same mechanical guard,
    as `SET_LOOK_TEMPLATE` above."""
    template = _extract_probes_template()
    directives = _FORMAT_DIRECTIVE_RE.findall(template)
    assert directives == ["%d"] * 14, (
        "SET_PROBES_TEMPLATE must carry exactly fourteen '%d' conversions "
        f"and no other format specifier -- found {directives!r}."
    )


def test_set_probes_template_sets_the_expected_globals() -> None:
    template = _extract_probes_template()
    assert "PB_PROBE_SEQ=%d" in template
    assert "PB_PROBE_N=%d" in template
    for i in range(1, 7):
        assert f"PB_PROBE_X_{i}=%d" in template
        assert f"PB_PROBE_Z_{i}=%d" in template


def test_set_terrain_template_has_exactly_sixty_six_percent_d_and_nothing_else() -> (
    None
):
    """BL-16 M3 (`plans/flight-lift-vector/plan.md`, section E):
    `SET_TERRAIN_TEMPLATE` must carry exactly `2 + 2*MAX_TERRAIN_POINTS`
    (== 66, for `MAX_TERRAIN_POINTS == 32`) `%d` conversions and no other
    format specifier -- the same safety argument, and the same mechanical
    guard, as `SET_PROBES_TEMPLATE` above."""
    template = _extract_terrain_template()
    directives = _FORMAT_DIRECTIVE_RE.findall(template)
    assert directives == ["%d"] * 66, (
        "SET_TERRAIN_TEMPLATE must carry exactly sixty-six '%d' conversions "
        f"and no other format specifier -- found {len(directives)!r}."
    )


def test_set_terrain_template_sets_the_expected_globals() -> None:
    template = _extract_terrain_template()
    assert "PB_TERRAIN_SEQ=%d" in template
    assert "PB_TERRAIN_N=%d" in template
    for i in range(1, 33):
        assert f"PB_TERRAIN_X_{i}=%d" in template
        assert f"PB_TERRAIN_Z_{i}=%d" in template


def test_los_code_evaluates_probes_fail_closed() -> None:
    """E11/E5: an unanswered probe (failed `getHeight`/`isVisible`, or a
    non-number coordinate) must emit the empty "unknown" token, never a
    guessed `"1"`/`"0"` -- unlike `terrainClear`, which fails `true`."""
    text = _LUA_PATH.read_text(encoding="utf-8")
    assert 'local clearToken = ""' in text
    assert "buildingVerdict(observerPoint, probeTarget, true)" in text


_PROBE_HARNESS = """
local callbacks, envelope
local dcs = {
    setUserCallbacks = function(value) callbacks = value end,
    getRealTime = function() return 0 end
}
package.preload.DCS = function() return dcs end
package.preload.socket = function()
    return { udp = function() return {
        setsockname = function() return true end,
        settimeout = function() end,
        receivefrom = function() return nil end,
        sendto = function(_, value) envelope = value; return true end
    } end }
end
local load = loadfile
loadfile = function(path)
    return function() return {
        decode = function() return nil end,
        encode = function(_, value) return value end
    } end
end
log = { write = function() end }
net = { dostring_in = function(_, code) return assert(loadstring(code))(), true end }
Object = { Category = { SCENERY = 1 } }
world = {
    getPlayer = function() return {
        getID = function() return 1 end,
        getName = function() return "player" end,
        getPosition = function()
            return { p = { x = 0, y = 100, z = 0 }, x = { x = 1, z = 0 } }
        end
    } end,
    VolumeType = { SEGMENT = 0 },
    searchObjects = function(_, volume, callback)
        assert(volume.id == 0 and volume.params.to.y == 2)
        if volume.params.to.x == 200 then callback({}) end
        if volume.params.to.x == 400 then error("simulated scenery failure") end
    end
}
land = {
    getHeight = function() return 0 end,
    isVisible = function(_, target) return target.x ~= 300 end
}
coalition = {
    side = { NEUTRAL = 0, RED = 1, BLUE = 2 },
    getGroups = function() return {} end,
    getStaticObjects = function() return {} end
}
timer = { getTime = function() return 0 end }
PB_PROBE_SEQ = 7
PB_PROBE_N = 4
for i = 1, 4 do
    _G["PB_PROBE_X_" .. i] = i * 100
    _G["PB_PROBE_Z_" .. i] = 50
end
assert(load(arg[1]))()
callbacks.onSimulationStart()
callbacks.onSimulationFrame()
assert(envelope ~= nil, "no LOS poll sent")
assert(envelope.probes == "7|0:1;1:0;2:0;3:", tostring(envelope.probes))
"""


@pytest.mark.skipif(
    shutil.which("lua5.1") is None and shutil.which("luajit") is None,
    reason="Lua 5.1 unavailable",
)
def test_probe_point_is_clear_only_past_terrain_and_buildings(tmp_path: Path) -> None:
    """Open ground answers 1; a building on the sightline or terrain answers
    0; a failed building search answers unknown, never 1."""
    script = tmp_path / "probe_harness.lua"
    script.write_text(_PROBE_HARNESS, encoding="utf-8")
    lua = shutil.which("lua5.1") or shutil.which("luajit")
    assert lua is not None
    result = subprocess.run(
        [lua, str(script), str(_LUA_PATH)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_pollinbound_coalesces_both_ops_to_one_setter_call_each() -> None:
    """The look-direction op's own coalescing guard (Security review
    Finding 5/required fix 2) extended to each op sharing the one
    listener -- each of `_applyLookDirection`/`_applyProbePoints`/
    `_applyTerrainPoints` (BL-16 M3) must be called at most once per
    frame, from the single drain loop."""
    text = _LUA_PATH.read_text(encoding="utf-8")
    assert "local function pollInbound()" in text
    assert text.count("_applyLookDirection(") == 2  # def + the one call site
    assert text.count("_applyProbePoints(") == 2  # def + the one call site
    assert text.count("_applyTerrainPoints(") == 2  # def + the one call site
    assert "pcall(pollInbound)" in text


# --- AC-B8's sort-key splice (plans/emitter-visibility/plan.md Stage B) ----


def test_candidate_sort_reads_the_active_firing_units_global() -> None:
    """The 128-sightline-cap mitigation: a currently-firing unit must sort
    ahead of every non-firing one, regardless of range, so the
    nearest-first truncation can never drop it. No DCS-side test harness
    exists for this (same limitation the module docstring states for the
    rest of this file), so this is a static guard that the mechanism is
    actually wired into the sort comparator, not a behavioural proof."""
    text = _LUA_PATH.read_text(encoding="utf-8")
    assert "local firingUnits = PB_ACTIVE_FIRING_UNITS or {}" in text
    # The comparator must consult `firingUnits` for *both* candidates
    # before falling back to a plain range comparison -- a comparator
    # that only checked one side would not actually reorder anything.
    sort_call = re.search(
        r"table\.sort\(candidates, function\(a, b\)(.*?)end\)", text, re.DOTALL
    )
    assert sort_call is not None, "candidates table.sort call not found"
    body = sort_call.group(1)
    assert "firingUnits[a.name]" in body
    assert "firingUnits[b.name]" in body
    assert "a.rangeM < b.rangeM" in body


def test_los_code_prefix_still_sorts_nearest_first_within_each_group() -> None:
    """The splice changes *which* group a candidate sorts into, not the
    within-group order -- the module docstring's own "sorts by range
    within that group the same as before" claim, checked against the
    actual comparator body rather than only asserted in prose."""
    text = _LUA_PATH.read_text(encoding="utf-8")
    sort_call = re.search(
        r"table\.sort\(candidates, function\(a, b\)(.*?)end\)", text, re.DOTALL
    )
    assert sort_call is not None
    body = sort_call.group(1)
    assert "return a.rangeM < b.rangeM" in body


@pytest.mark.skipif(shutil.which("lua5.1") is None, reason="Lua 5.1 unavailable")
def test_hook_executes_validated_wingman_batch_once(tmp_path: Path) -> None:
    harness = """
local callbacks, currentRequest, envelope
local time = 0
local count = 0
local dcs = {
    setUserCallbacks = function(value) callbacks = value end,
    getRealTime = function() return time end
}
package.preload.DCS = function() return dcs end
package.preload.socket = function()
    return { udp = function() return {
        setsockname = function() return true end,
        settimeout = function() end,
        receivefrom = function()
            if currentRequest == nil then return nil end
            return "request"
        end,
        sendto = function(_, value) envelope = value; return true end
    } end }
end
local load = loadfile
loadfile = function(path)
    return function() return {
        decode = function()
            local value = currentRequest
            currentRequest = nil
            return value
        end,
        encode = function(_, value) return value end
    } end
end
log = { write = function() end }
net = { dostring_in = function(_, code) return assert(loadstring(code))(), true end }
Object = { Category = { SCENERY = 1 } }
world = {
    getPlayer = function() return {
        getID = function() return 1 end,
        getName = function() return "player" end,
        getPosition = function()
            return { p = { x = 0, y = 0, z = 0 }, x = { x = 1, z = 0 } }
        end
    } end,
    VolumeType = { SEGMENT = 1 },
    searchObjects = function(_, segment, callback)
        assert(segment.params.from.y == 42)
        assert(segment.params.from.z == 30)
        if segment.params.to.x == 2 then
            callback({})
            error("simulated failure after an obstruction")
        end
        if segment.params.to.x == 3 then error("simulated scenery failure") end
    end
}
land = { isVisible = function(_, target)
    count = count + 1
    if target.x == 4 then return "unknown" end
    return true
end }
coalition = {
    side = { NEUTRAL = 0, RED = 1, BLUE = 2 },
    getGroups = function() return {} end,
    getStaticObjects = function() return {} end
}
timer = { getTime = function() return time end }
assert(load(arg[1]))()
callbacks.onSimulationStart()
local rays = {
    {0, 30, 40, 1, 21, 31}, {0, 30, 40, 2, 21, 31},
    {0, 30, 40, 3, 21, 31}, {0, 30, 40, 4, 21, 31}
}
local batch = {op="wingman_sightlines", request_id=281474976710655, rays=rays}
currentRequest = batch
callbacks.onSimulationFrame()
assert(envelope.wingman_sightlines == "281474976710655|10??")
assert(count == 4)
time = 1
currentRequest = batch
callbacks.onSimulationFrame()
assert(envelope.wingman_sightlines == nil and count == 4)
time = 2
currentRequest = {op="wingman_sightlines", request_id=2, rays={{0, 30, 40, 2, 21, "31"}}}
callbacks.onSimulationFrame()
assert(envelope.wingman_sightlines == nil and count == 4)
time = 3
local oversized = {}
for i=1,13 do oversized[i] = rays[1] end
currentRequest = {op="wingman_sightlines", request_id=3, rays=oversized}
callbacks.onSimulationFrame()
assert(envelope.wingman_sightlines == nil and count == 4)
time = 4
world.weather = {
    getFogThickness = function() return 320 end,
    getFogVisibilityDistance = function() return 930.5 end,
}
currentRequest = {op="wingman_sightlines", request_id=4, rays={rays[1]}}
callbacks.onSimulationFrame()
assert(envelope.wingman_sightlines == "4|1|930.500" and count == 5)
"""
    script = tmp_path / "wingman_los_harness.lua"
    script.write_text(harness, encoding="utf-8")
    result = subprocess.run(
        ["lua5.1", str(script), str(_LUA_PATH)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
