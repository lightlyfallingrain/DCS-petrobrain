"""`RuntimeMissionUnderstanding`: the compact, runtime-facing projection
of a full `MissionUnderstanding`.

This is the `current_mission` shape `docs/concept/MISSION_INTERPRETER.md`
describes, corrected against what the pipeline can actually produce:

- **No `current_phase` field.** `PETROBRAIN_RUNTIME.md`'s "Runtime mission
  state" section says phase comes from a live state engine that tracks
  aircraft position against waypoint progress, using runtime data this
  offline/pre-mission stage doesn't have. `phases` carries the ordered
  phase boundaries (name + waypoint index) for that engine to walk
  instead of a single "current" value.
- **No `priorities`/`intended_plan` fields.** Neither has a producer
  anywhere in the pipeline. A documented gap, not fabricated as an empty
  placeholder.
- **`key_locations` is keyed by `ImportantLocation.id`**, not a semantic
  role (`lz`/`threat_area`/...) -- no role classifier exists in this
  pipeline.

Every field reuses `schema.tags.Tagged[T]` rather than a stripped plain
value or a simplified confidence summary -- `Tagged` already carries
exactly what a runtime consumer needs (`epistemic_status`+`confidence`) to
avoid the no-omniscience violation, and introducing a second epistemic
vocabulary here would just be duplication.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from filter.type_prior import CoalitionTypePrior
from schema.briefing_facts import BriefingFacts
from schema.briefing_narrative import BriefingNarrative
from schema.tags import Tagged
from schema.territory import Territory
from schema.understanding import MissionPhase


@dataclass(frozen=True, slots=True)
class CompactRoutePoint:
    """The runtime-facing subset of an `EnrichedRoutePoint` -- `x`/`y` (from
    the underlying `RoutePoint`) plus a best-effort place name, dropping the
    heavy raw `WorldRef.position`/`.name_matches` JSON blobs entirely.

    `index` mirrors the position of this point in the original route tuple,
    so `MissionPhase.waypoint_index` (unchanged from the full reading) still indexes
    correctly into this compacted tuple."""

    index: int
    x: float
    y: float
    place_name: str | None


@dataclass(frozen=True, slots=True)
class CompactLocation:
    """The runtime-facing subset of an `ImportantLocation` -- drops the
    heavy `WorldRef` the same way `CompactRoutePoint` drops it for route
    points."""

    id: str
    kind: str
    place_name: str | None


@dataclass(frozen=True, slots=True)
class RuntimeMissionUnderstanding:
    """The compact artifact body-layer receives (`belief.briefing.
    MissionReading`).

    `schema_version` is carried through unchanged from the source
    `MissionUnderstanding` -- there is no separate compact-schema version
    counter.

    `narrative` is `Tagged[BriefingNarrative | None]` -- always wrapped,
    like every other field here -- rather than `Tagged[BriefingNarrative]
    | None`, so that "the model never had a guess"
    (`Tagged(None, "UNKNOWN", basis=())`) and "the model guessed, the
    player said it's wrong" (`Tagged(None, epistemic_status,
    basis=(..., "player:rejected"))`) stay distinguishable instead of both
    collapsing to a bare `None`. See `compile._reconcile_narrative`.

    `type_prior`/`briefing_facts`/`territory` are carried straight through
    from the source `MissionUnderstanding`, unmodified -- the one way the
    identification prior, printed-brief facts and labelled territory
    reach body-layer at all (`belief.briefing.MissionReading`'s opaque
    `compact_artifact` carries whatever this dataclass holds).
    """

    schema_version: int
    theatre: Tagged[str]
    ownship: Tagged[str]
    narrative: Tagged[BriefingNarrative | None]
    phases: tuple[Tagged[MissionPhase], ...] = field(default=())
    route: tuple[Tagged[CompactRoutePoint], ...] = field(default=())
    key_locations: tuple[Tagged[CompactLocation], ...] = field(default=())
    type_prior: tuple[Tagged[CoalitionTypePrior], ...] = field(default=())
    briefing_facts: Tagged[BriefingFacts] | None = None
    territory: Tagged[Territory] | None = None
