--[[
BL-B154 Stage 1, bench only (DCS World video game add-on; toy plant, sanity
only). The collective's swing at the rotor line after (o4) P3, for
`plans/flight-law-one-law/bench-stage1-remedies.md`.

    luajit plans/flight-law-one-law/bench/collective_cycle.lua "k_rate=2.5 stick_rate_max=1.5"

Prints, over the last 10 s of a 40 s run on both settings of the unstable
nose: the collective's range, its period (mean time between upward crossings
of its mean), the stick's and the nose rate's range, the rotor RPM's range,
and which line bounded the raise most often.
--]]

local ROOT = "aircraft-layer/"
P = dofile(ROOT .. "dcs-export/Petrobrain/flight_profile.lua").PROFILES["Mi-24P"]
CFG = P.one_law
L = dofile(os.getenv("ONE_LAW_LUA") or (ROOT .. "dcs-export/Petrobrain/flight_law_one.lua"))
S = dofile(ROOT .. "dcs-export/Petrobrain/flight_signals.lua")
T = dofile(ROOT .. "tests/one_law_toy.lua")

local over = {}
for k, v in string.gmatch(arg[1] or "", "([%w_]+)=([%-%d%.]+)") do over[k] = tonumber(v) end
local c = {}
for k, v in pairs(CFG) do c[k] = v end
for k, v in pairs(over) do c[k] = v end
local prof = {}
for k, v in pairs(P) do prof[k] = v end
prof.one_law = c

local DUR, TAIL = 40.0, 10.0
for name, g in pairs({ measured = { rate = 1.0 / 1.04, at_c = 0.92 }, inferred = { rate = 1.0 / 0.65, at_c = 0.96 } }) do
    local samples, reasons = {}, {}
    local r = T.run_case(L, S, prof, {
        v_kmh = 258, c = 1.0, s = 0.42, s_ref = 0.0, c_ref = 0.3, nose_deg = -19, w_mps = -8.0, n0 = 1.2,
        growth = g, c_hist = function(i) return math.max(0.3, 1.0 - 0.07 * (i - 1)) end,
    }, nil, DUR, function(p, st)
        if p.t > DUR - TAIL then
            samples[#samples + 1] = { t = p.t, c = p.ck.c, s = p.ck.s, q = p.q, rpm = p.rpm, v = p.V * 3.6, h = p.h }
            reasons[st.lim_reason] = (reasons[st.lim_reason] or 0) + 1
        end
    end)
    if r.handback ~= nil or #samples == 0 then
        print(name, "hand-back", tostring(r.handback), r.handback_t)
    else
        local function range(key)
            local lo, hi, sum = math.huge, -math.huge, 0.0
            for _, s in ipairs(samples) do
                lo, hi, sum = math.min(lo, s[key]), math.max(hi, s[key]), sum + s[key]
            end
            return lo, hi, sum / #samples
        end
        local c_lo, c_hi, c_mean = range("c")
        local ups, first, last = 0, nil, nil
        for i = 2, #samples do
            if samples[i - 1].c < c_mean and samples[i].c >= c_mean then
                ups = ups + 1
                first = first or samples[i].t
                last = samples[i].t
            end
        end
        local period = ups > 1 and (last - first) / (ups - 1) or 0.0
        local s_lo, s_hi = range("s")
        local q_lo, q_hi = range("q")
        local rpm_lo, rpm_hi = range("rpm")
        local v_lo, v_hi = range("v")
        local top, top_n = "-", 0
        for k, n in pairs(reasons) do
            if n > top_n then top, top_n = k, n end
        end
        print(string.format(
            "%s\tcollective %.2f to %.2f\tperiod %.2f s\tstick %.2f to %.2f\tnose rate %.1f to %.1f deg/s"
                .. "\trotor %.1f to %.1f %%\tspeed %.0f to %.0f km/h\tbound by %s (%d %%)",
            name, c_lo, c_hi, period, s_lo, s_hi, q_lo, q_hi, rpm_lo, rpm_hi, v_lo, v_hi, top,
            math.floor(100 * top_n / #samples + 0.5)))
    end
end
