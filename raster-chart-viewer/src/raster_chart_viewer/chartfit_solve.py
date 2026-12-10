"""Offline chart-fit math: weighted least-squares affine, the piecewise
per-sheet model, spatially stratified hold-out selection, and the residual
report. Pure Python -- no numpy, no pyproj (`plans/hq-chart-layers/plan.md`
Stage 2b); the one dependency on DCS/chart-specific knowledge is the sheet
size (`SHEET_PX`), which mirrors `mosaic.py`'s own `SHEET_TILES_PER_SIDE *
TILE_SIZE_PX` (research note `2026-11-16-rastercharts-all-terrains-recon.md`
section E, pinned for Syria 32m by `test_mosaic.py`'s 4x4-sheet convention)
rather than importing `mosaic.py` itself, so this module stays free of any
runtime dependency on a real DCS install.

A fit is one `AffineParams` (`chart_px = M @ (x, z) + t`) either used alone
(the global model) or as the fallback of a `PerSheetModel`, whose `pieces`
hold one further-refined `AffineParams` per sheet that has enough points of
its own. `xz_to_px`/`px_to_xz` take either model, so a caller does not
branch on which kind it has.

Sheet assignment is always done in **pixel** space (`sheet_id_for_px`),
never in DCS x/z space: a sheet is a fixed rectangle on the printed chart,
and only the fallback model can turn an x/z into an approximate pixel to
place it in that rectangle before refining with the sheet's own piece
(`PerSheetModel.xz_to_px`). Going the other way (`px_to_xz`) has no such
chicken-and-egg problem -- the pixel already says which sheet it is in.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

#: One sheet's edge in chart pixels: `SHEET_TILES_PER_SIDE` (8) tiles of
#: `TILE_SIZE_PX` (1024) each -- mirrors `mosaic.py`'s own constants
#: without importing it (module docstring). Confirmed for Syria 32m by
#: `test_mosaic.py`'s 4x4-sheet convention (16 sheets, {aa,ab,xab,xac} x
#: {-2,-1,0,1}); applied uniformly to every terrain/tier per that module's
#: own "build it all first" posture (U3 there).
SHEET_PX = 8 * 1024

ControlKind = Literal[
    "graticule", "utm", "navaid", "runway_end", "runway_axis", "road_junction"
]
PxSource = Literal["auto_centroid", "by_eye"]
Role = Literal["fit", "holdout", "acceptance"]


@dataclass(frozen=True, slots=True)
class ControlPoint:
    """One point tying a chart pixel to a DCS x/z, with its provenance.

    `weight` for the least-squares solve is `1 / uncertainty_m**2`
    (`fit_weight`) -- a point measured to +/-1 px pulls the fit far harder
    than one picked by eye to +/-200 m, which is the point of carrying
    `uncertainty_m` at all rather than a bare value (root `CLAUDE.md`,
    provenance on every mixed DCS/external feature).
    """

    id: str
    kind: ControlKind
    px: tuple[float, float]
    xz: tuple[float, float]
    xz_source: str
    px_source: PxSource
    role: Role
    uncertainty_m: float

    def __post_init__(self) -> None:
        if self.uncertainty_m <= 0.0:
            raise ValueError(
                f"{self.id!r}: uncertainty_m must be > 0, got {self.uncertainty_m!r}"
            )

    @property
    def fit_weight(self) -> float:
        return 1.0 / (self.uncertainty_m**2)

    @property
    def sheet(self) -> str:
        return sheet_id_for_px(self.px)


def sheet_id_for_px(px: tuple[float, float]) -> str:
    """The sheet a chart pixel falls in, as `"<row>_<col>"` of
    `SHEET_PX`-sized blocks. Pixel space only -- see module docstring."""
    col, row = px
    return f"{int(row // SHEET_PX)}_{int(col // SHEET_PX)}"


@dataclass(frozen=True, slots=True)
class AffineParams:
    """`chart_px = (a*x + b*z + c, d*x + e*z + f)`. Also used, inverted,
    to go the other way (`px_to_xz`): the same six numbers, now read as
    `(x, z) = (a*px_col + b*px_row + c, d*px_col + e*px_row + f)` -- see
    `invert_affine`."""

    a: float
    b: float
    c: float
    d: float
    e: float
    f: float


def apply_affine(p: AffineParams, u: float, v: float) -> tuple[float, float]:
    return (p.a * u + p.b * v + p.c, p.d * u + p.e * v + p.f)


def invert_affine(p: AffineParams) -> AffineParams:
    """The inverse map, as its own `AffineParams` (module docstring).
    Raises `ValueError` if the linear part is singular (collinear fit
    points, or a degenerate synthetic case)."""
    det = p.a * p.e - p.b * p.d
    if abs(det) < 1e-12:
        raise ValueError(f"affine is singular (det={det!r}); cannot invert")
    inv_a = p.e / det
    inv_b = -p.b / det
    inv_d = -p.d / det
    inv_e = p.a / det
    inv_c = -(inv_a * p.c + inv_b * p.f)
    inv_f = -(inv_d * p.c + inv_e * p.f)
    return AffineParams(a=inv_a, b=inv_b, c=inv_c, d=inv_d, e=inv_e, f=inv_f)


def _solve_linear_system(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting on a square system.
    Pure Python (no numpy, per module docstring); `matrix`/`rhs` are
    consumed by copy. Raises `ValueError` if the system is singular."""
    n = len(rhs)
    aug = [row[:] + [rhs[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot_row = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot_row][col]) < 1e-12:
            raise ValueError("singular system: cannot solve")
        aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
        pivot = aug[col][col]
        aug[col] = [v / pivot for v in aug[col]]
        for r in range(n):
            if r == col:
                continue
            factor = aug[r][col]
            if factor == 0.0:
                continue
            aug[r] = [v - factor * aug[col][i] for i, v in enumerate(aug[r])]
    return [aug[r][n] for r in range(n)]


def _weighted_least_squares(
    basis_rows: Sequence[Sequence[float]],
    targets: Sequence[float],
    weights: Sequence[float],
) -> tuple[float, float, float]:
    """Weighted least squares for `target ~= a*basis[0] + b*basis[1] +
    c*basis[2]` via the normal equations `(X^T W X) theta = X^T W y`.
    `basis_rows` is `[[x, z, 1.0], ...]`. Raises `ValueError` if fewer
    than 3 points or the system is singular (collinear points)."""
    n_params = 3
    if len(basis_rows) < n_params:
        raise ValueError(f"need at least {n_params} points, got {len(basis_rows)}")
    xtw_x = [[0.0] * n_params for _ in range(n_params)]
    xtw_y = [0.0] * n_params
    for row, target, weight in zip(basis_rows, targets, weights, strict=True):
        for i in range(n_params):
            xtw_y[i] += weight * row[i] * target
            for j in range(n_params):
                xtw_x[i][j] += weight * row[i] * row[j]
    solved = _solve_linear_system(xtw_x, xtw_y)
    return solved[0], solved[1], solved[2]


def fit_affine(points: Sequence[ControlPoint]) -> AffineParams:
    """Fit one global affine `xz -> chart_px` by weighted least squares.
    Raises `ValueError` if fewer than 3 points, or the points are
    collinear in `xz` (a singular normal-equation system)."""
    basis = [[p.xz[0], p.xz[1], 1.0] for p in points]
    weights = [p.fit_weight for p in points]
    a, b, c = _weighted_least_squares(basis, [p.px[0] for p in points], weights)
    d, e, f = _weighted_least_squares(basis, [p.px[1] for p in points], weights)
    return AffineParams(a=a, b=b, c=c, d=d, e=e, f=f)


@dataclass(frozen=True, slots=True)
class PerSheetModel:
    """A global affine (`fallback`) plus a per-sheet refinement
    (`pieces`) for any sheet with enough of its own points. Sheet
    assignment is always from pixel space -- see module docstring."""

    fallback: AffineParams
    pieces: dict[str, AffineParams] = field(default_factory=dict)

    def xz_to_px(self, x: float, z: float) -> tuple[float, float]:
        approx = apply_affine(self.fallback, x, z)
        sheet = sheet_id_for_px(approx)
        piece = self.pieces.get(sheet)
        return apply_affine(piece if piece is not None else self.fallback, x, z)

    def px_to_xz(self, col: float, row: float) -> tuple[float, float]:
        sheet = sheet_id_for_px((col, row))
        piece = self.pieces.get(sheet)
        inv = invert_affine(piece if piece is not None else self.fallback)
        return apply_affine(inv, col, row)


FitModel = AffineParams | PerSheetModel


def model_xz_to_px(model: FitModel, x: float, z: float) -> tuple[float, float]:
    if isinstance(model, PerSheetModel):
        return model.xz_to_px(x, z)
    return apply_affine(model, x, z)


def model_px_to_xz(model: FitModel, col: float, row: float) -> tuple[float, float]:
    if isinstance(model, PerSheetModel):
        return model.px_to_xz(col, row)
    return apply_affine(invert_affine(model), col, row)


#: A sheet needs at least this many of its own points before it gets a
#: per-sheet piece rather than falling back to the global affine -- 3 is
#: the minimum any affine solve needs (`_weighted_least_squares`); one
#: spare point guards against an exactly-determined (zero-residual, so
#: untested) per-sheet fit.
MIN_POINTS_PER_SHEET_PIECE = 4


def fit_per_sheet(
    points: Sequence[ControlPoint],
    min_points_per_sheet: int = MIN_POINTS_PER_SHEET_PIECE,
) -> PerSheetModel:
    """Fit the global affine, then refit any sheet with at least
    `min_points_per_sheet` of its own points as its own piece. A sheet
    with fewer points keeps using the global fallback -- never fit from
    too few points, and never left without *some* model."""
    fallback = fit_affine(points)
    by_sheet: dict[str, list[ControlPoint]] = {}
    for p in points:
        by_sheet.setdefault(p.sheet, []).append(p)
    pieces = {
        sheet: fit_affine(pts)
        for sheet, pts in by_sheet.items()
        if len(pts) >= min_points_per_sheet
    }
    return PerSheetModel(fallback=fallback, pieces=pieces)


def stratified_holdout_split(
    points: Sequence[ControlPoint],
    holdout_fraction: float = 0.2,
    seed: int = 42,
) -> tuple[list[ControlPoint], list[ControlPoint]]:
    """Split `points` into `(train, holdout)`, holding out a fraction of
    *each* sheet's own points rather than a fraction of the pool as a
    whole -- so a hold-out residual drawn from several sheets, never
    only one (plan, Stage 2b: "a hold-out split that never draws from a
    single sheet"). A sheet with fewer than 2 points contributes nothing
    to holdout (there is nothing to spare)."""
    rng = random.Random(seed)
    by_sheet: dict[str, list[ControlPoint]] = {}
    for p in points:
        by_sheet.setdefault(p.sheet, []).append(p)

    train: list[ControlPoint] = []
    holdout: list[ControlPoint] = []
    for pts in by_sheet.values():
        shuffled = pts[:]
        rng.shuffle(shuffled)
        n_holdout = (
            max(1, round(len(shuffled) * holdout_fraction)) if len(shuffled) >= 2 else 0
        )
        holdout.extend(shuffled[:n_holdout])
        train.extend(shuffled[n_holdout:])
    return train, holdout


@dataclass(frozen=True, slots=True)
class PointResidual:
    point_id: str
    kind: ControlKind
    sheet: str
    predicted_px: tuple[float, float]
    actual_px: tuple[float, float]
    residual_m: float


@dataclass(frozen=True, slots=True)
class ResidualStats:
    n: int
    median_m: float
    p90_m: float
    max_m: float

    @staticmethod
    def from_values(values: Sequence[float]) -> ResidualStats:
        if not values:
            return ResidualStats(n=0, median_m=0.0, p90_m=0.0, max_m=0.0)
        ordered = sorted(values)
        p90_index = min(len(ordered) - 1, max(0, round(0.9 * (len(ordered) - 1))))
        return ResidualStats(
            n=len(ordered),
            median_m=statistics.median(ordered),
            p90_m=ordered[p90_index],
            max_m=ordered[-1],
        )


@dataclass(frozen=True, slots=True)
class ResidualReport:
    per_point: list[PointResidual]
    overall: ResidualStats
    by_sheet: dict[str, ResidualStats]
    by_kind: dict[str, ResidualStats]


def compute_residuals(
    model: FitModel,
    points: Sequence[ControlPoint],
    metres_per_px: float,
) -> ResidualReport:
    """Residual = `model`'s predicted chart px for each point's own `xz`,
    minus its actually-measured `px`, converted to ground metres via the
    tier's nominal scale (plan diagram, "The fit procedure and its
    gate"). `metres_per_px` is passed in, never assumed, so this module
    carries no Syria-specific constant."""
    per_point: list[PointResidual] = []
    by_sheet: dict[str, list[float]] = {}
    by_kind: dict[str, list[float]] = {}
    all_values: list[float] = []
    for p in points:
        predicted = model_xz_to_px(model, p.xz[0], p.xz[1])
        dx_px = predicted[0] - p.px[0]
        dy_px = predicted[1] - p.px[1]
        residual_m = ((dx_px**2 + dy_px**2) ** 0.5) * metres_per_px
        per_point.append(
            PointResidual(
                point_id=p.id,
                kind=p.kind,
                sheet=p.sheet,
                predicted_px=predicted,
                actual_px=p.px,
                residual_m=residual_m,
            )
        )
        all_values.append(residual_m)
        by_sheet.setdefault(p.sheet, []).append(residual_m)
        by_kind.setdefault(p.kind, []).append(residual_m)

    return ResidualReport(
        per_point=per_point,
        overall=ResidualStats.from_values(all_values),
        by_sheet={k: ResidualStats.from_values(v) for k, v in by_sheet.items()},
        by_kind={k: ResidualStats.from_values(v) for k, v in by_kind.items()},
    )


@dataclass(frozen=True, slots=True)
class GateVerdict:
    passed: bool
    reason: str
    median_m: float
    max_m: float
    n_points: int
    n_sheets: int


def gate_verdict(
    report: ResidualReport,
    median_threshold_m: float = 100.0,
    max_threshold_m: float = 200.0,
    min_points: int = 12,
    min_sheets: int = 4,
) -> GateVerdict:
    """U6: median at most `median_threshold_m` and every point at most
    `max_threshold_m`, over at least `min_points` points on at least
    `min_sheets` sheets. Returns the verdict with the numbers it was
    judged against, never a bare bool -- a failing report must still say
    why."""
    n_sheets = len({pr.sheet for pr in report.per_point})
    if report.overall.n < min_points:
        return GateVerdict(
            passed=False,
            reason=(f"only {report.overall.n} points, need at least {min_points}"),
            median_m=report.overall.median_m,
            max_m=report.overall.max_m,
            n_points=report.overall.n,
            n_sheets=n_sheets,
        )
    if n_sheets < min_sheets:
        return GateVerdict(
            passed=False,
            reason=f"only {n_sheets} sheets, need at least {min_sheets}",
            median_m=report.overall.median_m,
            max_m=report.overall.max_m,
            n_points=report.overall.n,
            n_sheets=n_sheets,
        )
    if report.overall.median_m > median_threshold_m:
        return GateVerdict(
            passed=False,
            reason=(
                f"median {report.overall.median_m:.1f} m exceeds "
                f"{median_threshold_m:.1f} m"
            ),
            median_m=report.overall.median_m,
            max_m=report.overall.max_m,
            n_points=report.overall.n,
            n_sheets=n_sheets,
        )
    if report.overall.max_m > max_threshold_m:
        return GateVerdict(
            passed=False,
            reason=(
                f"max {report.overall.max_m:.1f} m exceeds {max_threshold_m:.1f} m"
            ),
            median_m=report.overall.median_m,
            max_m=report.overall.max_m,
            n_points=report.overall.n,
            n_sheets=n_sheets,
        )
    return GateVerdict(
        passed=True,
        reason="median and max within U6 bounds",
        median_m=report.overall.median_m,
        max_m=report.overall.max_m,
        n_points=report.overall.n,
        n_sheets=n_sheets,
    )


def bearing_deg(dx: float, dz: float) -> float:
    """Compass bearing of the vector `(dx, dz)` -- `dx` is the DCS
    x-axis (north) component, `dz` the z-axis (east) component, the same
    convention `xz`/`dcs_coords` already use (`+proj=tmerc +axis=neu`).
    0 deg = north, 90 deg = east, wrapped to `[0, 360)`. `(0, 0)` is
    defined as `0.0` rather than raising -- a zero residual has no
    direction, and a caller summarising many residuals should not need
    to special-case it."""
    return math.degrees(math.atan2(dz, dx)) % 360.0


@dataclass(frozen=True, slots=True)
class LocalGridFit:
    """One U8 grid-square-local fit: an affine built from exactly one
    printed 10km UTM square's 4 corner crossings, plus one feature's own
    residual against it. `corner_residuals` is the fit's self-consistency
    at those same 4 points (there are too few to hold any out) -- real,
    expected to be small (tens of metres, plan U8) if the square's
    crossings were measured cleanly, and a warning sign if not.
    `predicted_xz` is the feature's chart pixel mapped through the
    *inverse* of the local affine; `residual_*` compares that against
    the feature's own DCS-side ground truth (e.g. a `beacons.lua` entry)
    -- never the other way around, since the fit's input is the chart's
    printed grid, not the feature."""

    affine: AffineParams
    corner_residuals: ResidualReport
    predicted_xz: tuple[float, float]
    actual_xz: tuple[float, float]
    residual_dx_m: float
    residual_dz_m: float
    residual_m: float
    residual_bearing_deg: float


def fit_local_grid_square(
    corners: Sequence[ControlPoint],
    feature_px: tuple[float, float],
    actual_xz: tuple[float, float],
    metres_per_px: float,
) -> LocalGridFit:
    """Stage 2 U8: fit one affine from `corners` (a printed grid square's
    4 crossings, each carrying its own measured chart px and its exact
    DCS x/z from the printed UTM via `dcs_coords`), report that affine's
    own residual at those same corners, then map `feature_px` through
    its inverse to a predicted x/z and compare against `actual_xz`.

    `corners` needs at least 3 non-collinear points (`fit_affine`'s own
    requirement, surfaced here under the caller's feature); the intended
    call always passes the square's 4 corners -- a caller measuring
    fewer should say so rather than silently proceeding on 3."""
    affine = fit_affine(corners)
    corner_residuals = compute_residuals(affine, corners, metres_per_px)
    inverse = invert_affine(affine)
    predicted_xz = apply_affine(inverse, feature_px[0], feature_px[1])
    dx_m = predicted_xz[0] - actual_xz[0]
    dz_m = predicted_xz[1] - actual_xz[1]
    return LocalGridFit(
        affine=affine,
        corner_residuals=corner_residuals,
        predicted_xz=predicted_xz,
        actual_xz=actual_xz,
        residual_dx_m=dx_m,
        residual_dz_m=dz_m,
        residual_m=(dx_m**2 + dz_m**2) ** 0.5,
        residual_bearing_deg=bearing_deg(dx_m, dz_m),
    )
