"""Plain-text rendering of a finished reading for the MI service's own
console (user, 2026-12-07: "after that write the full briefing output").

Printed once a run is saved, so the person at the questions console sees
what Petrovich now believes about the mission, and that the run is over.
Generic over the compact reading's JSON shape (`dataclasses.asdict` of
`RuntimeMissionUnderstanding`) rather than one line per field by hand, so a
field added to that schema shows up here without a second edit."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from schema.tags import Tagged
from schema.understanding import PlayerAnswer

_SKIP_KEYS = frozenset({"schema_version"})


def render_briefing(
    reading: Mapping[str, Any],
    answers: Sequence[Tagged[PlayerAnswer]],
    *,
    questions: str,
) -> str:
    lines = [f"=== done: reading saved (questions: {questions}) ==="]
    for key, value in reading.items():
        if key in _SKIP_KEYS:
            continue
        label = key.replace("_", " ").capitalize()
        if isinstance(value, list):
            lines.append(f"{label}:" if value else f"{label}: (none)")
            lines.extend(f"  - {_item(entry)}" for entry in value)
        else:
            lines.append(f"{label}: {_item(value)}")
    if answers:
        lines.append("Your answers:")
        for tagged in answers:
            answer = tagged.value
            lines.append(f"  - {answer.question_text} -> {answer.parsed!r}")
    lines.append("=" * 40)
    return "\n".join(lines) + "\n"


def _item(value: Any) -> str:
    if isinstance(value, Mapping) and "epistemic_status" in value:
        tag = str(value["epistemic_status"])
        if value.get("confidence"):
            tag += f", {value['confidence']}"
        return f"{_plain(value.get('value'))}  [{tag}]"
    return _plain(value)


def _plain(value: Any) -> str:
    if value is None:
        return "(unknown)"
    if isinstance(value, float):
        return f"{value:.0f}"
    if isinstance(value, Mapping):
        return " ".join(f"{k}={_plain(v)}" for k, v in value.items() if v is not None)
    if isinstance(value, list | tuple):
        return ", ".join(_plain(v) for v in value)
    return str(value)
