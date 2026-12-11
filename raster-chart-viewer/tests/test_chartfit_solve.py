"""Solver unit tests on synthetic point sets only -- no real chart/DCS
data (plan, Stage 2b: "a known affine recovered to 1e-6; per-sheet
pieces; a hold-out split that never draws from a single sheet")."""

from __future__ import annotations

import math

import pytest

from raster_chart_viewer import chartfit_solve
from raster_chart_viewer.chartfit_solve import (
    SQUARE_HOLDOUT_SANE_MEDIAN_M,
    AffineParams,
    ControlPoint,
    GateVerdict,
    PerSheetModel,
    PolyModel,
    ResidualReport,
    apply_affine,
    apply_polynomial,
    bearing_deg,
    compute_residuals,
    fit_affine,
    fit_local_grid_square,
    fit_navaid_against_square,
    fit_per_sheet,
    fit_polynomial_px_to_xz,
    fit_polynomial_xz_to_px,
    fit_square_with_holdout,
    gate_verdict,
    holdout_every_kth,
    invert_affine,
    model_px_to_xz,
    model_xz_to_px,
    poly_basis,
    poly_forward_residual_m,
    sheet_id_for_px,
    stratified_holdout_split,
)

_KNOWN = AffineParams(a=31.7, b=1.3, c=20000.0, d=-0.6, e=32.1, f=15000.0)


def _synthetic_points(
    affine: AffineParams,
    xz_samples: list[tuple[float, float]],
    kind: str = "graticule",
    uncertainty_m: float = 32.0,
    role: str = "fit",
) -> list[ControlPoint]:
    points = []
    for i, (x, z) in enumerate(xz_samples):
        px = apply_affine(affine, x, z)
        points.append(
            ControlPoint(
                id=f"p{i}",
                kind=kind,  # type: ignore[arg-type]
                px=px,
                xz=(x, z),
                xz_source="tmerc_from_printed_latlon",
                px_source="auto_centroid",
                role=role,  # type: ignore[arg-type]
                uncertainty_m=uncertainty_m,
            )
        )
    return points


def test_fit_affine_recovers_known_affine_to_1e6() -> None:
    xz_samples = [
        (0.0, 0.0),
        (1000.0, 0.0),
        (0.0, 1000.0),
        (1000.0, 1000.0),
        (500.0, 250.0),
        (-200.0, 800.0),
    ]
    points = _synthetic_points(_KNOWN, xz_samples)
    fitted = fit_affine(points)

    for got, want in (
        (fitted.a, _KNOWN.a),
        (fitted.b, _KNOWN.b),
        (fitted.c, _KNOWN.c),
        (fitted.d, _KNOWN.d),
        (fitted.e, _KNOWN.e),
        (fitted.f, _KNOWN.f),
    ):
        assert math.isclose(got, want, abs_tol=1e-6), (got, want)


def test_fit_affine_requires_at_least_three_points() -> None:
    points = _synthetic_points(_KNOWN, [(0.0, 0.0), (1000.0, 0.0)])
    with pytest.raises(ValueError, match="at least 3"):
        fit_affine(points)


def test_fit_affine_rejects_collinear_points() -> None:
    # Every xz on the same line -- the normal-equations system for the
    # (x, z, 1) basis is singular.
    points = _synthetic_points(
        _KNOWN, [(0.0, 0.0), (100.0, 100.0), (200.0, 200.0), (300.0, 300.0)]
    )
    with pytest.raises(ValueError, match="singular"):
        fit_affine(points)


def test_invert_affine_round_trips() -> None:
    inv = invert_affine(_KNOWN)
    col, row = apply_affine(_KNOWN, 1234.5, -678.9)
    x, z = apply_affine(inv, col, row)
    assert math.isclose(x, 1234.5, abs_tol=1e-6)
    assert math.isclose(z, -678.9, abs_tol=1e-6)


def test_invert_affine_rejects_singular() -> None:
    singular = AffineParams(a=1.0, b=2.0, c=0.0, d=2.0, e=4.0, f=0.0)
    with pytest.raises(ValueError, match="singular"):
        invert_affine(singular)


def test_sheet_id_for_px_blocks_of_8192() -> None:
    assert sheet_id_for_px((0.0, 0.0)) == "0_0"
    assert sheet_id_for_px((8191.9, 8191.9)) == "0_0"
    assert sheet_id_for_px((8192.0, 0.0)) == "0_1"
    assert sheet_id_for_px((0.0, 16384.0)) == "2_0"
    assert sheet_id_for_px((24000.0, 24000.0)) == "2_2"


def _sheet_affine(base: AffineParams, sheet_offset_px: float) -> AffineParams:
    """A per-sheet affine deliberately different from `base`, so a test
    can tell whether a per-sheet piece or the global fallback answered."""
    return AffineParams(
        a=base.a,
        b=base.b,
        c=base.c + sheet_offset_px,
        d=base.d,
        e=base.e,
        f=base.f + sheet_offset_px,
    )


def test_fit_per_sheet_recovers_each_sheets_own_affine() -> None:
    # Two sheets, each internally consistent with its own (different)
    # affine, each with 4 points -- right at MIN_POINTS_PER_SHEET_PIECE.
    sheet0_affine = _sheet_affine(_KNOWN, 0.0)
    sheet1_affine = _sheet_affine(_KNOWN, 500.0)

    # Sheet N points: xz chosen so the resulting px lands in one pixel
    # block. Sheet N+1 points: px lands in a different, far-away block.
    sheet0_xz = [(0.0, 0.0), (10.0, 20.0), (-15.0, 5.0), (3.0, -8.0)]
    points0 = _synthetic_points(sheet0_affine, sheet0_xz)
    sheet0_id = points0[0].sheet
    for p in points0:
        assert p.sheet == sheet0_id

    # Shift xz far enough that the resulting px (under sheet1's affine)
    # falls in a different 8192px block.
    sheet1_xz = [(x + 9000.0, z + 9000.0) for x, z in sheet0_xz]
    points1 = _synthetic_points(sheet1_affine, sheet1_xz)
    for p in points1:
        assert p.sheet != sheet0_id

    model = fit_per_sheet(points0 + points1)
    expected_sheets = {sheet0_id} | {p.sheet for p in points1}
    assert set(model.pieces) == expected_sheets

    for x, z in sheet0_xz:
        got = model.xz_to_px(x, z)
        want = apply_affine(sheet0_affine, x, z)
        assert math.isclose(got[0], want[0], abs_tol=1e-6)
        assert math.isclose(got[1], want[1], abs_tol=1e-6)

    for x, z in sheet1_xz:
        got = model.xz_to_px(x, z)
        want = apply_affine(sheet1_affine, x, z)
        assert math.isclose(got[0], want[0], abs_tol=1e-6)
        assert math.isclose(got[1], want[1], abs_tol=1e-6)


def test_fit_per_sheet_falls_back_when_too_few_points_in_a_sheet() -> None:
    sheet0_xz = [(0.0, 0.0), (10.0, 20.0), (-15.0, 5.0), (3.0, -8.0)]
    points0 = _synthetic_points(_KNOWN, sheet0_xz)
    sheet0_id = points0[0].sheet
    # Only 2 points in a second, far-away sheet -- below
    # MIN_POINTS_PER_SHEET_PIECE (4), so it must not get its own piece.
    sparse_xz = [(x + 9000.0, z + 9000.0) for x, z in sheet0_xz[:2]]
    sparse_points = _synthetic_points(_KNOWN, sparse_xz)

    model = fit_per_sheet(points0 + sparse_points)
    sparse_sheet = sparse_points[0].sheet
    assert sparse_sheet not in model.pieces
    assert sheet0_id in model.pieces


def test_model_xz_to_px_and_px_to_xz_dispatch_affine_vs_per_sheet() -> None:
    affine_model = _KNOWN
    assert model_xz_to_px(affine_model, 10.0, 20.0) == apply_affine(
        affine_model, 10.0, 20.0
    )

    per_sheet = PerSheetModel(fallback=_KNOWN, pieces={})
    px = model_xz_to_px(per_sheet, 10.0, 20.0)
    x, z = model_px_to_xz(per_sheet, px[0], px[1])
    assert math.isclose(x, 10.0, abs_tol=1e-6)
    assert math.isclose(z, 20.0, abs_tol=1e-6)


def test_stratified_holdout_never_draws_from_a_single_sheet() -> None:
    sheet0_xz = [(float(i), float(i) * 2) for i in range(10)]
    sheet1_xz = [(x + 9000.0, z + 9000.0) for x, z in sheet0_xz]
    sheet2_xz = [(x + 18000.0, z + 18000.0) for x, z in sheet0_xz]
    points = _synthetic_points(_KNOWN, sheet0_xz + sheet1_xz + sheet2_xz, role="fit")

    train, holdout = stratified_holdout_split(points, holdout_fraction=0.2, seed=1)

    holdout_sheets = {p.sheet for p in holdout}
    assert len(holdout_sheets) >= 3, "holdout must span every multi-point sheet"
    assert len(train) + len(holdout) == len(points)
    # Every sheet keeps most of its points for training.
    for sheet in holdout_sheets:
        train_count = sum(1 for p in train if p.sheet == sheet)
        assert train_count >= 7


def test_stratified_holdout_single_point_sheet_contributes_no_holdout() -> None:
    sheet0_xz = [(float(i), float(i) * 2) for i in range(5)]
    lone_xz = [(50000.0, 50000.0)]
    points = _synthetic_points(_KNOWN, sheet0_xz + lone_xz)

    _, holdout = stratified_holdout_split(points, holdout_fraction=0.2, seed=3)
    lone_sheet = points[-1].sheet
    assert lone_sheet not in {p.sheet for p in holdout}


def test_compute_residuals_zero_for_exact_fit() -> None:
    xz_samples = [(0.0, 0.0), (1000.0, 0.0), (0.0, 1000.0), (500.0, 500.0)]
    points = _synthetic_points(_KNOWN, xz_samples)
    model = fit_affine(points)
    report = compute_residuals(model, points, metres_per_px=32.0)
    assert report.overall.max_m < 1e-6
    assert report.overall.median_m < 1e-6


def test_compute_residuals_converts_px_offset_to_metres() -> None:
    identity = AffineParams(a=1.0, b=0.0, c=0.0, d=0.0, e=1.0, f=0.0)
    point = ControlPoint(
        id="p0",
        kind="navaid",
        px=(103.0, 100.0),  # 3 px east of the model's prediction
        xz=(100.0, 100.0),
        xz_source="beacons.lua",
        px_source="by_eye",
        role="acceptance",
        uncertainty_m=32.0,
    )
    report = compute_residuals(identity, [point], metres_per_px=32.0)
    assert math.isclose(report.overall.max_m, 96.0, rel_tol=1e-9)
    assert report.by_kind["navaid"].n == 1
    assert report.by_sheet["0_0"].n == 1


def test_residual_report_per_sheet_median_p90_max() -> None:
    identity = AffineParams(a=1.0, b=0.0, c=0.0, d=0.0, e=1.0, f=0.0)
    offsets_px = [1.0, 2.0, 3.0, 4.0, 10.0]
    points = [
        ControlPoint(
            id=f"p{i}",
            kind="navaid",
            px=(100.0 + offset, 100.0),
            xz=(100.0, 100.0),
            xz_source="beacons.lua",
            px_source="by_eye",
            role="acceptance",
            uncertainty_m=32.0,
        )
        for i, offset in enumerate(offsets_px)
    ]
    report = compute_residuals(identity, points, metres_per_px=10.0)
    stats = report.by_sheet["0_0"]
    assert stats.n == 5
    assert math.isclose(stats.median_m, 30.0)
    assert math.isclose(stats.max_m, 100.0)
    # p90 of [10,20,30,40,100] at index round(0.9*4)=4 -> 100.
    assert math.isclose(stats.p90_m, 100.0)


def _report_with_median_max(
    median_m: float, max_m: float, n: int, n_sheets: int
) -> ResidualReport:
    from raster_chart_viewer.chartfit_solve import PointResidual, ResidualStats

    per_point = [
        PointResidual(
            point_id=f"p{i}",
            kind="navaid",
            sheet=f"0_{i % n_sheets}",
            predicted_px=(0.0, 0.0),
            actual_px=(0.0, 0.0),
            residual_m=median_m,
        )
        for i in range(n)
    ]
    overall = ResidualStats(n=n, median_m=median_m, p90_m=max_m, max_m=max_m)
    return ResidualReport(per_point=per_point, overall=overall, by_sheet={}, by_kind={})


def test_gate_verdict_passes_within_u21_bounds() -> None:
    report = _report_with_median_max(median_m=663.0, max_m=1735.0, n=12, n_sheets=4)
    verdict = gate_verdict(report)
    assert verdict.passed
    assert isinstance(verdict, GateVerdict)


def test_gate_verdict_fails_on_median_over_threshold() -> None:
    report = _report_with_median_max(median_m=1100.0, max_m=1100.0, n=12, n_sheets=4)
    verdict = gate_verdict(report)
    assert not verdict.passed
    assert "median" in verdict.reason


def test_gate_verdict_fails_on_max_over_threshold() -> None:
    report = _report_with_median_max(median_m=500.0, max_m=2500.0, n=12, n_sheets=4)
    verdict = gate_verdict(report)
    assert not verdict.passed
    assert "max" in verdict.reason


def test_gate_verdict_fails_on_too_few_points() -> None:
    report = _report_with_median_max(median_m=50.0, max_m=50.0, n=5, n_sheets=4)
    verdict = gate_verdict(report)
    assert not verdict.passed
    assert "points" in verdict.reason


def test_gate_verdict_fails_on_too_few_sheets() -> None:
    report = _report_with_median_max(median_m=50.0, max_m=50.0, n=12, n_sheets=2)
    verdict = gate_verdict(report)
    assert not verdict.passed
    assert "sheets" in verdict.reason


def test_control_point_rejects_non_positive_uncertainty() -> None:
    with pytest.raises(ValueError, match="uncertainty_m"):
        ControlPoint(
            id="bad",
            kind="navaid",
            px=(0.0, 0.0),
            xz=(0.0, 0.0),
            xz_source="beacons.lua",
            px_source="by_eye",
            role="acceptance",
            uncertainty_m=0.0,
        )


# --------------------------------------------------------------------------
# bearing_deg / fit_local_grid_square (Stage 2 U8: the grid-square-local
# fit, gate run 2).
# --------------------------------------------------------------------------

_LOCAL_AFFINE = AffineParams(
    a=0.0, b=1.0 / 32.0, c=1000.0, d=-1.0 / 32.0, e=0.0, f=2000.0
)


def _grid_square_corners(
    affine: AffineParams, x0: float, z0: float, size: float = 10_000.0
) -> list[ControlPoint]:
    """The 4 corners of one printed 10km UTM square, in (x0, z0) to
    (x0 - size, z0 + size) -- an arbitrary but fixed orientation, since
    `fit_local_grid_square` does not care which corner is which."""
    xz_samples = [
        (x0, z0),
        (x0, z0 + size),
        (x0 - size, z0),
        (x0 - size, z0 + size),
    ]
    return _synthetic_points(affine, xz_samples, kind="utm", role="fit")


def test_bearing_deg_cardinal_directions() -> None:
    assert math.isclose(bearing_deg(1.0, 0.0), 0.0, abs_tol=1e-9)
    assert math.isclose(bearing_deg(0.0, 1.0), 90.0, abs_tol=1e-9)
    assert math.isclose(bearing_deg(-1.0, 0.0), 180.0, abs_tol=1e-9)
    assert math.isclose(bearing_deg(0.0, -1.0), 270.0, abs_tol=1e-9)


def test_bearing_deg_zero_vector_is_zero_not_a_raise() -> None:
    assert bearing_deg(0.0, 0.0) == 0.0


def test_fit_local_grid_square_zero_residual_when_feature_matches_actual() -> None:
    corners = _grid_square_corners(_LOCAL_AFFINE, x0=5000.0, z0=7000.0)
    feature_px = apply_affine(_LOCAL_AFFINE, 0.0, 12000.0)  # the square's centre
    result = fit_local_grid_square(
        corners, feature_px, actual_xz=(0.0, 12000.0), metres_per_px=32.0
    )
    assert math.isclose(result.predicted_xz[0], 0.0, abs_tol=1e-6)
    assert math.isclose(result.predicted_xz[1], 12000.0, abs_tol=1e-6)
    assert math.isclose(result.residual_m, 0.0, abs_tol=1e-6)
    # The 4 corners exactly satisfy one affine (no measurement noise), so
    # the local fit's own residual at them is exactly zero too.
    assert math.isclose(result.corner_residuals.overall.median_m, 0.0, abs_tol=1e-6)
    assert result.corner_residuals.overall.n == 4


def test_fit_local_grid_square_residual_vector_and_bearing_north() -> None:
    corners = _grid_square_corners(_LOCAL_AFFINE, x0=5000.0, z0=7000.0)
    feature_px = apply_affine(_LOCAL_AFFINE, 0.0, 12000.0)
    # The feature's printed position maps to x=0; the DCS-side ground
    # truth sits 100m south of that, so the predicted point is 100m
    # north of actual -- bearing 0 (north).
    result = fit_local_grid_square(
        corners, feature_px, actual_xz=(-100.0, 12000.0), metres_per_px=32.0
    )
    assert math.isclose(result.residual_dx_m, 100.0, abs_tol=1e-6)
    assert math.isclose(result.residual_dz_m, 0.0, abs_tol=1e-4)
    assert math.isclose(result.residual_m, 100.0, abs_tol=1e-6)
    # Near-exact north: floating-point noise in residual_dz_m (on the
    # order of 1e-11) can push the bearing to just under 360 instead of
    # just over 0 -- compare the wrapped angular distance, not the raw
    # value.
    angular_distance = min(
        result.residual_bearing_deg, 360.0 - result.residual_bearing_deg
    )
    assert math.isclose(angular_distance, 0.0, abs_tol=1e-6)


def test_fit_local_grid_square_residual_bearing_east() -> None:
    corners = _grid_square_corners(_LOCAL_AFFINE, x0=5000.0, z0=7000.0)
    feature_px = apply_affine(_LOCAL_AFFINE, 0.0, 12000.0)
    result = fit_local_grid_square(
        corners, feature_px, actual_xz=(0.0, 11900.0), metres_per_px=32.0
    )
    assert math.isclose(result.residual_dz_m, 100.0, abs_tol=1e-6)
    assert math.isclose(result.residual_bearing_deg, 90.0, abs_tol=1e-6)


def test_fit_local_grid_square_corner_residual_reflects_a_perturbed_corner() -> None:
    corners = _grid_square_corners(_LOCAL_AFFINE, x0=5000.0, z0=7000.0)
    # Nudge one corner's own measured px off the affine it would
    # otherwise exactly satisfy -- standing in for a real sub-pixel
    # centroid that did not land exactly on the true crossing.
    bad = corners[0]
    perturbed = [
        ControlPoint(
            id=bad.id,
            kind=bad.kind,
            px=(bad.px[0] + 3.0, bad.px[1] - 2.0),
            xz=bad.xz,
            xz_source=bad.xz_source,
            px_source=bad.px_source,
            role=bad.role,
            uncertainty_m=bad.uncertainty_m,
        ),
        *corners[1:],
    ]
    feature_px = apply_affine(_LOCAL_AFFINE, 0.0, 12000.0)
    result = fit_local_grid_square(
        perturbed, feature_px, actual_xz=(0.0, 12000.0), metres_per_px=32.0
    )
    assert result.corner_residuals.overall.median_m > 0.0
    assert result.corner_residuals.overall.n == 4


def test_fit_local_grid_square_requires_at_least_three_corners() -> None:
    corners = _grid_square_corners(_LOCAL_AFFINE, x0=5000.0, z0=7000.0)[:2]
    with pytest.raises(ValueError, match="at least 3"):
        fit_local_grid_square(
            corners, (0.0, 0.0), actual_xz=(0.0, 0.0), metres_per_px=32.0
        )


# --------------------------------------------------------------------------
# `poly_basis`/`PolyModel`/`fit_polynomial_*`/`fit_square_with_holdout` (Stage
# 2c, U8 gate run 3: the printed grid is 100km squares with 10km ticks along
# their edges, not a 10km-square network -- stage2-gate-report-run2.md).
# --------------------------------------------------------------------------


def _synthetic_poly_points(
    model: PolyModel,
    xz_samples: list[tuple[float, float]],
    kind: str = "utm",
    uncertainty_m: float = 10.0,
    role: str = "fit",
) -> list[ControlPoint]:
    points = []
    for i, (x, z) in enumerate(xz_samples):
        px = apply_polynomial(model, x, z)
        points.append(
            ControlPoint(
                id=f"q{i}",
                kind=kind,  # type: ignore[arg-type]
                px=px,
                xz=(x, z),
                xz_source="utm_forced_zone",
                px_source="auto_centroid",
                role=role,  # type: ignore[arg-type]
                uncertainty_m=uncertainty_m,
            )
        )
    return points


def _square_corners_and_ticks(
    model: PolyModel,
    x0: float,
    z0: float,
    size: float = 100_000.0,
    step: float = 10_000.0,
) -> tuple[list[ControlPoint], list[ControlPoint]]:
    """The 4 corners of one printed `size`-wide square plus the interior
    `step`-spaced ticks along all 4 of its edges, both satisfying
    `model` exactly -- the gate run 3 layout (a 100km square, 10km
    ticks), parametrised so the quadratic-escalation test below can
    reuse it unchanged."""
    corners_xz = [(x0, z0), (x0 + size, z0), (x0, z0 + size), (x0 + size, z0 + size)]
    corners = _synthetic_poly_points(model, corners_xz)
    tick_xz: list[tuple[float, float]] = []
    n_ticks = int(size / step) - 1
    for fixed, axis in ((z0, "z"), (z0 + size, "z"), (x0, "x"), (x0 + size, "x")):
        for k in range(1, n_ticks + 1):
            v = x0 + k * step if axis == "z" else z0 + k * step
            tick_xz.append((v, fixed) if axis == "z" else (fixed, v))
    ticks = _synthetic_poly_points(model, tick_xz)
    return corners, ticks


_AFFINE_SQUARE_MODEL = PolyModel(
    degree=1, coeffs_a=(1000.0, 0.03, 0.001), coeffs_b=(2000.0, -0.001, 0.03)
)


def test_poly_basis_degree1_is_the_affine_basis() -> None:
    assert poly_basis(2.0, 3.0, 1) == [1.0, 2.0, 3.0]


def test_poly_basis_degree2_is_the_full_quadratic_basis() -> None:
    assert poly_basis(2.0, 3.0, 2) == [1.0, 2.0, 3.0, 4.0, 6.0, 9.0]


def test_poly_basis_rejects_unsupported_degree() -> None:
    with pytest.raises(ValueError, match="unsupported polynomial degree"):
        poly_basis(1.0, 1.0, 3)


def test_fit_polynomial_xz_to_px_recovers_known_affine() -> None:
    xz_samples = [(0.0, 0.0), (10_000.0, 0.0), (0.0, 10_000.0), (5_000.0, 8_000.0)]
    points = _synthetic_poly_points(_AFFINE_SQUARE_MODEL, xz_samples)
    fitted = fit_polynomial_xz_to_px(points, degree=1)
    for x, z in xz_samples:
        want = apply_polynomial(_AFFINE_SQUARE_MODEL, x, z)
        got = apply_polynomial(fitted, x, z)
        assert math.isclose(got[0], want[0], abs_tol=1e-6)
        assert math.isclose(got[1], want[1], abs_tol=1e-6)


def test_fit_polynomial_px_to_xz_is_the_inverse_direction_not_an_analytic_invert() -> (
    None
):
    xz_samples = [(0.0, 0.0), (10_000.0, 0.0), (0.0, 10_000.0), (5_000.0, 8_000.0)]
    points = _synthetic_poly_points(_AFFINE_SQUARE_MODEL, xz_samples)
    inverse = fit_polynomial_px_to_xz(points, degree=1)
    for x, z in xz_samples:
        px = apply_polynomial(_AFFINE_SQUARE_MODEL, x, z)
        got_xz = apply_polynomial(inverse, px[0], px[1])
        assert math.isclose(got_xz[0], x, abs_tol=1e-6)
        assert math.isclose(got_xz[1], z, abs_tol=1e-6)


def test_fit_polynomial_degree2_recovers_a_real_quadratic_term() -> None:
    quad = PolyModel(
        degree=2,
        coeffs_a=(1000.0, 0.03, 0.001, 2e-8, 0.0, 0.0),
        coeffs_b=(2000.0, -0.001, 0.03, 0.0, 0.0, 0.0),
    )
    xz_samples = [
        (0.0, 0.0),
        (100_000.0, 0.0),
        (0.0, 100_000.0),
        (100_000.0, 100_000.0),
        (50_000.0, 20_000.0),
        (30_000.0, 70_000.0),
    ]
    points = _synthetic_poly_points(quad, xz_samples)
    fitted_affine = fit_polynomial_xz_to_px(points, degree=1)
    fitted_quad = fit_polynomial_xz_to_px(points, degree=2)
    # An affine cannot represent the quadratic term (`coeffs_a[3] != 0`),
    # so it leaves real residual at the same points it was fit from --
    # the quadratic fit, with the right degree available, does not.
    affine_residual = poly_forward_residual_m(fitted_affine, points[4], 1.0)
    quad_residual = poly_forward_residual_m(fitted_quad, points[4], 1.0)
    assert affine_residual > 10.0
    assert quad_residual < 1e-3


def test_poly_forward_residual_m_zero_for_exact_fit() -> None:
    points = _synthetic_poly_points(_AFFINE_SQUARE_MODEL, [(1234.0, 5678.0)])
    assert poly_forward_residual_m(_AFFINE_SQUARE_MODEL, points[0], 32.0) == 0.0


def test_holdout_every_kth_splits_by_fixed_index_not_randomly() -> None:
    ticks = _synthetic_poly_points(
        _AFFINE_SQUARE_MODEL, [(float(i), float(i)) for i in range(9)]
    )
    train, holdout = holdout_every_kth(ticks, k=3)
    assert [t.id for t in holdout] == ["q0", "q3", "q6"]
    assert [t.id for t in train] == ["q1", "q2", "q4", "q5", "q7", "q8"]


def test_holdout_every_kth_rejects_k_below_2() -> None:
    ticks = _synthetic_poly_points(_AFFINE_SQUARE_MODEL, [(0.0, 0.0), (1.0, 1.0)])
    with pytest.raises(ValueError, match="k must be >= 2"):
        holdout_every_kth(ticks, k=1)


def test_fit_square_with_holdout_affine_sane_for_a_true_affine_square() -> None:
    corners, ticks = _square_corners_and_ticks(
        _AFFINE_SQUARE_MODEL, x0=300_000.0, z0=4_000_000.0
    )
    result = fit_square_with_holdout(
        corners, ticks, metres_per_px=32.0, holdout_every=3
    )
    assert result.chosen.degree == 1
    assert result.chosen.sane
    assert result.chosen.holdout_median_m < 1e-3
    assert len(result.attempts) == 1


def test_fit_square_with_holdout_escalates_to_degree2_when_affine_is_not_sane() -> None:
    quad = PolyModel(
        degree=2,
        coeffs_a=(1000.0, 0.03, 0.001, 2e-8, 0.0, 0.0),
        coeffs_b=(2000.0, -0.001, 0.03, 0.0, 0.0, 0.0),
    )
    corners, ticks = _square_corners_and_ticks(quad, x0=300_000.0, z0=4_000_000.0)
    result = fit_square_with_holdout(
        corners, ticks, metres_per_px=32.0, holdout_every=3
    )
    assert len(result.attempts) == 2
    assert result.attempts[0].degree == 1
    assert not result.attempts[0].sane
    assert result.attempts[0].holdout_median_m > SQUARE_HOLDOUT_SANE_MEDIAN_M
    assert result.chosen.degree == 2
    assert result.chosen.sane
    assert result.chosen.holdout_median_m < 1.0


def test_fit_square_with_holdout_rejects_empty_ticks() -> None:
    corners, _ = _square_corners_and_ticks(
        _AFFINE_SQUARE_MODEL, x0=300_000.0, z0=4_000_000.0
    )
    with pytest.raises(ValueError, match="no ticks given"):
        fit_square_with_holdout(corners, [], metres_per_px=32.0)


def test_fit_navaid_against_square_residual_matches_known_offset() -> None:
    corners, ticks = _square_corners_and_ticks(
        _AFFINE_SQUARE_MODEL, x0=300_000.0, z0=4_000_000.0
    )
    result = fit_square_with_holdout(
        corners, ticks, metres_per_px=32.0, holdout_every=3
    )
    navaid_xz = (340_000.0, 4_050_000.0)
    navaid_px = apply_polynomial(_AFFINE_SQUARE_MODEL, navaid_xz[0], navaid_xz[1])
    # The navaid's true DCS position sits 100m south of where the chart's
    # own fit puts its printed symbol.
    actual_xz = (navaid_xz[0] - 100.0, navaid_xz[1])
    fit = fit_navaid_against_square(result, navaid_px, actual_xz)
    assert math.isclose(fit.residual_dx_m, 100.0, abs_tol=1e-4)
    assert math.isclose(fit.residual_m, 100.0, abs_tol=1e-4)


def _navaid_miss(
    sheet: str, dx_px: float, dy_px: float
) -> chartfit_solve.PointResidual:
    return chartfit_solve.PointResidual(
        point_id=f"N{dx_px}{dy_px}",
        kind="navaid",
        sheet=sheet,
        predicted_px=(1000.0, 1000.0),
        actual_px=(1000.0 + dx_px, 1000.0 + dy_px),
        residual_m=math.hypot(dx_px, dy_px) * 32.0,
    )


def test_sheet_shifts_flags_a_sheet_whose_navaids_all_miss_one_way() -> None:
    # U21: three navaids each ~700 m east -> shifted; three scattered -> not.
    points = [
        _navaid_miss("A", 22.0, 1.0),
        _navaid_miss("A", 21.0, -2.0),
        _navaid_miss("A", 23.0, 3.0),
        _navaid_miss("B", 22.0, 0.0),
        _navaid_miss("B", -22.0, 1.0),
        _navaid_miss("B", 0.0, 22.0),
    ]
    shifts = chartfit_solve.sheet_shifts(points, 32.0)
    assert shifts["A"].shifted
    assert shifts["A"].shift_m == pytest.approx(704.0, abs=5.0)
    assert not shifts["B"].shifted


def test_sheet_shifts_needs_three_points_on_a_sheet() -> None:
    points = [_navaid_miss("A", 22.0, 0.0), _navaid_miss("A", 22.0, 0.0)]
    assert not chartfit_solve.sheet_shifts(points, 32.0)["A"].shifted
