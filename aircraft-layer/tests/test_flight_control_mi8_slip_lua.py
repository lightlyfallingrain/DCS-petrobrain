"""The Mi-8's pedals settle at its rest sideslip instead of running away (BL-21).

Closed loop through the real `flight_control.lua`, with the yaw behaviour fitted to the
2026-12-30 debug flight at 145 km/h: 63 deg of sideslip per 1.0 of pedal argument, zero pedal at
-6.7 deg, and a ball gauge reading -0.0144 per deg, centred at -6.5 deg."""

from __future__ import annotations

import pytest
from test_flight_control_lua import _run
from test_flight_control_mi8_write_bias_closed_loop_lua import _CONFIGURE_MI8, _PLANT

_YAW = """
local beta, course = __BETA0__, 0.0
function LoGetAngleOfSideSlip() return beta end
local plain_device = GetDevice
function GetDevice(id)
    local plain = plain_device(id)
    return { get_argument_value = function(self, arg)
        -- A flown ball trembles; the law reads one that stands still as dead.
        if arg == 15 then return -0.0144 * (beta + 6.5) + 0.002 * math.sin(6.0 * _mock_t) end
        return plain:get_argument_value(arg)
    end }
end
pilot_args.pedals = (beta + 6.7) / 63.0
local function yaw_step(dt)
    local pedal = -(written[2003] or -pilot_args.pedals)
    pilot_args.pedals = pilot_args.pedals + (pedal - pilot_args.pedals) * math.min(1.0, dt / 0.1)
    beta = beta + (63.0 * pilot_args.pedals - 6.7 - beta) * dt / 1.5
    -- The side force of the slip turns the course; bank turns it back.
    course = course + 9.81 * (math.tan(phi * math.pi / 180.0) - 0.0035 * (beta + 6.5))
        / (V_KMH / 3.6) * 180.0 / math.pi * dt
    psi = (course - beta) % 360.0
end
"""


def _fly(beta0: float, seconds: float = 90.0) -> list[tuple[float, ...]]:
    lines = _run(
        _CONFIGURE_MI8
        + _PLANT.replace("__RESPONSE__", "1.0")
        .replace("__TRIM_PITCH__", "0.0")
        .replace("__TRIM_ROLL__", "0.0")
        + _YAW.replace("__BETA0__", repr(beta0))
        + f"""
-- Level flight at the held height: the ball teaches only there.
agl_m, radar_dist = 600.0, 600.0
psi = (-beta) % 360.0
set_measured()
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
set_desired(2, {{ heading_deg = psi, ias_kmh = 150.0 }})
local dt = 1.0 / 140.0
local t = 0.0
for i = 1, math.floor({seconds} / dt) do
    t = t + dt
    flight_control.run_flight_control(t)
    plant_step(dt)
    yaw_step(dt)
    arg_step(t)
    set_measured()
    if i % 14 == 0 then
        print(string.format("%.3f %.4f %.4f %.4f", t, beta, pilot_args.pedals, phi))
    end
end
"""
    )
    return [tuple(float(x) for x in line.split()) for line in lines]


@pytest.mark.parametrize("beta0", [-11.7, -5.0, 2.0])
def test_the_pedals_settle_with_the_ball_centred(beta0: float) -> None:
    rows = _fly(beta0)
    late = [r for r in rows if r[0] >= 45.0]
    slips = [r[1] for r in late]
    assert min(slips) >= -9.5 and max(slips) <= -3.5, (beta0, min(slips), max(slips))
    pedals = [r[2] for r in late]
    assert max(pedals) - min(pedals) <= 0.05, (beta0, min(pedals), max(pedals))
    assert max(abs(r[3]) for r in late) <= 3.0
