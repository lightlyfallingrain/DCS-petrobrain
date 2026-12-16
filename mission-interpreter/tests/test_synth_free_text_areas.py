"""BL-B12 Stage 3 -- the free-text box read by the model, checked by code
(`synth.free_text_areas`; DCS World video game add-on, simulated mission
ground). The model only rewrites; a reference the pilot did not write is
refused, never repaired."""

from __future__ import annotations

from typing import Any

from synth.free_text_areas import (
    MAX_ENTRIES_PER_BOX,
    RESPONSE_SCHEMA,
    read_free_text,
    verified_entries,
)
from synth.ollama_client import OllamaClient

TEXT = "Front runs CU 1-1-3 to CU 4-3-3. CU 5 is friendly, CU 6-1-3 has enemy units."


def test_entries_whose_references_the_pilot_wrote_are_kept() -> None:
    raw = {
        "frontline": ["line(CU 1-1-3, CU 4-3-3)"],
        "friendly": ["CU 5"],
        "known_enemy": ["cu6-1-3"],  # case and spacing aside
    }
    entries, refusals = verified_entries(raw, TEXT)
    assert entries == {
        "frontline": ["line(CU 1-1-3, CU 4-3-3)"],
        "friendly": ["CU 5"],
        "known_enemy": ["cu6-1-3"],
    }
    assert refusals == []


def test_an_invented_or_widened_reference_is_refused() -> None:
    raw = {
        "enemy": ["CU 7-5", "area(CU 6-1-3, CU 6-2)"],
        # "CU 6" is not written: only "CU 6-1-3" is -- a wider square.
        "known_enemy": ["CU 6"],
        "friendly": ["no grid here"],
    }
    entries, refusals = verified_entries(raw, TEXT)
    assert entries == {}
    reasons = {r["text"]: r["reason"] for r in refusals}
    assert reasons["CU 7-5"] == "not in your text: CU 7-5"
    assert reasons["area(CU 6-1-3, CU 6-2)"] == "not in your text: CU 6-2"
    assert reasons["CU 6"] == "not in your text: CU 6"
    assert reasons["no grid here"] == "not in your text: no grid here"


def test_the_answer_is_bounded_and_junk_is_ignored() -> None:
    raw: dict[str, Any] = {
        "friendly": ["CU 5"] * (MAX_ENTRIES_PER_BOX + 5),
        "enemy": "CU 5",  # not a list
        "neutral": [3, None, ""],
        "made_up_box": ["CU 5"],
    }
    entries, refusals = verified_entries(raw, TEXT)
    assert list(entries) == ["friendly"]
    assert len(entries["friendly"]) == MAX_ENTRIES_PER_BOX
    assert refusals == []


class _FakeClient(OllamaClient):
    def chat_json(
        self, messages: list[dict[str, str]], json_schema: dict[str, Any]
    ) -> dict[str, Any]:
        assert json_schema is RESPONSE_SCHEMA
        assert messages[1]["content"] == TEXT
        assert "video game" in messages[0]["content"]
        return {
            "frontline": [],
            "friendly": ["CU 5"],
            "enemy": [],
            "known_enemy": [],
            "neutral": [],
        }


def test_read_free_text_asks_the_model_with_the_pilots_words() -> None:
    entries, refusals = read_free_text(TEXT, _FakeClient(model="m"))
    assert entries == {"friendly": ["CU 5"]} and refusals == []
