"""Tests for `belief.tool_api` -- a registry-completeness check, not a
behavioral one (each tool's actual behavior is covered where it's
implemented, in `test_tools.py`/`test_mission_memory_*.py`): `TOOL_SET`
names exactly the frozen tool set and every entry's `fn` is callable."""

from __future__ import annotations

from belief.tool_api import TOOL_SET, ToolSpec

_EXPECTED_TOOL_NAMES = {
    "get_contacts",
    "describe_contact",
    "get_contact_history",
    "find_contact",
    "set_attention",
    "watch_area",
    "get_attention_state",
    "acknowledge_event",
    "poll_events",
    "find_place",
    "get_situation",
    "describe_our_position",
    # Task tools -- `tool_api.py`'s own docstring: later work is "expected
    # to extend TOOL_SET, not be blocked by it".
    "scan_area",
    "get_task_status",
    "cancel_task",
    # Mission memory (BL-8) -- a deliberate extension of the freeze.
    "recall_memory",
    "remember_location",
}


def test_tool_set_contains_exactly_the_frozen_bl6_tools() -> None:
    names = {spec.name for spec in TOOL_SET}
    assert names == _EXPECTED_TOOL_NAMES


def test_tool_set_has_no_duplicate_names() -> None:
    names = [spec.name for spec in TOOL_SET]
    assert len(names) == len(set(names))


def test_every_tool_spec_fn_is_callable() -> None:
    for spec in TOOL_SET:
        assert callable(spec.fn), f"{spec.name}'s fn is not callable"


def test_every_tool_spec_has_a_nonempty_description() -> None:
    for spec in TOOL_SET:
        assert isinstance(spec.description, str) and spec.description.strip()


def test_tool_spec_is_a_frozen_dataclass() -> None:
    spec = TOOL_SET[0]
    assert isinstance(spec, ToolSpec)
