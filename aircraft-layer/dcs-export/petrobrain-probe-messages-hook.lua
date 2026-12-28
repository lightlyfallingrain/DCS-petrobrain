--[[
Shows the messages of Export.lua probes on screen. The Export state has no access to
`trigger.action.outText`; this Hook receives "<seconds>|<text>" datagrams on loopback and shows them
through the mission scripting state.

Petrobrain is a single-player DCS World video game add-on; nothing here controls real hardware.
Testing aid, not pipeline code. Used by probes written with the `dcs-probe` skill.

NEEDS   net.allow_dostring_in = { "scripting" } in Saved Games\DCS\Config\autoexec.cfg
DEPLOY  copy to Saved Games\DCS\Scripts\Hooks\, restart DCS. It is idle without a probe.
]]

package.path = package.path .. ";.\\LuaSocket\\?.lua;.\\Scripts\\?.lua;"
package.cpath = package.cpath .. ";.\\LuaSocket\\?.dll;"

local socket = require("socket")
local DCS = require("DCS")

local HOST, PORT = "127.0.0.1", 7809
local POLL_S = 0.2
local MAX_CHARS = 300
local MAX_SECONDS = 600

local relay = {}
local running, nextPollAt = false, 0
local listener

local function logi(text)
    log.write("PetrobrainProbeMessages", log.INFO, text)
end

local function show(datagram)
    local seconds, text = datagram:match("^(%d+)|(.+)$")
    if text == nil then
        return
    end
    text = text:gsub("%c", " "):sub(1, MAX_CHARS)
    seconds = math.min(tonumber(seconds), MAX_SECONDS)
    local code = string.format("trigger.action.outText(%q, %d, true)", "PROBE: " .. text, seconds)
    local called, result, success = pcall(net.dostring_in, "scripting", code)
    if not called or success == false then
        logi("on-screen text failed: " .. tostring(result))
    end
end

function relay.onSimulationStart()
    running, nextPollAt = true, 0
end

function relay.onSimulationFrame()
    if not running or listener == nil then
        return
    end
    local now = DCS.getRealTime()
    if now < nextPollAt then
        return
    end
    nextPollAt = now + POLL_S
    local datagram = listener:receive()
    if datagram then
        show(datagram)
    end
end

function relay.onSimulationStop()
    running = false
end

-- Bound at load, not at simulation start: a probe's first message may be sent before that callback
-- and then waits in the socket buffer.
local sock = socket.udp()
local ok, err = sock:setsockname(HOST, PORT)
if ok then
    sock:settimeout(0)
    listener = sock
else
    logi("cannot listen on port " .. PORT .. ": " .. tostring(err))
end

DCS.setUserCallbacks(relay)
logi("hook loaded")
