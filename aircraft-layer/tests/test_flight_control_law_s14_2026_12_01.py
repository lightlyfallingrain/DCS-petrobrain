"""Demonstration tests for the sortie-14 diagnosis of mode 1's flight-control law
(`plans/flight-lift-vector/debug-2026-12-01-s14.md`).

Petrobrain is a hobby add-on for the DCS World video game; the law under test flies the
simulated Mi-24P.

Each demonstration test states the behaviour the diagnosis asks for. They were written as strict
`xfail` against the law as diagnosed (`2696a5fa`), and each marker came off as its fix landed
(fixes 1 and 3a, then fix 2 with U46; 3b's was replaced by the every-bind test below); none is
marked now. The tests added with the fixes
check their off values and guards. The toy plant is the sortie-12 batch's own
(`_S12_PLANT_LUA`): simple and qualitative, so every line here is about direction and rough
size, not DCS numbers. The DCS frames each test stands for are named in the note.
"""

from __future__ import annotations

import shutil

import pytest
import test_flight_control_law as law


def test_descent_at_100_kmh_feeds_forward_the_way_the_reference_brakes() -> None:
    """Observation 1 (s14a, t = 99.05-101.6). Descent 300 -> 100 at 100 km/h. Whenever the
    routine reference is slowing its sink, the goal acceleration the collective is fed must
    not point down. Also the lowest height: 96.9 m with the fix shape, 91.6 m without."""
    lines = law._s12_run("""
local state, measured = new_flight(100.0, 300.0)
state = flight_control.law_apply_goal(state, { alt_m = 100.0, alt_ref = "agl" }, LIMITS, PROFILE)
local wrong, min_h = 0, 1e9
for i = 1, 30 * 90 do
    local w_before = state.w_ref
    state = fly_step(state, measured)
    min_h = math.min(min_h, measured.h_m)
    if w_before < -1.0 and state.w_ref > w_before + 1e-9 and measured.h_m > 100.0
        and state.a_u_goal_s < 0.0
    then
        wrong = wrong + 1
    end
end
print(wrong * DT, min_h)
""")
    wrong_s, min_h = (float(x) for x in lines[0].split())
    assert wrong_s == 0.0, wrong_s  # measured at diagnosis: 2.4 s (DCS: about 2.3 s)
    assert min_h >= 95.0, min_h  # measured at diagnosis: 91.6


def test_level_acceleration_does_not_switch_the_power_balance_on_and_off() -> None:
    """Observation 2 (s14b, t = 116.2-123.1). A level 150 -> 240 km/h at the acceleration
    limit body-layer sent at the time (2.0 m/s^2), in a plant whose collective cannot quite
    hold the height at that nose angle. The balance may come on and go off (2 flips); it must
    not cycle. BL-B150 Stage 2: flown coupled (`_S12_COUPLED_LUA`); uncoupled, with the nose-up
    rate bound, 4 flips."""
    lines = law._s12_run(
        law._S12_COUPLED_LUA
        + """
LIMITS.max_accel_mps2 = 2.0
P.k_up = 7.0
local state, measured = new_flight(150.0, 150.0)
local flips, prev = 0, 1.0
for i = 1, 30 * 60 do
    if i == 30 then
        state = flight_control.law_apply_goal(state, { ias_kmh = 240.0 }, LIMITS, PROFILE)
    end
    state = fly_step(state, measured)
    local s = state.dbg_accel_scale
    if (s < 1.0) ~= (prev < 1.0) then flips = flips + 1 end
    prev = s
end
print(flips)
"""
    )
    assert int(lines[0]) <= 2, lines[0]  # measured at diagnosis: 10 (DCS: 4 in 7 s)


def test_level_acceleration_eases_the_power_share_in_without_a_step() -> None:
    """Fix 2 (U46), the same level 150 -> 240 km/h: the share of the acceleration the balance
    allows changes gradually with the collective, never by a step. The relay stepped it by
    0.8 (1.0 -> 0.2) in one law step each time the collective touched or left its stop."""
    lines = law._s12_run("""
LIMITS.max_accel_mps2 = 2.0
P.k_up = 7.0
local state, measured = new_flight(150.0, 150.0)
local prev, max_step, min_s = 1.0, 0.0, 1.0
for i = 1, 30 * 60 do
    if i == 30 then
        state = flight_control.law_apply_goal(state, { ias_kmh = 240.0 }, LIMITS, PROFILE)
    end
    state = fly_step(state, measured)
    local s = state.dbg_accel_scale
    max_step = math.max(max_step, math.abs(s - prev))
    min_s = math.min(min_s, s)
    prev = s
end
print(max_step, min_s)
""")
    max_step, min_share = (float(x) for x in lines[0].split())
    assert min_share < 0.9, min_share  # the balance did act (measured 0.40)
    assert max_step <= 0.1, max_step  # relay (soft start 1.0): 0.8; soft 0.8: 0.03


#: U46's off-switch scenario: the hand profile (every batch term off) with item 2's balance
#: switched on, a weak collective and the speed cap of the time, so the relay fires in a level
#: 150 -> 240 km/h. The whole law state at full precision every third step.
_U46_OFF_DRIVER = """
PROFILE.routine_accel_min_share = 0.2
PROFILE.power_limited_persist_s = 1.0
PROFILE.speed_accel_cap_mps2 = 1.9
LIMITS.max_accel_mps2 = 2.0
P.k_up = 4.0
__EXTRA__
local state, measured = new_flight(150.0, 150.0)
for i = 1, 30 * 40 do
    if i == 30 then
        state = flight_control.law_apply_goal(state, { ias_kmh = 240.0 }, LIMITS, PROFILE)
    end
    state = fly_step(state, measured)
    if i % 3 == 0 then
        print(string.format("%.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g",
            state.theta_d, state.u_c, state.v_ref, state.dv_ref, state.w_ref, state.dbg_accel_scale,
            measured.h_m, measured.ias_mps))
    end
end
"""

#: Recorded against `flight_control.lua` at `5c0d7434`, the law before U46.
_U46_OFF_DIGEST = "e921566d8f36d2ca1b155001460300f92616ab132d21a0991e8eaf1f9056726f"


def _u46_off_digest(extra: str = "") -> str:
    return law._digest(
        law._s12_run(_U46_OFF_DRIVER.replace("__EXTRA__", extra), hand_profile=True)
    )


def test_power_soft_collective_off_restores_the_relay() -> None:
    """U46's off value (`routine_power_soft_collective` 1.0, the hand profile's) is the relay
    bit for bit: the digest is the pre-U46 law's. The relay does fire in the scenario (a
    minimum share of 1 changes the digest), and the soft start on changes it too."""
    assert _u46_off_digest() == _U46_OFF_DIGEST
    for on in (
        "PROFILE.routine_accel_min_share = 1.0",
        "PROFILE.routine_power_soft_collective = 0.8",
    ):
        assert _u46_off_digest(on) != _U46_OFF_DIGEST, on


@pytest.mark.parametrize("bad", ["0/0", "1/0", "-1/0"])
def test_a_non_finite_soft_collective_is_the_relay(bad: str) -> None:
    """A non-finite `routine_power_soft_collective` reads as its off value, the relay."""
    assert (
        _u46_off_digest(f"PROFILE.routine_power_soft_collective = {bad}")
        == _U46_OFF_DIGEST
    )


def test_a_soft_collective_below_half_travel_is_held_at_half() -> None:
    """The soft start is held to 0.5 and above, so a profile value of 0 (every collective
    position "out of power") flies as 0.5 does."""
    assert _u46_off_digest(
        "PROFILE.routine_power_soft_collective = 0.0"
    ) == _u46_off_digest("PROFILE.routine_power_soft_collective = 0.5")
    assert _u46_off_digest(
        "PROFILE.routine_power_soft_collective = 0.5"
    ) != _u46_off_digest("PROFILE.routine_power_soft_collective = 0.6")


#: A 90 degree break from 300 m at 217 km/h with 6 m/s of extra sink (a stand-in for the lift
#: the bank costs, which this plant does not model), so floor protection binds in the turn.
#: Prints the largest collective drop rate in the break; at every floor bind, the most `w_ref`
#: starts above `max(w_before + w_ref_lead_max_mps, 0)` (the governor's own form); the number
#: of binds; and how many caught the aircraft sinking faster than that lead.
_S14_BREAK = """
P.extra_w = -6.0
local state, measured = new_flight(217.0, 300.0, 0.25)
state = flight_control.law_apply_goal(state, { heading_deg = 90.0, turn_rate_deg_s = 40.0 }, LIMITS, PROFILE)
local prev_uc, max_drop, was_fb = state.u_c, 0.0, false
local lead = PROFILE.w_ref_lead_max_mps
local max_excess, binds, deep = -99.0, 0, 0
for i = 1, 30 * 40 do
    local w_before = measured.w_mps
    state = fly_step(state, measured)
    if state.rate_override_deg_s ~= nil then
        max_drop = math.max(max_drop, prev_uc - state.u_c)
    end
    if state.floor_binding and not was_fb then
        binds = binds + 1
        if w_before < -lead then deep = deep + 1 end
        max_excess = math.max(max_excess, state.w_ref - math.max(w_before + lead, 0.0))
    end
    was_fb = state.floor_binding
    prev_uc = state.u_c
end
print(max_drop / DT, max_excess, binds, deep)
"""


def test_a_break_never_steps_the_collective_down_faster_than_a_lever_moves() -> None:
    """Observation 3 (s14c, t = 134.619: `u_c` 0.960 -> -0.003 in one law step, -24.7 /s;
    left break t = 86.77: 0.285 -> -0.355). In a break the law's own collective never falls
    faster than the fastest lever movement the profile already names
    (`collective_ff_rate_max_per_s`, 0.8 /s; the pilot's fastest measured drop was 1.1 /s)."""
    lines = law._s12_run(_S14_BREAK)
    max_drop_per_s = float(lines[0].split()[0])
    assert max_drop_per_s <= 0.8 + 1e-6, max_drop_per_s  # measured at diagnosis: 7.0 /s


# Observation 3 (s14c right break, t = 132.396: `w_ref` +6.2 m/s while sinking 9.2 m/s; left
# break, t = 83.592: 0.0, only because the engines were at 89.7 % and the schedule cut the rate).
# With fix 3a in, the break also re-binds once nearly level (sinking 0.8 m/s), where the
# governor's designed 2 m/s lead lets w_ref start at +1.2; so the bound is the governor's own
# form, not level flight (main-loop decision, option (a) in implementation-s14-fixes.md).
def test_floor_protection_in_a_break_from_a_real_sink_starts_level() -> None:
    """Fix 3b, the s14c shape: at every floor bind in the break, the reference starts no
    higher than the governor's own bound, `max(w + w_ref_lead_max_mps, 0)`, plus one step of
    the floor's demand -- never from one the released break wound up. At least one bind must
    catch the aircraft sinking faster than that lead, or the scenario no longer tests it."""
    _, max_excess, binds, deep = law._s12_run(_S14_BREAK)[0].split()
    assert int(deep) >= 1, (binds, deep)
    assert float(max_excess) <= 0.5, max_excess  # fix 1 + 3a without 3b: 12.0


# Sortie 14 design pass (`plan.md`, "Sortie 14 design pass (2026-12-01)"), item 2: floor
# protection at a goal at or below the floor. Measured on the law at `54df7caa` ("before") and
# with item 2 (a) + (b) ("after"); `implementation-s14-design-pass.md` has the tables. These
# test item 2 alone, so they hold U48's arrest line at the floor (`floor_dip_tolerance_frac`
# 0, its off value); U48's own tests follow them.

#: "Altitude 50" (the floor) at 200 km/h. A gust: `extra_w` m/s of sink for 6 s from t = 10 s;
#: prints the height at `__T__` s (30 s after the gust ends at 46) and the lowest height.
_ITEM2_GUST = """
PROFILE.floor_dip_tolerance_frac = __DIP__
P.extra_w = 0.0
local min_h = 1e9
local state, measured = new_flight(200.0, 50.0)
for i = 1, 30 * __T__ do
    local t = i * DT
    P.extra_w = (t > 10.0 and t <= 16.0) and __GUST__ or 0.0
    state = fly_step(state, measured)
    min_h = math.min(min_h, measured.h_m)
end
print(measured.h_m, min_h)
"""


@pytest.mark.parametrize("gust", [-3.0, -6.0])
def test_after_a_gust_at_the_floor_the_height_comes_back(gust: float) -> None:
    """Item 2. After a 3 m/s and a 6 m/s gust at "altitude 50", the height is back within 1 m
    of 50 thirty seconds later. Before: 47.86 after the 3 m/s gust, held there by floor
    protection binding and releasing. (In this plant the 6 m/s gust recovers either way, 49.82
    before, 49.59 after; the plan's prototype measured it stuck at 47.0.) The stick counter of
    BL-B150 Stage 1 is off, as this plant has nothing for it to cancel; on, 51.12 after the 6
    m/s gust."""
    h, _ = law._s12_run(
        law._S12_COUNTER_OFF_LUA
        + _ITEM2_GUST.replace("__GUST__", str(gust))
        .replace("__DIP__", "0.0")
        .replace("__T__", "46")
    )[0].split()
    assert abs(float(h) - 50.0) <= 1.0, h


#: Ten minutes of level flight at "altitude 50", 200 km/h, from a take with the collective a
#: little under trim (-0.05), so the aircraft starts with a small sink below the floor: the
#: lowest height, the share of steps with floor protection on, and its rising edges.
_ITEM2_TEN_MINUTES = """
__EXTRA__
local state, measured = new_flight(200.0, 50.0, -0.05)
local min_h, on, edges, was, n = 1e9, 0, 0, false, 30 * 600
for i = 1, n do
    state = fly_step(state, measured)
    min_h = math.min(min_h, measured.h_m)
    if state.floor_binding then on = on + 1 end
    if state.floor_binding and not was then edges = edges + 1 end
    was = state.floor_binding
end
print(min_h, on / n, edges)
"""


def test_ten_minutes_at_the_floor_do_not_sag() -> None:
    """Item 2. Ten minutes holding "altitude 50" stays above 49 m, and floor protection does
    not flicker. Before: lowest 47.89, floor protection on 54 % of steps with 318 rising
    edges; after (U48 at 0): 37 edges. The plan's "<= 30 edges" came from a scenario not on
    file, so the bound is 60, which still catches the flicker coming back (review
    2026-12-01, optional refinement 1)."""
    min_h, _, edges = law._s12_run(
        _ITEM2_TEN_MINUTES.replace(
            "__EXTRA__", "PROFILE.floor_dip_tolerance_frac = 0.0"
        )
    )[0].split()
    assert float(min_h) > 49.0, min_h
    assert int(edges) <= 60, edges


#: A frozen aircraft 0.3 m over the floor at "altitude 50": one second of a 2 m/s sink binds
#: floor protection, then it is level again. Run with the vertical feed-forward live (shipped)
#: and inert (its gains 0); everything else is identical, so the difference in `u_c` is the
#: follower's own contribution. Prints it, relative to the step before the sink, on the first
#: step after the release and 4 s later; then the bind count.
_ITEM2_BIND_AND_RELEASE = """
PROFILE.floor_dip_tolerance_frac = 0.0
local function run(vff_on)
    local saved = {}
    if not vff_on then
        for _, k in ipairs({ "k_vff_climb", "k_vff_descent", "k_vff_a", "vff_max", "vff_min" }) do
            saved[k] = PROFILE[k]; PROFILE[k] = 0.0
        end
    end
    local state, measured = new_flight(200.0, 50.0)
    measured.h_m, measured.asl_m = 50.3, 50.3
    local uc, binds = {}, 0
    for i = 1, 30 * 8 do
        local t = i * DT
        measured.w_mps = (t > 3.0 and t <= 4.0) and -2.0 or 0.0
        state = flight_control.law_update(state, DT, measured, LIMITS, PROFILE)
        uc[i] = state.u_c
        if state.floor_binding then binds = binds + 1 end
    end
    for k, v in pairs(saved) do PROFILE[k] = v end
    return uc, binds
end
local on, binds = run(true)
local off = run(false)
local function net(i) return (on[i] - off[i]) - (on[90] - off[90]) end
print(net(121), net(240), binds)
"""


def test_the_follower_adds_nothing_across_a_bind_and_release() -> None:
    """Item 2 (a). Across one floor-protection bind and its release, with the aircraft
    otherwise still, the vertical feed-forward follower's net contribution to the collective
    is 0 -- it is re-based on the bind steps and the first step after. Before: it dropped the
    bind's rise and then added the release's fall, -0.027 on that first step and -0.81 of
    collective 4 s later."""
    first, later, binds = law._s12_run(_ITEM2_BIND_AND_RELEASE)[0].split()
    assert int(binds) == 30, binds
    assert abs(float(first)) < 1e-12, first
    # What it adds after the re-base is the follower tracking the routine reference from
    # there (measured +0.076), not the bind's fall.
    assert float(later) > -0.05, later


#: The terrain twin of `_ITEM2_BIND_AND_RELEASE`: a frozen aircraft at "altitude 100" over flat
#: ground, and for one second a 90 m ridge 300 m ahead and 150 m to the side. Ground avoidance
#: reads every point, so it binds; `w_tf` reads the track only (U49), so it stays 0 and the
#: routine reference does not move with the ridge. Prints as `_ITEM2_BIND_AND_RELEASE`, then
#: the steps with floor protection or `w_tf` on (both must be 0).
_ITEM2_TERRAIN_BIND_AND_RELEASE = """
PROFILE.floor_dip_tolerance_frac = 0.0
local function run(vff_on)
    local saved = {}
    if not vff_on then
        for _, k in ipairs({ "k_vff_climb", "k_vff_descent", "k_vff_a", "vff_max", "vff_min" }) do
            saved[k] = PROFILE[k]; PROFILE[k] = 0.0
        end
    end
    local state, measured = new_flight(200.0, 100.0)
    local uc, binds, other = {}, 0, 0
    for i = 1, 30 * 8 do
        local t = i * DT
        measured.terrain = nil
        if t > 3.0 and t <= 4.0 then measured.terrain = { { 300.0, 90.0, 150.0 } } end
        state = flight_control.law_update(state, DT, measured, LIMITS, PROFILE)
        uc[i] = state.u_c
        if state.terrain_binding then binds = binds + 1 end
        if state.floor_binding or state.w_tf ~= 0.0 then other = other + 1 end
    end
    for k, v in pairs(saved) do PROFILE[k] = v end
    return uc, binds, other
end
local on, binds, other = run(true)
local off = run(false)
local function net(i) return (on[i] - off[i]) - (on[90] - off[90]) end
print(net(121), net(240), binds, other)
"""


def test_the_follower_adds_nothing_across_a_terrain_bind_and_release() -> None:
    """Item 2 (a), terrain binding (review 2026-12-01 s14 design pass, required fix 3 (b)):
    the follower is re-based across a ground-avoidance bind and release too, so its net
    contribution on the first step after is 0. Tracking-but-dropping there would bring back,
    over relief, the one-way drift item 2 removed for the floor."""
    first, later, binds, other = law._s12_run(_ITEM2_TERRAIN_BIND_AND_RELEASE)[
        0
    ].split()
    assert int(binds) == 30, binds
    assert int(other) == 0, other
    assert abs(float(first)) < 1e-12, first
    # After the re-base: the follower tracking the routine reference (measured +0.18).
    assert float(later) > -0.05, later


def test_floor_protection_never_lowers_the_shaper_demand() -> None:
    """Item 2 (b). 5 m under "altitude 50" and sinking 0.3 m/s: floor protection binds but
    needs little. Its step in `w_ref` is never smaller than the plain shaper's in the same
    place when level (the routine cap, 1.25 m/s^2 at 200 km/h). Before: 0.45."""
    lines = law._s12_run("""
local function step(w)
    local state, measured = new_flight(200.0, 45.0)
    state = flight_control.law_apply_goal(state, { alt_m = 50.0, alt_ref = "agl" }, LIMITS, PROFILE)
    measured.w_mps = w
    local nxt = flight_control.law_update(state, DT, measured, LIMITS, PROFILE)
    return (nxt.w_ref - state.w_ref) / DT, nxt.floor_binding
end
local a_bind, fb_bind = step(-0.3)
local a_plain, fb_plain = step(0.0)
print(a_bind, tostring(fb_bind), a_plain, tostring(fb_plain))
""")
    a_bind, fb_bind, a_plain, fb_plain = lines[0].split()
    assert (fb_bind, fb_plain) == ("true", "false")
    assert float(a_bind) >= float(a_plain) - 1e-9, (a_bind, a_plain)


#: Sortie 14 design pass, item 3: a 180 degree break from 300 m at 217 km/h (the break's floor
#: is 200 m). The bank costs lift: a sink of `__SINK__` m/s at the break's full bank, in
#: proportion to the bank, gone at roll-out. Prints the number of binds, the largest one-step
#: collective drop on a step without floor protection between the first bind and the end of the
#: break, and the collective when the break ends.
_ITEM3_BREAK = """
local state, measured = new_flight(217.0, 300.0, 0.25)
state = flight_control.law_apply_goal(state, { heading_deg = 180.0, turn_rate_deg_s = 40.0 }, LIMITS, PROFILE)
local binds, drop, prev_uc, uc_end = 0, 0.0, state.u_c, nil
for i = 1, 30 * 60 do
    P.extra_w = -__SINK__ * math.min(math.abs(measured.bank_deg) / PROFILE.break_max_bank_deg, 1.0)
    state = fly_step(state, measured)
    if state.rate_override_deg_s ~= nil then
        if state.floor_binding then binds = binds + 1 end
        if binds > 0 and not state.floor_binding then drop = math.max(drop, prev_uc - state.u_c) end
    elseif binds > 0 and uc_end == nil then
        uc_end = prev_uc
    end
    prev_uc = state.u_c
end
print(binds, drop, uc_end)
"""


@pytest.mark.parametrize("sink", [9.0, 12.0])
def test_a_break_that_needed_floor_protection_keeps_the_collective_to_its_end(
    sink: float,
) -> None:
    """Item 3 (U50). In a 180 degree break where floor protection had to raise the collective,
    the break's hold never lowers it again before the break ends. Floor protection's own steps
    are its law, rank 2, and may trim it. Before (window closed at the start of the roll-out):
    lowered at 0.8 /s on the roll-out, 1.00 -> 0.19 at the break's end with the 9 m/s sink;
    after: 1.00. The cost is a climb after roll-out (to 228 m, 28 m over the floor)."""
    binds, drop, uc_end = law._s12_run(_ITEM3_BREAK.replace("__SINK__", str(sink)))[
        0
    ].split()
    assert int(binds) > 0, binds
    assert float(drop) <= 1e-9, (drop, uc_end)


# Sortie 14 design pass, item 1: the just-in-time terrain climb (`law_terrain_rise_rate`,
# `w_tf`). The helper's tests run on this suite's hand profile (`law._PROFILE`): window 4 s,
# half-width 100 m, minimum speed 3 m/s.


def _rise(terrain: str, ground: str = "0.0", v: str = "50.0", extra: str = "") -> float:
    """`law_terrain_rise_rate` for a grid written as a Lua table of `{d, T, lateral}`."""
    lines = law._run(f"""
{extra}
print(string.format("%.12g", flight_control.law_terrain_rise_rate({terrain}, {ground}, {v}, PROFILE)))
""")
    return float(lines[0])


def test_the_rise_rate_is_the_mean_rise_over_the_window() -> None:
    """50 m/s for 4 s reaches 200 m: the ground there, interpolated between the rows at 100
    and 300 m (10 and 30 m), is 20 m, so 20 m in 4 s = 5 m/s. A row exactly at the reach
    needs no interpolation, and a point without a lateral offset counts as on the track."""
    assert _rise("{{100, 10, 0}, {300, 30, 0}}") == pytest.approx(5.0, abs=1e-12)
    assert _rise("{{100, 10}, {200, 24}, {300, 30}}") == pytest.approx(6.0, abs=1e-12)
    # The ground beneath is the start: 12 m beneath, 20 m at the reach.
    assert _rise("{{100, 10, 0}, {300, 30, 0}}", ground="12.0") == pytest.approx(
        2.0, abs=1e-12
    )


def test_a_grid_that_ends_before_the_window_uses_its_farthest_row() -> None:
    """Reach 200 m, the grid ends at 150 m (15 m): that row over its own distance,
    50 m/s x 15 / 150 = 5 m/s."""
    assert _rise("{{50, 2, 0}, {150, 15, 0}}") == pytest.approx(5.0, abs=1e-12)


def test_falling_ground_gives_no_rise() -> None:
    """Rises only: the ground falling 20 m over the window gives 0, never a negative rate."""
    assert _rise("{{100, -10, 0}, {300, -30, 0}}") == 0.0


def test_only_the_ground_on_the_track_counts() -> None:
    """U49: a rise 150 m to the side (past the 100 m half-width) gives 0; the same rise 90 m
    to the side counts."""
    assert _rise("{{100, 10, 150}, {300, 30, -150}}") == 0.0
    assert _rise("{{100, 10, 90}, {300, 30, -90}}") == pytest.approx(5.0, abs=1e-12)


@pytest.mark.parametrize(
    "terrain",
    [
        "{{0/0, 10, 0}, {300, 30, 0}}",
        "{{1/0, 10, 0}, {300, 30, 0}}",
        "{{100, 0/0, 0}, {300, 30, 0}}",
        "{{100, -1/0, 0}, {300, 30, 0}}",
        "{{100, 10, 0/0}, {300, 30, 0}}",
        "{{100, 10, 1/0}, {300, 30, 0}}",
    ],
)
def test_a_non_finite_point_gives_no_rise(terrain: str) -> None:
    """A non-finite distance, height or lateral offset anywhere in the grid: "no rise", the
    same as a missing grid."""
    assert _rise(terrain) == 0.0


@pytest.mark.parametrize(
    ("ground", "v"),
    [("0/0", "50.0"), ("1/0", "50.0"), ("0.0", "0/0"), ("0.0", "1/0"), ("0.0", "2.9")],
)
def test_a_bad_ground_or_speed_gives_no_rise(ground: str, v: str) -> None:
    """A non-finite ground beneath or speed, or a speed under `terrain_min_speed_mps` (3):
    0."""
    assert _rise("{{100, 10, 0}, {300, 30, 0}}", ground=ground, v=v) == 0.0


#: DCS embeds Lua 5.1. The suite prefers LuaJIT, whose `math.max(0/0, 0.0)` is 0; in PUC Lua
#: (5.1, and 5.5, which shares the rule) it is NaN. So with the helper's guards gone and its
#: last line a `math.max`, LuaJIT still gives 0 and DCS would get NaN. These cases run where
#: that difference shows. (Measured 2026-12-01: guards deleted, `math.max` return: 4 of these
#: red under lua5.5, all green under LuaJIT.)
_PUC_LUA = ("lua5.1", "lua5.5")


@pytest.mark.parametrize(
    ("terrain", "ground"),
    [
        ("{{100, 10, 0}, {300, 30, 0}}", "0/0"),
        ("{{100, 10, 0}, {300, 30, 0}}", "1/0"),
        ("{{100, 0/0, 0}, {300, 30, 0}}", "0.0"),
        ("{{100, 10, 0}, {300, 0/0, 0}}", "0.0"),
        ("{{100, -1/0, 0}, {300, 30, 0}}", "0.0"),
        ("{{0/0, 10, 0}, {300, 30, 0}}", "0.0"),
        ("{{100, 10, 0/0}, {300, 30, 0}}", "0.0"),
    ],
)
def test_a_non_finite_ground_or_height_gives_no_rise_under_puc_lua(
    terrain: str, ground: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review 2026-12-01 s14 design pass, required fix 4: the non-finite ground and height
    cases give 0 under a PUC Lua as well, not only under LuaJIT. Skipped without one."""
    if all(shutil.which(tool) is None for tool in _PUC_LUA):
        pytest.skip(f"no PUC Lua on PATH (tried: {', '.join(_PUC_LUA)})")
    monkeypatch.setattr(law, "_EXEC_TOOLS", _PUC_LUA)
    assert _rise(terrain, ground=ground) == 0.0


def test_the_look_ahead_switch_turns_the_rise_off() -> None:
    """Review 2026-12-01 s14 design pass, required fix 3 (c): with `terrain_lookahead_enabled`
    false the helper gives 0 for a grid that otherwise rises at 5 m/s."""
    terrain = "{{100, 10, 0}, {300, 30, 0}}"
    assert _rise(terrain) == pytest.approx(5.0, abs=1e-12)
    assert _rise(terrain, extra="PROFILE.terrain_lookahead_enabled = false") == 0.0


def test_a_failed_asl_read_gives_no_early_climb() -> None:
    """Review 2026-12-01 s14 design pass, required fix 3 (c): with `measured.asl_valid` false
    (an ASL read that failed), one law step over a rising grid leaves `w_tf` at 0; the same
    step with it true starts the climb."""
    lines = law._s12_run("""
local function w_tf(asl_valid)
    local state, measured = new_flight(200.0, 100.0)
    measured.terrain = { { 100.0, 10.0, 0.0 }, { 300.0, 30.0, 0.0 } }
    measured.asl_valid = asl_valid
    local nxt = flight_control.law_update(state, DT, measured, LIMITS, PROFILE)
    return nxt.w_tf
end
print(w_tf(true), w_tf(false))
""")
    valid, invalid = (float(x) for x in lines[0].split())
    assert valid > 0.0, valid
    assert invalid == 0.0, invalid


def test_out_of_power_the_balance_counts_the_ground_rise_as_climb_wanted() -> None:
    """Review 2026-12-01 s14 design pass, optional refinement 2 (`w_target + w_tf`): at the
    goal height, collective on its stop, level, over ground rising 5 %, the climb still to get
    is the ground's rise, so the power balance holds the acceleration back (measured share
    0.48). Over flat ground the same step allows all of it."""
    lines = law._s12_run("""
local function step(slope)
    local state, measured = new_flight(200.0, 100.0)
    state = flight_control.law_apply_goal(state, { alt_m = 100.0, alt_ref = "agl", ias_kmh = 240.0 }, LIMITS, PROFILE)
    measured.terrain = { { 100.0, slope * 100.0, 0.0 }, { 300.0, slope * 300.0, 0.0 } }
    state.u_c = 1.0
    if slope > 0.0 then state.w_tf, state.w_ref = 2.0, 2.0 end
    local nxt = flight_control.law_update(state, DT, measured, LIMITS, PROFILE)
    return nxt.w_tf, nxt.dbg_accel_scale, tostring(nxt.dbg_power_limited)
end
print(step(0.05))
print(step(0.0))
""")
    w_tf, share, limited = lines[0].split()
    _, flat_share, flat_limited = lines[1].split()
    assert (limited, flat_limited) == ("true", "true")
    assert float(w_tf) > 1.0, w_tf
    assert float(share) < 0.6, share  # without `w_tf` in the balance: 1.0
    assert float(flat_share) == 1.0, flat_share


@pytest.mark.parametrize("window", ["0.0", "-1.0", "0/0", "nil"])
def test_window_off_or_broken_gives_no_rise(window: str) -> None:
    """`terrain_follow_window_s` at its off value 0, below it, non-finite or missing: 0."""
    extra = f"PROFILE.terrain_follow_window_s = {window}"
    assert _rise("{{100, 10, 0}, {300, 30, 0}}", extra=extra) == 0.0


#: The toy plant over a 30 m rise over 600 m from x = 2000 m at 200 km/h ("altitude 100"), with
#: the window as named. Prints per step: `w_tf`, `tf_mode`, whether in a break; then the lowest
#: `w_tf` seen. `__SETUP__` runs after the take.
_ITEM1_RISE = """
PROFILE.terrain_follow_window_s = __WINDOW__
P.ground_fn = function(x)
    if x < 2000.0 then return 0.0 end
    if x > 2600.0 then return 30.0 end
    return 30.0 * (x - 2000.0) / 600.0
end
local state, measured = new_flight(200.0, 100.0)
__SETUP__
local min_w_tf = 0.0
for i = 1, 30 * 90 do
    state = fly_step(state, measured)
    min_w_tf = math.min(min_w_tf, state.w_tf)
    print(state.w_tf, state.tf_mode, tostring(state.rate_override_deg_s ~= nil))
end
print(min_w_tf)
"""


def _item1_rise(window: str = "4.0", setup: str = "") -> list[list[str]]:
    lines = law._s12_run(
        _ITEM1_RISE.replace("__WINDOW__", window).replace("__SETUP__", setup)
    )
    assert float(lines[-1]) >= 0.0, "w_tf went negative"
    return [line.split() for line in lines[:-1]]


def test_the_early_climb_acts_over_a_rise_and_never_goes_negative() -> None:
    """The scenario the other item-1 tests switch parts of off: with the window at 4 s the
    early climb does act (`w_tf` > 0), and it is never negative."""
    assert max(float(r[0]) for r in _item1_rise()) > 0.5


def test_window_zero_keeps_w_tf_at_zero_on_every_step() -> None:
    """The off value: no routine early climb at all."""
    assert all(float(r[0]) == 0.0 for r in _item1_rise(window="0.0"))


def test_a_barometric_goal_gets_no_early_climb() -> None:
    """A barometric goal: `w_tf` is 0 on every step (ground avoidance is its early climb)."""
    rows = _item1_rise(
        setup=(
            'state = flight_control.law_apply_goal(state, { alt_m = 100.0, alt_ref = "baro" },'
            " LIMITS, PROFILE)"
        )
    )
    assert all(float(r[0]) == 0.0 for r in rows)


def test_in_a_break_w_tf_aims_at_zero() -> None:
    """A break commanded as the rise enters the window (x = 1800 m, about 32 s in): `w_tf`
    has been climbing and slews back to 0 inside the break, and never rises in it."""
    lines = law._s12_run("""
PROFILE.terrain_follow_window_s = 4.0
P.ground_fn = function(x) if x < 1800.0 then return 0.0 end return 0.1 * (x - 1800.0) end
local state, measured = new_flight(200.0, 100.0)
local rose_in_break, at_break, last = false, nil, nil
for i = 1, 30 * 50 do
    local before = state.w_tf
    if P.x > 1900.0 and at_break == nil then
        state = flight_control.law_apply_goal(state, { heading_deg = 90.0, turn_rate_deg_s = 40.0 }, LIMITS, PROFILE)
        at_break = before
    end
    state = fly_step(state, measured)
    if at_break ~= nil and state.rate_override_deg_s ~= nil then
        if state.w_tf > before then rose_in_break = true end
        last = state.w_tf
    end
end
print(at_break, tostring(rose_in_break), last)
""")
    at_break, rose, last = lines[0].split()
    assert float(at_break) > 0.5, at_break
    assert rose == "false"
    assert float(last) == 0.0, last


def test_in_hold_w_tf_stays_at_zero() -> None:
    """An 8 m bump at "altitude 100" stays inside the 10 % rule: he holds level over it in
    HOLD, and `w_tf` is 0 on every step (its target is 0 in HOLD)."""
    lines = law._s12_run("""
PROFILE.terrain_follow_window_s = 4.0
P.ground_fn = function(x)
    if x > 2000.0 and x < 2400.0 then return 8.0 * math.sin((x - 2000.0) / 400.0 * math.pi) end
    return 0.0
end
local state, measured = new_flight(200.0, 100.0)
local nonzero, hold_over_bump = 0, 0
for i = 1, 30 * 60 do
    state = fly_step(state, measured)
    if state.w_tf ~= 0.0 then nonzero = nonzero + 1 end
    if P.x > 2000.0 and P.x < 2400.0 and state.tf_mode == "hold" then
        hold_over_bump = hold_over_bump + 1
    end
end
print(nonzero, hold_over_bump)
""")
    nonzero, hold_over_bump = (int(x) for x in lines[0].split())
    assert hold_over_bump > 0, "never in HOLD over the bump: the scenario tests nothing"
    assert nonzero == 0, nonzero


def test_a_commanded_climb_over_flat_ground_keeps_w_tf_at_exactly_zero() -> None:
    """A goal is not terrain: a climb 128 -> 265 m at 150 km/h over flat ground (grid
    present, all at 0 m) never moves `w_tf` off 0."""
    lines = law._s12_run("""
PROFILE.terrain_follow_window_s = 4.0
P.ground_fn = function(x) return 0.0 end
local state, measured = new_flight(150.0, 128.0)
state = flight_control.law_apply_goal(state, { alt_m = 265.0, alt_ref = "agl" }, LIMITS, PROFILE)
local nonzero, max_h = 0, 0.0
for i = 1, 30 * 90 do
    state = fly_step(state, measured)
    if state.w_tf ~= 0.0 then nonzero = nonzero + 1 end
    max_h = math.max(max_h, measured.h_m)
end
print(nonzero, max_h)
""")
    nonzero, max_h = lines[0].split()
    assert float(max_h) > 250.0, max_h  # the climb happened
    assert int(nonzero) == 0, nonzero


# Item 1 at the shipped window (4 s), against the plan's table ("design, T = 4 s").


@pytest.mark.parametrize(
    ("length_m", "highest_m"),
    [(300.0, 115.0), (600.0, 110.0), (1200.0, 110.0)],
)
def test_altitude_100_over_a_30_m_rise_climbs_just_in_time(
    length_m: float, highest_m: float
) -> None:
    """At "altitude 100", 200 km/h, over a 30 m rise from x = 2000 m: the early climb keeps him
    over 90 m, and over 300 m (a 10 % slope) under 115 m, over 600 and 1200 m under 110 m.
    Measured: 91.5 / 111.0, 92.0 / 105.5, 95.0 / 102.7 (lowest / highest); before (the gated
    branch): 77.3 / 101.9, 79.2 / 105.2, 88.8 / 101.4."""
    lines = law._s12_run(f"""
P.ground_fn = function(x)
    if x < 2000.0 then return 0.0 end
    if x > 2000.0 + {length_m} then return 30.0 end
    return 30.0 * (x - 2000.0) / {length_m}
end
local state, measured = new_flight(200.0, 100.0)
local lo, hi = 1e9, -1e9
for i = 1, 30 * 90 do
    state = fly_step(state, measured)
    lo = math.min(lo, measured.h_m); hi = math.max(hi, measured.h_m)
end
print(lo, hi)
""")
    lo, hi = (float(x) for x in lines[0].split())
    assert lo > 90.0, lo
    assert hi < highest_m, hi


def test_a_descent_over_an_upslope_ends_at_the_goal() -> None:
    """Descent 200 -> 100 m at 200 km/h over a steady 5 % upslope: after 120 s he is within
    10 % of 100 m. Measured 100.0; before: 77.9 (the reference ran in the wrong frame)."""
    lines = law._s12_run("""
P.ground_fn = function(x) return 0.05 * x end
local state, measured = new_flight(200.0, 200.0)
state = flight_control.law_apply_goal(state, { alt_m = 100.0, alt_ref = "agl" }, LIMITS, PROFILE)
for i = 1, 30 * 120 do state = fly_step(state, measured) end
print(measured.h_m)
""")
    assert abs(float(lines[0]) - 100.0) <= 10.0, lines[0]


def test_a_climb_over_rolling_ground_does_not_overshoot() -> None:
    """A climb 128 -> 265 m at 150 km/h over the +-8 m rolling ground (sortie 11's shape): the
    highest point is no more than 5 % past the goal plus the terrain's own swing (8 m).
    Measured 272.8; before 273.5; the M3 law's look-ahead reached 310.6 (plan)."""
    lines = law._s12_run(
        law._S12_ROLLING_GROUND_LUA
        + """
local state, measured = new_flight(150.0, 128.0)
state = flight_control.law_apply_goal(state, { alt_m = 265.0, alt_ref = "agl" }, LIMITS, PROFILE)
local hi = -1e9
for i = 1, 30 * 120 do
    state = fly_step(state, measured)
    hi = math.max(hi, measured.h_m)
end
print(hi)
"""
    )
    assert float(lines[0]) <= 265.0 * 1.05 + 8.0, lines[0]


# U48 (user, 2026-12-01: "OK for U48-50"): outside a break, floor protection's arrest line is
# `floor_dip_tolerance_frac` (shipped 0.05) under the floor.


def test_u48_ten_minutes_at_the_floor_call_no_protection() -> None:
    """Ten minutes holding "altitude 50" from the same slightly low take as item 2's test:
    floor protection never binds, and the start's dip stays inside the user's 10 % (45 m).
    Measured: 0 edges, lowest 48.77. With the line at the floor (item 2 alone): 37 short
    episodes with no real sink behind them, lowest 49.58."""
    min_h, on, edges = law._s12_run(_ITEM2_TEN_MINUTES.replace("__EXTRA__", ""))[
        0
    ].split()
    assert int(edges) == 0, (edges, on)
    assert float(min_h) >= 45.0, min_h


@pytest.mark.parametrize("gust", [-3.0, -6.0])
def test_u48_a_gust_at_the_floor_dips_inside_ten_percent_and_comes_back(
    gust: float,
) -> None:
    """A 3 and a 6 m/s gust at "altitude 50": the dip stays inside the user's 10 % for the
    floor (45 m) and the height is back within 1 m of 50 by 45 s after the gust. Measured:
    lowest 47.19 and 46.37, then 50.04 and 50.09. (Thirty seconds after, the 6 m/s gust's
    settle is still swinging through 48.93.) The stick counter of BL-B150 Stage 1 is off, as
    this plant has nothing for it to cancel; on, the 6 m/s gust dips to 44.42."""
    h, min_h = law._s12_run(
        law._S12_COUNTER_OFF_LUA
        + _ITEM2_GUST.replace("__GUST__", str(gust))
        .replace("PROFILE.floor_dip_tolerance_frac = __DIP__", "")
        .replace("__T__", "61")
    )[0].split()
    assert float(min_h) >= 45.0, min_h
    assert abs(float(h) - 50.0) <= 1.0, h


#: The same gust at "altitude 50", shipped profile, seen from the high side: the highest height
#: from the end of the gust (16 s) to 61 s.
_ITEM2_GUST_HIGH = """
P.extra_w = 0.0
local max_h = -1e9
local state, measured = new_flight(200.0, 50.0)
for i = 1, 30 * 61 do
    local t = i * DT
    P.extra_w = (t > 10.0 and t <= 16.0) and __GUST__ or 0.0
    state = fly_step(state, measured)
    if t > 16.0 then max_h = math.max(max_h, measured.h_m) end
end
print(max_h)
"""


@pytest.mark.parametrize(
    "gust",
    [
        -3.0,
        pytest.param(
            -6.0,
            marks=pytest.mark.xfail(
                strict=True,
                reason=(
                    "review 2026-12-01 s14 design pass, required fix 1: item 2 (a) hands the "
                    "floor arrest's collective to the routine law intact, and he climbs through "
                    "the set height (57.42 m; U48 at 0: 59.89). Awaiting the user's decision."
                ),
            ),
        ),
    ],
)
def test_after_a_gust_at_the_floor_the_height_does_not_balloon_past_ten_percent(
    gust: float,
) -> None:
    """The high side of the gust at "altitude 50" (review 2026-12-01 s14 design pass,
    required fix 1 (i)): after the gust the highest point stays inside the user's 10 % of the
    set AGL, 55 m. Measured: 52.14 after the 3 m/s gust; 57.42 after the 6 m/s one, about 8 s
    after it (before item 2 (a): 52.94)."""
    lines = law._s12_run(_ITEM2_GUST_HIGH.replace("__GUST__", str(gust)))
    assert float(lines[0]) <= 55.0, lines[0]


def test_u48_the_dip_is_held_to_a_tenth_of_the_floor() -> None:
    """U48's 0..0.1 hold on `floor_dip_tolerance_frac` (review 2026-12-01 s14 design pass,
    required fix 3 (a)). At 44.9 m sinking 0.5 m/s, "altitude 50": a profile value of 0.5 or
    0.12 flies as 0.1, an arrest line of 45 m, so floor protection binds. Unheld, the lines
    would be 25 m and 44 m, and it would not."""
    lines = law._s12_run("""
local function binds(dip)
    PROFILE.floor_dip_tolerance_frac = dip
    local state, measured = new_flight(200.0, 44.9)
    state = flight_control.law_apply_goal(state, { alt_m = 50.0, alt_ref = "agl" }, LIMITS, PROFILE)
    measured.w_mps = -0.5
    return tostring(flight_control.law_update(state, DT, measured, LIMITS, PROFILE).floor_binding)
end
print(binds(0.5), binds(0.12), binds(0.1))
""")
    assert lines[0].split() == ["true", "true", "true"]


def test_u48_the_line_is_under_the_floor_outside_a_break_only() -> None:
    """At 49.5 m, sinking 0.5 m/s, "altitude 50": outside a break floor protection does not
    bind (the line is 47.5 m), and at the off value 0 it does (the line is the floor). In a
    break the line is the break's own floor (50 m here) whatever the fraction."""
    lines = law._s12_run("""
local function binds(dip, brk)
    PROFILE.floor_dip_tolerance_frac = dip
    local state, measured = new_flight(200.0, 49.5)
    state = flight_control.law_apply_goal(state, { alt_m = 50.0, alt_ref = "agl" }, LIMITS, PROFILE)
    if brk then
        state = flight_control.law_apply_goal(state, { heading_deg = 90.0, turn_rate_deg_s = 40.0 }, LIMITS, PROFILE)
    end
    measured.w_mps = -0.5
    return tostring(flight_control.law_update(state, DT, measured, LIMITS, PROFILE).floor_binding)
end
print(binds(0.05, false), binds(0.0, false), binds(0.05, true), binds(0.0, true))
""")
    assert lines[0].split() == ["false", "true", "true", "true"]


def test_u48_off_value_restores_the_law_before_it() -> None:
    """`floor_dip_tolerance_frac` 0 (the hand profile's) is the law before U48 bit for bit:
    U38's off-switch scenario ("altitude 40" over bumps, where floor protection binds) matches
    its recording, taken on the law before U48 (`b1a4243e`). 0.05 changes it; a negative or
    non-finite value reads as 0; above 0.1 is held at 0.1."""
    recorded = law._S12_U38_OFF_DIGEST
    assert law._s12_u38_off_digest() == recorded
    assert (
        law._s12_u38_off_digest("PROFILE.floor_dip_tolerance_frac = 0.05") != recorded
    )
    for bad in ("0/0", "1/0", "-1/0", "-0.5"):
        assert (
            law._s12_u38_off_digest(f"PROFILE.floor_dip_tolerance_frac = {bad}")
            == recorded
        ), bad
    assert law._s12_u38_off_digest(
        "PROFILE.floor_dip_tolerance_frac = 0.5"
    ) == law._s12_u38_off_digest("PROFILE.floor_dip_tolerance_frac = 0.1")


# Terrain trigger amendment (`plans/flight-lift-vector/plan.md`, "Amendment: terrain trigger
# against the early climb", 2026-12-01): terrain protection binds whenever the ground ahead
# needs a climb the routine reference will not have by the end of the step, however hard the
# routine law is already pulling. Shipped profile, toy plant.

#: Test 1's scenario: "altitude 50" at 200 km/h toward a ridge at x = 1500 m (slope 0.5,
#: 100 m high). The grid reads flat until the ridge is 300 m ahead. Prints: steps after the
#: reveal on which the ground asked for more climb rate than the new reference had and
#: protection did not bind; steps after the reveal on which `w_tf` rose; `w_ref` 1 s and 2 s
#: after the reveal; the lowest AGL from x = 1000 m to past the ridge.
_LATE_REVEAL = """
P.ground_fn = function(x)
    if x < 1500 then return 0 end
    return math.min((x - 1500) * 0.5, 100.0)
end
local state, measured = new_flight(200.0, 50.0)
local min_h, unmet, slew_steps, t_reveal, w_1s, w_2s = 1e9, 0, 0, nil, nil, nil
for i = 1, 60 * 30 do
    local t = i * DT
    local w_tf_before = state.w_tf
    local nxt = flight_control.law_update(state, DT, measured, LIMITS, PROFILE)
    local wf = nxt.dbg_terrain_w_floor
    if wf ~= nil and t_reveal == nil then t_reveal = t end
    if t_reveal ~= nil then
        if nxt.w_tf > w_tf_before then slew_steps = slew_steps + 1 end
        if wf ~= nil and wf > 0.0 and wf > nxt.w_ref and not nxt.terrain_binding then
            unmet = unmet + 1
        end
    end
    state = nxt
    if t_reveal ~= nil then
        if w_1s == nil and t >= t_reveal + 1.0 then w_1s = state.w_ref end
        if w_2s == nil and t >= t_reveal + 2.0 then w_2s = state.w_ref end
    end
    plant_step(measured, flight_control.law_outputs(state, measured, PROFILE), DT)
    if P.x < 1500 - 300 then
        local pts = {}
        for d = 100, 1500, 100 do pts[#pts + 1] = { d, 0.0 } end
        measured.terrain = pts
    end
    if P.x > 1000 and P.x < 3200 then min_h = math.min(min_h, measured.h_m) end
end
print(unmet, slew_steps, w_1s, w_2s, min_h)
"""


def test_a_ridge_seen_late_gets_protection_while_the_early_climb_slews() -> None:
    """Test 1, the reviewer's late-reveal probe. While `w_tf` slews up the routine demand sits
    on the trigger's 1.0 cap, and before the amendment protection could not bind however far the
    ground outran the reference: 131 such steps, `w_ref` 1.6 and 3.2 m/s one and two seconds
    after the reveal, lowest 18.6 m. Now: none, 5.2 and 10.2 m/s, 23.9 m (the base's figure,
    before `w_tf`). `w_tf` rose on 133 steps, so the scenario does exercise the slew. The stick
    counter of BL-B150 Stage 1 is off, as this plant has nothing for it to cancel; on, 20.8 m."""
    unmet, slew_steps, w_1s, w_2s, min_h = law._s12_run(
        law._S12_COUNTER_OFF_LUA + _LATE_REVEAL
    )[0].split()
    assert int(slew_steps) >= 100, slew_steps
    assert int(unmet) == 0, unmet
    assert float(w_1s) >= 4.0, w_1s
    assert float(w_2s) >= 9.0, w_2s
    assert float(min_h) >= 22.0, min_h


def test_a_commanded_climb_toward_a_ridge_gets_protection() -> None:
    """Test 2. "Altitude 50" at 200 km/h, "altitude 250" given at x = 700 m, a 300 m ridge of
    slope 0.7 from x = 1500 m (full grid). The climb pins the shaper's demand on the trigger's
    cap and the routine band holds the reference at 8 m/s, which before the amendment kept
    protection off for the rest of the climb: lowest 3.7 m (21.9 m before `w_tf`). Now 68.9 m,
    with 2 protection edges. The edge bound guards the clause's `w_hi` term: without it
    protection lets go whenever the reference catches `w_floor` and binds again (52 edges)."""
    lines = law._s12_run("""
P.ground_fn = function(x)
    if x < 1500 then return 0 end
    return math.min((x - 1500) * 0.7, 300.0)
end
local state, measured = new_flight(200.0, 50.0)
local min_h, edges, prev, stepped = 1e9, 0, false, false
for i = 1, 60 * 30 do
    if not stepped and P.x >= 700.0 then
        state = flight_control.law_apply_goal(state, { alt_m = 250.0, alt_ref = "agl" }, LIMITS, PROFILE)
        stepped = true
    end
    state = fly_step(state, measured)
    if state.terrain_binding ~= prev then edges = edges + 1 end
    prev = state.terrain_binding
    if P.x > 1000 and P.x < 1500 + 300 / 0.7 + 1500 then min_h = math.min(min_h, measured.h_m) end
end
print(min_h, edges)
""")
    min_h, edges = lines[0].split()
    assert float(min_h) >= 50.0, min_h
    assert int(edges) <= 10, edges


def test_shipped_profile_flat_ground_with_a_sink_gives_no_terrain_demand() -> None:
    """Test 3, the user's "flat terrain must produce no terrain demand"
    (`docs/acceptance/2026-11-29-sortie-feedback.md`) as the shipped profile meets it: relief
    under 10 % of the floor clearance (U38, 5 m) gives no `w_floor` at all, so neither the
    capped test nor the new clause is reached, whatever the sink."""
    lines = law._s12_run("""
for _, relief in ipairs({ 0.5, 4.9 }) do
    for _, w in ipairs({ -3.0, -5.0, -8.0 }) do
        local state, measured = new_flight(150.0, 100.0)
        measured.w_mps = w
        state = flight_control.law_init_at_take(measured, LIMITS, { pitch = 0, roll = 0, pedals = 0, collective = 0.2 },
            { heading_deg = 0.0, alt_m = 100.0, alt_ref = "R" }, PROFILE)
        measured.terrain = { { 300.0, relief }, { 600.0, relief }, { 900.0, relief } }
        local n = flight_control.law_update(state, DT, measured, LIMITS, PROFILE)
        print(relief, w, tostring(n.dbg_terrain_w_floor), tostring(n.terrain_binding))
    end
end
""")
    assert len(lines) == 6, lines
    for line in lines:
        _relief, _w, w_floor, binding = line.split()
        assert (w_floor, binding) == ("nil", "false"), line


#: The combined break-and-ridge case (`implementation-s14-design-pass.md`, "Terrain trigger
#: amendment"): a 180 degree break from 120 m AGL at 217 km/h near the 50 m floor, the bank
#: costing lift (`__BS__` m/s at full bank, `_ITEM3_BREAK`'s form), and a ridge from track
#: distance `__X0__` rising at `__SLOPE__` to a flat top `__HEIGHT__` high (full grid). Prints
#: the highest AGL in the 20 s after roll-out, the highest AGL over the ridge's flat top in the
#: 30 s after roll-out (-1e9 when he is not over it then), and the lowest AGL of the run.
_COMBINED_BREAK = """
P.ground_fn = function(x)
    if x < __X0__ then return 0 end
    return math.min((x - __X0__) * __SLOPE__, __HEIGHT__)
end
local state, measured = new_flight(217.0, 120.0, 0.25)
state = flight_control.law_apply_goal(state, { heading_deg = 180.0, turn_rate_deg_s = 40.0 }, LIMITS, PROFILE)
local first_bind, ended, max20, top, min_all = nil, nil, -1e9, -1e9, 1e9
for i = 1, 30 * 70 do
    P.extra_w = -__BS__ * math.min(math.abs(measured.bank_deg) / PROFILE.break_max_bank_deg, 1.0)
    state = fly_step(state, measured)
    min_all = math.min(min_all, measured.h_m)
    if state.rate_override_deg_s ~= nil then
        if state.floor_binding and first_bind == nil then first_bind = i end
    elseif first_bind ~= nil then
        if ended == nil then ended = i end
        if i <= ended + 30 * 20 then max20 = math.max(max20, measured.h_m) end
        if i <= ended + 30 * 30 and P.ground_fn(P.x) >= __HEIGHT__ then
            top = math.max(top, measured.h_m)
        end
    end
end
print(tostring(ended ~= nil), max20, top, min_all)
"""


def _combined_break(bs: float, x0: float, height: float, slope: float) -> list[str]:
    body = (
        _COMBINED_BREAK.replace("__BS__", str(bs))
        .replace("__X0__", str(x0))
        .replace("__HEIGHT__", str(height))
        .replace("__SLOPE__", str(slope))
    )
    return law._s12_run(law._S12_COUNTER_OFF_LUA + body)[0].split()


@pytest.mark.parametrize("bs", [6.0, 9.0, 12.0])
def test_a_break_near_the_floor_over_flat_ground_ends_inside_u52(bs: float) -> None:
    """U52 (user, 2026-12-01: "that is OK"): after a break near a 50 m floor over flat ground
    the highest point in the 20 s after roll-out is 77-82 m. Measured 77.13 / 82.15 / 75.25 for
    a bank sink of 6 / 9 / 12 m/s, the same with the clause on or off (`w_floor` is nil over
    flat ground). The break's floor holds: lowest 50.00 / 50.01 / 49.63.

    BL-B150 Stage 1 (the stick counter off in this uncoupled plant): the raise lag lengthens the
    floor arrest and the one-way window keeps what it raised, so the 6 m/s case tops out at 92 m.
    U52's figure is superseded (2026-12-03) and re-measured in that amendment's Stage 3, which
    takes the protective arrest out of a break over flat ground; until then the bound is 95 m."""
    ended, max20, _top, min_all = _combined_break(bs, 0.0, 0.0, 0.5)
    assert ended == "true"
    assert float(max20) <= 95.0, max20
    assert float(min_all) >= 49.0, min_all


@pytest.mark.parametrize(
    ("bs", "lowest_min", "top_max"),
    [
        # The worst case: through the ground with the clause off (-21.05), 18.07 with it on.
        (12.0, 15.0, 81.0),
        # The plan's item-3 sink: 23.80 off, 63.34 on; top 154.76, U51's kept height.
        (9.0, 60.0, 158.0),
    ],
)
def test_a_ridge_on_the_roll_out_of_a_break_near_the_floor(
    bs: float, lowest_min: float, top_max: float
) -> None:
    """The combined break-and-ridge case: a break near the 50 m floor with a ridge on the
    roll-out (from x = 1700 m, slope 0.7, 100 m high). Before the amendment terrain protection
    stayed locked out behind the break's own demand. With a 12 m/s bank sink the aircraft went
    into the ground (lowest -21.05 m); now he clears it (18.07 m). With 9 m/s: 23.80 m, now
    63.34 m.

    The cost is height. Protection climbs him inside the break, the break holds the collective
    to its end (U50), and the break's end keeps the height reached as the new goal (Decision 29
    revised). U51 (user, 2026-12-01): "when the turn ends, just maintain whatever altitude we
    currently have. It is then Players responsibility to command desired altitude. Keep the
    terrain avoidance." So he follows the ridge's top at that height: 154.76 m AGL with the 9
    m/s sink, 77.83 m with 12 m/s. Bounds are those figures plus about 3 m; the U52 test above
    has the flat-ground side."""
    ended, _max20, top, min_all = _combined_break(bs, 1700.0, 100.0, 0.7)
    assert ended == "true"
    assert float(min_all) >= lowest_min, min_all
    assert float(top) > 0.0, (
        "never over the ridge top after roll-out: the case tests nothing"
    )
    assert float(top) <= top_max, top
