"""A sudden trim change in flight is real, not synthetic (the trim flight's own trim-reset key
moved the stick about 0.33 in roll within roughly 0.3 s while hand-flying). `fast_write_bias`'s
continuous estimate (BL-21 stage 3) absorbs a step like this the same way it absorbs any other
real re-trim -- recovering through the law's existing hand-back path only if the resulting trim
would exceed `write_bias_bound`, same as a bad take. Reuses `test_flight_control_mi8_write_bias_
closed_loop_lua`'s `_CONFIGURE_MI8`/`_PLANT` (real pitch/roll rate dynamics plus the sortie-fitted
argument-settle model) -- `heading_deg = 90.0` commanded right after the take lets the law settle
into its own turn (about 19-20 deg of bank here, close to the 20-25 deg band the owner chose for
the continuous law's own turns) before the step lands, so the step is tested both level and
genuinely banked. Observed for 20 s past the step (acceptance), long enough for the estimate to
fully settle, not just cross the bound check."""

from __future__ import annotations

import pytest
from test_flight_control_lua import _field, _run
from test_flight_control_mi8_write_bias_closed_loop_lua import _CONFIGURE_MI8, _PLANT

_SETTLE_S = (
    5.0  # time to let a commanded turn settle into its own steady bank before the step.
)
_RUN_S = 20.0  # time to observe after the step.


def _run_step(
    *, axis: str, step: float, banked: bool
) -> tuple[str | None, str | None, float, float, float]:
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


#: The acceptance step matrix (BL-21 stage 3), both signs, both axes, level and in the settled
#: turn -- every resulting trim stays within `write_bias_bound` (0.5) starting from 0.0.
_STEPS = [
    0.05,
    -0.05,
    0.1,
    -0.1,
    0.15,
    -0.15,
    0.2,
    -0.2,
    0.25,
    -0.25,
    0.33,
    -0.33,
    0.46,
    -0.46,
]


@pytest.mark.parametrize("banked", [False, True], ids=["level", "banked"])
@pytest.mark.parametrize("axis", ["pitch", "roll"])
@pytest.mark.parametrize("step", _STEPS)
def test_a_sudden_mid_flight_step_is_absorbed_not_handed_back(
    axis: str, step: float, banked: bool
) -> None:
    """None of these resulting trims exceeds `write_bias_bound`, so the continuous estimate
    absorbs the step (design item 4) rather than handing back -- the law must also never run away
    meanwhile (an earlier, unguarded reproduction of this same step ran the bank to about 96 deg)."""
    mode, reason, _t_end, nose_max, bank_max = _run_step(
        axis=axis, step=step, banked=banked
    )
    assert mode == "active", (axis, step, banked, mode, reason, nose_max, bank_max)
    assert reason is None, (axis, step, banked, mode, reason)
    assert nose_max <= 45.0, (axis, step, banked, nose_max, bank_max)
    assert bank_max <= 45.0, (axis, step, banked, nose_max, bank_max)


@pytest.mark.parametrize("axis", ["pitch", "roll"])
def test_a_step_past_the_bound_still_hands_back(axis: str) -> None:
    """A step large enough that the resulting trim itself would exceed `write_bias_bound` (0.5,
    starting from 0.0 here) is not a plausible re-trim -- the same single check `command_for`
    applies at the take still catches it mid-flight."""
    mode, reason, t_end, _nose_max, _bank_max = _run_step(
        axis=axis, step=0.7, banked=False
    )
    assert mode == "off", (axis, mode, reason, t_end)
    assert reason == "handback_trim", (axis, mode, reason)
    # Caught close to the step, not after the attitude has had time to move far.
    assert t_end <= _SETTLE_S + 1.0, (axis, t_end)
