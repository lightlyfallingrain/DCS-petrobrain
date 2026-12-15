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
from collections.abc import Callable, Sequence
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
    `basis_rows[0]`'s own length, generically -- `fit_affine`'s own
    `[x, z, 1.0]` (3 terms) is the one caller left since Stage 2.6
    removed the U8 100km-square gate's degree-2 polynomial basis.
    Raises `ValueError` if fewer points than parameters, or the system
    is singular (collinear points, or too few distinct points for the
    requested degree)."""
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


#: U6's own gate bar (plan, "U6: The acceptance bar for '~100 m'"):
#: median at most 100 m, every point at most 200 m, over at least 12
#: points on at least 4 sheets. Named here (not just `gate_verdict`'s
#: own defaults) so `server.py`'s `PUT .../fits` route can re-check a
#: fit's embedded `accept_median_m`/`accept_max_m` against the same
#: numbers the tool judged it by, independently -- the server never
#: trusts a caller's own claim that its gate passed (root `CLAUDE.md`,
#: "code owns truth"), the same reasoning `paper_sheets._anchor_control`
#: already applies to a click crossing the tool's own HTTP boundary.
#:
#: U21 (user, 2026-12-12) replaced U6's 100 m / 200 m bar: the first live
#: run showed the 1:1M chart prints navaid symbols 0.3-1.7 km from where
#: DCS places them, scattered in every direction, while the graticule fits
#: to ~23 m. The navaid check is now a coarse one -- median at most
#: 1000 m, every point at most 2000 m (a first cut, from that run's
#: 663 m / 1735 m) -- plus no sheet whose navaids all miss one way
#: (`fit_chart.py`'s `_sheet_coherence`). The accuracy claim rests on the
#: per-cell graticule fit instead.
GATE_MEDIAN_THRESHOLD_M = 1000.0
GATE_MAX_THRESHOLD_M = 2000.0
GATE_MIN_POINTS = 12
GATE_MIN_SHEETS = 4


#: U21: a sheet whose navaids all miss the same way is a fit problem, not
#: print scatter. Flagged when at least `SHIFT_MIN_POINTS` navaids on it
#: have a mean miss vector of at least `SHIFT_MIN_M` that is at least
#: `SHIFT_MIN_RATIO` of their mean miss length (1.0 = all exactly the same
#: way). First cut: on the first live run the misses averaged to a 188 m
#: vector over 19 navaids that missed by 663 m (median).
SHIFT_MIN_POINTS = 3
SHIFT_MIN_M = 500.0
SHIFT_MIN_RATIO = 0.7


@dataclass(frozen=True, slots=True)
class SheetShift:
    n: int
    shift_m: float  # length of the mean miss vector (actual - predicted)
    mean_m: float  # mean miss length
    shifted: bool


def sheet_shifts(
    per_point: list[PointResidual], metres_per_px: float
) -> dict[str, SheetShift]:
    """U21: per sheet, whether its points all miss the same way."""
    by_sheet: dict[str, list[PointResidual]] = {}
    for pr in per_point:
        by_sheet.setdefault(pr.sheet, []).append(pr)
    out: dict[str, SheetShift] = {}
    for sheet, prs in by_sheet.items():
        n = len(prs)
        mx = sum(p.actual_px[0] - p.predicted_px[0] for p in prs) / n * metres_per_px
        my = sum(p.actual_px[1] - p.predicted_px[1] for p in prs) / n * metres_per_px
        shift_m = math.hypot(mx, my)
        mean_m = sum(p.residual_m for p in prs) / n
        out[sheet] = SheetShift(
            n=n,
            shift_m=shift_m,
            mean_m=mean_m,
            shifted=n >= SHIFT_MIN_POINTS
            and shift_m >= SHIFT_MIN_M
            and shift_m >= SHIFT_MIN_RATIO * mean_m,
        )
    return out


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
    median_threshold_m: float = GATE_MEDIAN_THRESHOLD_M,
    max_threshold_m: float = GATE_MAX_THRESHOLD_M,
    min_points: int = GATE_MIN_POINTS,
    min_sheets: int = GATE_MIN_SHEETS,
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
        reason="median and max within the gate bar",
        median_m=report.overall.median_m,
        max_m=report.overall.max_m,
        n_points=report.overall.n,
        n_sheets=n_sheets,
    )


# --------------------------------------------------------------------------
# Chart projection model (U9, gate run 4): chart px -> affine -> projected
# metres -> map projection inverse -> lat/lon, fitted once to many printed
# graticule/UTM line samples. Pure Python like the rest of this module:
# WGS84 ellipsoidal LCC (one standard parallel) and transverse Mercator
# (Snyder's series, also used for UTM), checked against pyproj by
# `test_chartfit_solve.py` when pyproj is installed (the `fit` group).
# --------------------------------------------------------------------------

WGS84_A_M = 6378137.0
_WGS84_F = 1.0 / 298.257223563
_E2 = _WGS84_F * (2.0 - _WGS84_F)
_E = math.sqrt(_E2)
_EP2 = _E2 / (1.0 - _E2)
#: Metres per degree of latitude on a sphere of WGS84's mean radius --
#: only to express a lat/lon *residual* in ground metres, never to place
#: anything.
_METRES_PER_DEGREE = 6371008.8 * math.pi / 180.0
UTM_K0 = 0.9996
UTM_FALSE_EASTING_M = 500_000.0

ProjectionKind = Literal["lcc", "tmerc"]


def _lcc_t(phi: float) -> float:
    s = _E * math.sin(phi)
    ratio: float = ((1.0 - s) / (1.0 + s)) ** (_E / 2.0)
    return math.tan(math.pi / 4.0 - phi / 2.0) / ratio


def _lcc_constants(lat1_deg: float) -> tuple[float, float, float]:
    phi1 = math.radians(lat1_deg)
    n = math.sin(phi1)
    m1 = math.cos(phi1) / math.sqrt(1.0 - _E2 * math.sin(phi1) ** 2)
    big_f = m1 / (n * _lcc_t(phi1) ** n)
    rho0 = WGS84_A_M * big_f * _lcc_t(phi1) ** n
    return n, big_f, rho0


def lcc_forward(
    lat1_deg: float, lon0_deg: float, lat_deg: float, lon_deg: float
) -> tuple[float, float]:
    """WGS84 Lambert conformal conic, one standard parallel `lat1_deg`
    (also the origin latitude), scale 1 on it. Returns (x, y) metres."""
    n, big_f, rho0 = _lcc_constants(lat1_deg)
    rho = WGS84_A_M * big_f * _lcc_t(math.radians(lat_deg)) ** n
    theta = n * math.radians(lon_deg - lon0_deg)
    return rho * math.sin(theta), rho0 - rho * math.cos(theta)


def lcc_inverse(
    lat1_deg: float, lon0_deg: float, x: float, y: float
) -> tuple[float, float]:
    """Inverse of `lcc_forward`: (lat, lon) degrees. Northern-hemisphere
    cone only (`lat1_deg > 0`), which is every DCS theatre with a chart."""
    n, big_f, rho0 = _lcc_constants(lat1_deg)
    rho = math.hypot(x, rho0 - y)
    theta = math.atan2(x, rho0 - y)
    t = (rho / (WGS84_A_M * big_f)) ** (1.0 / n)
    phi = math.pi / 2.0 - 2.0 * math.atan(t)
    for _ in range(20):
        s = _E * math.sin(phi)
        nxt = math.pi / 2.0 - 2.0 * math.atan(t * ((1.0 - s) / (1.0 + s)) ** (_E / 2.0))
        done = abs(nxt - phi) < 1e-13
        phi = nxt
        if done:
            break
    return math.degrees(phi), lon0_deg + math.degrees(theta / n)


def _meridian_arc_m(phi: float) -> float:
    e2, e4, e6 = _E2, _E2 * _E2, _E2**3
    return WGS84_A_M * (
        (1 - e2 / 4 - 3 * e4 / 64 - 5 * e6 / 256) * phi
        - (3 * e2 / 8 + 3 * e4 / 32 + 45 * e6 / 1024) * math.sin(2 * phi)
        + (15 * e4 / 256 + 45 * e6 / 1024) * math.sin(4 * phi)
        - (35 * e6 / 3072) * math.sin(6 * phi)
    )


def tm_forward(
    lon0_deg: float, k0: float, lat_deg: float, lon_deg: float
) -> tuple[float, float]:
    """WGS84 transverse Mercator (Snyder's series), origin on the equator,
    no false easting/northing. Within 3.5 deg of `lon0_deg` it agrees with
    pyproj to ~1 mm, at 6.5 deg to ~0.1 m (measured, see the test)."""
    phi = math.radians(lat_deg)
    sp, cp = math.sin(phi), math.cos(phi)
    tn = math.tan(phi)
    nu = WGS84_A_M / math.sqrt(1 - _E2 * sp * sp)
    t2 = tn * tn
    c = _EP2 * cp * cp
    a = math.radians(lon_deg - lon0_deg) * cp
    x = (
        k0
        * nu
        * (
            a
            + (1 - t2 + c) * a**3 / 6
            + (5 - 18 * t2 + t2 * t2 + 72 * c - 58 * _EP2) * a**5 / 120
        )
    )
    y = k0 * (
        _meridian_arc_m(phi)
        + nu
        * tn
        * (
            a * a / 2
            + (5 - t2 + 9 * c + 4 * c * c) * a**4 / 24
            + (61 - 58 * t2 + t2 * t2 + 600 * c - 330 * _EP2) * a**6 / 720
        )
    )
    return x, y


def tm_inverse(lon0_deg: float, k0: float, x: float, y: float) -> tuple[float, float]:
    """Inverse of `tm_forward`: (lat, lon) degrees."""
    e2 = _E2
    mu = (y / k0) / (WGS84_A_M * (1 - e2 / 4 - 3 * e2 * e2 / 64 - 5 * e2**3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    phi1 = (
        mu
        + (3 * e1 / 2 - 27 * e1**3 / 32) * math.sin(2 * mu)
        + (21 * e1 * e1 / 16 - 55 * e1**4 / 32) * math.sin(4 * mu)
        + (151 * e1**3 / 96) * math.sin(6 * mu)
        + (1097 * e1**4 / 512) * math.sin(8 * mu)
    )
    s1, c1 = math.sin(phi1), math.cos(phi1)
    t1 = math.tan(phi1) ** 2
    cc = _EP2 * c1 * c1
    nu1 = WGS84_A_M / math.sqrt(1 - e2 * s1 * s1)
    r1 = WGS84_A_M * (1 - e2) / (1 - e2 * s1 * s1) ** 1.5
    d = x / (nu1 * k0)
    phi = phi1 - (nu1 * math.tan(phi1) / r1) * (
        d * d / 2
        - (5 + 3 * t1 + 10 * cc - 4 * cc * cc - 9 * _EP2) * d**4 / 24
        + (61 + 90 * t1 + 298 * cc + 45 * t1 * t1 - 252 * _EP2 - 3 * cc * cc)
        * d**6
        / 720
    )
    lam = (
        d
        - (1 + 2 * t1 + cc) * d**3 / 6
        + (5 - 2 * cc + 28 * t1 - 3 * cc * cc + 8 * _EP2 + 24 * t1 * t1) * d**5 / 120
    ) / c1
    return math.degrees(phi), lon0_deg + math.degrees(lam)


def utm_central_meridian_deg(zone: int) -> float:
    return zone * 6.0 - 183.0


def wgs84_to_utm_north(
    zone: int, lat_deg: float, lon_deg: float
) -> tuple[float, float]:
    """Forced-zone UTM (northern hemisphere) easting/northing, from the
    same TM series -- so a printed UTM line can be a fit residual without
    pyproj (a chart near a zone edge prints both zones' grids)."""
    x, y = tm_forward(utm_central_meridian_deg(zone), UTM_K0, lat_deg, lon_deg)
    return x + UTM_FALSE_EASTING_M, y


#: The fixed meridian an LCC model's cone is centred on. Rotating the
#: cone about its apex is a rigid motion the affine absorbs, so for LCC
#: only the cone constant (the standard parallel) is a shape parameter;
#: any value inside the chart works here.
LCC_LON0_DEG = 36.0
#: The fixed origin latitude of a TM model: changing it only translates
#: the projected plane, which the affine absorbs.
TM_LAT0_DEG = 0.0
#: Chart px are centred on this before the affine, in units of 1000 px,
#: to keep the normal equations well conditioned (Syria 32m: 32768 px).
PROJECTION_PX_CENTRE = 16384.0


@dataclass(frozen=True, slots=True)
class ProjectionModel:
    """Inverse-direction chart model: `projected = M @ ((px - centre) /
    1000) + t`, then the map projection's inverse gives lat/lon.

    `shape` is the projection's one parameter the affine cannot absorb:
    the standard parallel for `lcc` (cone constant), the central meridian
    for `tmerc`. Scale, rotation, shear and offset of the printed/scanned
    sheet live in `m11..m22, tx, ty`."""

    kind: ProjectionKind
    shape: float
    m11: float
    m12: float
    m21: float
    m22: float
    tx: float
    ty: float

    def params(self) -> list[float]:
        return [self.shape, self.m11, self.m12, self.m21, self.m22, self.tx, self.ty]

    @staticmethod
    def from_params(kind: ProjectionKind, p: Sequence[float]) -> ProjectionModel:
        return ProjectionModel(kind, p[0], p[1], p[2], p[3], p[4], p[5], p[6])

    def projected(self, col: float, row: float) -> tuple[float, float]:
        u = (col - PROJECTION_PX_CENTRE) / 1000.0
        v = (row - PROJECTION_PX_CENTRE) / 1000.0
        return (
            self.m11 * u + self.m12 * v + self.tx,
            self.m21 * u + self.m22 * v + self.ty,
        )

    def px_to_latlon(self, col: float, row: float) -> tuple[float, float]:
        x, y = self.projected(col, row)
        if self.kind == "lcc":
            return lcc_inverse(self.shape, LCC_LON0_DEG, x, y)
        lat, lon = tm_inverse(
            self.shape, 1.0, x, y + _meridian_arc_m(math.radians(TM_LAT0_DEG))
        )
        return lat, lon

    def latlon_to_px(self, lat_deg: float, lon_deg: float) -> tuple[float, float]:
        if self.kind == "lcc":
            x, y = lcc_forward(self.shape, LCC_LON0_DEG, lat_deg, lon_deg)
        else:
            x, y = tm_forward(self.shape, 1.0, lat_deg, lon_deg)
            y -= _meridian_arc_m(math.radians(TM_LAT0_DEG))
        det = self.m11 * self.m22 - self.m12 * self.m21
        dx, dy = x - self.tx, y - self.ty
        u = (self.m22 * dx - self.m12 * dy) / det
        v = (-self.m21 * dx + self.m11 * dy) / det
        return u * 1000.0 + PROJECTION_PX_CENTRE, v * 1000.0 + PROJECTION_PX_CENTRE


ChartControlKind = Literal[
    "point", "meridian", "parallel", "utm_easting", "utm_northing"
]


@dataclass(frozen=True, slots=True)
class ChartControl:
    """One measured printed-grid sample. `point`: a crossing, `value` =
    lat, `value2` = lon (2-D residual). `meridian`/`parallel`: a sample on
    the printed line of longitude/latitude `value` (1-D residual, across
    the line). `utm_easting`/`utm_northing`: a sample on the printed UTM
    line `value` metres in forced zone `zone`. `group` names the printed
    line or region the sample belongs to, for hold-out by group."""

    px: tuple[float, float]
    kind: ChartControlKind
    value: float
    value2: float = 0.0
    zone: int = 0
    group: str = ""

    def __post_init__(self) -> None:
        for v in (*self.px, self.value, self.value2):
            if not math.isfinite(v):
                raise ValueError(f"non-finite value in chart control {self!r}")


def control_residual_m(model: ProjectionModel, ctrl: ChartControl) -> list[float]:
    """Ground-metre residual(s) of `ctrl` under `model`: the model's lat/lon
    at the measured px minus what the printed line says. One value for a
    line sample (across the line), two (north, east) for a `point`."""
    lat, lon = model.px_to_latlon(ctrl.px[0], ctrl.px[1])
    coslat = math.cos(math.radians(lat))
    if ctrl.kind == "point":
        return [
            (lat - ctrl.value) * _METRES_PER_DEGREE,
            (lon - ctrl.value2) * _METRES_PER_DEGREE * coslat,
        ]
    if ctrl.kind == "meridian":
        return [(lon - ctrl.value) * _METRES_PER_DEGREE * coslat]
    if ctrl.kind == "parallel":
        return [(lat - ctrl.value) * _METRES_PER_DEGREE]
    easting, northing = wgs84_to_utm_north(ctrl.zone, lat, lon)
    if ctrl.kind == "utm_easting":
        return [easting - ctrl.value]
    return [northing - ctrl.value]


def control_error_m(model: ProjectionModel, ctrl: ChartControl) -> float:
    """Magnitude of `control_residual_m` (2-D distance for a point)."""
    return math.sqrt(sum(r * r for r in control_residual_m(model, ctrl)))


def initial_projection_model(
    kind: ProjectionKind,
    shape: float,
    points: Sequence[tuple[tuple[float, float], float, float]],
) -> ProjectionModel:
    """Linear least-squares affine for a fixed `shape` from >= 3 points
    `(px, lat, lon)` -- a seed for `fit_projection_model`."""
    rows: list[list[float]] = []
    xs: list[float] = []
    ys: list[float] = []
    for (col, row), lat, lon in points:
        if kind == "lcc":
            x, y = lcc_forward(shape, LCC_LON0_DEG, lat, lon)
        else:
            x, y = tm_forward(shape, 1.0, lat, lon)
            y -= _meridian_arc_m(math.radians(TM_LAT0_DEG))
        rows.append(
            [
                (col - PROJECTION_PX_CENTRE) / 1000.0,
                (row - PROJECTION_PX_CENTRE) / 1000.0,
                1.0,
            ]
        )
        xs.append(x)
        ys.append(y)
    ones = [1.0] * len(rows)
    ex = _weighted_least_squares(rows, xs, ones)
    ny = _weighted_least_squares(rows, ys, ones)
    return ProjectionModel(kind, shape, ex[0], ex[1], ny[0], ny[1], ex[2], ny[2])


@dataclass(frozen=True, slots=True)
class ProjectionFit:
    model: ProjectionModel
    kept: tuple[bool, ...]
    #: `(index into controls, error_m)` of every control rejected as an
    #: outlier, so a report can say how many and why.
    rejected: tuple[tuple[int, float], ...]
    robust_sigma_m: float
    iterations: int


#: Huber threshold in robust sigmas: residuals beyond it are down-weighted
#: (linearly), not dropped.
HUBER_K = 1.5
#: Finite-difference steps per parameter (shape deg; affine linear part
#: in metres per 1000 px; translation metres).
_FD_STEPS = (1e-4, 1e-3, 1e-3, 1e-3, 1e-3, 1.0, 1.0)
#: Largest shape change accepted in one Gauss-Newton step (deg): shape is
#: nearly collinear with the affine, and an unclamped step can leave the
#: projection's valid domain on a small or one-sided control set.
_MAX_SHAPE_STEP_DEG = 1.0


def _robust_sigma(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    med = statistics.median(values)
    return 1.4826 * statistics.median([abs(v - med) for v in values]) + 1e-6


def _residual_vector(
    model: ProjectionModel, controls: Sequence[ChartControl]
) -> tuple[list[float], list[int]]:
    rows: list[float] = []
    owner: list[int] = []
    for i, ctrl in enumerate(controls):
        for r in control_residual_m(model, ctrl):
            rows.append(r)
            owner.append(i)
    return rows, owner


def _gauss_newton(
    model: ProjectionModel,
    controls: Sequence[ChartControl],
    fit_shape: bool,
    iterations: int,
) -> tuple[ProjectionModel, float, int]:
    p = model.params()
    sigma = 0.0
    used = 0
    for used in range(1, iterations + 1):
        current = ProjectionModel.from_params(model.kind, p)
        r, _ = _residual_vector(current, controls)
        sigma = _robust_sigma(r)
        w = [1.0 if abs(v) <= HUBER_K * sigma else HUBER_K * sigma / abs(v) for v in r]
        active = range(0 if fit_shape else 1, len(p))
        cols: dict[int, list[float]] = {}
        for j in active:
            q = list(p)
            q[j] += _FD_STEPS[j]
            rj, _ = _residual_vector(
                ProjectionModel.from_params(model.kind, q), controls
            )
            cols[j] = [(a - b) / _FD_STEPS[j] for a, b in zip(rj, r, strict=True)]
        idx = list(active)
        n = len(idx)
        h = [[0.0] * n for _ in range(n)]
        g = [0.0] * n
        for k in range(len(r)):
            wk = w[k]
            jk = [cols[j][k] for j in idx]
            for a in range(n):
                g[a] += wk * jk[a] * r[k]
                for b in range(a, n):
                    h[a][b] += wk * jk[a] * jk[b]
        for a in range(n):
            for b in range(a):
                h[a][b] = h[b][a]
            h[a][a] *= 1.0 + 1e-10
            h[a][a] += 1e-12
        step = _solve_linear_system(h, [-v for v in g])
        moved = 0.0
        for a, j in enumerate(idx):
            s = step[a]
            if j == 0:
                s = max(-_MAX_SHAPE_STEP_DEG, min(_MAX_SHAPE_STEP_DEG, s))
            p[j] += s
            moved = max(moved, abs(s) / _FD_STEPS[j])
        if moved < 1e-2:
            break
    return ProjectionModel.from_params(model.kind, p), sigma, used


def fit_projection_model(
    controls: Sequence[ChartControl],
    initial: ProjectionModel,
    *,
    fit_shape: bool = True,
    iterations: int = 40,
    reject_sigma: float = 4.0,
    max_rejection_rounds: int = 4,
) -> ProjectionFit:
    """Robust fit: Huber-weighted Gauss-Newton (numeric Jacobian), then
    every control whose error exceeds `reject_sigma` robust sigmas is
    dropped and the fit repeated, until the rejected set is stable.
    Raises `ValueError` if fewer controls than parameters remain."""
    n_params = 7 if fit_shape else 6
    kept = [True] * len(controls)
    model = initial
    sigma = 0.0
    used = 0
    for _ in range(max_rejection_rounds):
        subset = [c for c, k in zip(controls, kept, strict=True) if k]
        if len(subset) < n_params:
            raise ValueError(f"need at least {n_params} controls, got {len(subset)}")
        model, sigma, used = _gauss_newton(model, subset, fit_shape, iterations)
        errors = [control_error_m(model, c) for c in controls]
        kept_errors = [e for e, k in zip(errors, kept, strict=True) if k]
        scale = 1.4826 * statistics.median(kept_errors) + 1e-6
        new_kept = [e <= reject_sigma * scale for e in errors]
        if new_kept == kept:
            break
        kept = new_kept
    errors = [control_error_m(model, c) for c in controls]
    rejected = tuple(
        (i, e) for i, (e, k) in enumerate(zip(errors, kept, strict=True)) if not k
    )
    return ProjectionFit(
        model=model,
        kept=tuple(kept),
        rejected=rejected,
        robust_sigma_m=sigma,
        iterations=used,
    )


@dataclass(frozen=True, slots=True)
class GroupHoldout:
    group: str
    n: int
    stats: ResidualStats


@dataclass(frozen=True, slots=True)
class ProjectionHoldoutReport:
    """Every control's error when its whole group was left out of the fit
    (`overall`), and per group. A group is a spatial unit -- a printed
    line, or a region of the chart -- so the number says how the model
    does where it has seen nothing, not how well it memorised a point."""

    overall: ResidualStats
    per_group: tuple[GroupHoldout, ...]


def holdout_by_group(
    controls: Sequence[ChartControl],
    initial: ProjectionModel,
    group_of: Callable[[ChartControl], str],
    *,
    fit_shape: bool = True,
    iterations: int = 20,
    min_group_size: int = 1,
) -> ProjectionHoldoutReport:
    """Leave-one-group-out: for every group, fit on all other controls
    (starting from `initial`) and measure that group's errors."""
    groups: dict[str, list[int]] = {}
    for i, c in enumerate(controls):
        groups.setdefault(group_of(c), []).append(i)
    all_errors: list[float] = []
    per_group: list[GroupHoldout] = []
    for name in sorted(groups):
        held = groups[name]
        if len(held) < min_group_size:
            continue
        held_set = set(held)
        train = [c for i, c in enumerate(controls) if i not in held_set]
        fit = fit_projection_model(
            train, initial, fit_shape=fit_shape, iterations=iterations
        )
        errors = [control_error_m(fit.model, controls[i]) for i in held]
        all_errors.extend(errors)
        per_group.append(
            GroupHoldout(name, len(errors), ResidualStats.from_values(errors))
        )
    return ProjectionHoldoutReport(
        overall=ResidualStats.from_values(all_errors), per_group=tuple(per_group)
    )
