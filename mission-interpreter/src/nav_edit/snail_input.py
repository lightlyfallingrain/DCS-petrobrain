"""Snail-reference input for the pilot brief page's nav-edit field (user,
2026-12-11): `"37S CU 5-8-2"` or the short `"CU 5-8-2"`, whose zone/band
is taken from `context_mgrs` (the nearest preceding resolved row, the same
context `mgrs_input.complete_mgrs` uses). Any depth 1-10; spaces around
the dashes and lower case are tolerated. Anything else -> `None`, refused,
never guessed at."""

from __future__ import annotations

import re

_SNAIL_RE = re.compile(
    r"^(?:(?P<zone_band>\d{1,2}[A-Z])\s+)?(?P<square>[A-Z]{2})\s+"
    r"(?P<digits>[1-9](?:\s*-\s*[1-9]){0,9})$"
)


def complete_snail(raw: str, context_mgrs: str | None) -> str | None:
    """`raw` as a full `"<zone><band> <square> d-d-d"` reference, or
    `None` if it is not a snail reference, or is short and no context
    zone/band is known."""
    match = _SNAIL_RE.match(raw.strip().upper())
    if match is None:
        return None
    zone_band = match["zone_band"]
    if zone_band is None:
        if not context_mgrs or not context_mgrs.split():
            return None
        zone_band = context_mgrs.split()[0]
    digits = re.sub(r"\s+", "", match["digits"])
    return f"{zone_band} {match['square']} {digits}"
