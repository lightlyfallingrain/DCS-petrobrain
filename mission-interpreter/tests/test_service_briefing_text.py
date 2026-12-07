"""Tests for `service.briefing_text.render_briefing` -- the done line and
briefing printout on the MI service's console (user, 2026-12-07)."""

from __future__ import annotations

from schema.tags import Tagged
from schema.understanding import PlayerAnswer
from service.briefing_text import render_briefing


def test_render_briefing_shows_fields_tags_lists_and_answers() -> None:
    reading = {
        "schema_version": 1,
        "theatre": {"value": "Syria", "epistemic_status": "FACT", "basis": []},
        "purpose": {
            "value": "Close air support",
            "epistemic_status": "INFERENCE",
            "basis": [],
            "confidence": "high",
        },
        "route": [
            {
                "value": {"index": 0, "x": 42987.23, "y": 6474.1, "place_name": None},
                "epistemic_status": "FACT",
                "basis": [],
            }
        ],
        "key_locations": [],
    }
    answers = (
        Tagged(
            value=PlayerAnswer(
                question_id="threat",
                question_text="Is that a real threat?",
                question_kind="bool",
                parsed=True,
            ),
            epistemic_status="FACT",
            basis=("player:console",),
        ),
    )

    text = render_briefing(reading, answers, questions="answered")

    assert text.startswith("=== done: reading saved (questions: answered) ===")
    assert "schema_version" not in text.lower().replace(" ", "_")
    assert "Theatre: Syria  [FACT]" in text
    assert "Purpose: Close air support  [INFERENCE, high]" in text
    assert "  - index=0 x=42987 y=6474  [FACT]" in text
    assert "Key locations: (none)" in text
    assert "  - Is that a real threat? -> True" in text
