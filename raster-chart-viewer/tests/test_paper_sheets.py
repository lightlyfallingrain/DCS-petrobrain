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
    fit_edge_curve,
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
    return ProjectionModel(
        "tmerc", shape, m11=3000.0, m12=0.0, m21=0.0, m22=-3000.0, tx=dtx, ty=dty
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


def _bilinear_warp_px(
    u: float,
    v: float,
    coeffs: tuple[float, float, float, float, float, float, float, float],
) -> tuple[float, float]:
    """`(dx, dy)` of a bilinear-in-`(u, v)` offset field -- a smooth
    per-cell warp (plan, "Cell model") exactly representable by a Coons
    patch built from its own four (linear) boundary curves."""
    dx0, dxu, dxv, dxuv, dy0, dyu, dyv, dyuv = coeffs
    return (
        dx0 + dxu * u + dxv * v + dxuv * u * v,
        dy0 + dyu * u + dyv * v + dyuv * u * v,
    )


def _bilinear_curves(
    cell: tuple[int, int],
    coeffs: tuple[float, float, float, float, float, float, float, float],
) -> dict[Side, EdgeCurve]:
    """`south`/`east`/`north`/`west` `EdgeCurve`s fit from exact samples
    of a bilinear-in-`(u, v)` offset field over `cell`."""
    lat0, lon0 = cell
    south, east, north, west = cell_edges(cell)
    curves: dict[Side, EdgeCurve] = {}
    sides_and_edges: tuple[tuple[Side, GridEdge], ...] = (
        ("south", south),
        ("east", east),
        ("north", north),
        ("west", west),
    )
    for side, edge in sides_and_edges:
        samples = []
        for i in range(6):
            t = i / 5.0
            lat, lon = edge.latlon_at(t)
            dx, dy = _bilinear_warp_px(lon - lon0, lat - lat0, coeffs)
            samples.append((t, dx, dy))
        curve = fit_edge_curve(samples)
        assert curve is not None
        curves[side] = curve
    return curves


def test_coons_patch_recovers_a_bilinear_warp_in_the_interior_to_lt_1px() -> None:
    """Four boundary curves fit from a bilinear offset field reproduce
    that field at interior points to well under 1 px (plan, "Cell
    model": exact on the measured lines; "Check"'s own bar is 50-150 m,
    i.e. 1.5-4.5 px at this chart's 32 m/px -- this is tighter still,
    since nothing here is held out). Verified non-tautological: with
    the Coons patch's own bilinear correction term removed, this fails
    by tens of px at the interior point (manual check, reverted; see
    `implementation.md`)."""
    cell = (40, 40)
    coeffs = (12.0, 30.0, -18.0, 9.0, -7.0, 14.0, 22.0, -11.0)
    curves = _bilinear_curves(cell, coeffs)
    model = CellModel(
        cell, curves["south"], curves["east"], curves["north"], curves["west"]
    )
    for u, v in ((0.3, 0.7), (0.5, 0.5), (0.85, 0.1)):
        got = model.offset_at(u, v)
        want = _bilinear_warp_px(u, v, coeffs)
        assert math.hypot(got[0] - want[0], got[1] - want[1]) < 1e-6


def test_predict_side_reads_each_perpendiculars_own_t_correctly() -> None:
    """`_predict_side`'s ruled-surface estimate for a side must read
    its perpendiculars' own parameter at *that side's* shared corners,
    not a shared formula applied the same way to every side
    (`_RULED_SURFACE_PARAMS`'s own comment: a shared formula got
    west/east wrong on the first attempt). For a bilinear warp, each
    side's exact ruled-surface prediction from its two perpendiculars
    must reproduce that side's own measured curve -- this is the
    "Check" cross-validation's own mechanism (plan, "Check": "predict
    each side from the other three"), so it is also this test's non-
    tautology check: with `west`'s and `east`'s own entries in
    `_RULED_SURFACE_PARAMS` swapped back to the broken shared-formula
    values, this fails (manual check, reverted)."""
    cell = (40, 40)
    coeffs = (12.0, 30.0, -18.0, 9.0, -7.0, 14.0, 22.0, -11.0)
    curves = _bilinear_curves(cell, coeffs)
    for side in ("south", "east", "north", "west"):
        predicted = _predict_side(side, curves)
        for t in (0.0, 0.25, 0.6, 1.0):
            got = predicted.offset_at(t)
            want = curves[side].offset_at(t)
            assert math.hypot(got[0] - want[0], got[1] - want[1]) < 1e-6


def test_fit_cells_seam_cell_uses_own_side() -> None:
    """Two adjacent cells share a jogged seam (plan, "Seams": "each cell
    uses its own sheet's side of the line") -- the measured ("primary")
    line is cell_w's own, the doubled ("secondary") line is cell_e's;
    ownership must resolve from each cell's own *other three edges*
    (the fix for Stage 2.4's real-run failure, `implementation.md`:
    comparing whole merged sheets could not discriminate; a single
    cell's own data can). Each cell's recovered model must reproduce
    its *own* truth, never the neighbour's."""
    # Close to the TM model's own central meridian (`shape=36`, the
    # longitude of origin, `chartfit_solve.ProjectionModel`): far from
    # it, `_edge_sample`'s px<->latlon round trip (needed to
    # parameterise a sample along its edge) picks up hundreds of px of
    # projection curvature, swamping the jog this test is about --
    # found when (60, 60)/(60, 61) left ownership unresolved even after
    # the `_fit_with_extra` seeding fix above, for a reason that turned
    # out to be geometry, not ownership logic.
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

    def _truth_px(
        model: ProjectionModel, lat: float, lon: float
    ) -> tuple[float, float]:
        return model.latlon_to_px(lat, lon)

    wx, wy = w.model.predict_px(BASE_MODEL, 35.4, 35.6)
    tx, ty = _truth_px(model_w, 35.4, 35.6)
    assert math.hypot(wx - tx, wy - ty) < 1.0
    # cell_e's own edges sit up to a degree from `shape`, so its curves
    # carry a little of the same t-recovery drift as the seam samples
    # (see the comment above): not sub-pixel, so the meaningful check
    # is "closer to its own truth than to cell_w's", not an absolute
    # bound.
    ex, ey = e.model.predict_px(BASE_MODEL, 35.4, 36.6)
    tx2, ty2 = _truth_px(model_e, 35.4, 36.6)
    tx2_w, ty2_w = _truth_px(model_w, 35.4, 36.6)
    d_own = math.hypot(ex - tx2, ey - ty2)
    d_other = math.hypot(ex - tx2_w, ey - ty2_w)
    assert d_own < d_other


def test_fit_cells_exactly_three_sides_synthesises_the_fourth_by_ruled_surface() -> (
    None
):
    """A cell with exactly three of its four sides measured (plan,
    "Missing sides": `MIN_USABLE_SIDES`) builds its model anyway, the
    fourth synthesised by `_predict_side`'s ruled surface from its two
    present perpendiculars -- the only path through `fit_cells` that
    exercises synthesis itself (`test_fit_cells_missing_side_...`
    above fills its missing sides with anchors instead, never leaving
    a side `None` for `fit_cells` to synthesise). Non-tautological:
    this is the same `_predict_side` call
    `test_predict_side_reads_each_perpendiculars_own_t_correctly`
    already proves wrong under the broken argument order."""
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
    # Close to `shape=36` (see `test_fit_cells_seam_cell_uses_own_side`'s
    # own note on this) -- a real, nonzero jog here (rather than
    # `model_c == BASE_MODEL`) would need to stay small, since the one
    # real edge curve with two samples (`south`) showed the same t-
    # recovery drift at a 900 m jog that the seam test's comment
    # explains, large enough on its own to read `bad`.
    cell = (35, 36)
    model_c = _model()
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
