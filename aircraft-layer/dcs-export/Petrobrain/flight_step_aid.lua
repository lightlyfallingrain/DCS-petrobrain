--[[
Petrobrain / flight_step_aid -- BL-B154 Stage 0 (`plans/flight-law-one-law/
plan.md`, section 7, card item (b) and (c)): a testing aid, not normal-
flight behaviour. Video game add-on context: the simulated Mi-24P in DCS
World; nothing here controls real hardware.

Written steps on all four controls, so the measurement flight can read
each control's first effect and the delay from the written command to the
cockpit and to the acceleration. The pattern is the collective-step
calibration's (`flight_control.lua`, `law_collective_step_cal`, U40(b)):

- **Armed by a one-shot flag file**, `Scripts\aircraft_layer_written_step.
  flag`, read at load and spent by renaming it to `.flag.used`; if the
  rename fails it is not armed. No file, no steps.
- **Every take in an armed session runs the sequence once**, after the
  law has held its altitude and speed goals for `SETTLE_S` at or above
  `MIN_START_AGL_M`.
- **The sequence**: +`STEP` then -`STEP` on pitch, roll, pedals and the
  collective, in that order, each held `STEP_S` and followed by `REST_S`
  of the law flying alone with the goals held.
- **Ends for good**, once stepping, on a protective binding, below
  `ABORT_AGL_M`, a sink past `ABORT_SINK_MPS`, or a step that would take
  the written command within `STOP_MARGIN` of a travel stop; while
  settling those only restart the settle clock.

The step is added to the written command after the law's output stage, in
the command domain, so whichever law flies keeps flying underneath and
does not know about it; the trace carries the step beside the written
command and the cockpit position. Literals, not profile values: nothing
in normal flight reads them.
--]]

local M = {}

local STEP = 0.05
local STEP_S = 1.0
local REST_S = 4.0
local SETTLE_S = 10.0
local MIN_START_AGL_M = 300.0
local ABORT_AGL_M = 200.0
local ABORT_SINK_MPS = 10.0
local STOP_MARGIN = 0.1
local SEQUENCE = {
    { "pitch", 1.0 }, { "pitch", -1.0 },
    { "roll", 1.0 }, { "roll", -1.0 },
    { "pedals", 1.0 }, { "pedals", -1.0 },
    { "collective", 1.0 }, { "collective", -1.0 },
}

local function finite(v)
    return type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge
end

-- True only when the flag file exists and renaming it to `.used`
-- succeeded, so it cannot be left on by accident for the next session.
local function read_flag(path)
    local f = io.open(path, "r")
    if f == nil then
        return false
    end
    f:close()
    return os.rename(path, path .. ".used") == true
end

-- Load-time read in a bare `pcall`: a harness without `lfs` (every test)
-- is simply not armed.
local armed_ok, armed_check = pcall(function()
    return read_flag(lfs.writedir() .. "Scripts\\aircraft_layer_written_step.flag")
end)
M.ARMED = armed_ok and armed_check == true

function M.new_state()
    return { phase = "settle", t = 0.0, i = 1, off = nil }
end

local function copy(s)
    return { phase = s.phase, t = s.t, i = s.i, off = nil }
end

-- One frame. `cond`: `in_band` (the law holds its altitude and speed
-- goals), `agl_m`, `sink_mps` (positive down), `protective` (a
-- protective binding is active). `command` is the written command per
-- axis, command domain, before the step. Returns the next state and the
-- offsets to add this frame (`{ [axis] = value }`), or nil.
function M.advance(state, dt, cond, command)
    local s = copy(state)
    if s.phase == "done" then
        return s, nil
    end
    if not finite(dt) or dt < 0.0 then
        dt = 0.0
    end
    cond = cond or {}
    local abort = cond.protective == true
        or not finite(cond.agl_m) or cond.agl_m < ABORT_AGL_M
        or not finite(cond.sink_mps) or cond.sink_mps > ABORT_SINK_MPS
    local ready = not abort and cond.in_band == true and cond.agl_m >= MIN_START_AGL_M

    if s.phase == "settle" then
        if ready then
            s.t = s.t + dt
        else
            s.t = 0.0
        end
        if s.t >= SETTLE_S then
            s.phase = "step"
            s.t = 0.0
        end
        return s, nil
    end
    if abort then
        s.phase = "done"
        return s, nil
    end
    if s.phase == "rest" then
        if ready then
            s.t = s.t + dt
        else
            s.t = 0.0
        end
        if s.t >= REST_S then
            s.i = s.i + 1
            s.t = 0.0
            if SEQUENCE[s.i] == nil then
                s.phase = "done"
            else
                s.phase = "step"
            end
        end
        return s, nil
    end
    -- "step"
    local axis, sign = SEQUENCE[s.i][1], SEQUENCE[s.i][2]
    local base = command and command[axis]
    if not finite(base) or math.abs(base + sign * STEP) > 1.0 - STOP_MARGIN then
        s.phase = "done"
        return s, nil
    end
    s.t = s.t + dt
    if s.t >= STEP_S then
        s.phase = "rest"
        s.t = 0.0
        return s, nil
    end
    s.off = sign * STEP
    return s, { [axis] = s.off }
end

-- The axis of the step the sequence is on, or nil when it is not stepping.
function M.axis(state)
    if state == nil or state.phase ~= "step" or SEQUENCE[state.i] == nil then
        return nil
    end
    return SEQUENCE[state.i][1]
end

-- Per-take state of the running session; nil when not armed.
local current = nil

function M.on_take()
    if M.ARMED then
        current = M.new_state()
    else
        current = nil
    end
end

function M.offsets(dt, cond, command)
    if current == nil then
        return nil
    end
    local offsets
    current, offsets = M.advance(current, dt, cond, command)
    return offsets
end

-- Phase, axis and the step applied on the last frame, as trace text.
function M.trace_fields()
    if current == nil then
        return "nil", "nil", "nil"
    end
    return current.phase, tostring(M.axis(current)), tostring(current.off)
end

M.read_flag = read_flag
M.SEQUENCE = SEQUENCE
M.STEP = STEP
M.STEP_S = STEP_S
M.REST_S = REST_S
M.SETTLE_S = SETTLE_S

return M
