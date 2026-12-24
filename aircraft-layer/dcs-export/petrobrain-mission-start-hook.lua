--[[
Aircraft Layer -- mission-start signal Hook script.

Deploy: copy this file to `Saved Games\DCS\Scripts\Hooks\` on the Windows
box (see aircraft-layer/WORKFLOW.md). This is the canonical, version-
controlled copy; the deployed copy is not tracked by this repo, same
discipline as Export.lua and the other Hook scripts.

Registers `onSimulationStart`, increments a local sequence counter, attempts
to read the live mission's `theatre` string over the
`net.dostring_in("scripting", ...)` bridge, and sends one UDP datagram to
`collector.mission_start_receiver.MissionStartReceiver`, port 7799.

**One-shot per mission start, not a per-frame poll.** There is nothing to
drain -- `onSimulationStart` itself is the signal. `onSimulationFrame` only
retries the WB-2 flight census (`CENSUS_CODE`) once a second until the
player's unit exists, then sends it once as a `roster` message.
`onSimulationStop` sends a `stop` message. Both carry the mission start's
`sequence`, so body-layer can tell which mission they belong to
(`plans/wb-2-lifecycle/plan.md`).

**`theatre` resolution is read-only and best-effort.** `net.dostring_in
("scripting", "return env.mission.theatre")` is the hard-coded expression
run -- never built from network input, mission data, or any other runtime
value, same posture as every other `dostring_in` call in this codebase. If
the call fails, raises, or returns something other than a string, `theatre`
is sent as `null` rather than blocking the rest of the signal -- body-layer
treats a `null` theatre as "no new theatre information this (re)start", per
`aircraft-layer/src/schema/mission_start.py`'s own docstring, not a parse
failure.

**Wire format (this script -> collector), UDP, one JSON object per
datagram** (matches `aircraft-layer/src/schema/mission_start.py`):
    {"sequence": <int>, "theatre": "<string>"|null,
     "qnh": <number>|null, "atmosphere_type": <int>|null,
     "mission_path": "<string>"|null, "temp_mission_path": "<string>"|null}
    {"kind": "roster", "sequence": <int>, "payload": "<census string>"}
    {"kind": "stop", "sequence": <int>}
(`roster`/`stop` match `aircraft-layer/src/schema/flight_roster.py`.)

Reuses DCS's own shipped JSON encoder (`Scripts\JSON.lua`) and LuaSocket's
`package.path`/`cpath` extension, same approach as every other Hook script
in this directory.

**`qnh`/`atmosphere_type` added by `BL-B118`** (`plans/
bl16-qnh-mission-start/plan.md`) -- read the same best-effort,
`net.dostring_in` way as `theatre`, mirroring `resolveTheatre()` exactly.
`qnh` (`env.mission.weather.qnh`, mmHg) is what body-layer's operator-
altimeter sync loop drives the cockpit toward; `atmosphere_type`
(`env.mission.weather.atmosphere_type`) rides beside it purely for the
record, in case a dynamic-weather mission's `qnh` turns out not to be
meaningful -- neither field is special-cased here.

**`mission_path`/`temp_mission_path` added by BL-15 Stage 2**
(`plans/bl15-mission-start/plan-stage2.md`, Stage 4), read the same
best-effort, `pcall`/`nil`-on-failure way: `mission_path` is
`DCS.getMissionFilename()`, made **absolute** via `lfs.currentdir()`
(the Stage 0 probe confirmed it is returned relative to DCS's working
directory, e.g. `.\Mods\aircraft\...`, in all 5 of 5 starts probed --
`aircraft-layer/research/2026-12-04-mission-file-at-mission-start.md`);
`temp_mission_path` is `lfs.tempdir() .. "tempMission.miz"`, the exact
path the same probe confirmed DCS flies from. The collector reads the
content from `temp_mission_path` and computes the reuse key from
`mission_path`'s file (falling back to the temp copy's own entries if
that path is unusable) -- see `collector.mission_file`'s module
docstring for the split.
--]]

log.write("PetrobrainMissionStart", log.INFO, "Loading - Petrobrain mission start")

package.path = package.path
    .. ";.\\LuaSocket\\?.lua;"
    .. ".\\Scripts\\?.lua;"
    .. ".\\Scripts\\UI\\?.lua;"
package.cpath = package.cpath .. ";.\\LuaSocket\\?.dll;"

local socket = require("socket")
local DCS = require("DCS")

local JSON = loadfile("Scripts\\JSON.lua")()

--: WB-2 flight census: the player's unit name on the first line, then one
--: line per other unit of the player's group, `<unit_name>\t<type>\t<human>`
--: (`human` is `1` when `getPlayerName()` names a player). `WAIT` while
--: there is no player unit yet. A fixed string literal, never built from
--: runtime values. The collector parses it (`schema.flight_roster`).
local CENSUS_CODE = [[
local player = world.getPlayer()
if player == nil then return "WAIT" end
local grp = player:getGroup()
if grp == nil then return "WAIT" end
local playerName = player:getName()
local lines = { playerName }
for _, u in ipairs(grp:getUnits() or {}) do
    if u and u:isExist() and u:getName() ~= playerName then
        local nameOk, pname = pcall(function() return u:getPlayerName() end)
        local human = (nameOk and pname ~= nil) and "1" or "0"
        lines[#lines + 1] = u:getName() .. "\t" .. tostring(u:getTypeName()) .. "\t" .. human
    end
end
return table.concat(lines, "\n")
]]

--: Census retry interval, wall clock: model time stands still in the
--: briefing, where the census already answers.
local CENSUS_RETRY_S = 1.0

--: Loopback UDP port `collector.mission_start_receiver.DEFAULT_PORT`
--: listens on -- must match exactly.
local MISSION_START_PORT = 7799
local MISSION_START_HOST = "127.0.0.1"

local petrobrainMissionStart = {}

local sequence = 0
local sendSocket = nil
local censusPending = false
local nextCensusAt = 0
local censusWaitLogged = false

local function logi(message)
    log.write("PetrobrainMissionStart", log.INFO, message)
end

--: The Hooks' shared `dostring` wrapper shape: `ok` is true only if the bridge call itself did not raise AND
--: `dostring_in`'s own success flag was not explicitly `false`.
local function dostring(state, code)
    local callOk, result, success = pcall(net.dostring_in, state, code)
    if not callOk then
        return false, "raised: " .. tostring(result)
    end
    return success ~= false, result
end

--: Best-effort read of the live mission's theatre string. Returns `nil`
--: (never raises) on any failure -- the mission-start signal must still be
--: sent even if theatre resolution does not work this firing.
local function resolveTheatre()
    local ok, result = dostring("scripting", "return env.mission.theatre")
    if ok and type(result) == "string" and result ~= "" then
        return result
    end
    return nil
end

--: `BL-B118` -- best-effort read of the live mission's QNH (mmHg),
--: mirroring `resolveTheatre()` exactly. Returns `nil` (never raises) on
--: any failure or non-number result.
local function resolveQnh()
    local ok, result = dostring("scripting", "return env.mission.weather.qnh")
    if ok and type(result) == "number" then
        return result
    end
    return nil
end

--: `BL-B118` -- same shape as `resolveQnh()`, for `env.mission.
--: weather.atmosphere_type`, carried for the record only.
local function resolveAtmosphereType()
    local ok, result = dostring("scripting", "return env.mission.weather.atmosphere_type")
    if ok and type(result) == "number" then
        return result
    end
    return nil
end

--: BL-15 Stage 2 (`plans/bl15-mission-start/plan-stage2.md`, Stage 4) --
--: best-effort absolute path of the original mission file.
--: `DCS.getMissionFilename()` is confirmed by the Stage 0 probe to return
--: a path relative to DCS's working directory (e.g. `.\Mods\aircraft\
--: ...`) in every start probed, mixing `\`/`/` separators -- made
--: absolute here via `lfs.currentdir()` so the collector (a separate
--: process, possibly not started from DCS's own working directory) can
--: open it without guessing. Returns `nil` (never raises) on any
--: failure, or if the returned path is already absolute (a drive letter
--: prefix), unchanged.
local function resolveMissionPath()
    local ok, filename = pcall(function() return DCS.getMissionFilename() end)
    if not ok or type(filename) ~= "string" or filename == "" then
        return nil
    end
    if filename:match("^%a:[\\/]") then
        return filename
    end
    local curOk, curDir = pcall(lfs.currentdir)
    if not curOk or type(curDir) ~= "string" or curDir == "" then
        return nil
    end
    local relative = filename:gsub("^%.[\\/]+", "")
    return curDir .. "\\" .. relative
end

--: BL-15 Stage 2 -- the temp copy DCS actually flies from, confirmed by
--: the Stage 0 probe to be exactly `lfs.tempdir() .. "tempMission.miz"`,
--: present at both `onMissionLoadBegin` and `onSimulationStart`. Returns
--: `nil` (never raises) only if `lfs.tempdir()` itself fails -- this
--: does not check the file exists; that is the collector's job when it
--: reads it.
local function resolveTempMissionPath()
    local ok, tempDir = pcall(lfs.tempdir)
    if not ok or type(tempDir) ~= "string" or tempDir == "" then
        return nil
    end
    return tempDir .. "tempMission.miz"
end

local function send(seq, message)
    if sendSocket == nil then
        sendSocket = socket.udp()
    end
    local ok, err = sendSocket:sendto(JSON:encode(message), MISSION_START_HOST, MISSION_START_PORT)
    if not ok then
        logi("send failed for sequence=" .. tostring(seq) .. ": " .. tostring(err))
    end
end

local function sendMissionStart(seq, theatre, qnh, atmosphereType, missionPath, tempMissionPath)
    send(seq, {
        sequence = seq,
        theatre = theatre,
        qnh = qnh,
        atmosphere_type = atmosphereType,
        mission_path = missionPath,
        temp_mission_path = tempMissionPath,
    })
end

--: One census attempt. Sends the roster and returns true once the player
--: unit exists; returns false to retry.
local function tryCensus()
    local ok, result = dostring("scripting", CENSUS_CODE)
    if not ok or type(result) ~= "string" or result == "WAIT" or result == "" then
        if not censusWaitLogged then
            censusWaitLogged = true
            logi("census waiting: ok=" .. tostring(ok) .. " result=" .. tostring(result))
        end
        return false
    end
    send(sequence, { kind = "roster", sequence = sequence, payload = result })
    logi("census sent sequence=" .. tostring(sequence) .. " lines=" .. tostring(select(2, result:gsub("\n", "")) + 1))
    return true
end

function petrobrainMissionStart.onSimulationFrame()
    if not censusPending then
        return
    end
    local now = DCS.getRealTime()
    if now < nextCensusAt then
        return
    end
    nextCensusAt = now + CENSUS_RETRY_S
    local ok, done = pcall(tryCensus)
    if not ok then
        logi("census failed: " .. tostring(done))
    elseif done then
        censusPending = false
    end
end

function petrobrainMissionStart.onSimulationStop()
    censusPending = false
    logi("onSimulationStop sequence=" .. tostring(sequence))
    local ok, err = pcall(send, sequence, { kind = "stop", sequence = sequence })
    if not ok then
        logi("stop send failed: " .. tostring(err))
    end
end

function petrobrainMissionStart.onSimulationStart()
    sequence = sequence + 1
    local theatreOk, theatre = pcall(resolveTheatre)
    local resolvedTheatre = theatreOk and theatre or nil
    local qnhOk, qnh = pcall(resolveQnh)
    local resolvedQnh = qnhOk and qnh or nil
    local atmosphereOk, atmosphereType = pcall(resolveAtmosphereType)
    local resolvedAtmosphereType = atmosphereOk and atmosphereType or nil
    local missionPathOk, missionPath = pcall(resolveMissionPath)
    local resolvedMissionPath = missionPathOk and missionPath or nil
    local tempMissionPathOk, tempMissionPath = pcall(resolveTempMissionPath)
    local resolvedTempMissionPath = tempMissionPathOk and tempMissionPath or nil
    logi(
        "onSimulationStart sequence=" .. tostring(sequence)
            .. " theatre=" .. tostring(resolvedTheatre)
            .. " qnh=" .. tostring(resolvedQnh)
            .. " atmosphere_type=" .. tostring(resolvedAtmosphereType)
            .. " mission_path=" .. tostring(resolvedMissionPath)
            .. " temp_mission_path=" .. tostring(resolvedTempMissionPath)
    )
    local ok, err = pcall(
        sendMissionStart,
        sequence,
        resolvedTheatre,
        resolvedQnh,
        resolvedAtmosphereType,
        resolvedMissionPath,
        resolvedTempMissionPath
    )
    if not ok then
        logi("sendMissionStart failed: " .. tostring(err))
    end
    censusPending = true
    censusWaitLogged = false
    nextCensusAt = 0
end

DCS.setUserCallbacks(petrobrainMissionStart)

logi("loaded")
