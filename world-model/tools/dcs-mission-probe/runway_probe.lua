--[[
RC-4 (hq-chart-layers) Stage 2a recon probe: dump Airbase.getRunways() output
for every airbase DCS reports, from inside a running Syria mission.

Why this exists: `Airbase.getRunways()` is NOT in any ED-shipped source this
investigation could find (no occurrence in Scripts/, MissionEditor/, or any
.md/.html doc in the installed 2.9.32.30490 tree). It IS confirmed in real
use: Scripts/GeneratedTasks/modules/{airdefence_*,one_plane_airborn_*}.lua
all call `airbase:getRunways()` directly (grep-confirmed against the
installed tree, 2026-12-10). The field names below (course, Name, position,
length, width) come from the Hoggit wiki's `DCS_func_getRunways` page
(https://wiki.hoggitworld.com/view/DCS_func_getRunways) — a forum/community
reference, not an ED primary source — which documents this as a "Mission
Scripting" environment function, the same class as `coord.LOtoLL` and
`land.getHeight` (both already confirmed live-mission-only, M1/M4 recon).
This probe is the actual reproduction: if it runs and produces non-empty
runway tables inside a live mission, that upgrades the field names and the
environment claim from "documented" (Hoggit) to "reproduced-locally".

NOTE: Hoggit's page documents `course` (radians; "multiply by -1 to make it
useful"), `Name` (capital N — not `name`), `position` ({x,y,z}, the
runway's CENTER, not an end), `length`, `width`. No `edge1`/`edge2` fields
are documented — runway endpoints, if needed for 2c's acceptance set, must
be derived as `position +/- (length/2) * unit_vector(course)`. Verify the
exact capitalization and presence of every field against this probe's own
output before `export_chart_control_features.py` (Stage 2c) relies on it.

HOW TO RUN (manual, in-game on the Windows DCS machine) — same workflow as
coord_probe.lua in this directory:
1. Build a throwaway mission on the Syria terrain in the Mission Editor.
2. Add a trigger: type ONCE, condition TIME MORE 5, action DO SCRIPT FILE,
   pointing at this runway_probe.lua file (or paste its contents into a
   DO SCRIPT action).
3. Save the mission, start it, let it run ~10 seconds, then exit.
4. Output is written to Saved Games/DCS/Logs/runway_probe_output.json
   (see DCS_SAVED_GAMES_PATH in WORKFLOW.md / probe_dcs_install.sh).
5. Copy that JSON file into win-mac-sync/wsl-output/, sync back, then move
   it into world-model/data/raw/dcs/<date>/ and note it in the relevant
   raster-chart-viewer/research/*.md finding.

Performs no writes to the DCS installation itself — only to the user's
Saved Games/DCS/Logs directory, same as coord_probe.lua.

CAVEAT (same as coord_probe.lua): DCS's mission-scripting sandbox (Scripts/
MissionScripting.lua) strips `io`/`lfs` by default. If `io.open` below is
nil, this script errors instead of writing output — fall back to
trigger.action.outText(...) to print the JSON into the in-game message log
and transcribe it manually, rather than editing MissionScripting.lua
without explicit user sign-off.
--]]

local out = { airbases = {} }

local bases = world.getAirbases()
for i, base in ipairs(bases) do
  local okName, name = pcall(function() return base:getName() end)
  local okPoint, point = pcall(function() return base:getPoint() end)
  local okRunways, runways = pcall(function() return base:getRunways() end)

  local entry = {
    name = okName and name or nil,
    x = (okPoint and point) and point.x or nil,
    z = (okPoint and point) and point.z or nil,
    getRunways_ok = okRunways,
    getRunways_error = (not okRunways) and tostring(runways) or nil,
    runways = {},
  }

  if okRunways and type(runways) == "table" then
    for j, rw in ipairs(runways) do
      table.insert(entry.runways, {
        course = rw.course,
        Name = rw.Name,
        length = rw.length,
        width = rw.width,
        pos_x = rw.position and rw.position.x or nil,
        pos_y = rw.position and rw.position.y or nil,
        pos_z = rw.position and rw.position.z or nil,
        -- record every key actually present, in case the real table
        -- carries fields Hoggit's page does not document (e.g. edge1/edge2)
        all_keys = (function()
          local keys = {}
          for k, _ in pairs(rw) do table.insert(keys, tostring(k)) end
          return table.concat(keys, ",")
        end)(),
      })
    end
  end

  table.insert(out.airbases, entry)
end

-- Minimal JSON serialization (avoid depending on external json.lua)
local function jsonEscape(s)
  if s == nil then return "" end
  return tostring(s):gsub('"', '\\"')
end

local function numOrNull(n)
  if n == nil or n ~= n then return "null" end -- n ~= n catches NaN
  return string.format("%.6f", n)
end

local function strOrNull(s)
  if s == nil then return "null" end
  return '"' .. jsonEscape(s) .. '"'
end

local lines = {}
table.insert(lines, "{")
table.insert(lines, '  "airbases": [')
for i, ab in ipairs(out.airbases) do
  local comma = (i < #out.airbases) and "," or ""
  table.insert(lines, "    {")
  table.insert(lines, string.format('      "name": %s,', strOrNull(ab.name)))
  table.insert(lines, string.format('      "x": %s,', numOrNull(ab.x)))
  table.insert(lines, string.format('      "z": %s,', numOrNull(ab.z)))
  table.insert(lines, string.format('      "getRunways_ok": %s,', tostring(ab.getRunways_ok)))
  table.insert(lines, string.format('      "getRunways_error": %s,', strOrNull(ab.getRunways_error)))
  table.insert(lines, '      "runways": [')
  for j, rw in ipairs(ab.runways) do
    local rcomma = (j < #ab.runways) and "," or ""
    table.insert(lines, string.format(
      '        {"course": %s, "Name": %s, "length": %s, "width": %s, "pos_x": %s, "pos_y": %s, "pos_z": %s, "all_keys": %s}%s',
      numOrNull(rw.course), strOrNull(rw.Name), numOrNull(rw.length), numOrNull(rw.width),
      numOrNull(rw.pos_x), numOrNull(rw.pos_y), numOrNull(rw.pos_z), strOrNull(rw.all_keys), rcomma))
  end
  table.insert(lines, "      ]")
  table.insert(lines, "    }" .. comma)
end
table.insert(lines, "  ]")
table.insert(lines, "}")

local text = table.concat(lines, "\n")

local logDir = lfs.writedir() .. "Logs/"
local f = io.open(logDir .. "runway_probe_output.json", "w")
if f then
  f:write(text)
  f:close()
  trigger.action.outText("runway_probe: wrote " .. logDir .. "runway_probe_output.json", 20)
else
  trigger.action.outText("runway_probe: FAILED to open output file in " .. logDir, 20)
end
