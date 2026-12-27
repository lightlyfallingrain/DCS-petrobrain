-- Raw radio observations. Python resolves effective paths and playback gain.
local M = {}
local profile = nil
local last_line = nil

local function finite(value)
    if type(value) == "number" and value == value and math.abs(value) < math.huge then
        return value
    end
    return nil
end

function M.push_state(seat)
    if profile == nil or client == nil then
        return
    end
    local values = { radio_aircraft = profile.type, seat = seat }
    local keys = { "radio_aircraft", "seat" }
    for _, field in ipairs(profile.radio.args) do
        keys[#keys + 1] = field[1]
        if seat ~= nil then
            local value = finite(safe_call(function()
                return GetDevice(0):get_argument_value(field[2])
            end))
            if value ~= nil then
                values[field[1]] = math.floor(value * 1000 + 0.5) / 1000
            end
        end
    end
    for _, field in ipairs(profile.radio.frequencies) do
        keys[#keys + 1] = field[1]
        if seat ~= nil then
            local hz = finite(safe_call(function()
                return GetDevice(field[2]):get_frequency()
            end))
            if hz ~= nil and hz >= 1 then
                values[field[1]] = math.floor(hz + 0.5)
            end
        end
    end
    local line = encode_json_line(values, keys)
    if line == last_line then
        return
    end
    local ok, err = client:send(line)
    if not ok then
        debug_log("radio send failed: " .. tostring(err))
        client:close()
        client = nil
        return
    end
    last_line = line
    debug_log("radio state: " .. line:sub(1, -2))
end

function M.force_resend()
    last_line = nil
end

function M.configure(aircraft_profile)
    profile = aircraft_profile ~= nil and aircraft_profile.radio ~= nil and aircraft_profile or nil
    M.force_resend()
end

return M
