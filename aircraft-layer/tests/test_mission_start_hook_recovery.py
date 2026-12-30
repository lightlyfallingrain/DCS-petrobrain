"""Run the mission hook and its embedded chunks against a small DCS fixture."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

_HOOK = (
    Path(__file__).resolve().parents[1] / "dcs-export/petrobrain-mission-start-hook.lua"
)


@pytest.mark.parametrize("unavailable_player", ["nil", "three"])
def test_hook_recovers_original_mission_and_live_roster(
    unavailable_player: str,
) -> None:
    lua = shutil.which("lua5.1") or shutil.which("luajit")
    if lua is None:
        pytest.skip("Lua 5.1 interpreter unavailable")

    harness = r"""
local callbacks
local clock = 0
local datagrams = {}
local requests = 0
local function unit(name, id)
    return {
        getName = function() return name end,
        getID = function(self) return self.id end,
        id = id,
        getTypeName = function() return "Mi-24P" end,
        getPlayerName = function(self) return self.player end,
        isExist = function() return true end,
        getLife = function(self) return self.life or 1 end,
        getGroup = function(self) return self.group end,
    }
end
local one, two, three, four = unit("One", 101), unit("Two", 309), unit("Three", 555), unit("Four", 912)
local units = { Two = two, Three = three, Four = four }
local group = {
    getID = function() return 7 end,
    getUnits = function() return { one, two, three, four } end,
    getCategory = function() return 1 end,
}
one.group = group
local player
Group = { Category = { HELICOPTER = 1, AIRPLANE = 2 } }
Unit = { getByName = function(name) return units[name] end }
world = { getPlayer = function() return player end }
env = { mission = { theatre = "Syria", weather = { qnh = 760 } } }
net = { dostring_in = function(_, code) return assert(loadstring(code))(), true end }
log = { write = function() end }
lfs = { tempdir = function() return [[C:\Temp\]] end }
package.preload.DCS = function()
    return {
        getMissionFilename = function() return [[F:\Missions\test.miz]] end,
        setUserCallbacks = function(value) callbacks = value end,
        getRealTime = function() return clock end,
        getModelTime = function() return clock end,
    }
end
package.preload.socket = function()
    return { udp = function() return {
        setsockname = function() return true end,
        settimeout = function() end,
        close = function() end,
        sendto = function(_, packet, address, port)
            assert(address == "127.0.0.1" and port == 7799)
            datagrams[#datagrams + 1] = packet
            return true
        end,
        receivefrom = function()
            if requests == 0 then return nil end
            requests = requests - 1
            return { op = "mission_state" }
        end,
    } end }
end
local realLoadfile = loadfile
loadfile = function(path)
    if path == [[Scripts\JSON.lua]] then
        return function() return {
            encode = function(_, value) return value end,
            decode = function(_, value) return value end,
        } end
    end
    return realLoadfile(path)
end
assert(loadfile(arg[1]))()
callbacks.onSimulationStart()
assert(#datagrams == 1 and datagrams[1].sequence == 1 and not datagrams[1].replay)
requests = 2
assert(#datagrams == 1)  -- No frames while the request is queued.
callbacks.onSimulationFrame()
assert(#datagrams == 2 and datagrams[2].replay and datagrams[2].qnh == 760)
assert(datagrams[2].mission_path == [[F:\Missions\test.miz]])
requests = 1
callbacks.onSimulationFrame()
assert(#datagrams == 2)  -- Throttled.

clock = 1
player = one
callbacks.onSimulationFrame()
assert(#datagrams == 3 and datagrams[3].kind == "roster" and not datagrams[3].replay)
assert(datagrams[3].payload == "One\t101\nTwo\tMi-24P\t0\t2\t309\nThree\tMi-24P\t0\t3\t555\nFour\tMi-24P\t0\t4\t912")
local flight = PetrobrainFlight
local steering = { sentinel = true }
flight.steer = steering
two.life = 0
three.player = "Joined"
four.id = 986
requests = 1
clock = 2
callbacks.onSimulationFrame()
assert(#datagrams == 5 and datagrams[4].sequence == 1 and datagrams[4].replay)
assert(datagrams[5].replay and datagrams[5].sequence == 1)
assert(datagrams[5].category == "helicopter")
assert(datagrams[5].payload == "One\t101\nFour\tMi-24P\t0\t4\t986")
assert(PetrobrainFlight == flight and PetrobrainFlight.steer == steering)

units.Four = nil
player = UNAVAILABLE_PLAYER
requests = 1
clock = 3
callbacks.onSimulationFrame()
assert(#datagrams == 7 and datagrams[7].payload == "One")
callbacks.onSimulationStop()
assert(#datagrams == 8 and datagrams[8].kind == "stop")
requests = 1
clock = 4
callbacks.onSimulationFrame()
assert(#datagrams == 8)
requests = 0
player = one
callbacks.onSimulationStart()
callbacks.onSimulationFrame()
assert(#datagrams == 10 and datagrams[9].sequence == 2 and datagrams[10].sequence == 2)
"""
    subprocess.run(
        [lua, "-", str(_HOOK)],
        input=harness.replace("UNAVAILABLE_PLAYER", unavailable_player),
        text=True,
        check=True,
        timeout=5,
    )
