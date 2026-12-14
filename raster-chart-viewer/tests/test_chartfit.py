from __future__ import annotations

import dataclasses
import itertools
import json
import math
from pathlib import Path

import pytest

from raster_chart_viewer.chartfit import (
    FIT_PIECES_MAX,
    AffinePiece,
    ChartFit,
    PolyPiece,
    load_fit,
    load_fits_dir,
    poly_piece_basis,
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


# --- poly_piece_basis / PolyPiece (Stage 2.5, U20) -----------------------


def test_poly_piece_basis_ascends_by_total_degree_then_i() -> None:
    # Pinned down explicitly since later tests in this file hand-derive
    # PolyPiece coefficients against this exact order (documented there).
    assert poly_piece_basis(2.0, 3.0, 0) == (1.0,)
    assert poly_piece_basis(2.0, 3.0, 1) == pytest.approx((1.0, 3.0, 2.0))  # 1, v, u
    assert poly_piece_basis(2.0, 3.0, 2) == pytest.approx(
        (1.0, 3.0, 2.0, 9.0, 6.0, 4.0)
    )  # 1, v, u, v^2, uv, u^2


def _exact_affine_poly_piece(piece: AffinePiece) -> PolyPiece:
    """A degree-1 `PolyPiece` reproducing `piece`'s own affine exactly,
    forward and inverse -- isolates `PolyPiece.forward`/`inverse_xz`'s
    own normalize-then-dot arithmetic from `paper_sheets.
    build_runtime_pieces`'s least-squares fitting, which is tested on
    its own terms in `test_paper_sheets.py`. Coefficients are hand-
    derived from `poly_piece_basis`'s pinned `(1, v, u)` order at
    degree 1 (the test above) and `AffinePiece.inverse_xz`'s own
    formula -- not copied from `build_runtime_pieces`, so this gives an
    independent cross-check of what that function must produce."""
    det = piece.determinant()
    inv_a = piece.e / det
    inv_b = -piece.b / det
    inv_c = (-piece.e * piece.c + piece.b * piece.f) / det
    inv_d = -piece.d / det
    inv_e = piece.a / det
    inv_f = (piece.d * piece.c - piece.a * piece.f) / det
    region = (
        (piece.x_min, piece.z_min),
        (piece.x_max, piece.z_min),
        (piece.x_max, piece.z_max),
        (piece.x_min, piece.z_max),
    )
    return PolyPiece(
        x_min=piece.x_min,
        x_max=piece.x_max,
        z_min=piece.z_min,
        z_max=piece.z_max,
        region=region,
        fwd_cx=0.0,
        fwd_cz=0.0,
        fwd_scale=1.0,
        degree=1,
        coeffs_px=(piece.c, piece.b, piece.a),
        coeffs_py=(piece.f, piece.e, piece.d),
        inv_cx=0.0,
        inv_cz=0.0,
        inv_scale=1.0,
        inv_degree=1,
        coeffs_x=(inv_c, inv_b, inv_a),
        coeffs_z=(inv_f, inv_e, inv_d),
        approx_error_m=0.0,
    )


def test_poly_piece_forward_matches_the_affine_it_reproduces() -> None:
    piece = _exact_affine_poly_piece(_PIECE)
    assert piece.forward(100.0, 200.0) == pytest.approx(_PIECE.forward(100.0, 200.0))


def test_poly_piece_round_trips_px_to_xz_through_chartfit() -> None:
    piece = _exact_affine_poly_piece(_PIECE)
    fit = _fit(pieces=(piece,))
    px = fit.xz_to_px(3456.0, 7890.0)
    assert px is not None
    assert fit.px_to_xz(*px) == pytest.approx((3456.0, 7890.0))


def test_an_inverse_that_folds_back_into_its_own_cell_is_not_believed() -> None:
    """A polynomial inverse evaluated far outside its cell can land back in
    it; on the Syria chart that put points 1,000 km away."""
    exact = _exact_affine_poly_piece(_PIECE)
    folded = dataclasses.replace(
        exact, coeffs_x=(3456.0, 0.0, 0.0), coeffs_z=(7890.0, 0.0, 0.0)
    )
    inside = exact.forward(3456.0, 7890.0)
    far = exact.forward(100.0, 200.0)
    assert _fit(pieces=(folded,)).px_to_xz(*inside) == (3456.0, 7890.0)
    assert _fit(pieces=(folded,)).px_to_xz(*far) is None
    # The piece that does own the point still gets its turn.
    both = _fit(pieces=(folded, exact)).px_to_xz(*far)
    assert both == pytest.approx((100.0, 200.0))


def test_poly_piece_forward_uses_its_own_normalization_not_the_inverses() -> None:
    # fwd_* and inv_* are deliberately different here (999 vs 10/20/5) so
    # a bug that mixed up which centre/scale/degree belongs to which
    # direction would show up as a wrong number, not an accident of
    # symmetry.
    piece = PolyPiece(
        x_min=-1000.0,
        x_max=1000.0,
        z_min=-1000.0,
        z_max=1000.0,
        region=(
            (-1000.0, -1000.0),
            (1000.0, -1000.0),
            (1000.0, 1000.0),
            (-1000.0, 1000.0),
        ),
        fwd_cx=10.0,
        fwd_cz=20.0,
        fwd_scale=5.0,
        degree=1,
        coeffs_px=(1.0, 2.0, 3.0),
        coeffs_py=(4.0, 5.0, 6.0),
        inv_cx=999.0,
        inv_cz=999.0,
        inv_scale=999.0,
        inv_degree=1,
        coeffs_x=(0.0, 0.0, 0.0),
        coeffs_z=(0.0, 0.0, 0.0),
        approx_error_m=0.0,
    )
    u, v = (30.0 - 10.0) / 5.0, (50.0 - 20.0) / 5.0
    basis = poly_piece_basis(u, v, 1)
    expected_px = 1.0 * basis[0] + 2.0 * basis[1] + 3.0 * basis[2]
    expected_py = 4.0 * basis[0] + 5.0 * basis[1] + 6.0 * basis[2]
    assert piece.forward(30.0, 50.0) == pytest.approx((expected_px, expected_py))


def test_poly_piece_inverse_uses_its_own_normalization_not_the_forwards() -> None:
    piece = PolyPiece(
        x_min=-1000.0,
        x_max=1000.0,
        z_min=-1000.0,
        z_max=1000.0,
        region=(
            (-1000.0, -1000.0),
            (1000.0, -1000.0),
            (1000.0, 1000.0),
            (-1000.0, 1000.0),
        ),
        fwd_cx=999.0,
        fwd_cz=999.0,
        fwd_scale=999.0,
        degree=1,
        coeffs_px=(0.0, 0.0, 0.0),
        coeffs_py=(0.0, 0.0, 0.0),
        inv_cx=10.0,
        inv_cz=20.0,
        inv_scale=5.0,
        inv_degree=1,
        coeffs_x=(1.0, 2.0, 3.0),
        coeffs_z=(4.0, 5.0, 6.0),
        approx_error_m=0.0,
    )
    u, v = (30.0 - 10.0) / 5.0, (50.0 - 20.0) / 5.0
    basis = poly_piece_basis(u, v, 1)
    expected_x = 1.0 * basis[0] + 2.0 * basis[1] + 3.0 * basis[2]
    expected_z = 4.0 * basis[0] + 5.0 * basis[1] + 6.0 * basis[2]
    assert piece.inverse_xz(30.0, 50.0) == pytest.approx((expected_x, expected_z))


def test_poly_piece_contains_xz_is_region_inclusive_of_its_own_boundary() -> None:
    piece = PolyPiece(
        x_min=0.0,
        x_max=10.0,
        z_min=0.0,
        z_max=10.0,
        region=((0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)),
        fwd_cx=0.0,
        fwd_cz=0.0,
        fwd_scale=1.0,
        degree=1,
        coeffs_px=(0.0, 0.0, 0.0),
        coeffs_py=(0.0, 0.0, 0.0),
        inv_cx=0.0,
        inv_cz=0.0,
        inv_scale=1.0,
        inv_degree=1,
        coeffs_x=(0.0, 0.0, 0.0),
        coeffs_z=(0.0, 0.0, 0.0),
        approx_error_m=0.0,
    )
    assert piece.contains_xz(5.0, 5.0) is True
    assert piece.contains_xz(0.0, 5.0) is True  # on the boundary
    assert piece.contains_xz(10.0, 10.0) is True  # a corner
    assert piece.contains_xz(-1.0, 5.0) is False
    assert piece.contains_xz(5.0, 20.0) is False  # outside even the bbox pre-check


def _square_poly_piece(x_min: float, x_max: float, const_px: float) -> PolyPiece:
    """A trivial degree-1 `PolyPiece` over `[x_min, x_max] x [0, 10]`
    that always forwards to `(const_px, 0.0)` -- only its *region*
    matters for the shared-edge/split-segment tests below, not its
    (unused) numeric output."""
    return PolyPiece(
        x_min=x_min,
        x_max=x_max,
        z_min=0.0,
        z_max=10.0,
        region=((x_min, 0.0), (x_max, 0.0), (x_max, 10.0), (x_min, 10.0)),
        fwd_cx=0.0,
        fwd_cz=0.0,
        fwd_scale=1.0,
        degree=1,
        coeffs_px=(const_px, 0.0, 0.0),
        coeffs_py=(0.0, 0.0, 0.0),
        inv_cx=0.0,
        inv_cz=0.0,
        inv_scale=1.0,
        inv_degree=1,
        coeffs_x=(0.0, 0.0, 0.0),
        coeffs_z=(0.0, 0.0, 0.0),
        approx_error_m=0.0,
    )


def test_chartfit_shared_edge_resolves_to_the_first_piece_in_order() -> None:
    left = _square_poly_piece(0.0, 10.0, 100.0)
    right = _square_poly_piece(10.0, 20.0, 200.0)
    # Both pieces' own (inclusive) polygon test claims x=10 -- proving
    # the plan's "a point on a seam maps to exactly one piece" rests on
    # `ChartFit`'s fixed piece order, not on either polygon being
    # secretly half-open.
    assert left.contains_xz(10.0, 5.0) is True
    assert right.contains_xz(10.0, 5.0) is True
    fit = _fit(pieces=(left, right))
    assert fit.xz_to_px(10.0, 5.0) == pytest.approx((100.0, 0.0))
    fit_reordered = _fit(pieces=(right, left))
    assert fit_reordered.xz_to_px(10.0, 5.0) == pytest.approx((200.0, 0.0))


# --- ChartFit.split_segment ------------------------------------------------


def test_split_segment_inserts_the_boundary_crossing_between_two_pieces() -> None:
    left = _square_poly_piece(0.0, 10.0, 100.0)
    right = _square_poly_piece(10.0, 20.0, 200.0)
    fit = _fit(pieces=(left, right))
    splits = fit.split_segment(5.0, 5.0, 15.0, 5.0)
    assert len(splits) == 3
    assert splits[0] == pytest.approx((5.0, 5.0))
    assert splits[1] == pytest.approx((10.0, 5.0), abs=1e-4)
    assert splits[2] == pytest.approx((15.0, 5.0))


def test_split_segment_is_endpoints_only_when_both_ends_share_one_piece() -> None:
    left = _square_poly_piece(0.0, 10.0, 100.0)
    right = _square_poly_piece(10.0, 20.0, 200.0)
    fit = _fit(pieces=(left, right))
    splits = fit.split_segment(2.0, 2.0, 8.0, 8.0)
    assert splits == pytest.approx([(2.0, 2.0), (8.0, 8.0)])


def test_split_segment_inserts_nothing_across_a_true_gap() -> None:
    # A gap between x=8 and x=12 that no piece covers -- the docstring's
    # own promise is that a transition touching `None` inserts nothing,
    # since there is no fit on either side of that transition to bend
    # the line against.
    left = _square_poly_piece(0.0, 8.0, 100.0)
    right = _square_poly_piece(12.0, 20.0, 200.0)
    fit = _fit(pieces=(left, right))
    splits = fit.split_segment(5.0, 5.0, 18.0, 5.0)
    assert splits == pytest.approx([(5.0, 5.0), (18.0, 5.0)])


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


def test_load_fit_rejects_more_pieces_than_any_chart_has(tmp_path: Path) -> None:
    path = tmp_path / "many.json"
    body = _fit_json()
    body["pieces"] = list(body["pieces"]) * (FIT_PIECES_MAX + 1)  # type: ignore[call-overload]
    path.write_text(json.dumps(body))
    with pytest.raises(ValueError, match="pieces"):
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


# --- load_fit: "kind": "poly" pieces (Stage 2.5, U20) ---------------------


def _poly_piece_json(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "kind": "poly",
        "x_min": 0.0,
        "x_max": 10_000.0,
        "z_min": 0.0,
        "z_max": 10_000.0,
        "region": [[0.0, 0.0], [10_000.0, 0.0], [10_000.0, 10_000.0], [0.0, 10_000.0]],
        "fwd_cx": 0.0,
        "fwd_cz": 0.0,
        "fwd_scale": 1.0,
        "degree": 1,
        # The same affine as `_PIECE` (px = 2x + 1000, py = -2z + 2000),
        # hand-derived from `poly_piece_basis`'s pinned `(1, v, u)`
        # order the same way `_exact_affine_poly_piece` above is.
        "coeffs_px": [1000.0, 0.0, 2.0],
        "coeffs_py": [2000.0, -2.0, 0.0],
        "inv_cx": 0.0,
        "inv_cz": 0.0,
        "inv_scale": 1.0,
        "inv_degree": 1,
        "coeffs_x": [-500.0, 0.0, 0.5],
        "coeffs_z": [1000.0, -0.5, 0.0],
        "approx_error_m": 0.0,
    }
    body.update(overrides)
    return body


def test_load_fit_parses_a_poly_piece(tmp_path: Path) -> None:
    path = tmp_path / "poly.json"
    path.write_text(json.dumps(_fit_json(pieces=[_poly_piece_json()])))
    fit = load_fit(path)
    assert fit.xz_to_px(100.0, 200.0) == pytest.approx((1200.0, 1600.0))
    px = fit.xz_to_px(3456.0, 7890.0)
    assert px is not None
    assert fit.px_to_xz(*px) == pytest.approx((3456.0, 7890.0))


def test_load_fit_accepts_a_mix_of_affine_and_poly_pieces(tmp_path: Path) -> None:
    affine = dict(_fit_json()["pieces"][0])  # type: ignore[index]
    poly = _poly_piece_json(
        x_min=10_000.0,
        x_max=20_000.0,
        region=[
            [10_000.0, 0.0],
            [20_000.0, 0.0],
            [20_000.0, 10_000.0],
            [10_000.0, 10_000.0],
        ],
    )
    path = tmp_path / "mixed.json"
    path.write_text(json.dumps(_fit_json(pieces=[affine, poly])))
    fit = load_fit(path)
    assert fit.xz_to_px(100.0, 100.0) == pytest.approx((1200.0, 1800.0))  # affine piece
    assert fit.xz_to_px(15_000.0, 100.0) == pytest.approx(
        (31_000.0, 1800.0)
    )  # poly piece


def test_load_fit_rejects_unknown_piece_kind(tmp_path: Path) -> None:
    path = tmp_path / "badkind.json"
    path.write_text(json.dumps(_fit_json(pieces=[_poly_piece_json(kind="bogus")])))
    with pytest.raises(ValueError):
        load_fit(path)


def test_load_fit_rejects_poly_piece_coeff_count_mismatched_with_degree(
    tmp_path: Path,
) -> None:
    path = tmp_path / "wrongcoeffs.json"
    # degree 1 needs 3 coefficients (poly_piece_basis's own length); 2 is wrong.
    path.write_text(
        json.dumps(_fit_json(pieces=[_poly_piece_json(coeffs_px=[1000.0, 2.0])]))
    )
    with pytest.raises(ValueError):
        load_fit(path)


def test_load_fit_rejects_poly_piece_non_finite_coeff(tmp_path: Path) -> None:
    path = tmp_path / "nonfinitecoeff.json"
    body = _fit_json(pieces=[_poly_piece_json()])
    body["pieces"][0]["coeffs_py"][1] = float("nan")  # type: ignore[index]
    path.write_text(json.dumps(body, allow_nan=True))
    with pytest.raises(ValueError):
        load_fit(path)


@pytest.mark.parametrize("bad_degree", [0, 7])
def test_load_fit_rejects_poly_piece_degree_out_of_range(
    tmp_path: Path, bad_degree: int
) -> None:
    path = tmp_path / "baddegree.json"
    path.write_text(json.dumps(_fit_json(pieces=[_poly_piece_json(degree=bad_degree)])))
    with pytest.raises(ValueError):
        load_fit(path)


def test_load_fit_rejects_poly_piece_region_with_fewer_than_three_points(
    tmp_path: Path,
) -> None:
    path = tmp_path / "badregion.json"
    path.write_text(
        json.dumps(
            _fit_json(pieces=[_poly_piece_json(region=[[0.0, 0.0], [10_000.0, 0.0]])])
        )
    )
    with pytest.raises(ValueError):
        load_fit(path)


def test_load_fit_rejects_poly_piece_non_positive_scale(tmp_path: Path) -> None:
    path = tmp_path / "badscale.json"
    path.write_text(json.dumps(_fit_json(pieces=[_poly_piece_json(fwd_scale=0.0)])))
    with pytest.raises(ValueError):
        load_fit(path)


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


def test_split_segment_matches_a_scan_of_every_piece() -> None:
    """It looks only at the pieces near the segment; on a 12 x 12 grid, whose
    neighbours share their edges, that must change nothing."""
    pieces = tuple(
        dataclasses.replace(
            _PIECE,
            x_min=i * 10.0,
            x_max=(i + 1) * 10.0,
            z_min=j * 10.0,
            z_max=(j + 1) * 10.0,
        )
        for i in range(12)
        for j in range(12)
    )
    fit = _fit(pieces=pieces)
    for x0, z0, x1, z1 in (
        (5.0, 5.0, 115.0, 38.0),
        (115.0, 38.0, 5.0, 5.0),
        (10.0, 3.0, 10.0, 97.0),
        (-20.0, 55.0, 140.0, 55.0),
        (3.0, 3.0, 4.0, 4.0),
    ):
        splits = fit.split_segment(x0, z0, x1, z1)
        assert splits[0] == (x0, z0) and splits[-1] == (x1, z1)
        if (x0, x1) == (5.0, 115.0):
            assert len(splits) == 2 + 11 + 3
        # Between two splits, every point lies in one piece (or none).
        for (ax, az), (bx, bz) in itertools.pairwise(splits):
            inside = {
                id(p)
                for k in range(1, 10)
                for p in [
                    fit._piece_for_xz(ax + (bx - ax) * k / 10, az + (bz - az) * k / 10)
                ]
                if p is not None
            }
            assert len(inside) <= 1
