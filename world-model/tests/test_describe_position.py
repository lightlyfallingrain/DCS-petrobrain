"""Smoke test for `query.describe_position` against a small fixture store
built directly from `store.writer` (not from real DCS/OSM raw files, which
are gitignored).

This is Stage 1's "does it answer without crashing, with the four honesty
rules visibly respected" check. The full control-point tolerance-band test
against the real Latakia data (per
`plans/m5-first-persistent-model/plan.md`'s test spec) is Stage 4's job,
once the roadnet layer (already wired since Stage 2) and the elevation/
surface-type probe grid have real data to compare against -- Stage 4 is
also where a *real* fixture (hardcoded literals from a live probe run, not
synthetic) belongs, per `world-model/docs/CONVENTIONS.md`.

Stage 3 adds `test_describe_position_reads_elevation_and_surface_type_from_
a_built_grid`, confirming the wiring (`store.reader.sample_grid` ->
`elevation.dcs_m` / `surface_type.value`) actually works end to end against
a small **synthetic** grid built directly via `store.writer.insert_grid` --
this is a wiring test, not a claim about real DCS terrain, so a synthetic
grid is appropriate here (contrast `test_ingest_probe.py`'s docstring on why
`elevation.dcs_grid` itself still needs a real fixture once one exists).

Stage 4 adds the control-point tolerance-band test
(`test_describe_position_control_point_latakia_arp`), the full 6-8 point
manual spot-check table and the airfield/cross-subsystem/OSM-displacement
checks called for in `plans/m5-first-persistent-model/checklist.md` live in
`world-model/research/2026-09-04-m5-stage4-validation.md` and
`tools/analyze_m5_stage4_validation.py` -- both require the real, gitignored
`data/world-model/latakia-20km.sqlite`, so they cannot be pinned as CI
tests (per the project's "real DCS files are gitignored, test fixtures must
be hardcoded literals" rule). The control-point test below is the one part
of Stage 4 that *is* pinnable in CI: it needs only `tests/control_points.py`
-- an independent, non-DCS-derived source (published real-world ARPs) -- and
`describe_position`'s pure `coordinates.dcs_to_wgs84` call, not any store
content.

M8 adds the probe-then-base fallback control-point test
(`test_describe_position_probe_store_answers_inside_probed_cell_falls_back_
outside`) plus the "absent probe store behaves exactly as before" and
"no probe store at all reports coverage honestly" checks -- see
`plans/m8-incremental-store/plan.md`'s Implementation Plan step 3.

osm-landcover-optimization (Design D6) adds: `nearest_road_osm`'s removal
(`PositionDescription` no longer has the attribute at all); `inside_landcover`'s
smallest-area precedence and its "a point inside a hole with nothing else
mapped there answers None" case; `inside_settlement`'s named-over-unnamed
tie-break; and `nearest_coastline.side` on both sides of a synthetic
coastline. These use their own small, self-contained fixture
(`_fixture_conn_landcover`) rather than `_fixture_conn`'s ARP-centred one, to
keep the new polygons' coordinates simple to reason about by hand.
"""

import sqlite3
from pathlib import Path

from control_points import CONTROL_POINTS, haversine_distance_m
from probe_store.models import ChunkStatus
from probe_store.writer import (
    open_probe_store,
    upsert_chunk_coverage,
    upsert_grid_samples,
)
from query import describe_position
from store.chunks import chunk_index_for
from store.models import ElevationGrid, Region, StoredFeature, SurfaceGrid
from store.schema import SCHEMA_VERSION
from store.writer import insert_features, insert_grid, insert_region, open_for_build


def _fixture_conn(tmp_path: Path) -> sqlite3.Connection:
    conn = open_for_build(tmp_path / "fixture.sqlite")
    insert_region(
        conn,
        Region(
            name="latakia-20km",
            theatre="Syria",
            centre_x=44934.892,
            centre_z=5685.076,
            half_extent_x_m=10000.0,
            half_extent_z_m=10000.0,
            built_at="2026-09-04T00:00:00+00:00",
        ),
    )
    insert_features(
        conn,
        [
            StoredFeature(
                kind="named_place",
                geom_type="Point",
                geometry=[(41934.892, 5685.076)],
                name="Jablah",
                subtype=None,
                tags={"display_name": "Jablah"},
                source_id=None,
                source_ref="Jablah",
                provenance={"geometry": "dcs", "name": "dcs"},
                confidence={"geometry": "medium", "name": "high"},
                position_uncertainty_m=1300.0,
            ),
            StoredFeature(
                kind="airfield",
                geom_type="Point",
                geometry=[(41740.5, 5697.8)],
                name="LATAKIA",
                subtype=None,
                tags={"derivation": "runway_axis_midpoint"},
                source_id=None,
                source_ref="airfield21",
                provenance={"geometry": "derived_from_dcs_beacons", "name": "dcs"},
                confidence={"geometry": "medium", "name": "high"},
                position_uncertainty_m=500.0,
            ),
            StoredFeature(
                kind="water",
                geom_type="LineString",
                geometry=[(30000.0, 0.0), (30000.0, 20000.0)],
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


def test_describe_position_runs_without_crashing_at_arp(tmp_path: Path) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        result = describe_position(conn, "Syria", 41934.892, 5685.076)
    finally:
        conn.close()

    assert result.theatre == "Syria"
    assert result.region is not None
    assert result.region.name == "latakia-20km"


def test_describe_position_finds_nearby_named_place(tmp_path: Path) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        result = describe_position(conn, "Syria", 41934.892, 5685.076)
    finally:
        conn.close()

    names = [p.name for p in result.named_places_within_radius]
    assert "Jablah" in names


def test_describe_position_reports_absence_as_none_far_outside_coverage(
    tmp_path: Path,
) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        # Far from every fixture feature and outside every search radius.
        result = describe_position(conn, "Syria", 5_000_000.0, 5_000_000.0)
    finally:
        conn.close()

    assert result.nearest_settlement is None
    assert result.nearest_airfield is None
    assert result.named_places_within_radius == []
    assert result.elevation.dcs_m is None
    assert result.surface_type.value is None


def test_describe_position_every_present_field_carries_provenance(
    tmp_path: Path,
) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        result = describe_position(conn, "Syria", 41934.892, 5685.076)
    finally:
        conn.close()

    if result.nearest_airfield is not None:
        assert result.nearest_airfield.provenance
    if result.nearest_water is not None:
        assert result.nearest_water.provenance
    for place in result.named_places_within_radius:
        assert place.provenance


_ARP_X = 41934.892
_ARP_Z = 5685.076
_GRID_SPACING_M = 500.0
_GRID_ORIGIN_X = _ARP_X - _GRID_SPACING_M
_GRID_ORIGIN_Z = _ARP_Z - _GRID_SPACING_M


def _fixture_conn_with_grid(tmp_path: Path) -> sqlite3.Connection:
    """`_fixture_conn`'s store plus a small 3x3 elevation/surface_type grid
    centred exactly on the ARP fixture point (row=1, col=1), so
    `sample_grid`'s bilinear/nearest-cell lookup at the ARP resolves to a
    single known cell rather than an interpolated blend -- see the module
    docstring."""
    conn = _fixture_conn(tmp_path)
    elevation_samples: list[list[float | None]] = [
        [10.0, 20.0, 30.0],
        [40.0, 123.4, 60.0],
        [70.0, 80.0, 90.0],
    ]
    surface_samples: list[list[int | None]] = [
        [1, 1, 1],
        [1, 4, 1],
        [1, 1, 3],
    ]
    insert_grid(
        conn,
        ElevationGrid(
            origin_x=_GRID_ORIGIN_X,
            origin_z=_GRID_ORIGIN_Z,
            spacing_m=_GRID_SPACING_M,
            n_rows=3,
            n_cols=3,
            source_id=None,
            provenance="dcs_probe",
            stats={"points_expected": 9, "points_received": 9, "srtm": None},
            samples=elevation_samples,
        ),
    )
    insert_grid(
        conn,
        SurfaceGrid(
            origin_x=_GRID_ORIGIN_X,
            origin_z=_GRID_ORIGIN_Z,
            spacing_m=_GRID_SPACING_M,
            n_rows=3,
            n_cols=3,
            source_id=None,
            provenance="dcs_probe",
            stats={"points_expected": 9, "points_received": 9, "counts": {"ROAD": 1}},
            samples=surface_samples,
        ),
    )
    return conn


def test_describe_position_reads_elevation_and_surface_type_from_a_built_grid(
    tmp_path: Path,
) -> None:
    conn = _fixture_conn_with_grid(tmp_path)
    try:
        result = describe_position(conn, "Syria", _ARP_X, _ARP_Z)
    finally:
        conn.close()

    assert result.elevation.dcs_m == 123.4
    assert result.elevation.source == "dcs_probe"
    assert result.elevation.confidence == "high"
    # SRTM comparison is metadata-only (grid stats), never a per-point
    # lookup this function performs -- see the query.describe module
    # docstring and build.ingest_probe's.
    assert result.elevation.external_m is None
    assert result.elevation.delta_m is None

    assert result.surface_type.value == "ROAD"
    assert result.surface_type.provenance == "dcs_probe"
    assert result.surface_type.sampled_at_m == _GRID_SPACING_M


def test_describe_position_grid_absent_still_reports_null(tmp_path: Path) -> None:
    """Without `_fixture_conn_with_grid`'s grid rows, elevation/surface_type
    stay the explicit-absence `None` that Stage 1/2 already established --
    confirming the wiring didn't change behavior for a store with no probe
    data, only added it for a store that has some."""
    conn = _fixture_conn(tmp_path)
    try:
        result = describe_position(conn, "Syria", _ARP_X, _ARP_Z)
    finally:
        conn.close()

    assert result.elevation.dcs_m is None
    assert result.surface_type.value is None


def test_describe_position_nearby_ridge_and_valley_absent_without_terrain_features(
    tmp_path: Path,
) -> None:
    """Stage 1/2's rule (elevation/surface_type stayed `None` before
    `build.ingest_probe` ran) applies identically to M6's ridge/valley
    fields: absence is reported as absence, not a guess, when no
    `kind="ridge"`/`"valley"` rows exist in the store."""
    conn = _fixture_conn(tmp_path)
    try:
        result = describe_position(conn, "Syria", _ARP_X, _ARP_Z)
    finally:
        conn.close()

    assert result.nearby_ridges is None
    assert result.nearby_valleys is None


def test_describe_position_finds_nearby_ridge_and_valley_features(
    tmp_path: Path,
) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        insert_features(
            conn,
            [
                StoredFeature(
                    kind="ridge",
                    geom_type="LineString",
                    geometry=[(_ARP_X - 200.0, _ARP_Z), (_ARP_X + 200.0, _ARP_Z)],
                    name=None,
                    subtype=None,
                    tags={
                        "elevation_range_m": [150.0, 200.0],
                        "orientation_deg": 90.0,
                        "cell_count": 5,
                    },
                    source_id=None,
                    source_ref="ridge_0",
                    provenance={"geometry": "dcs_derived"},
                    confidence={"geometry": "low"},
                    position_uncertainty_m=500.0,
                ),
                StoredFeature(
                    kind="valley",
                    geom_type="LineString",
                    geometry=[
                        (_ARP_X, _ARP_Z - 200.0),
                        (_ARP_X, _ARP_Z + 200.0),
                    ],
                    name=None,
                    subtype=None,
                    tags={
                        "elevation_range_m": [10.0, 30.0],
                        "orientation_deg": 0.0,
                        "cell_count": 5,
                    },
                    source_id=None,
                    source_ref="valley_0",
                    provenance={"geometry": "dcs_derived"},
                    confidence={"geometry": "low"},
                    position_uncertainty_m=500.0,
                ),
            ],
        )

        result = describe_position(conn, "Syria", _ARP_X, _ARP_Z)
    finally:
        conn.close()

    assert result.nearby_ridges is not None
    assert result.nearby_ridges.provenance == "dcs_derived"
    assert result.nearby_ridges.confidence == "low"
    assert result.nearby_ridges.orientation_deg == 90.0
    assert result.nearby_ridges.elevation_range_m == [150.0, 200.0]

    assert result.nearby_valleys is not None
    assert result.nearby_valleys.provenance == "dcs_derived"
    assert result.nearby_valleys.elevation_range_m == [10.0, 30.0]


def test_describe_position_control_point_latakia_arp(tmp_path: Path) -> None:
    """Control-point test, non-circular per `plans/m5-first-persistent-
    model/plan.md`'s repeated emphasis (never validate DCS-derived data
    against DCS-derived data, M1 Finding 2): `describe_position`'s `lat`/
    `lon` for OSLK's live-DCS `(dcs_x, dcs_z)` must land within
    `expected_max_residual_m` of the *independently published* real-world
    ARP -- a tolerance band, not an exact-value assertion (M1's DCS-terrain-
    art placement error is real and expected, not something to hide).
    Store content is irrelevant to this check (see module docstring) --
    an empty-but-valid store is enough since `lat`/`lon` come purely from
    `coordinates.dcs_to_wgs84`."""
    conn = open_for_build(tmp_path / "control_point_fixture.sqlite")
    try:
        oslk = next(cp for cp in CONTROL_POINTS if cp.name.startswith("Bassel"))
        result = describe_position(conn, oslk.theatre, oslk.dcs_x, oslk.dcs_z)

        residual_m = haversine_distance_m(
            result.lat, result.lon, oslk.real_lat, oslk.real_lon
        )
        assert residual_m <= oslk.expected_max_residual_m
    finally:
        conn.close()


def test_describe_position_control_points_spread_across_theatre(
    tmp_path: Path,
) -> None:
    """M7 Stage 1: the same non-circular tolerance-band check as
    `test_describe_position_control_point_latakia_arp`, but over every
    control point in `tests/control_points.py` -- Damascus, Latakia,
    Beirut, Aleppo -- rather than Latakia alone. This is the "correctness
    checked at more than one location once the store covers the whole
    theatre" coverage `plans/m7-full-theatre-pipeline/plan.md` Stage 1
    calls for. Store content is irrelevant here too (see the module
    docstring and the Latakia-only test above) -- `lat`/`lon` come purely
    from `coordinates.dcs_to_wgs84`, so an empty-but-valid store answers
    for any point regardless of theatre location."""
    conn = open_for_build(tmp_path / "control_points_fixture.sqlite")
    try:
        for point in CONTROL_POINTS:
            result = describe_position(conn, point.theatre, point.dcs_x, point.dcs_z)
            residual_m = haversine_distance_m(
                result.lat, result.lon, point.real_lat, point.real_lon
            )
            assert residual_m <= point.expected_max_residual_m, (
                f"{point.name}: residual {residual_m:.1f}m exceeds "
                f"{point.expected_max_residual_m:.1f}m"
            )
    finally:
        conn.close()


def test_describe_position_elevation_source_reports_srtm_not_dcs(
    tmp_path: Path,
) -> None:
    """M7 Stage 2's core provenance invariant, proven end to end through
    `describe_position` rather than just at the store-reader layer (see
    `tests/test_store_reader.py::test_grid_provenance_distinguishes_srtm_
    from_dcs_probe`): a store whose `elevation` grid was built from SRTM
    must report `elevation.source == "srtm"`, never the `"dcs_probe"` label
    a DCS-live-probe-built grid would carry (see the next test) -- the two
    sources must never collapse into one undifferentiated answer."""
    conn = _fixture_conn(tmp_path)
    try:
        insert_grid(
            conn,
            ElevationGrid(
                origin_x=_GRID_ORIGIN_X,
                origin_z=_GRID_ORIGIN_Z,
                spacing_m=_GRID_SPACING_M,
                n_rows=3,
                n_cols=3,
                source_id=None,
                provenance="srtm",
                stats={"points_expected": 9, "points_sampled": 9},
                samples=[
                    [10.0, 20.0, 30.0],
                    [40.0, 111.0, 60.0],
                    [70.0, 80.0, 90.0],
                ],
            ),
        )
        result = describe_position(conn, "Syria", _ARP_X, _ARP_Z)
    finally:
        conn.close()

    assert result.elevation.dcs_m == 111.0
    assert result.elevation.source == "srtm"
    assert result.elevation.source != "dcs_probe"


def test_describe_position_elevation_source_reports_dcs_probe_not_srtm(
    tmp_path: Path,
) -> None:
    """The other half of the invariant above: a store whose `elevation`
    grid was built from the DCS live probe must report `"dcs_probe"`, never
    `"srtm"` -- confirms this isn't a hardcoded flip to a new constant but
    an actual read of the grid's own recorded source (uses
    `_fixture_conn_with_grid`, which already builds a `"dcs_probe"`-tagged
    grid, per the Stage 1/2 fixture above)."""
    conn = _fixture_conn_with_grid(tmp_path)
    try:
        result = describe_position(conn, "Syria", _ARP_X, _ARP_Z)
    finally:
        conn.close()

    assert result.elevation.source == "dcs_probe"
    assert result.elevation.source != "srtm"


def test_describe_position_probe_store_answers_inside_probed_cell_falls_back_outside(
    tmp_path: Path,
) -> None:
    """M8 control-point test: a base store with a `dcs_probe` elevation
    grid, plus a probe store with exactly one written cell, must return the
    probe value at that cell and the base grid's (interpolated) value
    everywhere else in the same chunk -- each labelled by `elevation.
    source`, never silently blended."""
    conn = _fixture_conn_with_grid(tmp_path)
    probe_path = tmp_path / "probe.sqlite"
    chunk_ix, chunk_iz = chunk_index_for(_ARP_X, _ARP_Z)
    probe_conn = open_probe_store(probe_path, "Syria", SCHEMA_VERSION)
    try:
        upsert_grid_samples(
            probe_conn,
            "elevation",
            100.0,
            {(round(_ARP_X / 100.0), round(_ARP_Z / 100.0)): 999.0},
            None,
            "dcs_probe",
        )
        upsert_chunk_coverage(
            probe_conn, "elevation", chunk_ix, chunk_iz, ChunkStatus.QUERIED_WITH_DATA
        )
    finally:
        probe_conn.close()

    try:
        result_inside = describe_position(
            conn, "Syria", _ARP_X, _ARP_Z, probe_db_path=probe_path
        )
        result_outside = describe_position(
            conn, "Syria", _ARP_X + 250.0, _ARP_Z, probe_db_path=probe_path
        )
    finally:
        conn.close()

    assert result_inside.elevation.dcs_m == 999.0
    assert result_inside.elevation.source == "probe"
    assert result_inside.elevation.coverage == "queried_with_data"

    assert result_outside.elevation.dcs_m != 999.0
    assert result_outside.elevation.source == "dcs_probe"
    assert result_outside.elevation.coverage == "queried_with_data"


def test_describe_position_probe_store_wrong_theatre_falls_back_to_base(
    tmp_path: Path,
) -> None:
    """Reviewer-reproduced gap (`plans/m8-incremental-store/review.md`
    Required Fix #1): a probe store built for a *different* theatre, but
    with a matching `PROBE_SCHEMA_VERSION`, must not be silently trusted --
    `check_probe_schema_version` alone would let this through.
    `describe_position` must fall back to base-only, exactly as if
    `probe_db_path` had been absent, never answer with the wrong store's
    data labelled `source="probe"`."""
    conn = _fixture_conn_with_grid(tmp_path)
    probe_path = tmp_path / "probe.sqlite"
    chunk_ix, chunk_iz = chunk_index_for(_ARP_X, _ARP_Z)
    # Same schema version, same chunk lattice, but built for "Kola" --
    # exactly the reviewer's reproduction.
    probe_conn = open_probe_store(probe_path, "Kola", SCHEMA_VERSION)
    try:
        upsert_grid_samples(
            probe_conn,
            "elevation",
            100.0,
            {(round(_ARP_X / 100.0), round(_ARP_Z / 100.0)): 999.0},
            None,
            "dcs_probe",
        )
        upsert_chunk_coverage(
            probe_conn, "elevation", chunk_ix, chunk_iz, ChunkStatus.QUERIED_WITH_DATA
        )
    finally:
        probe_conn.close()

    try:
        result = describe_position(
            conn, "Syria", _ARP_X, _ARP_Z, probe_db_path=probe_path
        )
    finally:
        conn.close()

    assert result.elevation.dcs_m != 999.0
    assert result.elevation.source == "dcs_probe"
    assert result.elevation.coverage == "no_probe_store"


def test_describe_position_probe_store_wrong_chunk_lattice_falls_back_to_base(
    tmp_path: Path,
) -> None:
    """Same gap, different mismatched field: a probe store built at a
    different `chunk_size_m` must also be refused, not just a different
    theatre."""
    conn = _fixture_conn_with_grid(tmp_path)
    probe_path = tmp_path / "probe.sqlite"
    probe_conn = open_probe_store(
        probe_path, "Syria", SCHEMA_VERSION, chunk_size_m=1000.0
    )
    try:
        upsert_grid_samples(
            probe_conn,
            "elevation",
            100.0,
            {(round(_ARP_X / 100.0), round(_ARP_Z / 100.0)): 999.0},
            None,
            "dcs_probe",
        )
    finally:
        probe_conn.close()

    try:
        result = describe_position(
            conn, "Syria", _ARP_X, _ARP_Z, probe_db_path=probe_path
        )
    finally:
        conn.close()

    assert result.elevation.dcs_m != 999.0
    assert result.elevation.coverage == "no_probe_store"


def test_describe_position_probe_store_stale_base_schema_version_falls_back_to_base(
    tmp_path: Path,
) -> None:
    """A probe store recorded against a base `SCHEMA_VERSION` that no
    longer matches the base store actually being queried (e.g. the base
    store was rebuilt after a schema bump) must also be refused."""
    conn = _fixture_conn_with_grid(tmp_path)
    probe_path = tmp_path / "probe.sqlite"
    # base_schema_version=999 will never match the live base store's real
    # `store.schema.SCHEMA_VERSION`.
    probe_conn = open_probe_store(probe_path, "Syria", 999)
    try:
        upsert_grid_samples(
            probe_conn,
            "elevation",
            100.0,
            {(round(_ARP_X / 100.0), round(_ARP_Z / 100.0)): 999.0},
            None,
            "dcs_probe",
        )
    finally:
        probe_conn.close()

    try:
        result = describe_position(
            conn, "Syria", _ARP_X, _ARP_Z, probe_db_path=probe_path
        )
    finally:
        conn.close()

    assert result.elevation.dcs_m != 999.0
    assert result.elevation.coverage == "no_probe_store"


def test_describe_position_absent_probe_store_behaves_exactly_as_before(
    tmp_path: Path,
) -> None:
    """A `probe_db_path` that does not exist on disk must degrade to
    exactly today's (pre-M8) behaviour for every field but `coverage`."""
    conn = _fixture_conn_with_grid(tmp_path)
    missing_probe_path = tmp_path / "does-not-exist-probe.sqlite"
    try:
        with_probe_arg = describe_position(
            conn, "Syria", _ARP_X, _ARP_Z, probe_db_path=missing_probe_path
        )
        without_probe_arg = describe_position(conn, "Syria", _ARP_X, _ARP_Z)
    finally:
        conn.close()

    assert with_probe_arg.elevation.dcs_m == without_probe_arg.elevation.dcs_m == 123.4
    assert (
        with_probe_arg.elevation.source
        == without_probe_arg.elevation.source
        == "dcs_probe"
    )
    assert with_probe_arg.elevation.coverage == "no_probe_store"
    assert without_probe_arg.elevation.coverage == "no_probe_store"


def test_describe_position_no_probe_store_reports_coverage_honestly(
    tmp_path: Path,
) -> None:
    conn = _fixture_conn(tmp_path)
    try:
        result = describe_position(conn, "Syria", _ARP_X, _ARP_Z)
    finally:
        conn.close()

    assert result.elevation.coverage == "no_probe_store"
    assert result.surface_type.coverage == "no_probe_store"


# --- osm-landcover-optimization (Design D6) ---------------------------


def _landcover_feature(
    geometry: list[tuple[float, float]],
    landcover_class: str,
    area_m2: float,
    inner_rings: list[list[list[float]]] | None = None,
) -> StoredFeature:
    tags: dict[str, object] = {"landcover_class": landcover_class, "area_m2": area_m2}
    if inner_rings is not None:
        tags["inner_rings"] = inner_rings
    return StoredFeature(
        kind="landcover",
        geom_type="Polygon",
        geometry=geometry,
        name=None,
        subtype=landcover_class,
        tags=tags,
        source_id=None,
        source_ref=None,
        provenance={"geometry": "osm", "name": "osm"},
        confidence={"geometry": "medium", "name": "medium"},
        position_uncertainty_m=1300.0,
    )


def _settlement_feature(
    geometry: list[tuple[float, float]],
    name: str | None,
    subtype: str,
    area_m2: float,
) -> StoredFeature:
    return StoredFeature(
        kind="settlement",
        geom_type="Polygon",
        geometry=geometry,
        name=name,
        subtype=subtype,
        tags={"area_m2": area_m2},
        source_id=None,
        source_ref=None,
        provenance={"geometry": "osm", "name": "osm"},
        confidence={"geometry": "medium", "name": "medium"},
        position_uncertainty_m=1300.0,
    )


def _fixture_conn_landcover(tmp_path: Path) -> sqlite3.Connection:
    """A small, self-contained store (not the ARP-centred `_fixture_conn`)
    covering D6's new/changed `describe_position` fields: a forest polygon
    with a hole and a smaller nested fields polygon (smallest-area
    precedence + hole-with-nothing-mapped), an unnamed-but-larger settlement
    overlapping a named-but-smaller one (named-over-unnamed precedence), and
    a coastline line (side-of-line)."""
    conn = open_for_build(tmp_path / "landcover_fixture.sqlite")
    insert_region(
        conn,
        Region(
            name="landcover-test-region",
            theatre="Syria",
            centre_x=0.0,
            centre_z=0.0,
            half_extent_x_m=10000.0,
            half_extent_z_m=10000.0,
            built_at="2026-09-13T00:00:00+00:00",
        ),
    )
    insert_features(
        conn,
        [
            # A 200x200 forest with a 30x30 hole at (60,60)-(90,90).
            _landcover_feature(
                geometry=[(0.0, 0.0), (200.0, 0.0), (200.0, 200.0), (0.0, 200.0)],
                landcover_class="forest",
                area_m2=40000.0,
                inner_rings=[[[60.0, 60.0], [90.0, 60.0], [90.0, 90.0], [60.0, 90.0]]],
            ),
            # A small fields polygon nested inside the forest, away from
            # the hole -- smaller area, should win at a point inside both.
            _landcover_feature(
                geometry=[(20.0, 20.0), (50.0, 20.0), (50.0, 50.0), (20.0, 50.0)],
                landcover_class="fields",
                area_m2=900.0,
            ),
            # A small, unnamed settlement...
            _settlement_feature(
                geometry=[
                    (300.0, 300.0),
                    (320.0, 300.0),
                    (320.0, 320.0),
                    (300.0, 320.0),
                ],
                name=None,
                subtype="built_up",
                area_m2=400.0,
            ),
            # ...nested inside a larger, but *named*, settlement -- named
            # must win despite being the bigger polygon (D6's tie-break
            # order is named-first, area second, not the reverse).
            _settlement_feature(
                geometry=[
                    (280.0, 280.0),
                    (360.0, 280.0),
                    (360.0, 360.0),
                    (280.0, 360.0),
                ],
                name="Big Village",
                subtype="village",
                area_m2=6400.0,
            ),
            StoredFeature(
                kind="coastline",
                geom_type="LineString",
                geometry=[(2000.0, 400.0), (2000.0, 600.0)],
                name=None,
                subtype=None,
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


def test_describe_position_has_no_nearest_road_osm_attribute() -> None:
    """`nearest_road_osm` is removed from `PositionDescription` entirely --
    not left present-but-always-`None` (Design D6's rationale: an
    always-`None` field would read as "no OSM road nearby" rather than the
    truth, "this layer does not exist by design")."""
    from dataclasses import fields

    from query.describe import PositionDescription

    field_names = {f.name for f in fields(PositionDescription)}
    assert "nearest_road_osm" not in field_names


def test_describe_position_inside_landcover_prefers_smallest_area(
    tmp_path: Path,
) -> None:
    conn = _fixture_conn_landcover(tmp_path)
    try:
        # (35, 35) is inside both the 200x200 forest and the nested 30x30
        # fields polygon -- the smaller one must win.
        result = describe_position(conn, "Syria", 35.0, 35.0)
    finally:
        conn.close()

    assert result.inside_landcover is not None
    assert result.inside_landcover.landcover_class == "fields"


def test_describe_position_inside_landcover_hole_with_nothing_mapped_is_none(
    tmp_path: Path,
) -> None:
    conn = _fixture_conn_landcover(tmp_path)
    try:
        # (75, 75) is inside the forest's hole (60,60)-(90,90) and outside
        # every other mapped polygon -- None means "nothing mapped here",
        # not "confirmed open ground" (module docstring's honesty note).
        result = describe_position(conn, "Syria", 75.0, 75.0)
    finally:
        conn.close()

    assert result.inside_landcover is None


def test_describe_position_inside_settlement_prefers_named_over_unnamed(
    tmp_path: Path,
) -> None:
    conn = _fixture_conn_landcover(tmp_path)
    try:
        # (310, 310) is inside both the small unnamed built-up polygon and
        # the larger named "Big Village" polygon -- named wins even though
        # it is the bigger of the two.
        result = describe_position(conn, "Syria", 310.0, 310.0)
    finally:
        conn.close()

    assert result.inside_settlement is not None
    assert result.inside_settlement.name == "Big Village"
    # area_m2 (landmark-words-no-names) is surfaced from the same tag
    # _preferred_settlement's own tie-break already reads.
    assert result.inside_settlement.area_m2 == 6400.0


def test_describe_position_nearest_coastline_side_both_sides(
    tmp_path: Path,
) -> None:
    conn = _fixture_conn_landcover(tmp_path)
    try:
        west_of_line = describe_position(conn, "Syria", 1900.0, 500.0)
        east_of_line = describe_position(conn, "Syria", 2100.0, 500.0)
    finally:
        conn.close()

    assert west_of_line.nearest_coastline is not None
    assert east_of_line.nearest_coastline is not None
    assert west_of_line.nearest_coastline.side != east_of_line.nearest_coastline.side
    assert {
        west_of_line.nearest_coastline.side,
        east_of_line.nearest_coastline.side,
    } == {
        "sea",
        "land",
    }


def test_describe_position_nearest_coastline_absent_beyond_search(
    tmp_path: Path,
) -> None:
    conn = _fixture_conn_landcover(tmp_path)
    try:
        # Well beyond the 30km default search radius from the coastline at
        # x=2000.
        result = describe_position(conn, "Syria", -40000.0, -40000.0)
    finally:
        conn.close()

    assert result.nearest_coastline is None
