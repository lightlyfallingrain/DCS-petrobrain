"""Builds the pilot brief page's JSON payload (`plans/mi-brief-prose/
plan.md` Stage 6) from a stored `MissionUnderstanding` -- plain JSON
dict, same convention `service.briefing_text` already established (that
module's own docstring: reconstructing real dataclass instances from
the stored JSON would be a second, parallel deserializer no other
reader needs). `service.server`'s `GET /brief/current` handler is the
one caller; it fills in `"images"` from the separately-stored
`images.json` afterwards (`build_pilot_brief_json` always returns `[]`
for that key -- images are never part of `understanding.json`, see
`service.store`'s own module docstring).

**Code owns facts; the page filters, the data doesn't** -- every known
own-side `FriendlyFlight`/`FriendlyGround` stays in `understanding.json`
regardless of `relevant`; this is the *one* place that drops the
non-relevant ones, and only for this page (plan Invariants, alignment
Finding 2, carried forward from Stage 3/4).

Section order follows the explore notes' own accepted layout (mock 9,
2026-12-08): Mission, Flight, Loadout, Threat, Allied flights, Comms,
Navigation plan, NDBs, Weather, Take off and departure, Radio presets --
reflected in this dict's own key order, which `static/index.html` walks
directly rather than re-deciding."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from filter.type_prior import CoalitionTypePrior
from miz.radio_presets import channels_for_frequency
from miz.weapon_short_names import short_weapon_name
from schema.threat_line import build_threat_line

#: Decimal-only -- a radio frequency is always written with a decimal
#: point in this project's data (`"119.700"`), while a bare channel
#: number the model's prose may also mention (`"channel 9"`) is not, so
#: this intentionally never matches a channel number as if it were a
#: frequency (required fix, `plans/mi-brief-prose/plan.md`'s
#: review-stages4-6.md: "channel numbers on the page come from code, not
#: the model").
_FREQUENCY_RE = re.compile(r"\d+\.\d+")


def build_pilot_brief_json(understanding: Mapping[str, Any]) -> dict[str, Any]:
    facts = _tagged_value(understanding.get("briefing_facts")) or {}
    narrative = _tagged_value(understanding.get("narrative"))
    type_priors = _type_priors(understanding.get("type_prior"))
    own_side = facts.get("side")

    threat = build_threat_line(
        type_priors, own_side, narrative.get("threat") if narrative else None
    )

    return {
        "mission_summary": narrative.get("mission_summary") if narrative else None,
        "flight": _flight(facts),
        "loadout": _loadout(facts.get("loadout")),
        "threat": threat,
        "allied_flights": _allied_flights(facts.get("friendly_flights")),
        "friendly_ground": _friendly_ground(facts.get("friendly_ground")),
        "comms": _comms(
            narrative.get("comms") if narrative else None,
            facts.get("radio_presets"),
            facts.get("ownship_unit_type"),
        ),
        "nav_table": _nav_table(facts.get("nav_table")),
        "ndbs": _string_list(narrative.get("ndbs") if narrative else None),
        "weather": facts.get("weather"),
        "departure": _departure(facts),
        "radio_presets": facts.get("radio_presets"),
        # Filled in by `service.server`'s caller from the separately
        # stored `images.json` -- see module docstring.
        "images": [],
    }


def _tagged_value(tagged: Any) -> Mapping[str, Any] | None:
    """Unwraps a stored `Tagged[...]`'s own JSON shape (`{"value": ...,
    ...}`) down to its `value` -- mirrors `service.runs._tagged_value`
    exactly (same small, private helper reused by both readers of this
    stored JSON shape; not imported from there to avoid a `service` ->
    `schema` dependency the other way around)."""
    if isinstance(tagged, Mapping):
        value = tagged.get("value")
        if isinstance(value, Mapping):
            return value
    return None


def _string_list(raw: Any) -> list[str]:
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    return [item for item in raw if isinstance(item, str)]


def _comms(
    raw: Any, radio_presets: Any, ownship_unit_type: Any
) -> list[dict[str, Any]]:
    """One item per `narrative.comms` line (already verbatim-number
    checked by `synth.synthesize` -- see that module's docstring), plus
    `radio_channels`: the cockpit radio name(s)/channel(s) the mission
    file itself gives for any frequency named in the line. The channel
    number is always code's, never the model's own prose claim about it
    ("file over prose" -- explore notes, 2026-12-07; required fix,
    `plans/mi-brief-prose/plan.md`'s review-stages4-6.md)."""
    presets = radio_presets if isinstance(radio_presets, Mapping) else None
    unit_type = ownship_unit_type if isinstance(ownship_unit_type, str) else None
    items: list[dict[str, Any]] = []
    for line in _string_list(raw):
        channels: list[str] = []
        for token in _FREQUENCY_RE.findall(line):
            for name, channel in channels_for_frequency(
                presets, unit_type, float(token)
            ):
                label = f"{name} ch{channel}"
                if label not in channels:
                    channels.append(label)
        items.append({"text": line, "radio_channels": channels})
    return items


def _type_priors(raw: Any) -> tuple[CoalitionTypePrior, ...]:
    """Reconstructs `CoalitionTypePrior` instances from their stored
    `Tagged[...]` JSON list -- a few known fields on one small, frozen
    dataclass to satisfy `schema.threat_line.build_threat_line`'s own
    signature, not a general deserializer (`service.store`'s own
    "never reconstructed dataclasses" posture is about the *whole*
    `MissionUnderstanding` tree, not a single three-field value type)."""
    if not isinstance(raw, Sequence):
        return ()
    priors: list[CoalitionTypePrior] = []
    for tagged in raw:
        value = _tagged_value(tagged)
        if value is None:
            continue
        side = value.get("side")
        categories = value.get("categories")
        if not isinstance(side, str) or not isinstance(categories, Sequence):
            continue
        priors.append(
            CoalitionTypePrior(
                side=side,
                categories=tuple(c for c in categories if isinstance(c, str)),
                has_manpads=bool(value.get("has_manpads")),
            )
        )
    return tuple(priors)


def _flight(facts: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "aircraft": facts.get("flight"),
        "callsign": facts.get("own_callsign"),
        "side": facts.get("side"),
        "start_date": facts.get("start_date_iso"),
        "start_time": facts.get("start_time"),
        "task": facts.get("task"),
    }


def _loadout(loadout: Any) -> dict[str, Any] | None:
    if not isinstance(loadout, Mapping):
        return None
    pylons = loadout.get("pylons")
    return {
        "fuel_kg": loadout.get("fuel_kg"),
        "items": _loadout_items(
            pylons if isinstance(pylons, Sequence) else (), loadout
        ),
    }


def _loadout_items(pylons: Sequence[Any], loadout: Mapping[str, Any]) -> list[str]:
    """One line per distinct weapon, by short display name
    (`miz.weapon_short_names.short_weapon_name`), with the pylon numbers
    it hangs on -- intentionally the same grouping logic as
    `service.briefing_text._loadout_items` (not imported from there: a
    `schema` module importing `service` would be the wrong direction
    across this project's layering, `service` being the outer HTTP
    layer). Kept local and this small rather than factored into a third
    shared module for two call sites."""
    stations_raw = loadout.get("stations")
    stations: Sequence[Any] = stations_raw if isinstance(stations_raw, Sequence) else ()
    order: list[str] = []
    where: dict[str, list[str]] = {}
    for index, clsid in enumerate(pylons):
        name = short_weapon_name(str(clsid))
        if name not in where:
            order.append(name)
            where[name] = []
        station = stations[index] if index < len(stations) else None
        if isinstance(station, int) and not isinstance(station, bool):
            where[name].append(str(station))
    items: list[str] = []
    for name in order:
        numbers = where[name]
        if numbers:
            label = "pylon" if len(numbers) == 1 else "pylons"
            items.append(f"{name} ({label} {', '.join(numbers)})")
        else:
            items.append(name)
    return items


def _allied_flights(raw: Any) -> list[dict[str, Any]]:
    """Only `relevant == True` flights -- see module docstring. Every
    known own-side flight (relevant or not) stays in `understanding.json`
    untouched; this function is the drop."""
    if not isinstance(raw, Sequence):
        return []
    flights: list[dict[str, Any]] = []
    for flight in raw:
        if not isinstance(flight, Mapping) or not flight.get("relevant"):
            continue
        flights.append(
            {
                "callsign": flight.get("callsign"),
                "type": flight.get("aircraft_type"),
                "count": flight.get("count"),
                "mission_label": flight.get("mission_label"),
                "target_place_name": flight.get("target_place_name"),
            }
        )
    return flights


def _friendly_ground(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, Sequence):
        return []
    grounds: list[dict[str, Any]] = []
    for ground in raw:
        if not isinstance(ground, Mapping) or not ground.get("relevant"):
            continue
        grounds.append(
            {
                "name": ground.get("name"),
                "unit_type": ground.get("unit_type"),
                "nearest_waypoint_index": ground.get("nearest_waypoint_index"),
                "mgrs": ground.get("mgrs"),
            }
        )
    return grounds


def _nav_table(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, Sequence):
        return []
    legs: list[dict[str, Any]] = []
    for leg in raw:
        if not isinstance(leg, Mapping):
            continue
        legs.append(
            {
                "from_index": leg.get("from_index"),
                "to_index": leg.get("to_index"),
                "from_place_name": leg.get("from_place_name"),
                "to_place_name": leg.get("to_place_name"),
                "true_bearing_deg": leg.get("true_bearing_deg"),
                "distance_m": leg.get("distance_m"),
                "to_mgrs": leg.get("to_mgrs"),
            }
        )
    return legs


def _departure(facts: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "departure_field_name": facts.get("departure_field_name"),
        "bullseye_name": facts.get("bullseye_name"),
    }
