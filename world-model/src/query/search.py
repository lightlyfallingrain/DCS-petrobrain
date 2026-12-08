"""`find_place_by_name`: text-name -> position lookup over the store --
`plans/bl5-tool-api/plan.md` Decision 2. Nothing in `query/` answers "where
is the place called X" today; `describe_position` only goes the other way
(position -> description). This module is the small, deliberately-simple
addition that unblocks body-layer's `find_place` tool without body-layer
reaching into `store.reader.all_features` directly (that would break the
"go through `query`'s public API" precedent `belief.enrichment` already
established for the world-model seam).

Matching is an accent-/case-insensitive substring match over
`StoredFeature.name` (WM-M11 Stage 3, U1: an ASCII query like "Gumusler"
must match "Gümüşler"), restricted to the same place-bearing kinds
`describe_position` already treats as place-shaped: `settlement`,
`named_place`, `airfield`, `navaid`. Deliberately **not** fuzzy/synonym
matching -- "the LZ" or "the ridge to the west" will not resolve here, only
names literally close (once folded) to a stored feature's `name` field.
See the plan's Risks & Unknowns. A folded query shorter than
`_MIN_QUERY_LEN` matches nothing -- see that constant's own comment.

The SQL prefilter (`store.reader.feature_name_ascii_matches`) narrows to a
small candidate-id set entirely from `idx_feature_kind_name_ascii`'s own
leaf pages before any row's geometry is decoded -- see
`plans/wm-m11-stage3/plan.md`'s "Design: find_place_by_name query shape"
for why this is correct without SQLite's `COLLATE NOCASE` (ASCII-only)
ever entering the picture: both the stored `name_ascii` and the query text
are folded into the same space by `text_fold.fold_name` before comparison.
"""

import sqlite3
from dataclasses import dataclass

from store.models import StoredFeature
from store.reader import feature_name_ascii_matches, features_by_ids
from text_fold import fold_name

#: The same place-bearing kind list `query.describe.describe_position`
#: already treats as place-shaped (settlements, named places, airfields,
#: navaids) -- kept in sync by hand since the two modules answer different
#: questions (position->description vs. name->position) and have no shared
#: constant to import from today.
PLACE_KINDS: list[str] = ["settlement", "named_place", "airfield", "navaid"]

#: Confidence for an exact match (query folds to exactly the same text as
#: the matched feature's `name_ascii`) vs. a plain substring match --
#: deliberately simple (no fuzzy/edit-distance scoring), per the plan's
#: Decision 2/Risks note. A diacritic-insensitive match ("Gumusler"
#: against "Gümüşler") counts as exact, per U1.
_EXACT_MATCH_CONFIDENCE = 1.0
_SUBSTRING_MATCH_CONFIDENCE = 0.6

#: Shortest folded query `find_place_by_name` will search for; below this
#: it matches nothing, the same treatment as an empty query. User
#: direction, 2026-12-08: "there are no single letter place names. make 3
#: letters minimum search name lenght." Clarified the same day: "3
#: letters, after trim to remove whitespace" -- so the length is measured
#: on `text.strip()` after `fold_name`, not on the raw query (see
#: `needle_ascii` below). world-model has no tuning loader yet (root
#: `CLAUDE.md`'s "Tuning"), so this is a plain module constant rather than
#: a `tuning.*` declaration. Closes `plans/wm-m11-stage3/security-
#: review.md`'s Required Fix 1 at the source: a 1-2 character needle is
#: exactly what produced the thousands-of-rows match set that overflowed
#: `features_by_ids`'s one-bind-per-id query.
_MIN_QUERY_LEN = 3


@dataclass(frozen=True)
class PlaceMatch:
    """One `find_place_by_name` result: a representative point for a
    matched feature (its first geometry vertex for `Point` features, or the
    centroid of its vertices for `LineString`/`Polygon` features -- there is
    no "the" point for a polygon/polyline, so this is a deliberate
    approximation, not a claim of precision) plus enough identity/provenance
    to let a caller report where the answer came from."""

    name: str
    kind: str
    feature_id: int | None
    x: float
    z: float
    confidence: float
    provenance: str


def _representative_point(feature: StoredFeature) -> tuple[float, float]:
    """First vertex for a `Point` feature; centroid (mean of vertices) for
    `LineString`/`Polygon` -- see `PlaceMatch`'s docstring."""
    if feature.geom_type == "Point" or len(feature.geometry) == 1:
        return feature.geometry[0]
    sum_x = sum(point[0] for point in feature.geometry)
    sum_z = sum(point[1] for point in feature.geometry)
    count = len(feature.geometry)
    return sum_x / count, sum_z / count


def find_place_by_name(
    conn: sqlite3.Connection,
    text: str,
    kinds: list[str] | None = None,
) -> list[PlaceMatch]:
    """Accent-/case-insensitive substring match of `text` against every
    place-shaped feature's `name` in the store (`kinds`, or `PLACE_KINDS`
    by default). Empty/whitespace-only `text`, or a folded query shorter
    than `_MIN_QUERY_LEN` characters, matches nothing rather than
    returning every place (the empty-query guard mirrors `belief.tools.
    find_contact`'s same guard on the body-layer side; the length floor is
    `_MIN_QUERY_LEN`'s own user direction -- see its comment). Unnamed
    features (`name is None`, so `name_ascii is None` too) never match.
    Results are sorted exact-match-first, then by name, for a
    deterministic order -- there is no relevance ranking beyond that (no
    fuzzy score to sort by).

    `text` is folded once (`text_fold.fold_name`) and the SQL prefilter
    (`store.reader.feature_name_ascii_matches`) does the substring search
    entirely in that folded space -- the match confidence below is then
    computed from that SQL result's own `name_ascii` column, with no
    second Python-side fold, and no row's geometry is ever decoded for a
    non-match. The length floor is checked on this same folded needle, so
    a short query that folds from a longer non-ASCII name (e.g. "Ås" ->
    "as") is rejected on its folded length, not its raw one."""
    needle_ascii = fold_name(text.strip())
    if len(needle_ascii) < _MIN_QUERY_LEN:
        return []

    search_kinds = kinds if kinds is not None else PLACE_KINDS
    matched = feature_name_ascii_matches(conn, search_kinds, needle_ascii)
    if not matched:
        return []
    confidence_by_id = {
        feature_id: (
            _EXACT_MATCH_CONFIDENCE
            if name_ascii == needle_ascii
            else _SUBSTRING_MATCH_CONFIDENCE
        )
        for feature_id, name_ascii in matched
    }
    candidates = features_by_ids(conn, [feature_id for feature_id, _ in matched])

    matches: list[PlaceMatch] = []
    for feature in candidates:
        if feature.name is None or feature.id is None:
            continue
        x, z = _representative_point(feature)
        matches.append(
            PlaceMatch(
                name=feature.name,
                kind=feature.kind,
                feature_id=feature.id,
                x=x,
                z=z,
                confidence=confidence_by_id[feature.id],
                provenance=feature.provenance.get("name")
                or feature.provenance.get("geometry")
                or "unknown",
            )
        )

    matches.sort(key=lambda match: (-match.confidence, match.name.lower()))
    return matches
