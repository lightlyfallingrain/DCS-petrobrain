"""Builds the Ollama request for the model synthesis stage: system + user
messages, and the structured-output JSON schema.

**Own side's situation + task text only**: the only task text in
`_build_user_text` is the one matching `own_side`
(`schema.build.find_ownship_side`'s result) -- of
`description_blue_task`/`description_red_task`/
`description_neutrals_task`, the other sides' task text never reaches the
model, matching what the DCS briefing screen itself shows the pilot.

**Structural prevention of overclaiming**: `RESPONSE_SCHEMA`'s
`epistemic_status` enum is restricted to `["INFERENCE", "ASSUMPTION"]`
only -- `FACT`/`OBSERVATION`/`UNKNOWN` are not valid values the schema
itself will accept, so the model is structurally prevented from
self-tagging as `FACT`, not merely instructed not to (a hard boundary
over convention). `synth/synthesize.py` re-validates this as
defense in depth, since Ollama's structured-output enforcement is not
confirmed live against the installed daemon/model (see
`ollama_client.py`'s docstring).

**Never a raw coordinate, never a group name, never the bullseye.** The
only mission facts that make it into `_build_user_text` are already-
established `MissionUnderstanding` fields (theatre, ownship, route
length -- all FACT/OBSERVATION, never touching a hidden/lateActivation
group) and the own-side briefing prose. The identification prior
(`filter.type_prior`) never reaches this prompt at all. `bullseye_name`
is code-read, world-model-named, on `schema.briefing_facts.BriefingFacts`
-- it never crosses into this prompt or `BriefingNarrative`."""

from __future__ import annotations

from typing import Any

from miz.tree import BriefingText
from schema.understanding import MissionUnderstanding

_EPISTEMIC_STATUS_ENUM = ["INFERENCE", "ASSUMPTION"]
_CONFIDENCE_ENUM = ["low", "medium", "high"]

#: `miz.tree.BriefingText`'s own side-task field names, keyed by the
#: `Coalition.side` value that task belongs to -- real, DCS-shipped
#: `"blue"`/`"red"`/`"neutrals"` (`schema.build.find_ownship_side`'s own
#: vocabulary).
_SIDE_TASK_FIELDS: dict[str, str] = {
    "blue": "description_blue_task",
    "red": "description_red_task",
    "neutrals": "description_neutrals_task",
}

_SYSTEM_PROMPT = (
    "You are assisting a DCS World Mi-24P Hind crew's pre-mission briefing "
    "analysis. You are given established mission facts (theatre, ownship, "
    "route) and the pilot's own-side briefing text (situation plus the "
    "player's own side's task, if given). From this alone, produce six "
    "sections: a one-line mission summary, the threat described in the "
    "text, the support described for this flight, the friendly "
    "operations named in the text, the communications/control plan "
    "described in the text (who to contact, on what frequency, for what "
    "purpose -- one line per contact: who the contact is, then the words "
    "'call sign' and its call sign if the text gives one, then the "
    "frequency, then what the contact is for, separated by ' - '; empty "
    "if the text says nothing about this; name the frequency but never "
    "the radio name or channel number, which are added separately, and "
    "write no note about what you left out), and the navigation beacons "
    "(NDBs and markers, anything given in kHz) named in the text (one "
    "line per beacon: the beacon's name as the text gives it, ' - ', its "
    "frequency; empty if none are named). Write the text's own names and "
    "words, never a placeholder. Put the INFERENCE/ASSUMPTION tag only in "
    "its own field, never in the text.\n\n"
    "You have no information beyond what is given to you. You must never "
    "invent a number, a unit, a position, or a frequency that is not "
    "already in the given text. You must never claim direct knowledge or "
    "certainty: every value you produce must be tagged 'INFERENCE' (a "
    "reasoned conclusion drawn from the given facts) or 'ASSUMPTION' (a "
    "plausible guess not directly supported by the given facts). Also "
    "give the whole result a 'confidence' of 'low', 'medium', or 'high', "
    "and a short 'basis' string naming what you based it on."
)


def _narrative_value_schema() -> dict[str, Any]:
    string_list = {"type": "array", "items": {"type": "string"}}
    return {
        "type": "object",
        "properties": {
            "mission_summary": {"type": "string"},
            "threat": {"type": "string"},
            "support": string_list,
            "friendly_operations": string_list,
            # Not in `required`: the model is invited, not forced, to produce these (see
            # `schema.briefing_narrative`'s own module docstring).
            "comms": string_list,
            "ndbs": string_list,
        },
        "required": ["mission_summary", "threat", "support", "friendly_operations"],
    }


def _tagged_narrative_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "value": _narrative_value_schema(),
            "epistemic_status": {"type": "string", "enum": _EPISTEMIC_STATUS_ENUM},
            "basis": {"type": "string"},
            "confidence": {"type": "string", "enum": _CONFIDENCE_ENUM},
        },
        "required": ["value", "epistemic_status", "basis", "confidence"],
    }


RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"narrative": _tagged_narrative_schema()},
    "required": ["narrative"],
}


def build_messages(
    understanding: MissionUnderstanding,
    briefing: BriefingText,
    own_side: str | None,
) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {
            "role": "user",
            "content": _build_user_text(understanding, briefing, own_side),
        },
    ]


def _build_user_text(
    understanding: MissionUnderstanding, briefing: BriefingText, own_side: str | None
) -> str:
    lines = [f"Theatre: {understanding.theatre.value}"]

    ownship = understanding.ownship.value
    if ownship is not None:
        lines.append(f"Ownship aircraft: {ownship.aircraft}, flight: {ownship.flight}")
    lines.append(f"Ownship route has {len(understanding.route.value)} waypoint(s).")

    if briefing.description_text:
        lines.append(f"Mission briefing: {briefing.description_text}")

    own_task_field = _SIDE_TASK_FIELDS.get(own_side) if own_side is not None else None
    if own_task_field is not None:
        own_task_text = getattr(briefing, own_task_field)
        if own_task_text:
            lines.append(f"Own side's task: {own_task_text}")

    if briefing.sortie:
        lines.append(f"Sortie: {briefing.sortie}")

    return "\n".join(lines)
