"""`MissionUnderstanding`: the schema-valid Mission Understanding.

This module declares shape only; `build.py`'s `build_mission_understanding`
does the mapping from an `EnrichedMission` (world-enriched mission).
`type_prior` and `briefing_facts` are populated by pure deterministic
code, never the model -- see `filter.type_prior`/`schema.briefing_facts`.
`narrative` is one `Tagged[BriefingNarrative]` -- the model's reformatting
of the pilot's own-side briefing prose into fixed sections, never a
number/position/unit it wasn't given. `territory` carries the
drawing-derived `Territory` (filled-area outlines + lines, joined to the
pilot's legend answers by fill colour) -- Petrovich's data only, never
rendered into the printed brief. `player_intent` is always empty (nothing
produces player answers); it stays so stored readings keep their shape.

Every populated field uses `tags.Tagged[T]` -- see that module's docstring
for the FACT/OBSERVATION definitions used here:

- **FACT** -- read (or mechanically mapped, via a fixed documented table)
  directly from the parsed `.miz`/`CrewAvailableMission` tree, no external
  source consulted.
- **OBSERVATION** -- resolved by consulting the World Model (an external,
  code-owned source of truth) rather than the mission file alone -- still
  fully deterministic and reproducible, no model judgment, but distinguished
  from FACT because it required a second authority (`describe_position`/
  `find_place_by_name`) to produce.

`mission_phases`/`important_locations` are plain tuples of *per-item*
`Tagged[...]` values, not a `Tagged`-wrapped tuple -- each item may
independently carry different epistemic status (one phase mechanically
derived, a later one model-inferred), so tagging lives on the item, not the
list as a whole. `theatre`/`ownship`/`route` are each a single
`Tagged[...]` value since there is exactly one of each per mission.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from filter.type_prior import CoalitionTypePrior
from schema.briefing_facts import BriefingFacts
from schema.briefing_narrative import BriefingNarrative
from schema.tags import Tagged
from schema.territory import Territory
from world_enrich.schema import EnrichedRoutePoint, WorldRef

#: A reading stored under another version is simply "not current" --
#: `service/store.py` treats a version mismatch that way, so no migration
#: path is needed.
SCHEMA_VERSION = 2


@dataclass(frozen=True, slots=True)
class Ownship:
    """The resolved player aircraft. `role` (e.g. "flight lead", "wingman")
    requires understanding mission purpose -- always `None`, never
    guessed."""

    aircraft: str
    flight: str
    role: str | None = None


@dataclass(frozen=True, slots=True)
class MissionPhase:
    """One mechanically-derived phase boundary on ownship's route.
    `waypoint_index` is the index into `MissionUnderstanding.route`'s
    `EnrichedRoutePoint` tuple this boundary corresponds to."""

    name: str
    waypoint_index: int


@dataclass(frozen=True, slots=True)
class ImportantLocation:
    """A named `TriggerZone` whose `world_ref.name_matches` is non-empty
    (see `build.py`). Never a unit group: units are mission data, not
    world data. `relevance` (`"objective"`/`"masking terrain"`) is
    deliberately not modeled -- that's a tactical judgment, not a
    deterministic mapping."""

    id: str
    kind: str  # "trigger_zone"
    world_ref: WorldRef


@dataclass(frozen=True, slots=True)
class PlayerAnswer:
    """One player answer to a question. **Nothing produces these**; kept
    so stored readings keep their shape.

    `question_kind` is copied from the originating question, not
    re-derived from `parsed`'s runtime type -- a `bool`/`choice` answer
    that failed to parse is stored with `parsed` as the raw `str` line
    even though `question_kind` still says `"bool"`/`"choice"`."""

    question_id: str
    question_text: str
    question_kind: Literal["free_text", "bool", "choice"]
    parsed: bool | str | int


@dataclass(frozen=True, slots=True)
class MissionUnderstanding:
    """The full reading. `schema_version` lets a reader branch on a
    schema change rather than inferring version from shape."""

    schema_version: int
    theatre: Tagged[str]
    ownship: Tagged[Ownship | None]
    route: Tagged[tuple[EnrichedRoutePoint, ...]]
    mission_phases: tuple[Tagged[MissionPhase], ...] = field(default=())
    important_locations: tuple[Tagged[ImportantLocation], ...] = field(default=())
    # `schema.briefing_narrative`: the model's reformatting of the pilot's
    # own-side briefing prose into fixed sections. `None` before synthesis
    # or when the model's output was unusable (see `synth.synthesize`).
    narrative: Tagged[BriefingNarrative] | None = None
    # `filter.type_prior`: one per coalition side present, every group read regardless of
    # hidden/lateActivation -- identification only, never a position/count/
    # name. Pure code, no model.
    type_prior: tuple[Tagged[CoalitionTypePrior], ...] = field(default=())
    # `schema.briefing_facts`: the pilot's printed-brief facts --
    # date/weather/loadout/radios/nav table/bullseye/friendly_flights, all
    # FACT, all code, no model call. `None` when not built (e.g. a
    # hand-built fixture).
    briefing_facts: Tagged[BriefingFacts] | None = None
    # `schema.territory`: friendly/enemy/neutral territory as the pilot
    # labelled it -- filled-area outlines + lines, joined to the pilot's
    # legend answers by fill colour. Petrovich's data only, never rendered
    # into the printed brief. `None` when not built.
    territory: Tagged[Territory] | None = None
    # Always empty (nothing produces player answers); a stored entry uses
    # epistemic_status="FACT" (the player stating their own intent is
    # ground truth) and basis=("player:console",).
    player_intent: tuple[Tagged[PlayerAnswer], ...] = field(default=())
