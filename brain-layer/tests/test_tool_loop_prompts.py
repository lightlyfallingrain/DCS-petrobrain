"""Tests for `tool_loop_prompts.py`'s command-notes block, rendered from
body's brain catalogue wire shape (`{"rule", "params", "target",
"example"}`, `belief.brain_commands.BrainCatalogue.to_wire`; module
independence: this subproject never imports body-layer, so the fixtures
below are hand-written to match that shape) and the header's
`recent_contacts` rendering (D4). DCS World video game add-on."""

from __future__ import annotations

from tool_loop_prompts import (
    build_system_prompt,
    build_user_message,
    command_to_json_schema,
    native_tools,
)

_NO_TARGET_COMMAND = {
    "rule": "report_all",
    "params": [],
    "target": False,
    "example": "report",
}
_TARGET_COMMAND = {
    "rule": "follow",
    "params": [
        {
            "name": "clock",
            "type": "int",
            "required": False,
            "meaning": "forward clock hour",
            "choices": [1, 2, 12],
        }
    ],
    "target": True,
    "example": "follow <filters:follow_filters>",
}
_RANGE_COMMAND = {
    "rule": "scan_waypoint",
    "params": [
        {
            "name": "index",
            "type": "int",
            "required": True,
            "meaning": "a whole number",
            "min": 0,
            "max": 9999,
        }
    ],
    "target": False,
    "example": "scan waypoint <index:quantity> [radius <radius:distance>]",
}


def _family(hour: int) -> dict[str, object]:
    return {
        "rule": f"scan_clock_{hour}",
        "params": [],
        "target": False,
        "example": f"scan {hour} o'clock",
    }


def test_no_commands_renders_the_no_commands_sentence() -> None:
    prompt = build_system_prompt(())
    assert "You have no commands yet" in prompt
    assert "cmd_ tool directly" not in prompt


def test_commands_are_tools_not_a_text_grammar() -> None:
    """D1: the prompt names the cmd_ tools; there is no `FINAL command`
    line to write."""
    prompt = build_system_prompt((_NO_TARGET_COMMAND,))
    assert "call the matching cmd_ tool directly" in prompt
    assert "FINAL unable FIXED_COMMAND_ONLY" in prompt
    assert "FINAL command" not in prompt
    assert "report_all" not in prompt  # the rule lives in its tool


def test_command_schema_carries_choices_bounds_target_and_example() -> None:
    follow = command_to_json_schema(_TARGET_COMMAND)["function"]
    assert follow["name"] == "cmd_follow"
    assert follow["description"] == "follow <filters>"
    props = follow["parameters"]["properties"]
    assert props["clock"]["enum"] == [1, 2, 12]
    assert set(props) == {"clock", "target", "because"}
    waypoint = command_to_json_schema(_RANGE_COMMAND)["function"]
    assert waypoint["description"] == "scan waypoint <index> [radius <radius>]"
    assert waypoint["parameters"]["properties"]["index"]["maximum"] == 9999
    assert waypoint["parameters"]["required"] == ["index"]


def test_parameterless_family_is_one_tool_per_rule() -> None:
    names = [t["function"]["name"] for t in native_tools((), (_family(8), _family(9)))]
    assert names == ["cmd_scan_clock_8", "cmd_scan_clock_9"]


def test_system_prompt_and_tools_are_byte_stable_for_the_same_commands() -> None:
    """R3: both depend only on `tools`/`commands`."""
    assert build_system_prompt((_TARGET_COMMAND,)) == build_system_prompt(
        (_TARGET_COMMAND,)
    )
    assert native_tools((), (_TARGET_COMMAND,)) == native_tools((), (_TARGET_COMMAND,))


def test_user_message_renders_recent_contacts_as_offered_refs() -> None:
    """D4's header refs: a `recent_contacts` entry is rendered by its own
    handle, under a line that says it is already offered -- this is what
    lets the model name it in a final with no tool call first."""
    header = {
        "contact_counts": 1,
        "estimated_units": 1,
        "recent_contacts": [{"id": "CONTACT_5", "summary": "BMP, observed."}],
    }
    message = build_user_message("Petrovich, where is it?", header, ())
    assert "CONTACT_5: BMP, observed." in message
    assert "already offered" in message


def test_user_message_without_recent_contacts_omits_the_section() -> None:
    header = {"contact_counts": 0, "estimated_units": 0}
    message = build_user_message("Petrovich, where are we?", header, ())
    assert "Recently mentioned" not in message
    assert "CONTACT_" not in message
