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
) -> list[float]:
    """Weighted least squares for `target ~= theta . basis_row` via the
    normal equations `(X^T W X) theta = X^T W y`. `n_params` is read off
    `basis_rows[0]`'s own length -- `fit_affine`'s `[x, z, 1.0]` (3
    terms) and `fit_polynomial_*`'s degree-2 `poly_basis` (6 terms)
    share this solver rather than each hand-rolling it (U8 100km-square
    gate run 3). Raises `ValueError` if fewer points than parameters,
    or the system is singular (collinear points, or too few distinct
    points for the requested degree)."""
    n_params = len(basis_rows[0]) if basis_rows else 0
    if len(basis_rows) < n_params:
        raise ValueError(f"need at least {n_params} points, got {len(basis_rows)}")
    xtw_x = [[0.0] * n_params for _ in range(n_params)]
    xtw_y = [0.0] * n_params
    for row, target, weight in zip(basis_rows, targets, weights, strict=True):
        for i in range(n_params):
            xtw_y[i] += weight * row[i] * target
            for j in range(n_params):
                xtw_x[i][j] += weight * row[i] * row[j]
    return _solve_linear_system(xtw_x, xtw_y)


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


# --------------------------------------------------------------------------
# U8, gate run 3: the printed grid is 100km squares with 10km ticks along
# their edges, not a 10km-square network (`fit_local_grid_square` above was
# built for the latter, which gate run 2 found does not exist on this
# chart -- stage2-gate-report-run2.md). A 100km square is wide enough that
# one affine may not track the projection's own curvature across it, so
# this fits an affine first and only escalates to a full quadratic if the
# affine's own held-out residual does not look like "tens of metres" (plan,
# Stage 2c run 3) -- and validates that *before* any navaid in the square
# is trusted, via a genuine out-of-sample split (hold out every k-th tick),
# never the training residual `fit_local_grid_square`'s corner check reports.
# --------------------------------------------------------------------------


def poly_basis(u: float, v: float, degree: int) -> list[float]:
    """Monomial basis for a bivariate polynomial: degree 1 is the
    affine's own `[1, u, v]` (3 terms); degree 2 adds the full
    quadratic cross-terms, `[1, u, v, u*u, u*v, v*v]` (6 terms). Raises
    `ValueError` for any other degree -- there is no plan call for a
    higher order, and `_weighted_least_squares` would silently accept
    one without this guard."""
    if degree == 1:
        return [1.0, u, v]
    if degree == 2:
        return [1.0, u, v, u * u, u * v, v * v]
    raise ValueError(f"unsupported polynomial degree {degree!r} (only 1 or 2)")


@dataclass(frozen=True, slots=True)
class PolyModel:
    """One bivariate polynomial map, `(u, v) -> (a, b)`, as the two
    independently-fit coefficient vectors over `poly_basis(u, v,
    degree)`. `fit_polynomial_xz_to_px`/`fit_polynomial_px_to_xz` each
    produce one of these -- the inverse is fit directly from the same
    control points with the roles of input/output swapped, never
    obtained by analytically inverting the forward map, because a
    quadratic 2D map has no closed-form inverse in general."""

    degree: int
    coeffs_a: tuple[float, ...]
    coeffs_b: tuple[float, ...]


def apply_polynomial(model: PolyModel, u: float, v: float) -> tuple[float, float]:
    basis = poly_basis(u, v, model.degree)
    a = sum(c * t for c, t in zip(model.coeffs_a, basis, strict=True))
    b = sum(c * t for c, t in zip(model.coeffs_b, basis, strict=True))
    return a, b


def fit_polynomial_xz_to_px(
    points: Sequence[ControlPoint], degree: int = 1
) -> PolyModel:
    """Fit `(x, z) -> chart_px` by weighted least squares at the given
    `degree`. Raises `ValueError` if there are fewer points than the
    degree's own parameter count (`poly_basis`'s length), surfaced by
    `_weighted_least_squares`."""
    basis_rows = [poly_basis(p.xz[0], p.xz[1], degree) for p in points]
    weights = [p.fit_weight for p in points]
    coeffs_col = _weighted_least_squares(basis_rows, [p.px[0] for p in points], weights)
    coeffs_row = _weighted_least_squares(basis_rows, [p.px[1] for p in points], weights)
    return PolyModel(
        degree=degree, coeffs_a=tuple(coeffs_col), coeffs_b=tuple(coeffs_row)
    )


def fit_polynomial_px_to_xz(
    points: Sequence[ControlPoint], degree: int = 1
) -> PolyModel:
    """Fit `chart_px -> (x, z)` by weighted least squares -- the
    inverse direction's own fit, not `fit_polynomial_xz_to_px` inverted
    (module note above)."""
    basis_rows = [poly_basis(p.px[0], p.px[1], degree) for p in points]
    weights = [p.fit_weight for p in points]
    coeffs_x = _weighted_least_squares(basis_rows, [p.xz[0] for p in points], weights)
    coeffs_z = _weighted_least_squares(basis_rows, [p.xz[1] for p in points], weights)
    return PolyModel(degree=degree, coeffs_a=tuple(coeffs_x), coeffs_b=tuple(coeffs_z))


def poly_forward_residual_m(
    model: PolyModel, point: ControlPoint, metres_per_px: float
) -> float:
    """`model`'s predicted chart px for `point`'s own `xz`, minus its
    actually-measured `px`, in ground metres -- the same convention as
    `compute_residuals`, but against a `PolyModel` rather than a
    `FitModel`, since a degree-2 `PolyModel` cannot be inverted to
    reuse that function's dispatch."""
    predicted = apply_polynomial(model, point.xz[0], point.xz[1])
    dx_px = predicted[0] - point.px[0]
    dy_px = predicted[1] - point.px[1]
    # `float(...)`: `x ** 0.5` types as `Any` in typeshed (a negative `x`
    # is a legal `complex` result at runtime), which `no-any-return`
    # flags on a direct `return` -- unlike the same expression elsewhere
    # in this module, assigned straight into an already-`float`-annotated
    # dataclass field (e.g. `compute_residuals`), where the same `Any`
    # is silently compatible and the check never fires.
    return float(((dx_px**2 + dy_px**2) ** 0.5) * metres_per_px)


def holdout_every_kth(
    ticks: Sequence[ControlPoint], k: int
) -> tuple[list[ControlPoint], list[ControlPoint]]:
    """Split `ticks` into `(train, holdout)` by holding out every
    `k`-th one (index 0, k, 2k, ...) -- the plan's own validation method
    ("hold out every k-th tick"), not a random split: a fixed, visibly
    reproducible choice of which ticks are never seen by the fit.
    Raises `ValueError` if `k < 2`, which would hold out everything."""
    if k < 2:
        raise ValueError(f"k must be >= 2 (holding out every tick), got {k!r}")
    train = [t for i, t in enumerate(ticks) if i % k != 0]
    holdout = [t for i, t in enumerate(ticks) if i % k == 0]
    return train, holdout


#: The plan's own bar for a correctly-identified 100km square's held-out
#: residual: "tens of metres" (plan, Stage 2c run 3) -- well under U6's
#: 100m median gate bar, since this is the fit's own self-consistency
#: check, not yet the DCS-vs-chart comparison U6 judges.
SQUARE_HOLDOUT_SANE_MEDIAN_M = 100.0


@dataclass(frozen=True, slots=True)
class SquareFitAttempt:
    degree: int
    holdout_residuals_m: tuple[float, ...]
    holdout_median_m: float
    holdout_max_m: float
    n_train: int
    n_holdout: int

    @property
    def sane(self) -> bool:
        return self.holdout_median_m <= SQUARE_HOLDOUT_SANE_MEDIAN_M


@dataclass(frozen=True, slots=True)
class SquareFitResult:
    """The chosen fit for one 100km square plus every degree this run
    tried, so a reader can see *why* degree 2 was reached (or wasn't)
    rather than only the final choice. `chosen` is the lowest degree
    whose held-out median looked sane, or the last degree tried if
    none did -- a caller still decides whether to trust it
    (`chosen.sane`), this function never silently reports a bad fit as
    good."""

    forward: PolyModel
    inverse: PolyModel
    chosen: SquareFitAttempt
    attempts: tuple[SquareFitAttempt, ...]


def fit_square_with_holdout(
    corners: Sequence[ControlPoint],
    ticks: Sequence[ControlPoint],
    metres_per_px: float,
    holdout_every: int = 3,
    max_degree: int = 2,
) -> SquareFitResult:
    """U8 100km-square gate run 3: fit chart px <-> DCS x/z from one
    printed 100km square's own 4 corners plus the ticks along its
    edges, holding out every `holdout_every`-th tick (never a corner --
    there are only 4, and losing one would leave the square itself
    under-anchored) for a genuine out-of-sample residual, which must
    look like "tens of metres" before any navaid inside the square is
    compared (plan). Tries an affine (degree 1) first; escalates to a
    full quadratic (degree 2) only if the affine's held-out median does
    not clear `SQUARE_HOLDOUT_SANE_MEDIAN_M` and there are enough
    points for it -- never escalates a fit that already passed.
    Raises `ValueError` if `ticks` is empty (nothing to hold out and
    validate against) or if even degree 1 has too few training points."""
    if not ticks:
        raise ValueError("no ticks given -- nothing to hold out and validate")
    train_ticks, holdout_ticks = holdout_every_kth(list(ticks), holdout_every)
    train = list(corners) + train_ticks

    attempts: list[SquareFitAttempt] = []
    chosen: SquareFitAttempt | None = None
    forward_chosen: PolyModel | None = None
    inverse_chosen: PolyModel | None = None
    for degree in range(1, max_degree + 1):
        min_points = len(poly_basis(0.0, 0.0, degree))
        if len(train) < min_points:
            if attempts:
                break
            raise ValueError(
                f"only {len(train)} training points, need at least {min_points} "
                f"for degree {degree}"
            )
        forward = fit_polynomial_xz_to_px(train, degree)
        inverse = fit_polynomial_px_to_xz(train, degree)
        residuals = tuple(
            poly_forward_residual_m(forward, t, metres_per_px) for t in holdout_ticks
        )
        attempt = SquareFitAttempt(
            degree=degree,
            holdout_residuals_m=residuals,
            holdout_median_m=statistics.median(residuals),
            holdout_max_m=max(residuals),
            n_train=len(train),
            n_holdout=len(holdout_ticks),
        )
        attempts.append(attempt)
        chosen, forward_chosen, inverse_chosen = attempt, forward, inverse
        if attempt.sane:
            break
    assert chosen is not None  # the loop above always sets this or raises
    assert forward_chosen is not None
    assert inverse_chosen is not None
    return SquareFitResult(
        forward=forward_chosen,
        inverse=inverse_chosen,
        chosen=chosen,
        attempts=tuple(attempts),
    )


@dataclass(frozen=True, slots=True)
class SquareNavaidFit:
    """One navaid's residual against a validated `SquareFitResult` --
    its chart px mapped through the inverse model to a predicted x/z,
    compared against its exact DCS-side position (a `beacons.lua`
    entry). Mirrors `LocalGridFit`'s shape for the 10km method, so a
    report can treat either the same way."""

    predicted_xz: tuple[float, float]
    actual_xz: tuple[float, float]
    residual_dx_m: float
    residual_dz_m: float
    residual_m: float
    residual_bearing_deg: float


def fit_navaid_against_square(
    square: SquareFitResult,
    feature_px: tuple[float, float],
    actual_xz: tuple[float, float],
) -> SquareNavaidFit:
    predicted_xz = apply_polynomial(square.inverse, feature_px[0], feature_px[1])
    dx_m = predicted_xz[0] - actual_xz[0]
    dz_m = predicted_xz[1] - actual_xz[1]
    return SquareNavaidFit(
        predicted_xz=predicted_xz,
        actual_xz=actual_xz,
        residual_dx_m=dx_m,
        residual_dz_m=dz_m,
        residual_m=(dx_m**2 + dz_m**2) ** 0.5,
        residual_bearing_deg=bearing_deg(dx_m, dz_m),
    )
