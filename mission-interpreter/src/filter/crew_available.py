"""Produces the "crew-available" subset of a parsed mission: `RawMission`
in, `CrewAvailableMission` out.

**Side-aware since `plans/mi-briefing-reading/plan.md` Stage 2.** A group
is "known" iff it is on the player's own side (`own_side`, resolved by
the caller via `schema.build.find_ownship_side`) **and** not
`late_activation` -- `hidden`/`hidden_on_planner`/`hidden_on_mfd` no
longer exclude an own-side group (user, explore notes: "location of own
coalition units is known, they would report to HQ and a briefing would
have them"). Every group on any other side is excluded regardless of its
flags, full stop -- enemy/neutral positions wait for the fog-of-war stage
(deferred). `own_side=None` (0 or >=2 Player/Client-skill units found)
excludes every group: with no side resolved as "own," nothing qualifies,
the same deny-by-default posture this module always had.

`CrewAvailableMission` deliberately does **not** carry a raw-passthrough
field the way `miz.tree.RawMission` does (`RawMission.raw`/`trig_raw`) --
those fields hold the *entire* unfiltered mission table, which would
silently re-leak every hidden group's existence through the back door if
copied across. Every field on `CrewAvailableMission` is built explicitly
from `RawMission`'s already-typed fields, so "no raw passthrough" is
structural, not a promise this module has to keep by discipline alone.

`trigrules`/`trig` are not surfaced on `CrewAvailableMission` at all (see
this package's `__init__.py` docstring) -- callers who need to reason about
scripted mission logic for research/debugging purposes should read
`RawMission.trigger_rules`/`RawMission.trig_raw` directly, never through
this module.
"""

from __future__ import annotations

from dataclasses import dataclass

from miz.tree import BriefingText, Coalition, Country, Group, RawMission, TriggerZone

#: `RawMission.briefing_images`' side-letter keys, by coalition-side name
#: -- `plans/mi-brief-prose/plan.md` Stage 1. The only place this mapping
#: exists; `RawMission.briefing_images` itself is keyed by letter only
#: (real `pictureFileName<R|B|N>` field names), never by side name.
_SIDE_LETTERS: dict[str, str] = {"red": "R", "blue": "B", "neutrals": "N"}


@dataclass(frozen=True, slots=True)
class CrewAvailableMission:
    """The subset of a parsed mission a crew could plausibly know about
    before any model-based interpretation happens. Still deterministic,
    filtered output -- not yet a Mission Understanding (that schema is a
    later stage, not built yet).

    `briefing_images` (Stage 1) carries only `own_side`'s own entry from
    `RawMission.briefing_images` -- own-side-only, the same posture every
    other side-dependent field on this dataclass already has (unlike
    `kneeboard_images`, which is a flat zip-path list with no side
    attached in the file at all, so it stays unfiltered)."""

    theatre: str
    coalitions: tuple[Coalition, ...]
    trigger_zones: tuple[TriggerZone, ...]
    briefing: BriefingText
    kneeboard_images: tuple[str, ...]
    briefing_images: tuple[str, ...] = ()


def filter_crew_available(
    mission: RawMission, own_side: str | None
) -> CrewAvailableMission:
    """Build the crew-available view of `mission`, given the player's own
    side (`own_side`, `schema.build.find_ownship_side`'s result -- see
    module docstring for the side-aware rule this applies).

    Trigger zones (`RawMission.trigger_zones`) are passed through
    unfiltered -- a zone's geometry alone does not reveal a specific unit's
    existence (the concept doc's invariant is about author-only knowledge
    of *units*/scripted spawns, not about the zone shapes a mission author
    also draws for entirely mundane reasons, e.g. no-fire areas). If a
    future mission is found where a zone's `name` itself leaks something
    (e.g. `"Ambush-Zone-3"`), that is a new, separate finding to handle
    explicitly -- not assumed away here.
    """
    coalitions = tuple(
        _filter_coalition(coalition, own_side) for coalition in mission.coalitions
    )
    side_letter = _SIDE_LETTERS.get(own_side) if own_side is not None else None
    briefing_images = (
        mission.briefing_images.get(side_letter, ()) if side_letter is not None else ()
    )
    return CrewAvailableMission(
        theatre=mission.theatre,
        coalitions=coalitions,
        trigger_zones=mission.trigger_zones,
        briefing=mission.briefing,
        kneeboard_images=mission.kneeboard_images,
        briefing_images=briefing_images,
    )


def _filter_coalition(coalition: Coalition, own_side: str | None) -> Coalition:
    countries = tuple(
        _filter_country(country, coalition.side, own_side)
        for country in coalition.countries
    )
    return Coalition(side=coalition.side, countries=countries)


def _filter_country(
    country: Country, coalition_side: str, own_side: str | None
) -> Country:
    groups = tuple(
        group
        for group in country.groups
        if _is_crew_available(group, coalition_side, own_side)
    )
    return Country(name=country.name, country_id=country.country_id, groups=groups)


def _is_crew_available(group: Group, coalition_side: str, own_side: str | None) -> bool:
    """A group is crew-available iff it is on the player's own side and
    not `late_activation` -- see module docstring. A group on any other
    side is excluded regardless of its flags; `own_side=None` excludes
    every group (deny-by-default when no side is known as "own")."""
    if own_side is None or coalition_side != own_side:
        return False
    return not group.late_activation
