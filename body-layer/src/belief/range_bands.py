"""The spoken range bands -- one table for what Petrovich says about range
and when a watched contact's range is news.

User direction, 2026-12-06: *"All contacts regardless of
group/classification/type should use the "(very) far/close/medium range".
What those ranges are, has been specified in some item."* The item is
BL-13's report grammar (decision 12): near < 2 km, medium distance 2-5 km,
far 5 km+, with the older "very close" under 0.5 km (2026-09-19). Then, for
a watched contact's "Getting closer"/"Moving away" line: *"yes, do it"* to
firing it only when the band changes, not at every whole kilometre.

A leaf module so `belief.contacts` (the crossing) and `belief.speech` (the
words) read the same edges without importing each other."""

from __future__ import annotations

from typing import Final

#: Band edges in metres, ascending. Band `i` is `[EDGES_M[i-1], EDGES_M[i])`;
#: an edge belongs to the band above it, as the report filter's half-open
#: bands do.
VERY_CLOSE_RANGE_M: Final[float] = 500.0
CLOSE_RANGE_M: Final[float] = 2000.0
FAR_RANGE_M: Final[float] = 5000.0
EDGES_M: Final[tuple[float, ...]] = (VERY_CLOSE_RANGE_M, CLOSE_RANGE_M, FAR_RANGE_M)

#: The spoken word for each band index.
WORDS: Final[tuple[str, ...]] = ("very close", "close", "medium distance", "far")


def band_index(range_m: float) -> int:
    """0 very close, 1 close, 2 medium distance, 3 far."""
    return sum(1 for edge in EDGES_M if range_m >= edge)


def band_word(range_m: float) -> str:
    return WORDS[band_index(range_m)]


def edge_between(band_a: int, band_b: int) -> float:
    """The edge in metres a crossing from `band_a` to `band_b` passed first:
    for adjacent bands their shared edge; for a jump of several bands in one
    tick, the edge just above the nearer band."""
    return EDGES_M[min(band_a, band_b)]
