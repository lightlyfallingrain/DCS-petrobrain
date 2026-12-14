"""BL-B154 amendment 16 (`plans/flight-law-one-law/plan.md`, section 1.27, D16-1 and D16-5):
the break's speed goal, as revised by U110 (2026-12-14, user, verbatim: "keep the current set
speed goal"), and the roll-out's height re-aim.

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the "law" here is
the Lua code that flies the simulated Mi-24P for the player's AI copilot. Nothing here controls
real hardware.

Test (dk) (the speed goal) and test (dl) (the roll-out), 1.27 (5). `law_break_goal` and
`law_apply_goal`/`law_break_roll_out` are shared `flight_control.lua` functions the one law's
seam calls (`apply_desired_changes_to_law`); exercised here directly, the same technique
`test_flight_control_law_simple_break_2026_12_03.py` uses, never through DCS globals."""

from __future__ import annotations

import pytest
import test_flight_control_law as law
import test_flight_control_law_simple_break_2026_12_03 as simple_break
import test_flight_control_lua as seam_module
import test_flight_control_one_law_seam as seam


def _goal16(
    setup: str,
    goal: str = "heading_deg = 90.0, turn_rate_deg_s = 40.0",
    ias_now: str = "nil",
) -> str:
    """Prints `law_break_goal`'s height, alt_ref and speed parts, with the optional `ias_now`
    (km/h) argument amendment 16 adds."""
    return law._s12_run(
        f"""
local state, measured = new_flight(200.0, 100.0)
{setup}
local given = {{ {goal} }}
local g = flight_control.law_break_goal(state, given, LIMITS, PROFILE, {ias_now})
print(tostring(g.alt_m), tostring(g.alt_ref), tostring(g.ias_kmh))
"""
    )[0]


class TestD16_1SpeedGoalKeepsTheSetGoal:
    """D16-1 as revised by U110: the break keeps the *stored* speed goal, raised to
    `break_speed_goal_kmh` (200) when it is lower; `ias_now` is read only when there is no
    stored speed goal at all."""

    def test_called_at_120_kmh_goes_to_200(self) -> None:
        ias = _goal16("state.speed_goal_mps = 120.0 / 3.6").split()[2]
        assert float(ias) == 200.0

    def test_230_with_250_stored_keeps_250(self) -> None:
        """U110's own worked case: at 230 km/h with 250 km/h stored, he keeps 250 -- the
        instantaneous IAS is not read at all once a stored goal exists."""
        ias = _goal16("state.speed_goal_mps = 250.0 / 3.6", ias_now="230.0").split()[2]
        assert ias == "nil", "left alone: the stored 250 already stands"

    def test_220_with_150_stored_goes_to_200(self) -> None:
        ias = _goal16("state.speed_goal_mps = 150.0 / 3.6", ias_now="220.0").split()[2]
        assert float(ias) == 200.0

    def test_no_stored_goal_at_230_gives_230(self) -> None:
        ias = _goal16("state.speed_goal_mps = 0.0 / 0.0", ias_now="230.0").split()[2]
        assert float(ias) == 230.0

    def test_no_stored_goal_at_290_gives_290_unclamped_here(self) -> None:
        """D13-1's own 280 km/h ceiling reads before either writer downstream (whole-plan
        check, amendment 16 against 13); `law_break_goal` itself does not clamp."""
        ias = _goal16("state.speed_goal_mps = 0.0 / 0.0", ias_now="290.0").split()[2]
        assert float(ias) == 290.0

    def test_a_speed_in_the_message_is_left_alone(self) -> None:
        ias = _goal16(
            "state.speed_goal_mps = 150.0 / 3.6",
            goal="heading_deg = 90.0, turn_rate_deg_s = 40.0, ias_kmh = 180.0",
            ias_now="230.0",
        ).split()[2]
        assert float(ias) == 180.0, "the caller's own ias_kmh must come back unchanged"

    @pytest.mark.parametrize("bad", ["0/0", "1/0", "-1/0"])
    def test_no_stored_goal_and_non_finite_ias_now_is_as_built(self, bad: str) -> None:
        ias = _goal16("state.speed_goal_mps = 0.0 / 0.0", ias_now=bad).split()[2]
        assert ias == "nil"

    def test_without_ias_now_todays_call_shape_is_unchanged(self) -> None:
        """The pre-amendment 4-argument call (today's law's own shape) behaves exactly as
        before: no stored goal and no `ias_now` argument at all leaves the speed out."""
        ias = law._s12_run(
            """
local state, measured = new_flight(200.0, 100.0)
state.speed_goal_mps = 0.0 / 0.0
local given = { heading_deg = 90.0, turn_rate_deg_s = 40.0 }
local g = flight_control.law_break_goal(state, given, LIMITS, PROFILE)
print(tostring(g.ias_kmh))
"""
        )[0]
        assert ias == "nil"


#: A break from level flight at `__V__` km/h, `__H__` m, that provokes height loss (the toy's
#: bank-cost coupling, as `_plant()` already gives `simple_break`'s own scenarios) and ends
#: after `__TURN_S__` s of turning by sending an ordinary heading command.
_ROLL_OUT = """
local state, measured = new_flight(__V__, __H__)
for i = 1, 30 * 10 do state = fly_step(state, measured) end
local h0 = measured.h_m
state = brk(state, 90.0, 40.0)
for i = 1, 30 * __TURN_S__ do
    bank_cost(measured)
    state = fly_step(state, measured)
end
local h_mid, w_mid = measured.h_m, state.w_ref
-- The in-band settle, as the seam's own branch does: an ordinary heading command while the
-- break marker is still standing ends it.
state = flight_control.law_apply_goal(state, { heading_deg = state.heading_goal_deg }, LIMITS,
    PROFILE)
local rolled = flight_control.law_break_roll_out(state, measured, LIMITS, PROFILE)
print(h0, h_mid, w_mid, rolled.alt_goal_m, state.alt_goal_m, tostring(rolled.climb_commanded))
"""


class TestD16_5RollOutHoldsTheEndState:
    """D16-5: once a break has let the height fall, the roll-out's goal is the stopping height
    above ground, not the entry height -- explore answer 4, "hold the state at end of break"."""

    def test_the_goal_becomes_the_stopping_height_not_the_entry_height(self) -> None:
        body = (
            _ROLL_OUT.replace("__V__", "200.0")
            .replace("__H__", "300.0")
            .replace("__TURN_S__", "6")
        )
        lines = simple_break.law._s12_run(simple_break._plant() + body)
        h0, h_mid, w_mid, rolled_goal, before_goal, _climbing = lines[0].split()
        h0, h_mid, w_mid, rolled_goal, before_goal = (
            float(h0),
            float(h_mid),
            float(w_mid),
            float(rolled_goal),
            float(before_goal),
        )
        assert before_goal == h0, (
            "the entry height, before the roll-out: this is what U62 held"
        )
        assert h_mid < h0 - 1.0, (
            "the case tests nothing unless the break actually lost height"
        )
        # The stopping height is near the height he is at, not back at the entry height.
        assert abs(rolled_goal - h_mid) < abs(rolled_goal - h0)

    def test_never_under_the_floor_in_force(self) -> None:
        lines = simple_break.law._s12_run(
            simple_break._plant()
            + """
local state, measured = new_flight(200.0, 100.0)
measured.h_m, measured.w_mps = 46.0, -3.0
local rolled = flight_control.law_break_roll_out(state, measured, LIMITS, PROFILE)
print(rolled.alt_goal_m)
"""
        )
        assert float(lines[0]) >= float(law._LIMITS_FLOOR_AGL_M)

    @pytest.mark.parametrize("bad", ["0/0", "1/0", "-1/0"])
    def test_non_finite_h_or_w_writes_nothing(self, bad: str) -> None:
        for field in ("measured.h_m", "measured.w_mps"):
            lines = simple_break.law._s12_run(
                simple_break._plant()
                + f"""
local state, measured = new_flight(200.0, 300.0)
state.alt_goal_m = 300.0
{field} = {bad}
local rolled = flight_control.law_break_roll_out(state, measured, LIMITS, PROFILE)
print(rolled.alt_goal_m, state.alt_goal_m)
"""
            )
            after, before = lines[0].split()
            assert after == before, field


#: Loads the real `flight_law_one.lua` and the real shipped profile, as `seam._REAL_ONE_LAW`
#: does -- the harness's default profile mirror carries only today's law's own fields.
_LOAD_REAL_ONE_LAW = f"""
flight_law_one = dofile({str(seam._LAW_LUA)!r})
flight_profile.ACTIVE = dofile({str(seam._PROFILE_LUA)!r}).PROFILES["Mi-24P"]
"""

#: Take at 200 km/h, heading 0, 300 m; a break to 90 deg while sinking 2 m/s (so the roll-out's
#: stopping height differs from both the break's own 300 m entry write and whatever height is
#: spoken); heading snapped straight to the target (the mock's `psi_deg` is driver-controlled,
#: not law-flown) so the in-band settle fires promptly. `__MID_HEIGHT__` is either a `set_desired`
#: call (a height spoken mid-break) or empty (the counterfactual). Prints the sink at roll-out
#: time and `desired.alt_m` (the mock's own table, an upvalue of this same chunk) after.
_MID_BREAK_HEIGHT_DRIVER = (
    _LOAD_REAL_ONE_LAW
    + """
heading_rad = 0.0
ias_mps = 200.0 / 3.6
agl_m = 300.0
radar_dist = 300.0
vs_mps = 0.0
ap_seat = "pilot"
ap_parked = false
pilot_args.pitch = 0.05
pilot_args.roll = 0.0
pilot_args.collective = 0.3
pilot_args.pedals = 0.0
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.0)
for i = 1, 10 do
    local t = i * 0.05
    flight_control.run_flight_control(t)
end
set_desired(2, { heading_deg = 90.0, turn_rate_deg_s = 40.0, turn_style = "break" })
flight_control.run_flight_control(0.55)
__MID_HEIGHT__
vs_mps = -2.0
agl_m = 296.0
radar_dist = agl_m
-- The heading snaps straight to the break's target and holds there; held along with it so
-- whichever frame the (estimator-lagged) in-band settle actually fires on reads this same h/w.
heading_rad = math.rad(90.0)
for i = 1, 20 do flight_control.run_flight_control(0.55 + i * 0.05) end
print(string.format("%.6f %.6f", agl_m, vs_mps))
print(tostring(desired.alt_m))
"""
)


def _stopping_height(h: float, w: float) -> float:
    """`law_stopping_height`'s own formula, `PROFILE.alt_accel_cap_mps2` (1.0, this harness's
    shipped value) -- the figure this test checks the seam against, not re-derives blindly."""
    return h + w * abs(w) / (2.0 * 1.0)


def test_seam_a_height_spoken_mid_break_is_kept_at_roll_out() -> None:
    """D16-5, 'still the break's own': the break's own height write (300 m) is superseded by a
    spoken 500 m carrying a newer stamp; the in-band roll-out must not replace it with the
    stopping height."""
    driver = _MID_BREAK_HEIGHT_DRIVER.replace(
        "__MID_HEIGHT__", 'set_desired(3, { alt_m = 500.0, alt_ref = "agl" })'
    )
    lines = seam_module._run(driver, patches=seam._ONE_LAW_ARMED)
    assert float(lines[-1]) == 500.0


def test_seam_the_rolled_out_height_is_the_stopping_height_when_nothing_was_spoken() -> (
    None
):
    """The counterfactual: with no height spoken during the break, the roll-out's own write (the
    stopping height for the sink he has, not the break's 300 m entry height) stands."""
    driver = _MID_BREAK_HEIGHT_DRIVER.replace("__MID_HEIGHT__", "")
    lines = seam_module._run(driver, patches=seam._ONE_LAW_ARMED)
    h, w = (float(x) for x in lines[-2].split())
    expected = _stopping_height(h, w)
    assert abs(float(lines[-1]) - expected) < 0.2
    assert abs(float(lines[-1]) - 300.0) > 1.0, "the case tests nothing unless it moved"
