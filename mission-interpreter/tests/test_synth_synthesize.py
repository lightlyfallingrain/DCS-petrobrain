"""Tests for `synth.synthesize.synthesize_mission_understanding` and
`synth.prompts.build_messages`, against a fake `OllamaClient`-shaped
double (same "no wire-format fidelity needed at this layer" posture as
`test_enrich.py`'s `FakeWorldModelClient` -- `test_synth_ollama_client.py`
already covers the real HTTP client).

The threat-signal channel this prompt used to also carry (and its own
coordinate-leak regression test) was removed by `plans/
mi-briefing-reading/plan.md` Stage 1; the equivalent "no raw
position/name leak" regression test is re-homed to `filter.type_prior`
(Stage 3), the one module that now reads every hidden group's type --
see `tests/test_filter_type_prior.py`.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from miz.tree import BriefingText
from schema.tags import Tagged
from schema.understanding import MissionUnderstanding, Ownship
from synth.ollama_client import OllamaOutputError
from synth.prompts import build_messages
from synth.synthesize import synthesize_mission_understanding

_EMPTY_BRIEFING = BriefingText(
    description_text="Escort the convoy through the valley.",
    description_blue_task="Provide close air support.",
    description_red_task=None,
    description_neutrals_task=None,
    sortie="Convoy Escort",
)


class _FakeOllamaClient:
    def __init__(self, response: dict[str, Any] | None = None) -> None:
        self._response = response
        self.last_messages: list[dict[str, str]] | None = None
        self.last_schema: dict[str, Any] | None = None

    def chat_json(
        self, messages: list[dict[str, str]], json_schema: dict[str, Any]
    ) -> dict[str, Any]:
        self.last_messages = messages
        self.last_schema = json_schema
        if self._response is None:
            raise OllamaOutputError("fake client configured to fail")
        return self._response


def _base_understanding() -> MissionUnderstanding:
    return MissionUnderstanding(
        schema_version=1,
        theatre=Tagged(value="TestTheatre", epistemic_status="FACT"),
        ownship=Tagged(
            value=Ownship(aircraft="Mi-24P", flight="Visible Group"),
            epistemic_status="FACT",
        ),
        route=Tagged(value=(), epistemic_status="FACT"),
    )


_HAPPY_RESPONSE: dict[str, Any] = {
    "purpose": {
        "value": "Escort a supply convoy through hostile territory.",
        "epistemic_status": "INFERENCE",
        "basis": "briefing text",
        "confidence": "medium",
    },
    "task": {
        "value": "Provide close air support to the convoy.",
        "epistemic_status": "INFERENCE",
        "basis": "blue task text",
        "confidence": "high",
    },
}


def test_build_messages_carries_theatre_and_briefing_text() -> None:
    understanding = _base_understanding()

    messages = build_messages(understanding, _EMPTY_BRIEFING)

    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    user_text = messages[1]["content"]
    assert "TestTheatre" in user_text
    assert "Escort the convoy through the valley." in user_text


def test_happy_path_populates_purpose_task() -> None:
    understanding = _base_understanding()
    client = _FakeOllamaClient(_HAPPY_RESPONSE)

    result = synthesize_mission_understanding(understanding, _EMPTY_BRIEFING, client)

    assert result.purpose is not None
    assert result.purpose.value == "Escort a supply convoy through hostile territory."
    assert result.purpose.epistemic_status == "INFERENCE"
    assert result.purpose.confidence == "medium"

    assert result.task is not None
    assert result.task.epistemic_status == "INFERENCE"


def test_model_claiming_fact_is_rejected_not_upgraded() -> None:
    """The model attempting to emit `epistemic_status: "FACT"` must be
    rejected -- the whole point of the structural + defense-in-depth
    validation (see `synthesize.py`'s module docstring)."""
    bad_response = json.loads(json.dumps(_HAPPY_RESPONSE))
    bad_response["purpose"]["epistemic_status"] = "FACT"
    understanding = _base_understanding()
    client = _FakeOllamaClient(bad_response)

    result = synthesize_mission_understanding(understanding, _EMPTY_BRIEFING, client)

    # Degrades gracefully: purpose/task stay unpopulated, not silently
    # accepted with an upgraded/overwritten epistemic_status.
    assert result.purpose is None
    assert result.task is None


def test_ollama_output_error_leaves_understanding_unchanged() -> None:
    understanding = _base_understanding()
    client = _FakeOllamaClient(response=None)  # configured to raise

    result = synthesize_mission_understanding(understanding, _EMPTY_BRIEFING, client)

    assert result is understanding


@pytest.mark.parametrize("bad_confidence", ["FACT", "urgent", "", None, 5])
def test_invalid_confidence_is_rejected(bad_confidence: object) -> None:
    bad_response = json.loads(json.dumps(_HAPPY_RESPONSE))
    bad_response["purpose"]["confidence"] = bad_confidence
    understanding = _base_understanding()
    client = _FakeOllamaClient(bad_response)

    result = synthesize_mission_understanding(understanding, _EMPTY_BRIEFING, client)

    assert result.purpose is None
