"""BL-22: a release and a take that arrive between two frames (DCS World video game add-on). No
mode change is seen, so the desired state still holds the goals given before the take; only goals
given after it are flown. Real `flight_desired.lua` and `flight_control.lua`."""

from __future__ import annotations

import pytest
import test_flight_control_lua as fc
from test_flight_control_mi8_write_bias_closed_loop_lua import _CONFIGURE_MI8

_SETUP = (
    "\n".join(f"_G.{name} = {name}" for name in fc._CORE_HELPERS)
    + f"""
ap_parked, ap_seat, pilot_args.collective = false, "pilot", 0.3
heading_rad = 0.0
_G.debug_log = function() end
_G.flight_control = flight_control
flight_desired = dofile("{(fc._PETROBRAIN_DIR / "flight_desired.lua").as_posix()}")
flight_desired.reset(1)
local outputs = flight_law_one.outputs
flight_law_one.outputs = function(law, ...) LAW = law return outputs(law, ...) end
T, SEQ = 0.0, 0
function send(kind, fields)
    SEQ = SEQ + 1
    flight_desired.handle_flight_command(string.format(
        '{{"op":"flight","epoch":1,"seq":%d,"until":%.3f,"kind":"%s"%s}}',
        SEQ, T + 1.5, kind, fields and "," .. fields or ""), T)
end
function both(n)
    for _ = 1, n do
        T = T + 0.02
        flight_control.run_flight_control(T)
        flight_desired.tick(T)
    end
end
function law()
    print(flight_control.mode_info().mode, LAW.turn_mode, LAW.rate_override_deg_s,
        LAW.bank_hold_deg, string.format("%.3f %.3f %.3f", LAW.heading_goal_deg,
        LAW.alt_goal_m, LAW.speed_goal_mps))
end
"""
)

#: Each goal a take must forget, as it is given while he flies.
OLD_GOALS = {
    "turn": "send('set', '\"turn\":1')",
    "break": 'send(\'set\', \'"heading_deg":90,"turn_rate_deg_s":12,"turn_style":"break"\')',
    "heading": "send('set', '\"heading_deg\":90')",
    "height": 'send(\'set\', \'"alt_m":300,"alt_ref":"agl"\')',
    "speed": "send('set', '\"ias_kmh\":120')",
}


@pytest.mark.parametrize("configure", ["", _CONFIGURE_MI8], ids=["Mi-24P", "Mi-8MT"])
@pytest.mark.parametrize("old", [*OLD_GOALS, "bank"])
def test_a_goal_from_before_the_take_is_not_flown(configure: str, old: str) -> None:
    setup = configure + _SETUP
    clean = fc._run(setup + "both(50)\nsend('take')\nboth(5)\nlaw()\n")
    if old == "bank":
        first = "bank_rad = math.rad(20.0)\nboth(50)\nsend('take')\nboth(5)\nlaw()\nbank_rad = 0.0\n"
    else:
        first = f"both(50)\nsend('take')\nboth(5)\n{OLD_GOALS[old]}\nboth(5)\nlaw()\n"
    before, after = fc._run(
        setup
        + first
        # The averaged bank is level again at the new take.
        + "both(100)\nsend('release')\nsend('take')\n"
        + "both(5)\nlaw()\n"
    )
    assert before != clean[0]
    assert (
        after.split("\t")[:4]
        == clean[0].split("\t")[:4]
        == ["active", "false", "nil", "nil"]
    )
    got, want = (
        [float(v) for v in line.split("\t")[4].split()] for line in (after, clean[0])
    )
    assert got == pytest.approx(want, abs=0.5)
