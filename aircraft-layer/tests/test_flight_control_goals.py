"""The goal functions `flight_control.lua` keeps beside the one law: `law_apply_goal`, `law_break_goal`,
`law_lambda` and `law_turn_rate_at_bank`, each on a state the one law's own `init_at_take`
makes, never through DCS globals.

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the "law" here is
the Lua code that flies the simulated Mi-24P for the player's AI copilot. Nothing here controls
real hardware.

The one law's state carries the goal fields these functions read and write
(`flight_law_one.lua`, `M.init_at_take`)."""

from __future__ import annotations

import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

_PETROBRAIN_DIR = Path(__file__).resolve().parent.parent / "dcs-export" / "Petrobrain"
_FLIGHT_CONTROL_LUA = _PETROBRAIN_DIR / "flight_control.lua"
_LAW_LUA = _PETROBRAIN_DIR / "flight_law_one.lua"
_PROFILE_LUA = _PETROBRAIN_DIR / "flight_profile.lua"
_TOY_LUA = Path(__file__).resolve().parent / "one_law_toy.lua"

_EXEC_TOOLS: tuple[str, ...] = ("luajit", "lua5.5", "lua5.1", "lua")

#: The shipped profile (`PROFILE`), the one law's own limits (`LIMITS`, the toy's, floor 50 m),
#: and `new_state(ias_kmh, h_m, over)`: the one law's take in level flight at `ias_kmh` and
#: `h_m` AGL, the heading 0, with `over` replacing fields of `measured`.
_PREAMBLE = f"""
PROFILE = dofile("{_PROFILE_LUA.as_posix()}").PROFILES["Mi-24P"]
flight_law_one = dofile("{_LAW_LUA.as_posix()}")
LIMITS = dofile("{_TOY_LUA.as_posix()}").LIMITS
function new_measured(ias_kmh, h_m, over)
    local v = ias_kmh / 3.6
    local m = {{
        pitch_deg = 0.0, bank_deg = 0.0, psi_deg = 0.0, ias_mps = v, v_t_mps = v, v_g_f = v,
        w_mps = 0.0, h_m = h_m, asl_m = h_m, asl_valid = true, ias_valid = true,
        bank_valid = true, p_deg_s = 0.0, q_deg_s = 0.0, r_deg_s = 0.0, a_f = 0.0, a_r = 0.0,
        a_u = 0.0, theta_dot_deg_s = 0.0, phi_dot_deg_s = 0.0, psi_dot_deg_s = 0.0,
        ball = PROFILE.ball_centre,
        lambda = flight_control.law_lambda(v, PROFILE),
        sig = {{
            ctl = {{ pitch = 0.05, roll = 0.0, collective = -0.20, pedals = 0.10 }},
            q_dot = 0.0, p_dot = 0.0, r_dot = 0.0, a_u_lift = 0.0, load = 1.0, aoa = 0.0,
            rpm = 95.0, rpm_rate = 0.0, eng = 92.0,
        }},
    }}
    for k, v2 in pairs(over or {{}}) do m[k] = v2 end
    m.phi_bar = m.phi_bar or m.bank_deg
    return m
end
function new_state(ias_kmh, h_m, over)
    local measured = new_measured(ias_kmh, h_m, over)
    local cmd = {{ pitch = 0.05, roll = 0.0, collective = 0.20, pedals = 0.10 }}
    return flight_law_one.init_at_take(measured, LIMITS, cmd, nil, PROFILE), measured
end
"""


def _run(driver: str) -> list[str]:
    """Loads the whole `flight_control.lua` (its goal functions touch no DCS global) and the
    one law, runs `driver`, and returns stdout as non-empty lines."""
    exe = next((found for tool in _EXEC_TOOLS if (found := shutil.which(tool))), None)
    if exe is None:
        pytest.skip(f"no Lua interpreter on PATH (tried: {', '.join(_EXEC_TOOLS)})")
    script = (
        "local flight_control = (function()\n"
        + _FLIGHT_CONTROL_LUA.read_text(encoding="utf-8")
        + "\nend)()\n"
        + _PREAMBLE
        + driver
    )
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".lua", delete=False, encoding="utf-8"
    ) as handle:
        handle.write(script)
        path = handle.name
    try:
        result = subprocess.run(
            [exe, path], capture_output=True, text=True, check=False, timeout=120
        )
    finally:
        Path(path).unlink(missing_ok=True)
    assert result.returncode == 0, f"Lua harness failed (exe={exe}): {result.stderr}"
    return [line for line in result.stdout.splitlines() if line != ""]


def test_the_state_is_the_one_laws() -> None:
    """Every test below is seated on the one law's take."""
    lines = _run("""
local state = new_state(200.0, 300.0)
print(state.kind, state.alt_goal_m, state.alt_goal_ref, string.format("%.6f", state.speed_goal_mps * 3.6))
""")
    assert lines[0].split() == ["one", "300", "agl", "200.000000"]


class TestRateOverrideClearing:
    """Decision 27's Co-moving Fields B1/B2: `rate_override_deg_s` is set only on a heading goal
    that carries `turn_rate_deg_s`, and cleared by an ordinary heading or turn goal."""

    def test_heading_goal_with_a_rate_sets_the_override(self) -> None:
        lines = _run("""
local state = new_state(150.0, 300.0)
state = flight_control.law_apply_goal(state, { heading_deg = 90.0, turn_rate_deg_s = -40.0 }, LIMITS, PROFILE)
print(state.rate_override_deg_s)
""")
        assert float(lines[0]) == -40.0

    def test_an_ordinary_heading_goal_clears_a_standing_override(self) -> None:
        """F-M2: "a rate belongs to the command that set it"."""
        lines = _run("""
local state = new_state(150.0, 300.0)
state = flight_control.law_apply_goal(state, { heading_deg = 90.0, turn_rate_deg_s = -40.0 }, LIMITS, PROFILE)
state = flight_control.law_apply_goal(state, { heading_deg = 180.0 }, LIMITS, PROFILE)
print(tostring(state.rate_override_deg_s))
""")
        assert lines[0] == "nil"

    def test_a_continuous_turn_goal_also_clears_a_standing_override(self) -> None:
        lines = _run("""
local state = new_state(150.0, 300.0)
state = flight_control.law_apply_goal(state, { heading_deg = 90.0, turn_rate_deg_s = -40.0 }, LIMITS, PROFILE)
state = flight_control.law_apply_goal(state, { turn = 1 }, LIMITS, PROFILE)
print(tostring(state.rate_override_deg_s))
""")
        assert lines[0] == "nil"


class TestBankHoldEndsOnlyOnAHeadingCommand:
    """Q3: a bank held from the take ends only on a heading-type command."""

    _TAKE_IN_A_BANK = "local state = new_state(150.0, 300.0, { bank_deg = 20.0 })\n"

    def test_a_heading_type_command_ends_a_held_bank(self) -> None:
        lines = _run(
            self._TAKE_IN_A_BANK
            + """
print(tostring(state.bank_hold_deg ~= nil))
state = flight_control.law_apply_goal(state, { heading_deg = 90.0 }, LIMITS, PROFILE)
print(tostring(state.bank_hold_deg))
"""
        )
        assert lines == ["true", "nil"]

    def test_a_continuous_turn_command_also_ends_a_held_bank(self) -> None:
        lines = _run(
            self._TAKE_IN_A_BANK
            + """
state = flight_control.law_apply_goal(state, { turn = 1 }, LIMITS, PROFILE)
print(tostring(state.bank_hold_deg))
print(tostring(state.turn_mode))
"""
        )
        assert lines == ["nil", "true"]

    def test_a_speed_or_altitude_command_does_not_end_a_held_bank(self) -> None:
        """Height and speed commands change speed and height inside the held turn."""
        lines = _run(
            self._TAKE_IN_A_BANK
            + """
state = flight_control.law_apply_goal(state, { ias_kmh = 200.0, alt_m = 600.0 }, LIMITS, PROFILE)
print(tostring(state.bank_hold_deg))
print(string.format("%.6f", state.speed_goal_mps))
print(string.format("%.6f", state.alt_goal_m))
"""
        )
        bank_hold_deg, speed_goal, alt_goal = lines
        assert abs(float(bank_hold_deg) - 20.0) < 1e-6
        assert abs(float(speed_goal) - (200.0 / 3.6)) < 1e-6
        assert abs(float(alt_goal) - 600.0) < 1e-6


class TestClimbCommandedTracksGoalDirection:
    """Debug 2026-11-30 (sortie 8, defect 2): `climb_commanded` is `goal.alt_m > h_ref` for an
    AGL goal; a barometric goal keeps the always-true posture (no ASL-AGL offset here)."""

    @pytest.mark.parametrize(
        ("alt_m", "alt_ref", "expected"),
        [(400.0, "agl", "false"), (600.0, "agl", "true"), (400.0, "B", "true")],
    )
    def test_climb_commanded(self, alt_m: float, alt_ref: str, expected: str) -> None:
        lines = _run(f"""
local state = new_state(150.0, 500.0)
state = flight_control.law_apply_goal(state, {{ alt_m = {alt_m}, alt_ref = "{alt_ref}" }}, LIMITS, PROFILE)
print(tostring(state.climb_commanded))
""")
        assert lines[0] == expected


class TestLambda:
    """`law_lambda(v_g_mps, profile)`: 0 at or below `lambda_hover_kmh`, 1 at or above
    `lambda_forward_kmh`, linear between; a non-finite or missing input returns 1.0 (the
    forward law, never a plausible-looking hover)."""

    @pytest.mark.parametrize(
        "v_g_kmh,expected",
        [(0.0, 0.0), (25.0, 0.0), (52.5, 0.5), (80.0, 1.0), (120.0, 1.0)],
    )
    def test_breakpoints_and_linear_between(
        self, v_g_kmh: float, expected: float
    ) -> None:
        lines = _run(
            f'print(string.format("%.6f", flight_control.law_lambda({v_g_kmh} / 3.6, PROFILE)))\n'
        )
        assert abs(float(lines[0]) - expected) < 1e-6

    @pytest.mark.parametrize("bad", ["0/0", "1/0", "-1/0", "nil"])
    def test_non_finite_or_missing_returns_forward(self, bad: str) -> None:
        lines = _run(f"print(tostring(flight_control.law_lambda({bad}, PROFILE)))\n")
        assert float(lines[0]) == 1.0


def test_turn_rate_at_bank_is_the_coordinated_rate() -> None:
    """`law_turn_rate_at_bank`: g tan(bank) / V in deg/s, the rate a `turn` goal and the toy
    plants read. No test of it alone existed before Stage 8."""
    lines = _run("""
print(string.format("%.6f %.6f", flight_control.law_turn_rate_at_bank(20.0, 50.0),
    flight_control.law_turn_rate_at_bank(-20.0, 50.0)))
""")
    right, left = (float(x) for x in lines[0].split())
    expected = math.degrees(9.81 * math.tan(math.radians(20.0)) / 50.0)
    assert abs(right - expected) < 0.05
    assert left == -right


def _goal(setup: str, goal: str = "heading_deg = 90.0, turn_rate_deg_s = 40.0") -> str:
    """`law_break_goal` on a take at 200 km/h and 100 m: its height, alt_ref, speed, heading and
    rate, and whether the caller's goal table was changed."""
    return _run(f"""
local state, measured = new_state(200.0, 100.0)
{setup}
local given = {{ {goal} }}
local g = flight_control.law_break_goal(state, given, LIMITS, PROFILE)
print(tostring(g.alt_m), tostring(g.alt_ref), tostring(g.ias_kmh), g.heading_deg, g.turn_rate_deg_s,
    tostring(given.alt_m))
""")[0]


class TestTheThreeGoals:
    """`law_break_goal`: the height he has now and 200 km/h, each only if the message did not
    carry it."""

    def test_level_at_200_the_height_he_has_and_no_speed_part(self) -> None:
        alt, ref, ias, heading, rate, given = _goal("").split()
        assert (float(alt), ref, ias) == (100.0, "agl", "nil")
        assert (float(heading), float(rate)) == (90.0, 40.0)
        assert given == "nil", "the caller's goal was changed"

    def test_in_hold_the_height_is_the_agl_one(self) -> None:
        """In HOLD `h_ref` is a height over the frozen ground datum; the goal is an AGL."""
        line = _goal(
            'state.tf_mode = "hold"; state.ground_ref_asl = 0.0; state.tf_offset = 8.0; '
            "state.h_ref = 100.0"
        )
        assert float(line.split()[0]) == 92.0

    @pytest.mark.parametrize(
        ("setup", "alt"),
        [
            # A dip under the 50 m floor: the floor, not the dip.
            ("state.h_ref = 46.0", 50.0),
            # A commanded 30 m is the floor in force there, and is kept in a dip under it.
            ("state.alt_goal_m = 30.0; state.h_ref = 30.0", 30.0),
            ("state.alt_goal_m = 30.0; state.h_ref = 27.0", 30.0),
            # A barometric goal does not lower the floor, however low its number is.
            (
                'state.alt_goal_ref = "baro"; state.alt_goal_m = 10.0; state.h_ref = 46.0',
                50.0,
            ),
        ],
    )
    def test_never_under_the_floor_in_force(self, setup: str, alt: float) -> None:
        line = _goal(setup).split()
        assert (float(line[0]), line[1]) == (alt, "agl")

    @pytest.mark.parametrize(
        ("goal_kmh", "expected"), [(0.0, "200"), (150.0, "200"), (250.0, "nil")]
    )
    def test_the_speed_goal_is_raised_to_200_and_never_lowered(
        self, goal_kmh: float, expected: str
    ) -> None:
        ias = _goal(f"state.speed_goal_mps = {goal_kmh} / 3.6").split()[2]
        assert ias == expected or float(ias) == float(expected)

    def test_parts_the_message_carried_are_not_overwritten(self) -> None:
        alt, ref, ias, *_ = _goal(
            "state.speed_goal_mps = 40.0",
            'heading_deg = 90.0, turn_rate_deg_s = 40.0, alt_m = 70.0, alt_ref = "agl", '
            "ias_kmh = 120.0",
        ).split()
        assert (float(alt), ref, float(ias)) == (70.0, "agl", 120.0)

    @pytest.mark.parametrize("bad", ["0/0", "1/0", "-1/0"])
    @pytest.mark.parametrize("exe", ["luajit", "lua5.5"])
    def test_a_non_finite_input_leaves_the_part_out(
        self, bad: str, exe: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Under LuaJIT and PUC Lua: LuaJIT's `math.max` hides a NaN the DCS Lua would pass on."""
        monkeypatch.setattr(sys.modules[__name__], "_EXEC_TOOLS", (exe,))
        for field in ("state.h_ref", "state.alt_goal_m", "LIMITS.floor_agl_m"):
            alt, ref, *_ = _goal(f"{field} = {bad}").split()
            assert (alt, ref) == ("nil", "nil"), (field, alt)
        for field in ("state.speed_goal_mps", "PROFILE.break_speed_goal_kmh"):
            setup = f"state.speed_goal_mps = 40.0; {field} = {bad}"
            assert _goal(setup).split()[2] == "nil", field

    @pytest.mark.parametrize("off", ["nil", "0.0", "-5.0"])
    def test_a_missing_or_zero_constant_leaves_the_speed_out(self, off: str) -> None:
        setup = f"state.speed_goal_mps = -5.0; PROFILE.break_speed_goal_kmh = {off}"
        assert _goal(setup).split()[2] == "nil"


class TestHoverGoals:
    """BL-B144: the hover part as law goals -- a slide on the nose, "hold" as a spot (stopping a
    continuous turn), a move up or down on the height over the ground from where the plan is; a
    speed ends a slide, a height ends a move, "hold" ends a move."""

    def test_each_slide_is_on_the_nose(self) -> None:
        lines = _run("""
local base = new_state(0.0, 50.0)
for _, dir in ipairs({ "left", "right", "forward", "back" }) do
    local s = flight_control.law_apply_goal(base, { hover_h = dir, hover_kmh = 10.0 }, LIMITS, PROFILE)
    print(dir, s.hover_h.kind, string.format("%.4f %.4f", s.hover_h.f * 3.6, s.hover_h.r * 3.6))
end
""")
        assert [" ".join(line.split()) for line in lines] == [
            "left move 0.0000 -10.0000",
            "right move 0.0000 10.0000",
            "forward move 10.0000 0.0000",
            "back move -10.0000 0.0000",
        ]

    def test_hold_is_a_spot_and_stops_a_turn_and_a_move(self) -> None:
        lines = _run("""
local s = new_state(0.0, 50.0)
s = flight_control.law_apply_goal(s, { turn = 1 }, LIMITS, PROFILE)
s = flight_control.law_apply_goal(s, { hover_v_set = true, hover_v = "down", hover_mps = 2.0,
    hover_stop_m = 15.0 }, LIMITS, PROFILE)
print(s.hover_v.rate, s.hover_v.stop_m, s.alt_goal_ref, s.alt_goal_m)
s = flight_control.law_apply_goal(s, { hover_h = "hold", hover_v_set = true }, LIMITS, PROFILE)
print(s.hover_h.kind, tostring(s.hover_h.x), tostring(s.hover_v), s.turn_goal_deg_s)
""")
        assert lines[0].split() == ["-2", "15", "agl", "50"]
        assert lines[1].split() == ["spot", "nil", "nil", "0"]

    def test_a_speed_ends_the_slide_and_a_height_ends_the_move(self) -> None:
        """A speed always ends the slide (the same channel); BL-B180 gap 2:
        it only ends a move up/down when the result is above the hover
        boundary (`PROFILE.lambda_hover_kmh`, 25 km/h here) -- at or below
        it the move stands."""
        lines = _run("""
local s = new_state(0.0, 50.0)
s = flight_control.law_apply_goal(s, { hover_h = "left", hover_kmh = 10.0, hover_v_set = true,
    hover_v = "up", hover_mps = 2.0 }, LIMITS, PROFILE)
local a = flight_control.law_apply_goal(s, { ias_kmh = 20.0 }, LIMITS, PROFILE)
print(tostring(a.hover_h), a.hover_v.rate)
local c = flight_control.law_apply_goal(s, { ias_kmh = 60.0 }, LIMITS, PROFILE)
print(tostring(c.hover_h), tostring(c.hover_v), c.hover_end)
local b = flight_control.law_apply_goal(s, { alt_m = 100.0 }, LIMITS, PROFILE)
print(b.hover_h.kind, tostring(b.hover_v))
""")
        assert lines[0].split() == ["nil", "2"]
        assert lines[1].split() == ["nil", "nil", "speed"]
        assert lines[2].split() == ["move", "nil"]

    def test_a_repeated_move_down_bypasses_the_stop_once_committed_or_in_its_margin(
        self,
    ) -> None:
        """BL-B180 gap 1, U1: a repeated "move down" is his own call to go on past the 15 m
        stop, not a re-armed stop -- once the plant has already committed to it (the stop has
        begun), or he is already within the bypass margin of it (2 m here,
        `PROFILE.one_law.hover_down_bypass_margin_m`) even on a first command from there. Clear
        of both, a fresh command still gets the stop."""
        lines = _run("""
local function down(s)
    return flight_control.law_apply_goal(s, { hover_v_set = true, hover_v = "down",
        hover_mps = 2.0, hover_stop_m = 15.0 }, LIMITS, PROFILE)
end
-- Fresh, far from the stop: the stop stands.
print(down(new_state(0.0, 50.0)).hover_v.stop_m)
-- The plant already committed to the stop (however far above it that now reads): bypassed.
local committed = new_state(0.0, 50.0)
committed.hover_v = { rate = -2.0, stop_m = 15.0, committed = true }
print(tostring(down(committed).hover_v.stop_m))
-- Never committed, but already within the margin of the stop: bypassed too.
print(tostring(down(new_state(0.0, 16.0)).hover_v.stop_m))
-- Never committed, clear of the margin: the stop stands.
print(down(new_state(0.0, 20.0)).hover_v.stop_m)
""")
        assert lines[0] == "15"
        assert lines[1] == "nil"
        assert lines[2] == "nil"
        assert lines[3] == "15"

    def test_hold_and_a_resulting_speed_revert_to_the_prior_baro_reference(self) -> None:
        """BL-B180 gap 4: a move up/down started under a barometric height goal comes back to
        it, at the height actually reached, once "hold" or a resulting speed above the hover
        boundary ends it -- above the 50 m floor; under it, AGL stands (U1's own widening, no
        unwanted jump back up from near the ground)."""
        lines = _run("""
local function started_from_baro()
    local s = new_state(0.0, 20.0)
    s = flight_control.law_apply_goal(s, { alt_m = 500.0, alt_ref = "baro" }, LIMITS, PROFILE)
    s = flight_control.law_apply_goal(s, { hover_v_set = true, hover_v = "up", hover_mps = 2.0 },
        LIMITS, PROFILE)
    return s
end
local s1 = started_from_baro()
print(tostring(s1.hover_prior_alt_ref), s1.alt_goal_ref, s1.alt_goal_m)
-- Climbed to 80 m AGL (above the floor), then "hold": reverts to baro there.
s1.h_ref = 80.0
local e1 = flight_control.law_apply_goal(s1, { hover_h = "hold", hover_v_set = true,
    asl_agl_offset = 500.0 }, LIMITS, PROFILE)
print(e1.alt_goal_ref, e1.alt_goal_m, e1.hover_end, tostring(e1.hover_prior_alt_ref))
-- A resulting speed above the hover boundary, from the same height: the same reversion. A
-- move up/down in progress keeps `alt_goal_m` chasing the height actually flown every step
-- (`M.hover_vertical`'s own per-step write, not run by this harness) -- simulated directly.
s1.alt_goal_m = 80.0
local e2 = flight_control.law_apply_goal(s1, { ias_kmh = 60.0, asl_agl_offset = 500.0 },
    LIMITS, PROFILE)
print(e2.alt_goal_ref, e2.alt_goal_m, e2.hover_end)
-- Only 40 m AGL (under the 50 m floor) when "hold" ends it: stays AGL, no jump.
local s2 = started_from_baro()
s2.h_ref = 40.0
local e3 = flight_control.law_apply_goal(s2, { hover_h = "hold", hover_v_set = true,
    asl_agl_offset = 500.0 }, LIMITS, PROFILE)
print(e3.alt_goal_ref, e3.alt_goal_m, e3.hover_end)
""")
        assert lines[0].split() == ["baro", "agl", "20"]
        assert lines[1].split() == ["baro", "580", "hold", "nil"]
        assert lines[2].split() == ["baro", "580", "speed"]
        assert lines[3].split() == ["agl", "40", "hold"]
