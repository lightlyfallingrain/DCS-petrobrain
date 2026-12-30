--[[
Petrobrain / profiles / Mi-8MT -- this aircraft's Lua-side facts (BL-21
stage 3, plans/bl-21-mi8-mode1/plan.md). Loaded by `aircraft.lua` when
`LoGetSelfData().Name` is "Mi-8MT" (the module folder is "Mi-8MTV2", but
the DCS type -- and so the profile key -- is "Mi-8MT", `body-layer/
ROADMAP/BL-21.md`). Mode 1 gains are `flight_profile.lua`'s
`PROFILES["Mi-8MT"]`, keyed by the same type.

**ICS/radio/intercom not yet added** -- BL-21 stage 2's own scope
(`ptt`/`intercom`/`radio`, the Mi-24P's template fields above), not this
plan's. A module that reads one of those tables from this profile reads
`nil` and (same nil-safe posture every `configure` here already has)
self-disables for this aircraft rather than erring.

`equipment` must equal the list in `body-layer/config/sequences/mi-8mt/
aircraft.toml` (`body-layer/tests/test_aircraft_config.py`).
--]]

return {
    type = "Mi-8MT",
    equipment = { "flight_mode1" },

    -- Seat from the camera's offset (`ai_pilot_wheel.lua`). Settled,
    -- research findings "Seats": both seats sit the same 4.0 m ahead of
    -- the reference point, so `boundary_fwd_m` alone cannot split them
    -- (set only because the read is disabled entirely without one);
    -- left is 0.6 m to the left, right 0.6 m to the right, so
    -- `boundary_lateral_m` (point 7) is the real discriminator, "right
    -- of nose" positive, the same convention `flight_control.lua`'s own
    -- terrain projection uses. Pilot = left seat, operator = right (the
    -- Mi-8's side-by-side cockpit, not the Mi-24P's tandem one).
    seats = {
        boundary_fwd_m = 4.0,
        boundary_lateral_m = 0.0,
        camera_min_fwd_m = 2.0,
        camera_max_fwd_m = 6.0,
        camera_max_offaxis_m = 1.5,
    },

    -- Mode 1 axis mapping (`flight_control.lua`). Controls table
    -- (research findings, "Controls (settled)"): `argument = k*command
    -- + b`, inverted here to `command = (argument - b)/k` --
    -- pitch/roll/pedals reduce to a bare sign (k=+-1, b=0, matching the
    -- Mi-24P's own signs, "Signs match the Mi-24P's"); the collective
    -- alone needs the affine `scale`/`offset` (point 2): `argument =
    -- -0.5*command + 0.5` -> `command = 1 - 2*argument`.
    mode1_axes = {
        -- One measured control-position set (findings' "Controls"
        -- table has no per-seat split), reused for both seats.
        seat_args = {
            pilot = { pitch = 180, roll = 181, collective = 191, pedals = 266 },
            operator = { pitch = 180, roll = 181, collective = 191, pedals = 266 },
        },
        -- Left = pilot, right = operator (settled, `seats` above).
        slip_ball_args = { pilot = 15, operator = 94 },
        -- Measured 2026-12-30 at 145 km/h: -0.0144 per deg of sideslip,
        -- the Mi-24P's size (0.013) with the opposite sign.
        slip_ball_sign = -1.0,
        cmd = { pitch = 2001, roll = 2002, pedals = 2003, collective = 2087 },
        sign = { pitch = 1.0, roll = 1.0, pedals = -1.0, collective = -1.0 },
        scale = { collective = -2.0 },
        offset = { collective = 1.0 },
        law_dir = { pitch = 1.0, roll = 1.0, pedals = 1.0, collective = -1.0 },
        axes_enabled = { pitch = true, roll = true, pedals = true, collective = true },
        -- BL-21.md: "same" as the Mi-24P's (42, 40, 41); the gauge
        -- scale itself (110.0, "gauge % = arg x 110") is carried,
        -- unverified on the Mi-8's own rotor/engine gauges.
        rotor_rpm_arg = 42,
        engine_rpm_args = { left = 40, right = 41 },
        rpm_arg_scale_max_pct = 110.0,
        -- BL-21 stage 2d, point 6: `lamp_AP_pitch_roll_on`, settled
        -- from the cockpit and ED's `Devices_specs/MainPanel/
        -- lamps.lua`. Absent from the Mi-24P's own profile (no SAU
        -- off switch to lose there).
        sau_loss_arg = 783,
        -- The lamp's own brightness knob, logged alongside it
        -- (stage 2f review, point 7).
        sau_loss_brightness_arg = 870,
    },
}
