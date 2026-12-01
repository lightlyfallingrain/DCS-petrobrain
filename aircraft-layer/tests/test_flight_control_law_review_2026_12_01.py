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

import math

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


def test_a_low_believed_pedal_ceiling_does_not_stop_a_descent_being_arrested_at_250() -> (
    None
):
    """Finding 1b, settled by U42: the pedal ease acts only below 60 km/h. Cruise at
    250 km/h needs about 0.4 right pedal in this plant; the believed ceiling is 0.40 (walked
    down, as above). A descent 500 -> 300 must still level off."""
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


def test_altitude_100_over_a_30_m_rise_stays_within_10_percent() -> None:
    """Finding 2. "Altitude 100" at 200 km/h, the ground rising 30 m over 600 m (a 5 % slope).
    The user's rule: a temporary deviation of up to 10 % of the set AGL. Fixed by the sortie 14
    design pass, item 1 (`w_tf`): 92.0."""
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
    "active". This is the missing half for one read: after 0.8 s of NaN pitch the read comes
    back, the nose is then put 11 degrees up, and the stick must move. Red with
    `law_is_finite(pitch_rad)` put back to the type check (stick stays within the wobble;
    since U44 the take is also released). The other guarded reads need the same shape.

    0.8 s, not 1 s: when written, the estimator's own pitch read had no finite check, so the
    roll target was non-finite for exactly as long as the bad read, and U44 would release the
    take past `output_hold_release_s` (1.0). Q-b (2026-12-01) gave that read `law_is_finite`;
    the window was kept at 0.8 s, and the estimator's own guard is held by
    `test_the_take_survives_a_non_finite_estimator_read`."""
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
    if i == 46 then pitch_rad = 0.0 end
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


#: U44 driver: the law's pitch target is forced non-finite (`write_outputs` sees NaN) on the
#: frames `bad(i)` names, 0.04 s apart, from a take at frame 0. Prints the frame the take was
#: released on (or -1) and the status line at the end.
_HELD_OUTPUT_PATCH = {
    "local function write_outputs(command, dt)\n": (
        "local function write_outputs(command, dt)\n"
        "    if poison_pitch then\n"
        "        command = { pitch = 0.0 / 0.0, roll = command.roll,\n"
        "            pedals = command.pedals, collective = command.collective }\n"
        "    end\n"
    )
}

_HELD_OUTPUT_DRIVER = """
pilot_args.pitch = 0.1
pilot_args.collective = 0.2
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.0)
local released_at = -1
local function bad(i) __BAD__ end
for i = 1, 100 do
    poison_pitch = bad(i)
    flight_control.run_flight_control(i * 0.04)
    flight_control.push_flight_control_state(i * 0.04)
    if released_at < 0 and sent_lines[#sent_lines]:find('"fc_mode":"off"', 1, true) then
        released_at = i
    end
end
print(released_at)
print(sent_lines[#sent_lines])
"""


def _held_output_run(bad: str) -> tuple[int, str]:
    lines = module._run(
        _HELD_OUTPUT_DRIVER.replace("__BAD__", bad), patches=_HELD_OUTPUT_PATCH
    )
    return int(lines[0]), lines[1]


def test_an_axis_held_for_a_non_finite_target_releases_the_take_within_about_a_second() -> (
    None
):
    """U44 (`plans/flight-lift-vector/plan.md`, "Full law review decisions (2026-12-01)"):
    held from frame 10 on, released once the hold passes `output_hold_release_s` (1.0 s,
    25 frames), with its cause on the status line."""
    released_at, status = _held_output_run("return i >= 10")
    assert 10 + 25 <= released_at <= 10 + 27, released_at
    assert module._field(status, "fc_mode") == "off", status
    assert module._field(status, "fc_release_reason") == "output_hold", status


def test_a_single_bad_frame_does_not_release_the_take() -> None:
    released_at, status = _held_output_run("return i == 10")
    assert released_at == -1, released_at
    assert module._field(status, "fc_mode") == "active", status


def test_a_hold_broken_by_one_good_frame_starts_counting_again() -> None:
    """0.8 s held, one finite frame, 0.8 s held: never "more than about a second" in a row."""
    released_at, status = _held_output_run(
        "return (i >= 10 and i < 30) or (i >= 31 and i < 51)"
    )
    assert released_at == -1, released_at
    assert module._field(status, "fc_mode") == "active", status


#: R2 (re-review 2026-12-01, `review-2026-12-01-mode1-full-law.md`): the finding-7 tests
#: above hold only the pitch read guard -- `test_a_non_finite_read_never_reaches_an_axis`'s
#: output-hold defence passes regardless of which `read_measured` guard is reverted, so the
#: other 13 guards (`bank_valid`, heading, position, TAS, `w`, radar, `h`, `asl_valid`, the
#: three angular rates, rotor RPM, engine RPM) were never actually exercised. Each test
#: below is red when its OWN named guard alone is reverted to the pre-finding-7 form (proven
#: with `module._run(..., patches=...)` against a scratch copy of the source text, never the
#: working file -- see `plans/flight-lift-vector/implementation-review-fixes-2026-12-01.md`,
#: "R2 -- guard tests", for the mutation table). `test_the_pitch_axis_answers_again_after_a_
#: nan_pitch_read` above is the pitch guard's own test, already written for R2 by the
#: reviewer; this section covers the remaining 13, except `position` (`pos_valid`/`pos_x`/
#: `pos_z`), which has no test here -- its only consumer (the M3 terrain look-ahead gate at
#: `flight_control.lua:5758`) fails closed on both a NaN and a +-`math.huge` position
#: regardless of the guard (the "ahead" distance comparison is false either way, so
#: `measured.terrain` stays `nil` in both the guarded and reverted case) -- see the log.


class TestR2GuardTests:
    """R2 -- one test per `read_measured` guard (pitch excepted, already covered above)."""

    def test_the_envelope_releases_on_a_nan_bank_read(self) -> None:
        """`bank_valid` (`law_is_finite(bank_rad)`) is `check_envelope`'s own release
        gate -- not merely "a number": NaN's own Lua type IS "number", so the pre-finding-7
        form never caught it. A NaN bank read must release the envelope (`fc_mode` "off",
        `fc_release_reason` "nan"); with the guard reverted to the type check, the bank
        never reads as invalid and the aircraft keeps flying on the corrupted read. Red with
        the guard reverted (`released` stays `false` for the whole 30-frame window)."""
        driver = """
pilot_args.collective = 0.2
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
local t = 0.0
local released = false
for i = 1, 30 do
    t = t + 0.04
    if i == 10 then bank_rad = 0.0 / 0.0 end
    flight_control.run_flight_control(t)
    flight_control.push_flight_control_state(t)
    local line = sent_lines[#sent_lines]
    if line:find('"fc_mode":"off"', 1, true)
        and line:find('"fc_release_reason":"nan"', 1, true)
    then
        released = true
    end
end
print(tostring(released))
"""
        lines = module._run(driver)
        assert lines[0] == "true", lines  # guard reverted: never releases

    def test_heading_comes_back_in_band_after_a_nan_heading_read_at_take(self) -> None:
        """Heading (`psi_deg`, `law_is_finite(self_data.Heading)`). A NaN heading read at
        the TAKE frame itself, with the guard reverted, seeds `law_init_at_take`'s own
        `heading_goal_deg = measured.psi_deg` to NaN -- a PERSISTENT state field, never
        recomputed from a fresh measured read afterwards. Every later heading-error
        comparison against it is then a comparison against NaN, always false, so
        `fc_in_band_heading` can never report `true` again even once the measured heading
        is restored to the exact value the goal was seeded from. Red with the guard reverted
        (`fc_in_band_heading` stays `false`, and the pedal target is held non-finite, so
        since U44 the take is released too).

        The mock moves `Position` along `heading_rad`, so a NaN heading would leave the mock
        position NaN for the rest of the run, and this file's profile flies the
        position-source velocity: the pitch, roll and collective targets were then
        non-finite for the whole take, held by the output stage and masked until U44
        released on them. DCS does not do that, so the wrapper below moves the mock
        position along a finite heading while `Heading` itself still reads NaN."""
        driver = """
local _real_get_self_data = LoGetSelfData
LoGetSelfData = function()
    local heading = heading_rad
    heading_rad = 0.0
    local self_data = _real_get_self_data()
    heading_rad = heading
    if self_data ~= nil then self_data.Heading = heading end
    return self_data
end
pilot_args.collective = 0.2
heading_rad = 0.0 / 0.0
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.04)
heading_rad = 0.0
local t = 0.04
for i = 1, 100 do
    t = t + 0.04
    flight_control.run_flight_control(t)
end
flight_control.push_flight_control_state(t)
print(sent_lines[#sent_lines])
"""
        lines = module._run(driver)
        assert module._field(lines[0], "fc_mode") == "active", lines
        assert module._field(lines[0], "fc_in_band_heading") == "true", lines

    def test_the_roll_axis_answers_again_after_a_nan_tas_read(self) -> None:
        """True airspeed (`v_t_mps`, falls back to `ias_mps` when not finite). Feeds
        `a_r_turn`/`a_r_d` -> the roll trim integrator `phi_i`, a persisted state field. A
        sustained NaN TAS read, with the guard reverted, poisons `phi_i` for the rest of the
        take -- `write_outputs`'s own non-finite hold then freezes the roll axis even once
        TAS is restored and a fresh heading error is introduced. Red with the guard reverted
        (roll never moves beyond the wobble)."""
        driver = """
pilot_args.collective = 0.2
pilot_args.roll = 0.1
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
local t = 0.0
local at_restore = nil
for i = 1, 150 do
    t = t + 0.04
    if i == 26 then tas_mps = 0.0 / 0.0 end
    if i == 51 then tas_mps = 50.0 end
    if i == 100 then heading_rad = math.rad(20.0) end
    flight_control.run_flight_control(t)
    if i == 99 then at_restore = written[2002] end
end
print(math.abs(written[2002] - at_restore))
"""
        lines = module._run(driver)
        assert float(lines[0]) > 0.1, lines  # guard reverted: 0.002 (the wobble)

    def test_the_collective_axis_answers_again_after_a_nan_vertical_speed_read(
        self,
    ) -> None:
        """Vertical speed (`w_mps`, NaN-only check). Feeds `a_u_d_ordinary`'s own
        `k_vs_error` term -> the collective integrator `u_c`, persisted state. A sustained
        NaN `w_mps` read, with the guard reverted, poisons `u_c` for the rest of the take, so
        the collective axis never climbs toward a commanded AGL goal even once `w_mps` is
        restored. Red with the guard reverted (collective never moves beyond the wobble)."""
        driver = """
pilot_args.collective = 0.2
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
set_desired(2, { alt_m = 500.0, alt_ref = "agl" })
local t = 0.0
local at_restore = nil
for i = 1, 400 do
    t = t + 0.04
    if i == 26 then vs_mps = 0.0 / 0.0 end
    if i == 51 then vs_mps = 0.0 end
    flight_control.run_flight_control(t)
    if i == 99 then at_restore = written[2087] end
end
print(math.abs(written[2087] - at_restore))
"""
        lines = module._run(driver)
        assert float(lines[0]) > 0.1, lines  # guard reverted: 0.002 (the wobble)

    def test_the_collective_axis_answers_again_after_a_nan_radar_read(self) -> None:
        """Radar altitude (`radar_dist`, `radar_valid and law_is_finite(radar_dist)`). Feeds
        `h_m` -> the same `u_c` path as the vertical-speed guard above. A sustained NaN
        radar read while `radar_valid` stays `true`, with the guard reverted to `if
        radar_valid then h_m = radar_dist end` (no finite check), poisons `u_c` the same way.
        Red with the guard reverted (collective never moves beyond the wobble)."""
        driver = """
pilot_args.collective = 0.2
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
set_desired(2, { alt_m = 500.0, alt_ref = "agl" })
local t = 0.0
local at_restore = nil
for i = 1, 400 do
    t = t + 0.04
    if i == 26 then radar_dist = 0.0 / 0.0 end
    if i == 51 then radar_dist = 200.0 end
    flight_control.run_flight_control(t)
    if i == 99 then at_restore = written[2087] end
end
print(math.abs(written[2087] - at_restore))
"""
        lines = module._run(driver)
        assert float(lines[0]) > 0.1, lines  # guard reverted: 0.002 (the wobble)

    def test_the_collective_axis_answers_again_after_a_nan_agl_fallback_read(
        self,
    ) -> None:
        """`h_m`'s own final fallback (`if not law_is_finite(h_m) then h_m = 0.0 end`),
        distinct from the radar guard above: `radar_valid = false` throughout, so `h_m`
        always falls back to AGL, and it is the AGL read itself that goes non-finite. Same
        `u_c` poisoning path. Red with the guard reverted (collective never moves beyond the
        wobble)."""
        driver = """
pilot_args.collective = 0.2
radar_valid = false
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
local t = 0.0
local at_restore = nil
for i = 1, 150 do
    t = t + 0.04
    if i == 26 then agl_m = 0.0 / 0.0 end
    if i == 51 then agl_m = 200.0 end
    if i == 100 then agl_m = 400.0 end
    flight_control.run_flight_control(t)
    if i == 99 then at_restore = written[2087] end
end
print(math.abs(written[2087] - at_restore))
"""
        lines = module._run(driver)
        assert float(lines[0]) > 0.1, lines  # guard reverted: 0.002 (the wobble)

    def test_the_collective_axis_does_not_overswing_on_a_nan_asl_read(self) -> None:
        """ASL (`asl_m`, `law_is_finite(asl_m)`). Feeds the baro-goal AGL conversion
        (`alt_goal_agl = alt_m - (asl_m - h_m)`), a LOCAL recomputed fresh every frame (never
        itself persisted) -- so this guard's own failure mode is not a permanent freeze like
        the others above, but an extra, uncommanded collective excursion during the bad
        window itself: with the guard reverted (`asl_valid` hard-coded `true`), the sustained
        NaN read drives a NaN AGL goal into the shaper for 1 s before `asl_m` is restored,
        roughly DOUBLING the net collective movement measured afterwards versus the guarded
        case. Opposite assertion direction from the others above on purpose -- the defect
        here is too much response, not none."""
        driver = """
pilot_args.collective = 0.2
asl_m = 200.0
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
set_desired(2, { alt_m = 500.0, alt_ref = "baro" })
local t = 0.0
local at_restore = nil
for i = 1, 400 do
    t = t + 0.04
    if i == 26 then asl_m = 0.0 / 0.0 end
    if i == 51 then asl_m = 200.0 end
    flight_control.run_flight_control(t)
    if i == 99 then at_restore = written[2087] end
end
print(math.abs(written[2087] - at_restore))
"""
        lines = module._run(driver)
        assert float(lines[0]) <= 0.35, lines  # guard reverted: 0.548 (overswing)

    def test_the_roll_axis_is_never_written_when_the_take_seed_itself_is_nan_via_p(
        self,
    ) -> None:
        """`p_deg_s` (roll rate, `law_is_finite(ang.x)`). `law_update`'s own per-frame
        windup term always prefers the LV-0 estimator's `phi_dot_deg_s` once primed (the
        `measured.phi_dot_deg_s or measured.p_deg_s` fallback), which happens within the
        first few frames -- so `p_deg_s`'s only LIVE consumer is `law_init_at_take`'s own
        `t_r` seed, read on the take frame itself, before the estimator has primed. A NaN
        roll-rate read at that exact frame, with the guard reverted, poisons `t_r` from frame
        1: the FIRST command this take ever computes is already NaN, and `write_outputs`'s
        own non-finite hold has no previous good value to fall back to, so the roll axis is
        never written at all, for the whole take. Red with the guard reverted (`written[2002]`
        stays `nil`)."""
        driver = """
pilot_args.collective = 0.2
pilot_args.roll = 0.1
ang_x = 0.0 / 0.0
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.04)
ang_x = 0.0
local t = 0.04
for i = 1, 100 do
    t = t + 0.04
    if i == 50 then bank_rad = math.rad(5.0) end
    flight_control.run_flight_control(t)
end
print(tostring(written[2002]))
"""
        lines = module._run(driver)
        assert lines[0] != "nil", lines
        assert math.isfinite(float(lines[0])), lines

    def test_the_pitch_axis_is_never_written_when_the_take_seed_itself_is_nan_via_q(
        self,
    ) -> None:
        """`q_deg_s` (pitch rate, `law_is_finite(ang.z)`), same shape as the `p_deg_s` test
        above: `law_init_at_take`'s own `t_p` seed is the one live consumer, read once at the
        take, before the estimator primes. Red with the guard reverted (`written[2001]`
        stays `nil`)."""
        driver = """
pilot_args.collective = 0.2
pilot_args.pitch = 0.1
ang_z = 0.0 / 0.0
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.04)
ang_z = 0.0
local t = 0.04
for i = 1, 100 do
    t = t + 0.04
    if i == 50 then pitch_rad = 0.2 end
    flight_control.run_flight_control(t)
end
print(tostring(written[2001]))
"""
        lines = module._run(driver)
        assert lines[0] != "nil", lines
        assert math.isfinite(float(lines[0])), lines

    def test_the_pedal_axis_is_never_written_when_the_take_seed_itself_is_nan_via_r(
        self,
    ) -> None:
        """`r_deg_s` (yaw rate, `law_is_finite(ang.y)`), same shape again: `law_init_at_
        take`'s own `psi_dot_at_take`/`yaw_damp_at_take` seed is the one live consumer. Red
        with the guard reverted (`written[2003]` stays `nil`)."""
        driver = """
pilot_args.collective = 0.2
ang_y = 0.0 / 0.0
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.04)
ang_y = 0.0
local t = 0.04
for i = 1, 100 do
    t = t + 0.04
    flight_control.run_flight_control(t)
end
print(tostring(written[2003]))
"""
        lines = module._run(driver)
        assert lines[0] != "nil", lines
        assert math.isfinite(float(lines[0])), lines

    @pytest.mark.parametrize("bad", ["0.0 / 0.0", "math.huge", "-math.huge"])
    def test_rotor_rpm_read_fails_soft_on_a_non_finite_arg(self, bad: str) -> None:
        """Rotor RPM (`read_rotor_rpm_pct`'s own `raw ~= raw or math.abs(raw) == math.huge`
        check, added by finding 7 alongside the pre-existing `type(raw) ~= "number"` one).
        Direct call, like `TestReadRotorRpmPct` above (which only exercises `nil`, the
        pre-existing disjunct) -- isolates the two NEW disjuncts specifically. Red with the
        guard reverted to the type check alone (NaN/+-inf pass it, `valid` wrongly `true`)."""
        driver = f"""
function GetDevice(id)
    return {{ get_argument_value = function(self, arg) return {bad} end }}
end
local pct, valid = flight_control.read_rotor_rpm_pct()
print(pct, valid)
"""
        lines = module._run(driver, rotor_rpm_source="arg_proxy")
        pct, valid = lines[0].split()
        assert float(pct) == 90.0, (
            lines
        )  # guard reverted: the raw non-finite value itself
        assert valid == "false", lines

    @pytest.mark.parametrize("bad", ["0.0 / 0.0", "math.huge", "-math.huge"])
    def test_engine_rpm_read_fails_soft_on_a_non_finite_arg(self, bad: str) -> None:
        """Engine RPM (`read_engine_rpm_pct`'s own pair of NaN/+-inf checks, same shape as
        rotor's above, one per engine). Direct call -- no existing test covers this reader
        at all. Red with the guard reverted to the type check alone."""
        driver = f"""
function GetDevice(id)
    return {{ get_argument_value = function(self, arg) return {bad} end }}
end
local pct, valid = flight_control.read_engine_rpm_pct()
print(pct, valid)
"""
        lines = module._run(driver, rotor_rpm_source="arg_proxy")
        pct, valid = lines[0].split()
        assert float(pct) == 100.0, (
            lines
        )  # guard reverted: the raw non-finite value itself
        assert valid == "false", lines


def test_the_nose_feed_forward_never_opposes_the_speed_reference() -> None:
    """Finding 3. 250 -> 150 km/h at `max_accel_mps2` 2.0 (body-layer's value until U47). While the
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


#: Q-b (`review-2026-12-01-u42-u44.md`): `read_estimator_raw`'s own reads, each poisoned on
#: the estimator's read alone. `read_measured` reads the same mocks and has its own guards
#: (a NaN bank there releases the envelope), so this patch shadows the getters inside
#: `read_estimator_raw` only and lets `est_bad[key]` replace one field of one read.
_EST_READ_PATCH = {
    "local function read_estimator_raw(t, velocity_source)\n": (
        "local function read_estimator_raw(t, velocity_source)\n"
        "    local LoGetSelfData = function()\n"
        "        local d = LoGetSelfData()\n"
        "        if d ~= nil then\n"
        "            if est_bad.heading ~= nil then d.Heading = est_bad.heading end\n"
        "            if est_bad.pos_x ~= nil then d.Position.x = est_bad.pos_x end\n"
        "            if est_bad.pos_y ~= nil then d.Position.y = est_bad.pos_y end\n"
        "            if est_bad.pos_z ~= nil then d.Position.z = est_bad.pos_z end\n"
        "        end\n"
        "        return d\n"
        "    end\n"
        "    local LoGetADIPitchBankYaw = function()\n"
        "        local p, b, y = LoGetADIPitchBankYaw()\n"
        "        return est_bad.pitch or p, est_bad.bank or b, y\n"
        "    end\n"
        "    local LoGetAngularVelocity = function()\n"
        "        local a = LoGetAngularVelocity()\n"
        "        return { x = est_bad.ang_x or a.x, y = est_bad.ang_y or a.y,\n"
        "            z = est_bad.ang_z or a.z }\n"
        "    end\n"
        "    local LoGetVectorVelocity = function()\n"
        "        return { x = est_bad.vec_x or ias_mps * math.cos(heading_rad),\n"
        "            y = est_bad.vec_y or 0.0,\n"
        "            z = est_bad.vec_z or ias_mps * math.sin(heading_rad) }\n"
        "    end\n"
        "    local GetDevice = function(id)\n"
        "        local real = GetDevice(id)\n"
        "        return { get_argument_value = function(self, arg)\n"
        "            if arg == SLIP_BALL_ARGS.pilot and est_bad.ball ~= nil then\n"
        "                return est_bad.ball\n"
        "            end\n"
        "            return real:get_argument_value(arg)\n"
        "        end }\n"
        "    end\n"
    )
}

#: Take in level flight; the estimator's `__KEY__` read is `__BAD__` for frames 10-50
#: (1.64 s, past U44's 1.0 s `output_hold_release_s`), then restored; the nose is put 11
#: degrees up at frame 100. Prints the pitch stick's movement after that, the largest
#: departure of any axis from its frame-9 write while the read was bad, then the status.
_EST_READ_DRIVER = """
est_bad = {}
flight_profile.ACTIVE.velocity_source = "__SOURCE__"
pilot_args.collective = 0.2
pilot_args.pitch = 0.1
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
local t = 0.0
local at_restore = nil
local before_bad = {}
local swing = 0.0
for i = 1, 150 do
    t = t + 0.04
    if i == 10 then est_bad.__KEY__ = __BAD__ end
    if i == 51 then est_bad.__KEY__ = nil end
    if i == 100 then pitch_rad = 0.2 end
    flight_control.run_flight_control(t)
    for _, cmd in ipairs({ 2001, 2002, 2003, 2087 }) do
        if i == 9 then before_bad[cmd] = written[cmd] end
        if i >= 10 and i <= 50 then
            swing = math.max(swing, math.abs(written[cmd] - before_bad[cmd]))
        end
    end
    if i == 99 then at_restore = written[2001] end
end
flight_control.push_flight_control_state(t)
print(math.abs(written[2001] - at_restore))
print(swing)
print(sent_lines[#sent_lines])
"""


def _est_read_run(
    key: str, bad: str, source: str, patches: dict[str, str] | None = None
) -> tuple[float, float, str]:
    driver = (
        _EST_READ_DRIVER.replace("__KEY__", key)
        .replace("__BAD__", bad)
        .replace("__SOURCE__", source)
    )
    lines = module._run(driver, patches={**_EST_READ_PATCH, **(patches or {})})
    return float(lines[0]), float(lines[1]), lines[2]


#: (read, the velocity source under which that read reaches the estimator's output).
#: Position is the profile's fallback source and the vector the shipped one; the other
#: reads do not depend on the source.
_EST_READS: tuple[tuple[str, str], ...] = (
    ("pos_x", "position"),
    ("pos_y", "position"),
    ("pos_z", "position"),
    ("heading", "position"),
    ("pitch", "position"),
    ("bank", "position"),
    ("ang_x", "position"),
    ("ang_y", "position"),
    ("ang_z", "position"),
    ("vec_x", "vector"),
    ("vec_y", "vector"),
    ("vec_z", "vector"),
    ("ball", "position"),
)


@pytest.mark.parametrize("bad", ["0.0 / 0.0", "math.huge", "-math.huge"])
@pytest.mark.parametrize(("key", "source"), _EST_READS)
def test_the_take_survives_a_non_finite_estimator_read(
    key: str, source: str, bad: str
) -> None:
    """Q-b, in R2's recovery shape. A non-finite estimator read takes the same path as a
    missing one (`law_is_finite` in `read_estimator_raw`), so 1.64 s of it neither holds an
    axis long enough for U44 to release the take nor leaves a NaN in a ring sum: the take
    stays active, no axis swings while the read is bad, and the pitch stick answers a nose
    change afterwards. Red with that read's own guard put back to its type check (NaN only
    for the ball, which had a NaN check): the take is released ("output_hold") and the
    stick stays where it was -- except a +-inf roll rate, which reaches the roll stick
    clamped rather than non-finite, so it goes hard over (about 1.0) for the whole bad
    window instead and is never held."""
    moved, swing, status = _est_read_run(key, bad, source)
    assert module._field(status, "fc_mode") == "active", (key, bad, status)
    assert swing < 0.1, (key, bad, swing)  # guarded: 0.035 at most (pitch trim drift)
    assert moved > 0.1, (key, bad, moved)
