"""WB-3 wingman commands in `petrobrain-mission-start-hook.lua`
(`plans/wb-3-flight-control/plan.md`), DCS World video game add-on.

Loads the whole hook in a Lua interpreter against stubbed DCS: the socket
stub delivers decoded commands, `net.dostring_in` runs every bridged chunk in
a stubbed scripting state, and each controller call is printed as one
`CALL` line. Asserts what reaches the wingman's controller."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

_HOOK = (
    Path(__file__).resolve().parent.parent
    / "dcs-export"
    / "petrobrain-mission-start-hook.lua"
)
_EXEC_TOOLS = ("luajit", "lua5.1")

_HARNESS = r"""
local function fmt(v)
    if type(v) == "number" then return string.format("%.2f", v) end
    return tostring(v)
end
LOGS = {}
log = { INFO = 1, write = function(_, _, msg) print("LOG " .. msg) end }
REAL, MODEL = 0, 0
INBOX, SENT = {}, {}
local listenerBound = false
local sock = {
    sendto = function(_, data)
        SENT[#SENT + 1] = data
        if START_REPLY and data.kind == nil and listenerBound then
            INBOX[#INBOX + 1] = { op = "message", text = START_REPLY }
        end
        return 1
    end,
    setsockname = function() listenerBound = true; return 1 end,
    settimeout = function() end,
    receivefrom = function() return table.remove(INBOX, 1) end,
    close = function() listenerBound = false; print("CLOSED") end,
}
package.preload["socket"] = function() return { udp = function() return sock end } end
local dcs = {
    getRealTime = function() return REAL end,
    getModelTime = function() return MODEL end,
    setUserCallbacks = function(cb) CALLBACKS = cb end,
    getMissionFilename = function() return nil end,
}
package.preload["DCS"] = function() return dcs end
lfs = { currentdir = function() return "C:" end, tempdir = function() return "T\\" end }
local json = { encode = function(_, t) return t end, decode = function(_, t) return t end }
local realLoadfile = loadfile
loadfile = function(path)
    if path == "Scripts\\JSON.lua" then return function() return json end end
    return realLoadfile(path)
end

local function controller(name)
    local function call(method, detail) print("CALL " .. name .. " " .. method .. (detail or "")) end
    return {
        setTask = function(_, t)
            local pt = t.params.route.points[1]
            call("setTask", string.format(" %s x=%s z=%s alt=%s %s speed=%s",
                t.id, fmt(pt.x), fmt(pt.y), fmt(pt.alt), pt.alt_type, fmt(pt.speed)))
            for _, task in ipairs(pt.task.params.tasks) do
                local pr = task.params
                call("waypointTask", string.format(" %s %s x=%s z=%s alt=%s speed=%s",
                    task.id, pr.pattern, fmt(pr.point.x), fmt(pr.point.y), fmt(pr.altitude), fmt(pr.speed)))
            end
        end,
        pushTask = function(_, t)
            local pr = t.params
            if t.id == "AttackUnit" then
                call("pushTask", string.format(" AttackUnit unitId=%s weaponType=%s",
                    tostring(pr.unitId), tostring(pr.weaponType)))
                return
            end
            call("pushTask", string.format(" %s %s x=%s z=%s alt=%s speed=%s",
                t.id, pr.pattern, fmt(pr.point.x), fmt(pr.point.y), fmt(pr.altitude), fmt(pr.speed)))
        end,
        resetTask = function() call("resetTask") end,
        setOption = function(_, id, value)
            call("setOption", string.format(" %d %d", id, value))
        end,
    }
end

UNITS = {}
local nextId = 100
function unit(name, category, playerName, coalitionId)
    nextId = nextId + 1
    local id = nextId
    local u = { point = { x = 1000, y = 500, z = 2000 }, exists = true, ammo = {} }
    local ctrl = controller(name)
    u.getName = function() return name end
    u.getTypeName = function() return "Mi-24P" end
    u.getPlayerName = function() return playerName end
    u.isExist = function() return u.exists end
    u.getController = function() return ctrl end
    u.getPoint = function() return u.point end
    u.getPosition = function() return { x = u.ahead or { x = 1, z = 0 } } end
    u.getVelocity = function() return u.velocity or { x = 50, z = 0 } end
    u.getLife = function() return 100 end
    u.inAir = function() return true end
    u.getDesc = function() return { category = category } end
    u.getCoalition = function() return coalitionId or 2 end
    u.getID = function() return id end
    u.getAmmo = function() return u.ammo end
    UNITS[name] = u
    return u
end

local lead = unit("Lead", 1, "me")
local two = unit("Two", 1, nil)
local three = unit("Three", 1, "friend")
local four = unit("Four", 0, nil)
GROUP_ID, GROUP_CATEGORY = 7, 1
local group = {
    getUnits = function() return { lead, two, three, four } end,
    getID = function() return GROUP_ID end,
    getCategory = function() return GROUP_CATEGORY end,
    getController = function() return GROUP_CONTROLLER end,
}
GROUP_CONTROLLER = controller("Flight")
unit("Tank", 2, nil, 1)    -- enemy vehicle, unitId 105
unit("Friend", 2, nil, 2)  -- same coalition as the flight
-- getAmmo entries: Weapon.Category 0 shell, 1 missile, 2 rocket; AAM is 1.
function ammo(...)
    local list = {}
    for _, spec in ipairs({ ... }) do
        list[#list + 1] = { count = spec[3] or 4,
            desc = { category = spec[1], missileCategory = spec[2] } }
    end
    UNITS.Two.ammo = list
end
for _, member in ipairs(group:getUnits()) do
    member.getGroup = function() return group end
end

AIRCRAFT_GROUPS, AIRCRAFT_LOOKUPS, TERRAIN_M = {}, 0, 0
SCRIPT = {
    timer = { getTime = function() return MODEL end },
    land = { getHeight = function() return TERRAIN_M end },
    coalition = {
        side = { NEUTRAL = 0, RED = 1, BLUE = 2 },
        getGroups = function(side, category)
            AIRCRAFT_LOOKUPS = AIRCRAFT_LOOKUPS + 1
            if side == 1 and category == 0 then return AIRCRAFT_GROUPS end
            return {}
        end,
    },
    world = { getPlayer = function() return lead end },
    Unit = {
        getByName = function(name) return UNITS[name] end,
        Category = { AIRPLANE = 0, HELICOPTER = 1 },
    },
    Group = { Category = { AIRPLANE = 0, HELICOPTER = 1 } },
    AI = {
        Task = { OrbitPattern = { CIRCLE = "Circle" } },
        Option = { Air = { id = { FORMATION = 5 } } },
    },
    Weapon = {
        Category = { SHELL = 0, MISSILE = 1, ROCKET = 2, BOMB = 3 },
        MissileCategory = { AAM = 1, OTHER = 6 },
    },
    env = { mission = { theatre = "Syria", weather = { qnh = 760, atmosphere_type = 0 } } },
    trigger = { action = {
        outText = function(text, seconds)
            print("TEXT " .. tostring(seconds) .. " " .. text)
        end,
        signalFlare = function(p, color, _)
            print(string.format("FLARE x=%s y=%s z=%s color=%s",
                fmt(p.x), fmt(p.y), fmt(p.z), tostring(color)))
        end,
    } },
    pairs = pairs, ipairs = ipairs, math = math, tostring = tostring, pcall = pcall,
    error = error, table = table, string = string, type = type,
}
SCRIPT._G = SCRIPT
net = {
    dostring_in = function(_, code)
        local fn, err = loadstring(code)
        if fn == nil then return "compile: " .. err, false end
        setfenv(fn, SCRIPT)
        local ok, result = pcall(fn)
        if not ok then return tostring(result), false end
        return result, true
    end,
}

dofile(HOOK)

function start()
    CALLBACKS.onSimulationStart()
    CALLBACKS.onSimulationFrame()
end
-- `dt` of model time; `realDt` of real time, `dt` unless given (time
-- acceleration: real time runs slower).
function frame(dt, realDt)
    MODEL = MODEL + (dt or 0)
    REAL = REAL + (realDt or dt or 0)
    CALLBACKS.onSimulationFrame()
end
function send(t)
    t.op = t.op or "wingman"
    t.sequence = t.sequence or 1
    if t.kind ~= "formation" then t.number = t.number or 2 end
    INBOX[#INBOX + 1] = t
end
"""


def _run(scenario: str, *, before_start: str = "") -> list[str]:
    exe = next((found for tool in _EXEC_TOOLS if (found := shutil.which(tool))), None)
    if exe is None:
        pytest.skip(f"no Lua 5.1 interpreter on PATH (tried: {', '.join(_EXEC_TOOLS)})")
    script = (
        f"HOOK = [[{_HOOK}]]\n" + _HARNESS + before_start + "\nstart()\n" + scenario
    )
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".lua", delete=False, encoding="utf-8"
    ) as handle:
        handle.write(script)
        path = handle.name
    try:
        result = subprocess.run(
            [exe, path], capture_output=True, text=True, check=False
        )
    finally:
        Path(path).unlink(missing_ok=True)
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


def _calls(lines: list[str]) -> list[str]:
    return [line.removeprefix("CALL ") for line in lines if line.startswith("CALL ")]


def _logs(lines: list[str]) -> list[str]:
    return [line.removeprefix("LOG ") for line in lines if line.startswith("LOG ")]


_FLY = (
    'send({ goal_id = 5, kind = "fly", heading_deg = 90, speed_kmh = 200,'
    ' altitude_m = 300, ref = "agl" })\n'
)


class TestCensusTable:
    def test_census_numbers_members_and_stores_ai_only(self) -> None:
        lines = _run(
            'print("UNITS", SCRIPT.PetrobrainFlight.units[1],'
            " SCRIPT.PetrobrainFlight.units[2], SCRIPT.PetrobrainFlight.units[3],"
            " SCRIPT.PetrobrainFlight.units[4])\n"
            'print("SENT", SENT[#SENT].payload)\n'
            'print("SEQUENCE", SCRIPT.PetrobrainFlight.sequence, SENT[#SENT].sequence)\n'
        )
        assert "SEQUENCE\t1\t1" in lines
        assert "UNITS\tnil\tTwo\tnil\tFour" in lines
        sent = next(line for line in lines if line.startswith("SENT"))
        assert sent == "SENT\tLead\t101"
        assert "Two\tMi-24P\t0\t2\t102" in lines
        assert "Three\tMi-24P\t1\t3\t103" in lines
        assert "Four\tMi-24P\t0\t4\t104" in lines


class TestFormation:
    def test_group_option_coexists_with_wingman_goal_and_coalesces(self) -> None:
        calls = _calls(
            _run(
                _FLY
                + """
send({kind = "formation", formation = "wedge"})
send({kind = "formation", formation = "echelon left"})
send({kind = "formation", formation = "wedge", sequence = 2})
send({kind = "formation", formation = "column", number = 2})
frame(0)
"""
                + _FLY
                + "frame(8)\n"
            )
        )
        assert calls == [
            "Two setTask Mission x=1000.00 z=3500.00 alt=300.00 RADIO speed=55.56",
            "Flight setOption 5 590082",
        ]

    def test_category_mapping_and_census_guards(self) -> None:
        calls = _calls(
            _run("""
GROUP_CATEGORY = 0
send({kind = "formation", formation = "echelon left"})
frame(0)
send({kind = "formation", formation = "column"})
frame(0)
GROUP_ID = 8
send({kind = "formation", formation = "wedge"})
frame(0)
""")
        )
        assert calls == ["Flight setOption 5 327681"]


class TestGoals:
    def test_fly_sets_a_steering_point_ahead(self) -> None:
        calls = _calls(_run(_FLY + "frame(0)\n"))
        # Heading 090 grid: 1.5 km along +z; 200 km/h; 300 m above ground.
        assert calls == [
            "Two setTask Mission x=1000.00 z=3500.00 alt=300.00 RADIO speed=55.56"
        ]

    def test_repeated_goal_is_applied_once(self) -> None:
        calls = _calls(_run(_FLY + "frame(0)\n" + _FLY + "frame(0.1)\n"))
        assert len(calls) == 1

    def test_other_mission_is_dropped(self) -> None:
        scenario = 'send({ sequence = 7, goal_id = 5, kind = "rejoin" })\nframe(0)\n'
        assert _calls(_run(scenario)) == []

    def test_steering_point_moves_when_under_800_m(self) -> None:
        scenario = (
            _FLY
            + "frame(0)\n"
            + "UNITS.Two.point.z = 2900\n"  # 600 m short of the point
            + _FLY
            + "frame(1.0)\n"
        )
        calls = _calls(_run(scenario))
        assert calls[-1] == (
            "Two setTask Mission x=1000.00 z=4400.00 alt=300.00 RADIO speed=55.56"
        )

    def test_steering_point_stays_beyond_800_m(self) -> None:
        scenario = _FLY + "frame(0)\n" + _FLY + "frame(1.0)\n"
        assert len(_calls(_run(scenario))) == 1

    def test_fly_to_flies_to_the_point_msl(self) -> None:
        scenario = (
            'send({ goal_id = 6, kind = "fly_to", x = 5000, z = -7000,'
            ' speed_kmh = 250, altitude_m = 800, ref = "msl" })\nframe(0)\n'
        )
        assert _calls(_run(scenario)) == [
            "Two setTask Mission x=5000.00 z=-7000.00 alt=800.00 BARO speed=69.44"
        ]

    def test_hold_where_it_is_hovers_a_helicopter(self) -> None:
        scenario = 'send({ goal_id = 7, kind = "hold" })\nframe(0)\n'
        assert _calls(_run(scenario)) == [
            "Two resetTask",
            "Two pushTask Orbit Circle x=1000.00 z=2000.00 alt=500.00 speed=0.00",
        ]

    def test_hold_at_a_point_circles_an_aircraft(self) -> None:
        scenario = (
            'send({ number = 4, goal_id = 8, kind = "hold", x = 10, z = 20 })\n'
            "frame(0)\n"
        )
        assert _calls(_run(scenario)) == [
            "Four resetTask",
            "Four pushTask Orbit Circle x=10.00 z=20.00 alt=500.00 speed=nil",
        ]

    def test_circle_uses_each_units_fixed_waypoint_until_release(self) -> None:
        scenario = (
            _FLY
            + """
frame(0)
UNITS.Two.velocity = {x = 0, z = 0}
UNITS.Four.point.z = 2500
UNITS.Four.velocity = {x = 350, z = 0}
send({goal_id = 7, kind = "hold_position"})
send({number = 4, goal_id = 8, kind = "hold_position"})
frame(1)
UNITS.Two.point.z = 2200
send({goal_id = 7, kind = "hold_position"})
send({number = 4, goal_id = 9, kind = "rejoin"})
frame(1)
frame(10)
"""
        )
        calls = _calls(_run(scenario))
        assert calls[0].startswith("Two setTask Mission")
        assert sorted(calls[1:5]) == [
            "Four setTask Mission x=1000.00 z=2500.00 alt=500.00 BARO speed=305.56",
            "Four waypointTask Orbit Circle x=1000.00 z=2500.00 alt=500.00 speed=305.56",
            "Two setTask Mission x=1000.00 z=2000.00 alt=500.00 BARO speed=11.11",
            "Two waypointTask Orbit Circle x=1000.00 z=2000.00 alt=500.00 speed=11.11",
        ]
        assert calls[5:] == ["Four resetTask", "Two resetTask"]

    def test_failed_circle_leaves_old_steering_and_release_clock(self) -> None:
        lines = _run(
            _FLY
            + """
frame(0)
UNITS.Two.inAir = function() return false end
send({goal_id = 7, kind = "hold_position"})
UNITS.Two.point.z = 3400
frame(1)
frame(9)
"""
        )
        assert any("ERR|unit on ground" in line for line in _logs(lines))
        assert _calls(lines) == [
            "Two setTask Mission x=1000.00 z=3500.00 alt=300.00 RADIO speed=55.56",
            "Two setTask Mission x=1000.00 z=4900.00 alt=300.00 RADIO speed=55.56",
            "Two resetTask",
        ]

    def test_rejoin_resets_and_stops_steering(self) -> None:
        scenario = (
            _FLY
            + "frame(0)\n"
            + 'send({ goal_id = 9, kind = "rejoin" })\nframe(0.1)\n'
            + "UNITS.Two.point.z = 3400\n"
            + 'send({ goal_id = 9, kind = "rejoin" })\nframe(1.0)\n'
        )
        calls = _calls(_run(scenario))
        assert calls[1:] == ["Two resetTask"]


def _attack(weapons: str, target: str = '"Tank"') -> str:
    return (
        f'send({{ goal_id = 20, kind = "attack", target = {target},'
        f" weapons = {{ {weapons} }} }})\nframe(0)\n"
    )


_ATGM, _CANNON, _ROCKETS = 131072, 805306368, 30720


class TestAttack:
    def test_named_weapon_is_used_alone_even_if_not_carried(self) -> None:
        # Carries only rockets; ATGM named: ATGM ordered, never swapped (U5).
        lines = _run("ammo({2})\n" + _attack('"atgm"'))
        assert _calls(lines) == [
            "Two resetTask",
            f"Two pushTask AttackUnit unitId=105 weaponType={_ATGM}",
        ]

    @pytest.mark.parametrize(
        ("ammo", "expected"),
        [
            ("{1, 6}, {0}, {2}", _ATGM),
            ("{0}, {2}", _CANNON),
            ("{2}", _ROCKETS),
            # Air-to-air missiles are not an ATGM; empty racks do not count.
            ("{1, 1}, {0, nil, 0}, {2}", _ROCKETS),
            # Nothing classified as carried: the first listed.
            ("", _ATGM),
        ],
    )
    def test_preference_order_takes_first_carried(
        self, ammo: str, expected: int
    ) -> None:
        lines = _run(f"ammo({ammo})\n" + _attack('"atgm", "cannon", "rockets"'))
        assert _calls(lines)[-1] == (
            f"Two pushTask AttackUnit unitId=105 weaponType={expected}"
        )

    def test_missing_missile_category_enum_still_picks(self) -> None:
        lines = _run(
            "SCRIPT.Weapon.MissileCategory = nil\nammo({0}, {1, 6})\n"
            + _attack('"atgm", "cannon"')
        )
        assert _calls(lines)[-1].endswith(f"weaponType={_ATGM}")

    def test_friendly_target_is_refused(self) -> None:
        lines = _run(_attack('"cannon"', '"Friend"'))
        assert _calls(lines) == []
        assert any("ERR|friendly target" in log for log in _logs(lines))

    def test_missing_target_is_refused(self) -> None:
        lines = _run(_attack('"cannon"', '"Nobody"'))
        assert _calls(lines) == []
        assert any("ERR|no target" in log for log in _logs(lines))

    def test_quoted_name_is_data_not_code(self) -> None:
        # A name that would close the string and run code stays a name.
        lines = _run(
            'UNITS[\'x") print("PWNED") --\'] = UNITS.Tank\n'
            + _attack('"cannon"', '\'x") print("PWNED") --\'')
        )
        assert "PWNED" not in lines
        assert _calls(lines)[-1].endswith(f"weaponType={_CANNON}")

    def test_attack_not_resent_is_released(self) -> None:
        scenario = _attack('"cannon"') + "frame(9.5)\nframe(1.0)\nframe(1.0)\n"
        assert _calls(_run(scenario))[2:] == ["Two resetTask"]


class TestClamps:
    @pytest.mark.parametrize(
        ("number", "speed", "alt", "ref", "expected"),
        [
            (2, 1000, 5, "agl", "alt=10.00 RADIO speed=88.89"),
            (2, 10, 9000, "msl", "alt=6000.00 BARO speed=11.11"),
            (4, 100, 20, "agl", "alt=50.00 RADIO speed=55.56"),
            (4, 5000, 99999, "msl", "alt=15000.00 BARO speed=305.56"),
        ],
    )
    def test_values_clamped_by_category(
        self, number: int, speed: int, alt: int, ref: str, expected: str
    ) -> None:
        scenario = (
            f'send({{ number = {number}, goal_id = 1, kind = "fly_to", x = 0, z = 0,'
            f' speed_kmh = {speed}, altitude_m = {alt}, ref = "{ref}" }})\nframe(0)\n'
        )
        calls = _calls(_run(scenario))
        assert len(calls) == 1 and calls[0].endswith(expected), calls


class TestRelease:
    def test_goal_not_resent_is_released_after_10_s(self) -> None:
        scenario = _FLY + "frame(0)\nframe(9.5)\nframe(1.0)\nframe(1.0)\n"
        lines = _run(scenario)
        assert _calls(lines)[1:] == ["Two resetTask"]
        assert any("wingman 2 released" in log for log in _logs(lines))

    def test_resent_goal_is_kept(self) -> None:
        scenario = _FLY + "frame(0)\n" + (_FLY + "frame(5.0)\n") * 4
        assert len(_calls(_run(scenario))) == 1

    def test_resent_goal_is_kept_under_time_acceleration(self) -> None:
        # 16x: 16 s of model time between resends, one second of real time.
        scenario = _FLY + "frame(0)\n" + (_FLY + "frame(16.0, 1.0)\n") * 4
        assert len(_calls(_run(scenario))) == 1

    def test_goal_resent_after_release_is_applied_again(self) -> None:
        scenario = (
            _FLY
            + "frame(0)\nframe(9.5)\nframe(1.0)\nframe(1.0)\n"
            + _FLY
            + "frame(0.5)\n"
        )
        assert _calls(_run(scenario))[1:] == [
            "Two resetTask",
            "Two setTask Mission x=1000.00 z=3500.00 alt=300.00 RADIO speed=55.56",
        ]


class TestRejected:
    @pytest.mark.parametrize(
        "command",
        [
            '{ number = 0, goal_id = 1, kind = "rejoin" }',
            '{ number = 2.5, goal_id = 1, kind = "rejoin" }',
            '{ number = 2, goal_id = "1", kind = "rejoin" }',
            '{ number = 2, goal_id = 1, kind = "loop" }',
            (
                '{ number = 2, goal_id = 1, kind = "fly", heading_deg = "east",'
                ' speed_kmh = 200, altitude_m = 100, ref = "msl" }'
            ),
            (
                '{ number = 2, goal_id = 1, kind = "fly", heading_deg = 0/0,'
                ' speed_kmh = 200, altitude_m = 100, ref = "msl" }'
            ),
            (
                '{ number = 2, goal_id = 1, kind = "fly_to", x = 1, z = 1,'
                ' speed_kmh = 200, altitude_m = 100, ref = "qfe" }'
            ),
            '{ number = 2, goal_id = 1, kind = "hold", x = 1 }',
            '{ op = "look_direction", number = 2, goal_id = 1, kind = "rejoin" }',
            '{ number = 2, goal_id = 1, kind = "attack", target = "Tank" }',
            '{ number = 2, goal_id = 1, kind = "attack", target = "Tank", weapons = {} }',
            (
                '{ number = 2, goal_id = 1, kind = "attack", target = "Tank",'
                ' weapons = { "bombs" } }'
            ),
            (
                '{ number = 2, goal_id = 1, kind = "attack", target = "Tank",'
                ' weapons = { "atgm", "atgm" } }'
            ),
            (
                '{ number = 2, goal_id = 1, kind = "attack", target = "Tank",'
                ' weapons = { "atgm", "cannon", "rockets", "atgm" } }'
            ),
            (
                '{ number = 2, goal_id = 1, kind = "attack", target = 105,'
                ' weapons = { "atgm" } }'
            ),
            (
                '{ number = 2, goal_id = 1, kind = "attack", target = "",'
                ' weapons = { "atgm" } }'
            ),
            (
                '{ number = 2, goal_id = 1, kind = "attack", target = "Ta\\nnk",'
                ' weapons = { "atgm" } }'
            ),
            (
                '{ number = 2, goal_id = 1, kind = "attack",'
                ' target = string.rep("a", 129), weapons = { "atgm" } }'
            ),
        ],
    )
    def test_malformed_command_reaches_no_controller(self, command: str) -> None:
        assert _calls(_run(f"send({command})\nframe(0)\n")) == []

    def test_human_member_is_not_addressable(self) -> None:
        lines = _run('send({ number = 3, goal_id = 1, kind = "rejoin" })\nframe(0)\n')
        assert _calls(lines) == []
        assert any("ERR|unit gone" in log for log in _logs(lines))

    def test_dead_wingman_is_logged_not_raised(self) -> None:
        lines = _run("UNITS.Two.exists = false\n" + _FLY + "frame(0)\n")
        assert _calls(lines) == []
        assert any("ERR|unit gone" in log for log in _logs(lines))


class TestLifecycle:
    def test_stop_closes_the_listener_and_forgets_goals(self) -> None:
        scenario = (
            _FLY
            + "frame(0)\n"
            + "CALLBACKS.onSimulationStop()\n"
            + "start()\n"
            + _FLY.replace("goal_id = 5", "goal_id = 5, sequence = 2")
            + "frame(0)\n"
        )
        lines = _run(scenario)
        assert "CLOSED" in lines
        # Same goal id, new mission: applied again.
        assert len(_calls(lines)) == 2


def _texts(lines: list[str]) -> list[str]:
    return [line.removeprefix("TEXT ") for line in lines if line.startswith("TEXT ")]


class TestMessage:
    """BL-B182: `{"op": "message"}` shows one checked on-screen text."""

    def test_message_is_shown_for_30_s(self) -> None:
        lines = _run(
            'INBOX[#INBOX + 1] = { op = "message",'
            ' text = "Open briefing at http://host:7802/" }\nframe(0.1)\n'
        )
        assert _texts(lines) == ["30 Open briefing at http://host:7802/"]
        assert _calls(lines) == []

    def test_immediate_reply_to_mission_start_is_shown(self) -> None:
        lines = _run("", before_start='START_REPLY = "Petrobrain active"')
        assert _texts(lines) == ["30 Petrobrain active"]

    def test_both_startup_messages_in_one_frame_are_shown(self) -> None:
        lines = _run(
            'INBOX[#INBOX + 1] = { op = "message", text = "Petrobrain active" }\n'
            'INBOX[#INBOX + 1] = { op = "message", text = "Wingbrain active for 2,3,4" }\nframe(0.1)\n'
        )
        assert _texts(lines) == [
            "30 Petrobrain active",
            "30 Wingbrain active for 2,3,4",
        ]

    def test_quoted_text_is_data_not_code(self) -> None:
        lines = _run(
            'INBOX[#INBOX + 1] = { op = "message",'
            ' text = \'x", 1) print("PWNED") --\' }\nframe(0.1)\n'
        )
        assert "PWNED" not in lines
        assert _texts(lines) == ['30 x", 1) print("PWNED") --']

    @pytest.mark.parametrize(
        "text", ['""', '"a\\nb"', 'string.rep("a", 257)', "42", "nil"]
    )
    def test_bad_text_is_dropped(self, text: str) -> None:
        lines = _run(
            f'INBOX[#INBOX + 1] = {{ op = "message", text = {text} }}\nframe(0.1)\n'
        )
        assert _texts(lines) == []
        assert any("message dropped" in log for log in _logs(lines))


def test_follow_tracks_rotating_slot_and_releases_when_reference_slows() -> None:
    calls = _calls(
        _run("""
        send({ kind = "follow", goal_id = 1, leader = 1,
            formation = "wedge", forward_m = -300, right_m = 300 })
        frame(1)
        frame(1)
        UNITS.Lead.ahead = { x = 0, z = 1 }
        UNITS.Lead.velocity = { x = 0, z = 50 }
        frame(1)
        UNITS.Lead.velocity = { x = 0, z = 0 }
        frame(1)
        frame(1)
    """)
    )
    assert calls == [
        "Two setTask Mission x=2395.40 z=2550.34 alt=500.00 BARO speed=38.55",
        "Two setTask Mission x=449.66 z=3395.40 alt=500.00 BARO speed=38.55",
        "Two resetTask",
    ]


def test_follow_does_not_replace_a_task_on_stale_sequence_or_bad_pair() -> None:
    assert (
        _calls(
            _run("""
        send({ kind = "follow", sequence = 2, goal_id = 1, leader = 1,
            formation = "wedge", forward_m = -300, right_m = 300 })
        frame(1)
        send({ kind = "follow", goal_id = 2, leader = 3,
            formation = "wedge", forward_m = -300, right_m = 300 })
        frame(1)
    """)
        )
        == []
    )


def test_follow_releases_after_lease_expires() -> None:
    calls = _calls(
        _run("""
        send({ kind = "follow", goal_id = 1, leader = 1,
            formation = "wedge", forward_m = -300, right_m = 300 })
        frame(1)
        frame(11)
    """)
    )
    assert len(calls) == 2
    assert calls[0].startswith("Two setTask")
    assert calls[1] == "Two resetTask"


def test_guarded_follow_uses_own_course_without_early_native_release() -> None:
    calls = _calls(
        _run("""
        send({ kind = "follow", goal_id = 1, leader = 1, visual_required = true,
            formation = "wedge", forward_m = -300, right_m = 300 })
        frame(1)
        UNITS.Lead.velocity = { x = 0, z = 0 }
        frame(1)
        UNITS.Two.point = { x = 2200, y = 500, z = 2000 }
        frame(1)
        UNITS.Lead.velocity = { x = 50, z = 0 }
        frame(1)
        frame(11)
    """)
    )
    assert calls == [
        "Two setTask Mission x=2395.40 z=2550.34 alt=500.00 BARO speed=38.55",
        "Two setTask Mission x=2500.00 z=2000.00 alt=500.00 RADIO speed=50.00",
        "Two setTask Mission x=3700.00 z=2000.00 alt=500.00 RADIO speed=50.00",
        "Two setTask Mission x=3687.66 z=2192.02 alt=500.00 BARO speed=30.64",
        "Two resetTask",
    ]


def test_recovery_continues_past_reported_point_under_lease() -> None:
    calls = _calls(
        _run("""
        send({ kind = "recover_to", goal_id = 1, x = 3000, z = 2000,
            speed_kmh = 180, altitude_m = 500, ref = "msl" })
        frame(1)
        UNITS.Two.point = { x = 4300, y = 500, z = 2000 }
        frame(1)
        frame(11)
    """)
    )
    assert calls == [
        "Two setTask Mission x=4500.00 z=2000.00 alt=500.00 BARO speed=50.00",
        "Two setTask Mission x=5800.00 z=2000.00 alt=500.00 BARO speed=50.00",
        "Two resetTask",
    ]


def test_rendezvous_installs_positive_speed_orbit_in_route() -> None:
    calls = _calls(
        _run("""
        send({ kind = "rendezvous", goal_id = 1, x = 3000, z = 2000,
            speed_kmh = 0, altitude_m = 500, ref = "msl" })
        send({ kind = "rendezvous", goal_id = 2, number = 4, x = 3500, z = 2500,
            speed_kmh = 0, altitude_m = 550, ref = "agl" })
        frame(1)
    """)
    )
    assert calls == [
        "Two setTask Mission x=3000.00 z=2000.00 alt=500.00 BARO speed=11.11",
        "Two waypointTask Orbit Circle x=3000.00 z=2000.00 alt=500.00 speed=11.11",
        "Four setTask Mission x=3500.00 z=2500.00 alt=550.00 RADIO speed=55.56",
        "Four waypointTask Orbit Circle x=3500.00 z=2500.00 alt=nil speed=55.56",
    ]


def test_signal_flare_targets_live_supported_leads_without_replacing_guidance() -> None:
    lines = _run("""
        UNITS.Two.getTypeName = function() return "Mi-8MT" end
        UNITS.Two.point = { x = 3000, y = 600, z = 3200 }
        UNITS.Four.getTypeName = function() return "A-10C" end
        send({ kind = "fly", number = 2, goal_id = 7, heading_deg = 0,
            speed_kmh = 180, altitude_m = 500, ref = "msl" })
        send({ kind = "signal_flare", number = 2, goal_id = 7, color = "yellow" })
        send({ kind = "signal_flare", number = 2, goal_id = 7, color = "red" })
        send({ kind = "signal_flare", number = 1, goal_id = 7, color = "green" })
        send({ kind = "signal_flare", number = 1, goal_id = 8, sequence = 2, color = "red" })
        send({ kind = "signal_flare", number = 1, goal_id = 9, color = "blue" })
        send({ kind = "signal_flare", number = 3, goal_id = 8, color = "white" })
        send({ kind = "signal_flare", number = 4, goal_id = 8, color = "red" })
        frame(1)
        UNITS.Two.point = { x = 4200, y = 500, z = 3200 }
        frame(1)
        frame(11)
    """)
    assert [line for line in lines if line.startswith("FLARE")] == [
        "FLARE x=3000.00 y=600.00 z=3200.00 color=3",
        "FLARE x=1000.00 y=500.00 z=2000.00 color=0",
    ]
    assert _calls(lines) == [
        "Two setTask Mission x=4500.00 z=3200.00 alt=500.00 BARO speed=50.00",
        "Two setTask Mission x=5700.00 z=3200.00 alt=500.00 BARO speed=50.00",
        "Two resetTask",
    ]


@pytest.mark.parametrize("aircraft", ["Mi-24V", "Mi-8MTV2", "Mi-8MTV-2"])
def test_signal_flare_capable_ai_variants(aircraft: str) -> None:
    result = _run(f"""
        UNITS.Two.getTypeName = function() return "{aircraft}" end
        send({{ kind = "signal_flare", number = 2, goal_id = 1, color = "yellow" }})
        frame(1)
    """)
    assert len([line for line in result if line.startswith("FLARE")]) == 1


def test_signal_flare_ambiguous_presentation_failure_does_not_repeat() -> None:
    lines = _run("""
        local show = SCRIPT.trigger.action.signalFlare
        SCRIPT.trigger.action.signalFlare = function(...)
            show(...)
            error("simulator presentation result unavailable")
        end
        for _ = 1, 2 do
            send({ kind = "signal_flare", number = 1, goal_id = 1, color = "white" })
            frame(1)
        end
    """)
    assert [line for line in lines if line.startswith("FLARE")] == [
        "FLARE x=1000.00 y=500.00 z=2000.00 color=2",
    ]


def test_four_uses_threes_motion_even_when_player_motion_differs() -> None:
    calls = _calls(
        _run(
            """
            UNITS.Three.getPlayerName = function() return nil end
            UNITS.Four.getDesc = function() return { category = 1 } end
            CALLBACKS.onSimulationStart()
            CALLBACKS.onSimulationFrame()
            UNITS.Three.point = { x = 1000, y = 650, z = 2300 }
            UNITS.Three.ahead = { x = 0, z = 1 }
            UNITS.Three.velocity = { x = 0, z = 50 }
            send({ kind = "follow", sequence = 2, number = 4, goal_id = 1,
                leader = 3, formation = "wedge", forward_m = -300, right_m = 300 })
            frame(1)
            UNITS.Three.getPosition = function() error("geometry unavailable") end
            frame(1)
            """
        )
    )
    assert calls == [
        "Four setTask Mission x=442.91 z=3392.72 alt=650.00 BARO speed=53.85",
        "Four resetTask",
    ]


@pytest.mark.parametrize(
    "first_reply", ['"bridge unavailable", false', '"ERR|unit gone", true']
)
def test_follow_retry_installs_once_after_failed_bridge_or_script(
    first_reply: str,
) -> None:
    lines = _run(
        f"""
        local bridge = net.dostring_in
        local first = true
        net.dostring_in = function(state, code)
            if code:find('return "follow"', 1, true) then
                print("INSTALL")
                if first then
                    first = false
                    return {first_reply}
                end
            end
            return bridge(state, code)
        end
        local command = {{ kind = "follow", goal_id = 1, leader = 1,
            formation = "wedge", forward_m = -300, right_m = 300 }}
        send(command)
        frame(1)
        send(command)
        frame(1)
        for i = 1, 14 do
            send(command)
            frame(1)
        end
        """
    )
    assert lines.count("INSTALL") == 2
    calls = _calls(lines)
    assert len(calls) == 1
    assert calls[0].startswith("Two setTask Mission")


def test_expired_follow_stops_steering_while_release_retries() -> None:
    calls = _calls(
        _run(
            """
            send({ kind = "follow", goal_id = 1, leader = 1,
                formation = "wedge", forward_m = -300, right_m = 300 })
            local fly = { kind = "fly", number = 4, goal_id = 2,
                heading_deg = 0, speed_kmh = 250, altitude_m = 500, ref = "msl" }
            send(fly)
            frame(1)

            local bridge = net.dostring_in
            local fail = true
            net.dostring_in = function(state, code)
                if fail and code:find("local n = 2", 1, true)
                    and code:find(":resetTask()", 1, true) then
                    fail = false
                    return "bridge unavailable", false
                end
                return bridge(state, code)
            end
            UNITS.Lead.ahead = { x = 0, z = 1 }
            UNITS.Lead.velocity = { x = 0, z = 50 }
            UNITS.Four.point.x = 2000
            send(fly)
            frame(11)
            frame(1)
            """
        )
    )
    assert [call.split(" Mission")[0] for call in calls] == [
        "Four setTask",
        "Two setTask",
        "Four setTask",
        "Two resetTask",
    ]


def test_successful_replacement_cancels_pending_follow_release() -> None:
    calls = _calls(
        _run(
            """
            send({ kind = "follow", goal_id = 1, leader = 1,
                formation = "wedge", forward_m = -300, right_m = 300 })
            frame(1)
            local bridge = net.dostring_in
            net.dostring_in = function(state, code)
                if code:find('return "OK|rejoin"', 1, true) then
                    net.dostring_in = bridge
                    return "bridge unavailable", false
                end
                return bridge(state, code)
            end
            frame(11)
            send({ kind = "hold", goal_id = 2 })
            frame(1)
            frame(1)
            """
        )
    )
    assert [call.split(" Mission")[0].split(" Circle")[0] for call in calls] == [
        "Two setTask",
        "Two resetTask",
        "Two pushTask Orbit",
    ]


def test_external_lead_uses_exact_unit_id_and_rotates_the_offset() -> None:
    lines = _run("""
        local external = unit("Other flight", 0, nil, 1)
        external.getID = function() return 9007199254740991 end
        local group = {
            isExist = function() return true end,
            getUnits = function() return { external } end,
            getID = function() return 81 end,
        }
        external.getGroup = function() return group end
        AIRCRAFT_GROUPS = {
            { isExist = function() error("stale group") end },
            group,
        }
        send({ kind = "follow", goal_id = 1, lead_unit_id = 9007199254740991,
            forward_m = -300, right_m = 300, up_m = 75 })
        frame(1)
        external.ahead = { x = 0, z = 1 }
        external.velocity = { x = 0, z = 50 }
        frame(1)
        print("LOOKUPS " .. tostring(AIRCRAFT_LOOKUPS))
        external.getID = function() return 9007199254740990 end
        frame(1)
        frame(1)
        """)
    assert _calls(lines) == [
        "Two setTask Mission x=2395.40 z=2550.34 alt=575.00 BARO speed=38.55",
        "Two setTask Mission x=449.66 z=3395.40 alt=575.00 BARO speed=38.55",
        "Two resetTask",
    ]
    assert "LOOKUPS 6" in lines


def test_human_can_lead_a_custom_slot_and_terrain_floor_is_bounded() -> None:
    lines = _run("""
        TERRAIN_M = 450
        send({ kind = "follow", goal_id = 1, lead_slot = 3,
            forward_m = -300, right_m = 300, up_m = -500 })
        frame(1)
        TERRAIN_M = 6000
        frame(1)
        """)
    assert _calls(lines) == [
        "Two setTask Mission x=2395.40 z=2550.34 alt=460.00 BARO speed=38.55",
        "Two resetTask",
    ]


def test_custom_follow_refreshes_waypoint_when_terrain_rises_within_deadband() -> None:
    calls = _calls(
        _run("""
        SCRIPT.land.getHeight = function(point)
            return point.x >= 720 and point.x < 1000 and 465 or 450
        end
        send({ kind = "follow", goal_id = 1, lead_slot = 3,
            forward_m = -300, right_m = 300, up_m = -500 })
        frame(1)
        UNITS.Three.point.x = 1021
        frame(1)
        UNITS.Three.point.x = 1000
        frame(1)
        """)
    )
    assert len(calls) == 2
    assert "alt=460.00 BARO" in calls[0]
    assert "alt=475.00 BARO" in calls[1]


def test_non_aircraft_id_and_self_follow_do_not_steer() -> None:
    assert (
        _calls(
            _run("""
        send({ kind = "follow", goal_id = 1, lead_unit_id = 105,
            forward_m = 0, right_m = 0, up_m = 0 })
        frame(1)
        send({ kind = "follow", goal_id = 2, lead_slot = 2,
            forward_m = 0, right_m = 0, up_m = 0 })
        frame(1)
        """)
        )
        == []
    )
