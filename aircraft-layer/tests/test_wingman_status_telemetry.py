"""Run the WB-13 mission-scripting chunk and decode its companion as UDP."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from collector.cache import UnitVelocityCache
from collector.unit_velocity_receiver import UnitVelocityReceiver

_HOOK = (
    Path(__file__).resolve().parents[1]
    / "dcs-export/petrobrain-mission-telemetry-hook.lua"
)

_STUBS = """
local units, byName = {}, {}
local function make(name, fuel, ammo, human)
    local unit = {
        isExist = function() return true end,
        getName = function() return name end,
        getPlayerName = function() return human end,
        getVelocity = function() return {x = 0, y = 0, z = 0} end,
        getLife = function() return 75 end,
        getLife0 = function() return 100 end,
        getFuel = function() if fuel == nil then error("missing") end return fuel end,
        getDesc = function() return {fuelMassMax = 1000} end,
        getAmmo = function() return ammo end,
    }
    units[#units + 1] = unit
    byName[name] = unit
end
Weapon = {Category = {ROCKET = 2, BOMB = 3}}
make("Two:|", 1.25, {
    {count = 2, desc = {displayName = "Type: A, B | C"}},
    {count = 3, desc = {displayName = "Type: A, B | C"}},
    {count = 1, desc = {typeName = "Fallback", category = 2}},
    {count = 5, desc = {displayName = "Rocket B", category = 2}},
    {count = 1, desc = {displayName = "Bomb C", category = 3}},
})
make("Three", 0, {})
local function pose(pitch, bank)
    return function()
        local horizontal = math.cos(pitch)
        return {
            x = {x = horizontal, y = math.sin(pitch), z = 0},
            y = {y = horizontal * math.cos(bank)},
            z = {y = -horizontal * math.sin(bank)},
        }
    end
end
byName["Two:|"].getPosition = pose(-0.2, 0.4)
byName["Three"].getPosition = pose(0.3, -0.5)
byName["Two:|"].getID = function() return 2 ^ 53 - 1 end
byName["Three"].getID = function() return 33 end
make("Four", nil, {{count = 1, desc = {typeName = "Shell"}}})
make("Five", 0.5, nil)
make("Human", 0.2, {}, "Pilot")
make("Other", 0.2, {})
_G.PetrobrainFlight = {
    sequence = 7,
    units = {[2] = "Two:|", [3] = "Three", [4] = "Four", [5] = "Five", [6] = "Human"},
}
Unit = {getByName = function(name) return byName[name] end}
coalition = {
    side = {NEUTRAL = 0, RED = 1, BLUE = 2},
    getGroups = function(side)
        if side == 2 then return {{getUnits = function() return units end}} end
    end,
    getStaticObjects = function() return {} end,
}
timer = {getTime = function() return 10 end}
"""


def test_lua_telemetry_companion_preserves_status_and_velocity() -> None:
    lua = next(
        (path for tool in ("lua5.1", "luajit") if (path := shutil.which(tool))),
        None,
    )
    if lua is None:
        pytest.skip("Lua interpreter unavailable")
    chunk = re.search(
        r"local VELOCITY_CODE = \[\[\n(.*?)\]\]", _HOOK.read_text(), re.DOTALL
    )
    assert chunk is not None
    output = subprocess.run(
        [lua, "-"],
        input=(
            _STUBS + "local poll = function()\n" + chunk[1] + "\nend\nio.write(poll())"
        ).encode(),
        capture_output=True,
        check=True,
    ).stdout
    size, _, frame = output.partition(b"|")
    end = int(size)
    cache = UnitVelocityCache()
    receiver = UnitVelocityReceiver(cache)
    raw, _, groups = frame[end:].partition(b";")
    groups, _, rest = groups.partition(b";")
    attitude, _, ids = rest.partition(b";")
    envelope = {
        "payload": frame[:end].decode(),
        "bridge_call_ms": 1.0,
        "wingman_status": raw.decode(),
        "wingman_ammo_groups": groups.decode(),
        "wingman_attitude": attitude.decode(),
        "unit_ids": ids.decode(),
    }
    receiver._handle_datagram(json.dumps(envelope).encode())
    snapshot = cache.latest()
    assert snapshot is not None
    assert snapshot.samples["Two:|"].life == 75
    assert snapshot.to_dict()["unit_ids"] == {"Two:|": 2**53 - 1, "Three": 33}
    receiver._handle_datagram(
        json.dumps({**envelope, "unit_ids": "41|1\n42|1\n43|2\n43|3\n44|4"}).encode()
    )
    deduplicated = cache.latest()
    assert deduplicated is not None
    assert deduplicated.to_dict()["unit_ids"] == {"D": 4}

    parsed = snapshot.to_dict()["wingman_attitude"]
    assert parsed["sequence"] == 7
    assert set(parsed["wingmen"]) == {"Two:|", "Three"}
    assert parsed["wingmen"]["Two:|"] == pytest.approx(
        {"pitch_rad": -0.2, "bank_rad": 0.4}
    )
    assert parsed["wingmen"]["Three"] == pytest.approx(
        {"pitch_rad": 0.3, "bank_rad": -0.5}
    )

    for malformed in (
        "7\nff|0|0",
        "7\n54|nan|0",
        "7\n54|0|4",
        "7\n54|0|0\n54|0|0",
        "7\n54|2|0",
    ):
        receiver._handle_datagram(
            json.dumps({**envelope, "wingman_attitude": malformed}).encode()
        )
        degraded = cache.latest()
        assert degraded is not None
        assert degraded.samples == snapshot.samples
        assert degraded.wingman_status == snapshot.wingman_status
        assert "wingman_attitude" not in degraded.to_dict()
    envelope.pop("wingman_attitude")
    assert snapshot.to_dict()["wingman_status"] == {
        "sequence": 7,
        "wingmen": {
            "Two:|": {
                "fuel_kg": 1250,
                "ammo": {
                    "Type: A, B | C": 5,
                    "Fallback": 1,
                    "Rocket B": 5,
                    "Bomb C": 1,
                },
                "ammo_groups": {"Type: A, B | C": 5, "rockets": 6, "bombs": 1},
            },
            "Three": {"fuel_kg": 0, "ammo": {}, "ammo_groups": {}},
            "Four": {
                "fuel_kg": None,
                "ammo": {"Shell": 1},
                "ammo_groups": {"Shell": 1},
            },
            "Five": {"fuel_kg": 500, "ammo": None},
        },
    }

    envelope["wingman_ammo_groups"] = "8\n54776f3a7c|-|"
    receiver._handle_datagram(json.dumps(envelope).encode())
    wrong_mission = cache.latest()
    assert wrong_mission is not None
    status = wrong_mission.to_dict()["wingman_status"]["wingmen"]["Two:|"]
    assert status["ammo"] == {
        "Type: A, B | C": 5,
        "Fallback": 1,
        "Rocket B": 5,
        "Bomb C": 1,
    }
    assert "ammo_groups" not in status

    envelope["wingman_status"] = "7\n54776f3a7c|1250|ff:5"
    receiver._handle_datagram(json.dumps(envelope).encode())
    partial = cache.latest()
    assert partial is not None
    assert partial.samples == snapshot.samples
    assert partial.to_dict()["wingman_status"]["wingmen"] == {
        "Two:|": {"fuel_kg": 1250, "ammo": None}
    }

    for malformed in ("7\nxx|0|", "7\n54776f3a7c|0|" + "x" * 8192):
        envelope["wingman_status"] = malformed
        receiver._handle_datagram(json.dumps(envelope).encode())
        degraded = cache.latest()
        assert degraded is not None
        assert degraded.samples == snapshot.samples
        assert "wingman_status" not in degraded.to_dict()


@pytest.mark.parametrize("large", (False, True))
def test_lua_hook_drops_the_unit_id_map_before_existing_companions(large: bool) -> None:
    lua = shutil.which("lua5.1") or shutil.which("luajit")
    if lua is None:
        pytest.skip("Lua interpreter unavailable")
    script = r"""
local callbacks
package.preload.socket = function()
    return {udp = function()
        return {sendto = function(_, payload) io.write(payload); return true end}
    end}
end
package.preload.DCS = function()
    return {setUserCallbacks = function(value) callbacks = value end,
        getRealTime = function() return 0 end}
end
loadfile = function()
    return function()
        return {encode = function(_, row)
            assert(row.wingman_status == "7" and row.wingman_attitude == "7|A")
            if LARGE and row.unit_ids then return string.rep("x", 65508) end
            return row.unit_ids or "legacy fields only"
        end}
    end
end
log = {write = function() end}
net = {dostring_in = function()
    return "6|1|0.0|" .. "7;7;7|A;41|99", true
end}
dofile(HOOK)
callbacks.onSimulationStart()
callbacks.onSimulationFrame()
"""
    output = subprocess.run(
        [lua, "-"],
        input=f"HOOK = {json.dumps(str(_HOOK))}\nLARGE = {str(large).lower()}\n{script}",
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert output == ("legacy fields only" if large else "41|99")
