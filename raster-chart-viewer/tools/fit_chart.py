#!/usr/bin/env python3
"""Operator CLI for a chart <-> DCS x/z fit (plan `plans/hq-chart-layers/
plan.md` Stage 2). Not part of the runtime service -- `chartfit_solve.py`
(pure Python, no DCS/image dependency) holds the math this tool drives;
this file adds the DCS install (`raster_chart_viewer.discovery`/`mosaic`/
`ddsmip`, read-only) and `dcs_coords` (lat/lon/UTM -> DCS x/z) on top.

Subcommands, in the order an operator runs them (plan Stage 2b/2c):

- `seed`: a handful of hand-picked graticule/UTM crossings (already
  carrying both `xz` and a measured `px`) -> one coarse global affine.
- `predict`: every whole-degree graticule crossing and 10km UTM crossing
  (forced zone) in a lat/lon box, through the current affine, to chart
  px -- for an operator to go look at.
- `crops`: PNG crops around a list of points' `px` (or `predicted_px` if
  `px` is not yet set), with a crosshair at the centre, to a scratch
  directory -- **never committed** (root `CLAUDE.md`: chart imagery is
  Eagle Dynamics', never kept). For by-eye picking and spot checks.
- `refine`: automatic local centroid refinement of each `predicted_px`
  against the real decoded tiles, for a graticule (black) or UTM (teal)
  crossing -- a convenience default; a crop should still be read before
  trusting a refined point for `solve`/`accept`.
  Every one of a set of points with the same intended `role` that this
  file read the reply for
- `solve`: fit the global affine and the per-sheet model from every
  `fit`-role point with both `xz` and `px` set, report both candidates'
  held-out residuals (stratified by sheet, `chartfit_solve.
  stratified_holdout_split`), and write the solved model.
- `accept`: the Stage 2c gate (gate run 1 method) -- residuals of a solved
  *global/per-sheet* model against DCS-feature control points (`kind=
  "navaid"` etc.) with their own picked `px`, the verdict (`chartfit_solve.
  gate_verdict`), and an SVG of the residual vectors over the chart's
  outline (never the chart image itself).
- `local-gate`: the Stage 2c gate, **U8 grid-square method** (gate run 2,
  2026-12-10, after gate run 1 found the global/per-sheet affine itself
  could not approximate Syria's true projection over a 1000km mosaic).
  For each navaid point (already carrying its own measured chart `px`),
  finds the printed 10km UTM square containing it from the navaid's own
  exact DCS position (`containing_utm_square` -- no label-reading needed,
  UTM squares sit on round 10,000m boundaries), refines that square's 4
  corners against the real decoded tiles (the same teal-grid centroid
  refinement `refine` uses), fits one *local* affine from just those 4
  corners (`chartfit_solve.fit_local_grid_square`), and reports the
  navaid's own residual against that local fit -- curvature over the
  whole mosaic cannot leak into an affine spanning only 10km.

- `build-fit`: Stage 2.5, U20 -- assembles the runtime fit `chartfit.py`
  itself consumes from the server's current per-cell results
  (`paper_sheets.build_runtime_pieces`, one `chartfit.PolyPiece` per 1x1
  cell). Writes a local candidate file whose `accept_median_m`/
  `accept_max_m` can never themselves clear the gate bar -- only
  `navaid-gate --report` rewrites those two, on an actual passing
  run against real taps.
- `navaid-gate`: Stage 2.5, U15/U19 -- `--push` reads every
  gate-candidate navaid live from the installed `beacons.lua`
  (`navaid_beacons.py`, never committed as a static list) and pushes a
  3km search ring for each, centred on its real DCS position mapped
  through `--fit`'s candidate, into the results document's
  `navaid_gate` field (never the predicted point itself, so a tap
  confirms the *chart's own printed symbol*, not the fit's own guess).
  `--report` reads back the navaid taps, computes each one's
  residual against `--fit`, flags a paper sheet whose own navaids read
  coherently worse than the others (U19 -- re-tap that sheet and re-run
  rather than averaging it away), runs the same `gate_verdict` (U6) the
  other gates do, and writes an SVG of the residual vectors over the
  *paper sheets' own outlines* (never the chart image). On a pass, `PUT
  .../fits/<terrain>/<tier>` with the now-measured accept numbers.

The candidate file `build-fit`/`navaid-gate` write and read between them
is intermediate, same status as `solve`'s/`accept`'s/`local-gate`'s own
output files, until a passing `navaid-gate --report` actually `PUT`s
it live.

Every points file this tool reads or writes is the same JSON record
shape (`Point`/`point_to_dict`/`point_from_dict` below), so an operator
can hand-edit one between steps (e.g. after reading a crop) without
reshaping anything.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal, cast

_TOOLS_DIR = Path(__file__).resolve().parent
_RC_ROOT = _TOOLS_DIR.parent
sys.path.insert(0, str(_RC_ROOT / "src"))
sys.path.insert(0, str(_RC_ROOT.parent / "dcs-coords" / "src"))

import chartlines
import navaid_beacons
from dcs_coords import dcs_to_wgs84, wgs84_to_dcs

# `_utm_zone` is mgrs.py's own "natural zone for this lat/lon" rule (module
# docstring there); `local-gate` needs it to pick the navaid's own zone
# before calling the same module's forced-zone `wgs84_to_utm`/`utm_to_wgs84`.
from dcs_coords.mgrs import _utm_zone, utm_to_wgs84, wgs84_to_utm
from PIL import Image, ImageDraw

from raster_chart_viewer import chartfit_solve, paper_sheets
from raster_chart_viewer.calibration import chart_fingerprint
from raster_chart_viewer.chartfit import load_fit
from raster_chart_viewer.chartfit_solve import (
    AffineParams,
    ControlPoint,
    PerSheetModel,
    apply_affine,
    compute_residuals,
    fit_affine,
    fit_local_grid_square,
    fit_navaid_against_square,
    fit_per_sheet,
    fit_square_with_holdout,
    gate_verdict,
    stratified_holdout_split,
)
from raster_chart_viewer.ddsmip import decode_mip
from raster_chart_viewer.discovery import (
    BatchZipReader,
    TileLocation,
    batch_tile_reader,
    discover_terrains,
)
from raster_chart_viewer.mosaic import TILE_SIZE_PX, MosaicGrid

Kind = Literal[
    "graticule", "utm", "navaid", "runway_end", "runway_axis", "road_junction"
]
PxSource = Literal["auto_centroid", "by_eye"]
Role = Literal["fit", "holdout", "acceptance"]
Status = Literal["predicted", "refined", "rejected", "confirmed"]


@dataclass(frozen=True, slots=True)
class Point:
    """One working record. `xz` is known analytically for `graticule`/
    `utm` (the printed grid, converted through the confirmed tmerc/UTM)
    and read directly from DCS data for every other kind -- never
    measured. `px`/`px_source`/`uncertainty_m` are `None` until a
    `predict`/`refine`/by-eye step fills them."""

    id: str
    kind: Kind
    label: str
    xz: tuple[float, float]
    xz_source: str
    role: Role
    status: Status
    predicted_px: tuple[float, float] | None = None
    px: tuple[float, float] | None = None
    px_source: PxSource | None = None
    uncertainty_m: float | None = None

    def to_control_point(self) -> ControlPoint:
        if self.px is None or self.uncertainty_m is None or self.px_source is None:
            raise ValueError(
                f"point {self.id!r} has no measured px/uncertainty_m/px_source yet "
                "-- cannot use it in a fit or an acceptance check"
            )
        return ControlPoint(
            id=self.id,
            kind=self.kind,
            px=self.px,
            xz=self.xz,
            xz_source=self.xz_source,
            px_source=self.px_source,
            role=self.role,
            uncertainty_m=self.uncertainty_m,
        )


def point_to_dict(p: Point) -> dict[str, Any]:
    return {
        "id": p.id,
        "kind": p.kind,
        "label": p.label,
        "xz": list(p.xz),
        "xz_source": p.xz_source,
        "role": p.role,
        "status": p.status,
        "predicted_px": list(p.predicted_px) if p.predicted_px is not None else None,
        "px": list(p.px) if p.px is not None else None,
        "px_source": p.px_source,
        "uncertainty_m": p.uncertainty_m,
    }


def point_from_dict(d: dict[str, Any]) -> Point:
    return Point(
        id=d["id"],
        kind=d["kind"],
        label=d["label"],
        xz=(d["xz"][0], d["xz"][1]),
        xz_source=d["xz_source"],
        role=d["role"],
        status=d["status"],
        predicted_px=tuple(d["predicted_px"]) if d.get("predicted_px") else None,
        px=tuple(d["px"]) if d.get("px") else None,
        px_source=d.get("px_source"),
        uncertainty_m=d.get("uncertainty_m"),
    )


def load_points(path: Path) -> list[Point]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [point_from_dict(d) for d in raw]


def save_points(path: Path, points: list[Point]) -> None:
    path.write_text(
        json.dumps([point_to_dict(p) for p in points], indent=2), encoding="utf-8"
    )


# --------------------------------------------------------------------------
# xz helpers for the printed grid -- the only place lat/lon/UTM enters this
# tool (plan: "There is no lat/lon at runtime").
# --------------------------------------------------------------------------


def xz_for_graticule(theatre: str, lat: float, lon: float) -> tuple[float, float]:
    return wgs84_to_dcs(theatre, lat, lon)


def xz_for_utm(
    theatre: str, zone: int, north: bool, easting: float, northing: float
) -> tuple[float, float]:
    lat, lon = utm_to_wgs84(zone, north, easting, northing)
    return wgs84_to_dcs(theatre, lat, lon)


def generate_graticule_crossings(
    lat_min: float, lat_max: float, lon_min: float, lon_max: float, step_deg: float
) -> list[tuple[float, float]]:
    """Every whole-`step_deg` lat/lon crossing inside the box, inclusive."""
    lats = _degree_range(lat_min, lat_max, step_deg)
    lons = _degree_range(lon_min, lon_max, step_deg)
    return [(lat, lon) for lat in lats for lon in lons]


def _degree_range(lo: float, hi: float, step: float) -> list[float]:
    start = math.ceil(lo / step) * step
    values = []
    v = start
    while v <= hi + 1e-9:
        values.append(round(v, 6))
        v += step
    return values


def generate_utm_crossings(
    zone: int,
    north: bool,
    easting_min: float,
    easting_max: float,
    northing_min: float,
    northing_max: float,
    step_m: float = 10_000.0,
) -> list[tuple[float, float]]:
    """Every `step_m` UTM easting/northing crossing inside the box, for
    one forced `zone` (a chart near a zone boundary prints more than one
    zone's grid -- the caller runs this once per zone it wants)."""
    eastings = _grid_range(easting_min, easting_max, step_m)
    northings = _grid_range(northing_min, northing_max, step_m)
    return [(e, n) for e in eastings for n in northings]


def _grid_range(lo: float, hi: float, step: float) -> list[float]:
    start = math.ceil(lo / step) * step
    values = []
    v = start
    while v <= hi + 1e-6:
        values.append(v)
        v += step
    return values


# --------------------------------------------------------------------------
# Tile access (read-only against the installed DCS tree).
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ChartSource:
    grid: MosaicGrid
    tiles: dict[Any, TileLocation]
    reader: BatchZipReader


def open_chart_source(dcs_install: Path, terrain: str, tier_label: str) -> ChartSource:
    terrains = discover_terrains(dcs_install)
    if terrain not in terrains:
        raise ValueError(f"terrain {terrain!r} not found under {dcs_install}")
    tiles = terrains[terrain].tiles_for_label(tier_label)
    if tiles is None:
        raise ValueError(f"terrain {terrain!r} has no {tier_label!r} tier")
    grid = MosaicGrid(tiles.keys())
    return ChartSource(grid=grid, tiles=tiles, reader=batch_tile_reader())


def decode_window(
    source: ChartSource, col_min: int, row_min: int, col_max: int, row_max: int
) -> tuple[Image.Image, int, int]:
    """Decode every tile touching the global pixel window
    `[col_min, col_max) x [row_min, row_max)`, returning the stitched
    image plus the global pixel coordinate of its top-left corner."""
    tile_col_min, tile_row_min = col_min // TILE_SIZE_PX, row_min // TILE_SIZE_PX
    tile_col_max = (col_max - 1) // TILE_SIZE_PX
    tile_row_max = (row_max - 1) // TILE_SIZE_PX
    width = (tile_col_max - tile_col_min + 1) * TILE_SIZE_PX
    height = (tile_row_max - tile_row_min + 1) * TILE_SIZE_PX
    canvas = Image.new("RGB", (width, height), (40, 40, 40))
    for tile_row in range(tile_row_min, tile_row_max + 1):
        for tile_col in range(tile_col_min, tile_col_max + 1):
            key = source.grid.key_at(tile_col, tile_row)
            if key is None:
                continue
            loc = source.tiles[key]
            data = source.reader(loc)
            tile_img = decode_mip(data, 0).convert("RGB")
            canvas.paste(
                tile_img,
                (
                    (tile_col - tile_col_min) * TILE_SIZE_PX,
                    (tile_row - tile_row_min) * TILE_SIZE_PX,
                ),
            )
    origin_col = tile_col_min * TILE_SIZE_PX
    origin_row = tile_row_min * TILE_SIZE_PX
    crop_box = (
        col_min - origin_col,
        row_min - origin_row,
        col_max - origin_col,
        row_max - origin_row,
    )
    cropped = canvas.crop(crop_box)
    return cropped, col_min, row_min


# --------------------------------------------------------------------------
# Pixel classifiers, from the measured chart-ink colours (research notes
# `2026-12-08-chart-scale-mgrs.md` for teal, extended here for black ink).
# --------------------------------------------------------------------------


def is_teal_grid(r: int, g: int, b: int) -> bool:
    return (
        (g - r > 20) and (b - r > 10) and (g > 70) and (abs(g - b) < 45) and (r < 160)
    )


def is_dark_ink(r: int, g: int, b: int) -> bool:
    return r < 90 and g < 90 and b < 90


def refine_centroid(
    image: Image.Image,
    origin_col: int,
    origin_row: int,
    guess_px: tuple[float, float],
    half_window: int,
    classifier: Any,
    min_matches: int = 20,
) -> tuple[float, float, int] | None:
    """Weighted centroid of matching pixels within `half_window` of
    `guess_px` (global coordinates). Returns `None` if fewer than
    `min_matches` pixels match -- a caller treats that as "no clean
    crossing found here", never as a silently-accepted guess."""
    gx, gy = guess_px[0] - origin_col, guess_px[1] - origin_row
    x0 = max(0, int(gx - half_window))
    y0 = max(0, int(gy - half_window))
    x1 = min(image.width, int(gx + half_window))
    y1 = min(image.height, int(gy + half_window))
    if x1 <= x0 or y1 <= y0:
        return None
    region = image.crop((x0, y0, x1, y1))
    pixels = region.load()
    assert pixels is not None
    total = 0
    sx = 0.0
    sy = 0.0
    for y in range(region.height):
        for x in range(region.width):
            r, g, b = cast("tuple[int, int, int]", pixels[x, y])
            if classifier(r, g, b):
                total += 1
                sx += x
                sy += y
    if total < min_matches:
        return None
    centroid_x = x0 + sx / total
    centroid_y = y0 + sy / total
    return centroid_x + origin_col, centroid_y + origin_row, total


# --------------------------------------------------------------------------
# Subcommands.
# --------------------------------------------------------------------------


def cmd_seed(points_in: Path, affine_out: Path) -> AffineParams:
    """Fit one coarse global affine from a handful of hand-picked
    points, each already carrying `xz` and a measured `px`."""
    points = load_points(points_in)
    control_points = [p.to_control_point() for p in points]
    affine = fit_affine(control_points)
    affine_out.write_text(json.dumps(_affine_to_dict(affine), indent=2))
    return affine


def _affine_to_dict(a: AffineParams) -> dict[str, float]:
    return {"a": a.a, "b": a.b, "c": a.c, "d": a.d, "e": a.e, "f": a.f}


def _affine_from_dict(d: dict[str, float]) -> AffineParams:
    return AffineParams(a=d["a"], b=d["b"], c=d["c"], d=d["d"], e=d["e"], f=d["f"])


def cmd_predict(
    affine_in: Path,
    theatre: str,
    lat_min: float,
    lat_max: float,
    lon_min: float,
    lon_max: float,
    graticule_step_deg: float,
    utm_zones: list[tuple[int, bool]],
    utm_step_m: float,
    utm_easting_bounds: tuple[float, float],
    utm_northing_bounds: tuple[float, float],
    out_path: Path,
) -> list[Point]:
    """Every whole-degree graticule crossing and every `utm_step_m` UTM
    crossing (per forced zone in `utm_zones`) in the box, through the
    current affine, to a predicted chart px."""
    affine = _affine_from_dict(json.loads(affine_in.read_text()))
    points: list[Point] = []

    for lat, lon in generate_graticule_crossings(
        lat_min, lat_max, lon_min, lon_max, graticule_step_deg
    ):
        xz = xz_for_graticule(theatre, lat, lon)
        predicted_px = apply_affine(affine, xz[0], xz[1])
        points.append(
            Point(
                id=f"grat_{lat:.1f}_{lon:.1f}",
                kind="graticule",
                label=f"lat={lat:.1f} lon={lon:.1f}",
                xz=xz,
                xz_source="tmerc_from_printed_latlon",
                role="fit",
                status="predicted",
                predicted_px=predicted_px,
            )
        )

    for zone, north in utm_zones:
        for easting, northing in generate_utm_crossings(
            zone,
            north,
            utm_easting_bounds[0],
            utm_easting_bounds[1],
            utm_northing_bounds[0],
            utm_northing_bounds[1],
            utm_step_m,
        ):
            xz = xz_for_utm(theatre, zone, north, easting, northing)
            predicted_px = apply_affine(affine, xz[0], xz[1])
            points.append(
                Point(
                    id=f"utm_{zone}{'N' if north else 'S'}_{easting:.0f}_{northing:.0f}",
                    kind="utm",
                    label=f"zone={zone} E={easting:.0f} N={northing:.0f}",
                    xz=xz,
                    xz_source="utm_forced_zone",
                    role="fit",
                    status="predicted",
                    predicted_px=predicted_px,
                )
            )

    save_points(out_path, points)
    return points


def cmd_refine(
    points_in: Path,
    dcs_install: Path,
    terrain: str,
    tier_label: str,
    half_window: int,
    centroid_uncertainty_m: float,
    metres_per_px: float,
    out_path: Path,
) -> list[Point]:
    """Automatic local-centroid refinement of every `predicted`-status
    point against the real decoded tiles. `graticule` points use the
    black-ink classifier, `utm` points the teal classifier; any other
    kind is passed through unchanged (its px comes from a feature
    export + by-eye pick, not this classifier pair)."""
    points = load_points(points_in)
    source = open_chart_source(dcs_install, terrain, tier_label)
    refined: list[Point] = []
    try:
        for p in points:
            if p.status != "predicted" or p.predicted_px is None:
                refined.append(p)
                continue
            if p.kind not in ("graticule", "utm"):
                refined.append(p)
                continue
            classifier = is_dark_ink if p.kind == "graticule" else is_teal_grid
            window_px = half_window + 20
            col0 = max(0, int(p.predicted_px[0] - window_px))
            row0 = max(0, int(p.predicted_px[1] - window_px))
            col1 = int(p.predicted_px[0] + window_px)
            row1 = int(p.predicted_px[1] + window_px)
            image, origin_col, origin_row = decode_window(
                source, col0, row0, col1, row1
            )
            result = refine_centroid(
                image, origin_col, origin_row, p.predicted_px, half_window, classifier
            )
            if result is None:
                refined.append(replace(p, status="rejected"))
                continue
            refined_px = (result[0], result[1])
            refined.append(
                replace(
                    p,
                    px=refined_px,
                    px_source="auto_centroid",
                    uncertainty_m=centroid_uncertainty_m,
                    status="refined",
                )
            )
    finally:
        source.reader.close()
    save_points(out_path, refined)
    return refined


def cmd_crops(
    points_in: Path,
    dcs_install: Path,
    terrain: str,
    tier_label: str,
    out_dir: Path,
    half_window: int,
) -> list[Path]:
    """PNG crops centred on each point's `px` (or `predicted_px` if `px`
    is unset), with a crosshair marked -- for by-eye picking/spot
    checks. **Scratch only; never committed** (module docstring)."""
    points = load_points(points_in)
    source = open_chart_source(dcs_install, terrain, tier_label)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    try:
        for p in points:
            centre = p.px if p.px is not None else p.predicted_px
            if centre is None:
                continue
            col0 = max(0, int(centre[0] - half_window))
            row0 = max(0, int(centre[1] - half_window))
            col1 = int(centre[0] + half_window)
            row1 = int(centre[1] + half_window)
            image, origin_col, origin_row = decode_window(
                source, col0, row0, col1, row1
            )
            draw = ImageDraw.Draw(image)
            cx, cy = centre[0] - origin_col, centre[1] - origin_row
            draw.line((cx - 15, cy, cx + 15, cy), fill=(255, 0, 255), width=2)
            draw.line((cx, cy - 15, cx, cy + 15), fill=(255, 0, 255), width=2)
            out_path = out_dir / f"{p.id}.png"
            image.save(out_path)
            written.append(out_path)
    finally:
        source.reader.close()
    return written


def cmd_solve(
    points_in: Path,
    metres_per_px: float,
    holdout_fraction: float,
    seed: int,
    out_path: Path,
) -> dict[str, Any]:
    """Fit the global affine and the per-sheet model from every
    `fit`-role point with a measured `px`, report both candidates'
    held-out residuals (never a pass/fail here -- that is `accept`'s
    job), and write the chosen model (lower held-out median) plus both
    reports."""
    points = load_points(points_in)
    usable = [
        p.to_control_point()
        for p in points
        if p.role == "fit" and p.status in ("refined", "confirmed") and p.px is not None
    ]
    train, holdout = stratified_holdout_split(
        usable, holdout_fraction=holdout_fraction, seed=seed
    )

    global_model = fit_affine(train)
    global_report = compute_residuals(global_model, holdout, metres_per_px)

    per_sheet_model = fit_per_sheet(train)
    per_sheet_report = compute_residuals(per_sheet_model, holdout, metres_per_px)

    chosen_is_per_sheet = (
        per_sheet_report.overall.median_m < global_report.overall.median_m
    )

    result = {
        "n_train": len(train),
        "n_holdout": len(holdout),
        "global_affine": _affine_to_dict(global_model),
        "global_holdout_median_m": global_report.overall.median_m,
        "global_holdout_max_m": global_report.overall.max_m,
        "global_holdout_by_sheet": {
            k: {"n": v.n, "median_m": v.median_m, "max_m": v.max_m}
            for k, v in global_report.by_sheet.items()
        },
        "per_sheet_fallback": _affine_to_dict(per_sheet_model.fallback),
        "per_sheet_pieces": {
            k: _affine_to_dict(v) for k, v in per_sheet_model.pieces.items()
        },
        "per_sheet_holdout_median_m": per_sheet_report.overall.median_m,
        "per_sheet_holdout_max_m": per_sheet_report.overall.max_m,
        "per_sheet_holdout_by_sheet": {
            k: {"n": v.n, "median_m": v.median_m, "max_m": v.max_m}
            for k, v in per_sheet_report.by_sheet.items()
        },
        "chosen": "per_sheet" if chosen_is_per_sheet else "global",
    }
    out_path.write_text(json.dumps(result, indent=2))
    return result


def _model_from_solve_result(result: dict[str, Any]) -> chartfit_solve.FitModel:
    if result["chosen"] == "per_sheet":
        return PerSheetModel(
            fallback=_affine_from_dict(result["per_sheet_fallback"]),
            pieces={
                k: _affine_from_dict(v) for k, v in result["per_sheet_pieces"].items()
            },
        )
    return _affine_from_dict(result["global_affine"])


def cmd_accept(
    solved_in: Path,
    features_in: Path,
    metres_per_px: float,
    median_threshold_m: float,
    max_threshold_m: float,
    min_points: int,
    min_sheets: int,
    report_out: Path,
    svg_out: Path | None,
) -> dict[str, Any]:
    """Stage 2c gate: residuals of the solved model against DCS-feature
    control points with their own measured `px`, the verdict, and
    (optionally) an SVG of the residual vectors."""
    solved = json.loads(solved_in.read_text())
    model = _model_from_solve_result(solved)
    feature_points = load_points(features_in)
    control_points = [p.to_control_point() for p in feature_points if p.px is not None]

    report = compute_residuals(model, control_points, metres_per_px)
    verdict = gate_verdict(
        report,
        median_threshold_m=median_threshold_m,
        max_threshold_m=max_threshold_m,
        min_points=min_points,
        min_sheets=min_sheets,
    )

    result = {
        "verdict": {
            "passed": verdict.passed,
            "reason": verdict.reason,
            "median_m": verdict.median_m,
            "max_m": verdict.max_m,
            "n_points": verdict.n_points,
            "n_sheets": verdict.n_sheets,
        },
        "per_point": [
            {
                "id": pr.point_id,
                "kind": pr.kind,
                "sheet": pr.sheet,
                "predicted_px": list(pr.predicted_px),
                "actual_px": list(pr.actual_px),
                "residual_m": pr.residual_m,
            }
            for pr in report.per_point
        ],
        "overall": {
            "n": report.overall.n,
            "median_m": report.overall.median_m,
            "p90_m": report.overall.p90_m,
            "max_m": report.overall.max_m,
        },
        "by_sheet": {
            k: {"n": v.n, "median_m": v.median_m, "p90_m": v.p90_m, "max_m": v.max_m}
            for k, v in report.by_sheet.items()
        },
    }
    report_out.write_text(json.dumps(result, indent=2))
    if svg_out is not None:
        svg_out.write_text(render_residual_svg(report, verdict))
    return result


def render_residual_svg(
    report: chartfit_solve.ResidualReport, verdict: chartfit_solve.GateVerdict
) -> str:
    """An SVG of the residual vectors over the chart's outline -- the
    outline and sheet grid only, never chart imagery (root `CLAUDE.md`:
    chart pictures are Eagle Dynamics', and nothing decoded from them is
    ever committed). Mosaic coordinates are divided by `SCALE` so the
    32768px mosaic fits a readable canvas."""
    mosaic_px = 32768
    scale = 400.0 / mosaic_px
    canvas = 400
    vector_scale = 40.0  # px of SVG per metre of residual, exaggerated to be visible

    parts: list[str] = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'viewBox="0 0 {canvas + 40} {canvas + 90}" '
            f'font-family="monospace" font-size="10">'
        ),
        (
            f'<rect x="20" y="20" width="{canvas}" height="{canvas}" '
            'fill="none" stroke="black" stroke-width="2"/>'
        ),
    ]
    for i in range(1, 4):
        pos = 20 + canvas * i / 4
        parts.append(
            f'<line x1="{pos:.1f}" y1="20" x2="{pos:.1f}" y2="{20 + canvas}" '
            'stroke="lightgray" stroke-width="1"/>'
        )
        parts.append(
            f'<line x1="20" y1="{pos:.1f}" x2="{20 + canvas}" y2="{pos:.1f}" '
            'stroke="lightgray" stroke-width="1"/>'
        )

    for pr in report.per_point:
        ax, ay = pr.actual_px
        px_x = 20 + ax * scale
        px_y = 20 + ay * scale
        dx_m = pr.predicted_px[0] - pr.actual_px[0]
        dy_m = pr.predicted_px[1] - pr.actual_px[1]
        # Exaggerated arrow direction (not to the mosaic scale) so a
        # ~30-150m residual is visible on a 400px canvas.
        norm = max(1e-9, (dx_m**2 + dy_m**2) ** 0.5)
        arrow_len = min(vector_scale, pr.residual_m / 5.0 + 4.0)
        ex = px_x + (dx_m / norm) * arrow_len
        ey = px_y + (dy_m / norm) * arrow_len
        colour = (
            "green"
            if pr.residual_m <= 100.0
            else "orange"
            if pr.residual_m <= 200.0
            else "red"
        )
        parts.append(
            f'<circle cx="{px_x:.1f}" cy="{px_y:.1f}" r="2.5" fill="{colour}"/>'
        )
        parts.append(
            f'<line x1="{px_x:.1f}" y1="{px_y:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" '
            f'stroke="{colour}" stroke-width="1.5" marker-end="url(#arrow)"/>'
        )

    verdict_colour = "green" if verdict.passed else "red"
    parts.append(
        '<defs><marker id="arrow" markerWidth="6" markerHeight="6" refX="5" refY="3" '
        'orient="auto"><path d="M0,0 L6,3 L0,6 Z"/></marker></defs>'
    )
    parts.append(
        f'<text x="20" y="{canvas + 40}">median={verdict.median_m:.1f}m '
        f"max={verdict.max_m:.1f}m n={verdict.n_points} sheets={verdict.n_sheets}</text>"
    )
    parts.append(
        f'<text x="20" y="{canvas + 56}" fill="{verdict_colour}">'
        f"{'PASS' if verdict.passed else 'FAIL'}: {verdict.reason}</text>"
    )
    parts.append("</svg>")
    return "\n".join(parts)


# --------------------------------------------------------------------------
# `local-gate`: Stage 2c, U8 grid-square method (gate run 2).
# --------------------------------------------------------------------------

#: One printed 10km UTM square's 4 corners, labelled by offset from its
#: south-west one -- the labels are arbitrary bookkeeping only;
#: `fit_local_grid_square` does not care which corner is which, only that
#: all 4 come from the same square.
_CORNER_OFFSETS: tuple[tuple[str, int, int], ...] = (
    ("sw", 0, 0),
    ("se", 1, 0),
    ("nw", 0, 1),
    ("ne", 1, 1),
)


def containing_utm_square(
    easting: float, northing: float, size_m: float = 10_000.0
) -> dict[str, tuple[float, float]]:
    """The printed `size_m`-wide UTM square containing `(easting,
    northing)`, as its 4 corners' own exact `(easting, northing)`. UTM
    squares sit on round `size_m` boundaries by definition, so which
    square a point falls in needs no printed label -- only the point's
    own (DCS-exact) position, which U8 gets from the navaid's `beacons.
    lua` entry, never from where the chart prints the symbol (the
    question being tested, not an input to it)."""
    e0 = (easting // size_m) * size_m
    n0 = (northing // size_m) * size_m
    return {
        name: (e0 + de * size_m, n0 + dn * size_m) for name, de, dn in _CORNER_OFFSETS
    }


def cmd_local_gate(
    navaids_in: Path,
    rough_affine_in: Path,
    dcs_install: Path,
    terrain: str,
    tier_label: str,
    half_window: int,
    corner_uncertainty_m: float,
    metres_per_px: float,
    median_threshold_m: float,
    max_threshold_m: float,
    min_points: int,
    min_sheets: int,
    report_out: Path,
    svg_out: Path | None,
) -> dict[str, Any]:
    """Stage 2c gate, U8 grid-square method: for each `navaids_in` point
    (already carrying its own measured chart `px` -- picking that is a
    separate, by-eye step, same as every other kind here), find its
    containing 10km UTM square (`containing_utm_square`), refine that
    square's 4 corners against the real decoded tiles (teal classifier,
    same method `refine` uses for `kind="utm"` points), fit one local
    affine from them (`chartfit_solve.fit_local_grid_square`), and report
    the navaid's own residual against it. `rough_affine_in` is only a
    *locator* -- it seeds each corner's search window, so its own
    (possibly large) error does not enter the gate's own numbers, as long
    as it is accurate enough to land `refine_centroid`'s search window on
    the true grid line rather than a neighbouring one. Raises `ValueError`
    naming the navaid if a corner's teal line cannot be found, or if a
    navaid has no measured `px` yet -- never silently skipped."""
    navaids = load_points(navaids_in)
    rough_affine = _affine_from_dict(json.loads(rough_affine_in.read_text()))
    source = open_chart_source(dcs_install, terrain, tier_label)

    results: list[dict[str, Any]] = []
    try:
        for navaid in navaids:
            if navaid.px is None:
                raise ValueError(f"{navaid.id!r} has no measured px -- cannot gate it")
            lat, lon = dcs_to_wgs84(terrain, navaid.xz[0], navaid.xz[1])
            zone = _utm_zone(lat, lon)
            north = lat >= 0.0
            easting, northing = wgs84_to_utm(lat, lon, zone=zone)
            corners_utm = containing_utm_square(easting, northing)

            corner_points: list[ControlPoint] = []
            for name, (corner_easting, corner_northing) in corners_utm.items():
                corner_lat, corner_lon = utm_to_wgs84(
                    zone, north, corner_easting, corner_northing
                )
                corner_xz = wgs84_to_dcs(terrain, corner_lat, corner_lon)
                # Predict each corner *relative to the navaid's own
                # measured px*, through only the rough affine's linear
                # (scale/rotation) part -- never its absolute translation.
                # Gate run 1 found the global affine's error grows with
                # distance from its anchor (real tmerc curvature/meridian
                # convergence compounding over the ~1000km mosaic, not a
                # scale error -- stage2-gate-report.md); a corner is
                # always within 10km of its own navaid, so anchoring on
                # the navaid's own px cancels that drift, while the
                # affine's linear part stays reliable at any range.
                dx = corner_xz[0] - navaid.xz[0]
                dz = corner_xz[1] - navaid.xz[1]
                predicted_px = (
                    navaid.px[0] + rough_affine.a * dx + rough_affine.b * dz,
                    navaid.px[1] + rough_affine.d * dx + rough_affine.e * dz,
                )
                window = half_window + 20
                col0 = max(0, int(predicted_px[0] - window))
                row0 = max(0, int(predicted_px[1] - window))
                col1 = int(predicted_px[0] + window)
                row1 = int(predicted_px[1] + window)
                image, origin_col, origin_row = decode_window(
                    source, col0, row0, col1, row1
                )
                refined = refine_centroid(
                    image,
                    origin_col,
                    origin_row,
                    predicted_px,
                    half_window,
                    is_teal_grid,
                )
                if refined is None:
                    raise ValueError(
                        f"{navaid.id!r}: no teal grid line found near predicted "
                        f"corner {name!r} ({predicted_px!r}) -- the rough affine's "
                        "own error may exceed this corner's search window"
                    )
                corner_points.append(
                    ControlPoint(
                        id=f"{navaid.id}_corner_{name}",
                        kind="utm",
                        px=(refined[0], refined[1]),
                        xz=corner_xz,
                        xz_source="utm_forced_zone",
                        px_source="auto_centroid",
                        role="fit",
                        uncertainty_m=corner_uncertainty_m,
                    )
                )

            fit = fit_local_grid_square(
                corner_points, navaid.px, navaid.xz, metres_per_px
            )
            results.append(
                {
                    "id": navaid.id,
                    "label": navaid.label,
                    "sheet": chartfit_solve.sheet_id_for_px(navaid.px),
                    "navaid_px": list(navaid.px),
                    "corner_residuals_m": {
                        pr.point_id: pr.residual_m
                        for pr in fit.corner_residuals.per_point
                    },
                    "corner_residual_median_m": fit.corner_residuals.overall.median_m,
                    "corner_residual_max_m": fit.corner_residuals.overall.max_m,
                    "predicted_xz": list(fit.predicted_xz),
                    "actual_xz": list(fit.actual_xz),
                    "residual_dx_m": fit.residual_dx_m,
                    "residual_dz_m": fit.residual_dz_m,
                    "residual_m": fit.residual_m,
                    "residual_bearing_deg": fit.residual_bearing_deg,
                }
            )
    finally:
        source.reader.close()

    # Reuse `gate_verdict` (U6) against a `ResidualReport` built from this
    # run's own numbers -- it only reads `report.overall` and each
    # `PointResidual`'s `sheet`, never `predicted_px`/`actual_px`, so a
    # placeholder pair there is harmless (this report's own residual is in
    # x/z metres, not a chart-px pair, so those fields have no meaningful
    # value to carry here).
    per_point = [
        chartfit_solve.PointResidual(
            point_id=r["id"],
            kind="navaid",
            sheet=r["sheet"],
            predicted_px=(0.0, 0.0),
            actual_px=(0.0, 0.0),
            residual_m=r["residual_m"],
        )
        for r in results
    ]
    report = chartfit_solve.ResidualReport(
        per_point=per_point,
        overall=chartfit_solve.ResidualStats.from_values(
            [r["residual_m"] for r in results]
        ),
        by_sheet={},
        by_kind={},
    )
    verdict = gate_verdict(
        report,
        median_threshold_m=median_threshold_m,
        max_threshold_m=max_threshold_m,
        min_points=min_points,
        min_sheets=min_sheets,
    )

    output = {
        "verdict": {
            "passed": verdict.passed,
            "reason": verdict.reason,
            "median_m": verdict.median_m,
            "max_m": verdict.max_m,
            "n_points": verdict.n_points,
            "n_sheets": verdict.n_sheets,
        },
        "per_navaid": results,
    }
    report_out.write_text(json.dumps(output, indent=2))
    if svg_out is not None:
        svg_out.write_text(render_local_gate_svg(results, verdict))
    return output


def render_local_gate_svg(
    results: list[dict[str, Any]], verdict: chartfit_solve.GateVerdict
) -> str:
    """An SVG of each navaid's residual vector over the chart's outline --
    outline and sheet grid only, never chart imagery (root `CLAUDE.md`).
    Direction comes from `residual_bearing_deg` under this project's chart
    px axes (+z/east is +col/right, +x/north is -row/up -- the same
    convention every `apply_affine` caller here already uses); magnitude
    from `residual_m`. Neither is to the mosaic's own scale -- both are
    exaggerated so a ~30-150m residual is visible on a 400px canvas, same
    convention as `render_residual_svg`."""
    mosaic_px = 32768
    scale = 400.0 / mosaic_px
    canvas = 400
    vector_scale = 40.0

    parts: list[str] = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'viewBox="0 0 {canvas + 40} {canvas + 90}" '
            f'font-family="monospace" font-size="10">'
        ),
        (
            f'<rect x="20" y="20" width="{canvas}" height="{canvas}" '
            'fill="none" stroke="black" stroke-width="2"/>'
        ),
    ]
    for i in range(1, 4):
        pos = 20 + canvas * i / 4
        parts.append(
            f'<line x1="{pos:.1f}" y1="20" x2="{pos:.1f}" y2="{20 + canvas}" '
            'stroke="lightgray" stroke-width="1"/>'
        )
        parts.append(
            f'<line x1="20" y1="{pos:.1f}" x2="{20 + canvas}" y2="{pos:.1f}" '
            'stroke="lightgray" stroke-width="1"/>'
        )

    for r in results:
        px_x = 20 + r["navaid_px"][0] * scale
        px_y = 20 + r["navaid_px"][1] * scale
        bearing_rad = math.radians(r["residual_bearing_deg"])
        d_col = math.sin(bearing_rad)
        d_row = -math.cos(bearing_rad)
        arrow_len = min(vector_scale, r["residual_m"] / 5.0 + 4.0)
        ex = px_x + d_col * arrow_len
        ey = px_y + d_row * arrow_len
        colour = (
            "green"
            if r["residual_m"] <= 100.0
            else "orange"
            if r["residual_m"] <= 200.0
            else "red"
        )
        parts.append(
            f'<circle cx="{px_x:.1f}" cy="{px_y:.1f}" r="2.5" fill="{colour}"/>'
        )
        parts.append(
            f'<line x1="{px_x:.1f}" y1="{px_y:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" '
            f'stroke="{colour}" stroke-width="1.5" marker-end="url(#arrow)"/>'
        )

    verdict_colour = "green" if verdict.passed else "red"
    parts.append(
        '<defs><marker id="arrow" markerWidth="6" markerHeight="6" refX="5" refY="3" '
        'orient="auto"><path d="M0,0 L6,3 L0,6 Z"/></marker></defs>'
    )
    parts.append(
        f'<text x="20" y="{canvas + 40}">median={verdict.median_m:.1f}m '
        f"max={verdict.max_m:.1f}m n={verdict.n_points} sheets={verdict.n_sheets}</text>"
    )
    parts.append(
        f'<text x="20" y="{canvas + 56}" fill="{verdict_colour}">'
        f"{'PASS' if verdict.passed else 'FAIL'}: {verdict.reason}</text>"
    )
    parts.append("</svg>")
    return "\n".join(parts)


# --------------------------------------------------------------------------
# `grid100-gate`: Stage 2c, U8 gate run 3 (2026-12-10). Gate run 2
# (`local-gate` above) assumed the printed grid is a network of 10km UTM
# squares; measured directly against the real installed Aleppo sheet, it
# is not -- the teal grid is 100km lines only (crossings labelled with the
# four 100km square IDs, e.g. BA/CA/BV/CV), with 10km positions marked as
# short ticks along those lines (stage2-gate-report-run2.md; confirmed by
# a direct per-row teal-pixel-count scan along the real vertical line
# through Aleppo's own 100km crossing: a baseline of 2-4 matched pixels
# with repeated ~310px (~9.9-10.0km) spaced spikes up to 20-160 pixels).
# --------------------------------------------------------------------------

#: The measured spacing between ticks along a printed 100km square's own
#: edge -- confirmed above, not assumed (plan: "determine the tick
#: interval yourself"). A different chart series would need its own
#: measurement, same as everything else under `research/`.
GRID100_TICK_STEP_M = 10_000.0


def locate_point_on_line(
    source: ChartSource,
    axis: Literal["vertical", "horizontal"],
    predicted_px: tuple[float, float],
    along_search_px: int,
    cross_half_width_px: int,
    classifier: Any,
    min_peak_matches: int = 15,
    peak_prominence_factor: float = 4.0,
) -> tuple[float, float, int] | None:
    """Locate one point already known to sit on a printed grid line -- a
    100km corner crossing or a 10km tick along one of its edges -- near
    `predicted_px`, by a density-peak scan *along* the line rather than
    `refine_centroid`'s 2D weighted centroid over one big window. That
    2D centroid was found unreliable against a thin tick
    (stage2-gate-report-run2.md problem 2: an unrelated nearby teal
    feature -- a stream, a label box edge -- pulled a big window's
    centroid off the true line, with no signal anything had gone
    wrong). Scanning a narrow `cross_half_width_px`-wide band and
    looking for *which row/column along it* has unusually many matched
    pixels is far less exposed to that: a tick's own perpendicular dash
    is the only thing that widens one row's count well above the plain
    line's 2-4px baseline (module note above).

    `axis='vertical'`: the line runs along rows at a roughly fixed
    column (so this scans rows); `'horizontal'`: a roughly fixed row
    (scans columns). `along_search_px` should stay inside half the real
    spacing between two such points on the line, so at most one true
    peak can fall in range -- `cmd_grid100_gate` seeds a tick's guess by
    interpolating between its edge's own two already-measured corners
    (near-exact, since a printed grid edge is drawn straight), so a
    modest search window is enough; a corner's own guess is seeded
    across the whole 100km square instead and needs a larger one.

    Returns `None` -- never a confident wrong number -- if the
    strongest candidate row/column does not clear both
    `min_peak_matches` and `peak_prominence_factor` times the window's
    own median count: a window with no detectable tick, not a
    low-confidence guess at one. On a hit, a final small, tightly-bound
    `refine_centroid` around the located peak gives the sub-pixel
    position on both axes -- safe from off-line contamination because
    it is now centred on an already-located true crossing, not on the
    original guess."""
    col_c, row_c = predicted_px
    if axis == "vertical":
        col0, col1 = col_c - cross_half_width_px, col_c + cross_half_width_px
        row0, row1 = row_c - along_search_px, row_c + along_search_px
    else:
        col0, col1 = col_c - along_search_px, col_c + along_search_px
        row0, row1 = row_c - cross_half_width_px, row_c + cross_half_width_px
    image, origin_col, origin_row = decode_window(
        source, max(0, int(col0)), max(0, int(row0)), int(col1), int(row1)
    )
    pixels = image.load()
    assert pixels is not None
    width, height = image.size

    along_len = height if axis == "vertical" else width
    cross_len = width if axis == "vertical" else height
    counts = [0] * along_len
    for along in range(along_len):
        for cross in range(cross_len):
            x, y = (cross, along) if axis == "vertical" else (along, cross)
            r, g, b = cast("tuple[int, int, int]", pixels[x, y])
            if classifier(r, g, b):
                counts[along] += 1

    if not counts:
        return None
    peak_idx = max(range(len(counts)), key=lambda i: counts[i])
    peak_count = counts[peak_idx]
    baseline = statistics.median(counts)
    threshold = max(float(min_peak_matches), baseline * peak_prominence_factor)
    if peak_count < threshold:
        return None

    guess = (
        (col_c, float(origin_row + peak_idx))
        if axis == "vertical"
        else (float(origin_col + peak_idx), row_c)
    )
    refine_half = max(10, cross_half_width_px // 4)
    window = refine_half + 10
    refine_image, r_origin_col, r_origin_row = decode_window(
        source,
        max(0, int(guess[0] - window)),
        max(0, int(guess[1] - window)),
        int(guess[0] + window),
        int(guess[1] + window),
    )
    return refine_centroid(
        refine_image,
        r_origin_col,
        r_origin_row,
        guess,
        refine_half,
        classifier,
        min_matches=5,
    )


def _edge_tick_xz(
    terrain: str,
    zone: int,
    north: bool,
    e0: float,
    n0: float,
    size_m: float,
    step_m: float,
    fixed_is_easting: bool,
    fixed_value: float,
) -> list[tuple[float, float]]:
    """Every interior tick's exact DCS `(x, z)` along one edge of a
    `size_m` square -- `fixed_is_easting=True`: the edge runs
    north-south at constant easting `fixed_value` (a vertical printed
    line, northing varies `n0..n0+size_m`); `False`: constant northing
    (a horizontal line, easting varies `e0..e0+size_m`). Excludes the
    two endpoints (`k=0` and the far corner) -- those are the square's
    own corners, measured separately by `cmd_grid100_gate`."""
    n_ticks = int(size_m / step_m) - 1
    out = []
    for k in range(1, n_ticks + 1):
        v = k * step_m
        easting, northing = (
            (fixed_value, n0 + v) if fixed_is_easting else (e0 + v, fixed_value)
        )
        lat, lon = utm_to_wgs84(zone, north, easting, northing)
        out.append(wgs84_to_dcs(terrain, lat, lon))
    return out


def _anchor_predicted_px(
    navaid_xz: tuple[float, float],
    navaid_px: tuple[float, float],
    rough_affine: AffineParams,
    target_xz: tuple[float, float],
) -> tuple[float, float]:
    """Predict `target_xz`'s chart px by anchoring relative to
    `navaid_px` through `rough_affine`'s linear (scale/rotation) part
    only -- never its absolute translation, which gate run 1 found
    drifts with distance from its own anchor points (`stage2-gate-
    report.md`). Used for every 100km corner, and (gate run 3's own
    finding, `_build_square_fit`'s docstring) for a tick along a
    north-south ('vertical') edge."""
    dx = target_xz[0] - navaid_xz[0]
    dz = target_xz[1] - navaid_xz[1]
    return (
        navaid_px[0] + rough_affine.a * dx + rough_affine.b * dz,
        navaid_px[1] + rough_affine.d * dx + rough_affine.e * dz,
    )


def _build_square_fit(
    source: ChartSource,
    terrain: str,
    zone: int,
    north: bool,
    e0: float,
    n0: float,
    navaid: Point,
    rough_affine: AffineParams,
    corner_half_window: int,
    corner_uncertainty_m: float,
    tick_cross_half_width: int,
    tick_along_search: int,
    tick_uncertainty_m: float,
    tick_step_m: float,
    metres_per_px: float,
    holdout_every: int,
) -> dict[str, Any]:
    """Build and validate one printed 100km square's chart<->DCS fit:
    measure its 4 corners (seeded across the whole square via
    `_anchor_predicted_px`), then locate each edge's own ticks with
    `locate_point_on_line`.

    **The two edge directions need different seeding, measured, not
    assumed:** a south/north edge's (`fixed_is_easting=False`) interior
    ticks are seeded by interpolating between its own two corners'
    *measured* px -- safe, because the printed line is close to
    straight in that direction (gate run 1's own finding: good
    column/longitude agreement). A west/east edge's
    (`fixed_is_easting=True`) ticks are instead seeded the same way as
    the corners, `_anchor_predicted_px` directly off the navaid --
    corner-to-corner interpolation along *that* direction was tried
    first and found to drift 20-45px off the true line at an edge's
    midpoint, growing with distance from each corner (gate run 1's
    meridian-convergence effect again, this time visible within one
    100km edge rather than only across the whole mosaic); seeded
    directly off the navaid instead, the same ticks were found at
    least as precisely, within the same search window. Returns
    `{"error": str}` on any corner this run could not find (too few
    points to even attempt a square), or `{"result": SquareFitResult,
    "n_ticks_found": int}` on success -- `fit_square_with_holdout`
    itself may still report an unvalidated (`not .chosen.sane`) result,
    which the caller decides what to do with, same convention as every
    other gate step here."""
    size_m = 100_000.0
    corners_utm = containing_utm_square(e0, n0, size_m=size_m)

    corner_points: dict[str, ControlPoint] = {}
    for name, (c_easting, c_northing) in corners_utm.items():
        c_lat, c_lon = utm_to_wgs84(zone, north, c_easting, c_northing)
        c_xz = wgs84_to_dcs(terrain, c_lat, c_lon)
        assert navaid.px is not None  # caller's own precondition
        predicted_px = _anchor_predicted_px(navaid.xz, navaid.px, rough_affine, c_xz)
        window = corner_half_window + 20
        col0 = max(0, int(predicted_px[0] - window))
        row0 = max(0, int(predicted_px[1] - window))
        col1 = int(predicted_px[0] + window)
        row1 = int(predicted_px[1] + window)
        image, origin_col, origin_row = decode_window(source, col0, row0, col1, row1)
        refined = refine_centroid(
            image,
            origin_col,
            origin_row,
            predicted_px,
            corner_half_window,
            is_teal_grid,
        )
        if refined is None:
            return {
                "error": (
                    f"no teal grid crossing found near predicted corner "
                    f"{name!r} ({predicted_px!r}) for square {int(e0)}_{int(n0)}"
                )
            }
        corner_points[name] = ControlPoint(
            id=f"square_{int(e0)}_{int(n0)}_corner_{name}",
            kind="utm",
            px=(refined[0], refined[1]),
            xz=c_xz,
            xz_source="utm_forced_zone",
            px_source="auto_centroid",
            role="fit",
            uncertainty_m=corner_uncertainty_m,
        )

    tick_points: list[ControlPoint] = []
    edges: list[tuple[str, str, str, bool, float]] = [
        ("west", "sw", "nw", True, corners_utm["sw"][0]),
        ("east", "se", "ne", True, corners_utm["se"][0]),
        ("south", "sw", "se", False, corners_utm["sw"][1]),
        ("north", "nw", "ne", False, corners_utm["nw"][1]),
    ]
    for edge_name, near_name, far_name, fixed_is_easting, fixed_value in edges:
        near, far = corner_points[near_name], corner_points[far_name]
        axis: Literal["vertical", "horizontal"] = (
            "vertical" if fixed_is_easting else "horizontal"
        )
        tick_xz_list = _edge_tick_xz(
            terrain,
            zone,
            north,
            e0,
            n0,
            size_m,
            tick_step_m,
            fixed_is_easting,
            fixed_value,
        )
        n_ticks = len(tick_xz_list)
        for k, tick_xz in enumerate(tick_xz_list, start=1):
            if fixed_is_easting:
                # West/east edge: corner-to-corner interpolation drifts
                # off the true line here (docstring above) -- anchor
                # directly off the navaid instead, same as a corner.
                assert navaid.px is not None  # caller's own precondition
                predicted_px = _anchor_predicted_px(
                    navaid.xz, navaid.px, rough_affine, tick_xz
                )
            else:
                frac = k / (n_ticks + 1)
                predicted_px = (
                    near.px[0] + frac * (far.px[0] - near.px[0]),
                    near.px[1] + frac * (far.px[1] - near.px[1]),
                )
            located = locate_point_on_line(
                source,
                axis,
                predicted_px,
                tick_along_search,
                tick_cross_half_width,
                is_teal_grid,
            )
            if located is None:
                continue  # this run couldn't find it -- skipped, not guessed
            tick_points.append(
                ControlPoint(
                    id=f"square_{int(e0)}_{int(n0)}_{edge_name}_tick_{k}",
                    kind="utm",
                    px=(located[0], located[1]),
                    xz=tick_xz,
                    xz_source="utm_forced_zone",
                    px_source="auto_centroid",
                    role="fit",
                    uncertainty_m=tick_uncertainty_m,
                )
            )

    if len(tick_points) < 3:
        return {
            "error": (
                f"only {len(tick_points)} ticks found across all 4 edges of "
                f"square {int(e0)}_{int(n0)} -- cannot validate"
            )
        }
    try:
        result = fit_square_with_holdout(
            list(corner_points.values()),
            tick_points,
            metres_per_px,
            holdout_every=holdout_every,
        )
    except ValueError as exc:
        return {"error": str(exc)}
    return {"result": result, "n_ticks_found": len(tick_points)}


def cmd_grid100_gate(
    navaids_in: Path,
    rough_affine_in: Path,
    dcs_install: Path,
    terrain: str,
    tier_label: str,
    corner_half_window: int,
    corner_uncertainty_m: float,
    tick_cross_half_width: int,
    tick_along_search: int,
    tick_uncertainty_m: float,
    tick_step_m: float,
    metres_per_px: float,
    holdout_every: int,
    median_threshold_m: float,
    max_threshold_m: float,
    min_points: int,
    min_sheets: int,
    report_out: Path,
    svg_out: Path | None,
) -> dict[str, Any]:
    """Stage 2c gate, U8 100km-square method (gate run 3): for each
    `navaids_in` point (already carrying its own measured chart `px`),
    builds and validates its containing printed 100km square's own fit
    (`_build_square_fit`, cached per square so navaids sharing one square
    reuse the same corners/ticks), then reports the navaid's own residual
    against it (`fit_navaid_against_square`) -- only once that square's
    held-out tick residual looks sane (`SquareFitResult.chosen.sane`).
    Every navaid is reported, including ones whose square could not be
    built or did not validate -- as `{"error": str}`, never silently
    dropped from the output; the final `gate_verdict` is computed only
    over the navaids that did validate, same as `local-gate`'s own
    convention of never reporting a verdict built from an untrustworthy
    number."""
    navaids = load_points(navaids_in)
    rough_affine = _affine_from_dict(json.loads(rough_affine_in.read_text()))
    source = open_chart_source(dcs_install, terrain, tier_label)

    results: list[dict[str, Any]] = []
    square_cache: dict[tuple[int, int, int], dict[str, Any]] = {}
    try:
        for navaid in navaids:
            if navaid.px is None:
                raise ValueError(f"{navaid.id!r} has no measured px -- cannot gate it")
            lat, lon = dcs_to_wgs84(terrain, navaid.xz[0], navaid.xz[1])
            zone = _utm_zone(lat, lon)
            north = lat >= 0.0
            easting, northing = wgs84_to_utm(lat, lon, zone=zone)
            e0 = (easting // 100_000.0) * 100_000.0
            n0 = (northing // 100_000.0) * 100_000.0
            square_key = (zone, int(e0), int(n0))

            if square_key not in square_cache:
                square_cache[square_key] = _build_square_fit(
                    source,
                    terrain,
                    zone,
                    north,
                    e0,
                    n0,
                    navaid,
                    rough_affine,
                    corner_half_window,
                    corner_uncertainty_m,
                    tick_cross_half_width,
                    tick_along_search,
                    tick_uncertainty_m,
                    tick_step_m,
                    metres_per_px,
                    holdout_every,
                )
            cached = square_cache[square_key]
            if "error" in cached:
                results.append(
                    {"id": navaid.id, "label": navaid.label, "error": cached["error"]}
                )
                continue
            square_result = cast("chartfit_solve.SquareFitResult", cached["result"])
            fit = fit_navaid_against_square(square_result, navaid.px, navaid.xz)
            results.append(
                {
                    "id": navaid.id,
                    "label": navaid.label,
                    "sheet": chartfit_solve.sheet_id_for_px(navaid.px),
                    "square": f"{int(e0)}_{int(n0)}",
                    "square_degree": square_result.chosen.degree,
                    "square_holdout_median_m": square_result.chosen.holdout_median_m,
                    "square_holdout_max_m": square_result.chosen.holdout_max_m,
                    "square_n_ticks_used": square_result.chosen.n_train - 4,
                    "square_sane": square_result.chosen.sane,
                    "navaid_px": list(navaid.px),
                    "predicted_xz": list(fit.predicted_xz),
                    "actual_xz": list(fit.actual_xz),
                    "residual_dx_m": fit.residual_dx_m,
                    "residual_dz_m": fit.residual_dz_m,
                    "residual_m": fit.residual_m,
                    "residual_bearing_deg": fit.residual_bearing_deg,
                }
            )
    finally:
        source.reader.close()

    trustworthy = [
        r for r in results if "error" not in r and cast("bool", r["square_sane"])
    ]
    per_point = [
        chartfit_solve.PointResidual(
            point_id=cast("str", r["id"]),
            kind="navaid",
            sheet=cast("str", r["sheet"]),
            predicted_px=(0.0, 0.0),
            actual_px=(0.0, 0.0),
            residual_m=cast("float", r["residual_m"]),
        )
        for r in trustworthy
    ]
    report = chartfit_solve.ResidualReport(
        per_point=per_point,
        overall=chartfit_solve.ResidualStats.from_values(
            [cast("float", r["residual_m"]) for r in trustworthy]
        ),
        by_sheet={},
        by_kind={},
    )
    verdict = gate_verdict(
        report,
        median_threshold_m=median_threshold_m,
        max_threshold_m=max_threshold_m,
        min_points=min_points,
        min_sheets=min_sheets,
    )

    output = {
        "verdict": {
            "passed": verdict.passed,
            "reason": verdict.reason,
            "median_m": verdict.median_m,
            "max_m": verdict.max_m,
            "n_points": verdict.n_points,
            "n_sheets": verdict.n_sheets,
        },
        "n_navaids_input": len(navaids),
        "n_navaids_trustworthy": len(trustworthy),
        "per_navaid": results,
    }
    report_out.write_text(json.dumps(output, indent=2))
    if svg_out is not None:
        svg_out.write_text(render_local_gate_svg(trustworthy, verdict))
    return output


# --------------------------------------------------------------------------
# CLI.
# --------------------------------------------------------------------------


# --------------------------------------------------------------------------
# calibrate (plan "Stage 2, revised (U10/U11)", Stage 2.1/2.2): the paper
# sheet map, measured from the chart and pushed to the viewer server.
# --------------------------------------------------------------------------

#: The tool's on-disk survey cache, beside the tile cache (`cache/`,
#: gitignored): DCS-derived, never committed.
_DEFAULT_CALIBRATION_CACHE = _RC_ROOT / "cache" / "calibration"
_DEFAULT_STATE_DIR = _RC_ROOT / "state"


def _http_json(method: str, url: str, body: Any = None) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, method=method, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"null")


def load_or_survey(
    source: ChartSource,
    seed_path: Path,
    fingerprint: str,
    cache_dir: Path,
    terrain: str,
    tier: str,
) -> chartlines.Survey:
    """The cached survey for this chart, seed and survey version, or a new
    one (minutes: every graticule edge, read from the zip)."""
    seed_bytes = seed_path.read_bytes()
    seed = chartlines.parse_seed(json.loads(seed_bytes))
    seed_hash = hashlib.sha256(seed_bytes).hexdigest()[:12]
    cache_path = (
        cache_dir
        / f"survey-{terrain}-{tier}-{fingerprint[:16]}-{seed_hash}-v{chartlines.SURVEY_VERSION}.json"
    )
    if cache_path.is_file():
        print(f"survey: cached {cache_path}")
        return chartlines.survey_from_json(json.loads(cache_path.read_text("utf-8")))
    pixels = chartlines.ChartPixelSource(source.grid, source.tiles, source.reader)
    survey = chartlines.survey_graticule(pixels, seed, log=print)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(chartlines.survey_to_json(survey)), "utf-8")
    print(f"survey: written {cache_path}")
    return survey


def calibration_report(survey: chartlines.Survey, results: dict[str, Any]) -> str:
    """Plain-text summary: the jog grid, edge states, the paper sheets
    (seam bookkeeping only, U20 -- no verdict of their own) and each
    cell's Stage 2.4b verdict/held-out error and every requested
    click."""
    lines: list[str] = []
    (lat0, lat1), (lon0, lon1) = survey.lat_range, survey.lon_range
    for attr, title in (
        ("meridian_px", "meridian jog at each crossing (col south - col north), px"),
        ("parallel_px", "parallel jog at each crossing (row east - row west), px"),
    ):
        lines.append(title)
        lines.append(
            "lat\\lon " + "".join(f"{lon:6d}" for lon in range(lon0, lon1 + 1))
        )
        for lat in range(lat1, lat0 - 1, -1):
            row = []
            for lon in range(lon0, lon1 + 1):
                jog = survey.jogs.get((lat, lon))
                value = None if jog is None else getattr(jog, attr)
                row.append("     ." if value is None else f"{value:6.1f}")
            lines.append(f"{lat:7d} " + "".join(row))
        lines.append("")
    segments = cast("list[dict[str, Any]]", results["segments"])
    counts: dict[str, int] = {}
    for seg in segments:
        counts[seg["state"]] = counts.get(seg["state"], 0) + 1
    lines.append(f"edges: {len(segments)} {dict(sorted(counts.items()))}")
    lines.append(
        "seams: " + ", ".join(s["id"] for s in segments if s["state"] == "seam")
    )
    lines.append(
        "unsure: " + ", ".join(s["id"] for s in segments if s["state"] == "unsure")
    )
    sheets = cast("list[dict[str, Any]]", results["sheets"])
    lines.append(f"paper sheets: {len(sheets)}")
    for sheet in sheets:
        cells = sheet["cells"]
        lat_lo = min(c[0] for c in cells)
        lat_hi = max(c[0] for c in cells) + 1
        lon_lo = min(c[1] for c in cells)
        lon_hi = max(c[1] for c in cells) + 1
        flags = ("" if sheet["rectangular"] else " irregular") + (
            " unsure" if sheet["unsure"] else ""
        )
        lines.append(
            f"  {sheet['id']}: {lat_lo}-{lat_hi}N {lon_lo}-{lon_hi}E, "
            f"{len(cells)} cells{flags}"
        )
    cells_out = cast("list[dict[str, Any]]", results.get("cells", []))
    verdict_counts: dict[str, int] = {}
    for c in cells_out:
        verdict_counts[c["verdict"]] = verdict_counts.get(c["verdict"], 0) + 1
    lines.append(f"cells: {len(cells_out)} {dict(sorted(verdict_counts.items()))}")
    for c in cells_out:
        lat, lon = c["cell"]
        held = (
            ""
            if c["held_out_median_m"] is None
            else f", held-out {c['held_out_median_m']:.0f}/{c['held_out_max_m']:.0f}m"
        )
        lines.append(
            f"  ({lat},{lon}) sheet={c['sheet']}: {c['verdict']} "
            f"n_sides={c['n_sides']}{held} -- {c['reason']}"
        )
    requests = cast("list[dict[str, Any]]", results.get("requested_clicks", []))
    if requests:
        lines.append(f"requested clicks: {len(requests)}")
        for r in requests:
            lines.append(f"  cell {tuple(r['cell'])}: {r['label']}")
    return "\n".join(lines) + "\n"


def cmd_calibrate_once(
    dcs_install: Path,
    terrain: str,
    tier: str,
    seed_path: Path,
    cache_dir: Path,
    server: str | None,
    report_out: Path | None,
    metres_per_px: float,
) -> dict[str, Any]:
    """Survey (or load the cached survey), build the sheet map and, with
    `server`, `PUT` it as the calibration results -- a one-shot run, so it
    never applies any stored seam-toggle override (`cmd_calibrate_watch`,
    below, does); the results carry the server's current click revision
    so a later click marks them out of date."""
    source = open_chart_source(dcs_install, terrain, tier)
    fingerprint = chart_fingerprint(source.tiles)
    survey = load_or_survey(source, seed_path, fingerprint, cache_dir, terrain, tier)
    base = (
        None
        if server is None
        else server.rstrip("/")
        + (
            f"/api/v1/calibration/{urllib.parse.quote(terrain)}/{urllib.parse.quote(tier)}"
        )
    )
    clicks_revision = 0
    body: Any = None
    if base is not None:
        status, body = _http_json("GET", base)
        if status != 200 or not isinstance(body, dict):
            raise SystemExit(f"GET {base}: HTTP {status} {body!r}")
        if body.get("chart_fingerprint") != fingerprint:
            raise SystemExit(
                "the server reads a different chart than this tool "
                f"({body.get('chart_fingerprint')} vs {fingerprint})"
            )
        clicks_revision = int(body["clicks_revision"])
    results = chartlines.build_results(
        survey,
        {},
        chart_fingerprint=fingerprint,
        clicks_revision=clicks_revision,
        generated_at=datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        metres_per_px=metres_per_px,
    )
    results = _carry_navaid_gate(results, body)
    report = calibration_report(survey, results)
    print(report)
    if report_out is not None:
        report_out.write_text(report, "utf-8")
    if base is not None:
        size = len(json.dumps(results).encode("utf-8"))
        status, body = _http_json("PUT", base + "/results", results)
        print(f"PUT {base}/results ({size} bytes): HTTP {status} {body}")
        if status != 200:
            raise SystemExit(1)
    return results


#: `calibrate --watch` polls the server's click revision this often
#: (plan "Where code runs": "it polls the click revision every 2 s").
WATCH_POLL_S = 2.0


def _carry_navaid_gate(results: dict[str, Any], body: Any) -> dict[str, Any]:
    """`results` with the server's current `navaid_gate` rings kept.

    `chartlines.build_results` builds the whole results document afresh
    and knows nothing of the rings `navaid-gate --push` put there. A
    navaid tap is itself a click, so without this the first tap made a
    running `--watch` rebuild the results and wipe every ring."""
    previous = body.get("results") if isinstance(body, dict) else None
    rings = previous.get("navaid_gate") if isinstance(previous, dict) else None
    return {**results, "navaid_gate": rings} if rings else results


def _calibrate_watch_loop(
    survey: chartlines.Survey,
    fingerprint: str,
    base: str,
    report_out: Path | None,
    metres_per_px: float,
    *,
    http_json: Callable[[str, str, Any], tuple[int, Any]],
    sleep: Callable[[float], None],
    max_iterations: int | None,
) -> None:
    """The polling body of `cmd_calibrate_watch`, split out so a test can
    drive it with a fake `http_json` and no real clock (`sleep`) or
    server -- `survey` is already loaded (minutes, the first pass only;
    see `cmd_calibrate_watch`), so every iteration here is cheap: a
    `GET`, the seam overrides from whichever `seam_toggle` clicks came
    back (`paper_sheets.overrides_from_clicks`), `chartlines.
    build_results` (which also re-derives Stage 2.4b's per-cell fit from
    the same clicks -- `paper_sheets.fit_cells`, no re-survey) and a
    `PUT` -- no re-localisation, which is why a click is answered in a
    few seconds rather than the minutes the first pass takes. Stops
    after `max_iterations` (`None` loops until interrupted, e.g. Ctrl+C)
    or the first response naming a different chart than `fingerprint`."""
    last_clicks_revision: int | None = None
    iterations = 0
    while max_iterations is None or iterations < max_iterations:
        iterations += 1
        status, body = http_json("GET", base, None)
        if status != 200 or not isinstance(body, dict):
            print(f"GET {base}: HTTP {status} {body!r}")
            sleep(WATCH_POLL_S)
            continue
        if body.get("chart_fingerprint") != fingerprint:
            print(
                "the server reads a different chart than this tool "
                f"({body.get('chart_fingerprint')} vs {fingerprint}); stopping"
            )
            return
        clicks_revision = body.get("clicks_revision")
        if not isinstance(clicks_revision, int) or isinstance(clicks_revision, bool):
            sleep(WATCH_POLL_S)
            continue
        if clicks_revision == last_clicks_revision:
            sleep(WATCH_POLL_S)
            continue
        clicks = body.get("clicks")
        clicks_list = clicks if isinstance(clicks, list) else []
        clicks_dicts = [c for c in clicks_list if isinstance(c, dict)]
        overrides = paper_sheets.overrides_from_clicks(clicks_dicts)
        results = chartlines.build_results(
            survey,
            overrides,
            clicks_dicts,
            chart_fingerprint=fingerprint,
            clicks_revision=clicks_revision,
            generated_at=datetime.datetime.now(datetime.UTC).isoformat(
                timespec="seconds"
            ),
            metres_per_px=metres_per_px,
        )
        report = calibration_report(survey, results)
        print(report)
        if report_out is not None:
            report_out.write_text(report, "utf-8")
        results = _carry_navaid_gate(results, body)
        put_status, put_body = http_json("PUT", base + "/results", results)
        print(f"PUT {base}/results: HTTP {put_status} {put_body}")
        last_clicks_revision = clicks_revision
        sleep(WATCH_POLL_S)


def cmd_calibrate_watch(
    dcs_install: Path,
    terrain: str,
    tier: str,
    seed_path: Path,
    cache_dir: Path,
    server: str,
    report_out: Path | None,
    metres_per_px: float,
) -> None:
    """Survey once (or load the cache) and then poll `server` forever,
    re-assembling the sheet map with the user's seam-toggle overrides on
    every click-revision change (`_calibrate_watch_loop`, which this is
    a thin, real-clock/real-HTTP wrapper around). Interrupt with
    Ctrl+C."""
    source = open_chart_source(dcs_install, terrain, tier)
    fingerprint = chart_fingerprint(source.tiles)
    survey = load_or_survey(source, seed_path, fingerprint, cache_dir, terrain, tier)
    base = (
        server.rstrip("/")
        + f"/api/v1/calibration/{urllib.parse.quote(terrain)}/{urllib.parse.quote(tier)}"
    )
    _calibrate_watch_loop(
        survey,
        fingerprint,
        base,
        report_out,
        metres_per_px,
        http_json=_http_json,
        sleep=time.sleep,
        max_iterations=None,
    )


# --------------------------------------------------------------------------
# build-fit / navaid-gate (Stage 2.5, U15/U19/U20): assembling the runtime
# fit itself, and the live gate that decides whether it may go live.
# --------------------------------------------------------------------------

#: `build-fit`'s own candidate never clears the gate on its claimed
#: numbers alone -- `server.py`'s `PUT .../fits` route re-checks
#: `accept_median_m`/`accept_max_m` against `chartfit_solve.
#: GATE_MEDIAN_THRESHOLD_M`/`GATE_MAX_THRESHOLD_M` independently of
#: whatever a caller claims (module docstring there), so writing
#: anything *past* that bar here is a deliberate sentinel, not a real
#: measurement: a candidate is "unproven" until `navaid-gate --report`
#: has run an actual gate against real taps and overwritten both
#: numbers with what it measured.
UNPROVEN_ACCEPT_M = chartfit_solve.GATE_MAX_THRESHOLD_M + 1.0

#: U15: the plan's own figure for the navaid gate's search ring.
NAVAID_GATE_RING_RADIUS_M = 3000.0


def _calibration_base(server: str, terrain: str, tier: str) -> str:
    return (
        server.rstrip("/")
        + f"/api/v1/calibration/{urllib.parse.quote(terrain)}/{urllib.parse.quote(tier)}"
    )


def cmd_build_fit(
    terrain: str,
    tier: str,
    server: str,
    metres_per_px: float,
    dcs_version: str,
    fit_id: str,
    out_path: Path,
) -> dict[str, Any]:
    """Assembles the runtime fit `chartfit.py` itself consumes (Stage
    2.5, U20) from the server's *current* per-cell results -- the same
    `cells` field `chartlines.build_results` (Stage 2.4b) already
    produces and `PUT .../results` already stores, round-tripped back
    through the identical `{a_px, b_px, bow, n}` shape `_curve_json`
    writes (`chartlines.py`) -- never re-surveyed or re-fit here. Each
    cell's own `CellModel`/`verdict` is reconstructed exactly as
    reported; `paper_sheets.build_runtime_pieces` then does the actual
    per-cell polynomial fit in pixel space. Writes the candidate fit
    document to `out_path`, with `accept_median_m`/`accept_max_m` set
    to `UNPROVEN_ACCEPT_M` (module comment above) -- this file is never
    itself gate-passing; `navaid-gate --report` is what proves a
    number and writes it here."""
    base = _calibration_base(server, terrain, tier)
    status, body = _http_json("GET", base)
    if status != 200 or not isinstance(body, dict):
        raise SystemExit(f"GET {base}: HTTP {status} {body!r}")
    results = body.get("results")
    if not isinstance(results, dict) or not isinstance(results.get("cells"), list):
        raise SystemExit(f"{base}: no calibration results yet -- run `calibrate` first")

    cell_results: dict[paper_sheets.Cell, paper_sheets.CellFitResult] = {}
    for raw_cell in results["cells"]:
        cell: paper_sheets.Cell = (int(raw_cell["cell"][0]), int(raw_cell["cell"][1]))
        model_raw = raw_cell.get("model")
        model: paper_sheets.CellModel | None = None
        if model_raw is not None:
            sides = {
                side: model_raw.get(side) for side in ("south", "east", "north", "west")
            }
            if all(s is not None for s in sides.values()):
                model = paper_sheets.CellModel(
                    cell=cell,
                    south=paper_sheets.EdgeCurve(
                        a_px=(sides["south"]["a_px"][0], sides["south"]["a_px"][1]),
                        b_px=(sides["south"]["b_px"][0], sides["south"]["b_px"][1]),
                        bow=sides["south"]["bow"],
                        n_samples=sides["south"]["n"],
                    ),
                    east=paper_sheets.EdgeCurve(
                        a_px=(sides["east"]["a_px"][0], sides["east"]["a_px"][1]),
                        b_px=(sides["east"]["b_px"][0], sides["east"]["b_px"][1]),
                        bow=sides["east"]["bow"],
                        n_samples=sides["east"]["n"],
                    ),
                    north=paper_sheets.EdgeCurve(
                        a_px=(sides["north"]["a_px"][0], sides["north"]["a_px"][1]),
                        b_px=(sides["north"]["b_px"][0], sides["north"]["b_px"][1]),
                        bow=sides["north"]["bow"],
                        n_samples=sides["north"]["n"],
                    ),
                    west=paper_sheets.EdgeCurve(
                        a_px=(sides["west"]["a_px"][0], sides["west"]["a_px"][1]),
                        b_px=(sides["west"]["b_px"][0], sides["west"]["b_px"][1]),
                        bow=sides["west"]["bow"],
                        n_samples=sides["west"]["n"],
                    ),
                )
        cell_results[cell] = paper_sheets.CellFitResult(
            cell=cell,
            model=model,
            n_sides=int(raw_cell.get("n_sides", 0)),
            held_out=chartfit_solve.ResidualStats.from_values([]),
            check_errors=(),
            verdict=raw_cell.get("verdict") or "no_data",
            reason=str(raw_cell.get("reason") or ""),
            requested_click=None,
        )

    def latlon_to_xz(lat: float, lon: float) -> tuple[float, float]:
        return wgs84_to_dcs(terrain, lat, lon)

    pieces, skipped = paper_sheets.build_runtime_pieces(
        cell_results, latlon_to_xz, metres_per_px
    )
    fit_doc = {
        "terrain": terrain,
        "tier": tier,
        "fit_id": fit_id,
        "source": "fit_chart.py build-fit",
        "confidence": "provisional",
        "dcs_version": dcs_version,
        "accept_median_m": UNPROVEN_ACCEPT_M,
        "accept_max_m": UNPROVEN_ACCEPT_M,
        "pieces": list(pieces),
    }
    out_path.write_text(json.dumps(fit_doc, indent=2))
    n_good = sum(1 for r in cell_results.values() if r.verdict == "good")
    print(
        f"build-fit: {len(cell_results)} cells, {n_good} good, "
        f"{len(pieces)} runtime pieces written, {len(skipped)} skipped -> {out_path}"
    )
    for s in skipped:
        print(f"  skipped cell {s.cell}: {s.reason}")
    return fit_doc


def cmd_navaid_gate_push(
    dcs_install: Path,
    terrain: str,
    tier: str,
    fit_path: Path,
    server: str,
    ring_radius_m: float,
    metres_per_px: float,
) -> dict[str, Any]:
    """U15: for every gate-candidate navaid read live from the
    installed `beacons.lua` (`navaid_beacons.py` -- never a committed
    list), maps its real DCS position through `fit_path`'s candidate
    fit and pushes a search ring centred there, in chart px, into the
    results document's `navaid_gate` field -- never the predicted point
    itself (root `CLAUDE.md`'s no-omniscience posture applied to this
    tool: the ring says roughly where to look, the user's own tap says
    what is actually printed there). A navaid the fit does not cover
    (`xz_to_px` returns `None`) is silently left out -- an off-chart
    candidate is not a ring to push, never a guess."""
    fit = load_fit(fit_path)
    beacons_path = navaid_beacons.beacons_lua_path(dcs_install, terrain)
    candidates = navaid_beacons.gate_candidates(
        navaid_beacons.parse_beacons_lua(beacons_path)
    )
    radius_px = ring_radius_m / metres_per_px
    rings: list[dict[str, Any]] = []
    for ring_id, beacon in navaid_beacons.gate_ring_ids(candidates):
        centre = fit.xz_to_px(beacon.x, beacon.z)
        if centre is None:
            continue
        rings.append(
            {
                "id": ring_id,
                "ring_px": [round(centre[0], 1), round(centre[1], 1)],
                "radius_px": round(radius_px, 1),
            }
        )

    base = _calibration_base(server, terrain, tier)
    status, body = _http_json("GET", base)
    if status != 200 or not isinstance(body, dict):
        raise SystemExit(f"GET {base}: HTTP {status} {body!r}")
    results = body.get("results")
    if not isinstance(results, dict):
        raise SystemExit(f"{base}: no calibration results yet -- run `calibrate` first")
    results = {**results, "navaid_gate": rings}
    put_status, put_body = _http_json("PUT", base + "/results", results)
    print(
        f"navaid-gate push: {len(rings)} rings ({len(candidates)} candidates, "
        f"{len(candidates) - len(rings)} off-chart) -> HTTP {put_status} {put_body}"
    )
    if put_status != 200:
        raise SystemExit(1)
    return {"n_rings": len(rings), "n_candidates": len(candidates)}


def render_navaid_gate_svg(
    results: list[dict[str, Any]],
    verdict: chartfit_solve.GateVerdict,
    sheets: list[dict[str, Any]],
) -> str:
    """Like `render_local_gate_svg`, but over the *paper sheets' own
    outlines* (plan: "an SVG of residual vectors over sheet outlines"),
    not a generic mosaic-sized square -- each `sheets[]` entry's
    `outline` (`chartlines.build_results`'s own loops, chart px) drawn
    as a closed polygon. Never the chart image itself (root
    `CLAUDE.md`)."""
    mosaic_px = 32768
    scale = 400.0 / mosaic_px
    canvas = 400
    vector_scale = 40.0

    parts: list[str] = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'viewBox="0 0 {canvas + 40} {canvas + 90}" '
            f'font-family="monospace" font-size="10">'
        ),
    ]
    for sheet in sheets:
        for loop in sheet.get("outline", []):
            if len(loop) < 2:
                continue
            points = " ".join(
                f"{20 + p[0] * scale:.1f},{20 + p[1] * scale:.1f}" for p in loop
            )
            parts.append(
                f'<polygon points="{points}" fill="none" '
                'stroke="black" stroke-width="1"/>'
            )

    for r in results:
        px_x = 20 + r["navaid_px"][0] * scale
        px_y = 20 + r["navaid_px"][1] * scale
        bearing_rad = math.radians(r["residual_bearing_deg"])
        d_col = math.sin(bearing_rad)
        d_row = -math.cos(bearing_rad)
        arrow_len = min(vector_scale, r["residual_m"] / 5.0 + 4.0)
        ex = px_x + d_col * arrow_len
        ey = px_y + d_row * arrow_len
        colour = (
            "green"
            if r["residual_m"] <= chartfit_solve.GATE_MEDIAN_THRESHOLD_M
            else "orange"
            if r["residual_m"] <= chartfit_solve.GATE_MAX_THRESHOLD_M
            else "red"
        )
        parts.append(
            f'<circle cx="{px_x:.1f}" cy="{px_y:.1f}" r="2.5" fill="{colour}"/>'
        )
        parts.append(
            f'<line x1="{px_x:.1f}" y1="{px_y:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" '
            f'stroke="{colour}" stroke-width="1.5" marker-end="url(#arrow)"/>'
        )

    verdict_colour = "green" if verdict.passed else "red"
    parts.append(
        '<defs><marker id="arrow" markerWidth="6" markerHeight="6" refX="5" refY="3" '
        'orient="auto"><path d="M0,0 L6,3 L0,6 Z"/></marker></defs>'
    )
    parts.append(
        f'<text x="20" y="{canvas + 40}">median={verdict.median_m:.1f}m '
        f"max={verdict.max_m:.1f}m n={verdict.n_points} sheets={verdict.n_sheets}</text>"
    )
    parts.append(
        f'<text x="20" y="{canvas + 56}" fill="{verdict_colour}">'
        f"{'PASS' if verdict.passed else 'FAIL'}: {verdict.reason}</text>"
    )
    parts.append("</svg>")
    return "\n".join(parts)


def _sheet_coherence(
    per_point: list[chartfit_solve.PointResidual],
    median_threshold_m: float,
    metres_per_px: float,
) -> dict[str, dict[str, Any]]:
    """U19: a sheet whose own navaids read coherently worse than at
    least one other sheet's -- this sheet individually failing the
    median bar while some other sheet clears it (`flagged`). U21 adds
    `shifted`: the sheet's navaids all miss the same way (see
    `chartfit_solve.sheet_shifts`), which fails the gate. Detection only: this tool
    cannot re-tap for the user, so a flagged sheet is reported for a
    human to look at, never auto-retried."""
    by_sheet: dict[str, list[chartfit_solve.PointResidual]] = {}
    for pr in per_point:
        by_sheet.setdefault(pr.sheet, []).append(pr)
    stats = {
        sheet: chartfit_solve.ResidualStats.from_values([p.residual_m for p in prs])
        for sheet, prs in by_sheet.items()
    }
    shifts = chartfit_solve.sheet_shifts(per_point, metres_per_px)
    any_clears = any(s.median_m <= median_threshold_m for s in stats.values())
    return {
        sheet: {
            "n": s.n,
            "median_m": s.median_m,
            "max_m": s.max_m,
            "shift_m": shifts[sheet].shift_m,
            "flagged": any_clears and s.median_m > median_threshold_m,
            "shifted": shifts[sheet].shifted,
        }
        for sheet, s in stats.items()
    }


def cmd_navaid_gate_report(
    dcs_install: Path,
    terrain: str,
    tier: str,
    fit_path: Path,
    server: str,
    metres_per_px: float,
    median_threshold_m: float,
    max_threshold_m: float,
    min_points: int,
    min_sheets: int,
    report_out: Path,
    svg_out: Path | None,
) -> dict[str, Any]:
    """U6/U19: reads back every navaid click (`navaidClickFor`'s own
    latest-wins rule, server-side: the click store's own `created_at`),
    computes each one's residual against `fit_path`'s candidate fit,
    the per-sheet coherence check (`_sheet_coherence`), and the same
    `gate_verdict` every gate uses. On a pass, rewrites `fit_path`'s own
    `accept_median_m`/`accept_max_m` with the numbers just measured and
    `PUT`s it to `/api/v1/fits/<terrain>/<tier>` -- the one place a
    candidate fit can actually go live."""
    fit = load_fit(fit_path)
    beacons_path = navaid_beacons.beacons_lua_path(dcs_install, terrain)
    candidates = navaid_beacons.gate_candidates(
        navaid_beacons.parse_beacons_lua(beacons_path)
    )
    by_ring_id = dict(navaid_beacons.gate_ring_ids(candidates))

    base = _calibration_base(server, terrain, tier)
    status, body = _http_json("GET", base)
    if status != 200 or not isinstance(body, dict):
        raise SystemExit(f"GET {base}: HTTP {status} {body!r}")
    clicks = [c for c in body.get("clicks", []) if c.get("kind") == "navaid"]
    latest: dict[str, dict[str, Any]] = {}
    for click in sorted(clicks, key=lambda c: c.get("created_at", 0.0)):
        latest[click["navaid_id"]] = click

    results: list[dict[str, Any]] = []
    per_point: list[chartfit_solve.PointResidual] = []
    for navaid_id, click in latest.items():
        beacon = by_ring_id.get(navaid_id)
        if beacon is None:
            continue
        predicted_px = fit.xz_to_px(beacon.x, beacon.z)
        if predicted_px is None:
            continue
        tapped_px = (float(click["px"][0]), float(click["px"][1]))
        dx = predicted_px[0] - tapped_px[0]
        dy = predicted_px[1] - tapped_px[1]
        residual_m = math.hypot(dx, dy) * metres_per_px
        sheet = chartfit_solve.sheet_id_for_px(tapped_px)
        bearing_deg = math.degrees(math.atan2(dx, -dy)) % 360.0
        results.append(
            {
                "id": navaid_id,
                "sheet": sheet,
                "navaid_px": list(tapped_px),
                "predicted_px": list(predicted_px),
                "residual_m": residual_m,
                "residual_bearing_deg": bearing_deg,
            }
        )
        per_point.append(
            chartfit_solve.PointResidual(
                point_id=navaid_id,
                kind="navaid",
                sheet=sheet,
                predicted_px=predicted_px,
                actual_px=tapped_px,
                residual_m=residual_m,
            )
        )

    coherence = _sheet_coherence(per_point, median_threshold_m, metres_per_px)
    by_sheet_stats = {
        sheet: chartfit_solve.ResidualStats.from_values(
            [r["residual_m"] for r in results if r["sheet"] == sheet]
        )
        for sheet in {r["sheet"] for r in results}
    }
    overall = chartfit_solve.ResidualStats.from_values(
        [r["residual_m"] for r in results]
    )
    report = chartfit_solve.ResidualReport(
        per_point=per_point,
        overall=overall,
        by_sheet=by_sheet_stats,
        by_kind={"navaid": overall},
    )
    verdict = gate_verdict(
        report,
        median_threshold_m=median_threshold_m,
        max_threshold_m=max_threshold_m,
        min_points=min_points,
        min_sheets=min_sheets,
    )
    shifted = sorted(sheet for sheet, c in coherence.items() if c["shifted"])
    if verdict.passed and shifted:
        # U21: one sheet's navaids all missing the same way fails the gate
        # even when the overall numbers clear the coarse bar.
        verdict = replace(
            verdict,
            passed=False,
            reason="navaids on sheet(s) "
            + ", ".join(shifted)
            + " all miss the same way",
        )

    output = {
        "verdict": {
            "passed": verdict.passed,
            "reason": verdict.reason,
            "median_m": verdict.median_m,
            "max_m": verdict.max_m,
            "n_points": verdict.n_points,
            "n_sheets": verdict.n_sheets,
        },
        "sheet_coherence": coherence,
        "per_navaid": results,
    }
    report_out.write_text(json.dumps(output, indent=2))
    for sheet, c in coherence.items():
        if c["flagged"]:
            print(
                f"navaid-gate report: sheet {sheet} reads coherently worse "
                f"(median {c['median_m']:.1f}m over {c['n']} navaids) while "
                "other sheets clear the bar -- re-tap its rings and re-run"
            )
    if svg_out is not None:
        sheets_raw = body.get("results", {}).get("sheets", [])
        svg_out.write_text(render_navaid_gate_svg(results, verdict, sheets_raw))
    if verdict.passed:
        fit_raw = json.loads(fit_path.read_text(encoding="utf-8"))
        fit_raw["accept_median_m"] = verdict.median_m
        fit_raw["accept_max_m"] = verdict.max_m
        fit_path.write_text(json.dumps(fit_raw, indent=2))
        fits_base = (
            server.rstrip("/")
            + f"/api/v1/fits/{urllib.parse.quote(terrain)}/{urllib.parse.quote(tier)}"
        )
        put_status, put_body = _http_json("PUT", fits_base, fit_raw)
        print(
            f"navaid-gate report: PASS -> PUT {fits_base}: HTTP {put_status} {put_body}"
        )
        if put_status != 200:
            raise SystemExit(1)
    return output


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    seed = sub.add_parser("seed")
    seed.add_argument("--points", type=Path, required=True)
    seed.add_argument("--out", type=Path, required=True)

    predict = sub.add_parser("predict")
    predict.add_argument("--affine", type=Path, required=True)
    predict.add_argument("--theatre", default="Syria")
    predict.add_argument("--lat-min", type=float, required=True)
    predict.add_argument("--lat-max", type=float, required=True)
    predict.add_argument("--lon-min", type=float, required=True)
    predict.add_argument("--lon-max", type=float, required=True)
    predict.add_argument("--graticule-step-deg", type=float, default=1.0)
    predict.add_argument("--utm-zone", type=int, action="append", required=True)
    predict.add_argument("--utm-step-m", type=float, default=10_000.0)
    predict.add_argument("--utm-easting-min", type=float, required=True)
    predict.add_argument("--utm-easting-max", type=float, required=True)
    predict.add_argument("--utm-northing-min", type=float, required=True)
    predict.add_argument("--utm-northing-max", type=float, required=True)
    predict.add_argument("--out", type=Path, required=True)

    refine = sub.add_parser("refine")
    refine.add_argument("--points", type=Path, required=True)
    refine.add_argument("--dcs-install", type=Path, required=True)
    refine.add_argument("--terrain", default="Syria")
    refine.add_argument("--tier", default="32m")
    refine.add_argument("--half-window", type=int, default=40)
    refine.add_argument("--centroid-uncertainty-m", type=float, default=64.0)
    refine.add_argument("--metres-per-px", type=float, default=32.0)
    refine.add_argument("--out", type=Path, required=True)

    crops = sub.add_parser("crops")
    crops.add_argument("--points", type=Path, required=True)
    crops.add_argument("--dcs-install", type=Path, required=True)
    crops.add_argument("--terrain", default="Syria")
    crops.add_argument("--tier", default="32m")
    crops.add_argument("--out-dir", type=Path, required=True)
    crops.add_argument("--half-window", type=int, default=150)

    solve = sub.add_parser("solve")
    solve.add_argument("--points", type=Path, required=True)
    solve.add_argument("--metres-per-px", type=float, default=32.0)
    solve.add_argument("--holdout-fraction", type=float, default=0.2)
    solve.add_argument("--seed", type=int, default=42)
    solve.add_argument("--out", type=Path, required=True)

    accept = sub.add_parser("accept")
    accept.add_argument("--solved", type=Path, required=True)
    accept.add_argument("--features", type=Path, required=True)
    accept.add_argument("--metres-per-px", type=float, default=32.0)
    accept.add_argument("--median-threshold-m", type=float, default=100.0)
    accept.add_argument("--max-threshold-m", type=float, default=200.0)
    accept.add_argument("--min-points", type=int, default=12)
    accept.add_argument("--min-sheets", type=int, default=4)
    accept.add_argument("--report-out", type=Path, required=True)
    accept.add_argument("--svg-out", type=Path, default=None)

    local_gate = sub.add_parser("local-gate")
    local_gate.add_argument("--navaids", type=Path, required=True)
    local_gate.add_argument("--rough-affine", type=Path, required=True)
    local_gate.add_argument("--dcs-install", type=Path, required=True)
    local_gate.add_argument("--terrain", default="Syria")
    local_gate.add_argument("--tier", default="32m")
    local_gate.add_argument("--half-window", type=int, default=40)
    local_gate.add_argument("--corner-uncertainty-m", type=float, default=64.0)
    local_gate.add_argument("--metres-per-px", type=float, default=32.0)
    local_gate.add_argument("--median-threshold-m", type=float, default=100.0)
    local_gate.add_argument("--max-threshold-m", type=float, default=200.0)
    local_gate.add_argument("--min-points", type=int, default=12)
    local_gate.add_argument("--min-sheets", type=int, default=4)
    local_gate.add_argument("--report-out", type=Path, required=True)
    local_gate.add_argument("--svg-out", type=Path, default=None)

    grid100_gate = sub.add_parser("grid100-gate")
    grid100_gate.add_argument("--navaids", type=Path, required=True)
    grid100_gate.add_argument("--rough-affine", type=Path, required=True)
    grid100_gate.add_argument("--dcs-install", type=Path, required=True)
    grid100_gate.add_argument("--terrain", default="Syria")
    grid100_gate.add_argument("--tier", default="32m")
    grid100_gate.add_argument("--corner-half-window", type=int, default=150)
    grid100_gate.add_argument("--corner-uncertainty-m", type=float, default=64.0)
    grid100_gate.add_argument("--tick-cross-half-width", type=int, default=100)
    grid100_gate.add_argument("--tick-along-search", type=int, default=150)
    grid100_gate.add_argument("--tick-uncertainty-m", type=float, default=64.0)
    grid100_gate.add_argument("--tick-step-m", type=float, default=GRID100_TICK_STEP_M)
    grid100_gate.add_argument("--metres-per-px", type=float, default=32.0)
    grid100_gate.add_argument("--holdout-every", type=int, default=3)
    grid100_gate.add_argument("--median-threshold-m", type=float, default=100.0)
    grid100_gate.add_argument("--max-threshold-m", type=float, default=200.0)
    grid100_gate.add_argument("--min-points", type=int, default=12)
    grid100_gate.add_argument("--min-sheets", type=int, default=4)
    grid100_gate.add_argument("--report-out", type=Path, required=True)
    grid100_gate.add_argument("--svg-out", type=Path, default=None)

    calibrate = sub.add_parser("calibrate")
    calibrate_mode = calibrate.add_mutually_exclusive_group(required=True)
    calibrate_mode.add_argument(
        "--once",
        action="store_true",
        help="Survey, build the sheet map and push it once.",
    )
    calibrate_mode.add_argument(
        "--watch",
        action="store_true",
        help=(
            "Survey once, then poll --server's click revision every "
            f"{WATCH_POLL_S:g} s and re-push the sheet map with the user's "
            "seam-toggle overrides on every change (Stage 2.3). Requires --server."
        ),
    )
    calibrate.add_argument("--dcs-install", type=Path, required=True)
    calibrate.add_argument("--terrain", default="Syria")
    calibrate.add_argument("--tier", default="32m")
    calibrate.add_argument(
        "--seed",
        type=Path,
        default=None,
        help="Seed crossings; default <state-dir>/calibration-<terrain>-<tier>.seed.json.",
    )
    calibrate.add_argument("--state-dir", type=Path, default=_DEFAULT_STATE_DIR)
    calibrate.add_argument("--cache-dir", type=Path, default=_DEFAULT_CALIBRATION_CACHE)
    calibrate.add_argument(
        "--server", default=None, help="Viewer base URL, e.g. http://127.0.0.1:7801"
    )
    calibrate.add_argument("--report-out", type=Path, default=None)
    calibrate.add_argument("--metres-per-px", type=float, default=32.0)

    build_fit = sub.add_parser("build-fit")
    build_fit.add_argument("--terrain", default="Syria")
    build_fit.add_argument("--tier", default="32m")
    build_fit.add_argument("--server", required=True)
    build_fit.add_argument("--metres-per-px", type=float, default=32.0)
    build_fit.add_argument("--dcs-version", required=True)
    build_fit.add_argument("--fit-id", required=True)
    build_fit.add_argument("--out", type=Path, required=True)

    navaid_gate = sub.add_parser("navaid-gate")
    navaid_gate_mode = navaid_gate.add_mutually_exclusive_group(required=True)
    navaid_gate_mode.add_argument(
        "--push",
        action="store_true",
        help="Push a 3km search ring for every gate-candidate navaid (U15).",
    )
    navaid_gate_mode.add_argument(
        "--report",
        action="store_true",
        help=(
            "Read back navaid taps, report the gate verdict (U6/U19), and "
            "PUT the fit live on a pass."
        ),
    )
    navaid_gate.add_argument("--dcs-install", type=Path, required=True)
    navaid_gate.add_argument("--terrain", default="Syria")
    navaid_gate.add_argument("--tier", default="32m")
    navaid_gate.add_argument("--fit", type=Path, required=True)
    navaid_gate.add_argument("--server", required=True)
    navaid_gate.add_argument("--metres-per-px", type=float, default=32.0)
    navaid_gate.add_argument(
        "--ring-radius-m", type=float, default=NAVAID_GATE_RING_RADIUS_M
    )
    navaid_gate.add_argument(
        "--median-threshold-m",
        type=float,
        default=chartfit_solve.GATE_MEDIAN_THRESHOLD_M,
    )
    navaid_gate.add_argument(
        "--max-threshold-m", type=float, default=chartfit_solve.GATE_MAX_THRESHOLD_M
    )
    navaid_gate.add_argument("--min-points", type=int, default=12)
    navaid_gate.add_argument("--min-sheets", type=int, default=4)
    navaid_gate.add_argument("--report-out", type=Path, default=None)
    navaid_gate.add_argument("--svg-out", type=Path, default=None)

    return parser


def main(argv: list[str] | None = None) -> None:
    args = _build_parser().parse_args(argv)
    if args.command == "seed":
        affine = cmd_seed(args.points, args.out)
        print(json.dumps(_affine_to_dict(affine), indent=2))
    elif args.command == "predict":
        points = cmd_predict(
            args.affine,
            args.theatre,
            args.lat_min,
            args.lat_max,
            args.lon_min,
            args.lon_max,
            args.graticule_step_deg,
            [(z, True) for z in args.utm_zone],
            args.utm_step_m,
            (args.utm_easting_min, args.utm_easting_max),
            (args.utm_northing_min, args.utm_northing_max),
            args.out,
        )
        print(f"{len(points)} predicted points -> {args.out}")
    elif args.command == "refine":
        points = cmd_refine(
            args.points,
            args.dcs_install,
            args.terrain,
            args.tier,
            args.half_window,
            args.centroid_uncertainty_m,
            args.metres_per_px,
            args.out,
        )
        n_refined = sum(1 for p in points if p.status == "refined")
        n_rejected = sum(1 for p in points if p.status == "rejected")
        print(f"refined {n_refined}, rejected {n_rejected} -> {args.out}")
    elif args.command == "crops":
        written = cmd_crops(
            args.points,
            args.dcs_install,
            args.terrain,
            args.tier,
            args.out_dir,
            args.half_window,
        )
        print(f"wrote {len(written)} crops -> {args.out_dir}")
    elif args.command == "solve":
        result = cmd_solve(
            args.points, args.metres_per_px, args.holdout_fraction, args.seed, args.out
        )
        print(json.dumps(result, indent=2))
    elif args.command == "accept":
        result = cmd_accept(
            args.solved,
            args.features,
            args.metres_per_px,
            args.median_threshold_m,
            args.max_threshold_m,
            args.min_points,
            args.min_sheets,
            args.report_out,
            args.svg_out,
        )
        print(json.dumps(result["verdict"], indent=2))
    elif args.command == "local-gate":
        result = cmd_local_gate(
            args.navaids,
            args.rough_affine,
            args.dcs_install,
            args.terrain,
            args.tier,
            args.half_window,
            args.corner_uncertainty_m,
            args.metres_per_px,
            args.median_threshold_m,
            args.max_threshold_m,
            args.min_points,
            args.min_sheets,
            args.report_out,
            args.svg_out,
        )
        print(json.dumps(result["verdict"], indent=2))
    elif args.command == "grid100-gate":
        result = cmd_grid100_gate(
            args.navaids,
            args.rough_affine,
            args.dcs_install,
            args.terrain,
            args.tier,
            args.corner_half_window,
            args.corner_uncertainty_m,
            args.tick_cross_half_width,
            args.tick_along_search,
            args.tick_uncertainty_m,
            args.tick_step_m,
            args.metres_per_px,
            args.holdout_every,
            args.median_threshold_m,
            args.max_threshold_m,
            args.min_points,
            args.min_sheets,
            args.report_out,
            args.svg_out,
        )
        print(json.dumps(result["verdict"], indent=2))
    elif args.command == "calibrate":
        seed = args.seed or (
            args.state_dir / f"calibration-{args.terrain}-{args.tier}.seed.json"
        )
        if args.watch:
            if not args.server:
                raise SystemExit("--watch needs --server")
            cmd_calibrate_watch(
                args.dcs_install,
                args.terrain,
                args.tier,
                seed,
                args.cache_dir,
                args.server,
                args.report_out,
                args.metres_per_px,
            )
        else:
            cmd_calibrate_once(
                args.dcs_install,
                args.terrain,
                args.tier,
                seed,
                args.cache_dir,
                args.server,
                args.report_out,
                args.metres_per_px,
            )
    elif args.command == "build-fit":
        cmd_build_fit(
            args.terrain,
            args.tier,
            args.server,
            args.metres_per_px,
            args.dcs_version,
            args.fit_id,
            args.out,
        )
    elif args.command == "navaid-gate":
        if args.push:
            cmd_navaid_gate_push(
                args.dcs_install,
                args.terrain,
                args.tier,
                args.fit,
                args.server,
                args.ring_radius_m,
                args.metres_per_px,
            )
        else:
            if args.report_out is None:
                raise SystemExit("--report needs --report-out")
            result = cmd_navaid_gate_report(
                args.dcs_install,
                args.terrain,
                args.tier,
                args.fit,
                args.server,
                args.metres_per_px,
                args.median_threshold_m,
                args.max_threshold_m,
                args.min_points,
                args.min_sheets,
                args.report_out,
                args.svg_out,
            )
            print(json.dumps(result["verdict"], indent=2))


if __name__ == "__main__":
    main()
