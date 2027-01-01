--[[
Petrobrain / profiles / SA342 -- the Gazelle's Lua-side facts, one file for
SA342M, SA342L and SA342Minigun (`aircraft.lua`'s `PROFILE_KEYS`). Mode 1
gains are `flight_profile.lua`'s `PROFILES["SA342"]`, by the same key.

Sources: `aircraft-layer/research/2027-01-01-bl22-gazelle-mode1-probe-
findings.md` (controls, signs, lamps) and `2026-12-30-bl22-gazelle-gauge-
table.md` (gauge calibration).

No `seats`, `ptt`, `intercom` or `radio` table: the modules that read them
switch themselves off for this aircraft.

`equipment` must equal the list in `body-layer/config/rules/sa342/
aircraft.toml` (`body-layer/tests/test_aircraft_config.py`).
--]]

-- One control-position set: both seats' controls move the same arguments.
local CONTROL_ARGS = { pitch = 74, roll = 71, collective = 104, pedals = 266 }

return {
    type = "SA342",
    equipment = { "flight_mode1" },

    mode1_axes = {
        seat_args = { pilot = CONTROL_ARGS, operator = CONTROL_ARGS },
        slip_ball_args = { pilot = 20, operator = 20 },
        -- The ball moves +0.023 to +0.059 per degree of sideslip.
        slip_ball_sign = 1.0,
        cmd = { pitch = 2013, roll = 2014, pedals = 2015, collective = 2087 },
        -- `command = scale * argument + offset`; a bare sign but for the
        -- collective, whose argument runs 0 (down) to 1 (up) while its
        -- command runs 1 to -1.
        sign = { pitch = -1.0, roll = 1.0, pedals = 1.0, collective = -1.0 },
        scale = { collective = -2.0 },
        offset = { collective = 1.0 },
        law_dir = { pitch = 1.0, roll = 1.0, pedals = 1.0, collective = -1.0 },
        axes_enabled = { pitch = true, roll = true, pedals = true, collective = true },

        -- Gauges as {argument, percent}. 100 % is the regulated speed: 387
        -- rotor and 43500 turbine rpm. One turbine, so no `right`.
        rotor_rpm_arg = 52,
        rotor_rpm_table = {
            { 0.096, 0.0 }, { 0.191, 50.0 / 3.87 }, { 0.283, 100.0 / 3.87 },
            { 0.374, 150.0 / 3.87 }, { 0.461, 200.0 / 3.87 }, { 0.549, 250.0 / 3.87 },
            { 0.570, 262.0 / 3.87 }, { 0.665, 316.29 / 3.87 }, { 0.748, 361.05 / 3.87 },
            { 0.802, 100.0 }, { 0.811, 400.0 / 3.87 }, { 0.904, 450.0 / 3.87 },
        },
        engine_rpm_args = { left = 135 },
        engine_rpm_table = {
            { 0.095, 0.0 }, { 0.181, 5000.0 / 435.0 }, { 0.263, 10000.0 / 435.0 },
            { 0.346, 15000.0 / 435.0 }, { 0.424, 20000.0 / 435.0 }, { 0.505, 25000.0 / 435.0 },
            { 0.572, 29000.0 / 435.0 }, { 0.665, 35000.0 / 435.0 }, { 0.748, 40000.0 / 435.0 },
            { 0.802, 100.0 }, { 0.828, 45000.0 / 435.0 }, { 0.909, 50000.0 / 435.0 },
        },
        torque_arg = 16,
        torque_table = {
            { 0.085, 0.0 }, { 0.172, 10.0 }, { 0.253, 20.0 }, { 0.326, 30.0 }, { 0.395, 40.0 },
            { 0.466, 50.0 }, { 0.537, 60.0 }, { 0.607, 70.0 }, { 0.676, 80.0 }, { 0.746, 90.0 },
            { 0.826, 100.0 }, { 0.908, 110.0 },
        },
        -- Blinks from about 95 % torque, steady from 100 %.
        torque_lamp_arg = 17,
        -- The autopilot (PA) master switch: off while he flies.
        ap_master = { device = 7, command = 3001, argument = 31 },
    },
}
