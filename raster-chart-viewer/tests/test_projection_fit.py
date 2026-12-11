"""`fit_projection_model` on synthetic samples (plan "Stage 2, revised
(U10/U11)", Stage 2.1: the projection fitter shipped without tests). A
known model generates line samples with noise and a few gross outliers;
the fit has to recover the projection's own parameter (TM central meridian
or LCC standard parallel), reject the outliers, and agree with pyproj where
it is installed. No chart data: DCS World video game add-on, synthetic
numbers only."""

from __future__ import annotations

import math
import random

import pytest

from raster_chart_viewer.chartfit_solve import (
    LCC_LON0_DEG,
    ChartControl,
    ProjectionKind,
    ProjectionModel,
    control_error_m,
    fit_projection_model,
    holdout_by_group,
    initial_projection_model,
)

#: Roughly the Syria 32m chart: lat 30-40, lon 29-42 over 32768 px.
LAT_RANGE = (30, 40)
LON_RANGE = (29, 42)


def _layout(lat: float, lon: float) -> tuple[float, float]:
    """A plausible north-up px layout, only to seed a true model."""
    return (
        (lon - LON_RANGE[0]) / (LON_RANGE[1] - LON_RANGE[0]) * 32000 + 300,
        (LAT_RANGE[1] - lat) / (LAT_RANGE[1] - LAT_RANGE[0]) * 32000 + 300,
    )


def _true_model(kind: ProjectionKind, shape: float) -> ProjectionModel:
    points = [
        (_layout(lat, lon), float(lat), float(lon))
        for lat in (31, 35, 39)
        for lon in (30, 36, 41)
    ]
    return initial_projection_model(kind, shape, points)


def _line_samples(
    model: ProjectionModel, rng: random.Random, noise_px: float
) -> list[ChartControl]:
    """Samples along every whole-degree meridian and parallel, each moved
    by gaussian px noise. Group = the printed line."""
    out: list[ChartControl] = []
    for lon in range(LON_RANGE[0], LON_RANGE[1] + 1):
        for i in range(21):
            lat = LAT_RANGE[0] + i * 0.5
            c, r = model.latlon_to_px(lat, lon)
            px = (c + rng.gauss(0, noise_px), r + rng.gauss(0, noise_px))
            out.append(ChartControl(px, "meridian", float(lon), group=f"m{lon}"))
    for lat in range(LAT_RANGE[0], LAT_RANGE[1] + 1):
        for i in range(27):
            lon_f = LON_RANGE[0] + i * 0.5
            c, r = model.latlon_to_px(lat, lon_f)
            px = (c + rng.gauss(0, noise_px), r + rng.gauss(0, noise_px))
            out.append(ChartControl(px, "parallel", float(lat), group=f"p{lat}"))
    return out


def _with_outliers(
    controls: list[ChartControl], rng: random.Random, fraction: float
) -> tuple[list[ChartControl], set[int]]:
    """Moves `fraction` of the samples 60-120 px across their line (a
    misread label, a tick taken for the line)."""
    out = list(controls)
    bad = set(rng.sample(range(len(out)), int(len(out) * fraction)))
    for i in bad:
        c = out[i]
        shift = rng.choice((-1, 1)) * rng.uniform(60, 120)
        dx, dy = (shift, 0.0) if c.kind == "meridian" else (0.0, shift)
        out[i] = ChartControl(
            (c.px[0] + dx, c.px[1] + dy), c.kind, c.value, group=c.group
        )
    return out, bad


def _seed(true: ProjectionModel, shape: float) -> ProjectionModel:
    """A deliberately wrong starting `shape`, affine through 3 crossings."""
    points = [
        (true.latlon_to_px(lat, lon), float(lat), float(lon))
        for lat, lon in ((38, 31), (37, 40), (31, 36))
    ]
    return initial_projection_model(true.kind, shape, points)


@pytest.mark.parametrize(
    ("kind", "true_shape", "seed_shape", "tolerance"),
    [("tmerc", 39.1, 37.0, 0.05), ("lcc", 35.5, 33.0, 0.2)],
)
def test_fit_recovers_the_projection_parameter_through_noise_and_outliers(
    kind: ProjectionKind, true_shape: float, seed_shape: float, tolerance: float
) -> None:
    rng = random.Random(7)
    true = _true_model(kind, true_shape)
    clean = _line_samples(true, rng, noise_px=1.5)
    controls, bad = _with_outliers(clean, rng, 0.05)

    fit = fit_projection_model(controls, _seed(true, seed_shape))

    assert abs(fit.model.shape - true_shape) < tolerance
    rejected = {i for i, _ in fit.rejected}
    # Every injected outlier is rejected, and next to nothing else is.
    assert bad <= rejected
    assert len(rejected - bad) <= len(controls) // 100
    # Back in px, the fitted model sits on the true one across the chart.
    for lat in (31.0, 35.0, 39.0):
        for lon in (30.0, 35.5, 41.0):
            c0, r0 = true.latlon_to_px(lat, lon)
            c1, r1 = fit.model.latlon_to_px(lat, lon)
            assert math.hypot(c1 - c0, r1 - r0) < 2.0


def test_fit_without_outliers_rejects_none_of_the_clean_samples() -> None:
    rng = random.Random(3)
    true = _true_model("tmerc", 38.6)
    controls = _line_samples(true, rng, noise_px=1.0)

    fit = fit_projection_model(controls, _seed(true, 40.0))

    assert len(fit.rejected) <= len(controls) // 100
    assert fit.robust_sigma_m < 100.0


def test_fit_refuses_fewer_controls_than_parameters() -> None:
    true = _true_model("tmerc", 39.0)
    controls = _line_samples(true, random.Random(1), 0.0)[:5]
    with pytest.raises(ValueError, match="at least 7"):
        fit_projection_model(controls, _seed(true, 39.0))


def test_control_error_is_zero_on_the_true_model_and_metres_across_the_line() -> None:
    true = _true_model("tmerc", 39.0)
    c, r = true.latlon_to_px(35.0, 36.0)
    on_line = ChartControl((c, r), "meridian", 36.0)
    assert control_error_m(true, on_line) == pytest.approx(0.0, abs=0.01)
    # 1/60 degree of longitude off the line at 35N: about 1519 m.
    c2, r2 = true.latlon_to_px(35.0, 36.0 + 1.0 / 60.0)
    off_line = ChartControl((c2, r2), "meridian", 36.0)
    expected = 1852.0 * math.cos(math.radians(35.0))
    assert control_error_m(true, off_line) == pytest.approx(expected, rel=0.01)


def test_holdout_by_group_reports_every_group_and_stays_small_on_clean_data() -> None:
    rng = random.Random(11)
    true = _true_model("tmerc", 39.1)
    controls = _line_samples(true, rng, noise_px=1.0)

    report = holdout_by_group(
        controls, _seed(true, 39.1), lambda c: c.group, iterations=10
    )

    groups = {g.group for g in report.per_group}
    assert groups == {c.group for c in controls}
    assert report.overall.n == len(controls)
    # 1 px is about 30 m at this scale; a held-out line is predicted to
    # within a few px of noise.
    assert report.overall.median_m < 150.0


def test_non_finite_control_is_refused_at_construction() -> None:
    for bad in (math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError, match="non-finite"):
            ChartControl((bad, 1.0), "meridian", 36.0)
        with pytest.raises(ValueError, match="non-finite"):
            ChartControl((1.0, 1.0), "parallel", bad)


def test_tm_and_lcc_forward_agree_with_pyproj() -> None:
    pyproj = pytest.importorskip("pyproj")
    from raster_chart_viewer.chartfit_solve import lcc_forward, tm_forward

    tm = pyproj.Proj(proj="tmerc", lat_0=0, lon_0=39.1, k=1.0, ellps="WGS84")
    lcc = pyproj.Proj(
        proj="lcc", lat_1=35.5, lat_0=35.5, lon_0=LCC_LON0_DEG, ellps="WGS84"
    )
    for lat, lon in ((30.5, 29.5), (35.0, 36.0), (39.5, 41.5)):
        x, y = tm(lon, lat)
        x1, y1 = tm_forward(39.1, 1.0, lat, lon)
        # Snyder's series drifts ~0.15 m at 9.6 deg off the central meridian
        # (measured against pyproj); 0.5 m is still ~0.02 chart px.
        assert math.hypot(x1 - x, y1 - y) < 0.5
        # LCC: compare differences, the projections' false origins may differ.
        xa, ya = lcc(lon, lat)
        xb, yb = lcc(36.0, 35.5)
        xa1, ya1 = lcc_forward(35.5, LCC_LON0_DEG, lat, lon)
        xb1, yb1 = lcc_forward(35.5, LCC_LON0_DEG, 35.5, 36.0)
        assert math.hypot((xa1 - xb1) - (xa - xb), (ya1 - yb1) - (ya - yb)) < 0.05
