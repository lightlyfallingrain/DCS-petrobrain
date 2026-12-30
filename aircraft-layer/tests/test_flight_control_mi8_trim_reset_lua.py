"""BL-21 stage 3 review (point B, "a sudden trim change in flight is real, not synthetic"):
the player's own trim-reset key moved the stick about 0.33 in roll within roughly 0.3 s while
hand-flying (the trim flight's own first mission, t=216.7 to 217.0); the session's synthetic
reproduction of a -0.272 roll step under the continuous law ran the bank to about 96 deg because
nothing caught a stick that no longer agreed with the write. `command_for`'s new
`fast_write_bias_mismatch` (point A's own `FAST_BIAS_MISMATCH_BOUND`, reused rather than a
second mechanism) now reads `written - (scale*arg + offset) - bias` every frame on the unpinned
branch, ungated by any settle band, and hands back (`handback_trim`) once that disagreement
exceeds the bound -- recovering through the law's existing hand-back path rather than flying on,
same as a bad take. Reuses `test_flight_control_mi8_write_bias_closed_loop_lua`'s `_CONFIGURE_
MI8`/`_PLANT` (real pitch/roll rate dynamics plus the sortie-fitted argument-settle model) --
`heading_deg = 90.0` commanded right after the take lets the law settle into its own turn (about
19-20 deg of bank here, close to the 20-25 deg band the owner chose for the continuous law's own
turns) before the step lands, so the step is tested both level and genuinely banked."""

from __future__ import annotations

import pytest
from test_flight_control_lua import _field, _run
from test_flight_control_mi8_write_bias_closed_loop_lua import _CONFIGURE_MI8, _PLANT

_SETTLE_S = (
    5.0  # time to let a commanded turn settle into its own steady bank before the step.
)
_RUN_S = 4.0  # time to observe after the step.


def _run_step(
    *, axis: str, step: float, banked: bool
) -> tuple[str, str | None, float, float, float]:
    """Runs a steady flight (level, or settled into a commanded turn) through the real module,
    applies a one-off mechanical offset STEP on AXIS once settled, and returns `(fc_mode,
    fc_release_reason, t_end, nose_max_deg, bank_max_deg)` -- `nose_max`/`bank_max` cover the
    WHOLE run, both the settle and the post-step window, so a runaway anywhere shows up."""
    plant = (
        _PLANT.replace("__RESPONSE__", "1.0")
        .replace("__TRIM_PITCH__", "0.0")
        .replace("__TRIM_ROLL__", "0.0")
    )
    turn_goal = "set_desired(3, { heading_deg = 90.0 })\n" if banked else ""
    driver = (
        _CONFIGURE_MI8
        + plant
        + f"""
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
set_desired(2, {{ heading_deg = 0.0, ias_kmh = 150.0, alt_m = 1000.0, alt_ref = "agl" }})
{turn_goal}
local dt = 1.0 / 140.0
local t = 0.0
local nose_max, bank_max = 0.0, 0.0
local stepped = false
local n = math.floor(({_SETTLE_S} + {_RUN_S}) / dt)
for i = 1, n do
    t = t + dt
    flight_control.run_flight_control(t)
    plant_step(dt)
    arg_step(t)
    set_measured()
    if not stepped and t >= {_SETTLE_S} then
        mech_offset.{axis} = mech_offset.{axis} + ({step})
        stepped = true
    end
    nose_max = math.max(nose_max, math.abs(theta))
    bank_max = math.max(bank_max, math.abs(phi))
    if flight_control.mode_info().mode ~= "active" then
        break
    end
end
flight_control.push_flight_control_state(t + 0.01)
print(sent_lines[#sent_lines])
print(string.format("%.5f %.4f %.4f", t, nose_max, bank_max))
"""
    )
    lines = _run(driver)
    mode = _field(lines[0], "fc_mode")
    reason = _field(lines[0], "fc_release_reason")
    t_end, nose_max, bank_max = (float(x) for x in lines[1].split())
    return mode, reason, t_end, nose_max, bank_max


#: Review point B's own required matrix: both signs, both axes, level and in the settled turn.
_STEPS = [0.15, -0.15, 0.27, -0.27, 0.33, -0.33, 0.46, -0.46]


@pytest.mark.parametrize("banked", [False, True], ids=["level", "banked"])
@pytest.mark.parametrize("axis", ["pitch", "roll"])
@pytest.mark.parametrize("step", _STEPS)
def test_a_sudden_mid_flight_step_never_runs_away(
    axis: str, step: float, banked: bool
) -> None:
    """Whether or not this step is large enough to trip the guard, the law must never run away
    (the review's own -0.272 synthetic case reached about 96 deg of bank unguarded) -- a small
    step the guard lets through must simply be flown through instead."""
    mode, reason, _t_end, nose_max, bank_max = _run_step(
        axis=axis, step=step, banked=banked
    )
    assert nose_max <= 45.0, (axis, step, banked, nose_max, bank_max)
    assert bank_max <= 45.0, (axis, step, banked, nose_max, bank_max)
    # A step too small for `fast_write_bias_mismatch` (under 0.25) can still, uncompensated,
    # drift attitude far enough to trip an existing, unrelated guard (e.g. `handback_nose`) --
    # any hand-back is a safe, bounded recovery; only "active" needs no reason at all.
    if mode != "active":
        assert reason is not None, (axis, step, banked, mode, reason)


@pytest.mark.parametrize("banked", [False, True], ids=["level", "banked"])
@pytest.mark.parametrize("axis", ["pitch", "roll"])
@pytest.mark.parametrize("step", [0.33, -0.33, 0.46, -0.46])
def test_a_step_at_or_past_the_mismatch_bound_hands_back(
    axis: str, step: float, banked: bool
) -> None:
    """0.33 and 0.46 are the review's own two real magnitudes (the trim-reset key's own roll
    snap, and the trim flight's own largest real trim) -- both comfortably past `FAST_BIAS_
    MISMATCH_BOUND` (0.25), so both must hand back rather than fly on with a false bias."""
    mode, reason, t_end, nose_max, bank_max = _run_step(
        axis=axis, step=step, banked=banked
    )
    assert mode == "off", (axis, step, banked, mode, reason, t_end, nose_max, bank_max)
    assert reason == "handback_trim", (axis, step, banked, mode, reason)
    # Caught close to the step, not after the attitude has had time to move far.
    assert t_end <= _SETTLE_S + 1.0, (axis, step, banked, t_end)
