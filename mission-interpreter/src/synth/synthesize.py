"""`synthesize_mission_understanding`: MI-4's entry point -- calls the
Ollama client with the prompt built by `prompts.py`, and parses the
response into one `narrative` `Tagged` value on a new
`MissionUnderstanding` (`plans/mi4-capable-model-synthesis/plan.md`,
narrowed by `plans/mi-briefing-reading/plan.md` Stage 5 to produce
`BriefingNarrative` instead of free `purpose`/`task` text).
`known_threats` was removed by that plan's Stage 1 (the
own-side-hidden-units-as-threats defect, E3).

**Defense in depth beyond the JSON schema constraint**: `prompts.py`'s
`RESPONSE_SCHEMA` already restricts `epistemic_status`/`confidence` to
valid enum values at the request level, but Ollama's structured-output
enforcement for the specific installed daemon/model isn't confirmed live
(see `ollama_client.py`'s docstring) -- so every parsed value is
re-validated here regardless, and a model that ignores the constraint
(e.g. emits `"FACT"`) raises `OllamaOutputError` rather than being
silently accepted or upgraded.

**Graceful degradation, not a hard failure**: on `OllamaOutputError` (bad
or schema-violating model output), this returns `understanding`
unchanged -- `narrative` stays at MI-3's `None` default for this pass,
rather than failing the whole synthesis run over one bad response.

`OllamaUnavailableError` (the daemon itself unreachable) and
`OllamaModelNotPulledError` (the daemon's fail-closed guard against
silently auto-pulling an absent model, see `ollama_client.py`) are
deliberately **not** caught here -- both are environment problems the
caller should see and handle explicitly, not something this stage
silently degrades on.
"""

from __future__ import annotations

import dataclasses
import logging
from typing import Any

from miz.tree import BriefingText
from schema.briefing_narrative import BriefingNarrative
from schema.tags import Confidence, EpistemicStatus, Tagged
from schema.understanding import MissionUnderstanding
from synth.ollama_client import OllamaClient, OllamaOutputError
from synth.prompts import RESPONSE_SCHEMA, build_messages

logger = logging.getLogger(__name__)

_VALID_EPISTEMIC_STATUS = ("INFERENCE", "ASSUMPTION")
_VALID_CONFIDENCE = ("low", "medium", "high")


def synthesize_mission_understanding(
    understanding: MissionUnderstanding,
    briefing: BriefingText,
    client: OllamaClient,
    own_side: str | None,
) -> MissionUnderstanding:
    messages = build_messages(understanding, briefing, own_side)
    try:
        response = client.chat_json(messages, RESPONSE_SCHEMA)
        narrative = _parse_response(response)
    except OllamaOutputError:
        logger.warning(
            "MI-4 synthesis produced unusable output; leaving narrative "
            "unpopulated for this pass",
            exc_info=True,
        )
        return understanding

    return dataclasses.replace(understanding, narrative=narrative)


def _parse_response(response: dict[str, Any]) -> Tagged[BriefingNarrative]:
    raw = response.get("narrative")
    if not isinstance(raw, dict):
        raise OllamaOutputError("expected 'narrative' to be a JSON object")
    value = _parse_narrative_value(raw.get("value"))
    return Tagged(
        value=value,
        epistemic_status=_validated_epistemic_status(raw.get("epistemic_status")),
        basis=_validated_basis(raw.get("basis")),
        confidence=_validated_confidence(raw.get("confidence")),
    )


def _parse_narrative_value(raw: Any) -> BriefingNarrative:
    if not isinstance(raw, dict):
        raise OllamaOutputError("expected 'narrative.value' to be a JSON object")
    mission_summary = raw.get("mission_summary")
    threat = raw.get("threat")
    if not isinstance(mission_summary, str):
        raise OllamaOutputError(
            "expected 'narrative.value.mission_summary' to be a string"
        )
    if not isinstance(threat, str):
        raise OllamaOutputError("expected 'narrative.value.threat' to be a string")
    return BriefingNarrative(
        mission_summary=mission_summary,
        threat=threat,
        support=_validated_string_list(raw.get("support"), field_name="support"),
        friendly_operations=_validated_string_list(
            raw.get("friendly_operations"), field_name="friendly_operations"
        ),
        comms=_validated_optional_string_list(raw.get("comms"), field_name="comms"),
        ndbs=_validated_optional_string_list(raw.get("ndbs"), field_name="ndbs"),
    )


def _validated_string_list(raw: Any, *, field_name: str) -> tuple[str, ...]:
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise OllamaOutputError(
            f"expected 'narrative.value.{field_name}' to be a list of strings"
        )
    return tuple(raw)


def _validated_optional_string_list(raw: Any, *, field_name: str) -> tuple[str, ...]:
    """`comms`/`ndbs` (plan Stage 6) are optional -- absent entirely
    (`raw is None`, an older stored reading or a model that omits them)
    degrades to `()` rather than raising, unlike `support`/
    `friendly_operations`'s own required check (`schema.
    briefing_narrative`'s own module docstring)."""
    if raw is None:
        return ()
    return _validated_string_list(raw, field_name=field_name)


def _validated_epistemic_status(raw: Any) -> EpistemicStatus:
    """Rejects anything outside `{"INFERENCE", "ASSUMPTION"}` -- most
    importantly `"FACT"`, which the model must never be able to claim (see
    this module's docstring). This check exists independently of
    `prompts.RESPONSE_SCHEMA`'s enum restriction, not merely in case that
    schema constraint is bypassed."""
    if raw == "INFERENCE":
        return "INFERENCE"
    if raw == "ASSUMPTION":
        return "ASSUMPTION"
    raise OllamaOutputError(
        f"model produced epistemic_status={raw!r}; only "
        f"{_VALID_EPISTEMIC_STATUS} are allowed for synthesized values"
    )


def _validated_confidence(raw: Any) -> Confidence:
    if raw == "low":
        return "low"
    if raw == "medium":
        return "medium"
    if raw == "high":
        return "high"
    raise OllamaOutputError(
        f"model produced confidence={raw!r}; only {_VALID_CONFIDENCE} are allowed"
    )


def _validated_basis(raw: Any) -> tuple[str, ...]:
    if isinstance(raw, str) and raw:
        return (raw,)
    raise OllamaOutputError("expected 'basis' to be a non-empty string")
