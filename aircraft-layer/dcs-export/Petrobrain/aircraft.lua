--[[
Petrobrain / aircraft -- which aircraft the player flies, and that
aircraft's profile (BL-18, plans/bl-18-aircraft-gating/plan.md). One of the
`dofile`-loaded module chunks `Export.lua` composes; depends only on
`core`'s bare globals (`safe_call`, `debug_log`).

The type is DCS's own `LoGetSelfData().Name` (e.g. "Mi-24P"), resolved
once per mission: at the first sample that carries it after
`LuaExportStart`, then held until `LuaExportStop` (a type change inside
one mission is not followed). The profile is
`Petrobrain/profiles/<lower-cased key>.lua`, the same key body-layer uses
for `config/rules/<dir>/`: the type itself, or `PROFILE_KEYS`' entry for a
type that shares one. A type without a profile file is a known,
valid state: no profile, no equipment -- the components that need one stay
off and the crew works with naked eye and binoculars.

`M.has(name)` answers for one equipment flag of the profile
(`9k113`, `ai_pilot_wheel`, `flight_mode1`); false before resolution and
for an aircraft without a profile. `Export.lua` and `commands.lua` gate
the Mi-24P-only components on it.

Shared modules hold their aircraft-bound values (arguments, commands,
seat geometry) as locals bound by their own `configure(profile)`, which
this module calls on resolve and with `nil` on reset: until then, and on
an aircraft without that part of a profile, they read and write nothing.
--]]

local M = {}

-- Type names reach a file path, so only plain identifier characters pass
-- (every DCS type name seen so far: "Mi-24P", "Mi-8MT", "UH-1H",
-- "AH-64D_BLK_II", "SA342M").
local TYPE_NAME_PATTERN = "^[%w%-_]+$"

-- Types that fly one shared definition, by the key that names it; any other
-- type is its own key. Equal to body-layer's `belief.effector_registry.
-- AIRCRAFT_KEYS` (parity test there).
local PROFILE_KEYS = {
    ["SA342M"] = "SA342",
    ["SA342L"] = "SA342",
    ["SA342Minigun"] = "SA342",
}

-- Modules with a `configure(profile)`, read as bare globals at call time
-- (all are loaded by then; one that failed to load is skipped).
local CONFIGURED_MODULES = { "flight_profile", "flight_control", "ai_pilot_wheel", "ptt_ics", "radio" }

local resolved = false
local type_name = nil
local profile = nil
local equipment = {}

local function configure_modules(p)
    for _, name in ipairs(CONFIGURED_MODULES) do
        local mod = rawget(_G, name)
        if type(mod) == "table" and type(mod.configure) == "function" then
            local ok, err = pcall(mod.configure, p)
            if not ok then
                debug_log("aircraft: " .. name .. ".configure failed: " .. tostring(err))
            end
        end
    end
end

local function profile_path(dir)
    return lfs.writedir() .. "Scripts\\Petrobrain\\profiles\\" .. dir .. ".lua"
end

local function load_profile(name)
    if not string.find(name, TYPE_NAME_PATTERN) then
        debug_log("aircraft: type name " .. string.format("%q", name)
            .. " is not a plain identifier; no profile")
        return nil
    end
    local key = PROFILE_KEYS[name] or name
    local path = profile_path(string.lower(key))
    local f = io.open(path, "r")
    if f == nil then
        debug_log("aircraft: no profile for " .. name .. "; naked eye and binoculars only")
        return nil
    end
    f:close()
    local ok, result = pcall(dofile, path)
    if not ok or type(result) ~= "table" then
        debug_log("aircraft: profile for " .. name .. " failed to load: " .. tostring(result))
        return nil
    end
    if result.type ~= key then
        debug_log("aircraft: profile file for " .. name .. " names type "
            .. tostring(result.type) .. "; ignored")
        return nil
    end
    return result
end

-- Resolves the type from the first `LoGetSelfData` that carries one. A
-- no-op once resolved; cheap enough to call every frame until then.
local function resolve()
    if resolved then
        return
    end
    local self_data = safe_call(LoGetSelfData)
    if self_data == nil or type(self_data.Name) ~= "string" or self_data.Name == "" then
        return
    end
    type_name = self_data.Name
    profile = load_profile(type_name)
    equipment = {}
    if profile ~= nil and type(profile.equipment) == "table" then
        for _, flag in ipairs(profile.equipment) do
            equipment[flag] = true
        end
    end
    resolved = true
    configure_modules(profile)
    debug_log("aircraft: " .. type_name .. (profile ~= nil and " (profile loaded)" or " (no profile)"))
end

local function reset()
    resolved = false
    type_name = nil
    profile = nil
    equipment = {}
    configure_modules(nil)
end

M.resolve = resolve
M.on_start = reset
M.on_stop = reset
M.is_resolved = function() return resolved end
M.type_name = function() return type_name end
M.profile = function() return profile end
M.has = function(flag) return equipment[flag] == true end

return M
