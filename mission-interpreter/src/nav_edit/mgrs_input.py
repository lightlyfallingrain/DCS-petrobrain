"""Shorthand MGRS completion for the pilot brief page's nav-edit field
(`plans/mi-brief-nav-edit/plan.md`): the pilot may omit the zone+band
and/or the 100 km square, exactly as read off DCS's own F10 map at
varying zoom, and the omitted part is filled in from `context_mgrs` --
itself always a complete, previously-resolved MGRS string (the nearest
preceding row that resolved successfully in `service.nav_edit.
recompute_nav_table`'s walk, or the stored route's own WP0 position for
the very first row).

**Only 5+5-digit forms are accepted** (goal-check answer 6 / Decision
U3): a 4/6/8-digit form, a missing space, or anything else this module
doesn't recognise returns `None` -- refused, never guessed-at ("sane
values, always": a wrong zone/square/precision silently assumed would
put the point hundreds of metres to kilometres away with a
confident-looking course and distance). A wrong result from a short
form that *does* parse is the pilot's own responsibility (explore
notes, goal-check answer 6) -- this module only refuses a shape it
cannot read at all, it never second-guesses a context row's own
correctness."""

from __future__ import annotations

import re

#: `"<zone><band> <square> <easting5> <northing5>"` -- the exact shape
#: `world-model/src/coordinates/mgrs.py`'s `wgs84_to_mgrs` produces, and
#: therefore the shape `context_mgrs` is always already in.
_FULL_RE = re.compile(
    r"^(?P<zone_band>\d{1,2}[A-Z])\s+(?P<square>[A-Z]{2})\s+"
    r"(?P<east>\d{5})\s+(?P<north>\d{5})$"
)
#: Zone/band omitted -- filled from `context_mgrs`'s own zone/band.
_SQUARE_ONLY_RE = re.compile(
    r"^(?P<square>[A-Z]{2})\s+(?P<east>\d{5})\s+(?P<north>\d{5})$"
)
#: Zone/band and 100 km square both omitted -- filled from
#: `context_mgrs`'s own zone/band/square.
_DIGITS_ONLY_RE = re.compile(r"^(?P<east>\d{5})\s+(?P<north>\d{5})$")


def complete_mgrs(raw: str, context_mgrs: str | None) -> str | None:
    """`raw`, completed to a full `"<zone><band> <square> <east5>
    <north5>"` string the way `world-model`'s `mgrs_to_wgs84` expects --
    or `None` if `raw` doesn't match one of the three accepted forms, or
    a shorter form needs `context_mgrs` and none usable was given."""
    text = raw.strip().upper()

    full_match = _FULL_RE.match(text)
    if full_match is not None:
        return (
            f"{full_match['zone_band']} {full_match['square']} "
            f"{full_match['east']} {full_match['north']}"
        )

    context = _parse_context(context_mgrs) if context_mgrs is not None else None

    square_match = _SQUARE_ONLY_RE.match(text)
    if square_match is not None:
        if context is None:
            return None
        zone_band, _square, _east, _north = context
        return (
            f"{zone_band} {square_match['square']} "
            f"{square_match['east']} {square_match['north']}"
        )

    digits_match = _DIGITS_ONLY_RE.match(text)
    if digits_match is not None:
        if context is None:
            return None
        zone_band, square, _east, _north = context
        return f"{zone_band} {square} {digits_match['east']} {digits_match['north']}"

    return None


def _parse_context(context_mgrs: str) -> tuple[str, str, str, str] | None:
    """Breaks an already-complete MGRS string into `(zone_band, square,
    east, north)`, or `None` if it isn't one -- `context_mgrs` is always
    supposed to be complete, but a malformed one must not raise here, it
    must just mean "no usable context"."""
    match = _FULL_RE.match(context_mgrs.strip().upper())
    if match is None:
        return None
    return match["zone_band"], match["square"], match["east"], match["north"]
