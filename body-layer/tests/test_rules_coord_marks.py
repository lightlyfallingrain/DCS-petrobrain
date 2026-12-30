"""The Lua coordinate type and `mark.add`/`mark.get`/`mark.count`, run
through the real sandbox."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from dcs_coords import dcs_to_wgs84
from dcs_coords.mgrs import wgs84_to_mgrs
from dcs_coords.snail import dcs_to_snail
from mission_memory.mark_geometry import translate_grid
from rules.actions import ACTION_NAMESPACES, ActionContext, MarkActionOps
from rules.engine import RuleSet, run_rule
from rules.sandbox import RuleSandbox

#: A point inside the Caucasus theatre (near Batumi).
_X, _Z = -356_000, 618_000


def _console() -> CrewConsole:
    console = CrewConsole(store=ContactStore())
    console.output = io.StringIO()
    return console


class _FakeMarks:
    """In-memory stand-in for `body._mark_ops_fn`'s add/get/count."""

    def __init__(self) -> None:
        self.marks: dict[int, dict[str, object]] = {}

    def add(self, x: int, z: int, label: str | None) -> dict[str, object]:
        index = len(self.marks) + 1
        self.marks[index] = {
            "ok": True,
            "found": True,
            "index": index,
            "x": float(x),
            "z": float(z),
            "altitude": None,
            "label": label,
            "anchor": "rule",
        }
        return {"ok": True, "index": index}

    def get(self, index: int) -> dict[str, object]:
        return self.marks.get(index, {"ok": True, "found": False})

    def count(self) -> dict[str, object]:
        return {"ok": True, "count": len(self.marks)}

    def ops(self) -> MarkActionOps:
        def unused(*_args: object) -> dict[str, object]:
            return {"ok": False, "reason": "NOT_READY"}

        return MarkActionOps(
            here=unused,
            target=unused,
            target_referent=unused,
            exists=unused,
            from_mark=unused,
            from_waypoint=unused,
            snail=unused,
            fly_to=unused,
            add=self.add,
            get=self.get,
            count=self.count,
        )


def _run(
    tmp_path: Path,
    body: str,
    *,
    marks: _FakeMarks | None = None,
    expect_error: bool = False,
) -> list[str]:
    ctx = ActionContext(
        console=_console(),
        mark_ops=(marks or _FakeMarks()).ops(),
        theatre=lambda: "Caucasus",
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


def test_coord_getters(tmp_path: Path) -> None:
    lines = _run(
        tmp_path,
        f"local c = coord.dcs({_X}, {_Z})\n"
        "local x, z = c:dcs()\n"
        "local lat, lon = c:latlon()\n"
        'say(x .. "," .. z)\n'
        'say(string.format("%.5f,%.5f", lat, lon))\n'
        "say(c:mgrs())\n"
        "say(c:snail(3))",
    )
    lat, lon = dcs_to_wgs84("Caucasus", _X, _Z)
    assert lines == [
        f"{_X},{_Z}",
        f"{lat:.5f},{lon:.5f}",
        wgs84_to_mgrs(lat, lon),
        dcs_to_snail("Caucasus", _X, _Z, 3),
    ]


def test_mark_add_get_count(tmp_path: Path) -> None:
    marks = _FakeMarks()
    lines = _run(
        tmp_path,
        f'local r = mark.add(coord.dcs({_X + 0.4}, {_Z - 0.4}), "bridge")\n'
        "local m = mark.get(r.index)\n"
        "local x, z = m.coord:dcs()\n"
        'say(m.index .. " " .. x .. " " .. z .. " " .. m.label .. " " .. m.anchor)\n'
        "say(tostring(m.altitude))\n"
        "say(tostring(mark.get(99)))\n"
        "say(tostring(mark.count()))\n"
        "say(m.coord:mgrs())",
        marks=marks,
    )
    lat, lon = dcs_to_wgs84("Caucasus", _X, _Z)
    assert lines == [
        f"1 {_X}.0 {_Z}.0 bridge rule",
        "nil",
        "nil",
        "1",
        wgs84_to_mgrs(lat, lon),
    ]


def test_mark_get_carries_the_altitude_once_known(tmp_path: Path) -> None:
    marks = _FakeMarks()
    marks.add(_X, _Z, None)
    marks.marks[1]["altitude"] = 312.5
    lines = _run(tmp_path, "say(tostring(mark.get(1).altitude))", marks=marks)
    assert lines == ["312.5"]


def test_mark_add_refuses_a_bare_table(tmp_path: Path) -> None:
    ctx = ActionContext(
        console=_console(), mark_ops=_FakeMarks().ops(), theatre=lambda: "Caucasus"
    )
    sandbox = RuleSandbox()
    (tmp_path / "r.lua").write_text(
        'when.speech("probe", "x", "always", function(s)\n'
        "mark.add({ x = 1, z = 2 })\nend)\n",
        encoding="utf-8",
    )
    rule_set = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx)
    assert run_rule(rule_set, "probe", None, sandbox).error is True


def test_coord_conversions_without_a_theatre_are_unable(tmp_path: Path) -> None:
    ctx = ActionContext(console=_console(), theatre=lambda: None)
    sandbox = RuleSandbox()
    (tmp_path / "r.lua").write_text(
        'when.speech("probe", "x", "always", function(s)\n'
        "say(coord.dcs(1, 2):mgrs())\nend)\n",
        encoding="utf-8",
    )
    rule_set = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx)
    outcome = run_rule(rule_set, "probe", None, sandbox)
    assert outcome.error is False
    assert outcome.lines == ["Unable, not ready."]


def test_snail_depth_out_of_range_is_a_rule_error(tmp_path: Path) -> None:
    ctx = ActionContext(console=_console(), theatre=lambda: "Caucasus")
    sandbox = RuleSandbox()
    (tmp_path / "r.lua").write_text(
        'when.speech("probe", "x", "always", function(s)\n'
        f"say(coord.dcs({_X}, {_Z}):snail(11))\nend)\n",
        encoding="utf-8",
    )
    rule_set = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx)
    assert run_rule(rule_set, "probe", None, sandbox).error is True


def test_coord_constructors_from_every_system_land_on_the_same_point(
    tmp_path: Path,
) -> None:
    lat, lon = dcs_to_wgs84("Caucasus", _X, _Z)
    mgrs = wgs84_to_mgrs(lat, lon)
    lines = _run(
        tmp_path,
        f"local a = coord.latlon({lat!r}, {lon!r})\n"
        f'local b = coord.mgrs("{mgrs}")\n'
        "local ax, az = a:dcs()\n"
        "local bx, bz = b:dcs()\n"
        'say(string.format("%.0f %.0f", ax, az))\n'
        'say(string.format("%.0f %.0f", bx, bz))\n'
        "say(b:mgrs())",
    )
    assert lines[0] == f"{_X} {_Z}"
    # MGRS is 1 m cells: the round trip lands within a metre.
    bx, bz = (int(v) for v in lines[1].split())
    assert abs(bx - _X) <= 1 and abs(bz - _Z) <= 1
    assert lines[2] == mgrs


def test_coord_snail_constructor_round_trips(tmp_path: Path) -> None:
    ref = dcs_to_snail("Caucasus", _X, _Z, 3)
    lines = _run(tmp_path, f'say(coord.snail("{ref}"):snail(3))')
    assert lines == [ref]


def test_coord_from_a_malformed_reference_is_unable(tmp_path: Path) -> None:
    lines = _run(tmp_path, 'say(coord.mgrs("not a grid"):mgrs())')
    assert lines == ["Unable, not on this map."]
    lines = _run(tmp_path, 'say(coord.snail("CU 5-8-2"):mgrs())')
    assert lines == ["Unable, not on this map."]


def test_coord_latlon_out_of_range_is_a_rule_error(tmp_path: Path) -> None:
    ctx = ActionContext(console=_console(), theatre=lambda: "Caucasus")
    sandbox = RuleSandbox()
    (tmp_path / "r.lua").write_text(
        'when.speech("probe", "x", "always", function(s)\ncoord.latlon(95, 10)\nend)\n',
        encoding="utf-8",
    )
    rule_set = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx)
    assert run_rule(rule_set, "probe", None, sandbox).error is True


def test_coord_translate_returns_an_offset_without_mutating_or_marking(
    tmp_path: Path,
) -> None:
    x, z = _X + 0.25, _Z + 0.5
    lines = _run(
        tmp_path,
        f"local before = coord.dcs({x}, {z})\n"
        "local after = before:translate(90, 2000)\n"
        'say(string.format("%.9f,%.9f", before:dcs()))\n'
        'say(string.format("%.9f,%.9f", after:dcs()))\n'
        "say(tostring(mark.count()))",
    )
    expected = translate_grid(x, z, 90, 2000, "Caucasus")
    assert expected is not None
    assert tuple(map(float, lines[0].split(","))) == (x, z)
    assert tuple(map(float, lines[1].split(","))) == pytest.approx(
        expected, abs=1e-8, rel=0
    )
    assert lines[2] == "0"


@pytest.mark.parametrize(
    "expression",
    [
        "coord.dcs(0, 0):translate(360, 2000)",
        "coord.dcs(0, 0):translate(90, 1000001)",
        'mark.add(coord.dcs(0, 0), nil, "target")',
        'mark.add(coord.dcs(math.huge, 0), nil, "offset")',
        "flight.fly_to({ x = 1, z = 2 })",
        "flight.fly_to(coord.dcs(math.huge, 0))",
    ],
)
def test_coordinate_actions_reject_invalid_arguments(
    tmp_path: Path, expression: str
) -> None:
    assert _run(tmp_path, expression, expect_error=True) == []
