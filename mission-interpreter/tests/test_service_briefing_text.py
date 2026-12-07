"""Tests for `service.briefing_text.render_briefing` -- the done line and
briefing printout on the MI service's console (user, 2026-12-07)."""

from __future__ import annotations

from service.briefing_text import answers_from_understanding, render_briefing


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
    answers = [("Is that a real threat?", True)]

    text = render_briefing(reading, answers, title="done: reading saved")

    assert text.startswith("=== done: reading saved ===")
    assert "schema_version" not in text.lower().replace(" ", "_")
    assert "Theatre: Syria  [FACT]" in text
    assert "Purpose: Close air support  [INFERENCE, high]" in text
    assert "  - index=0 x=42987 y=6474  [FACT]" in text
    assert "Key locations: (none)" in text
    assert "  - Is that a real threat? -> True" in text


def test_answers_from_understanding_reads_stored_json_and_skips_junk() -> None:
    stored = {
        "player_intent": [
            {"value": {"question_text": "Real threat?", "parsed": True}},
            "junk",
            {"value": None},
        ]
    }

    assert answers_from_understanding(stored) == [("Real threat?", True)]
    assert answers_from_understanding(None) == []
