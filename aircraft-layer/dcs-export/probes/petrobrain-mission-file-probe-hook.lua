--[[
Throwaway probe Hook: which mission file does DCS load, and where is it?
BL-15 Stage 2, Stage 0 (`plans/bl15-mission-start/plan-stage2.md`; the
questions are `aircraft-layer/research/2026-12-04-mission-file-at-mission-
start.md`, "What a probe must confirm"). DCS World video game add-on;
nothing here controls real hardware.

**This is a probe, not pipeline code.** Copy it to
`Saved Games\DCS\Scripts\Hooks\`, fly the starts on the card, bring back the
log and the copied files, delete it.

At `onMissionLoadBegin` and `onSimulationStart` it writes, to
`Saved Games\DCS\Logs\petrobrain-mission-file-probe.log`:
`DCS.getMissionFilename()`, `DCS.getMissionName()`, `lfs.tempdir()`, and
`lfs.attributes()` (mode, size, modification) of the returned path and of the
temp copy's candidate paths. At `onSimulationStart` it also copies the
returned file and the temp copy (if found) to
`Saved Games\DCS\Logs\petrobrain-mission-file-probe\<n>-...miz`, so the Mac
can compare their entries without anyone digging in %TEMP%.
--]]

local probe = {}
local starts = 0
local OUT_DIR = lfs.writedir() .. "Logs\\petrobrain-mission-file-probe\\"
local LOG_PATH = lfs.writedir() .. "Logs\\petrobrain-mission-file-probe.log"

local function write_line(msg)
    local f = io.open(LOG_PATH, "a")
    if f then
        f:write(os.date("%Y-%m-%d %H:%M:%S") .. " " .. msg .. "\n")
        f:close()
    end
end

local function try(fn)
    local ok, value = pcall(fn)
    if ok then
        return tostring(value)
    end
    return "ERROR " .. tostring(value)
end

local function describe(path)
    if type(path) ~= "string" or path == "" then
        return "(no path)"
    end
    local ok, attr = pcall(lfs.attributes, path)
    if not ok then
        return path .. " -> ERROR " .. tostring(attr)
    end
    if attr == nil then
        return path .. " -> (does not exist)"
    end
    return string.format("%s -> mode=%s size=%s modification=%s", path, tostring(attr.mode),
        tostring(attr.size), tostring(attr.modification))
end

local function temp_candidates()
    local ok, tmp = pcall(lfs.tempdir)
    local list = {}
    if ok and type(tmp) == "string" then
        list[#list + 1] = tmp .. "tempMission.miz"
        list[#list + 1] = tmp .. "\\tempMission.miz"
        list[#list + 1] = tmp .. "DCS\\tempMission.miz"
        list[#list + 1] = tmp .. "\\DCS\\tempMission.miz"
    end
    return list
end

local function copy_file(src, dst)
    local fin = io.open(src, "rb")
    if fin == nil then
        return "cannot open"
    end
    local data = fin:read("*a")
    fin:close()
    local fout = io.open(dst, "wb")
    if fout == nil then
        return "cannot write"
    end
    fout:write(data)
    fout:close()
    return "copied " .. tostring(#data) .. " bytes"
end

local function report(event)
    local filename = nil
    pcall(function() filename = DCS.getMissionFilename() end)
    write_line(string.format("[%s #%d] getMissionFilename=%s", event, starts, tostring(filename)))
    write_line(string.format("[%s #%d] getMissionName=%s", event, starts, try(function() return DCS.getMissionName() end)))
    write_line(string.format("[%s #%d] tempdir=%s", event, starts, try(function() return lfs.tempdir() end)))
    write_line(string.format("[%s #%d] returned: %s", event, starts, describe(filename)))
    for _, p in ipairs(temp_candidates()) do
        write_line(string.format("[%s #%d] temp candidate: %s", event, starts, describe(p)))
    end
    return filename
end

function probe.onMissionLoadBegin()
    pcall(report, "onMissionLoadBegin")
end

function probe.onSimulationStart()
    starts = starts + 1
    pcall(function()
        local filename = report("onSimulationStart")
        pcall(lfs.mkdir, OUT_DIR)
        if type(filename) == "string" then
            local name = filename:match("([^\\/]+)$") or "returned.miz"
            write_line(string.format("[copy #%d] returned -> %s", starts,
                copy_file(filename, OUT_DIR .. starts .. "-returned-" .. name)))
        end
        for _, p in ipairs(temp_candidates()) do
            local attr = lfs.attributes(p)
            if attr ~= nil and attr.mode == "file" then
                write_line(string.format("[copy #%d] temp %s -> %s", starts, p,
                    copy_file(p, OUT_DIR .. starts .. "-tempMission.miz")))
                break
            end
        end
    end)
end

DCS.setUserCallbacks(probe)
write_line("probe loaded")
