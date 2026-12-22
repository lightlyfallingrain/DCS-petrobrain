"""Code-owned answers to the brain's Stage 2 questions
(`plans/brain-tool-calls/plan.md` D10, D11): the route, the briefed areas,
the threats in danger order and what lies between ownship and a point.

DCS World video game add-on: Petrovich is a simulated crew member; nothing
here controls real hardware.

Pure functions over body's own belief (contacts, IFF, waypoints, the brief
page's area picture) -- bounded perception holds: nothing here reads truth
the crew has not perceived or been briefed. Each item carries a handle the
brain may name, its crew-word text and the numbers the speech-time
rendering needs; no raw coordinate ever reaches the model. Order is code
order (D9): the brain may shorten a list, never reorder or invent it."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal

import tuning
from belief.area_picture import Area, AreaPicture, _inside, _segment_distance
from belief.contacts import ContactStore
from belief.decay import certainty_of
from belief.enrichment import relative_geometry
from belief.threat import envelope_for
from belief.waypoints import Waypoint
from perception.geometry import GeoPosition
from perception.source import OwnshipState

#: How far either side of the straight line from ownship to the named point
#: a contact or briefed area still counts as "between us and it". Decides
#: what a between answer lists; unmeasured.
BRAIN_BETWEEN_CORRIDOR_HALF_WIDTH_M: float = tuning.real(
    "belief.brain_queries.BRAIN_BETWEEN_CORRIDOR_HALF_WIDTH_M",
    2000.0,
    lo=250.0,
    hi=10000.0,
    status="agreed-guess",
)

#: Step along the ownship-to-point line when testing whether it crosses a
#: briefed area -- geometry resolution, not behaviour.
_CORRIDOR_SAMPLE_STEP_M: Final[float] = 250.0

#: Danger tiers, most dangerous first (`docs/concept/threat-levels.md`):
#: 0 urgent -- enemy or unknown inside its own weapon envelope; 1 high --
#: air defence outside it, and briefed known-enemy areas; 2 medium -- any
#: other enemy or unknown contact. Friendly and neutral are not threats.
Tier = Literal[0, 1, 2]


@dataclass(frozen=True, slots=True)
class QueryItem:
    """One listed thing. `contact_id` is set for a contact (the handle is
    then the contact id); `x`/`z` are kept for speech-time rendering and
    never put in a model-facing text."""

    handle: str
    text: str
    range_m: float
    x: float
    z: float
    contact_id: str | None = None
    tier: Tier | None = None


def km_words(range_m: float) -> str:
    """Whole kilometres, or "and a half" under 10 km -- never a decimal
    (alignment E11)."""
    if range_m < 750.0:
        return "under 1 km"
    if range_m >= 10000.0:
        return f"{round(range_m / 1000.0)} km"
    halves = round(range_m / 500.0)
    whole, half = divmod(halves, 2)
    return f"{whole} and a half km" if half else f"{whole} km"


def heading_words(bearing_deg: float) -> str:
    """Three-digit compass heading, 360 spoken as 000."""
    return f"{round(bearing_deg) % 360:03d}"


def _geometry(ownship: OwnshipState, x: float, z: float) -> tuple[float, int, float]:
    """`(true bearing, clock, range)` from ownship's current state."""
    geometry = relative_geometry(ownship, GeoPosition(x=x, z=z, alt_m=ownship.alt_m))
    bearing = geometry["bearing_deg"]
    clock = geometry["clock_position"]
    range_m = geometry["range_m"]
    assert isinstance(bearing, float)
    assert isinstance(clock, int)
    assert isinstance(range_m, float)
    return bearing, clock, range_m


def waypoint_handle(index: int) -> str:
    return f"WP_{index}"


def waypoint_words(point: Waypoint, ownship: OwnshipState) -> str:
    """A spoken waypoint (plan D8): number, heading to fly, km."""
    bearing, _, range_m = _geometry(ownship, point.x, point.z)
    return (
        f"waypoint {point.index}, heading {heading_words(bearing)}, {km_words(range_m)}"
    )


def waypoint_item(point: Waypoint, ownship: OwnshipState) -> QueryItem:
    _, clock, range_m = _geometry(ownship, point.x, point.z)
    text = f"{waypoint_words(point, ownship)}, {clock} o'clock"
    if point.label:
        text += f", {point.label}"
    return QueryItem(waypoint_handle(point.index), text, range_m, point.x, point.z)


def place_words(name: str, x: float, z: float, ownship: OwnshipState) -> str:
    """A spoken place (plan D8): name, clock, km."""
    _, clock, range_m = _geometry(ownship, x, z)
    return f"{name}, {clock} o'clock, {km_words(range_m)}"


def route_items(
    waypoints: Sequence[Waypoint], ownship: OwnshipState
) -> list[QueryItem]:
    """Every waypoint, in route order."""
    return [waypoint_item(point, ownship) for point in waypoints]


def area_handle(index: int) -> str:
    return f"BRIEFED_{index}"


def _centroid(area: Area) -> tuple[float, float]:
    xs = [p[0] for p in area.outline]
    zs = [p[1] for p in area.outline]
    return sum(xs) / len(xs), sum(zs) / len(zs)


_AREA_WORDS: Final[dict[str, str]] = {
    "enemy": "enemy area",
    "known_enemy": "known enemy position",
    "friendly": "friendly area",
    "neutral": "neutral area",
}


def area_item(index: int, area: Area, ownship: OwnshipState) -> QueryItem:
    """A briefed area: clock and km to its middle, or "we are inside"."""
    x, z = _centroid(area)
    words = _AREA_WORDS.get(area.kind, f"{area.kind} area")
    if _inside(ownship.x, ownship.z, area.outline):
        return QueryItem(
            area_handle(index), f"{words}, we are inside, briefed", 0.0, x, z
        )
    _, clock, range_m = _geometry(ownship, x, z)
    text = f"{words}, {clock} o'clock, {km_words(range_m)}, briefed, not seen"
    return QueryItem(area_handle(index), text, range_m, x, z)


def briefed_area_items(picture: AreaPicture, ownship: OwnshipState) -> list[QueryItem]:
    """Every briefed area, nearest first. The front line has no position to
    give, so it is not listed."""
    items = [area_item(i, area, ownship) for i, area in enumerate(picture.areas)]
    return sorted(items, key=lambda item: item.range_m)


def _tier(
    store: ContactStore,
    contact_id: str,
    iff_verdict: str | None,
    range_m: float,
) -> Tier | None:
    if iff_verdict in ("friendly", "neutral"):
        return None
    contact = store.contact(contact_id)
    if contact is None:
        return None
    envelope = envelope_for(contact.classification)
    if envelope is not None and range_m <= envelope.range_max_m:
        return 0
    if envelope is not None:
        return 1
    return 2


def contact_items(
    store: ContactStore,
    ownship: OwnshipState,
    iff_facts: dict[str, dict[str, object]],
    now_sim: float,
) -> list[QueryItem]:
    """Every contact Petrovich still holds (seen now or earlier), with its
    danger tier (`None`: friendly or neutral). `text` is left empty: the
    caller words only the ones it shows (`belief.speech.contact_line`
    needs enrichment)."""
    items: list[QueryItem] = []
    for contact in store.contacts:
        if certainty_of(contact, now_sim) == "lost":
            continue
        position = contact.last_position
        _, _, range_m = _geometry(ownship, position.x, position.z)
        verdict = (iff_facts.get(contact.id) or {}).get("verdict")
        tier = _tier(
            store, contact.id, verdict if isinstance(verdict, str) else None, range_m
        )
        items.append(
            QueryItem(contact.id, "", range_m, position.x, position.z, contact.id, tier)
        )
    return items


def threat_items(
    contacts: Sequence[QueryItem], picture: AreaPicture, ownship: OwnshipState
) -> list[QueryItem]:
    """Every threat Petrovich knows of -- `contact_items` with a tier, and
    briefed known-enemy areas -- most dangerous first, then nearest
    (plan D10)."""
    items = [item for item in contacts if item.tier is not None]
    for index, area in enumerate(picture.areas):
        if area.kind != "known_enemy":
            continue
        item = area_item(index, area, ownship)
        items.append(
            QueryItem(item.handle, item.text, item.range_m, item.x, item.z, None, 1)
        )
    return sorted(items, key=lambda item: (item.tier or 0, item.range_m))


def _segment_crosses_area(
    start: tuple[float, float],
    end: tuple[float, float],
    area: Area,
    half_width_m: float,
) -> bool:
    length = math.hypot(end[0] - start[0], end[1] - start[1])
    steps = max(1, math.ceil(length / _CORRIDOR_SAMPLE_STEP_M))
    for step in range(steps + 1):
        t = step / steps
        x = start[0] + t * (end[0] - start[0])
        z = start[1] + t * (end[1] - start[1])
        if _inside(x, z, area.outline):
            return True
    return any(
        _segment_distance(p[0], p[1], start, end)[0] <= half_width_m
        for p in area.outline
    )


def between_items(
    contacts: Sequence[QueryItem],
    picture: AreaPicture,
    ownship: OwnshipState,
    end_x: float,
    end_z: float,
    half_width_m: float = BRAIN_BETWEEN_CORRIDOR_HALF_WIDTH_M,
) -> list[QueryItem]:
    """What lies in the corridor from ownship to `(end_x, end_z)`: the
    `contact_items` inside it (ahead of ownship, short of the point) and
    the briefed areas it crosses, nearest along the way first."""
    start = (ownship.x, ownship.z)
    end = (end_x, end_z)
    found: list[tuple[float, QueryItem]] = []
    for item in contacts:
        distance, t = _segment_distance(item.x, item.z, start, end)
        if distance <= half_width_m and 0.0 < t < 1.0:
            found.append((t, item))
    for index, area in enumerate(picture.areas):
        if _segment_crosses_area(start, end, area, half_width_m):
            item = area_item(index, area, ownship)
            _, t = _segment_distance(item.x, item.z, start, end)
            found.append((t, item))
    return [item for _, item in sorted(found, key=lambda pair: pair[0])]
