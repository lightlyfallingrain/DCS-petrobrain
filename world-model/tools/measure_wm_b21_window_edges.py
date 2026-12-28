"""WM-B21 P0: ridge/valley lines from a local window against a large reference window.

Petrobrain is a single-player DCS World simulation add-on; nothing here controls real hardware.

In-flight gathering would classify ridges/valleys per depth-2 snail cell (11.1 km) from heights
gathered around it. This measures how much a finite margin around such a cell changes the result
against a reference whose margin is far beyond the classifier's reach (it stands in for the
whole-tile output: an interior cell of a 1 degree tile sees the same context).

Both runs use the existing per-tile pipeline steps of `build.ingest_terrain` on one aligned
lattice, so every difference comes from the window size alone. Heights are SRTM, not DCS; the
window-edge effect is a property of the classifier, not of the height source.

Usage (from world-model/):
    PYTHONPATH=src:../dcs-coords/src .venv/bin/python tools/measure_wm_b21_window_edges.py \
        --srtm-dir <dir with .hgt tiles> [--centres 10] [--seed 0]
"""

import argparse
import math
import random
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt

from build.ingest_terrain import (
    DEFAULT_SPACING_M,
    _split_core_segments,
)
from dcs_coords import wgs84_to_dcs
from dcs_coords.arrays import dcs_to_wgs84_array
from elevation.dem import SrtmTile, srtm_tile_sw_corner
from terrain.features import component_from_trace, filter_by_relief
from terrain.geomorphons import RIDGE_KINDS, VALLEY_KINDS, geomorphons
from terrain.resample import lattice_coords, sample_tiles_bilinear
from terrain.skeleton import (
    DEFAULT_MIN_LINE_LENGTH_CELLS,
    close_and_thin,
    family_mask,
    trace,
)

THEATRE = "Syria"
#: Depth-2 snail cell side, 100 km / 3^2.
CELL_SIDE_M = 100_000 / 9
MARGINS_M = (0.0, 450.0, 900.0, 1350.0, 1800.0, 2700.0, 3600.0)
#: Reference margin: far beyond the 15-cell lookup plus closing and tracing.
REFERENCE_MARGIN_M = 15_000.0
#: Lines whose core part lies outside the cell still need the reference's long-component
#: relief filter, so the reference keeps lines over a core this much wider than the cell.
REFERENCE_CORE_PAD_M = 10_000.0
#: In-flight lattice spacing and measured getHeight points per 2 ms call (cold peak).
GATHER_SPACING_M = 100.0
POINTS_PER_CALL = 215
#: Lookup reach of the default classifier: 15 cells at 90 m. Cells further than this inside a
#: window classify exactly as with unlimited context.
CLASSIFIER_REACH_M = 15 * DEFAULT_SPACING_M
EDGE_BANDS_M = ((0.0, 500.0), (500.0, 1000.0), (1000.0, 2000.0), (2000.0, math.inf))


@dataclass
class WindowResult:
    classes: npt.NDArray[np.int64]  # over the cell core, aligned to the cell lattice
    skeleton: npt.NDArray[np.bool_]  # thinned ridge/valley cells over the cell core
    lines: npt.NDArray[np.bool_]  # traced, filtered line cells over the cell core
    seconds: float


def _run(
    tiles: list[SrtmTile],
    cx: float,
    cz: float,
    margin_m: float,
    line_core_half_m: float,
    spacing: float,
) -> WindowResult:
    half_cell = CELL_SIDE_M / 2
    half = half_cell + margin_m
    ox = math.floor((cx - half) / spacing) * spacing
    oz = math.floor((cz - half) / spacing) * spacing
    n_rows = math.ceil((cx + half - ox) / spacing) + 1
    n_cols = math.ceil((cz + half - oz) / spacing) + 1
    started = time.perf_counter()
    xx, zz = lattice_coords(ox, oz, spacing, n_rows, n_cols)
    lat, lon = dcs_to_wgs84_array(THEATRE, xx, zz)
    dem = sample_tiles_bilinear(tiles, lat, lon)
    classes = geomorphons(dem, spacing)
    line_core = (np.abs(xx - cx) <= line_core_half_m) & (
        np.abs(zz - cz) <= line_core_half_m
    )
    lines = np.zeros(dem.shape, dtype=np.bool_)
    skeletons = np.zeros(dem.shape, dtype=np.bool_)
    for kind, kinds in (("ridge", RIDGE_KINDS), ("valley", VALLEY_KINDS)):
        skeleton = close_and_thin(family_mask(classes, kinds))
        skeletons |= skeleton
        components = [
            component_from_trace(kind, segment, dem, ox, oz, spacing)
            for cells in trace(skeleton)
            for segment in _split_core_segments(
                cells, line_core, DEFAULT_MIN_LINE_LENGTH_CELLS
            )
        ]
        for component in filter_by_relief(components):
            for row, col in component.cells:
                lines[row, col] = True
    seconds = time.perf_counter() - started
    cell = (np.abs(xx - cx) <= half_cell) & (np.abs(zz - cz) <= half_cell)
    rows = np.flatnonzero(cell.any(axis=1))
    cols = np.flatnonzero(cell.any(axis=0))
    sl = (slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1))
    return WindowResult(classes[sl], skeletons[sl], lines[sl], seconds)


def _near(a: npt.NDArray[np.bool_], b: npt.NDArray[np.bool_]) -> float:
    """Share of `a`'s cells with a `b` cell within one cell (8-neighbourhood)."""
    if not a.any():
        return math.nan
    padded = np.pad(b, 1)
    n_rows, n_cols = b.shape
    grown = np.zeros_like(b)
    for dr in range(3):
        for dc in range(3):
            grown |= padded[dr : dr + n_rows, dc : dc + n_cols]
    return float((a & grown).sum() / a.sum())


def _edge_distance_m(shape: tuple[int, int], spacing: float) -> npt.NDArray[np.float64]:
    rows = np.arange(shape[0])
    cols = np.arange(shape[1])
    dr = np.minimum(rows, shape[0] - 1 - rows)[:, None]
    dc = np.minimum(cols, shape[1] - 1 - cols)[None, :]
    return np.minimum(dr, dc).astype(np.float64) * spacing


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--srtm-dir", type=Path, required=True)
    parser.add_argument("--centres", type=int, default=10)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--trace-wide",
        action="store_true",
        help="trace lines over the whole correctly classified window, not only the cell",
    )
    args = parser.parse_args()

    paths = sorted(args.srtm_dir.glob("*.hgt"))
    tiles = [SrtmTile.from_file(p) for p in paths]
    corners = [srtm_tile_sw_corner(p) for p in paths]
    lat_min = min(c[0] for c in corners) + 0.3
    lat_max = max(c[0] for c in corners) + 0.7
    lon_min = min(c[1] for c in corners) + 0.3
    lon_max = max(c[1] for c in corners) + 0.7
    spacing = DEFAULT_SPACING_M
    rng = random.Random(args.seed)

    rows: list[dict[str, float]] = []
    for i in range(args.centres):
        lat = rng.uniform(lat_min, lat_max)
        lon = rng.uniform(lon_min, lon_max)
        cx, cz = wgs84_to_dcs(THEATRE, lat, lon)
        ref = _run(
            tiles,
            cx,
            cz,
            REFERENCE_MARGIN_M,
            CELL_SIDE_M / 2 + REFERENCE_CORE_PAD_M,
            spacing,
        )
        if (ref.classes == 0).mean() > 0.05:
            print(f"centre {i} ({lat:.3f}, {lon:.3f}): skipped, voids")
            continue
        edge = _edge_distance_m(ref.classes.shape, spacing)
        print(f"centre {i} ({lat:.3f}, {lon:.3f}): reference {ref.seconds:.2f} s")
        for margin in MARGINS_M:
            line_half = CELL_SIDE_M / 2
            if args.trace_wide:
                line_half += max(0.0, margin - CLASSIFIER_REACH_M)
            win = _run(tiles, cx, cz, margin, line_half, spacing)
            same = win.classes == ref.classes
            row = {
                "centre": float(i),
                "margin_m": margin,
                "class_agree": float(same.mean()),
                "skeleton_agree": float((win.skeleton == ref.skeleton).mean()),
                "recall": _near(ref.lines, win.lines),
                "precision": _near(win.lines, ref.lines),
                "seconds": win.seconds,
            }
            for lo, hi in EDGE_BANDS_M:
                band = (edge >= lo) & (edge < hi)
                row[f"agree_{int(lo)}"] = float(same[band].mean())
            rows.append(row)

    print()
    header = (
        "margin_m  class_agree  skeleton_agree  agree<0.5km  agree0.5-1  agree1-2  agree>2km"
        "  line_recall  line_precision  compute_s  points@100m  gather_min@1call/s"
    )
    print(header)
    for margin in MARGINS_M:
        sel = [r for r in rows if r["margin_m"] == margin]
        if not sel:
            continue

        def mean(key: str, sel: list[dict[str, float]] = sel) -> float:
            return float(np.nanmean([r[key] for r in sel]))

        side = CELL_SIDE_M + 2 * margin
        points = (side / GATHER_SPACING_M) ** 2
        print(
            f"{margin:8.0f}  {mean('class_agree'):11.3f}  {mean('skeleton_agree'):14.4f}"
            f"  {mean('agree_0'):11.3f}"
            f"  {mean('agree_500'):10.3f}  {mean('agree_1000'):8.3f}  {mean('agree_2000'):9.3f}"
            f"  {mean('recall'):11.3f}  {mean('precision'):14.3f}  {mean('seconds'):9.2f}"
            f"  {points:11.0f}  {points / POINTS_PER_CALL / 60:18.1f}"
        )
    print(f"\ncentres used: {len({r['centre'] for r in rows})}")


if __name__ == "__main__":
    main()
