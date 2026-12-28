"""WM-M13: lines from the gathered-heights processor against a wide reference.

Petrobrain is a single-player DCS World simulation add-on; nothing here controls real hardware.

Same set-up as `measure_wm_b21_window_edges.py` (WM-B21 P0), at the 100 m gathering lattice:
a cell of 11.1 km, heights from SRTM. The reference traces over a 15 km margin and keeps lines
over the cell plus 10 km. The processor (`gather.landform.window_lines`) sees the cell plus the
2 km classify margin plus a trace pad, judges whole lines and cuts them to the cell. The P0
baseline cuts to the cell before judging.

Usage (from world-model/):
    PYTHONPATH=src:../dcs-coords/src .venv/bin/python tools/measure_wm_m13_gathered_lines.py \
        --srtm-dir <dir with .hgt tiles> [--centres 10] [--seed 0]
"""

import argparse
import math
import random
import time
from pathlib import Path

import numpy as np
import numpy.typing as npt

from build.ingest_terrain import split_core_segments
from dcs_coords import wgs84_to_dcs
from dcs_coords.arrays import dcs_to_wgs84_array
from elevation.dem import SrtmTile, srtm_tile_sw_corner
from gather.landform import LandformSettings, window_lines
from terrain.features import component_from_trace, filter_by_relief
from terrain.geomorphons import RIDGE_KINDS, VALLEY_KINDS, geomorphons
from terrain.resample import lattice_coords, sample_tiles_bilinear
from terrain.skeleton import DEFAULT_MIN_LINE_LENGTH_CELLS, close_and_thin, family_mask, trace

THEATRE = "Syria"
SPACING_M = 100.0
CELL_SIDE_M = 100_000 / 9
MARGIN_M = 2_000.0
PADS_M = (2_000.0, 5_000.0, 10_000.0)
REFERENCE_MARGIN_M = 15_000.0
REFERENCE_CORE_PAD_M = 10_000.0


def _lattice(
    tiles: list[SrtmTile], cx: float, cz: float, half: float
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], npt.NDArray[np.float64], float, float]:
    ox = math.floor((cx - half) / SPACING_M) * SPACING_M
    oz = math.floor((cz - half) / SPACING_M) * SPACING_M
    n_rows = math.ceil((cx + half - ox) / SPACING_M) + 1
    n_cols = math.ceil((cz + half - oz) / SPACING_M) + 1
    xx, zz = lattice_coords(ox, oz, SPACING_M, n_rows, n_cols)
    lat, lon = dcs_to_wgs84_array(THEATRE, xx, zz)
    return sample_tiles_bilinear(tiles, lat, lon), xx, zz, ox, oz


def _cell_lines(
    lines: npt.NDArray[np.bool_],
    xx: npt.NDArray[np.float64],
    zz: npt.NDArray[np.float64],
    cx: float,
    cz: float,
) -> npt.NDArray[np.bool_]:
    """`lines` over the cell itself, on the cell's own index range."""
    half = CELL_SIDE_M / 2
    cell = (np.abs(xx - cx) <= half) & (np.abs(zz - cz) <= half)
    rows = np.flatnonzero(cell.any(axis=1))
    cols = np.flatnonzero(cell.any(axis=0))
    return lines[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]


def _clip_then_filter(
    dem: npt.NDArray[np.float64], core: npt.NDArray[np.bool_], ox: float, oz: float
) -> npt.NDArray[np.bool_]:
    classes = geomorphons(dem, SPACING_M)
    lines = np.zeros(dem.shape, dtype=np.bool_)
    for kind, kinds in (("ridge", RIDGE_KINDS), ("valley", VALLEY_KINDS)):
        skeleton = close_and_thin(family_mask(classes, kinds))
        components = [
            component_from_trace(kind, segment, dem, ox, oz, SPACING_M)
            for cells in trace(skeleton)
            for segment in split_core_segments(cells, core, DEFAULT_MIN_LINE_LENGTH_CELLS)
        ]
        for component in filter_by_relief(components):
            for row, col in component.cells:
                lines[row, col] = True
    return lines


def _processor_lines(
    dem: npt.NDArray[np.float64],
    core: npt.NDArray[np.bool_],
    ox: float,
    oz: float,
    pad_m: float,
) -> tuple[npt.NDArray[np.bool_], float]:
    started = time.perf_counter()
    result = window_lines(dem, core, ox, oz, SPACING_M, LandformSettings(pad_m=pad_m))
    seconds = time.perf_counter() - started
    assert result is not None
    lines = np.zeros(dem.shape, dtype=np.bool_)
    for feature in result.features:
        # Cells, not smoothed geometry: the tags carry no cells, so mark the
        # lattice point nearest each stored vertex and the steps between.
        points = feature.geometry
        for (x0, z0), (x1, z1) in zip(points, points[1:], strict=False):
            steps = max(1, math.ceil(math.hypot(x1 - x0, z1 - z0) / (SPACING_M / 2)))
            for k in range(steps + 1):
                x = x0 + (x1 - x0) * k / steps
                z = z0 + (z1 - z0) * k / steps
                lines[round((x - ox) / SPACING_M), round((z - oz) / SPACING_M)] = True
    return lines, seconds


def _near(a: npt.NDArray[np.bool_], b: npt.NDArray[np.bool_]) -> float:
    if not a.any():
        return math.nan
    padded = np.pad(b, 1)
    n_rows, n_cols = b.shape
    grown = np.zeros_like(b)
    for dr in range(3):
        for dc in range(3):
            grown |= padded[dr : dr + n_rows, dc : dc + n_cols]
    return float((a & grown).sum() / a.sum())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--srtm-dir", type=Path, required=True)
    parser.add_argument("--centres", type=int, default=10)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    paths = sorted(args.srtm_dir.glob("*.hgt"))
    tiles = [SrtmTile.from_file(p) for p in paths]
    corners = [srtm_tile_sw_corner(p) for p in paths]
    lat_min = min(c[0] for c in corners) + 0.3
    lat_max = max(c[0] for c in corners) + 0.7
    lon_min = min(c[1] for c in corners) + 0.3
    lon_max = max(c[1] for c in corners) + 0.7
    rng = random.Random(args.seed)
    half_cell = CELL_SIDE_M / 2

    results: dict[str, list[tuple[float, float, float]]] = {}
    for i in range(args.centres):
        lat = rng.uniform(lat_min, lat_max)
        lon = rng.uniform(lon_min, lon_max)
        cx, cz = wgs84_to_dcs(THEATRE, lat, lon)

        dem, xx, zz, ox, oz = _lattice(tiles, cx, cz, half_cell + REFERENCE_MARGIN_M)
        if np.isnan(dem).mean() > 0.05:
            print(f"centre {i}: skipped, voids")
            continue
        ref_core_half = half_cell + REFERENCE_CORE_PAD_M
        ref_core = (np.abs(xx - cx) <= ref_core_half) & (np.abs(zz - cz) <= ref_core_half)
        reference = _cell_lines(_clip_then_filter(dem, ref_core, ox, oz), xx, zz, cx, cz)

        dem, xx, zz, ox, oz = _lattice(tiles, cx, cz, half_cell + MARGIN_M)
        core = (np.abs(xx - cx) <= half_cell) & (np.abs(zz - cz) <= half_cell)
        baseline = _cell_lines(_clip_then_filter(dem, core, ox, oz), xx, zz, cx, cz)
        results.setdefault("P0 clip, then judge", []).append(
            (_near(reference, baseline), _near(baseline, reference), math.nan)
        )

        for pad in PADS_M:
            dem, xx, zz, ox, oz = _lattice(tiles, cx, cz, half_cell + MARGIN_M + pad)
            core = (np.abs(xx - cx) <= half_cell) & (np.abs(zz - cz) <= half_cell)
            lines, seconds = _processor_lines(dem, core, ox, oz, pad)
            ours = _cell_lines(lines, xx, zz, cx, cz)
            results.setdefault(f"WM-M13 pad {pad / 1000:.0f} km", []).append(
                (_near(reference, ours), _near(ours, reference), seconds)
            )
        print(f"centre {i} ({lat:.3f}, {lon:.3f}) done")

    print("\nmethod                 recall  precision  seconds")
    for method, rows in results.items():
        recall, precision, seconds = (float(np.nanmean(col)) for col in zip(*rows, strict=True))
        print(f"{method:22s} {recall:6.3f} {precision:10.3f} {seconds:8.2f}")
    print(f"\ncentres used: {len(next(iter(results.values())))}")


if __name__ == "__main__":
    main()
