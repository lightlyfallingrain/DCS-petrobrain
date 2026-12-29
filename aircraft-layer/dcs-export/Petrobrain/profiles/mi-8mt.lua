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

**`equipment` has no `flight_mode1`** -- BL-21 stage 3 ends before
enabling it (`body-layer/config/sequences/mi-8mt/aircraft.toml` must
match, and does not list it either). Must equal `equipment` there
(`body-layer/tests/test_aircraft_config.py`).
--]]

return {
    type = "Mi-8MT",
    equipment = {},

    -- Seat from the camera's offset (`ai_pilot_wheel.lua`). Both seats
    -- sit the SAME 4.0 m ahead of the reference point (research
    -- findings, "Seats") -- `boundary_fwd_m` is set only because the
    -- read is disabled entirely without one; `boundary_lateral_m` is
    -- the real discriminator (point 7): left is 0.6 m to the left,
    -- right 0.6 m to the right, boundary at 0.0, "right of nose"
    -- positive (the same convention `flight_control.lua`'s own terrain
    -- projection uses). Pilot = left, operator = right -- an
    -- assumption (the installed module does not say which physical
    -- seat is which, BL-21.md "Known gaps"; the probe did not try
    -- both), flagged here and in implementation.md, not bench-verified.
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
        -- One measured set only (research findings' own "Controls"
        -- table does not split by seat, and `body-layer/ROADMAP/
        -- BL-21.md`'s own arg table lists one set too) -- used for both
        -- seats, an assumption, not bench-verified per seat.
        seat_args = {
            pilot = { pitch = 180, roll = 181, collective = 191, pedals = 266 },
            operator = { pitch = 180, roll = 181, collective = 191, pedals = 266 },
        },
        -- Left = pilot, right = operator (the same assumption `seats`
        -- above makes); `body-layer/ROADMAP/BL-21.md`'s own table.
        slip_ball_args = { pilot = 15, operator = 94 },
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
    },
}
