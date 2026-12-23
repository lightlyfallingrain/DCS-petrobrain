"""`Export.lua`'s `MAX_WATCHED_ARGS`/`MAX_WATCHED_ARG_NUMBER` and its
Python twins (`aircraft-layer/src/schema/watched_args.py`) must stay
equal -- the bound is stated once per side (no shared import across the
Lua/Python boundary, per the plan's "no test checks the version pair
today; the comment above it says 'update both', and that is the kind of
rule that drifts"). This greps the Lua source rather than running an
interpreter, so it needs none."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from api import server
from collector.server import EXPECTED_EXPORT_VERSION
from schema.watched_args import MAX_WATCHED_ARG_NUMBER, MAX_WATCHED_ARGS

_EXPORT_LUA = Path(__file__).resolve().parent.parent / "dcs-export" / "Export.lua"
#: `AC-B12` (`plans/ac-b12-export-modules/plan.md`): `MAX_WATCHED_ARGS`/
#: `MAX_WATCHED_ARG_NUMBER` moved into `effectors.lua` with the rest of
#: the watch_args/read_args mechanism; `EXPORT_SCRIPT_VERSION` stays in
#: the loader (`Export.lua`), unaffected.
_EFFECTORS_LUA = (
    Path(__file__).resolve().parent.parent
    / "dcs-export"
    / "Petrobrain"
    / "effectors.lua"
)


def _lua_constant(path: Path, name: str) -> int:
    text = path.read_text(encoding="utf-8")
    match = re.search(rf"^local {name} = (\d+)\s*$", text, re.MULTILINE)
    assert match is not None, f"{name} not found in {path.name}"
    return int(match.group(1))


def test_max_watched_args_matches() -> None:
    assert _lua_constant(_EFFECTORS_LUA, "MAX_WATCHED_ARGS") == MAX_WATCHED_ARGS


def test_max_watched_arg_number_matches() -> None:
    assert (
        _lua_constant(_EFFECTORS_LUA, "MAX_WATCHED_ARG_NUMBER")
        == MAX_WATCHED_ARG_NUMBER
    )


def test_export_script_version_matches_collector_expectation() -> None:
    """The version pair drifted once already: BL-B104 bumped the Lua side to
    2026-10-30 and left the collector expecting 2026-10-29, so every session
    logged a VERSION MISMATCH against a correctly deployed script."""
    text = _EXPORT_LUA.read_text(encoding="utf-8")
    match = re.search(
        r'^local EXPORT_SCRIPT_VERSION = "([^"]+)"\s*$', text, re.MULTILINE
    )
    assert match is not None, "EXPORT_SCRIPT_VERSION not found in Export.lua"
    assert match.group(1) == EXPECTED_EXPORT_VERSION


_AI_PILOT_WHEEL_LUA = _EFFECTORS_LUA.parent / "ai_pilot_wheel.lua"


def _lua_line(path: Path, name: str) -> str:
    text = path.read_text(encoding="utf-8")
    match = re.search(rf"^local {name} = (.+?)\s*$", text, re.MULTILINE)
    assert match is not None, f"{name} not found in {path.name}"
    return match.group(1)


@pytest.mark.parametrize(
    ("lua_name", "python_value"),
    [
        ("AI_PILOT_GOAL_HEADING_MIN_DEG", server._AI_PILOT_GOAL_HEADING_MIN_DEG),
        ("AI_PILOT_GOAL_HEADING_MAX_DEG", server._AI_PILOT_GOAL_HEADING_MAX_DEG),
        ("AI_PILOT_GOAL_ALTITUDE_MIN_M", server._AI_PILOT_GOAL_ALTITUDE_MIN_M),
        ("AI_PILOT_GOAL_ALTITUDE_MAX_M", server._AI_PILOT_GOAL_ALTITUDE_MAX_M),
        ("AI_PILOT_GOAL_SPEED_MIN_KMH", server._AI_PILOT_GOAL_SPEED_MIN_KMH),
        ("AI_PILOT_GOAL_SPEED_MAX_KMH", server._AI_PILOT_GOAL_SPEED_MAX_KMH),
    ],
)
def test_ai_pilot_goal_bounds_match(lua_name: str, python_value: float) -> None:
    """`AC-B14`: the goal message is bounded on both sides of the wire."""
    assert float(_lua_line(_AI_PILOT_WHEEL_LUA, lua_name)) == python_value


@pytest.mark.parametrize(
    ("lua_name", "python_values"),
    [
        ("AI_PILOT_GOAL_VALID_PARAMS", server._AI_PILOT_GOAL_VALID_PARAMS),
        (
            "AI_PILOT_GOAL_VALID_ALTITUDE_REFS",
            server._AI_PILOT_GOAL_VALID_ALTITUDE_REFS,
        ),
        (
            "AI_PILOT_GOAL_VALID_HVRT_DIRECTIONS",
            server._AI_PILOT_GOAL_VALID_HVRT_DIRECTIONS,
        ),
        ("AI_PILOT_GOAL_VALID_HVRT_STEPS", server._AI_PILOT_GOAL_VALID_HVRT_STEPS),
        ("AI_PILOT_GOAL_VALID_CBTM_ACTIONS", server._AI_PILOT_GOAL_VALID_CBTM_ACTIONS),
    ],
)
def test_ai_pilot_goal_vocabularies_match(
    lua_name: str, python_values: tuple[str, ...]
) -> None:
    keys = re.findall(r"(\w+) = true", _lua_line(_AI_PILOT_WHEEL_LUA, lua_name))
    assert set(keys) == set(python_values)
