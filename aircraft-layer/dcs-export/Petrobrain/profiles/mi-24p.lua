--[[
Petrobrain / profiles / Mi-24P -- this aircraft's Lua-side facts (BL-18,
plans/bl-18-aircraft-gating/plan.md). Loaded by `aircraft.lua` when
`LoGetSelfData().Name` is "Mi-24P"; each shared module reads its part
through its own `configure(profile)`. Each comment that says where a value
was measured stays with the module that reads it.

`equipment` must equal `equipment` in
body-layer/config/rules/mi-24p/aircraft.toml
(body-layer/tests/test_aircraft_config.py). Mode 1 gains are
`flight_profile.lua`'s `PROFILES["Mi-24P"]`, keyed by the same type.
--]]

return {
    type = "Mi-24P",
    equipment = { "9k113", "ai_pilot_wheel", "flight_mode1" },

    -- Cockpit intercom/radio trigger args (`ptt_ics.lua`): pilot stick
    -- trigger, operator stick trigger.
    ptt = { pilot = 738, operator = 856 },

    -- SPU-8 intercom panel (`ptt_ics.lua`): NET-1 switch, co-pilot ICS
    -- power switch, volume knob; the device and command that set the
    -- co-pilot ICS switch on at mission start.
    intercom = {
        net1_arg = 377,
        ics_power_arg = 664,
        volume_arg = 457,
        device = 55,
        copilot_ics_on_cmd = 3015,
    },

    radio = {
        args = {
            { "pilot_source", 455 }, { "operator_source", 659 },
            { "pilot_ics", 456 }, { "operator_ics", 660 },
            { "pilot_volume", 453 }, { "operator_volume", 657 },
            { "r863_power", 375 }, { "r863_volume", 511 },
            { "r828_power", 373 }, { "r828_volume", 339 },
        },
        frequencies = { { "r863_hz", 49 }, { "r828_hz", 51 } },
    },

    -- Seat from the camera's forward offset (`ai_pilot_wheel.lua`):
    -- pilot eye x = 3.15 m, operator x = 4.65 m; the boundary splits them.
    seats = {
        boundary_fwd_m = 4.1,
        camera_min_fwd_m = 2.0,
        camera_max_fwd_m = 7.0,
        camera_max_offaxis_m = 1.5,
    },

    -- Mode 1 axis mapping (`flight_control.lua`).
    mode1_axes = {
        seat_args = {
            pilot = { pitch = 1100, roll = 1101, collective = 1102, pedals = 1103 },
            operator = { pitch = 1110, roll = 1111, collective = 1112, pedals = 1113 },
        },
        slip_ball_args = { pilot = 943, operator = 784 },
        cmd = { pitch = 2001, roll = 2002, pedals = 2003, collective = 2087 },
        sign = { pitch = 1.0, roll = 1.0, pedals = -1.0, collective = -1.0 },
        law_dir = { pitch = 1.0, roll = 1.0, pedals = 1.0, collective = -1.0 },
        axes_enabled = { pitch = true, roll = true, pedals = true, collective = true },
        rotor_rpm_arg = 42,
        engine_rpm_args = { left = 40, right = 41 },
        rpm_arg_scale_max_pct = 110.0,
    },
}
