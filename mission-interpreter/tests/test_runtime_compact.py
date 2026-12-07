"""Serialization round-trip test for `runtime.compact.RuntimeMissionUnderstanding`
-- `plans/mi6-runtime-compilation/plan.md`, Implementation Plan stage 3.

`plans/mi-briefing-reading/plan.md` Stage 5 replaced `purpose`/`task`
with one `narrative` field; Stages 3/4/6 added `type_prior`/
`briefing_facts`/`territory` passthrough fields.

Matches every prior stage's convention (`test_schema_understanding.py`,
etc.): `dataclasses.asdict()` -> `json.dumps` must round-trip cleanly with
no custom `to_dict` needed.
"""

from __future__ import annotations

import dataclasses
import json

from runtime.compact import (
    CompactLocation,
    CompactRoutePoint,
    RuntimeMissionUnderstanding,
)
from schema.briefing_narrative import BriefingNarrative
from schema.tags import Tagged
from schema.understanding import MissionPhase


def _full_compact() -> RuntimeMissionUnderstanding:
    return RuntimeMissionUnderstanding(
        schema_version=1,
        theatre=Tagged(
            value="Caucasus", epistemic_status="FACT", basis=("miz:mission.theatre",)
        ),
        ownship=Tagged(
            value="Mi-24P (Hip-1)", epistemic_status="FACT", basis=("miz:unit.skill",)
        ),
        narrative=Tagged(
            value=BriefingNarrative(
                mission_summary="Escort the convoy",
                threat="",
                support=(),
                friendly_operations=(),
            ),
            epistemic_status="INFERENCE",
            basis=("model:qwen3", "player:console"),
            confidence="high",
        ),
        phases=(
            Tagged(
                value=MissionPhase(name="DEPARTURE", waypoint_index=0),
                epistemic_status="FACT",
                basis=("x",),
            ),
        ),
        route=(
            Tagged(
                value=CompactRoutePoint(index=0, x=1.0, y=2.0, place_name="Ridgeline"),
                epistemic_status="FACT",
                basis=("miz:group.route",),
            ),
        ),
        key_locations=(
            Tagged(
                value=CompactLocation(
                    id="Zone-Circle", kind="trigger_zone", place_name="Border Town"
                ),
                epistemic_status="OBSERVATION",
                basis=("world_model:find_place_by_name",),
            ),
        ),
    )


def test_asdict_json_round_trip() -> None:
    compact = _full_compact()

    as_dict = dataclasses.asdict(compact)
    serialized = json.dumps(as_dict)
    round_tripped = json.loads(serialized)

    assert round_tripped["schema_version"] == 1
    assert round_tripped["theatre"]["value"] == "Caucasus"
    assert round_tripped["ownship"]["value"] == "Mi-24P (Hip-1)"
    assert round_tripped["narrative"]["confidence"] == "high"
    assert round_tripped["narrative"]["value"]["mission_summary"] == "Escort the convoy"
    assert round_tripped["phases"][0]["value"]["name"] == "DEPARTURE"
    assert round_tripped["route"][0]["value"]["place_name"] == "Ridgeline"
    assert round_tripped["key_locations"][0]["value"]["id"] == "Zone-Circle"
    assert round_tripped["type_prior"] == []
    assert round_tripped["briefing_facts"] is None
    assert round_tripped["territory"] is None


def test_absent_optional_field_values_serialize_as_null() -> None:
    never_asked: Tagged[BriefingNarrative | None] = Tagged(
        value=None, epistemic_status="UNKNOWN", basis=()
    )
    compact = dataclasses.replace(_full_compact(), narrative=never_asked)

    as_dict = dataclasses.asdict(compact)
    serialized = json.dumps(as_dict)
    round_tripped = json.loads(serialized)

    assert round_tripped["narrative"]["value"] is None
