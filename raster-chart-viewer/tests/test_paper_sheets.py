"""Paper-sheet assembly from per-edge seam signs (plan "Stage 2, revised
(U10/U11)", "The sheet map"). Pure logic on synthetic edges -- a DCS World
video game add-on's chart calibration, nothing real-world."""

from __future__ import annotations

import math

import pytest

from raster_chart_viewer.chartfit_solve import (
    ChartControl,
    ProjectionModel,
)
from raster_chart_viewer.paper_sheets import (
    CellModel,
    EdgeCurve,
    EdgeState,
    GridEdge,
    LineKind,
    SeamSigns,
    Side,
    TintStep,
    _predict_side,
    assemble_sheets,
    cell_edges,
    classify_edge,
    doubled_sign,
    edge_between,
    effective_state,
    fit_cells,
    jog_sign,
    overrides_from_clicks,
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
