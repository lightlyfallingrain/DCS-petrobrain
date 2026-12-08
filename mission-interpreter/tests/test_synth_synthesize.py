"""Tests for `synth.synthesize.synthesize_mission_understanding` and
`synth.prompts.build_messages`, against a fake `OllamaClient`-shaped
double (same "no wire-format fidelity needed at this layer" posture as
`test_enrich.py`'s `FakeWorldModelClient` -- `test_synth_ollama_client.py`
already covers the real HTTP client).

`plans/mi-briefing-reading/plan.md` Stage 5 replaced the free `purpose`/
`task` fields with one `narrative` (`BriefingNarrative`) object, and
narrowed the prompt to the own side's situation + task text only (closes
alignment Finding 1). The threat-signal channel this prompt used to also
carry (and its own coordinate-leak regression test) was removed by
Stage 1; the equivalent "no raw position/name leak" regression test is
re-homed to `filter.type_prior` (Stage 3) -- see
`tests/test_filter_type_prior.py`.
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

_BOTH_SIDES_BRIEFING = BriefingText(
    description_text="Escort the convoy through the valley.",
    description_blue_task="Blue-only task text that must never reach the prompt.",
    description_red_task="Provide close air support to the convoy.",
    description_neutrals_task=None,
    sortie="Convoy Escort",
)

_EVERYTHING_IN_DESCRIPTION_BRIEFING = BriefingText(
    description_text=(
        "Escort the convoy. Threat: terrorist groups near the route. "
        "Support: 2 x Mi-24 CAP."
    ),
    description_blue_task=None,
    description_red_task=None,
    description_neutrals_task=None,
    sortie=None,
)

#: Carries the real CSAR mission's own worked numbers (explore notes,
#: mock 9) so a `comms`/`ndbs` verbatim-number check (required fix,
#: `plans/mi-brief-prose/plan.md`'s review-stages4-6.md) has something
#: genuine to verify against, distinct from `_BOTH_SIDES_BRIEFING`
#: (whose own text other tests check the exact absence/presence of).
_COMMS_BRIEFING = BriefingText(
    description_text=(
        "Control: Volga (middle zone controller, to 75 km) 119.700 MHz. "
        "NDBs: Al Hanadi 414."
    ),
    description_blue_task=None,
    description_red_task=None,
    description_neutrals_task=None,
    sortie=None,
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
    "narrative": {
        "value": {
            "mission_summary": "Escort a supply convoy through hostile territory.",
            "threat": "Terrorist groups near the route.",
            "support": ["2 x Mi-24 CAP"],
            "friendly_operations": ["2 x Mi-24 CAP, callsigns 241, 242"],
        },
        "epistemic_status": "INFERENCE",
        "basis": "briefing text",
        "confidence": "medium",
    },
}


def test_build_messages_carries_theatre_and_briefing_text() -> None:
    understanding = _base_understanding()

    messages = build_messages(understanding, _BOTH_SIDES_BRIEFING, "red")

    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    user_text = messages[1]["content"]
    assert "TestTheatre" in user_text
    assert "Escort the convoy through the valley." in user_text


def test_build_messages_only_includes_the_resolved_own_sides_task() -> None:
    """E9 / alignment Finding 1: only the resolved own side's task text
    reaches the prompt, never the other side's -- a two-sided-briefed
    fixture (both `description_blue_task`/`description_red_task`
    non-empty) proves it."""
    understanding = _base_understanding()

    messages = build_messages(understanding, _BOTH_SIDES_BRIEFING, "red")

    user_text = messages[1]["content"]
    assert "Provide close air support to the convoy." in user_text
    assert "Blue-only task text that must never reach the prompt." not in user_text


def test_build_messages_with_no_own_side_carries_no_task_text() -> None:
    understanding = _base_understanding()

    messages = build_messages(understanding, _BOTH_SIDES_BRIEFING, None)

    user_text = messages[1]["content"]
    assert "Blue-only task text that must never reach the prompt." not in user_text
    assert "Provide close air support to the convoy." not in user_text


def test_build_messages_handles_everything_in_description_text() -> None:
    """E9: a mission whose author put everything in `description_text`
    (Flaming Aleppo's shape) still produces user text with the briefing
    content -- the prompt doesn't require a populated side-task field."""
    understanding = _base_understanding()

    messages = build_messages(understanding, _EVERYTHING_IN_DESCRIPTION_BRIEFING, "red")

    user_text = messages[1]["content"]
    assert "Escort the convoy. Threat: terrorist groups near the route." in user_text


def test_happy_path_populates_narrative() -> None:
    understanding = _base_understanding()
    client = _FakeOllamaClient(_HAPPY_RESPONSE)

    result = synthesize_mission_understanding(
        understanding, _BOTH_SIDES_BRIEFING, client, "red"
    )

    assert result.narrative is not None
    assert (
        result.narrative.value.mission_summary
        == "Escort a supply convoy through hostile territory."
    )
    assert result.narrative.value.threat == "Terrorist groups near the route."
    assert result.narrative.value.support == ("2 x Mi-24 CAP",)
    assert result.narrative.value.friendly_operations == (
        "2 x Mi-24 CAP, callsigns 241, 242",
    )
    assert result.narrative.epistemic_status == "INFERENCE"
    assert result.narrative.confidence == "medium"
    # `comms`/`ndbs` are absent from `_HAPPY_RESPONSE` -- plan Stage 6's
    # optional fields degrade to `()`, not a parse failure.
    assert result.narrative.value.comms == ()
    assert result.narrative.value.ndbs == ()


def test_comms_and_ndbs_populate_when_the_model_provides_them() -> None:
    """Plan Stage 6: `comms`/`ndbs` are two more free-text sections, same
    shape as `support`/`friendly_operations`, when the model does
    provide them -- and here every number in both lines (`119.700`,
    `414`) genuinely appears in `_COMMS_BRIEFING`'s source text, so the
    required-fix verbatim check (below) keeps both."""
    response = json.loads(json.dumps(_HAPPY_RESPONSE))
    response["narrative"]["value"]["comms"] = ["Volga, 119.700 MHz, zone control"]
    response["narrative"]["value"]["ndbs"] = ["Al Hanadi, 414 kHz"]
    client = _FakeOllamaClient(response)

    result = synthesize_mission_understanding(
        _base_understanding(), _COMMS_BRIEFING, client, "red"
    )

    assert result.narrative is not None
    assert result.narrative.value.comms == ("Volga, 119.700 MHz, zone control",)
    assert result.narrative.value.ndbs == ("Al Hanadi, 414 kHz",)


def test_comms_line_with_invented_number_is_dropped() -> None:
    """Required fix, `plans/mi-brief-prose/plan.md`'s review-stages4-6.md:
    a frequency the model invented -- not present anywhere in the exact
    user-message text it was given -- is dropped, not shown to the pilot
    as if it were real ("a wrong frequency on the page is worse than
    none", alignment E5). `121.500` is nowhere in `_COMMS_BRIEFING`."""
    response = json.loads(json.dumps(_HAPPY_RESPONSE))
    response["narrative"]["value"]["comms"] = ["Volga, 121.500 MHz, zone control"]
    client = _FakeOllamaClient(response)

    result = synthesize_mission_understanding(
        _base_understanding(), _COMMS_BRIEFING, client, "red"
    )

    assert result.narrative is not None
    assert result.narrative.value.comms == ()


def test_ndbs_line_with_invented_number_is_dropped() -> None:
    """Same check, `ndbs` side -- `703` is nowhere in `_COMMS_BRIEFING`."""
    response = json.loads(json.dumps(_HAPPY_RESPONSE))
    response["narrative"]["value"]["ndbs"] = ["Khmeimim OM 703 kHz"]
    client = _FakeOllamaClient(response)

    result = synthesize_mission_understanding(
        _base_understanding(), _COMMS_BRIEFING, client, "red"
    )

    assert result.narrative is not None
    assert result.narrative.value.ndbs == ()


def test_comms_line_with_no_number_always_survives() -> None:
    """A `comms` line naming a contact but no frequency has nothing to
    verify, so it is never dropped for that reason."""
    response = json.loads(json.dumps(_HAPPY_RESPONSE))
    response["narrative"]["value"]["comms"] = ["Baikal ATC, standard procedures"]
    client = _FakeOllamaClient(response)

    result = synthesize_mission_understanding(
        _base_understanding(), _COMMS_BRIEFING, client, "red"
    )

    assert result.narrative is not None
    assert result.narrative.value.comms == ("Baikal ATC, standard procedures",)


def test_only_the_invented_comms_line_is_dropped_others_survive() -> None:
    """One bad line among several good ones drops only itself."""
    response = json.loads(json.dumps(_HAPPY_RESPONSE))
    response["narrative"]["value"]["comms"] = [
        "Volga, 119.700 MHz, zone control",
        "Volga, 121.500 MHz, alternate",
    ]
    client = _FakeOllamaClient(response)

    result = synthesize_mission_understanding(
        _base_understanding(), _COMMS_BRIEFING, client, "red"
    )

    assert result.narrative is not None
    assert result.narrative.value.comms == ("Volga, 119.700 MHz, zone control",)


def test_model_claiming_fact_is_rejected_not_upgraded() -> None:
    """The model attempting to emit `epistemic_status: "FACT"` must be
    rejected -- the whole point of the structural + defense-in-depth
    validation (see `synthesize.py`'s module docstring)."""
    bad_response = json.loads(json.dumps(_HAPPY_RESPONSE))
    bad_response["narrative"]["epistemic_status"] = "FACT"
    understanding = _base_understanding()
    client = _FakeOllamaClient(bad_response)

    result = synthesize_mission_understanding(
        understanding, _BOTH_SIDES_BRIEFING, client, "red"
    )

    # Degrades gracefully: narrative stays unpopulated, not silently
    # accepted with an upgraded/overwritten epistemic_status.
    assert result.narrative is None


def test_ollama_output_error_leaves_understanding_unchanged() -> None:
    understanding = _base_understanding()
    client = _FakeOllamaClient(response=None)  # configured to raise

    result = synthesize_mission_understanding(
        understanding, _BOTH_SIDES_BRIEFING, client, "red"
    )

    assert result is understanding


@pytest.mark.parametrize("bad_confidence", ["FACT", "urgent", "", None, 5])
def test_invalid_confidence_is_rejected(bad_confidence: object) -> None:
    bad_response = json.loads(json.dumps(_HAPPY_RESPONSE))
    bad_response["narrative"]["confidence"] = bad_confidence
    understanding = _base_understanding()
    client = _FakeOllamaClient(bad_response)

    result = synthesize_mission_understanding(
        understanding, _BOTH_SIDES_BRIEFING, client, "red"
    )

    assert result.narrative is None


@pytest.mark.parametrize(
    "field_name,bad_value",
    [
        ("mission_summary", 5),
        ("threat", None),
        ("support", "not a list"),
        ("friendly_operations", [1, 2]),
    ],
)
def test_malformed_narrative_value_field_is_rejected(
    field_name: str, bad_value: object
) -> None:
    bad_response = json.loads(json.dumps(_HAPPY_RESPONSE))
    bad_response["narrative"]["value"][field_name] = bad_value
    understanding = _base_understanding()
    client = _FakeOllamaClient(bad_response)

    result = synthesize_mission_understanding(
        understanding, _BOTH_SIDES_BRIEFING, client, "red"
    )

    assert result.narrative is None
