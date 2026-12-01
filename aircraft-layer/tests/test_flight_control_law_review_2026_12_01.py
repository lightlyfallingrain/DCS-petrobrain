"""Demonstration tests for the 2026-12-01 full review of mode 1's flight-control law
(`plans/flight-lift-vector/review-2026-12-01-mode1-full-law.md`).

Petrobrain is a hobby add-on for the DCS World video game; the law under test flies the
simulated Mi-24P.

Each test states the behaviour the review asks for and is marked `xfail`, because the law
as reviewed (`6dfd8fc6`) does not have it. They change no law code. When a finding is fixed,
its test starts passing and `strict=True` turns that into a failure, which is the cue to
remove the marker. The toy plant is the sortie-12 batch's own (`_S12_PLANT_LUA`): simple
and qualitative, so every line here is about direction and rough size, not DCS numbers.
"""

from __future__ import annotations

import pytest
import test_flight_control_law as law
import test_flight_control_lua as module


def test_a_steady_unpinned_pedal_does_not_walk_the_believed_ceiling_down() -> None:
    """Finding 1. The plant here has NO pedal stop. The pedal is simply held steady at 0.64,
    then 0.60, then 0.56 (each inside `pedal_ceiling_margin` of the current belief), 30 s
    each. A belief about a physical stop must not move: nothing was pinned. A `null` status
    field means nothing was ever learnt, i.e. the belief is still the seed."""
    driver = (
        module._PEDAL_PLANT
        + """
flight_profile.ACTIVE.pedal_ceiling_seed_positive = 0.678
flight_profile.ACTIVE.pedal_ceiling_seed_negative = -0.678
local t, seq = 0.0, 1
for _, held in ipairs({0.64, 0.60, 0.56}) do
    pilot_args.pedals = -held  -- p_meas = SIGN.pedals * arg = +held (right pedal)
    flight_control.request_take(seq, t); seq = seq + 1
    t = fly(t, 30.0, 60.0, -held, 0.0)
    flight_control.request_release(seq); seq = seq + 1
    t = fly(t, 1.0, 60.0, 0.0, 0.0)
end
flight_control.push_flight_control_state(t)
print(sent_lines[#sent_lines])
"""
    )
    learnt = module._field(module._run(driver)[0], "fc_pedal_ceiling_positive")
    ceiling = 0.678 if learnt is None else float(learnt)
    assert ceiling >= 0.66, ceiling  # measured at review: 0.560


@pytest.mark.xfail(
    strict=False,
    reason="review 2026-12-01 finding 1 (design question): the pedal ease has no speed gate",
)
def test_a_low_believed_pedal_ceiling_does_not_stop_a_descent_being_arrested_at_250() -> (
    None
):
    """Finding 1, the consequence. Cruise at 250 km/h needs about 0.4 right pedal in this
    plant; the believed ceiling is 0.40 (walked down, as above). A descent 500 -> 300 must
    still level off. Not strict: whether the ease should act at cruise speed at all is a
    question for the pilot."""
    lines = law._s12_run("""
P.yaw_gain = 30.0
local state, measured = new_flight(250.0, 500.0)
measured.pedal_ceiling_positive = 0.40
local function step()
    state = flight_control.law_update(state, DT, measured, LIMITS, PROFILE)
    local out = flight_control.law_outputs(state, measured, PROFILE)
    plant_step(measured, { pitch = out.pitch, roll = out.roll, collective = out.collective,
        pedals = out.pedals - 0.30 }, DT)
end
for i = 1, 30 * 30 do step() end
state = flight_control.law_apply_goal(state, { alt_m = 300.0, alt_ref = "agl" }, LIMITS, PROFILE)
local min_h = 1e9
for i = 1, 30 * 120 do step(); min_h = math.min(min_h, measured.h_m) end
print(min_h)
""")
    assert float(lines[0]) >= 270.0, lines[
        0
    ]  # measured at review: 116.8 and still sinking


@pytest.mark.xfail(
    strict=True,
    reason="review 2026-12-01 finding 2: the routine look-ahead closes after one step of climb",
)
def test_altitude_100_over_a_30_m_rise_stays_within_10_percent() -> None:
    """Finding 2. "Altitude 100" at 200 km/h, the ground rising 30 m over 600 m (a 5 % slope).
    The user's rule: a temporary deviation of up to 10 % of the set AGL."""
    lines = law._s12_run("""
P.ground_fn = function(x)
    if x < 2000.0 then return 0.0 end
    if x > 2600.0 then return 30.0 end
    return 30.0 * (x - 2000.0) / 600.0
end
local state, measured = new_flight(200.0, 100.0)
local min_h = 1e9
for i = 1, 30 * 90 do state = fly_step(state, measured); min_h = math.min(min_h, measured.h_m) end
print(min_h)
""")
    assert float(lines[0]) >= 90.0, lines[0]  # measured at review: 78.9


def test_a_take_in_a_fast_descent_gives_a_sane_goal_acceleration() -> None:
    """Finding 4. A take while already sinking 12 m/s: the band moves the reference to
    -8 m/s in one step and stores `(w_band - w_ref) / dt` as the goal acceleration. No value
    in the law should exceed the protective acceleration cap."""
    lines = law._s12_run("""
local state, measured = new_flight(200.0, 400.0, -0.6)
measured.w_mps = -12.0
state = flight_control.law_init_at_take(measured, LIMITS,
    { pitch = 0, roll = 0, pedals = 0, collective = -0.6 },
    { heading_deg = 0.0, speed_kmh = 200.0 }, PROFILE)
state = flight_control.law_update(state, DT, measured, LIMITS, PROFILE)
print(state.a_u_goal_s, PROFILE.protective_accel_cap_mps2)
""")
    a_u_goal_s, cap = (float(x) for x in lines[0].split())
    assert abs(a_u_goal_s) <= cap, a_u_goal_s  # measured at review: 120 m/s^2


def test_a_failed_asl_read_in_hold_does_not_command_a_climb() -> None:
    """Finding 5. Level in HOLD at 100 m over ground at 300 m ASL. The ASL read then fails the
    way `read_measured` reports it (`asl_valid = false`, `asl_m = h_m`) for 5 s."""
    lines = law._s12_run("""
P.ground_fn = function(x) return 300.0 end
local state, measured = new_flight(200.0, 100.0)
for i = 1, 30 * 20 do state = fly_step(state, measured) end
assert(state.tf_mode == "hold")
local max_h, max_uc = 0, -9
for i = 1, 30 * 5 do
    state = fly_step(state, measured)
    measured.asl_valid, measured.asl_m, measured.terrain = false, measured.h_m, nil
    max_h = math.max(max_h, measured.h_m); max_uc = math.max(max_uc, state.u_c)
end
print(max_h, max_uc)
""")
    max_h, max_uc = (float(x) for x in lines[0].split())
    assert max_h <= 110.0, max_h  # measured at review: 133 m and climbing at 10 m/s
    assert max_uc <= 0.5, max_uc  # measured at review: 1.0


def test_a_failed_asl_read_refuses_entry_to_hold() -> None:
    """Finding 5, the entry half. Settled level at 100 m over ground at 300 m ASL, the ASL
    read failing every step from the take: HOLD's datum would be minus the ground, so he
    must stay in FOLLOW. The control run (ASL valid) shows the scenario does enter HOLD."""
    lines = law._s12_run("""
P.ground_fn = function(x) return 300.0 end
for _, fail in ipairs({ false, true }) do
    P.x, P.asl = 0.0, nil
    local state, measured = new_flight(200.0, 100.0)
    local held = 0
    for i = 1, 30 * 20 do
        if fail then measured.asl_valid, measured.asl_m, measured.terrain = false, measured.h_m, nil end
        state = fly_step(state, measured)
        if state.tf_mode == "hold" then held = held + 1 end
    end
    print(held)
end
""")
    assert int(lines[0]) > 0, lines  # control: the valid read does reach HOLD
    assert int(lines[1]) == 0, lines


#: Finding 7 driver: a take in level flight, then `__BAD__` (a mock telemetry read set
#: non-finite) for 1 s, then the read restored for 1 s. Prints, per frame, whether every
#: axis written so far is finite, and the mode at the end.
_FINITE_WRITE_DRIVER = """
pilot_args.collective = 0.2
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
local t = 0.0
local bad_frames = 0
for i = 1, 50 do
    t = t + 0.04
    if i == 1 then __BAD__ end
    if i == 26 then __GOOD__ end
    flight_control.run_flight_control(t)
    for _, cmd in ipairs({ 2001, 2002, 2003, 2087 }) do
        local v = written[cmd]
        if v ~= nil and (v ~= v or v == math.huge or v == -math.huge) then
            bad_frames = bad_frames + 1
        end
    end
end
flight_control.push_flight_control_state(t)
print(bad_frames)
print(sent_lines[#sent_lines])
"""


@pytest.mark.parametrize(
    ("bad", "good"),
    [
        ("pitch_rad = 0.0 / 0.0", "pitch_rad = 0.0"),
        ("pitch_rad = math.huge", "pitch_rad = 0.0"),
        ("pitch_rad = -math.huge", "pitch_rad = 0.0"),
        ("vs_mps = 0.0 / 0.0", "vs_mps = 0.0"),
        ("vs_mps = math.huge", "vs_mps = 0.0"),
        ("vs_mps = -math.huge", "vs_mps = 0.0"),
        ("radar_dist = math.huge", "radar_dist = 200.0"),
        ("radar_dist = -math.huge", "radar_dist = 200.0"),
        ("radar_valid, agl_m = false, math.huge", "radar_valid, agl_m = true, 200.0"),
    ],
)
def test_a_non_finite_read_never_reaches_an_axis(bad: str, good: str) -> None:
    """Finding 7. A non-finite pitch, vertical speed or height read falls soft like a
    missing one (`law_is_finite`, NaN and +-inf), so no axis is ever written non-finite
    and the take stays active."""
    lines = module._run(
        _FINITE_WRITE_DRIVER.replace("__BAD__", bad).replace("__GOOD__", good)
    )
    assert int(lines[0]) == 0, (bad, lines[0])
    assert module._field(lines[1], "fc_mode") == "active", bad


def test_the_pitch_axis_answers_again_after_a_nan_pitch_read() -> None:
    """Finding 7, re-review 2026-12-01. `test_a_non_finite_read_never_reaches_an_axis` passes
    with the pitch read guard removed: the output hold then keeps every write finite, the law's
    state stays NaN, and the pitch axis is frozen for the rest of the take with the mode still
    "active". This is the missing half for one read: after 1 s of NaN pitch the read comes
    back, the nose is then put 11 degrees up, and the stick must move. Red with
    `law_is_finite(pitch_rad)` put back to the type check (stick stays within the wobble).
    The other guarded reads need the same shape."""
    lines = module._run(
        """
pilot_args.collective = 0.2
pilot_args.pitch = 0.1
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
local t = 0.0
local at_restore = nil
for i = 1, 150 do
    t = t + 0.04
    if i == 26 then pitch_rad = 0.0 / 0.0 end
    if i == 51 then pitch_rad = 0.0 end
    if i == 100 then pitch_rad = 0.2 end
    flight_control.run_flight_control(t)
    if i == 99 then at_restore = written[2001] end
end
print(math.abs(written[2001] - at_restore))
"""
    )
    assert float(lines[0]) > 0.1, lines  # guard removed: 0.002 (the wobble)


def test_a_non_finite_law_output_holds_the_previous_write() -> None:
    """Finding 7, the output stage. Whatever the law hands `write_outputs`, a non-finite
    target holds the axis at its previous written value; finite targets resume after."""
    poison = {
        "local function write_outputs(command, dt)\n": (
            "local function write_outputs(command, dt)\n"
            "    if poison_pitch then\n"
            "        command = { pitch = poison_pitch, roll = command.roll,\n"
            "            pedals = command.pedals, collective = command.collective }\n"
            "    end\n"
        )
    }
    lines = module._run(
        """
pilot_args.pitch = 0.3
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.04)
local before = written[2001]
local held = true
for i, p in ipairs({ 0.0 / 0.0, math.huge, -math.huge }) do
    poison_pitch = p
    flight_control.run_flight_control(0.04 + i * 0.04)
    if written[2001] ~= written[2001] or math.abs(written[2001] - before) > 0.0021 then
        held = false
    end
end
poison_pitch = nil
flight_control.run_flight_control(0.2)
print(tostring(held))
print(string.format("%.6f", written[2001]))
""",
        patches=poison,
    )
    assert lines[0] == "true", lines
    assert abs(float(lines[1]) - 0.3) < 0.05, lines


def test_the_nose_feed_forward_never_opposes_the_speed_reference() -> None:
    """Finding 3. 250 -> 150 km/h at body-layer's shipped `max_accel_mps2` (2.0). While the
    speed reference is still decelerating, the nose feed-forward must not ask to accelerate."""
    lines = law._s12_run("""
LIMITS.max_accel_mps2 = 2.0
local state, measured = new_flight(250.0, 300.0)
state = flight_control.law_apply_goal(state, { ias_kmh = 150.0 }, LIMITS, PROFILE)
local opposed = 0
for i = 1, 30 * 60 do
    state = fly_step(state, measured)
    if state.a_f_goal_s * state.dv_ref < -0.05 then opposed = opposed + 1 end
end
print(opposed)
""")
    assert int(lines[0]) == 0, lines[0]  # measured at review: 185 steps (6.2 s)
