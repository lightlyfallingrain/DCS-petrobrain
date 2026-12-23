--[[
Petrobrain / profiles / Mi-24P -- this aircraft's Lua-side facts (BL-18,
plans/bl-18-aircraft-gating/plan.md). Loaded by `aircraft.lua` when
`LoGetSelfData().Name` is "Mi-24P".

`equipment` must equal `equipment` in
body-layer/config/sequences/mi-24p/aircraft.toml
(body-layer/tests/test_aircraft_config.py).
--]]

return {
    type = "Mi-24P",
    equipment = { "9k113", "ai_pilot_wheel", "flight_mode1" },
}
