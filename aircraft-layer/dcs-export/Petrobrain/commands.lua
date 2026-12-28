--[[
Petrobrain / commands -- the inbound UDP command listener only. The one
module that must load LAST, after every handler-owning module
(`petrovich`, `effectors`, `sight`, `ai_pilot_wheel`, `flight_desired`,
`flight_control`, `debug_api`) -- its dispatch table below is built once,
directly from those modules' own returned tables, read as bare globals
set by the loader's `load_module` (see `core.lua`'s header comment for
the mechanism). No self-registering registry: simpler, and the one load-
order constraint this creates is explicit and visible in this one file,
not implicit in registration timing.

Each table entry below is guarded on its owning module being non-`nil`,
the same posture the loader's own `call_if` uses. Indexing a nil module
inside the table constructor would raise a Lua error at this file's own
top level, which `load_module`'s `pcall` would catch as *this* module
failing to load -- one handler-owning module failing to load would take
every op down with it, including the ops owned by modules that loaded
fine.
--]]

local M = {}

-- `require` caches by module name (`package.loaded`), so this returns the
-- same already-loaded `socket.core` table `core.lua` required first --
-- no second library load, no duplicate state. A module-local `require`
-- rather than reading it off `core` keeps this module's one DCS-API
-- dependency explicit in its own file.
local socket = require("socket.core")

-- The inbound command channel -- a *separate* loopback UDP port from both
-- the collector-facing TCP port (`core.lua`'s `PORT`, Export.lua ->
-- collector) and the Hook scripts' own listener ports (collector -> Hook,
-- different processes entirely): the collector's
-- `aircraft_client.CommandSender` fires
-- {"op":"petrovich_search","mode":"forward"|"boresight"} (and friends)
-- datagrams here.
local COMMAND_HOST = "127.0.0.1"
local COMMAND_PORT = 7793

-- bound to COMMAND_HOST:COMMAND_PORT, polled non-blockingly every frame
-- (see M.poll_command_socket below).
local command_socket = nil

local function try_open_command_socket()
    local sock = socket.udp()
    if sock == nil then
        debug_log("failed to create command UDP socket")
        return nil
    end
    local ok, err = sock:setsockname(COMMAND_HOST, COMMAND_PORT)
    if not ok then
        debug_log("failed to bind command UDP socket: " .. tostring(err))
        sock:close()
        return nil
    end
    sock:settimeout(0) -- non-blocking receive, polled every frame
    debug_log("command listener bound on " .. COMMAND_HOST .. ":" .. tostring(COMMAND_PORT))
    return sock
end

-- Built once, as a plain Lua table, from the already-loaded modules --
-- every dependency explicit and visible here. Each handler has the uniform
-- `(data, t)` shape, so this table needs no per-op adapter closures. The
-- owning modules are read as bare globals -- each module's own identity
-- table, set by the loader's `load_module` when it loaded (see `core.lua`'s
-- header comment) -- `commands.lua` loads LAST specifically so all of them
-- already exist here. Each owning module is guarded non-`nil` before its
-- own entries are added -- a module that failed to load simply contributes
-- no ops to this table, which `poll_command_socket` below treats the same
-- as an unknown op (logged, ignored, never fatal), rather than raising a
-- Lua error here that would take every other op down too.
local handlers = {}
if petrovich ~= nil then
    handlers.petrovich_search = petrovich.handle_petrovich_search_command
end
if effectors ~= nil then
    handlers.cover_me = effectors.handle_cover_me_command
    handlers.cockpit_switch = effectors.handle_cockpit_switch_command
    handlers.watch_args = effectors.handle_watch_args_command
    handlers.read_args = effectors.handle_read_args_command
end
if sight ~= nil then
    handlers.sight_target = sight.handle_sight_target_command
end
if ai_pilot_wheel ~= nil then
    handlers.ai_pilot_goal = ai_pilot_wheel.handle_ai_pilot_goal_command
end
if flight_control ~= nil then
    -- The lease (`flight_lease`), owned by `flight_control`.
    handlers.flight_lease = flight_control.handle_flight_lease_command
end
if debug_api ~= nil and debug_api.ENABLED then
    -- Testing aid (`debug_api.lua`): only with its flag file.
    handlers.debug_pulse = debug_api.handle_pulse_command
    handlers.debug_profile = debug_api.handle_profile_command
    handlers.debug_hold = debug_api.handle_hold_command
    handlers.debug_release = debug_api.handle_release_command
end
if flight_desired ~= nil then
    -- The one numbered flight channel. `flight_desired.lua` owns the
    -- epoch/seq/ack bookkeeping and calls into
    -- `flight_control.request_take`/`request_release` itself for the two
    -- handover kinds.
    handlers.flight = flight_desired.handle_flight_command
end

-- Ops that drive equipment only some aircraft carry (BL-18): dropped
-- unless `aircraft.has` one of the listed flags. Body-layer refuses these
-- first ("Unable."); this is the Lua-side floor, so a stray command can
-- never press a Mi-24P control on another aircraft.
local OP_EQUIPMENT = {
    petrovich_search = { "9k113" },
    sight_target = { "9k113" },
    ai_pilot_goal = { "ai_pilot_wheel" },
    flight_lease = { "flight_mode1" },
    flight = { "flight_mode1", "ai_pilot_wheel" },
}

local function op_equipped(op)
    local flags = OP_EQUIPMENT[op]
    if flags == nil then
        return true
    end
    if aircraft == nil then
        return false
    end
    for _, flag in ipairs(flags) do
        if aircraft.has(flag) then
            return true
        end
    end
    return false
end

-- Body-layer's own process-start reset, `{"op":"reset","epoch":N}`. The
-- one op this file dispatches to more than one owning module directly
-- (every other op above belongs to exactly one): a fresh body-layer
-- process needs *every* seq-carrying channel's Lua-side state cleared
-- before it is safe to send anything on any of them, not just one.
-- `sight_target`/`cockpit_switch`/`watch_args`/`read_args`/
-- `petrovich_search` carry no seq and nothing that can go permanently
-- stale (sight/cockpit-switch are "latest wins" with no staleness check at
-- all; watch_args/read_args install/answer whole, no high-water mark;
-- petrovich_search is a one-shot press) -- left alone, same posture the
-- guard below gives a module that failed to load. No seq field of its own
-- (unlike every other op here): idempotent and freely re-sendable, which
-- is exactly what body-layer's own "resend while unconfirmed" loop needs
-- -- a seq check here would only reject the very resends this op exists
-- to tolerate.
local function handle_reset_command(data, t)
    local epoch = extract_json_number_field(data, "epoch")
    if epoch == nil then
        debug_log("ignoring malformed reset command (missing epoch)")
        return
    end
    if flight_control ~= nil then
        flight_control.reset(epoch)
    end
    if ai_pilot_wheel ~= nil then
        ai_pilot_wheel.reset(epoch)
    end
    -- The desired state and its numbered channel reset too (`fd_epoch`/
    -- `fd_last_seq`), and must not echo a stale `fd_reset_epoch` after a
    -- body-layer restart.
    if flight_desired ~= nil then
        flight_desired.reset(epoch)
    end
end
handlers.reset = handle_reset_command

-- Drains every command datagram currently waiting on command_socket
-- (non-blocking -- receivefrom returns nil once none remain) and acts on
-- each. Called every frame by the loader, *before* its own 5 Hz export
-- throttle check, so a command is never delayed behind the telemetry
-- export cadence.
local function poll_command_socket(t)
    if command_socket == nil then
        return
    end
    -- `read_args`'s own per-frame cap -- a plain local, reset every call
    -- since this function runs once per frame; no module-level state
    -- needed (see `effectors.admit_read`'s own comment).
    local reads_this_frame = 0
    while true do
        local data, _err = command_socket:receivefrom()
        if data == nil then
            return
        end
        local op = extract_json_string_field(data, "op")
        local handler = handlers[op]
        if handler == nil then
            debug_log("ignoring command with unknown op: " .. tostring(op))
        elseif not op_equipped(op) then
            debug_log("ignoring " .. tostring(op) .. ": this aircraft lacks its equipment")
        elseif op == "read_args" then
            -- `handler` above is already `nil` whenever `effectors`
            -- failed to load (its entries never entered `handlers`), so
            -- this branch is only reached with `effectors` non-`nil` --
            -- guarded explicitly anyway, the same posture as every
            -- other cross-module call in this file, so this line never
            -- depends on that invariant holding elsewhere.
            if effectors ~= nil and effectors.admit_read(reads_this_frame) then
                reads_this_frame = reads_this_frame + 1
                handler(data, t)
            else
                debug_log("dropping read_args command: per-frame cap reached")
            end
        else
            handler(data, t)
        end
    end
end

local function on_start()
    command_socket = try_open_command_socket()
end

local function on_stop()
    if command_socket then
        command_socket:close()
        command_socket = nil
    end
end

M.poll_command_socket = poll_command_socket
M.on_start = on_start
M.on_stop = on_stop

return M
