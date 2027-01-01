"""The Lua `vec` global (BL-B189), run through the real sandbox."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from perception.source import OwnshipState
from rules.actions import ACTION_NAMESPACES, ActionContext
from rules.engine import RuleSet, run_rule
from rules.sandbox import RuleSandbox


def _state(t: float, x: float, z: float, alt: float, **kw: float) -> OwnshipState:
    return OwnshipState(
        t_sim=t,
        x=x,
        z=z,
        alt_m=alt,
        heading_true_deg=kw.get("heading", 0.0),
        pitch_deg=kw.get("pitch", 0.0),
        bank_deg=kw.get("bank", 0.0),
    )


def _run(
    tmp_path: Path,
    body: str,
    *,
    now: OwnshipState | None = None,
    before: OwnshipState | None = None,
    expect_error: bool = False,
) -> list[str]:
    console = CrewConsole(store=ContactStore())
    console.output = io.StringIO()
    ctx = ActionContext(
        console=console,
        ownship_pair=lambda: (before, now),
    )
    sandbox = RuleSandbox()
    (tmp_path / "r.lua").write_text(
        f'when.speech("probe", "x", "always", function(s)\n{body}\nend)\n',
        encoding="utf-8",
    )
    rule_set = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx)
    assert rule_set.failures == ()
    outcome = run_rule(rule_set, "probe", None, sandbox)
    assert outcome.error is expect_error, outcome.lines
    return outcome.lines


def _nums(lines: list[str]) -> list[float]:
    return [float(v) for v in lines[0].split(",")]


_SAY = 'say(string.format("%.6f,%.6f,%.6f", v.x, v.y, v.z))'


def test_between_uses_coord_difference_and_height(tmp_path: Path) -> None:
    lines = _run(
        tmp_path,
        "local v = vec.between(coord.dcs(100, 200), coord.dcs(130, 160), 7)\n" + _SAY,
    )
    assert _nums(lines) == [30, 7, -40]


@pytest.mark.parametrize(
    ("bearing", "expected"),
    [(0, (10, 0, 0)), (90, (0, 0, 10)), (180, (-10, 0, 0)), (270, (0, 0, -10))],
)
def test_from_bearing_is_true_clockwise_from_north(
    tmp_path: Path, bearing: int, expected: tuple[float, float, float]
) -> None:
    lines = _run(tmp_path, f"local v = vec.from_bearing({bearing}, 10)\n" + _SAY)
    assert _nums(lines) == pytest.approx(expected, abs=1e-9)


def test_from_bearing_altitude(tmp_path: Path) -> None:
    lines = _run(tmp_path, "local v = vec.from_bearing(0, 10, -3)\n" + _SAY)
    assert _nums(lines)[1] == -3


def test_arithmetic(tmp_path: Path) -> None:
    lines = _run(
        tmp_path,
        "local a, b = vec.new(1, 2, 3), vec.new(4, 5, 6)\n"
        "local s, d, k = a:add(b), b:sub(a), a:scale(2)\n"
        'say(s.x .. "," .. s.y .. "," .. s.z)\n'
        'say(d.x .. "," .. d.y .. "," .. d.z)\n'
        'say(k.x .. "," .. k.y .. "," .. k.z)\n'
        "say(a:dot(b))\n"
        "say(vec.new(3, 4, 12):length())\n"
        "say(vec.new(3, 9, 4):horizontal_length())\n"
        "local n = vec.new(0, 0, 5):normalize()\n"
        'say(n.x .. "," .. n.y .. "," .. n.z)',
    )
    assert lines == [
        "5.0,7.0,9.0",
        "3.0,3.0,3.0",
        "2.0,4.0,6.0",
        "32.0",
        "13.0",
        "5.0",
        "0.0,0.0,1.0",
    ]


@pytest.mark.parametrize(
    ("a_bearing", "b_bearing", "expected"),
    [
        (0, 90, 90),  # clockwise
        (90, 0, -90),  # counter-clockwise
        (350, 10, 20),  # wraps through north
        (10, 350, -20),
        (0, 180, 180),  # (-180, 180] keeps +180
        (180, 0, 180),
        (270, 90, 180),
    ],
)
def test_angle_to_horizontal_sign_and_wrap(
    tmp_path: Path, a_bearing: int, b_bearing: int, expected: float
) -> None:
    lines = _run(
        tmp_path,
        f"local a, b = vec.from_bearing({a_bearing}, 5), vec.from_bearing({b_bearing}, 9)\n"
        "local h, v = a:angle_to(b)\n"
        'say(h .. "," .. v)',
    )
    h, v = _nums(lines)
    assert h == pytest.approx(expected)
    assert v == pytest.approx(0)


def test_angle_to_vertical(tmp_path: Path) -> None:
    lines = _run(
        tmp_path,
        "local a, b = vec.new(10, 0, 0), vec.new(10, 10, 0)\n"
        "local h, v = a:angle_to(b)\n"
        "local _, down = b:angle_to(a)\n"
        'say(h .. "," .. v .. "," .. down)',
    )
    h, up, down = _nums(lines)
    assert (h, up, down) == pytest.approx((0, 45, -45))


def test_angle_to_straight_up_has_no_horizontal(tmp_path: Path) -> None:
    lines = _run(
        tmp_path,
        "local h, v = vec.new(10, 0, 0):angle_to(vec.new(0, 5, 0))\n"
        'say(tostring(h) .. "," .. v)',
    )
    assert lines == ["nil,90.0"]


def test_boresight_level_and_pitched_ignores_bank(tmp_path: Path) -> None:
    body = "local v = vec.boresight()\n" + _SAY
    east = _run(tmp_path, body, now=_state(1, 0, 0, 0, heading=90, bank=40))
    assert _nums(east) == pytest.approx((0, 0, 1), abs=1e-9)
    up = _run(tmp_path, body, now=_state(1, 0, 0, 0, heading=0, pitch=30))
    assert _nums(up) == pytest.approx((0.8660254, 0.5, 0), abs=1e-6)


def test_boresight_nil_before_first_snapshot(tmp_path: Path) -> None:
    assert _run(tmp_path, "say(tostring(vec.boresight()))") == ["nil"]


def test_speed_is_latest_delta(tmp_path: Path) -> None:
    lines = _run(
        tmp_path,
        "local v = vec.speed()\n" + _SAY,
        now=_state(11, 130, 160, 53),
        before=_state(10, 100, 200, 50),
    )
    assert _nums(lines) == [30, 3, -40]


def test_speed_nil_with_one_snapshot(tmp_path: Path) -> None:
    lines = _run(tmp_path, "say(tostring(vec.speed()))", now=_state(11, 1, 1, 1))
    assert lines == ["nil"]


def test_turning_speed_direction_follows_latest_step(tmp_path: Path) -> None:
    lines = _run(
        tmp_path,
        "local h = vec.speed():angle_to(vec.from_bearing(90, 1))\nsay(h)",
        now=_state(2, 20, 10, 0),
        before=_state(1, 20, 0, 0),  # now moving east
    )
    assert float(lines[0]) == pytest.approx(0)


@pytest.mark.parametrize(
    "expr",
    [
        "vec.new(0/0, 0, 0)",
        "vec.new(math.huge, 0, 0)",
        "vec.new(1, 2)",
        "vec.from_bearing(0, 1/0)",
        "vec.from_bearing(0/0, 5)",
        "vec.new(0, 0, 0):normalize()",
        "vec.new(1, 0, 0):add(3)",
        "vec.new(1, 0, 0):scale('x')",
        "vec.new(1, 0, 0):angle_to(vec.new(0, 0, 0))",
        "vec.between(1, 2)",
        "vec.new(1e308, 0, 0):scale(10)",
    ],
)
def test_bad_input_fails_loud(tmp_path: Path, expr: str) -> None:
    _run(tmp_path, f"local _ = {expr}", expect_error=True)


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        ("vec.new(4000000000, 0, 0):length()", 4e9),
        ("vec.new(3000000000, 4000000000, 0):length()", 5e9),
        ("vec.new(1e200, 0, 0):normalize().x", 1.0),
        ("vec.new(1e-200, 0, 0):normalize().x", 1.0),
        ("vec.new(1e200, 1e200, 0):length()", 2**0.5 * 1e200),
        ("vec.new(4000000000, 0, 3000000000):horizontal_length()", 5e9),
    ],
)
def test_magnitudes_survive_large_and_tiny_components(
    tmp_path: Path, expr: str, expected: float
) -> None:
    lines = _run(tmp_path, f"say({expr})")
    assert float(lines[0]) == pytest.approx(expected)


@pytest.mark.parametrize(("pitch", "up"), [(90, 90), (-90, -90)])
def test_vertical_boresight_has_no_horizontal_angle(
    tmp_path: Path, pitch: int, up: int
) -> None:
    lines = _run(
        tmp_path,
        "local h, v = vec.new(1, 0, 0):angle_to(vec.boresight())\n"
        'say(tostring(h) .. "," .. v)',
        now=_state(1, 0, 0, 0, heading=90, pitch=pitch),
    )
    assert lines == [f"nil,{float(up)}"]
