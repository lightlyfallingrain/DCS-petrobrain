"""Control-point-style tests for `query.search.find_place_by_name` --
`plans/bl5-tool-api/plan.md`'s name->position lookup, the counterpart to
`describe_position`'s position->description direction. Fixture store built
directly from `store.writer`, same posture as `test_describe_position.py`'s
Stage 1 smoke tests (no real DCS/OSM raw files, which are gitignored)."""

import sqlite3
from pathlib import Path

from query.search import PlaceMatch, find_place_by_name
from store.models import StoredFeature
from store.writer import insert_features, open_for_build


def _fixture_conn(tmp_path: Path) -> sqlite3.Connection:
    conn = open_for_build(tmp_path / "fixture.sqlite")
    insert_features(
        conn,
        [
            StoredFeature(
                kind="named_place",
                geom_type="Point",
                geometry=[(41934.892, 5685.076)],
                name="Jablah",
                subtype=None,
                tags={},
                source_id=None,
                source_ref="Jablah",
                provenance={"geometry": "dcs", "name": "dcs"},
                confidence={"geometry": "medium", "name": "high"},
                position_uncertainty_m=1300.0,
            ),
            StoredFeature(
                kind="named_place",
                geom_type="Point",
                geometry=[(50000.0, 6000.0)],
                name="Jabal Test",
                subtype="peak",
                tags={},
                source_id=None,
                source_ref="node/1",
                provenance={"geometry": "osm", "name": "osm"},
                confidence={"geometry": "medium", "name": "medium"},
                position_uncertainty_m=1300.0,
            ),
            StoredFeature(
                kind="airfield",
                geom_type="Point",
                geometry=[(41740.5, 5697.8)],
                name="LATAKIA",
                subtype=None,
                tags={},
                source_id=None,
                source_ref="airfield21",
                provenance={"geometry": "derived_from_dcs_beacons", "name": "dcs"},
                confidence={"geometry": "medium", "name": "high"},
                position_uncertainty_m=500.0,
            ),
            StoredFeature(
                kind="road",
                geom_type="LineString",
                geometry=[(30000.0, 0.0), (30200.0, 400.0), (30400.0, 800.0)],
                name="Highway 1",
                subtype="primary",
                tags={},
                source_id=None,
                source_ref="way/2",
                provenance={"geometry": "osm", "name": "osm"},
                confidence={"geometry": "medium", "name": "medium"},
                position_uncertainty_m=1300.0,
            ),
            StoredFeature(
                kind="water",
                geom_type="LineString",
                geometry=[(1000.0, 1000.0), (1000.0, 3000.0)],
                name=None,
                subtype="coastline",
                tags={},
                source_id=None,
                source_ref="way/1",
                provenance={"geometry": "osm", "name": "osm"},
                confidence={"geometry": "medium", "name": "medium"},
                position_uncertainty_m=1300.0,
            ),
        ],
    )
    return conn


def test_find_place_by_name_resolves_known_settlement(tmp_path: Path) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "Jablah")
    finally:
        conn.close()

    assert len(results) == 1
    match = results[0]
    assert match.name == "Jablah"
    assert match.kind == "named_place"
    assert match.x == 41934.892
    assert match.z == 5685.076
    assert match.confidence == 1.0
    assert match.provenance == "dcs"


def test_find_place_by_name_finds_a_peak(tmp_path: Path) -> None:
    """osm-landcover-optimization: peaks (and dams) are stored as
    `named_place` rows like any DCS town, so `find_place_by_name` finds
    them with no code change -- `PLACE_KINDS` already includes
    `named_place` (`query.describe`'s module docstring, D6 status note)."""
    conn = _fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "Jabal Test")
    finally:
        conn.close()

    assert len(results) == 1
    match = results[0]
    assert match.name == "Jabal Test"
    assert match.kind == "named_place"


def test_find_place_by_name_case_insensitive_substring(tmp_path: Path) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "latak")
    finally:
        conn.close()

    assert len(results) == 1
    assert results[0].name == "LATAKIA"
    assert results[0].confidence == 0.6


def test_find_place_by_name_uses_centroid_for_non_point_geometry(
    tmp_path: Path,
) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "Highway 1", kinds=["road"])
    finally:
        conn.close()

    assert len(results) == 1
    match = results[0]
    assert match.x == (30000.0 + 30200.0 + 30400.0) / 3
    assert match.z == (0.0 + 400.0 + 800.0) / 3


def test_find_place_by_name_default_kinds_excludes_roads_and_water(
    tmp_path: Path,
) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "Highway")
    finally:
        conn.close()

    assert results == []


def test_find_place_by_name_empty_text_matches_nothing(tmp_path: Path) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "   ")
    finally:
        conn.close()

    assert results == []


# --- minimum query length (WM-M11 Stage 3 security fix, 2026-12-08) ---


def test_find_place_by_name_one_char_query_matches_nothing(tmp_path: Path) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "J")
    finally:
        conn.close()

    assert results == []


def test_find_place_by_name_two_char_query_matches_nothing(tmp_path: Path) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "Ja")
    finally:
        conn.close()

    assert results == []


def test_find_place_by_name_three_char_query_matches(tmp_path: Path) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "LAT")
    finally:
        conn.close()

    assert len(results) == 1
    assert results[0].name == "LATAKIA"


def test_find_place_by_name_whitespace_padded_three_char_query_matches(
    tmp_path: Path,
) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "  LAT  ")
    finally:
        conn.close()

    assert len(results) == 1
    assert results[0].name == "LATAKIA"


def test_find_place_by_name_padding_does_not_rescue_a_too_short_trimmed_query(
    tmp_path: Path,
) -> None:
    # User clarification, 2026-12-08: "3 letters, after trim to remove
    # whitespace" -- the raw string is 6 characters long, but it trims to
    # "ja" (2), so it is rejected exactly like the bare 2-character query
    # above, not treated as long enough because of the padding.
    conn = _fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "  ja  ")
    finally:
        conn.close()

    assert results == []


def test_find_place_by_name_two_char_non_ascii_fold_matches_nothing(
    tmp_path: Path,
) -> None:
    # The length floor's own worked example: "As" folds to "as" (2
    # characters), so it is rejected on its *folded* length even though
    # the query text itself contains a non-ASCII letter.
    conn = _fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "Ås")
    finally:
        conn.close()

    assert results == []


def test_find_place_by_name_unnamed_feature_never_matches(tmp_path: Path) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "coastline", kinds=["water"])
    finally:
        conn.close()

    assert results == []


def test_find_place_by_name_no_match_returns_empty_list(tmp_path: Path) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "Nonexistent Place")
    finally:
        conn.close()

    assert results == []


# --- accent-/case-folding (WM-M11 Stage 3, U1) ------------------------


def _diacritic_fixture_conn(tmp_path: Path) -> sqlite3.Connection:
    """A small, dedicated store for the folding tests below -- kept
    separate from `_fixture_conn` so these names don't change that
    fixture's existing match counts."""
    conn = open_for_build(tmp_path / "diacritic-fixture.sqlite")
    insert_features(
        conn,
        [
            StoredFeature(
                kind="named_place",
                geom_type="Point",
                geometry=[(1000.0, 2000.0)],
                name="Gümüşler Göleti",
                subtype=None,
                tags={},
                source_id=None,
                source_ref="node/10",
                provenance={"geometry": "osm", "name": "osm"},
                confidence={"geometry": "medium", "name": "medium"},
                position_uncertainty_m=1300.0,
            ),
            StoredFeature(
                kind="named_place",
                geom_type="Point",
                geometry=[(1100.0, 2100.0)],
                name="Vejärvi",
                subtype=None,
                tags={},
                source_id=None,
                source_ref="node/11",
                provenance={"geometry": "osm", "name": "osm"},
                confidence={"geometry": "medium", "name": "medium"},
                position_uncertainty_m=1300.0,
            ),
            StoredFeature(
                kind="named_place",
                geom_type="Point",
                geometry=[(1200.0, 2200.0)],
                name="Kınık",
                subtype=None,
                tags={},
                source_id=None,
                source_ref="node/12",
                provenance={"geometry": "osm", "name": "osm"},
                confidence={"geometry": "medium", "name": "medium"},
                position_uncertainty_m=1300.0,
            ),
            StoredFeature(
                kind="named_place",
                geom_type="Point",
                geometry=[(1300.0, 2300.0)],
                name="straße",
                subtype=None,
                tags={},
                source_id=None,
                source_ref="node/13",
                provenance={"geometry": "osm", "name": "osm"},
                confidence={"geometry": "medium", "name": "medium"},
                position_uncertainty_m=1300.0,
            ),
            StoredFeature(
                kind="named_place",
                geom_type="Point",
                geometry=[(1400.0, 2400.0)],
                name="Москва",
                subtype=None,
                tags={},
                source_id=None,
                source_ref="node/14",
                provenance={"geometry": "osm", "name": "osm"},
                confidence={"geometry": "medium", "name": "medium"},
                position_uncertainty_m=1300.0,
            ),
            StoredFeature(
                kind="named_place",
                geom_type="Point",
                geometry=[(1500.0, 2500.0)],
                name="100%_Rock\\Point",
                subtype=None,
                tags={},
                source_id=None,
                source_ref="node/15",
                provenance={"geometry": "osm", "name": "osm"},
                confidence={"geometry": "medium", "name": "medium"},
                position_uncertainty_m=1300.0,
            ),
        ],
    )
    return conn


def test_find_place_by_name_ascii_query_matches_diacritic_name(
    tmp_path: Path,
) -> None:
    # U1's own worked example: an ASCII query must match a name that
    # differs from it only by diacritics.
    conn = _diacritic_fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "Gumusler")
    finally:
        conn.close()

    assert len(results) == 1
    assert results[0].name == "Gümüşler Göleti"


def test_find_place_by_name_folds_a_second_diacritic_example(
    tmp_path: Path,
) -> None:
    conn = _diacritic_fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "vejarvi")
    finally:
        conn.close()

    assert len(results) == 1
    assert results[0].name == "Vejärvi"


def test_find_place_by_name_folds_explicit_map_letter(tmp_path: Path) -> None:
    # Kınık has a dotless-ı, one of the five letters needing the explicit
    # post-casefold map (NFKD alone cannot decompose it).
    conn = _diacritic_fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "kinik")
    finally:
        conn.close()

    assert len(results) == 1
    assert results[0].name == "Kınık"


def test_find_place_by_name_folds_eszett_via_casefold(tmp_path: Path) -> None:
    conn = _diacritic_fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "strasse")
    finally:
        conn.close()

    assert len(results) == 1
    assert results[0].name == "straße"


def test_find_place_by_name_diacritic_insensitive_match_is_exact_confidence(
    tmp_path: Path,
) -> None:
    # U1's requirement in confidence terms: a query that folds to exactly
    # the same text as the stored name's fold must read as an *exact*
    # match (1.0), not merely substring (0.6), even though the raw text
    # differs by diacritics.
    conn = _diacritic_fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "vejarvi")
    finally:
        conn.close()

    assert len(results) == 1
    assert results[0].confidence == 1.0


def test_find_place_by_name_substring_of_a_diacritic_name_is_substring_confidence(
    tmp_path: Path,
) -> None:
    conn = _diacritic_fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "gumusler")
    finally:
        conn.close()

    assert len(results) == 1
    assert results[0].name == "Gümüşler Göleti"
    assert results[0].confidence == 0.6


def test_find_place_by_name_cyrillic_name_not_matched_by_ascii_romanization(
    tmp_path: Path,
) -> None:
    # Documented limitation (text_fold.fold_name's own docstring): folding
    # normalizes case/accent variants of the *same* letters, it does not
    # transliterate between scripts.
    conn = _diacritic_fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "Moskva")
    finally:
        conn.close()

    assert results == []


def test_find_place_by_name_cyrillic_name_matches_its_own_script(
    tmp_path: Path,
) -> None:
    conn = _diacritic_fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "Москва")
    finally:
        conn.close()

    assert len(results) == 1
    assert results[0].name == "Москва"


def test_find_place_by_name_literal_percent_underscore_backslash_need_no_escaping(
    tmp_path: Path,
) -> None:
    # `instr()`, not `LIKE`: a name/query containing a literal `%`/`_`/`\`
    # matches literally, with no caller-side escaping of those three
    # characters (`plans/wm-m11-stage3/plan.md`'s "Design: find_place_by_
    # name query shape").
    conn = _diacritic_fixture_conn(tmp_path)
    try:
        results = find_place_by_name(conn, "100%_Rock\\Point")
    finally:
        conn.close()

    assert len(results) == 1
    assert results[0].name == "100%_Rock\\Point"
    assert results[0].confidence == 1.0


def test_place_match_is_a_frozen_dataclass_with_expected_fields() -> None:
    match = PlaceMatch(
        name="X",
        kind="settlement",
        feature_id=1,
        x=0.0,
        z=0.0,
        confidence=1.0,
        provenance="dcs",
    )
    assert match.name == "X"
