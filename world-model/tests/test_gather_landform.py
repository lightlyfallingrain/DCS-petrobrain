"""WM-M13: ridge/valley lines from gathered heights into the theatre store.

Petrobrain is a single-player DCS World video game add-on; nothing here
controls real hardware.
"""

import math
import sqlite3
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from dcs_coords import wgs84_to_dcs
from dcs_coords.snail import canonical_snail_ref, dcs_to_snail
from gather.landform import LandformSettings, window_extent, window_lines
from gather.lattice import cell_index_bounds
from gather.processing import (
    LandformProcessor,
    ensure_theatre_store,
    parent_cell,
    theatre_store_path,
)
from probe_store.models import ChunkStatus
from probe_store.schema import PROBE_SPACING_M
from probe_store.writer import (
    open_probe_store,
    upsert_cell_coverage,
    upsert_grid_samples,
)
from store.models import Source, StoredFeature
from store.reader import all_features, load_only_region, nearest_feature
from store.schema import SCHEMA_VERSION as BASE_SCHEMA_VERSION
from store.schema import open_store_read_only
from store.writer import insert_source, replace_features_by_ref_prefix

THEATRE = "Syria"
X0, Z0 = wgs84_to_dcs(THEATRE, 34.6, 36.9)
SETTINGS = LandformSettings()


def _ridge_window(
    n_rows: int = 120, n_cols: int = 120, ridge_col: int = 60
) -> np.ndarray:
    """A ridge along the rows at `ridge_col`, its crest rising 2 m per row."""
    rows, cols = np.meshgrid(np.arange(n_rows), np.arange(n_cols), indexing="ij")
    crest = 200.0 + 2.0 * rows
    return crest * np.exp(-(((cols - ridge_col) / 8.0) ** 2) / 2.0)


def _core(shape: tuple[int, int], rows: slice, cols: slice) -> np.ndarray:
    core = np.zeros(shape, dtype=bool)
    core[rows, cols] = True
    return core


def _ridges(features: list[StoredFeature]) -> list[StoredFeature]:
    return [f for f in features if f.kind == "ridge"]


# --- window_lines ------------------------------------------------------------


def test_a_ridge_is_judged_whole_then_cut_to_the_cell() -> None:
    dem = _ridge_window()
    # The crest rises 40 m inside the cell: under the 50 m relief floor on
    # its own, well over it along the whole line.
    core = _core(dem.shape, slice(50, 70), slice(40, 80))
    result = window_lines(dem, core, 0.0, 0.0, 100.0, SETTINGS)
    assert result is not None and result.final
    ridges = _ridges(result.features)
    assert ridges
    for ridge in ridges:
        assert ridge.tags["provisional"] is False
        for x, z in ridge.geometry:
            assert 4_900.0 <= x <= 7_000.0
            assert z == pytest.approx(6_000.0, abs=150.0)


def test_a_line_running_into_a_gap_is_provisional() -> None:
    dem = _ridge_window()
    dem[100:, :] = np.nan
    core = _core(dem.shape, slice(40, 60), slice(40, 80))
    result = window_lines(dem, core, 0.0, 0.0, 100.0, SETTINGS)
    assert result is not None and not result.final
    ridges = _ridges(result.features)
    assert ridges and all(r.tags["provisional"] for r in ridges)


def test_a_cell_waits_until_its_own_points_have_full_context() -> None:
    dem = _ridge_window()
    dem[60, 25] = np.nan  # within 20 steps of the cell's west edge
    core = _core(dem.shape, slice(50, 70), slice(40, 80))
    assert window_lines(dem, core, 0.0, 0.0, 100.0, SETTINGS) is None


def test_a_cell_without_points_is_final_and_empty() -> None:
    dem = np.full((50, 50), np.nan)
    result = window_lines(
        dem, np.zeros(dem.shape, dtype=bool), 0.0, 0.0, 100.0, SETTINGS
    )
    assert result is not None and result.final and result.features == []


# --- theatre store ---------------------------------------------------------------


def test_a_missing_theatre_store_is_created_with_its_region(tmp_path: Path) -> None:
    assert ensure_theatre_store(tmp_path, THEATRE)
    assert not ensure_theatre_store(tmp_path, THEATRE)
    conn = open_store_read_only(theatre_store_path(tmp_path, THEATRE))
    region = load_only_region(conn)
    assert region is not None
    assert (region.name, region.theatre) == ("syria-full", THEATRE)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["syria-full.sqlite"]


def test_an_existing_store_is_left_alone(tmp_path: Path) -> None:
    path = theatre_store_path(tmp_path, THEATRE)
    path.write_bytes(b"kept")
    assert not ensure_theatre_store(tmp_path, THEATRE)
    assert path.read_bytes() == b"kept"


def _line(ref: str, z: float) -> StoredFeature:
    return StoredFeature(
        kind="ridge",
        geom_type="LineString",
        geometry=[(0.0, z), (100.0, z)],
        name=None,
        subtype=None,
        tags={},
        source_id=None,
        source_ref=ref,
        provenance={},
        confidence={},
        position_uncertainty_m=100.0,
    )


def test_replacing_a_cells_rows_leaves_other_cells_and_sources(tmp_path: Path) -> None:
    ensure_theatre_store(tmp_path, THEATRE)
    conn = sqlite3.connect(theatre_store_path(tmp_path, THEATRE))
    ours = _source(conn, "ours")
    other = _source(conn, "other")
    replace_features_by_ref_prefix(conn, ours, "A/", [_with(_line("A/r0", 0.0), ours)])
    replace_features_by_ref_prefix(
        conn, ours, "AB/", [_with(_line("AB/r0", 5.0), ours)]
    )
    replace_features_by_ref_prefix(
        conn, other, "A/", [_with(_line("A/r0", 9.0), other)]
    )
    replace_features_by_ref_prefix(conn, ours, "A/", [_with(_line("A/r1", 1.0), ours)])
    rows = sorted((f.source_id, f.source_ref) for f in all_features(conn))
    assert rows == [(ours, "A/r1"), (ours, "AB/r0"), (other, "A/r0")]
    bbox_rows = conn.execute("SELECT COUNT(*) FROM feature_bbox").fetchone()[0]
    assert bbox_rows == 3
    replace_features_by_ref_prefix(conn, ours, "A/", [])
    assert len(all_features(conn)) == 2


def _source(conn: sqlite3.Connection, name: str) -> int:
    return insert_source(conn, Source(name, "", "", "", ""))


def _with(feature: StoredFeature, source_id: int) -> StoredFeature:
    return replace(feature, source_id=source_id)


# --- processor over a real snail cell ------------------------------------------


CELL = canonical_snail_ref(dcs_to_snail(THEATRE, X0, Z0, 2))


def _window() -> tuple[int, int, int, int]:
    return window_extent(*cell_index_bounds(THEATRE, CELL), PROBE_SPACING_M, SETTINGS)


def _ridge_height(ix: int, iz: int, ix_c: int, iz_c: int) -> float:
    crest = 400.0 + 1.0 * (ix - ix_c)
    return crest * math.exp(-(((iz - iz_c) / 8.0) ** 2) / 2.0)


def _gather(conn: sqlite3.Connection, skip_rows: range = range(0)) -> None:
    ix0, iz0, n_rows, n_cols = _window()
    ix_c, iz_c = ix0 + n_rows // 2, iz0 + n_cols // 2
    samples = {
        (ix, iz): _ridge_height(ix, iz, ix_c, iz_c)
        for ix in range(ix0, ix0 + n_rows)
        if ix - ix0 not in skip_rows
        for iz in range(iz0, iz0 + n_cols)
    }
    upsert_grid_samples(conn, "elevation", PROBE_SPACING_M, samples, None, "dcs_probe")
    upsert_cell_coverage(
        conn,
        "elevation",
        canonical_snail_ref(dcs_to_snail(THEATRE, X0, Z0, 4)),
        ChunkStatus.QUERIED_WITH_DATA,
    )


def _processor(tmp_path: Path) -> tuple[LandformProcessor, sqlite3.Connection]:
    probe = open_probe_store(
        tmp_path / "syria-full-probe.sqlite", THEATRE, BASE_SCHEMA_VERSION
    )
    return LandformProcessor(THEATRE, probe, tmp_path, SETTINGS), probe


def _stored(tmp_path: Path) -> list[StoredFeature]:
    conn = open_store_read_only(theatre_store_path(tmp_path, THEATRE))
    try:
        return all_features(conn)
    finally:
        conn.close()


def test_gathered_heights_become_ridges_body_layer_can_query(tmp_path: Path) -> None:
    processor, probe = _processor(tmp_path)
    _gather(probe)
    processor.process(CELL)
    features = _stored(tmp_path)
    ridges = _ridges(features)
    assert ridges
    assert all(
        f.source_ref is not None and f.source_ref.startswith(CELL + "/")
        for f in features
    )
    assert all(
        f.tags["snail_cell"] == CELL and f.tags["provisional"] is False
        for f in features
    )
    _ix0, iz0, _n_rows, n_cols = _window()
    crest_z = (iz0 + n_cols // 2) * PROBE_SPACING_M
    conn = open_store_read_only(theatre_store_path(tmp_path, THEATRE))
    match = nearest_feature(conn, ["ridge"], X0, crest_z + 600.0)
    conn.close()
    assert match is not None and match[1] < 700.0
    # Final: a second pass changes nothing and is not even computed.
    assert processor.process(CELL) is False
    assert len(_stored(tmp_path)) == len(features)


def test_a_gap_in_the_pad_gives_provisional_lines_replaced_once_filled(
    tmp_path: Path,
) -> None:
    processor, probe = _processor(tmp_path)
    _gather(probe, skip_rows=range(40))
    processor.process(CELL)
    first = _ridges(_stored(tmp_path))
    assert first and any(f.tags["provisional"] for f in first)
    _gather(probe)
    processor.process(CELL)
    second = _stored(tmp_path)
    assert second and not any(f.tags["provisional"] for f in second)
    refs = [f.source_ref for f in second]
    assert len(refs) == len(set(refs))


def test_start_marks_cells_holding_gathered_heights(tmp_path: Path) -> None:
    probe = open_probe_store(
        tmp_path / "syria-full-probe.sqlite", THEATRE, BASE_SCHEMA_VERSION
    )
    leaf = canonical_snail_ref(dcs_to_snail(THEATRE, X0, Z0, 4))
    upsert_cell_coverage(probe, "elevation", leaf, ChunkStatus.QUERIED_WITH_DATA)
    upsert_cell_coverage(probe, "elevation", "37S BU 1-1-1-1", ChunkStatus.QUERIED_VOID)
    processor = LandformProcessor(THEATRE, probe, tmp_path, SETTINGS)
    assert processor.dirty == {CELL}
    assert parent_cell(leaf, 2) == CELL


def test_a_stored_leaf_marks_every_cell_whose_window_holds_it(tmp_path: Path) -> None:
    processor, _probe = _processor(tmp_path)
    leaf = canonical_snail_ref(dcs_to_snail(THEATRE, X0, Z0, 4))
    processor.mark_stored(leaf)
    # The window (cell + 7 km) reaches past half a cell (5.6 km), so the
    # leaf's own cell and its neighbours all see it; cells two away do not.
    assert CELL in processor.dirty
    assert 1 < len(processor.dirty) <= 9
    two_away = canonical_snail_ref(dcs_to_snail(THEATRE, X0 + 25_000.0, Z0, 2))
    assert two_away not in processor.dirty
    reach = SETTINGS.margin_cells + math.ceil(SETTINGS.pad_m / PROBE_SPACING_M)
    l_ix_min, l_ix_max, l_iz_min, l_iz_max = cell_index_bounds(THEATRE, leaf)
    for cell in processor.dirty:
        ix_min, ix_max, iz_min, iz_max = cell_index_bounds(THEATRE, cell)
        assert ix_min - reach <= l_ix_max and ix_max + reach >= l_ix_min
        assert iz_min - reach <= l_iz_max and iz_max + reach >= l_iz_min


def test_one_pass_per_interval_nearest_cell_first(tmp_path: Path) -> None:
    now = [0.0]
    probe = open_probe_store(
        tmp_path / "syria-full-probe.sqlite", THEATRE, BASE_SCHEMA_VERSION
    )
    processor = LandformProcessor(
        THEATRE, probe, tmp_path, SETTINGS, clock=lambda: now[0]
    )
    processor.mark_stored(canonical_snail_ref(dcs_to_snail(THEATRE, X0, Z0, 4)))
    processor.mark_stored(
        canonical_snail_ref(dcs_to_snail(THEATRE, X0 + 30_000.0, Z0, 4))
    )
    assert processor.maybe_pass(X0, Z0) == CELL
    assert processor.maybe_pass(X0, Z0) is None
    now[0] = SETTINGS.pass_interval_s
    second = processor.maybe_pass(X0, Z0)
    assert second is not None and second != CELL


def test_a_pass_skips_final_cells_without_spending_its_turn(tmp_path: Path) -> None:
    now = [0.0]
    probe = open_probe_store(
        tmp_path / "syria-full-probe.sqlite", THEATRE, BASE_SCHEMA_VERSION
    )
    _gather(probe)
    processor = LandformProcessor(
        THEATRE, probe, tmp_path, SETTINGS, clock=lambda: now[0]
    )
    assert processor.maybe_pass(X0, Z0) == CELL
    far = canonical_snail_ref(dcs_to_snail(THEATRE, X0 + 30_000.0, Z0, 4))
    processor.mark_stored(far)
    processor.mark_stored(canonical_snail_ref(dcs_to_snail(THEATRE, X0, Z0, 4)))
    now[0] = SETTINGS.pass_interval_s
    second = processor.maybe_pass(X0, Z0)
    assert second is not None and second != CELL
    assert CELL not in processor.dirty


def test_an_unwritable_store_directory_does_not_stop_gathering(tmp_path: Path) -> None:
    probe = open_probe_store(
        tmp_path / "syria-full-probe.sqlite", THEATRE, BASE_SCHEMA_VERSION
    )
    blocked = tmp_path / "not-a-dir"
    blocked.write_text("")
    processor = LandformProcessor(THEATRE, probe, blocked, SETTINGS)
    assert processor.process(CELL) is True
