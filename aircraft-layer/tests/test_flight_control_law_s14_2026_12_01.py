"""Demonstration tests for the sortie-14 diagnosis of mode 1's flight-control law
(`plans/flight-lift-vector/debug-2026-12-01-s14.md`).

Petrobrain is a hobby add-on for the DCS World video game; the law under test flies the
simulated Mi-24P.

Each test states the behaviour the diagnosis asks for and is marked `xfail`, because the law
as diagnosed (`2696a5fa`) does not have it. They change no law code. When a cause is fixed,
its test starts passing and `strict=True` turns that into a failure, which is the cue to
remove the marker. The toy plant is the sortie-12 batch's own (`_S12_PLANT_LUA`): simple and
qualitative, so every line here is about direction and rough size, not DCS numbers. The DCS
frames each test stands for are named in the note.
"""

from __future__ import annotations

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


@pytest.mark.xfail(
    strict=True,
    reason="s14 cause 2: the power balance is a relay on u_c >= 0.999, so the allowed "
    "acceleration steps 1.0 <-> 0.2 each time the collective touches its stop",
)
def test_level_acceleration_does_not_switch_the_power_balance_on_and_off() -> None:
    """Observation 2 (s14b, t = 116.2-123.1). A level 150 -> 240 km/h at the acceleration
    limit body-layer sends (2.0 m/s^2), in a plant whose collective cannot quite hold the
    height at that nose angle. The balance may come on and go off (2 flips); it must not
    cycle."""
    lines = law._s12_run("""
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
""")
    assert int(lines[0]) <= 2, lines[0]  # measured at diagnosis: 10 (DCS: 4 in 7 s)


#: A 90 degree break from 300 m at 217 km/h with 6 m/s of extra sink (a stand-in for the lift
#: the bank costs, which this plant does not model), so floor protection binds in the turn.
_S14_BREAK = """
P.extra_w = -6.0
local state, measured = new_flight(217.0, 300.0, 0.25)
state = flight_control.law_apply_goal(state, { heading_deg = 90.0, turn_rate_deg_s = 40.0 }, LIMITS, PROFILE)
local prev_uc, max_drop, was_fb, max_w_ref_at_bind = state.u_c, 0.0, false, -99.0
for i = 1, 30 * 40 do
    local w_before = measured.w_mps
    state = fly_step(state, measured)
    if state.rate_override_deg_s ~= nil then
        max_drop = math.max(max_drop, prev_uc - state.u_c)
    end
    if state.floor_binding and not was_fb and w_before < 0.0 then
        max_w_ref_at_bind = math.max(max_w_ref_at_bind, state.w_ref)
    end
    was_fb = state.floor_binding
    prev_uc = state.u_c
end
print(max_drop / DT, max_w_ref_at_bind)
"""


def test_a_break_never_steps_the_collective_down_faster_than_a_lever_moves() -> None:
    """Observation 3 (s14c, t = 134.619: `u_c` 0.960 -> -0.003 in one law step, -24.7 /s;
    left break t = 86.77: 0.285 -> -0.355). In a break the law's own collective never falls
    faster than the fastest lever movement the profile already names
    (`collective_ff_rate_max_per_s`, 0.8 /s; the pilot's fastest measured drop was 1.1 /s)."""
    lines = law._s12_run(_S14_BREAK)
    max_drop_per_s = float(lines[0].split()[0])
    assert max_drop_per_s <= 0.8 + 1e-6, max_drop_per_s  # measured at diagnosis: 7.0 /s


@pytest.mark.xfail(
    strict=True,
    reason="fix 3b as specified is the governor form, max(sink + w_ref_lead_max_mps, 0): with "
    "fix 3a also in, the break re-binds once nearly level (sinking 0.8 m/s, t = 15.2 s) and "
    "w_ref starts at +1.2, inside that lead but over this test's 0.5. Threshold or shape: "
    "orchestrator's call (implementation-s14-fixes.md). Fix 3b alone on 2696a5fa: 0.03",
)
def test_floor_protection_in_a_break_starts_from_the_sink_not_a_wound_reference() -> (
    None
):
    """Observation 3 (s14c right break, t = 132.396: `w_ref` +6.2 m/s while sinking 9.2 m/s;
    left break, t = 83.592: 0.0, only because the engines were at 89.7 % and the schedule cut
    the rate). When floor protection takes over a sinking aircraft in a break, the reference
    it starts from is no higher than level flight plus one step of its own demand."""
    lines = law._s12_run(_S14_BREAK)
    max_w_ref_at_bind = float(lines[0].split()[1])
    assert max_w_ref_at_bind <= 0.5, max_w_ref_at_bind  # measured at diagnosis: 12.0


def test_floor_protection_in_a_break_from_a_real_sink_starts_level() -> None:
    """Fix 3b, the s14c shape: a bind that catches the aircraft sinking faster than the
    governor's own lead (`w_ref_lead_max_mps`, 2 m/s) starts from a reference no higher than
    level flight plus one step of the floor's demand, not from one the released break wound
    up. Shallower binds are the governor's lead and are allowed to start above level."""
    lines = law._s12_run(
        _S14_BREAK.replace(
            "w_before < 0.0 then", "w_before < -PROFILE.w_ref_lead_max_mps then"
        )
    )
    max_w_ref_at_bind = float(lines[0].split()[1])
    assert max_w_ref_at_bind <= 0.5, max_w_ref_at_bind  # fix 1 + 3a without 3b: 12.0
