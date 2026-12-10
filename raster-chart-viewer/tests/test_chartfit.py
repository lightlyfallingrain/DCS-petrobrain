from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from raster_chart_viewer.chartfit import (
    AffinePiece,
    ChartFit,
    load_fit,
    load_fits_dir,
)

# A simple similarity transform: px = 2*x + 1000, py = -2*z + 2000 (no
# rotation, so the affine's own inverse is easy to check by hand). Valid
# over a 10 km x 10 km box, DCS-metres.
_PIECE = AffinePiece(
    x_min=0.0,
    x_max=10_000.0,
    z_min=0.0,
    z_max=10_000.0,
    a=2.0,
    b=0.0,
    c=1000.0,
    d=0.0,
    e=-2.0,
    f=2000.0,
)


def _fit(**overrides: object) -> ChartFit:
    kwargs: dict[str, object] = {
        "terrain": "Syria",
        "tier": "32m",
        "fit_id": "test-fit",
        "pieces": (_PIECE,),
        "source": "synthetic, for tests",
        "confidence": "provisional",
        "dcs_version": "2.9.32",
        "accept_median_m": 42.0,
        "accept_max_m": 95.0,
    }
    kwargs.update(overrides)
    return ChartFit(**kwargs)  # type: ignore[arg-type]


def _fit_json(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "terrain": "Syria",
        "tier": "32m",
        "fit_id": "test-fit",
        "source": "synthetic, for tests",
        "confidence": "provisional",
        "dcs_version": "2.9.32",
        "accept_median_m": 42.0,
        "accept_max_m": 95.0,
        "pieces": [
            {
                "x_min": 0.0,
                "x_max": 10_000.0,
                "z_min": 0.0,
                "z_max": 10_000.0,
                "a": 2.0,
                "b": 0.0,
                "c": 1000.0,
                "d": 0.0,
                "e": -2.0,
                "f": 2000.0,
            }
        ],
    }
    body.update(overrides)
    return body


# --- AffinePiece / ChartFit geometry ------------------------------------


def test_xz_to_px_applies_the_affine() -> None:
    fit = _fit()
    assert fit.xz_to_px(100.0, 200.0) == pytest.approx((1200.0, 1600.0))


def test_xz_to_px_outside_region_is_none() -> None:
    fit = _fit()
    assert fit.xz_to_px(-1.0, 0.0) is None
    assert fit.xz_to_px(0.0, 20_000.0) is None


def test_xz_to_px_rejects_non_finite() -> None:
    fit = _fit()
    assert fit.xz_to_px(math.nan, 0.0) is None
    assert fit.xz_to_px(0.0, math.inf) is None


def test_px_to_xz_round_trips() -> None:
    fit = _fit()
    x, z = 3456.0, 7890.0
    px = fit.xz_to_px(x, z)
    assert px is not None
    back = fit.px_to_xz(*px)
    assert back == pytest.approx((x, z))


def test_px_to_xz_outside_region_is_none() -> None:
    fit = _fit()
    # Forward-mapping the whole valid box gives px in [1000, 21000] x
    # [-18000, 2000]; well outside that is off-chart both ways.
    assert fit.px_to_xz(-1_000_000.0, -1_000_000.0) is None


def test_px_to_xz_rejects_non_finite() -> None:
    fit = _fit()
    assert fit.px_to_xz(math.nan, 0.0) is None


def test_metres_to_px_uses_local_scale() -> None:
    fit = _fit()
    # |det| = |2*-2 - 0*0| = 4, scale = sqrt(4) = 2 px/m.
    assert fit.metres_to_px(100.0, 100.0, 50.0) == pytest.approx(100.0)


def test_metres_to_px_off_chart_anchor_is_none() -> None:
    fit = _fit()
    assert fit.metres_to_px(-1.0, 0.0, 50.0) is None


def test_metres_to_px_rejects_non_finite_metres() -> None:
    fit = _fit()
    assert fit.metres_to_px(100.0, 100.0, math.inf) is None


def test_multiple_pieces_each_own_region() -> None:
    second = AffinePiece(
        x_min=10_000.0,
        x_max=20_000.0,
        z_min=0.0,
        z_max=10_000.0,
        a=1.0,
        b=0.0,
        c=0.0,
        d=0.0,
        e=1.0,
        f=0.0,
    )
    fit = _fit(pieces=(_PIECE, second))
    assert fit.xz_to_px(100.0, 100.0) == pytest.approx((1200.0, 1800.0))  # first piece
    assert fit.xz_to_px(15_000.0, 100.0) == pytest.approx(
        (15_000.0, 100.0)
    )  # second piece


# --- load_fit ------------------------------------------------------------


def test_load_fit_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "syria-32m.json"
    path.write_text(json.dumps(_fit_json()))
    fit = load_fit(path)
    assert fit.terrain == "Syria"
    assert fit.tier == "32m"
    assert fit.confidence == "provisional"
    assert fit.xz_to_px(100.0, 200.0) == pytest.approx((1200.0, 1600.0))


def test_load_fit_malformed_json_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{not json")
    with pytest.raises(ValueError):
        load_fit(path)


def test_load_fit_rejects_non_finite_number(tmp_path: Path) -> None:
    path = tmp_path / "nonfinite.json"
    body = _fit_json()
    body["pieces"][0]["a"] = float("nan")  # type: ignore[index]
    path.write_text(json.dumps(body, allow_nan=True))
    with pytest.raises(ValueError):
        load_fit(path)


def test_load_fit_rejects_empty_pieces(tmp_path: Path) -> None:
    path = tmp_path / "nopieces.json"
    body = _fit_json(pieces=[])
    path.write_text(json.dumps(body))
    with pytest.raises(ValueError):
        load_fit(path)


def test_load_fit_rejects_singular_piece(tmp_path: Path) -> None:
    path = tmp_path / "singular.json"
    body = _fit_json()
    body["pieces"][0]["e"] = 0.0  # type: ignore[index]  # det = 2*0 - 0*0 = 0
    path.write_text(json.dumps(body))
    with pytest.raises(ValueError):
        load_fit(path)


def test_load_fit_rejects_failed_acceptance_confidence(tmp_path: Path) -> None:
    path = tmp_path / "failed.json"
    body = _fit_json(confidence="rejected")
    path.write_text(json.dumps(body))
    with pytest.raises(ValueError):
        load_fit(path)


def test_load_fit_rejects_missing_field(tmp_path: Path) -> None:
    path = tmp_path / "missing.json"
    body = _fit_json()
    del body["dcs_version"]
    path.write_text(json.dumps(body))
    with pytest.raises(ValueError):
        load_fit(path)


def test_load_fit_missing_file_raises_oserror(tmp_path: Path) -> None:
    with pytest.raises(OSError):
        load_fit(tmp_path / "does-not-exist.json")


# --- load_fits_dir --------------------------------------------------------


def test_load_fits_dir_keys_by_terrain_and_tier(tmp_path: Path) -> None:
    (tmp_path / "syria-32m.json").write_text(json.dumps(_fit_json()))
    fits = load_fits_dir(tmp_path)
    assert set(fits) == {("Syria", "32m")}


def test_load_fits_dir_skips_invalid_file_without_raising(tmp_path: Path) -> None:
    (tmp_path / "good.json").write_text(json.dumps(_fit_json()))
    (tmp_path / "bad.json").write_text("{not json")
    fits = load_fits_dir(tmp_path)
    assert set(fits) == {("Syria", "32m")}


def test_load_fits_dir_missing_dir_returns_empty(tmp_path: Path) -> None:
    assert load_fits_dir(tmp_path / "nope") == {}
