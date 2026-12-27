"""Tests for `command_check.command_error` (plan D5): brain-layer's
pre-check of a `FINAL command` against the catalogue body sent. DCS World
video game add-on."""

from __future__ import annotations

from typing import Any

from command_check import command_error

_FOLLOW: dict[str, Any] = {
    "rule": "follow",
    "params": [
        {"name": "clock", "type": "int", "required": False, "choices": [1, 2]},
        {"name": "descriptor", "type": "word", "required": False, "choices": ["sam"]},
    ],
    "target": True,
    "example": "follow",
}
_STEP: dict[str, Any] = {
    "rule": "step",
    "params": [
        {"name": "direction", "type": "word", "required": True, "choices": ["left"]},
        {"name": "count", "type": "int", "required": False, "min": 1, "max": 9},
    ],
    "target": False,
    "example": "step",
}
_COMMANDS = (_FOLLOW, _STEP)


def _final(
    token: str, slots: dict[str, Any], target: str | None = None
) -> dict[str, Any]:
    return {"kind": "command", "token": token, "slots": slots, "target": target}


def test_valid_commands_pass() -> None:
    assert command_error(_final("follow", {"clock": 2}), _COMMANDS) is None
    assert command_error(_final("follow", {}, target="CONTACT_1"), _COMMANDS) is None
    assert (
        command_error(_final("step", {"direction": "left", "count": 2}), _COMMANDS)
        is None
    )


def test_unknown_rule_is_left_to_body() -> None:
    assert command_error(_final("launch", {}), _COMMANDS) is None


def test_parameter_errors_are_named() -> None:
    assert "no parameter" in str(
        command_error(_final("follow", {"hour": 2}), _COMMANDS)
    )
    assert "not an allowed value" in str(
        command_error(_final("follow", {"clock": 6}), _COMMANDS)
    )
    assert "not an allowed value" in str(
        command_error(_final("step", {"direction": "left", "count": 0}), _COMMANDS)
    )
    assert "needs direction" in str(command_error(_final("step", {}), _COMMANDS))


def test_bool_is_not_an_int() -> None:
    assert (
        command_error(_final("step", {"direction": "left", "count": True}), _COMMANDS)
        is not None
    )


def test_target_rules() -> None:
    assert "takes no target" in str(
        command_error(_final("step", {"direction": "left"}, target="C"), _COMMANDS)
    )
    assert "target only" in str(
        command_error(_final("follow", {"clock": 1}, target="C"), _COMMANDS)
    )


def test_one_where_only() -> None:
    report = {
        "rule": "report",
        "params": [
            {"name": "clock", "type": "int", "required": False, "choices": [2]},
            {
                "name": "relative",
                "type": "word",
                "required": False,
                "choices": ["left"],
            },
        ],
        "target": False,
        "example": "report",
    }
    assert "only one" in str(
        command_error(_final("report", {"clock": 2, "relative": "left"}), (report,))
    )
