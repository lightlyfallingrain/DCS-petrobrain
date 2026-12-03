"""BL-B150 simple break (2026-12-03, `plans/flight-lift-vector/plan.md`, "BL-B150 -- simple break").

Petrobrain is a hobby add-on for the DCS World video game; the Mi-24P, its controls and its flight
law are simulated. Real-Lua toy-plant tests, shipped profile unless a test says otherwise.

A break is three ordinary goals set at once (heading, the height he has now, at least 200 km/h)
flown by the ordinary law, with 40 degrees of bank and a faster roll-in. The module-level half (the
desired state, the applied stamps, the unpark) is in `test_flight_control_lua.py`.
"""

from __future__ import annotations

import pytest
import test_flight_control_law as law

#: The plant's bank costs lift: at the bank, a level aircraft with no added lift falls at
#: `G (1 - cos bank)`, 2.3 m/s^2 at 40 degrees (the plan's section 5). `_S12_PLANT_LUA` models no
#: such cost, so without this the collective has nothing to do in a turn. `brk(heading, rate)`
#: gives the break the way `apply_desired_changes_to_law` does. Coupled: holding pitch needs stick
#: against collective, as the lowest figure of the reference flights (0.25 per unit).
_PLANT = """
P.stick_per_uc = __CPL__
local function bank_cost(measured)
    P.extra_w = -G * (1.0 - math.cos(math.rad(measured.bank_deg))) * P.tau_w
end
local function brk(state, heading_deg, rate)
    return flight_control.law_apply_goal(state, flight_control.law_break_goal(state,
        { heading_deg = heading_deg, turn_rate_deg_s = rate }, LIMITS, PROFILE), LIMITS, PROFILE)
end
"""


def _plant(coupling: float = -0.25) -> str:
    return _PLANT.replace("__CPL__", str(coupling))


#: A 90 degree break from settled level flight at `__V__` km/h and `__H__` m, 40 s. Prints: the
#: height it was called at, the lowest and highest since; the largest fraction of the live 40
#: degree turn rate the reference reached; the collective at the call and the lowest in the first
#: 2 s; its largest rise, per second, as flown and as asked; when the break ended.
_LEVEL = """
local state, measured = new_flight(__V__, __H__)
for i = 1, 30 * 10 do state = fly_step(state, measured) end
local h0, uc0 = measured.h_m, state.u_c
state = brk(state, __HEADING__, __RATE__)
local lo, hi, frac, uc_min, up, ask, t_end = 1e9, -1e9, 0.0, 9.0, 0.0, 0.0, -1.0
for i = 1, 30 * 40 do
    bank_cost(measured)
    local prev = state.u_c
    local cap = flight_control.law_turn_rate_at_bank(PROFILE.break_max_bank_deg, measured.v_t_mps)
    state = fly_step(state, measured)
    lo, hi = math.min(lo, measured.h_m), math.max(hi, measured.h_m)
    if state.rate_override_deg_s ~= nil then
        frac = math.max(frac, math.abs(state.r_ref) / cap)
        up = math.max(up, (state.u_c - prev) / DT)
        ask = math.max(ask, state.dbg_u_c_rate_want)
        t_end = i * DT
    end
    if i <= 60 then uc_min = math.min(uc_min, state.u_c) end
end
print(h0, lo, hi, frac, uc0, uc_min, up, ask, t_end)
"""


def _level(kmh: float, side: str, h_m: float = 300.0) -> list[float]:
    body = (
        _LEVEL.replace("__V__", str(kmh))
        .replace("__H__", str(h_m))
        .replace("__HEADING__", "270.0" if side == "left" else "90.0")
        .replace("__RATE__", "-40.0" if side == "left" else "40.0")
    )
    return [float(x) for x in law._s12_run(_plant() + body)[0].split()]


@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("kmh", [150.0, 200.0, 250.0])
def test_a_break_is_a_level_turn(kmh: float, side: str) -> None:
    """Height within the user's 10 % of where it was called (measured: -15/+13 m at 150, where he
    accelerates too, +-5 m at 200 and 250), the 40 degree turn rate reached, and the collective not
    lowered at the roll-in (the old break lowered it by up to 0.55)."""
    h0, lo, hi, frac, uc0, uc_min, _up, _ask, t_end = _level(kmh, side)
    assert lo >= 0.9 * h0 and hi <= 1.1 * h0, (h0, lo, hi)
    assert frac >= 0.98, frac
    assert uc_min >= uc0 - 0.02, (uc0, uc_min)
    assert 0.0 < t_end < 16.0, t_end


@pytest.mark.parametrize("kmh", [150.0, 250.0])
def test_a_right_break_is_the_mirror_of_a_left_one(kmh: float) -> None:
    left, right = _level(kmh, "left"), _level(kmh, "right")
    assert left == pytest.approx(right, abs=0.02)


def test_the_collective_raise_at_250_is_the_routine_one() -> None:
    """A pin, not a limiter: the collective rises slower than the pilot's own hand raise at 285
    km/h (0.66 /s). Measured: 0.09 /s flown, 0.10 /s asked (the plan expected about 0.3)."""
    *_, up, ask, _t = _level(250.0, "left")
    assert up < 0.6, up
    assert ask < 0.6, ask


#: A 180 degree break at 150 km/h (accelerating); from t = 3 s the rotor RPM is low for 1 s, so a
#: rank-1 guard holds the collective (a shortage well below its stop). Prints, at the first
#: shortage step: the bank target the step before and on it, the height error as a fraction, the
#: allowed acceleration and the one being flown; then the lowest height and the height at 40 s,
#: over the entry height.
_SHORT = """
local state, measured = new_flight(150.0, 300.0)
for i = 1, 30 * 10 do state = fly_step(state, measured) end
local h0 = measured.h_m
state = brk(state, 180.0, 40.0)
local lo, seen = 1e9, nil
for i = 1, 30 * 40 do
    bank_cost(measured)
    measured.rotor_rpm_pct = (i > 90 and i <= 120) and 87.0 or 100.0
    local before = state.phi_d
    state = fly_step(state, measured)
    lo = math.min(lo, measured.h_m)
    if state.dbg_shortfall > 0.0 and seen == nil then
        seen = { i, before, state.phi_d, math.abs(measured.h_m - h0) / h0, state.dbg_accel_scale, state.dv_ref }
    end
end
print(seen[1], seen[2], seen[3], seen[4], seen[5], seen[6], lo / h0, measured.h_m / h0)
"""


def test_the_bank_gives_first() -> None:
    """User, 2026-12-03: "If not able to maintain, bank gives first." The bank target drops on the
    first step the collective cannot rise as asked, before the height is 10 % off and with the
    acceleration still whole; the height is back within 10 % at the end."""
    lines = law._s12_run(_plant() + _SHORT)
    step, before, after, h_err, accel, dv_ref, lowest, end = (
        float(x) for x in lines[0].split()
    )
    assert step == 91.0
    assert abs(before) > 35.0, before
    assert abs(after) < 0.5 * abs(before), (before, after)
    assert h_err < 0.1, h_err
    assert accel == 1.0 and dv_ref > 0.5, (accel, dv_ref)
    assert lowest > 0.9, lowest
    assert abs(end - 1.0) < 0.1, end


@pytest.mark.parametrize(
    "kmh",
    [
        pytest.param(
            150.0,
            marks=pytest.mark.xfail(
                strict=True,
                reason=(
                    "47.31 m: 0.19 m through the 47.5 m line. Most of the dip is the ordinary "
                    "150 -> 200 acceleration (49.15 m from 60 m with no turn at all in this "
                    "plant). Inside the user's 10 % for the floor (45 m). BL-B150 simple break, "
                    "implementation note."
                ),
            ),
        ),
        200.0,
    ],
)
def test_a_break_at_60_m_stays_above_the_ordinary_floor_line(kmh: float) -> None:
    """No floor of its own: the 50 m floor with its 5 % dip line (47.5 m) is the one every command
    has. Measured lowest: 55.7 m at 200 km/h, 47.3 m at 150."""
    _h0, lo, *_ = _level(kmh, "left", h_m=60.0)
    assert lo >= 47.5, lo


def test_a_break_at_60_m_dips_inside_ten_percent_of_the_floor() -> None:
    """The user's own figure for the floor, "10% also for the floor, temporarily" (45 m)."""
    for kmh in (150.0, 200.0):
        _h0, lo, *_ = _level(kmh, "left", h_m=60.0)
        assert lo >= 45.0, (kmh, lo)


#: One fresh state at 200 km/h, 100 m, floor 50; `__SETUP__` shapes it. Prints the parts of a
#: break's goal as `law_break_goal` fills them.
def _goal(setup: str, goal: str = "heading_deg = 90.0, turn_rate_deg_s = 40.0") -> str:
    return law._s12_run(f"""
local state, measured = new_flight(200.0, 100.0)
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

    def test_from_a_climb_the_height_is_the_reference_and_the_reference_does_not_step(
        self,
    ) -> None:
        """Called mid-climb the height goal is the height reference, and neither applying it nor
        the next law step moves the reference by more than the climb would have."""
        lines = law._s12_run(
            _plant()
            + """
local state, measured = new_flight(200.0, 100.0)
state = flight_control.law_apply_goal(state, { alt_m = 400.0, alt_ref = "agl" }, LIMITS, PROFILE)
for i = 1, 30 * 8 do state = fly_step(state, measured) end
local w0, h_ref0 = state.w_ref, state.h_ref
state = brk(state, 90.0, 40.0)
local h_ref1, goal = state.h_ref, state.alt_goal_m
state = fly_step(state, measured)
print(w0, h_ref0, h_ref1, goal, state.h_ref, tostring(state.climb_commanded))
"""
        )
        w0, before, applied, goal, after, climbing = lines[0].split()
        assert float(w0) > 3.0, "not climbing: the case tests nothing"
        assert float(applied) == float(before) == float(goal)
        assert abs(float(after) - float(before)) <= float(w0) / 30.0 + 1e-9
        assert climbing == "false"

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

    @pytest.mark.parametrize(
        "bad",
        ["0/0", "1/0", "-1/0"],
    )
    @pytest.mark.parametrize("exe", ["luajit", "lua5.5"])
    def test_a_non_finite_input_leaves_the_part_out(
        self, bad: str, exe: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Under LuaJIT and PUC Lua: LuaJIT's `math.max` hides a NaN the DCS Lua would pass on."""
        monkeypatch.setattr(law, "_EXEC_TOOLS", (exe,))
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


def test_after_the_break_the_goals_stand() -> None:
    """U62 (user, 2026-12-03: "U62 - yes."): from 150 km/h he rolls out on the heading, holds the
    entry height and goes on to 200 after the turn. No state field is named `break_*`."""
    lines = law._s12_run(
        _plant()
        + """
local state, measured = new_flight(150.0, 300.0)
for i = 1, 30 * 10 do state = fly_step(state, measured) end
local h0 = measured.h_m
state = brk(state, 90.0, 40.0)
local named, v_end = 0, nil
for i = 1, 30 * 60 do
    bank_cost(measured)
    state = fly_step(state, measured)
    for k in pairs(state) do if tostring(k):find("break", 1, true) then named = named + 1 end end
    if state.rate_override_deg_s == nil and v_end == nil then v_end = measured.ias_mps * 3.6 end
end
print(named, v_end, state.alt_goal_m - h0, state.speed_goal_mps * 3.6, measured.h_m - h0,
    measured.ias_mps * 3.6, measured.psi_deg)
"""
    )
    named, v_end, alt, speed, dh, v, psi = (float(x) for x in lines[0].split())
    assert named == 0
    assert 150.0 < v_end < 195.0, v_end
    assert abs(alt) < 1.0 and abs(speed - 200.0) < 1e-6
    assert abs(dh) < 15.0 and abs(v - 200.0) < 4.0 and abs(psi - 90.0) < 2.0


def test_a_speed_or_height_during_the_break_is_flown_at_once() -> None:
    lines = law._s12_run(
        _plant()
        + """
local state, measured = new_flight(200.0, 300.0)
state = brk(state, 180.0, 40.0)
for i = 1, 30 * 4 do state = fly_step(state, measured) end
state = flight_control.law_apply_goal(state, { ias_kmh = 250.0, alt_m = 400.0, alt_ref = "agl" }, LIMITS, PROFILE)
state = fly_step(state, measured)
local dv, w = state.dv_ref, state.w_ref
for i = 1, 30 * 2 do state = fly_step(state, measured) end
print(tostring(state.rate_override_deg_s), state.dv_ref - dv, state.w_ref - w)
"""
    )
    override, dv, w = lines[0].split()
    assert override == "40" or float(override) == 40.0
    assert float(dv) > 0.2 and float(w) > 0.5


def test_terrain_protection_in_a_break_is_the_ordinary_one() -> None:
    """Over a ridge, every step of the break is also taken with the turn rate
    removed (an ordinary turn from the same state): the vertical reference, the demand and the
    protective flags are the same, bit for bit."""
    lines = law._s12_run(
        law._S12_COUNTER_OFF_LUA
        + _plant(0.0)
        + """
P.ground_fn = function(x) return math.min(math.max(x - 600.0, 0.0) * 0.7, 100.0) end
local state, measured = new_flight(217.0, 120.0, 0.25)
state = brk(state, 180.0, 40.0)
local bound, differ = 0, 0
for i = 1, 30 * 20 do
    bank_cost(measured)
    if state.rate_override_deg_s == nil then break end
    local plain = {}
    for k, v in pairs(state) do plain[k] = v end
    plain.rate_override_deg_s = nil
    local other = flight_control.law_update(plain, DT, measured, LIMITS, PROFILE)
    state = fly_step(state, measured)
    if state.terrain_binding then bound = bound + 1 end
    for _, k in ipairs({ "w_ref", "h_ref", "w_tf", "dbg_a_u_d", "terrain_binding", "floor_binding",
        "dbg_routine_v", "v_ref" }) do
        if state[k] ~= other[k] then differ = differ + 1 end
    end
end
print(bound, differ)
"""
    )
    bound, differ = (int(x) for x in lines[0].split())
    assert bound > 100, bound
    assert differ == 0, differ
