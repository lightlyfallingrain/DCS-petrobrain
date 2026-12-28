"""Play a DCS probe script against stubs and print the messages the player would see.

DCS World video game add-on; no real hardware. Needs `lupa` (aircraft-layer venv).
Bridged code is parsed as Lua 5.1, not run. Exit 1 on a Lua error or when the probe never
shows "finished". Passing says nothing about how DCS itself behaves.
"""

import argparse
import re
import sys
from pathlib import Path

from lupa import lua51

STUBS = r"""
local record, bridgeReply, args, pressEvery = ...
local now = 0
function advance(t) now = t end

lfs = { writedir = function() return "SAVED_GAMES\\" end }
io = { open = function()
    return { write = function(_, text) record("log", now, text) end, flush = function() end, close = function() end }
end }
log = setmetatable({ INFO = 1, WARNING = 2, ERROR = 3, ALERT = 4 },
    { __index = { write = function(_, _, text) record("dcs.log", now, text) end } })
os.execute, os.remove, os.rename = nil, nil, nil

local udp = {
    sendto = function(_, data) record("screen", now, data) return #data end,
    setsockname = function() return 1 end, setpeername = function() return 1 end,
    settimeout = function() end, receive = function() end, receivefrom = function() end, close = function() end,
}
local sock = { udp = function() return udp end }
callbacks = {}
DCS = {
    setUserCallbacks = function(t) callbacks = t end,
    getModelTime = function() return now end, getRealTime = function() return now end,
    getPlayerUnit = function() return "1" end, getPause = function() return false end,
}
local modules = { DCS = DCS, socket = sock, ["socket.core"] = sock }
require = function(name) return modules[name] or error("no stub for module " .. name) end

net = { dostring_in = function(state, code)
    local chunk, err = loadstring(code, "bridged code")
    if chunk == nil then
        record("error", now, err .. "\n" .. code)
        return err, false
    end
    -- Run only the outText call, so the message text is decoded by Lua itself.
    local call = code:match("^%s*(trigger%.action%.outText%b())")
    if call then
        local env = { trigger = { action = { outText = function(text, s) record("screen", now, s .. "|" .. text) end } } }
        setfenv(loadstring(call), env)()
        return "OK|", true
    end
    return bridgeReply, true
end }

local device = setmetatable({
    get_argument_value = function(_, arg)
        if arg == 738 then return now % pressEvery > pressEvery - 0.5 and 0.5 or 0 end
        return args[arg] or 0
    end,
    performClickableAction = function(_, cmd, value) record("click", now, cmd .. " " .. value) end,
}, { __index = function() return function() end end })
GetDevice = function() return device end
list_indication = function() return "" end
LoGetModelTime = function() return now end
LoSetCommand = function(cmd, value) record("click", now, "LoSetCommand " .. cmd .. " " .. tostring(value)) end
-- Lo* telemetry without a stub answers nil, as DCS does when data is missing.
local missing = function(_, name) if type(name) == "string" and name:match("^Lo[A-Z]") then return function() end end end
setmetatable(_G, { __index = missing })
Export = setmetatable({ LoGetModelTime = LoGetModelTime, LoSetCommand = LoSetCommand, GetDevice = GetDevice },
    { __index = missing })
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("probe", type=Path)
    parser.add_argument("--seconds", type=float, default=900, help="simulated length (default 900)")
    parser.add_argument("--reply", default="OK|", help='bridge answer to all but outText, e.g. "OK|true"')
    parser.add_argument("--arg", action="append", default=[], metavar="N=V", help="cockpit argument value")
    parser.add_argument("--press-every", type=float, default=15, help="seconds between trigger half presses")
    parser.add_argument("--log", action="store_true", help="also print the probe's log lines")
    options = parser.parse_args()

    errors: list[str] = []
    messages: list[str] = []

    def record(kind, at, text):
        text = str(text).rstrip()
        if kind == "screen":
            seconds, _, body = text.partition("|")
            messages.append(body)
            print(f"{at:7.1f} s  SCREEN ({seconds} s)  {body}")
        elif kind == "error":
            errors.append(text)
        elif kind == "click":
            print(f"{at:7.1f} s  CLICK   {text}")
        else:
            if re.match(r"(.*: )?ERROR ", text):
                errors.append(text)
            if options.log and kind == "log":
                print(f"{at:7.1f} s  LOG     {text}")

    lua = lua51.LuaRuntime(register_eval=False, register_builtins=False)
    args = lua.table_from({int(n): float(v) for n, v in (item.split("=") for item in options.arg)})
    try:
        lua.execute(STUBS, record, options.reply, args, options.press_every)
        lua.execute(options.probe.read_text(encoding="utf-8"))
        names = lua.globals()
        hook = names.callbacks
        start = hook.onSimulationStart or names.LuaExportStart
        stop = hook.onSimulationStop or names.LuaExportStop
        frames = [hook.onSimulationFrame, names.LuaExportBeforeNextFrame, names.LuaExportAfterNextFrame]
        frames = [frame for frame in frames if frame]
        if not frames:
            errors.append("no frame callback registered")
        if start:
            start()
        for step in range(int(options.seconds * 10)):
            names.advance(step / 10)
            for frame in frames:
                frame()
            if messages and "finished" in messages[-1]:
                break
        if stop:
            stop()
    except lua51.LuaError as error:
        errors.append(str(error))

    if not any("finished" in message for message in messages):
        errors.append(f'no "finished" message within {options.seconds:g} s')
    for error in dict.fromkeys(errors):
        print(f"FAIL: {error}", file=sys.stderr)
    print("dry run: " + ("FAIL" if errors else "OK (stubs only, not DCS)"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
