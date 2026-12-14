"""Stateless nav-plan recompute for the pilot brief page's edit mode
(`plans/mi-brief-nav-edit/plan.md`, Implementation Plan step 3). Every
edit the pilot makes resends the *whole* current waypoint array (an
insert/delete shifts every later index -- the page never patches one
row); this module walks it once and returns the same row shape the
read-only `schema.pilot_brief_page._nav_table` already produces, plus a
per-row `error`. **Writes nothing** -- `route.json`/`understanding.json`
are untouched, this exists purely to answer `POST /missions/{key}/
nav-recompute` for display.

**A row that fails -- an unparseable/refused MGRS, or no position typed
at all -- gets `error` set and no `x`/`z`.** Its own arriving leg and the
next row's arriving leg both render with no course/distance (this
module never computes a leg across a row whose own position is
unknown); every row *after* that is still resolved normally against
whatever came before it, so one bad row costs only itself and its two
touching legs, never the rest of the table.

**MGRS shorthand completion uses the nearest preceding row that
resolved, not strictly the row above it** -- a different tracker than
the leg math above: `nav_edit.mgrs_input.complete_mgrs`'s own context
argument skips a failed row entirely (its shorthand-completion context
is never updated on failure), so a bad row does not also break every
*later* row's own shorthand parsing, only its own leg and the leg
touching it. `wp0` (the stored route's own first point, never itself
editable) seeds both trackers for row 1.

**A row can instead be placed by its arriving leg** (2026-12-11, user:
"set course and distance (edit the fields) -> MGRS calculated"):
`defined_by == "leg"` puts it `distance_km` along `course_deg` (true,
the same planar DCS-grid convention as `leg_bearing_distance_m`, of
which this is the inverse) from the previous row's resolved position,
and its MGRS is looked up there. So a leg-defined row moves when the row
before it moves; an MGRS-defined row stays put and only its own leg
changes. A leg-defined row after a failed row fails too (nothing to
measure from)."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from coords import (
    mgrs_to_position,
    position_to_mgrs,
    position_to_snail,
    snail_to_position,
)
from nav_edit.mgrs_input import complete_mgrs
from nav_edit.snail_input import complete_snail
from schema.briefing_facts import _route_point_name, leg_bearing_distance_m
from world_enrich.schema import WorldRef
from world_enrich.world_model_client import WorldModelClient


@dataclass(frozen=True, slots=True)
class NavEditWaypoint:
    """One client-submitted, non-WP0 row -- `place_name`/`mgrs` exactly
    as the pilot typed them (or `None`), in the page's own current
    order."""

    place_name: str | None
    mgrs: str | None
    #: "mgrs" (default) or "leg" -- which the pilot last set this row by.
    defined_by: str = "mgrs"
    course_deg: float | None = None
    distance_km: float | None = None
    #: Typed snail reference, when `defined_by == "snail"` (user,
    #: 2026-12-11): `"CU 5-8-2"` or `"37S CU 5-8-2"`, any depth.
    snail: str | None = None


#: Longest leg a pilot can type, km -- a first cut, sized to the largest
#: DCS theatre's span rather than measured; a sane-values bound so a
#: typo cannot place a waypoint thousands of km away.
MAX_LEG_KM = 1000.0


@dataclass(frozen=True, slots=True)
class NavEditRow:
    """One recomputed row -- same shape `schema.pilot_brief_page.
    _nav_table` already produces (`index`/`place_name`/`true_bearing_deg`/
    `distance_m`/`mgrs`) plus `error` and the resolved planar position
    `x`/`y` in DCS-native metres (metres above the origin, `x` = northing,
    `y` = easting; see `world-model/research/2026-09-02-m1-coordinate-transform.md`).
    `error` is set, with every other field but `index`/`place_name` left
    `None`, exactly when this row's own position could not be resolved --
    `static/index.html` renders that distinctly from an ordinary blank
    cell (plan amendment, Finding 1: a dash alone does not say "refused",
    only "not computed")."""

    index: int
    place_name: str | None
    true_bearing_deg: float | None
    distance_m: float | None
    mgrs: str | None
    error: str | None
    #: The position as a snail reference (`coords.SNAIL_DEPTH` levels, or
    #: as typed for a snail-defined row); `None` exactly when `mgrs` is.
    snail: str | None = None
    #: DCS-native planar coordinates from resolution, `x` = northing, `y` =
    #: easting; `None` when `error` is set.
    x: float | None = None
    y: float | None = None


@dataclass(frozen=True, slots=True)
class _Resolved:
    """`_resolve_waypoint`'s own result -- `x`/`y`/`mgrs` are all set
    together or none of them are; `error` is the mirror image."""

    x: float | None
    y: float | None
    mgrs: str | None
    place_name: str | None
    error: str | None
    snail: str | None = None


def recompute_nav_table(
    waypoints: Sequence[NavEditWaypoint],
    wp0: Mapping[str, Any],
    world_client: WorldModelClient,
    wp0_mgrs: str | None,
) -> list[NavEditRow]:
    """`wp0` is the stored route's own first point -- `store.load_route(
    key)["route"][0]`'s own dict shape (`x`/`y`/`place_name`), read-only;
    see the module docstring for why it is never itself editable.

    `wp0_mgrs` is WP0's own already-resolved MGRS string (or `None`),
    computed by the caller via `resolve_wp0_mgrs` and cached once per key
    on `RunManager` (`plans/mi-brief-nav-edit/performance-review.md`,
    finding 1, when it was a world-model round trip; since 2026-12-11 it
    is an in-process `dcs_coords` conversion, so the cache is now cheap
    rather than load-bearing)."""
    wp0_x = float(wp0["x"])
    wp0_y = float(wp0["y"])
    wp0_raw_place_name = wp0.get("place_name")
    wp0_place_name = wp0_raw_place_name if isinstance(wp0_raw_place_name, str) else None

    rows: list[NavEditRow] = [
        NavEditRow(
            index=0,
            place_name=wp0_place_name,
            true_bearing_deg=None,
            distance_m=None,
            mgrs=wp0_mgrs,
            error=None,
            snail=position_to_snail(world_client.theatre, wp0_x, wp0_y),
            x=wp0_x,
            y=wp0_y,
        )
    ]

    # Nearest preceding row that resolved -- updated on success only (the
    # shorthand-completion context, see module docstring).
    context_mgrs = wp0_mgrs
    # The literal previous row's own resolved position, or `None` if it
    # failed -- the leg math tracker, distinct from `context_mgrs` above.
    prev_xy: tuple[float, float] | None = (wp0_x, wp0_y)

    for position_index, waypoint in enumerate(waypoints, start=1):
        if waypoint.defined_by == "leg":
            resolved = _resolve_leg_waypoint(waypoint, prev_xy, world_client)
        elif waypoint.defined_by == "snail":
            resolved = _resolve_snail_waypoint(waypoint, context_mgrs, world_client)
        else:
            resolved = _resolve_waypoint(waypoint, context_mgrs, world_client)
        if resolved.error is not None or resolved.x is None or resolved.y is None:
            rows.append(
                NavEditRow(
                    index=position_index,
                    place_name=waypoint.place_name,
                    true_bearing_deg=None,
                    distance_m=None,
                    mgrs=None,
                    error=resolved.error,
                )
            )
            prev_xy = None
            continue

        if prev_xy is None:
            true_bearing_deg: float | None = None
            distance_m: float | None = None
        else:
            true_bearing_deg, distance_m = leg_bearing_distance_m(
                prev_xy[0], prev_xy[1], resolved.x, resolved.y
            )
        rows.append(
            NavEditRow(
                index=position_index,
                place_name=resolved.place_name,
                true_bearing_deg=true_bearing_deg,
                distance_m=distance_m,
                mgrs=resolved.mgrs,
                error=None,
                snail=resolved.snail
                or position_to_snail(world_client.theatre, resolved.x, resolved.y),
                x=resolved.x,
                y=resolved.y,
            )
        )
        context_mgrs = resolved.mgrs
        prev_xy = (resolved.x, resolved.y)

    return rows


def _resolve_waypoint(
    waypoint: NavEditWaypoint,
    context_mgrs: str | None,
    world_client: WorldModelClient,
) -> _Resolved:
    raw_mgrs = waypoint.mgrs
    if raw_mgrs is None or not raw_mgrs.strip():
        return _Resolved(None, None, None, waypoint.place_name, "no position entered")

    full_mgrs = complete_mgrs(raw_mgrs, context_mgrs)
    if full_mgrs is None:
        return _Resolved(
            None,
            None,
            None,
            waypoint.place_name,
            f"could not read MGRS {raw_mgrs!r}",
        )

    try:
        x, y = mgrs_to_position(world_client.theatre, full_mgrs)
    except ValueError as exc:
        return _Resolved(
            None, None, None, waypoint.place_name, f"could not place MGRS: {exc}"
        )

    place_name = waypoint.place_name
    if place_name is None or not place_name.strip():
        place_name = _lookup_place_name(world_client, x, y)

    return _Resolved(x, y, full_mgrs, place_name, None)


def _resolve_snail_waypoint(
    waypoint: NavEditWaypoint,
    context_mgrs: str | None,
    world_client: WorldModelClient,
) -> _Resolved:
    """A row typed as a snail reference: placed at its cell's centre, MGRS
    worked out there, and the reference kept as typed (completed to the
    full zone form) so the pilot sees his own depth, not a deeper one."""
    raw = waypoint.snail
    if raw is None or not raw.strip():
        return _Resolved(None, None, None, waypoint.place_name, "no position entered")
    full = complete_snail(raw, context_mgrs)
    if full is None:
        return _Resolved(
            None, None, None, waypoint.place_name, f"could not read snail {raw!r}"
        )
    try:
        x, y = snail_to_position(world_client.theatre, full)
    except ValueError as exc:
        return _Resolved(
            None, None, None, waypoint.place_name, f"could not place snail: {exc}"
        )
    mgrs = position_to_mgrs(world_client.theatre, x, y)
    if mgrs is None:
        return _Resolved(
            None, None, None, waypoint.place_name, "position has no MGRS grid square"
        )
    place_name = waypoint.place_name
    if place_name is None or not place_name.strip():
        place_name = _lookup_place_name(world_client, x, y)
    return _Resolved(x, y, mgrs, place_name, None, snail=full)


def _resolve_leg_waypoint(
    waypoint: NavEditWaypoint,
    prev_xy: tuple[float, float] | None,
    world_client: WorldModelClient,
) -> _Resolved:
    course = waypoint.course_deg
    distance_km = waypoint.distance_km
    if course is None or distance_km is None:
        return _Resolved(
            None, None, None, waypoint.place_name, "course and distance both needed"
        )
    if not (math.isfinite(course) and 0.0 <= course <= 360.0):
        return _Resolved(
            None, None, None, waypoint.place_name, f"course {course:g} is not 0-360°"
        )
    if not (math.isfinite(distance_km) and 0.0 < distance_km <= MAX_LEG_KM):
        return _Resolved(
            None,
            None,
            None,
            waypoint.place_name,
            f"distance {distance_km:g} km is not 0-{MAX_LEG_KM:g} km",
        )
    if prev_xy is None:
        return _Resolved(
            None,
            None,
            None,
            waypoint.place_name,
            "previous waypoint has no position to measure from",
        )

    distance_m = distance_km * 1000.0
    x = prev_xy[0] + distance_m * math.cos(math.radians(course))
    y = prev_xy[1] + distance_m * math.sin(math.radians(course))
    mgrs = resolve_wp0_mgrs(world_client, x, y)
    if mgrs is None:
        return _Resolved(
            None, None, None, waypoint.place_name, "position has no MGRS grid square"
        )

    place_name = waypoint.place_name
    if place_name is None or not place_name.strip():
        place_name = _lookup_place_name(world_client, x, y)
    return _Resolved(x, y, mgrs, place_name, None)


def resolve_wp0_mgrs(world_client: WorldModelClient, x: float, y: float) -> str | None:
    """A position's own MGRS string -- WP0's for display and as row 1's
    shorthand-completion context, and a leg-defined row's. Converted
    in-process (`coords.position_to_mgrs`), not asked of world-model;
    `world_client` supplies only the theatre. `None` when the point has
    no MGRS."""
    return position_to_mgrs(world_client.theatre, x, y)


def _lookup_place_name(
    world_client: WorldModelClient, x: float, y: float
) -> str | None:
    """Blank `place_name` on a resolved row -- reuses `schema.
    briefing_facts._route_point_name` verbatim (not reimplemented) for
    the same "inside, or within a few hundred metres" rule the read-only
    table already applies (plan's own wording)."""
    position = world_client.get_describe_position(x, y)
    world_ref = WorldRef(position=position, name_matches=())
    return _route_point_name(world_ref)
