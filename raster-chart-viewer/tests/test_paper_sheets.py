"""Paper-sheet assembly from per-edge seam signs (plan "Stage 2, revised
(U10/U11)", "The sheet map"). Pure logic on synthetic edges -- a DCS World
video game add-on's chart calibration, nothing real-world."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import pytest

from raster_chart_viewer.chartfit import parse_fit
from raster_chart_viewer.chartfit_solve import (
    ChartControl,
    ProjectionModel,
    ResidualStats,
)
from raster_chart_viewer.paper_sheets import (
    Cell,
    CellFitResult,
    CellModel,
    CornerRead,
    EdgeCurve,
    EdgeState,
    GridEdge,
    LineKind,
    SeamSigns,
    Side,
    SkippedCell,
    TintStep,
    _attribute_anchor_clicks,
    _cell_corners,
    _clearly_disagrees,
    _evidence_groups,
    _line_intersection,
    _predict_side,
    _requested_click_for_cell,
    _rough_chord,
    _sheet_groups,
    _vote,
    assemble_sheets,
    build_runtime_pieces,
    cell_edges,
    classify_edge,
    doubled_sign,
    edge_between,
    effective_state,
    fit_cells,
    jog_sign,
    overrides_from_clicks,
    resolve_corners,
    sheet_boundary,
    tint_sign,
    tint_step,
)


def test_edge_key_round_trips_and_names_its_cells() -> None:
    m = GridEdge("meridian", 37, 35)
    p = GridEdge("parallel", 36, 37)
    assert (m.key, p.key) == ("m37:35", "p36:37")
    assert GridEdge.from_key("m37:35") == m
    assert GridEdge.from_key("p36:37") == p
    assert m.cells() == ((35, 36), (35, 37))  # west, east
    assert p.cells() == ((35, 37), (36, 37))  # south, north
    with pytest.raises(ValueError):
        GridEdge.from_key("x1:2")


def test_edges_are_drawn_north_to_south_and_west_to_east() -> None:
    assert GridEdge("meridian", 37, 35).ends() == ((36.0, 37.0), (35.0, 37.0))
    assert GridEdge("parallel", 36, 37).ends() == ((36.0, 37.0), (36.0, 38.0))
    assert GridEdge("meridian", 37, 35).latlon_at(0.25) == (35.75, 37.0)


def test_cell_edges_are_south_east_north_west() -> None:
    keys = [e.key for e in cell_edges((35, 36))]
    assert keys == ["p35:36", "m37:35", "p36:36", "m36:35"]


def test_jog_sign_needs_two_big_jogs_and_never_says_no() -> None:
    assert jog_sign([12.0, -9.0]) is True
    assert jog_sign([12.0, 0.5]) is None
    assert jog_sign([0.1, -0.2]) is None
    assert jog_sign([None, None]) is None
    # 4 px is the threshold itself: not above it.
    assert jog_sign([4.0, -4.0]) is None


def test_jog_sign_ignores_non_finite_jogs() -> None:
    assert jog_sign([math.nan, 12.0]) is None
    assert jog_sign([math.inf, -math.inf, 12.0]) is None


def test_tint_step_is_the_steady_difference_across_the_line() -> None:
    # A seam: every segment's two sides differ by about the same tone.
    seam = tint_step([(30.0, 20.0, -10.0), (31.0, 19.0, -9.0), (29.0, 21.0, -11.0)])
    assert seam is not None
    assert seam.step == pytest.approx(math.sqrt(30**2 + 20**2 + 10**2))
    assert tint_sign(seam) is True
    # Terrain tint changing along the edge, same on both sides: difference ~0.
    flat = tint_step(
        [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (0.0, 0.0, 0.0)]
    )
    assert tint_sign(flat) is False
    # Large but inconsistent differences (a coast along the line): no.
    noisy = tint_step([(40.0, 0.0, 0.0), (-40.0, 0.0, 0.0), (0.0, 40.0, 0.0)])
    assert tint_sign(noisy) is False


def test_tint_step_needs_three_finite_segments() -> None:
    assert tint_step([(30.0, 0.0, 0.0), (30.0, 0.0, 0.0)]) is None
    assert (
        tint_step([(30.0, 0.0, 0.0), (math.nan, 0.0, 0.0), (30.0, math.inf, 0.0)])
        is None
    )
    assert tint_sign(None) is None
    small = TintStep(step=5.0, spread=0.0, segments=5)
    assert tint_sign(small) is False


def test_doubled_sign_needs_a_fraction_and_never_says_no() -> None:
    assert doubled_sign([True, True, False, False, False]) is True
    assert doubled_sign([True, False, False, False, False]) is None
    assert doubled_sign([True] + [False] * 9) is None
    assert doubled_sign([]) is None
    assert doubled_sign([False] * 5) is None


@pytest.mark.parametrize(
    ("signs", "has_data", "state"),
    [
        (SeamSigns(None, None, None), False, "no_data"),
        (SeamSigns(None, False, None), True, "not_seam"),
        (SeamSigns(None, None, None), True, "not_seam"),
        (SeamSigns(True, None, None), True, "seam"),
        (SeamSigns(True, True, True), True, "seam"),
        (SeamSigns(True, False, None), True, "unsure"),
        (SeamSigns(None, False, True), True, "unsure"),
    ],
)
def test_classify_edge(signs: SeamSigns, has_data: bool, state: EdgeState) -> None:
    assert classify_edge(signs, has_data) == state


def test_override_beats_automation() -> None:
    assert effective_state("seam", None) == "seam"
    assert effective_state("seam", "not_seam") == "not_seam"
    assert effective_state("unsure", "seam") == "seam"


def _grid(lat0: int, lat1: int, lon0: int, lon1: int) -> list[tuple[int, int]]:
    return [(lat, lon) for lat in range(lat0, lat1) for lon in range(lon0, lon1)]


def _seams(*keys: str) -> dict[str, EdgeState]:
    return {k: "seam" for k in keys}


def test_assemble_splits_a_block_on_a_closed_seam_line() -> None:
    cells = _grid(30, 32, 30, 33)  # 2 x 3 cells
    # The 31N parallel across all three columns: two sheets, north first.
    states = _seams("p31:30", "p31:31", "p31:32")
    sheets = assemble_sheets(cells, states)
    assert [s.id for s in sheets] == ["P01", "P02"]
    assert sheets[0].cells == ((31, 30), (31, 31), (31, 32))
    assert sheets[1].bounds == (30, 30, 31, 33)
    assert all(s.rectangular and not s.unsure for s in sheets)


def test_assemble_joins_around_a_seam_that_does_not_close() -> None:
    cells = _grid(30, 32, 30, 33)
    # Only two of three segments: the sheets join around the open end, so
    # one sheet with a seam running into it -- flagged unsure.
    sheets = assemble_sheets(cells, _seams("p31:30", "p31:31"))
    assert len(sheets) == 1
    assert sheets[0].rectangular
    assert sheets[0].unsure


def test_assemble_unsure_edge_does_not_join_and_flags_both_sides() -> None:
    cells = _grid(30, 31, 30, 32)  # two cells side by side
    sheets = assemble_sheets(cells, {"m31:30": "unsure"})
    assert len(sheets) == 2
    assert all(s.unsure for s in sheets)


def test_assemble_missing_edge_counts_as_no_data_and_joins() -> None:
    sheets = assemble_sheets(_grid(30, 31, 30, 32), {})
    assert len(sheets) == 1
    assert not sheets[0].unsure


def test_assemble_l_shape_is_not_rectangular() -> None:
    cells = [(30, 30), (30, 31), (31, 30)]
    sheets = assemble_sheets(cells, {})
    assert len(sheets) == 1
    assert not sheets[0].rectangular
    assert sheets[0].unsure


def test_assemble_numbers_from_the_north_west_row_by_row() -> None:
    cells = _grid(30, 32, 30, 32)
    # Four single-cell sheets.
    states = _seams("p31:30", "p31:31", "m31:30", "m31:31")
    ids = {s.cells[0]: s.id for s in assemble_sheets(cells, states)}
    assert ids == {(31, 30): "P01", (31, 31): "P02", (30, 30): "P03", (30, 31): "P04"}


def test_boundary_of_one_cell_is_counter_clockwise() -> None:
    assert sheet_boundary([(30, 30)]) == [[(30, 30), (30, 31), (31, 31), (31, 30)]]


def test_boundary_of_a_block_has_unit_steps_only() -> None:
    loops = sheet_boundary(_grid(30, 32, 30, 33))
    assert len(loops) == 1
    loop = loops[0]
    assert len(loop) == 2 * (2 + 3)
    for a, b in zip(loop, loop[1:] + loop[:1], strict=True):
        edge, _ = edge_between(a, b)
        assert edge.key  # every step is one grid edge


def test_boundary_of_a_ring_has_two_loops() -> None:
    cells = [c for c in _grid(30, 33, 30, 33) if c != (31, 31)]
    loops = sheet_boundary(cells)
    assert sorted(len(loop) for loop in loops) == [4, 12]


def test_edge_between_reports_drawing_direction() -> None:
    edge, forward = edge_between((36, 37), (35, 37))  # north -> south
    assert edge.key == "m37:35" and forward
    edge, forward = edge_between((35, 37), (36, 37))
    assert edge.key == "m37:35" and not forward
    edge, forward = edge_between((36, 37), (36, 38))  # west -> east
    assert edge.key == "p36:37" and forward
    with pytest.raises(ValueError):
        edge_between((36, 37), (35, 38))


# --- overrides_from_clicks (plan "Stage 2.3: clicks") --------------------------


def _toggle(edge: str, override: str | None) -> dict[str, object]:
    return {"kind": "seam_toggle", "edge": edge, "override": override, "px": [1.0, 1.0]}


def test_overrides_from_clicks_takes_the_latest_per_edge() -> None:
    clicks = [
        _toggle("m37:35", "seam"),
        _toggle("m37:35", "not_seam"),
        _toggle("p36:37", "seam"),
    ]
    assert overrides_from_clicks(clicks) == {"m37:35": "not_seam", "p36:37": "seam"}


def test_overrides_from_clicks_null_override_clears_it() -> None:
    clicks = [_toggle("m37:35", "seam"), _toggle("m37:35", None)]
    assert overrides_from_clicks(clicks) == {}


def test_overrides_from_clicks_ignores_other_click_kinds_and_bad_entries() -> None:
    clicks: list[dict[str, object]] = [
        {"kind": "anchor", "lat": 36, "lon": 37, "px": [1.0, 1.0]},
        {"kind": "seam_toggle", "edge": 7, "override": "seam", "px": [1.0, 1.0]},
        _toggle("m37:35", "seam"),
    ]
    assert overrides_from_clicks(clicks) == {"m37:35": "seam"}


def test_overrides_from_clicks_beats_automation_on_every_repeated_call() -> None:
    """The guarantee `calibrate --watch` relies on, stated directly: an
    override, once derived from the stored clicks, outweighs whatever
    `classify_edge` would have said -- and stays doing so no matter how
    many times the derivation is repeated (every poll, in the real
    tool)."""
    clicks = [_toggle("m37:35", "not_seam")]
    automated: EdgeState = "seam"  # what classify_edge would have said alone
    for _ in range(3):  # three simulated watch iterations
        overrides = overrides_from_clicks(clicks)
        assert effective_state(automated, overrides.get("m37:35")) == "not_seam"


# --------------------------------------------------------------------------
# Stage 2.4b (U20): the per-cell Coons-patch fit, seam ownership, missing
# sides and verdicts, replacing Stage 2.4's per-sheet affine. Synthetic
# `ChartControl`s built directly from known offset fields, not through
# the Pillow localiser -- the same style `test_chartfit_solve.py` already
# uses for pure fit-math coverage. A DCS World video game add-on's chart
# calibration, nothing real-world.
# --------------------------------------------------------------------------


def _model(dtx: float = 0.0, dty: float = 0.0, shape: float = 36.0) -> ProjectionModel:
    # `m11`/`m22` at the real chart's own `_METRES_PER_PX` (32 m/px), not
    # an arbitrary finer scale: `ProjectionModel.latlon_to_px` is a real
    # (curved) tmerc projection, so a model built at an unrealistically
    # fine px/metre scale makes that real curvature read as tens of px
    # instead of the few px it would be on the actual chart -- found
    # when the Stage 2.4b (U20) pixel-space correction (`EdgeCurve`'s
    # own module comment) made these fixtures' own curvature visible
    # for the first time (previously cancelled exactly by subtracting
    # the same `base_model`, so it never showed up in a held-out check).
    return ProjectionModel(
        "tmerc", shape, m11=32000.0, m12=0.0, m21=0.0, m22=-32000.0, tx=dtx, ty=dty
    )


def _edge_controls(
    model: ProjectionModel, edge: GridEdge, n: int = 5
) -> list[ChartControl]:
    """`n` samples along `edge`'s own printed line, at the px `model`
    places them at -- the same `(px, kind, value, group=edge.key)` shape
    `chartlines._controls` builds from a real survey."""
    out = []
    for i in range(n):
        t = i / (n - 1) if n > 1 else 0.5
        lat, lon = edge.latlon_at(t)
        out.append(
            ChartControl(
                px=model.latlon_to_px(lat, lon),
                kind=edge.kind,
                value=float(edge.value),
                group=edge.key,
            )
        )
    return out


def _anchor_click(
    click_id: str, model: ProjectionModel, lat: int, lon: int
) -> dict[str, object]:
    col, row = model.latlon_to_px(float(lat), float(lon))
    return {
        "id": click_id,
        "kind": "anchor",
        "lat": lat,
        "lon": lon,
        "px": [col, row],
    }


BASE_MODEL = _model()
_METRES_PER_PX = 32.0


def test_coons_patch_matches_each_boundary_curve_exactly() -> None:
    """A Coons/transfinite patch is exact on all four of its own
    boundary curves by construction (plan, "Cell model"), for *any*
    curve shape -- not only a flat chord. Corners are picked so SW/SE/
    NW/NE agree between adjacent edges (the only requirement); each
    edge gets its own, different, non-zero bow, so a wrong Coons-blend
    sign or a wrong `west`/`east` parameter direction (`CellModel.
    px_at`'s own `1.0 - v`, since `GridEdge.ends()` runs north -> south
    for a meridian) would show up as a boundary mismatch here."""
    sw, se, nw, ne = (0.0, 100.0), (120.0, 105.0), (5.0, 0.0), (125.0, 4.0)
    south = EdgeCurve(sw, se, 6.0, 5)
    north = EdgeCurve(nw, ne, -9.0, 5)
    west = EdgeCurve(nw, sw, 3.0, 5)  # t=0 at NW, t=1 at SW
    east = EdgeCurve(ne, se, -4.0, 5)  # t=0 at NE, t=1 at SE
    model = CellModel((40, 40), south, east, north, west)
    for u in (0.0, 0.3, 0.7, 1.0):
        got_s = model.px_at(u, 0.0)
        want_s = south.px_at(u)
        assert math.hypot(got_s[0] - want_s[0], got_s[1] - want_s[1]) < 1e-9
        got_n = model.px_at(u, 1.0)
        want_n = north.px_at(u)
        assert math.hypot(got_n[0] - want_n[0], got_n[1] - want_n[1]) < 1e-9
    for v in (0.0, 0.3, 0.7, 1.0):
        got_w = model.px_at(0.0, v)
        want_w = west.px_at(1.0 - v)
        assert math.hypot(got_w[0] - want_w[0], got_w[1] - want_w[1]) < 1e-9
        got_e = model.px_at(1.0, v)
        want_e = east.px_at(1.0 - v)
        assert math.hypot(got_e[0] - want_e[0], got_e[1] - want_e[1]) < 1e-9


def test_coons_patch_with_straight_edges_is_plain_bilinear_interior() -> None:
    """With every boundary curve a straight chord (`bow=0.0`), the
    Coons patch's own bilinear-correction term (`CellModel.px_at`'s
    `bx`/`by`) must cancel exactly, leaving plain bilinear
    interpolation of the four corners. The boundary-exactness test
    above cannot catch a wrong/missing `bx`/`by` subtraction -- every
    boundary curve, buggy correction or not, still agrees with itself
    at its own corners -- so this checks the interior directly against
    a hand-computed bilinear value."""
    sw, se, nw, ne = (0.0, 100.0), (100.0, 100.0), (0.0, 0.0), (100.0, 0.0)
    south = EdgeCurve(sw, se, 0.0, 5)
    north = EdgeCurve(nw, ne, 0.0, 5)
    west = EdgeCurve(nw, sw, 0.0, 5)
    east = EdgeCurve(ne, se, 0.0, 5)
    model = CellModel((40, 40), south, east, north, west)
    u, v = 0.3, 0.8
    want = (
        (1 - u) * (1 - v) * sw[0]
        + u * (1 - v) * se[0]
        + (1 - u) * v * nw[0]
        + u * v * ne[0],
        (1 - u) * (1 - v) * sw[1]
        + u * (1 - v) * se[1]
        + (1 - u) * v * nw[1]
        + u * v * ne[1],
    )
    got = model.px_at(u, v)
    assert math.hypot(got[0] - want[0], got[1] - want[1]) < 1e-9


def test_predict_side_borrows_its_own_opposite_sides_bow_when_available() -> None:
    """`_predict_side`'s stand-in for a side borrows the bow from its
    own *opposite* side (plan, "Check"/"Missing sides": "a single bow
    term per edge from the opposite side") when that side has real
    data (`n_samples > 0`), never the survey-wide fallback -- and keeps
    the side's own corners, not the opposite side's."""
    south = EdgeCurve((0.0, 100.0), (100.0, 100.0), 0.0, 0)  # under test: no data
    north = EdgeCurve((0.0, 0.0), (100.0, 0.0), 9.0, 6)  # opposite: real, bow 9
    west = EdgeCurve((0.0, 0.0), (0.0, 100.0), 2.0, 6)
    east = EdgeCurve((100.0, 0.0), (100.0, 100.0), -3.0, 6)
    curves: dict[Side, EdgeCurve] = {
        "south": south,
        "east": east,
        "north": north,
        "west": west,
    }
    fallback: dict[LineKind, float] = {"parallel": 999.0, "meridian": 999.0}
    predicted = _predict_side("south", curves, fallback)
    assert predicted.bow == 9.0
    assert predicted.a_px == south.a_px
    assert predicted.b_px == south.b_px


def test_predict_side_falls_back_to_the_survey_wide_bow_when_the_opposite_side_also_has_no_data() -> (
    None
):
    """With the opposite side *also* unmeasured, `_predict_side` must
    read the survey-wide fallback for this side's own kind -- `south`'s
    is `parallel` (`_SIDE_KIND`) -- not silently leave bow `0.0`, and
    not read the other kind's fallback."""
    south = EdgeCurve((0.0, 100.0), (100.0, 100.0), 0.0, 0)
    north = EdgeCurve((0.0, 0.0), (100.0, 0.0), 0.0, 0)  # also no data
    west = EdgeCurve((0.0, 0.0), (0.0, 100.0), 2.0, 6)
    east = EdgeCurve((100.0, 0.0), (100.0, 100.0), -3.0, 6)
    curves: dict[Side, EdgeCurve] = {
        "south": south,
        "east": east,
        "north": north,
        "west": west,
    }
    fallback: dict[LineKind, float] = {"parallel": -3.5, "meridian": 1.0}
    predicted = _predict_side("south", curves, fallback)
    assert predicted.bow == -3.5


def test_fit_cells_seam_cell_uses_own_side() -> None:
    """Two adjacent cells share a jogged seam (plan, "Seams": "each cell
    uses its own sheet's side of the line") -- the measured ("primary")
    line is cell_w's own, the doubled ("secondary") line is cell_e's;
    ownership must resolve from each cell's own *other three edges*
    (the fix for Stage 2.4's real-run failure, `implementation.md`:
    comparing whole merged sheets could not discriminate; a single
    cell's own data can). Each cell's recovered model must reproduce
    its *own* truth, never the neighbour's. Ownership resolution
    (`resolve_cell_seam_ownership`) still reads its offsets from
    `base_model` (unaffected by U20's pixel-space correction, module
    comment above `_OPPOSITE`); the per-cell fit itself no longer
    round-trips through it at all, so this test's own sub-pixel bound
    on `cell_w` no longer needs staying close to `base_model.shape`
    the way it did before the correction."""
    cell_w, cell_e = (35, 35), (35, 36)
    model_w = _model()
    model_e = _model(dtx=500.0, dty=-400.0)  # a real jog, not chance alignment
    seam_edge = "m36:35"  # cell_w's east edge / cell_e's west edge
    states: dict[str, EdgeState] = {
        "p35:35": "not_seam",
        "p36:35": "not_seam",
        "m35:35": "not_seam",
        "p35:36": "not_seam",
        "p36:36": "not_seam",
        "m37:35": "not_seam",
        seam_edge: "seam",
    }
    controls = [
        *_edge_controls(model_w, GridEdge.from_key("p35:35")),
        *_edge_controls(model_w, GridEdge.from_key("p36:35")),
        *_edge_controls(model_w, GridEdge.from_key("m35:35")),
        *_edge_controls(model_w, GridEdge.from_key(seam_edge)),  # cell_w's own line
        *_edge_controls(model_e, GridEdge.from_key("p35:36")),
        *_edge_controls(model_e, GridEdge.from_key("p36:36")),
        *_edge_controls(model_e, GridEdge.from_key("m37:35")),
    ]
    secondary = _edge_controls(
        model_e, GridEdge.from_key(seam_edge)
    )  # cell_e's hidden line
    results = fit_cells(
        [cell_w, cell_e], states, controls, secondary, [], BASE_MODEL, _METRES_PER_PX
    )
    w, e = results[cell_w], results[cell_e]
    assert w.model is not None, w.reason
    assert e.model is not None, e.reason

    # `model_w`/`model_e` are a real (curved) tmerc projection, not a
    # flat affine field, so a single bow term per edge -- the design
    # this test exercises -- leaves a genuine few-px residual here
    # (measured ~3.5 px at this cell's span); the bound is "close to
    # its own truth", not "exact", and `d_other` below confirms it is
    # nowhere near the *other* cell's truth, which is the property
    # this test is actually about.
    wx, wy = w.model.predict_px(35.4, 35.6)
    tx, ty = model_w.latlon_to_px(35.4, 35.6)
    assert math.hypot(wx - tx, wy - ty) < 5.0

    # cell_e sits a degree farther from `shape` than cell_w, so its own
    # single-bow-term residual is larger still (measured ~9 px); the
    # property this half of the test is actually checking is ownership
    # -- closer to its *own* truth than to the neighbour's, by a wide
    # margin -- not an absolute bound.
    ex, ey = e.model.predict_px(35.4, 36.6)
    tx2, ty2 = model_e.latlon_to_px(35.4, 36.6)
    tx2_w, ty2_w = model_w.latlon_to_px(35.4, 36.6)
    d_own = math.hypot(ex - tx2, ey - ty2)
    d_other = math.hypot(ex - tx2_w, ey - ty2_w)
    assert d_own < 15.0
    assert d_own < d_other


def test_fit_cells_exactly_three_sides_synthesises_the_fourth_by_ruled_surface() -> (
    None
):
    """A cell with exactly three of its four sides measured (plan,
    "Missing sides": `MIN_USABLE_SIDES`) builds its model anyway, the
    fourth synthesised by `_predict_side`'s bow-borrowing from its own
    opposite side (`north`, here) -- the only path through `fit_cells`
    that exercises synthesis itself (`test_fit_cells_missing_side_...`
    below fills its missing sides with anchors instead, never leaving
    a side with `n_samples == 0` for `fit_cells` to synthesise)."""
    cell = (35, 35)
    model_c = _model()
    states: dict[str, EdgeState] = {
        "p35:35": "not_seam",
        "m36:35": "not_seam",
        "p36:35": "not_seam",
        "m35:35": "no_data",  # west: the one missing side
    }
    controls = [
        *_edge_controls(model_c, GridEdge.from_key("p35:35")),
        *_edge_controls(model_c, GridEdge.from_key("m36:35")),
        *_edge_controls(model_c, GridEdge.from_key("p36:35")),
    ]
    results = fit_cells([cell], states, controls, [], [], BASE_MODEL, _METRES_PER_PX)
    result = results[cell]
    assert result.n_sides == 3
    assert result.model is not None, result.reason
    assert result.model.west.n_samples == 0  # synthesised, not measured
    assert result.verdict == "good", result.reason


def test_fit_cells_missing_side_needs_click_then_good_after_anchor() -> None:
    """A cell with only two of its four sides measured reads
    `needs_click` (plan, "Missing sides": "fewer than 3 usable sides");
    one synthetic anchor click at the corner shared by both missing
    sides is enough to turn it `good` (plan: "or uses an anchor click
    on its corners"), since that one click fixes both at once."""
    cell = (35, 36)
    model_c = _model(dtx=900.0, dty=-250.0)
    states: dict[str, EdgeState] = {
        "p35:36": "not_seam",
        "m36:35": "not_seam",
        "p36:36": "no_data",
        "m37:35": "no_data",
    }
    controls = [
        *_edge_controls(model_c, GridEdge.from_key("p35:36"), n=2),  # south
        *_edge_controls(model_c, GridEdge.from_key("m36:35"), n=2),  # west
    ]

    before = fit_cells([cell], states, controls, [], [], BASE_MODEL, _METRES_PER_PX)
    result = before[cell]
    assert result.verdict == "needs_click", result.reason
    assert result.n_sides == 2
    assert result.requested_click is not None

    anchor = _anchor_click("a1", model_c, 36, 37)  # the NE corner: both missing sides
    after = fit_cells(
        [cell], states, controls, [], [anchor], BASE_MODEL, _METRES_PER_PX
    )
    assert after[cell].verdict == "good", after[cell].reason


# --------------------------------------------------------------------------
# U20 correction 4 (`plan.md`'s own section; `implementation.md`'s "corner
# reading"): a cell sharing a corner through a *different* 1-degree edge of
# the same meridian/parallel than its neighbour, with no seam anywhere
# between them, can still disagree with it -- `given_corners` (from
# `chartlines.read_corners`/`resolve_corners`) is the fix: `fit_cells`
# itself just applies whatever it is given, exactly where it is given, and
# falls back to its own chord intersection everywhere else. A DCS World
# video game add-on's chart calibration, nothing real-world.
# --------------------------------------------------------------------------


def test_fit_cells_given_corner_overrides_the_intersection_toward_truth() -> None:
    """Corner (36, 36) is shared, with no seam, by cell (35, 35)'s own
    NE (north=p36:35, east=m36:35) and cell (36, 36)'s own SW
    (south=p36:36, west=m36:36) -- four distinct 1-degree edges, none
    shared between the two cells, the exact shape the bug report found
    ("a different cell sharing this corner through a different
    1-degree edge of the same meridian/parallel ... can land somewhere
    else with no seam anywhere between them"). Cell (35, 35)'s own two
    edges are drawn entirely from a model shifted 640 m (20 px at this
    test's 32 m/px) east of the true one; cell (36, 36)'s own two
    edges are drawn from the true model -- so *without* `given_corners`
    the two cells' own corners disagree by exactly that 640 m, each
    internally self-consistent (so neither reads anything but `good`).
    Giving the true corner directly for both cells (the role
    `chartlines.read_corners`/`resolve_corners` play in production)
    must move both cells' own corner there exactly."""
    cell_a, cell_b = (35, 35), (36, 36)
    biased_model = _model(dtx=640.0)
    states: dict[str, EdgeState] = {
        "p35:35": "not_seam",
        "m36:35": "not_seam",
        "p36:35": "not_seam",
        "p36:36": "not_seam",
        "m36:36": "not_seam",
        "p37:36": "not_seam",
    }
    controls = [
        *_edge_controls(biased_model, GridEdge.from_key("p35:35"), n=8),
        *_edge_controls(biased_model, GridEdge.from_key("m36:35"), n=8),
        *_edge_controls(biased_model, GridEdge.from_key("p36:35"), n=8),
        *_edge_controls(BASE_MODEL, GridEdge.from_key("p36:36"), n=8),
        *_edge_controls(BASE_MODEL, GridEdge.from_key("m36:36"), n=8),
        *_edge_controls(BASE_MODEL, GridEdge.from_key("p37:36"), n=8),
    ]
    true_corner = BASE_MODEL.latlon_to_px(36.0, 36.0)

    def ne_corner_of_a(fit: dict[Cell, CellFitResult]) -> tuple[float, float]:
        model = fit[cell_a].model
        assert model is not None
        return model.north.b_px

    before = fit_cells(
        [cell_a, cell_b], states, controls, [], [], BASE_MODEL, _METRES_PER_PX
    )
    assert before[cell_a].verdict == "good", before[cell_a].reason
    assert before[cell_b].verdict == "good", before[cell_b].reason
    dist_before = math.hypot(
        *(a - b for a, b in zip(ne_corner_of_a(before), true_corner))
    )
    assert dist_before == pytest.approx(20.0, abs=0.5)

    after = fit_cells(
        [cell_a, cell_b],
        states,
        controls,
        [],
        [],
        BASE_MODEL,
        _METRES_PER_PX,
        given_corners={
            (cell_a, (1, 1)): (true_corner, "measured"),
            (cell_b, (0, 0)): (true_corner, "measured"),
        },
    )
    dist_after = math.hypot(
        *(a - b for a, b in zip(ne_corner_of_a(after), true_corner))
    )
    assert dist_after < 1.0, dist_after
    # cell (36, 36)'s own corner, already at the truth, stays there.
    model_b_after = after[cell_b].model
    assert model_b_after is not None
    dist_b_after = math.hypot(
        *(a - b for a, b in zip(model_b_after.south.a_px, true_corner))
    )
    assert dist_b_after < 1.0


def test_fit_cells_given_corner_absent_for_one_cell_keeps_its_own_intersection() -> (
    None
):
    """The seam shape: `given_corners` carries an entry only for cell
    (36, 36), exactly as `resolve_corners` would produce for a vertex
    split by a seam on cell (35, 35)'s own side -- `fit_cells` must
    apply the override only where given, leaving cell (35, 35)'s own
    corner at its uncorrected, biased intersection."""
    cell_a, cell_b = (35, 35), (36, 36)
    biased_model = _model(dtx=640.0)
    states: dict[str, EdgeState] = {
        "p35:35": "not_seam",
        "m36:35": "seam",
        "p36:35": "seam",
        "p36:36": "not_seam",
        "m36:36": "not_seam",
        "p37:36": "not_seam",
    }
    seam_controls = [
        *_edge_controls(biased_model, GridEdge.from_key("m36:35"), n=8),
        *_edge_controls(biased_model, GridEdge.from_key("p36:35"), n=8),
    ]
    controls = [
        *_edge_controls(biased_model, GridEdge.from_key("p35:35"), n=8),
        *seam_controls,
        *_edge_controls(BASE_MODEL, GridEdge.from_key("p36:36"), n=8),
        *_edge_controls(BASE_MODEL, GridEdge.from_key("m36:36"), n=8),
        *_edge_controls(BASE_MODEL, GridEdge.from_key("p37:36"), n=8),
    ]
    true_corner = BASE_MODEL.latlon_to_px(36.0, 36.0)

    after = fit_cells(
        [cell_a, cell_b],
        states,
        controls,
        seam_controls,
        [],
        BASE_MODEL,
        _METRES_PER_PX,
        given_corners={(cell_b, (0, 0)): (true_corner, "measured")},
    )
    model_a = after[cell_a].model
    assert model_a is not None
    dist_after = math.hypot(*(a - b for a, b in zip(model_a.north.b_px, true_corner)))
    assert dist_after == pytest.approx(20.0, abs=0.5)


def test_fit_cells_good_needs_every_corner_measured_or_clicked() -> None:
    """U20 correction 4's own verdict gate: a cell whose held-out stats
    alone would read `good` is downgraded to `needs_click` once
    `given_corners` is engaged (passed, even empty) but did not
    resolve every one of this cell's own 4 corners -- "good" must
    never mean "3 corners measured, 1 silently inferred". Passing
    `None` (the legacy default, no caller engaging corner reading at
    all) keeps the old behaviour; passing every corner restores
    `good`."""
    cell = (10, 10)
    edges = cell_edges(cell)
    states: dict[str, EdgeState] = {e.key: "not_seam" for e in edges}
    controls = [c for e in edges for c in _edge_controls(BASE_MODEL, e, n=8)]

    legacy = fit_cells([cell], states, controls, [], [], BASE_MODEL, _METRES_PER_PX)
    assert legacy[cell].verdict == "good", legacy[cell].reason

    engaged_but_unresolved = fit_cells(
        [cell], states, controls, [], [], BASE_MODEL, _METRES_PER_PX, given_corners={}
    )
    assert engaged_but_unresolved[cell].verdict == "needs_click", (
        engaged_but_unresolved[cell].reason
    )

    all_given = {
        (cell, rel): (
            BASE_MODEL.latlon_to_px(float(cell[0] + rel[0]), float(cell[1] + rel[1])),
            "measured",
        )
        for rel in ((0, 0), (0, 1), (1, 0), (1, 1))
    }
    fully_given = fit_cells(
        [cell],
        states,
        controls,
        [],
        [],
        BASE_MODEL,
        _METRES_PER_PX,
        given_corners=all_given,  # type: ignore[arg-type]
    )
    assert fully_given[cell].verdict == "good", fully_given[cell].reason


# --------------------------------------------------------------------------
# `resolve_corners`/`_sheet_groups`/`_vote`: the pure, offline-half grouping
# and voting layer `chartlines.read_corners`' own per-cell readings go
# through before `fit_cells` ever sees them (U20 correction 4).
# --------------------------------------------------------------------------


def test_vote_picks_the_cluster_most_distinct_members_support() -> None:
    """U20 correction 5: `_vote` takes *every* candidate any member
    offers (`(position, member_index)` pairs, several per member
    possible), clusters them, and picks the cluster whose own distinct
    member count is highest -- not the largest raw value cluster,
    which a single member's own two close-together candidates could
    otherwise win on their own."""
    candidates = [(100.0, 0), (101.0, 0), (102.0, 1), (500.0, 2)]
    position, n = _vote(candidates, prior=100.0)
    assert position == pytest.approx(101.0)
    assert n == 2
    position, n = _vote([(42.0, 0)], prior=0.0)
    assert position == pytest.approx(42.0)
    assert n == 1


def test_vote_breaks_an_equal_support_tie_by_nearest_prior() -> None:
    """Two singleton clusters, each supported by exactly one distinct
    member: the corner-reading prototype's own `pick.py vote()`
    tie-break -- nearest the group's own prior -- decides, restored by
    U20 correction 5 (U20 correction 4 dropped it as unneeded, which
    held only while every real vote had at most one candidate per
    member)."""
    candidates = [(100.0, 0), (140.0, 1)]
    position, n = _vote(candidates, prior=105.0)
    assert position == pytest.approx(100.0)
    assert n == 1
    position, n = _vote(candidates, prior=135.0)
    assert position == pytest.approx(140.0)
    assert n == 1


def test_vote_returns_none_for_no_candidates() -> None:
    assert _vote([], prior=0.0) is None


def test_vote_recovers_the_true_line_over_a_decoy_one_cell_ranks_first() -> None:
    """U20 correction 5's own motivating case: cell 0's own top-scoring
    candidate is a decoy (a tick row/road/grid line) sitting right on
    cell 0's own prior, with the true crossing only its *second*
    candidate; cell 1 only ever saw the true crossing. Before this
    correction, `_read_corner` kept only each cell's own top candidate,
    so the decoy alone -- never seeing cell 1's own reading at all --
    would have won outright. With every candidate carried through, the
    group vote recovers the true line because two distinct cells
    support it against the decoy's one, even though the decoy is
    nearer the prior (the prior only breaks a tie between equally
    supported clusters, per `_vote`'s own tie-break test above)."""
    decoy = 100.0
    true_line = 150.0
    candidates = [(decoy, 0), (true_line, 0), (true_line, 1)]
    position, n = _vote(candidates, prior=decoy)
    assert position == pytest.approx(true_line)
    assert n == 2


def test_sheet_groups_joins_non_seam_cells_and_splits_at_a_seam() -> None:
    vertex = (36, 36)
    cells = {(35, 35), (35, 36), (36, 35), (36, 36)}
    states_joined: dict[str, EdgeState] = {
        "m36:35": "not_seam",
        "m36:36": "not_seam",
        "p36:35": "not_seam",
        "p36:36": "not_seam",
    }
    (one_group,) = _sheet_groups(vertex, cells, states_joined)
    assert one_group == cells

    states_split: dict[str, EdgeState] = {
        **states_joined,
        "p36:35": "seam",
        "p36:36": "seam",
    }
    groups = _sheet_groups(vertex, cells, states_split)
    assert {frozenset(g) for g in groups} == {
        frozenset({(35, 35), (35, 36)}),
        frozenset({(36, 35), (36, 36)}),
    }


def test_clearly_disagrees_needs_every_candidate_pairing_to_differ() -> None:
    """ "Clearly" (`plan.md`'s U20 correction 5 wording): every one of
    `a`'s own candidates must sit beyond `CORNER_VOTE_CLUSTER_PX` from
    every one of `b`'s, not just the best of each -- a member's own
    wrong top candidate must not, by itself, split it from a real
    sheet-mate whose own candidates it still agrees with somewhere."""
    assert _clearly_disagrees((100.0,), (140.0,)) is True
    # a's second candidate agrees with b -- not a clear disagreement.
    assert _clearly_disagrees((140.0, 100.0), (100.0,)) is False
    # nothing to disagree with.
    assert _clearly_disagrees((), (140.0,)) is False
    assert _clearly_disagrees((100.0,), ()) is False


def test_evidence_groups_splits_a_border_group_that_disagrees_by_evidence() -> None:
    """A border group labelled one sheet everywhere (`_sheet_groups`'
    own job) can still carry two real sheets by evidence -- U20
    correction 5's own vertex 36N 34E-36E finding: the stored border
    label says `not_seam`, but the printed lines clearly disagree."""
    members = [
        ((35, 35), (1, 1)),
        ((35, 36), (1, 0)),
        ((36, 35), (0, 1)),
        ((36, 36), (0, 0)),
    ]
    reads = {
        members[0]: CornerRead((100.0,), (200.0,)),
        members[1]: CornerRead((100.0,), (200.0,)),
        members[2]: CornerRead((140.0,), (200.0,)),
        members[3]: CornerRead((140.0,), (200.0,)),
    }
    groups = _evidence_groups(members, reads)
    assert {frozenset(g) for g in groups} == {
        frozenset(members[:2]),
        frozenset(members[2:]),
    }

    # Nothing in `reads` for the whole group: evidence is silent, so the
    # border label's own grouping is left untouched (one group of 4).
    assert _evidence_groups(members, {}) == [list(members)]


def test_resolve_corners_shares_one_position_across_a_non_seam_sheet() -> None:
    """4 cells around a non-seam vertex, each with its own slightly
    different reading on both axes: `resolve_corners` must give every
    one of them the *same* voted position."""
    cells = [(35, 35), (35, 36), (36, 35), (36, 36)]
    states: dict[str, EdgeState] = {
        "m36:35": "not_seam",
        "m36:36": "not_seam",
        "p36:35": "not_seam",
        "p36:36": "not_seam",
    }
    reads = {
        ((35, 35), (1, 1)): CornerRead((100.0,), (200.1,)),
        ((35, 36), (1, 0)): CornerRead((100.2,), (199.9,)),
        ((36, 35), (0, 1)): CornerRead((99.9,), (200.0,)),
        ((36, 36), (0, 0)): CornerRead((100.1,), (200.2,)),
    }
    out = resolve_corners(cells, states, reads, [])
    positions = {out[k] for k in reads}
    assert len(positions) == 1
    (px, source) = next(iter(positions))
    assert px == pytest.approx((100.1, 200.0), abs=0.2)
    assert source == "measured"


def test_resolve_corners_never_pools_a_reading_across_a_seam() -> None:
    """The same vertex, now split by a seam on the parallel: the two
    pairs of cells must each keep their *own* voted position, never
    one pooled across the seam."""
    cells = [(35, 35), (35, 36), (36, 35), (36, 36)]
    states: dict[str, EdgeState] = {
        "m36:35": "not_seam",
        "m36:36": "not_seam",
        "p36:35": "seam",
        "p36:36": "seam",
    }
    reads = {
        ((35, 35), (1, 1)): CornerRead((100.0,), (200.0,)),
        ((35, 36), (1, 0)): CornerRead((100.0,), (200.0,)),
        ((36, 35), (0, 1)): CornerRead((140.0,), (200.0,)),
        ((36, 36), (0, 0)): CornerRead((140.0,), (200.0,)),
    }
    out = resolve_corners(cells, states, reads, [])
    south_px, _ = out[((35, 35), (1, 1))]
    north_px, _ = out[((36, 35), (0, 1))]
    assert south_px == pytest.approx((100.0, 200.0))
    assert north_px == pytest.approx((140.0, 200.0))


def test_resolve_corners_splits_a_tied_vertex_by_evidence_into_two_real_sheets() -> (
    None
):
    """U20 correction 5: the real Syria 32m survey's own case (36N
    36E) -- a vertex grouped as one sheet by border label (every
    incident edge `not_seam`, the user's own call) that still carries
    a genuine jog: two cells read one position, the other two read a
    position 40 px away, a clean 2-2 split. Evidence grouping
    (`_evidence_groups`) must split the border group into its own two
    real sub-sheets by this disagreement -- **both** sides now resolve,
    each to its own position, neither pinned to the other's and
    neither discarded (U20 correction 4's own fix only let the winner
    of a tied vote resolve and discarded the loser entirely; U20
    correction 5 gives each of a genuine jog's own two sides its own
    measured corner, "each sheet gets its own position", `plan.md`'s
    dated U20 correction 5 note)."""
    cells = [(35, 35), (35, 36), (36, 35), (36, 36)]
    states: dict[str, EdgeState] = {
        "m36:35": "not_seam",
        "m36:36": "not_seam",
        "p36:35": "not_seam",
        "p36:36": "not_seam",
    }
    reads = {
        ((35, 35), (1, 1)): CornerRead((100.0,), (200.0,)),
        ((35, 36), (1, 0)): CornerRead((100.0,), (200.0,)),
        ((36, 35), (0, 1)): CornerRead((140.0,), (200.0,)),
        ((36, 36), (0, 0)): CornerRead((140.0,), (200.0,)),
    }
    out = resolve_corners(cells, states, reads, [])
    low = {((35, 35), (1, 1)), ((35, 36), (1, 0))}
    high = {((36, 35), (0, 1)), ((36, 36), (0, 0))}
    assert set(out) == low | high
    for key in low:
        assert out[key] == (pytest.approx((100.0, 200.0)), "measured")
    for key in high:
        assert out[key] == (pytest.approx((140.0, 200.0)), "measured")


def test_resolve_corners_excludes_a_lone_member_whose_own_reading_disagrees_with_its_sheet() -> (
    None
):
    """A different real Syria 32m case from the clean 2-2 jog above:
    here only *one* of the four members disagrees with the other
    three, who all agree with each other -- a single bad reading
    (found on the real survey: one cell's own read landed on a nearby
    feature, not the true line), not a second real sheet. Evidence
    grouping splits it out as its own singleton, which U20 correction
    4's own discipline (carried forward unchanged) then excludes
    rather than trusting: it is left out of the result entirely, not
    pinned to the majority's position nor given its own."""
    cells = [(35, 35), (35, 36), (36, 35), (36, 36)]
    states: dict[str, EdgeState] = {
        "m36:35": "not_seam",
        "m36:36": "not_seam",
        "p36:35": "not_seam",
        "p36:36": "not_seam",
    }
    reads = {
        ((35, 35), (1, 1)): CornerRead((100.0,), (200.0,)),
        ((35, 36), (1, 0)): CornerRead((100.0,), (200.0,)),
        ((36, 35), (0, 1)): CornerRead((100.0,), (200.0,)),
        ((36, 36), (0, 0)): CornerRead((140.0,), (200.0,)),
    }
    out = resolve_corners(cells, states, reads, [])
    majority = {((35, 35), (1, 1)), ((35, 36), (1, 0)), ((36, 35), (0, 1))}
    assert set(out) == majority
    for key in majority:
        assert out[key] == (pytest.approx((100.0, 200.0)), "measured")


def test_resolve_corners_falls_back_to_a_click_when_an_axis_is_unread() -> None:
    """One group (cells (35, 35) and (35, 36), joined across the
    non-seam `m36:35`) with no usable reading on one axis (here: `y`
    missing everywhere) falls back whole to the mean of whatever
    `anchor` click(s) landed on that vertex, as `"click"` -- the
    single-click-shared-by-both-sheets case a seam crossing can leave
    (finding 1)."""
    vertex = (36, 36)
    cells = [(35, 35), (35, 36)]
    states: dict[str, EdgeState] = {
        "m36:35": "not_seam",
        "m36:36": "not_seam",
        "p36:35": "not_seam",
        "p36:36": "not_seam",
    }
    assert _sheet_groups(vertex, set(cells), states) == [{(35, 35), (35, 36)}]
    reads = {
        ((35, 35), (1, 1)): CornerRead((100.0,), ()),
        ((35, 36), (1, 0)): CornerRead((100.2,), ()),
    }
    click = _anchor_click("c1", BASE_MODEL, 36, 36)
    out = resolve_corners(cells, states, reads, [click])
    px, source = out[((35, 35), (1, 1))]
    assert source == "click"
    assert px == pytest.approx(BASE_MODEL.latlon_to_px(36.0, 36.0))
    assert out[((35, 36), (1, 0))] == (px, "click")


def test_resolve_corners_leaves_a_corner_out_with_nothing_to_resolve_it() -> None:
    """No reading on either axis and no click at the vertex: the
    corner is left out of the result entirely -- `fit_cells`' own
    intersection fallback (never this function's job to report)."""
    cells = [(35, 35), (36, 36)]
    states: dict[str, EdgeState] = {
        "m36:35": "not_seam",
        "m36:36": "not_seam",
        "p36:35": "not_seam",
        "p36:36": "not_seam",
    }
    reads = {
        ((35, 35), (1, 1)): CornerRead((), ()),
        ((36, 36), (0, 0)): CornerRead((), ()),
    }
    out = resolve_corners(cells, states, reads, [])
    assert ((35, 35), (1, 1)) not in out
    assert ((36, 36), (0, 0)) not in out


# --------------------------------------------------------------------------
# Anchors at seam crossings apply per side (plan "anchors at seam crossings
# must apply per side", `implementation.md` "User session #3" / main loop's
# own correction). A DCS World video game add-on's chart calibration,
# nothing real-world.
# --------------------------------------------------------------------------


def _controls_by_edge(
    controls: list[ChartControl],
) -> dict[str, list[ChartControl]]:
    out: dict[str, list[ChartControl]] = {}
    for c in controls:
        out.setdefault(c.group, []).append(c)
    return out


def test_attribute_anchor_clicks_splits_a_seam_crossing_per_side() -> None:
    """A seam crossing has one position per sheet: cell_w's own sheet
    prints the NE corner at `model_w`'s position, cell_e's own sheet
    10 px over at `model_e`'s. One anchor click per side, each goes
    only to its own cell's side (`_attribute_anchor_clicks`), and the
    resulting fit is good on both sides of the seam."""
    cell_w, cell_e = (35, 35), (35, 36)
    model_w = _model()
    model_e = _model(
        dtx=320.0
    )  # a 10 px jog (_METRES_PER_PX=32.0), the plan's own example size
    seam_edge = "m36:35"  # cell_w's east edge / cell_e's west edge
    states: dict[str, EdgeState] = {
        "p35:35": "not_seam",
        "p36:35": "not_seam",
        "m35:35": "not_seam",
        "p35:36": "not_seam",
        "p36:36": "not_seam",
        "m37:35": "not_seam",
        seam_edge: "seam",
    }
    controls = [
        *_edge_controls(model_w, GridEdge.from_key("p35:35")),
        *_edge_controls(model_w, GridEdge.from_key("p36:35")),
        *_edge_controls(model_w, GridEdge.from_key("m35:35")),
        *_edge_controls(model_w, GridEdge.from_key(seam_edge)),  # cell_w's own line
        *_edge_controls(model_e, GridEdge.from_key("p35:36")),
        *_edge_controls(model_e, GridEdge.from_key("p36:36")),
        *_edge_controls(model_e, GridEdge.from_key("m37:35")),
    ]
    secondary = _edge_controls(model_e, GridEdge.from_key(seam_edge))

    # Direct check: attribution itself, bypassing ownership resolution
    # (tested on its own by `test_fit_cells_seam_cell_uses_own_side`) by
    # supplying it directly -- this test is about the split, not about
    # recovering `owner` from scratch.
    rough_by_key = {
        edge.key: _rough_chord(edge, BASE_MODEL)
        for cell in (cell_w, cell_e)
        for edge in cell_edges(cell)
    }
    anchor_w = _anchor_click("aw", model_w, 36, 36)  # cell_w's own NE corner
    anchor_e = _anchor_click(
        "ae", model_e, 36, 36
    )  # cell_e's own NW corner, 10 px over
    attributed = _attribute_anchor_clicks(
        [cell_w, cell_e],
        [anchor_w, anchor_e],
        states,
        _controls_by_edge(controls),
        _controls_by_edge(secondary),
        {seam_edge: cell_w},
        rough_by_key,
    )
    assert {c.group for c in attributed[cell_w]} == {"click:aw"}
    assert {c.group for c in attributed[cell_e]} == {"click:ae"}

    # End-to-end check: `fit_cells` with both anchors on record is good
    # on both sides of the seam.
    results = fit_cells(
        [cell_w, cell_e],
        states,
        controls,
        secondary,
        [anchor_w, anchor_e],
        BASE_MODEL,
        _METRES_PER_PX,
    )
    assert results[cell_w].verdict == "good", results[cell_w].reason
    assert results[cell_e].verdict == "good", results[cell_e].reason


def test_attribute_anchor_clicks_a_single_anchor_does_not_touch_the_other_sides_cell() -> (
    None
):
    """With only `anchor_w` on record, `cell_e` -- on the other side of
    the same seam crossing -- gets nothing: a wrong anchor must never
    reach a cell it was not measured on."""
    cell_w, cell_e = (35, 35), (35, 36)
    model_w = _model()
    model_e = _model(dtx=320.0)  # a 10 px jog (_METRES_PER_PX=32.0)
    seam_edge = "m36:35"
    states: dict[str, EdgeState] = {
        "p35:35": "not_seam",
        "p36:35": "not_seam",
        "p35:36": "not_seam",
        "p36:36": "not_seam",
        seam_edge: "seam",
    }
    controls = [
        *_edge_controls(model_w, GridEdge.from_key("p36:35")),
        *_edge_controls(model_w, GridEdge.from_key(seam_edge)),
        *_edge_controls(model_e, GridEdge.from_key("p36:36")),
    ]
    secondary = _edge_controls(model_e, GridEdge.from_key(seam_edge))
    rough_by_key = {
        edge.key: _rough_chord(edge, BASE_MODEL)
        for cell in (cell_w, cell_e)
        for edge in cell_edges(cell)
    }
    anchor_w = _anchor_click("aw", model_w, 36, 36)
    attributed = _attribute_anchor_clicks(
        [cell_w, cell_e],
        [anchor_w],
        states,
        _controls_by_edge(controls),
        _controls_by_edge(secondary),
        {seam_edge: cell_w},
        rough_by_key,
    )
    assert {c.group for c in attributed[cell_w]} == {"click:aw"}
    assert attributed[cell_e] == []


def test_attribute_anchor_clicks_reaches_all_four_cells_on_a_non_seam_crossing() -> (
    None
):
    """Away from any seam, an anchor at an interior crossing is shared
    data for all four surrounding cells, same as a non-seam graticule
    edge already is (plan, "anchors at seam crossings must apply per
    side": "On a non-seam crossing all four cells normally accept
    it")."""
    model = _model()
    cells = [(35, 35), (35, 36), (36, 35), (36, 36)]
    states: dict[str, EdgeState] = {
        "p36:35": "not_seam",
        "m36:35": "not_seam",
        "p36:36": "not_seam",
        "m36:36": "not_seam",
    }
    controls = [
        *_edge_controls(model, GridEdge.from_key("p36:35")),
        *_edge_controls(model, GridEdge.from_key("m36:35")),
        *_edge_controls(model, GridEdge.from_key("p36:36")),
        *_edge_controls(model, GridEdge.from_key("m36:36")),
    ]
    rough_by_key = {
        edge.key: _rough_chord(edge, BASE_MODEL)
        for cell in cells
        for edge in cell_edges(cell)
    }
    anchor = _anchor_click("a1", model, 36, 36)
    attributed = _attribute_anchor_clicks(
        cells, [anchor], states, _controls_by_edge(controls), {}, {}, rough_by_key
    )
    for cell in cells:
        assert {c.group for c in attributed[cell]} == {"click:a1"}, cell


def test_attribute_anchor_clicks_accepts_a_missing_side_cells_own_request() -> None:
    """A cell with no measured line on either side of a corner -- the
    very reason it would have requested a click there -- accepts an
    anchor at that corner unconditionally: there is nothing to check it
    against (plan, "If no adjacent cell has measured lines there ...
    accept it for the cells that requested it")."""
    cell = (35, 35)
    model = _model()
    rough_by_key = {
        edge.key: _rough_chord(edge, BASE_MODEL) for edge in cell_edges(cell)
    }
    anchor = _anchor_click("a1", model, 36, 36)  # the NE corner
    attributed = _attribute_anchor_clicks(
        [cell], [anchor], {}, {}, {}, {}, rough_by_key
    )
    assert {c.group for c in attributed[cell]} == {"click:a1"}


def test_requested_click_labels_the_sheet_side_at_a_seam_crossing() -> None:
    """A requested click at a seam crossing names which sheet this cell
    is on (plan, "Requests per side"), since the crossing has two
    positions and an unlabelled click cannot say which one to tap."""
    cell = (35, 35)
    states: dict[str, EdgeState] = {"m36:35": "seam"}  # the cell's own east side
    rc = _requested_click_for_cell(cell, ["east"], states)
    assert rc.label == "click 35N 36E (west)"

    states_south: dict[str, EdgeState] = {"p35:35": "seam"}  # the cell's own south side
    rc_south = _requested_click_for_cell(cell, ["south"], states_south)
    assert rc_south.label == "click 35N 35E (north sheet)"


def test_requested_click_has_no_side_label_away_from_a_seam() -> None:
    """Away from any seam, the label is the bare lat/lon, unchanged
    from before this feature."""
    cell = (35, 35)
    rc = _requested_click_for_cell(cell, [], {})
    assert rc.label == "click 35N 35E"


# --------------------------------------------------------------------------
# A cell's corners are the intersection of its own two adjoining sides, not
# either side's own extrapolated endpoint (U20 correction 2, main loop,
# 2026-12-11). A DCS World video game add-on's chart calibration, nothing
# real-world.
# --------------------------------------------------------------------------


def test_line_intersection_recovers_the_crossing_of_two_known_lines() -> None:
    """A direct, hand-computed check of `_line_intersection` itself: two
    non-parallel lines given by arbitrary point pairs, crossing at a
    known point."""
    # y = x, through (0, 0) and (10, 10).
    # y = -x + 10, through (0, 10) and (10, 0). They cross at (5, 5).
    got = _line_intersection((0.0, 0.0), (10.0, 10.0), (0.0, 10.0), (10.0, 0.0))
    assert got is not None
    assert math.hypot(got[0] - 5.0, got[1] - 5.0) < 1e-9


def test_line_intersection_is_none_for_parallel_lines() -> None:
    got = _line_intersection((0.0, 0.0), (10.0, 0.0), (0.0, 5.0), (10.0, 5.0))
    assert got is None


def test_cell_corners_recovers_the_shared_corner_even_when_each_sides_own_extrapolation_disagrees() -> (
    None
):
    """The real bug this fixes (`implementation.md`, "User session #3"
    / main loop's own correction): a side's own chord, extrapolated
    along its own length out to where its samples stopped short of the
    true crossing, disagrees with where the true crossing actually is.
    Built here as a clean, deterministic case -- `south`'s own reported
    corner is 40 px from the truth along `south`'s own direction,
    `west`'s is 25 px off along `west`'s -- but both `a_px`/`b_px` pairs
    still lie exactly on their own true (if rotated, non-axis-aligned)
    line, so the geometric intersection of the two lines recovers the
    true corner exactly, even though *neither* side's own reported
    corner is anywhere near it."""
    true_sw = (100.0, 200.0)
    south_dir = (1.0, 0.05)  # mostly east-west, slightly rotated
    west_dir = (0.03, -1.0)  # mostly north-south, slightly rotated

    def along(
        origin: tuple[float, float], d: tuple[float, float], t: float
    ) -> tuple[float, float]:
        return origin[0] + d[0] * t, origin[1] + d[1] * t

    # `_SIDE_ENDS["south"] == ((0, 0), (0, 1))`: a_px is the SW corner.
    south = EdgeCurve(
        along(true_sw, south_dir, 40.0), along(true_sw, south_dir, 140.0), 0.0, 5
    )
    # `_SIDE_ENDS["west"] == ((1, 0), (0, 0))`: b_px is the SW corner.
    west = EdgeCurve(
        along(true_sw, west_dir, -75.0), along(true_sw, west_dir, -25.0), 0.0, 5
    )
    north = EdgeCurve((0.0, 0.0), (0.0, 0.0), 0.0, 0)  # irrelevant to the SW corner
    east = EdgeCurve((0.0, 0.0), (0.0, 0.0), 0.0, 0)
    curves: dict[Side, EdgeCurve] = {
        "south": south,
        "east": east,
        "north": north,
        "west": west,
    }

    # Each side's own naive corner (what the pre-fix design used
    # directly) is nowhere near the truth -- the whole point.
    assert math.hypot(south.a_px[0] - true_sw[0], south.a_px[1] - true_sw[1]) > 35.0
    assert math.hypot(west.b_px[0] - true_sw[0], west.b_px[1] - true_sw[1]) > 20.0

    corners = _cell_corners((40, 40), curves)
    got = corners[(0, 0)]
    assert math.hypot(got[0] - true_sw[0], got[1] - true_sw[1]) < 1e-6


def test_cell_corners_falls_back_to_the_one_available_sides_own_endpoint() -> None:
    """When only one of a corner's two sides has real data, there is
    nothing to intersect with -- the corner is that one side's own
    endpoint, unchanged from before this fix. `south.a_px` and
    `west.b_px` (the SW corner, per `_SIDE_ENDS`, as each side reports
    it) are deliberately different points, so a fallback to the wrong
    one is distinguishable from the right one."""
    south = EdgeCurve((0.0, 100.0), (100.0, 100.0), 0.0, 5)  # real
    west = EdgeCurve((0.0, 0.0), (0.0, 999.0), 0.0, 0)  # no data, a different SW guess
    north = EdgeCurve((0.0, 0.0), (0.0, 0.0), 0.0, 0)
    east = EdgeCurve((0.0, 0.0), (0.0, 0.0), 0.0, 0)
    curves: dict[Side, EdgeCurve] = {
        "south": south,
        "east": east,
        "north": north,
        "west": west,
    }
    corners = _cell_corners((40, 40), curves)
    assert corners[(0, 0)] == south.a_px
    assert corners[(0, 0)] != west.b_px


# --- build_runtime_pieces (Stage 2.5, U20) --------------------------------


def _flat_cell_model(
    cell: Cell, origin_px: tuple[float, float], scale_u: float, scale_v: float
) -> CellModel:
    """A cell whose Coons patch is exactly planar (every side's own
    `bow` is 0): `px = origin + scale_u*u + scale_v*v` for `u`/`v` in
    `[0, 1]`. A degree-1 `build_runtime_pieces` fit should reproduce
    this one to float precision, which is what isolates "the fit
    converges" from "the fit happens to be within the 5 m bar" in the
    tests below."""
    sw = origin_px
    se = (origin_px[0] + scale_u, origin_px[1])
    nw = (origin_px[0], origin_px[1] + scale_v)
    ne = (origin_px[0] + scale_u, origin_px[1] + scale_v)
    south = EdgeCurve(sw, se, 0.0, 5)
    north = EdgeCurve(nw, ne, 0.0, 5)
    west = EdgeCurve(nw, sw, 0.0, 5)
    east = EdgeCurve(ne, se, 0.0, 5)
    return CellModel(cell, south, east, north, west)


def _xz(lat: float, lon: float) -> tuple[float, float]:
    """A synthetic, injected `latlon_to_xz` stand-in -- `build_runtime_
    pieces` never imports `dcs_coords` itself (plan, "Affected
    Modules"), so a test never needs a real projection either."""
    return lon * 100_000.0, lat * 100_000.0


def _cell_result(
    cell: Cell, model: CellModel | None, verdict: str = "good", n_sides: int = 4
) -> CellFitResult:
    return CellFitResult(
        cell=cell,
        model=model,
        n_sides=n_sides,
        held_out=ResidualStats(4, 1.0, 1.0, 1.0),
        check_errors=(),
        verdict=verdict,  # type: ignore[arg-type]
        reason="test",
        requested_click=None,
    )


def _minimal_fit_doc(
    pieces: Sequence[dict[str, Any]],
) -> dict[str, object]:
    return {
        "terrain": "Syria",
        "tier": "32m",
        "fit_id": "test-fit",
        "source": "test",
        "confidence": "provisional",
        "dcs_version": "2.9.32",
        "accept_median_m": 100.0,
        "accept_max_m": 200.0,
        "pieces": list(pieces),
    }


def test_build_runtime_pieces_flat_cell_has_near_zero_approximation_error() -> None:
    model = _flat_cell_model((35, 36), (100.0, 200.0), 1000.0, -800.0)
    results = {(35, 36): _cell_result((35, 36), model)}
    pieces, skipped = build_runtime_pieces(results, _xz, metres_per_px=50.0)
    assert skipped == ()
    assert len(pieces) == 1
    piece = pieces[0]
    assert piece["kind"] == "poly"
    assert piece["cell"] == [35, 36]
    assert piece["flagged"] is False
    assert piece["approx_error_m"] < 0.01  # exactly planar: degree 1 is exact

    fit = parse_fit(_minimal_fit_doc(pieces))
    # A point off the 7x7 dense-sample grid -- proves the fit
    # generalises across the cell, not just interpolating its own
    # training points.
    lat, lon = 35.37, 36.62
    got = fit.xz_to_px(*_xz(lat, lon))
    assert got is not None
    assert got == pytest.approx(model.predict_px(lat, lon), abs=0.5)


def test_build_runtime_pieces_region_is_the_cells_own_four_corners_in_order() -> None:
    model = _flat_cell_model((35, 36), (100.0, 200.0), 1000.0, -800.0)
    results = {(35, 36): _cell_result((35, 36), model)}
    pieces, _skipped = build_runtime_pieces(results, _xz, metres_per_px=50.0)
    assert pieces[0]["region"] == [
        list(_xz(35, 36)),
        list(_xz(35, 37)),
        list(_xz(36, 37)),
        list(_xz(36, 36)),
    ]


def test_build_runtime_pieces_borrows_a_neighbours_model_when_cell_has_none() -> None:
    model = _flat_cell_model((35, 36), (100.0, 200.0), 1000.0, -800.0)
    results = {
        (35, 36): _cell_result((35, 36), model),
        (35, 37): _cell_result((35, 37), None, verdict="needs_click", n_sides=1),
    }
    pieces, skipped = build_runtime_pieces(results, _xz, metres_per_px=50.0)
    assert skipped == ()
    by_cell = {tuple(p["cell"]): p for p in pieces}
    assert set(by_cell) == {(35, 36), (35, 37)}
    borrowed = by_cell[(35, 37)]
    assert borrowed["flagged"] is True
    assert "borrowed from cell (35, 36)" in borrowed["note"]


def test_build_runtime_pieces_skips_a_cell_with_no_model_and_no_borrowable_neighbour() -> (
    None
):
    results = {(35, 36): _cell_result((35, 36), None, verdict="needs_click", n_sides=1)}
    pieces, skipped = build_runtime_pieces(results, _xz, metres_per_px=50.0)
    assert pieces == ()
    assert skipped == (SkippedCell((35, 36), "no_model"),)


def test_build_runtime_pieces_uses_a_cells_own_model_even_when_verdict_is_not_good() -> (
    None
):
    model = _flat_cell_model((35, 36), (100.0, 200.0), 1000.0, -800.0)
    results = {(35, 36): _cell_result((35, 36), model, verdict="needs_click")}
    pieces, skipped = build_runtime_pieces(results, _xz, metres_per_px=50.0)
    assert skipped == ()
    assert len(pieces) == 1
    assert pieces[0]["flagged"] is True
    assert "verdict needs_click" in pieces[0]["note"]


def test_build_runtime_pieces_rejects_non_positive_metres_per_px() -> None:
    with pytest.raises(ValueError):
        build_runtime_pieces({}, _xz, metres_per_px=0.0)


def test_build_runtime_pieces_adjacent_cells_share_one_seam_through_chartfit() -> None:
    # Two cells tiled edge to edge in chart px, matching their shared
    # lon=37 seam in DCS x/z too -- feeding real `build_runtime_pieces`
    # output through `chartfit.parse_fit` is what a hand-built
    # `PolyPiece` fixture (`test_chartfit.py`) cannot exercise: whether
    # this function's own region/degree bookkeeping, not just
    # `ChartFit`'s ordering, keeps a boundary point resolvable.
    model_a = _flat_cell_model((35, 36), (100.0, 200.0), 1000.0, -800.0)
    model_b = _flat_cell_model((35, 37), (1100.0, 200.0), 1000.0, -800.0)
    results = {
        (35, 36): _cell_result((35, 36), model_a),
        (35, 37): _cell_result((35, 37), model_b),
    }
    pieces, skipped = build_runtime_pieces(results, _xz, metres_per_px=50.0)
    assert skipped == ()
    fit = parse_fit(_minimal_fit_doc(pieces))
    got = fit.xz_to_px(*_xz(35.5, 37.0))  # exactly on the shared seam
    assert got is not None
