"""`MissionUnderstanding`: MI-3's first schema-valid, model-free Mission
Understanding -- `plans/mi3-mission-understanding-schema/plan.md`.

This module declares shape only; `build.py`'s `build_mission_understanding`
does the actual mapping from an `EnrichedMission` (MI-2's output). Fields
MI-3 doesn't populate (`narrative`, `player_intent`) are declared now
with `None`/`()` defaults so BL-7 and any hand-written fixture can already
target the full intended shape without this stage pretending to populate
them -- they become real `Tagged[...]` values once a later stage (MI-4's
model synthesis, MI-5's console) exists to fill them in.

`type_prior` (Stage 3) and `briefing_facts` (Stage 4), both
`plans/mi-briefing-reading/plan.md`, are populated by pure deterministic
code, never the model -- see `filter.type_prior`/`schema.briefing_facts`.
`known_threats`/`Threat` (MI-4's own-side-hidden-units-as-threats
mechanism) were removed by that plan's Stage 1, `SCHEMA_VERSION` -> 2.

`narrative` (Stage 5) replaces the original `purpose`/`task` fields with
one `Tagged[BriefingNarrative]` -- the model's reformatting of the
pilot's own-side briefing prose into fixed sections, never a number/
position/unit it wasn't given. `territory` (Stage 6, U5) carries the
drawing-derived `Territory` (filled-area outlines + lines, joined to the
pilot's legend answers by fill colour) -- Petrovich's data only, never
rendered into the printed brief.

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
independently carry different epistemic status once MI-4 adds true
inference (one phase mechanically derived, a later one model-inferred), so
tagging lives on the item, not the list as a whole. `theatre`/`ownship`/
`route` are each a single `Tagged[...]` value since there is exactly one of
each per mission.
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

#: Bumped to 2 by `plans/mi-briefing-reading/plan.md` Stage 1: `Threat`/
#: `known_threats` removed (the own-side-hidden-units-as-threats defect,
#: E3), `type_prior`/`briefing_facts` added (Stages 3/4). A reading stored
#: under version 1 is simply "not current" -- `service/store.py` already
#: treats a version mismatch that way, so no migration path is needed.
SCHEMA_VERSION = 2


@dataclass(frozen=True, slots=True)
class Ownship:
    """The resolved player aircraft. `role` (e.g. "flight lead", "wingman")
    requires understanding mission purpose (MI-4's job) -- always `None`
    at this stage, never guessed."""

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
    world data (user, 2026-12-07). `relevance` (the concept doc's
    `"objective"`/`"masking terrain"` field) is deliberately not modeled
    here yet -- that's a tactical judgment, MI-4's job, not MI-3's."""

    id: str
    kind: str  # "trigger_zone"
    world_ref: WorldRef


@dataclass(frozen=True, slots=True)
class PlayerAnswer:
    """One player answer to a MI-5 question (`plans/mi5-player-questions/
    plan.md`). **Nothing produces these since BL-B12 retired the console**
    (2026-12-16); kept so stored readings keep their shape.

    `question_kind` is copied from the originating `Question`, not
    re-derived from `parsed`'s runtime type -- this is what lets a
    downstream consumer (MI-6) distinguish a real typed `bool`/`choice`
    answer from unparsed `free_text` left over after the console gave up
    on a `bool`/`choice` question that failed to parse twice (see
    `console.py`'s re-prompt-once-then-give-up behavior). `parsed`'s
    runtime type is therefore determined by `question_kind` *unless* the
    give-up path applies, in which case `parsed` is the raw `str` line
    even though `question_kind` still says `"bool"`/`"choice"`."""

    question_id: str
    question_text: str
    question_kind: Literal["free_text", "bool", "choice"]
    parsed: bool | str | int


@dataclass(frozen=True, slots=True)
class MissionUnderstanding:
    """MI-3's output. `schema_version` is carried from day one so a future
    schema change (MI-4 onward) has a field BL-7 can branch on rather than
    inferring version from shape."""

    schema_version: int
    theatre: Tagged[str]
    ownship: Tagged[Ownship | None]
    route: Tagged[tuple[EnrichedRoutePoint, ...]]
    mission_phases: tuple[Tagged[MissionPhase], ...] = field(default=())
    important_locations: tuple[Tagged[ImportantLocation], ...] = field(default=())
    # Stage 5 (`schema.briefing_narrative`): the model's reformatting of
    # the pilot's own-side briefing prose into fixed sections -- replaces
    # the original `purpose`/`task` fields. `None` until Stage 5 produces
    # it (or the model's output was unusable, see `synth.synthesize`).
    narrative: Tagged[BriefingNarrative] | None = None
    # Stage 3 (`filter.type_prior`, `plans/mi-briefing-reading/plan.md`):
    # one per coalition side present, every group read regardless of
    # hidden/lateActivation -- identification only, never a position/count/
    # name. Pure code, no model.
    type_prior: tuple[Tagged[CoalitionTypePrior], ...] = field(default=())
    # Stage 4 (`schema.briefing_facts`): the pilot's printed-brief facts --
    # date/weather/loadout/radios/nav table/bullseye/friendly_flights, all
    # FACT, all code, no model call. `None` until Stage 4 populates it
    # (e.g. a hand-built fixture that predates this field).
    briefing_facts: Tagged[BriefingFacts] | None = None
    # Stage 6 (`schema.territory`, U5): friendly/enemy/neutral territory
    # as the pilot labelled it -- filled-area outlines + lines, joined to
    # the pilot's legend answers by fill colour. Petrovich's data only,
    # never rendered into the printed brief. `None` until Stage 6
    # populates it.
    territory: Tagged[Territory] | None = None
    # Empty since BL-B12 retired the MI-5 console (2026-12-16). Was --
    # every populated entry uses epistemic_status="FACT" (the player
    # stating their own intent directly is the most ground-truth a value
    # can be in this schema's vocabulary) and basis=("player:console",).
    player_intent: tuple[Tagged[PlayerAnswer], ...] = field(default=())
