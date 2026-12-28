--[[
Throwaway probe Hook script for WM-B21: can world-model gather its data from DCS during flight,
one small snail cell at a time, without a stutter the pilot feels?

Petrobrain is a single-player DCS World video game add-on; nothing here controls real hardware.

**This is a probe, not pipeline code.** Deployed by hand for one sortie, deleted afterwards. Plan:
`plans/wm-b21/plan.md`, stage P1. Card: `docs/acceptance/2026-12-28-wm-b21-gather-probe.md`.

What it measures, in run order (bulk building positions last, after the stutter phases):

  1. `world.getAirbases()`: names, categories, positions, runway counts (one call).
  2. `land.getSurfaceType` cost per point on a 100 m lattice, alone and together with
     `land.getHeight`, on ground not touched before (cold).
  3. `world.searchObjects(SCENERY)` cost per snail cell (depths 6, 5, 4: 137 m, 412 m, 1.23 km)
     in a dense city, a village and open desert, and positions of every building for one cell
     per area, for an offline outline comparison. Also whether a handler returning `false`
     stops the search (the hard cap the design needs).
  4. `land.getClosestPointOnRoads` from a 100 m lattice over the village: cost, and the snapped
     points for an offline comparison with the stored road network.
  5. Felt stutter: gathering-shaped calls (height + surface type, sized from step 2 to about
     2 ms) at 1 call/s for 60 s, then 4 calls/s for 60 s, with quiet gaps. On-screen messages
     name each phase; only the pilot can say whether it was felt.

Timing is taken in this Hook around each `net.dostring_in` call (`os.clock`, 1 ms granularity
on Windows); mission scripting has no `os`. One bridge call per tick, never a burst. Ladders
start small and grow only while the measured cost predicts the next size fits
`LADDER_BUDGET_MS`. A call over `ABORT_MS` ends its measurement; a second one stops the probe.

`land.getHeight` and `land.getSurfaceType` take a 2D vector whose `y` is world z.

PREREQUISITE: `Saved Games/DCS/Config/autoexec.cfg` contains
`net.allow_dostring_in = { "scripting" }` (already present for the other Petrobrain Hooks).

DEPLOY: copy to `Saved Games/DCS/Scripts/Hooks/`, fly any Syria mission, delete afterwards.
Summaries go to `dcs.log` (prefix `PetrobrainWmB21Probe`); raw results (positions, snapped road
points, airbases) to `Saved Games/DCS/Logs/petrobrain-wm-b21-probe.log`.
]]

local DCS = require("DCS")

local LOG_PREFIX = "PetrobrainWmB21Probe"
local RAW_PATH = lfs.writedir() .. "Logs\\petrobrain-wm-b21-probe.log"

local START_DELAY_S = 10.0
--: Gap between measurement calls; the game gets every frame in between.
local TICK_S = 0.25
--: Ladders stop growing past this predicted cost (doubled for 1 ms clock granularity).
local LADDER_BUDGET_MS = 8.0
--: Target cost of one gathering call in the stutter phases.
local GATHER_BUDGET_MS = 2.0
local GATHER_MAX_POINTS = 215
local GATHER_MIN_POINTS = 10
--: A call over this ends its measurement (no repeat, no larger size); that cost is itself the
--: finding. The `MAX_SLOW_CALLS`-th such call stops the whole probe, so one dense city cannot cost
--: the rest of the sortie and repeated stalls cannot happen.
local ABORT_MS = 40.0
local MAX_SLOW_CALLS = 2
local STUTTER_WARN_MS = 12.0
local REPEATS = 5
local SCENERY_REPEATS = 3
--: Metres between fresh patches, so each measured call touches ground not touched before.
local PATCH_STRIDE_M = 4000
local LATTICE_M = 100
local MESSAGE_SECONDS = 8

local AREAS = {
    { name = "dense_mezzeh", x = -171265.8281, z = 25122.6621 },
    --: Stamo, inside the stored latakia-20km region (OSM outline and roads to compare against).
    { name = "village_stamo", x = 50129.7137, z = 2894.5468 },
    { name = "desert_deir", x = 25885.5547, z = 390774.8750 },
}
local VILLAGE = AREAS[2]
--: Snail depths, smallest cell first. Side = 100 km / 3^depth.
local SCENERY_DEPTHS = { 6, 5, 4 }
local SURFACE_SIZES = { 10, 50, 150 }
--: Lattice points per road call: square sides 3, 7 and 12 at 100 m.
local ROAD_SIZES = { 9, 49, 144 }

local STUTTER_PHASES = {
    { label = "quiet_before", seconds = 30, rate = 0, text = "Petrobrain probe: quiet 30 s. Fly normally." },
    { label = "gather_1hz", seconds = 60, rate = 1, text = "Petrobrain probe: PHASE A, 1 call/s for 60 s." },
    { label = "quiet_between", seconds = 20, rate = 0, text = "Petrobrain probe: quiet 20 s." },
    { label = "gather_4hz", seconds = 60, rate = 4, text = "Petrobrain probe: PHASE B, 4 calls/s for 60 s." },
}

local probe = {}
local simulationRunning = false
local startAt = nil
local nextCallAt = 0
local aborted = false
local finished = false
local job = nil
local jobs = {}
local jobIndex = 0
local ownX, ownZ = VILLAGE.x, VILLAGE.z
local ownSource = "fallback:village_stamo"
local patchCounter = 0
local slowCalls = 0
local gatherPerItemMs = nil
--: area name -> { [depth] = peak ms of the count-only search }
local sceneryPeak = {}

local function logi(message)
    log.write(LOG_PREFIX, log.INFO, message)
end

local function writeRaw(label, ms, result)
    local f = io.open(RAW_PATH, "a")
    if f == nil then
        logi("cannot open raw log " .. RAW_PATH)
        return
    end
    f:write(string.format("%s|%.2f|%s\n", label, ms, tostring(result)))
    f:close()
end

local function dostring(code)
    local callOk, result, success = pcall(net.dostring_in, "scripting", code)
    if not callOk then
        return false, "raised: " .. tostring(result)
    end
    return success ~= false, result
end

local function say(text)
    dostring(string.format("trigger.action.outText(%q, %d)", text, MESSAGE_SECONDS))
end

local function summarise(samples)
    local sorted, total = {}, 0
    for i, v in ipairs(samples) do
        sorted[i] = v
        total = total + v
    end
    table.sort(sorted)
    if #sorted == 0 then
        return 0, 0, 0
    end
    return total / #sorted, sorted[math.ceil(#sorted / 2)], sorted[#sorted]
end

local function nextPatch()
    patchCounter = patchCounter + 1
    return ownX + (patchCounter % 20) * PATCH_STRIDE_M, ownZ + math.floor(patchCounter / 20) * PATCH_STRIDE_M
end

local function advance()
    jobIndex = jobIndex + 1
    local f = jobs[jobIndex]
    if f == nil then
        finished = true
        say("Petrobrain probe: finished. Thank you.")
        logi("=== WM-B21 gather probe end ===")
        return
    end
    f()
end

--: `codeFor(i)` gives the i-th call's code, or nil for a call-free wait tick.
local function startJob(spec)
    spec.samples = {}
    spec.results = {}
    spec.index = 0
    spec.interval = spec.interval or TICK_S
    job = spec
end

local function runOnce(label, code, raw, onResult)
    startJob({
        label = label,
        count = 1,
        codeFor = function()
            return code
        end,
        onDone = function(samples, results)
            logi(string.format("%s: ms=%.2f result=%s", label, samples[1] or -1, string.sub(tostring(results[1]), 1, 300)))
            if raw then
                writeRaw(label, samples[1] or -1, results[1])
            end
            if onResult then
                onResult(results[1])
            end
            advance()
        end,
    })
end

--: Measures each size in turn; stops growing once the next size is predicted over budget.
--: `onFinish(perItemPeakMs)` receives the last measured size's peak cost per item.
local function ladder(label, sizes, rung, repeats, codeFor, perItemMean, perItemPeak, onFinish)
    local n = sizes[rung]
    if n == nil then
        onFinish(perItemPeak)
        return
    end
    if perItemMean ~= nil and n * perItemMean * 2.0 > LADDER_BUDGET_MS then
        logi(string.format("%s_%d: SKIPPED, predicted %.2f ms over the %.1f ms budget", label, n, n * perItemMean * 2.0, LADDER_BUDGET_MS))
        onFinish(perItemPeak)
        return
    end
    startJob({
        label = label .. "_" .. n,
        count = repeats,
        codeFor = function(i)
            return codeFor(n, i)
        end,
        onDone = function(samples, results)
            local mean, med, peak = summarise(samples)
            local meanPer = math.max(mean, 0.2) / n
            local peakPer = math.max(peak, 1.0) / n
            logi(string.format(
                "%s_%d: calls=%d mean_ms=%.3f med_ms=%.2f PEAK_ms=%.2f mean_per_item_us=%.1f peak_per_item_us=%.1f%s result=%s",
                label, n, #samples, mean, med, peak, mean / n * 1000.0, peak / n * 1000.0,
                peak >= STUTTER_WARN_MS and " STUTTER_LIKELY" or "",
                string.sub(tostring(results[#results]), 1, 200)
            ))
            if job.tooSlow then
                onFinish(peakPer)
                return
            end
            ladder(label, sizes, rung + 1, repeats, codeFor, meanPer, peakPer, onFinish)
        end,
    })
end

local LOCATE_CODE = [[
local ok, unit = pcall(world.getPlayer)
if not ok or unit == nil then return "ERR|world.getPlayer unavailable" end
local okP, p = pcall(function() return unit:getPoint() end)
if not okP or p == nil then return "ERR|getPoint failed" end
return string.format("OK|%.1f|%.1f", p.x, p.z)
]]

local AIRBASES_CODE = [[
local ok, list = pcall(world.getAirbases)
if not ok or type(list) ~= "table" then return "ERR|getAirbases" end
local parts, runwayKeys = {}, "none"
for _, ab in ipairs(list) do
    local okN, name = pcall(function() return ab:getName() end)
    local okP, p = pcall(function() return ab:getPoint() end)
    local okD, d = pcall(function() return ab:getDesc() end)
    local okR, rw = pcall(function() return ab:getRunways() end)
    local nr = -1
    if okR and type(rw) == "table" then
        nr = #rw
        if nr > 0 and runwayKeys == "none" and type(rw[1]) == "table" then
            local keys = {}
            for k, v in pairs(rw[1]) do keys[#keys + 1] = tostring(k) .. "=" .. tostring(v) end
            runwayKeys = (table.concat(keys, " "):gsub("[;|]", "_"))
        end
    end
    local label = (tostring(okN and name or "?"):gsub("[;,|]", "_"))
    local cat = (okD and type(d) == "table" and d.category) or -1
    if okP and p then
        parts[#parts + 1] = string.format("%s,%s,%.0f,%.0f,%d", label, tostring(cat), p.x, p.z, nr)
    end
end
return tostring(#list) .. "|runway1:" .. runwayKeys .. "|" .. table.concat(parts, ";")
]]

local function surfaceCode(n, x0, z0, withHeight)
    return string.format(
        [[
local n, x0, z0, wh = %d, %f, %f, %s
local side = math.ceil(math.sqrt(n))
local c, errs, hsum = { 0, 0, 0, 0, 0, 0 }, 0, 0
for i = 0, n - 1 do
    local p = { x = x0 + (i %% side) * %d, y = z0 + math.floor(i / side) * %d }
    local ok, s = pcall(land.getSurfaceType, p)
    if ok and s and c[s] then c[s] = c[s] + 1 else errs = errs + 1 end
    if wh then
        local okH, h = pcall(land.getHeight, p)
        if okH and h then hsum = hsum + h else errs = errs + 1 end
    end
end
return table.concat(c, ",") .. "|errs=" .. errs .. "|hsum=" .. string.format("%%.0f", hsum)
]],
        n, x0, z0, withHeight and "true" or "false", LATTICE_M, LATTICE_M
    )
end

--: `keep`: return every object's position and type index. `stopAfter` > 0: the handler returns
--: false once that many objects were seen, to learn whether that stops the search.
local function sceneryCode(cx, cz, radius, keep, stopAfter)
    return string.format(
        [[
local cx, cz, r, keep, stopAfter = %f, %f, %f, %s, %d
local okH, gy = pcall(land.getHeight, { x = cx, y = cz })
if not okH or gy == nil then return "ERR|getHeight" end
local vol = { id = world.VolumeType.SPHERE, params = { point = { x = cx, y = gy, z = cz }, radius = r } }
local count, out, types, typeIx = 0, {}, {}, {}
local ok, err = pcall(world.searchObjects, Object.Category.SCENERY, vol, function(obj)
    count = count + 1
    if keep then
        local okP, p = pcall(function() return obj:getPoint() end)
        local okT, t = pcall(function() return obj:getTypeName() end)
        t = (okT and t) and tostring(t) or "?"
        local ix = typeIx[t]
        if ix == nil then
            types[#types + 1] = (t:gsub("[;,|]", "_"))
            ix = #types
            typeIx[t] = ix
        end
        if okP and p then out[#out + 1] = string.format("%%.0f,%%.0f,%%d", p.x, p.z, ix) end
    end
    if stopAfter > 0 and count >= stopAfter then return false end
    return true
end)
if not ok then return "ERR|" .. tostring(err) end
return tostring(count) .. "|" .. table.concat(types, ",") .. "|" .. table.concat(out, ";")
]],
        cx, cz, radius, keep and "true" or "false", stopAfter
    )
end

local function roadsCode(cx, cz, n, kind)
    local side = math.floor(math.sqrt(n) + 0.5)
    local half = (side - 1) * LATTICE_M / 2
    return string.format(
        [[
local side, x0, z0, kind = %d, %f, %f, %q
local out, errs = {}, 0
for i = 0, side * side - 1 do
    local px = x0 + (i %% side) * %d
    local pz = z0 + math.floor(i / side) * %d
    local ok, rx, rz = pcall(land.getClosestPointOnRoads, kind, px, pz)
    if ok and type(rx) == "table" then rx, rz = rx.x, rx.y end
    if ok and rx and rz then
        out[#out + 1] = string.format("%%.0f,%%.0f", rx, rz)
    else
        errs = errs + 1
    end
end
return tostring(#out) .. "|errs=" .. errs .. "|" .. table.concat(out, ";")
]],
        side, cx - half, cz - half, kind, LATTICE_M, LATTICE_M
    )
end

local function cellRadius(depth)
    return 100000 / (3 ^ depth) * math.sqrt(2) / 2
end

local function sceneryLadder(area)
    return function()
        local depthIx = 0
        local lastPerAreaMs = nil
        local function nextDepth()
            depthIx = depthIx + 1
            local depth = SCENERY_DEPTHS[depthIx]
            if depth == nil then
                advance()
                return
            end
            local r = cellRadius(depth)
            if lastPerAreaMs ~= nil then
                local predicted = lastPerAreaMs * r * r * 2.0
                if predicted > LADDER_BUDGET_MS then
                    logi(string.format("scenery_%s_d%d: SKIPPED, predicted %.2f ms by area", area.name, depth, predicted))
                    advance()
                    return
                end
            end
            local label = string.format("scenery_%s_d%d", area.name, depth)
            startJob({
                label = label,
                count = SCENERY_REPEATS,
                codeFor = function()
                    return sceneryCode(area.x, area.z, r, false, 0)
                end,
                onDone = function(samples, results)
                    local mean, med, peak = summarise(samples)
                    local count = tonumber(tostring(results[1]):match("^(%d+)")) or -1
                    logi(string.format(
                        "%s: radius_m=%.0f objects=%d calls=%d mean_ms=%.3f med_ms=%.2f PEAK_ms=%.2f%s",
                        label, r, count, #samples, mean, med, peak, peak >= STUTTER_WARN_MS and " STUTTER_LIKELY" or ""
                    ))
                    sceneryPeak[area.name] = sceneryPeak[area.name] or {}
                    sceneryPeak[area.name][depth] = peak
                    --: Mean over the repeats, floored like `ladder`: a peak floored at the 1 ms clock
                    --: step would predict every 9x larger cell over budget.
                    lastPerAreaMs = math.max(mean, 0.2) / (r * r)
                    if job.tooSlow then
                        advance()
                        return
                    end
                    nextDepth()
                end,
            })
        end
        nextDepth()
    end
end

--: The first depth from `wantedDepth` down to the smallest cell whose count-only peak left a
--: fourfold margin under `ABORT_MS` (a positions call costs more than a count), or nil.
local function safeDepth(areaName, wantedDepth)
    local peaks = sceneryPeak[areaName] or {}
    for depth = wantedDepth, SCENERY_DEPTHS[1] do
        if peaks[depth] ~= nil and peaks[depth] * 4.0 <= ABORT_MS then
            return depth
        end
    end
    return nil
end

local function sceneryPositions(area, wantedDepth)
    return function()
        local depth = safeDepth(area.name, wantedDepth)
        if depth == nil then
            logi("scenery_positions_" .. area.name .. ": SKIPPED, no depth with a safe measured cost")
            advance()
            return
        end
        runOnce(
            string.format("scenery_positions_%s_d%d", area.name, depth),
            sceneryCode(area.x, area.z, cellRadius(depth), true, 0),
            true
        )
    end
end

--: Does a handler returning false stop the search? Run where a full search is known safe.
local function sceneryStopTest()
    local depth = safeDepth(AREAS[1].name, 5)
    if depth == nil then
        logi("scenery_stop_on_false: SKIPPED, no safe dense depth")
        advance()
        return
    end
    runOnce(
        string.format("scenery_stop_on_false_dense_d%d", depth),
        sceneryCode(AREAS[1].x, AREAS[1].z, cellRadius(depth), false, 1),
        false
    )
end

local function gatherCode()
    local x0, z0 = nextPatch()
    local n = GATHER_MAX_POINTS
    if gatherPerItemMs ~= nil then
        n = math.floor(GATHER_BUDGET_MS / gatherPerItemMs)
    end
    n = math.max(GATHER_MIN_POINTS, math.min(GATHER_MAX_POINTS, n))
    return surfaceCode(n, x0, z0, true), n
end

local function stutterPhase(phase)
    return function()
        say(phase.text)
        logi(string.format("phase %s start: %d s at %d calls/s", phase.label, phase.seconds, phase.rate))
        if phase.rate == 0 then
            startJob({
                label = phase.label,
                count = 1,
                interval = phase.seconds,
                codeFor = function()
                    return nil
                end,
                onDone = function()
                    logi("phase " .. phase.label .. " end")
                    advance()
                end,
            })
            return
        end
        local pointsUsed = nil
        startJob({
            label = phase.label,
            count = phase.seconds * phase.rate,
            interval = 1.0 / phase.rate,
            codeFor = function()
                local code, n = gatherCode()
                pointsUsed = n
                return code
            end,
            onDone = function(samples)
                local mean, med, peak = summarise(samples)
                local over4, over12 = 0, 0
                for _, v in ipairs(samples) do
                    if v >= 4.0 then over4 = over4 + 1 end
                    if v >= STUTTER_WARN_MS then over12 = over12 + 1 end
                end
                logi(string.format(
                    "phase %s end: calls=%d points_per_call=%s mean_ms=%.3f med_ms=%.2f PEAK_ms=%.2f calls_over_4ms=%d calls_over_12ms=%d",
                    phase.label, #samples, tostring(pointsUsed), mean, med, peak, over4, over12
                ))
                writeRaw(phase.label .. "_samples_ms", 0, table.concat(samples, ","))
                advance()
            end,
        })
    end
end

local function buildJobs()
    jobs = {
        function()
            runOnce("warmup", [[return "x"]], false)
        end,
        function()
            runOnce("locate_ownship", LOCATE_CODE, false, function(result)
                local x, z = tostring(result):match("^OK|([%-%d%.]+)|([%-%d%.]+)$")
                if x ~= nil then
                    ownX, ownZ = tonumber(x), tonumber(z)
                    ownSource = "ownship"
                end
                logi(string.format("centre for fresh patches: %.0f,%.0f (%s)", ownX, ownZ, ownSource))
            end)
        end,
        function()
            runOnce("airbases", AIRBASES_CODE, true)
        end,
        function()
            ladder("surface_only", SURFACE_SIZES, 1, REPEATS, function(n)
                local x0, z0 = nextPatch()
                return surfaceCode(n, x0, z0, false)
            end, nil, nil, function()
                advance()
            end)
        end,
        function()
            ladder("height_and_surface", SURFACE_SIZES, 1, REPEATS, function(n)
                local x0, z0 = nextPatch()
                return surfaceCode(n, x0, z0, true)
            end, nil, nil, function(peakPer)
                gatherPerItemMs = peakPer
                logi(string.format("gather sizing: peak_per_point_us=%.1f", (peakPer or -1) * 1000.0))
                advance()
            end)
        end,
        sceneryLadder(AREAS[1]),
        sceneryLadder(AREAS[2]),
        sceneryLadder(AREAS[3]),
        function()
            sceneryLadder({ name = "ownship", x = ownX, z = ownZ })()
        end,
        function()
            ladder("roads_village", ROAD_SIZES, 1, 1, function(n)
                return roadsCode(VILLAGE.x, VILLAGE.z, n, "roads")
            end, nil, nil, function()
                advance()
            end)
        end,
        function()
            runOnce("roads_village_positions", roadsCode(VILLAGE.x, VILLAGE.z, ROAD_SIZES[#ROAD_SIZES], "roads"), true)
        end,
        function()
            runOnce("railroads_village", roadsCode(VILLAGE.x, VILLAGE.z, ROAD_SIZES[1], "railroads"), true)
        end,
    }
    for _, phase in ipairs(STUTTER_PHASES) do
        jobs[#jobs + 1] = stutterPhase(phase)
    end
    --: Bulk results last: the calls most likely to run slow must not cost the stutter phases.
    jobs[#jobs + 1] = sceneryStopTest
    jobs[#jobs + 1] = sceneryPositions(AREAS[2], 4)
    jobs[#jobs + 1] = sceneryPositions(AREAS[1], 5)
    jobs[#jobs + 1] = function()
        sceneryPositions({ name = "ownship", x = ownX, z = ownZ }, 4)()
    end
    jobIndex = 0
end

local function abort(reason)
    aborted = true
    logi("ABORT: " .. reason)
    say("Petrobrain probe stopped: " .. reason)
    logi("=== WM-B21 gather probe end (aborted) ===")
end

--: One tick: finish the current job if all its calls ran, else make at most one bridge call.
local function tick()
    if job.index >= job.count then
        local done = job.onDone
        done(job.samples, job.results)
        return
    end
    job.index = job.index + 1
    local code = job.codeFor(job.index)
    if code == nil then
        return
    end
    local t0 = os.clock()
    local ok, result = dostring(code)
    local ms = (os.clock() - t0) * 1000.0
    if not ok then
        logi(string.format("%s: FAILED on call %d: %s", job.label, job.index, tostring(result)))
        job.index = job.count
        job.samples[#job.samples + 1] = ms
        job.results[#job.results + 1] = "FAILED"
        return
    end
    job.samples[#job.samples + 1] = ms
    job.results[#job.results + 1] = result
    if ms > ABORT_MS then
        slowCalls = slowCalls + 1
        job.tooSlow = true
        logi(string.format("SLOW: %s call %d took %.1f ms; measurement ended (%d/%d)", job.label, job.index, ms, slowCalls, MAX_SLOW_CALLS))
        job.index = job.count
        if slowCalls >= MAX_SLOW_CALLS then
            abort(string.format("%s took %.1f ms", job.label, ms))
        end
    end
end

function probe.onSimulationStart()
    simulationRunning = true
    startAt = nil
    aborted = false
    finished = false
    job = nil
    patchCounter = 0
    slowCalls = 0
    gatherPerItemMs = nil
    sceneryPeak = {}
    logi("loaded, starts " .. START_DELAY_S .. " s after simulation start")
end

function probe.onSimulationFrame()
    if not simulationRunning or aborted or finished then
        return
    end
    local now = DCS.getRealTime()
    if startAt == nil then
        startAt = now + START_DELAY_S
        return
    end
    if now < startAt or now < nextCallAt then
        return
    end
    if job == nil then
        logi("=== WM-B21 gather probe start ===")
        say("Petrobrain probe: measuring, about 4 min. Fly normally.")
        buildJobs()
        advance()
        nextCallAt = now + TICK_S
        return
    end
    local ok, err = pcall(tick)
    nextCallAt = now + (job and job.interval or TICK_S)
    if not ok then
        abort("raised: " .. tostring(err))
    end
end

function probe.onSimulationStop()
    simulationRunning = false
    job = nil
end

DCS.setUserCallbacks(probe)

logi("hook loaded")
