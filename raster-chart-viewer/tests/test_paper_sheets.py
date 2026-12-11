"""Paper-sheet assembly from per-edge seam signs (plan "Stage 2, revised
(U10/U11)", "The sheet map"). Pure logic on synthetic edges -- a DCS World
video game add-on's chart calibration, nothing real-world."""

from __future__ import annotations

import math

import pytest

from raster_chart_viewer.chartfit_solve import (
    ChartControl,
    ProjectionModel,
    control_error_m,
)
from raster_chart_viewer.paper_sheets import (
    EdgeState,
    GridEdge,
    PaperSheet,
    SeamSigns,
    TintStep,
    assemble_sheets,
    cell_edges,
    classify_edge,
    doubled_sign,
    edge_between,
    effective_state,
    fit_sheets,
    jog_sign,
    overrides_from_clicks,
    resolve_ownership,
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
# Stage 2.4: the per-sheet fit, ownership and verdicts. Synthetic
# `ChartControl`s built directly from a known `ProjectionModel`, not
# through the Pillow localiser -- the same style `test_chartfit_solve.py`
# already uses for pure fit-math coverage. A DCS World video game add-on's
# chart calibration, nothing real-world.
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

# Two 2x2-degree sheets side by side, sharing the m36 meridian as their
# seam -- P01 west of it (lon 34-36), P02 east (lon 36-38).
SHEET_P01 = PaperSheet("P01", ((34, 34), (34, 35), (35, 34), (35, 35)), True, False)
SHEET_P02 = PaperSheet("P02", ((34, 36), (34, 37), (35, 36), (35, 37)), True, False)

_P01_OWN_EDGES = (
    "m35:34",
    "m35:35",
    "p35:34",
    "p35:35",  # interior
    "m34:34",
    "m34:35",
    "p34:34",
    "p34:35",
    "p36:34",
    "p36:35",  # outer
)
_P02_OWN_EDGES = (
    "m37:34",
    "m37:35",
    "p35:36",
    "p35:37",  # interior
    "m38:34",
    "m38:35",
    "p34:36",
    "p34:37",
    "p36:36",
    "p36:37",  # outer
)
_SEAM_EDGES = ("m36:34", "m36:35")


def _two_sheet_states(seam_state: EdgeState = "seam") -> dict[str, EdgeState]:
    states: dict[str, EdgeState] = {
        key: "not_seam" for key in (*_P01_OWN_EDGES, *_P02_OWN_EDGES)
    }
    for key in _SEAM_EDGES:
        states[key] = seam_state
    return states


def _two_sheet_controls(
    model_a: ProjectionModel, model_b: ProjectionModel
) -> list[ChartControl]:
    """P01's own graticule from `model_a`, P02's from `model_b`, and the
    shared seam's neatline printed only on P02's paper -- "only one of
    the two sheets' neatlines is visible" (plan)."""
    controls = []
    for key in _P01_OWN_EDGES:
        controls += _edge_controls(model_a, GridEdge.from_key(key))
    for key in _P02_OWN_EDGES:
        controls += _edge_controls(model_b, GridEdge.from_key(key))
    for key in _SEAM_EDGES:
        controls += _edge_controls(model_b, GridEdge.from_key(key))
    return controls


def test_resolve_ownership_assigns_the_seam_to_its_true_owner() -> None:
    model_a = _model()
    model_b = _model(dtx=400.0, dty=250.0)  # a real jog, not chance alignment
    states = _two_sheet_states()
    controls = _two_sheet_controls(model_a, model_b)
    by_edge: dict[str, list[ChartControl]] = {}
    for c in controls:
        by_edge.setdefault(c.group, []).append(c)
    interior = {
        "P01": [c for k in _P01_OWN_EDGES for c in by_edge.get(k, [])],
        "P02": [c for k in _P02_OWN_EDGES for c in by_edge.get(k, [])],
    }
    owner = resolve_ownership(
        [SHEET_P01, SHEET_P02], states, by_edge, interior, BASE_MODEL
    )
    assert owner["m36:34"] == "P02"
    assert owner["m36:35"] == "P02"


def test_fit_sheets_recovers_each_sheets_affine_to_within_1m() -> None:
    """Every affine is recovered to within 1 m on the ground, and
    ownership is correct (plan, Stage 2.4 checks) -- checked here by
    comparing each sheet's recovered model against the *other* model's
    own truth at points away from the fit's own training samples."""
    model_a = _model()
    model_b = _model(dtx=400.0, dty=250.0)
    states = _two_sheet_states()
    controls = _two_sheet_controls(model_a, model_b)
    fit_set = fit_sheets([SHEET_P01, SHEET_P02], states, controls, [], BASE_MODEL)
    a, b = fit_set.by_id["P01"], fit_set.by_id["P02"]
    assert a.verdict == "good", a.reason
    assert b.verdict == "good", b.reason
    assert a.model is not None and b.model is not None

    def _truth(model: ProjectionModel, lat: float, lon: float) -> ChartControl:
        return ChartControl(
            px=model.latlon_to_px(lat, lon), kind="point", value=lat, value2=lon
        )

    for lat, lon in ((34.3, 34.7), (35.6, 35.2), (34.9, 35.1)):
        assert control_error_m(a.model, _truth(model_a, lat, lon)) < 1.0
    for lat, lon in ((34.3, 36.7), (35.6, 37.2), (34.9, 37.9)):
        assert control_error_m(b.model, _truth(model_b, lat, lon)) < 1.0


def test_fit_sheets_needs_a_click_then_turns_good_after_a_synthetic_anchor() -> None:
    """A sheet stripped of its neatlines -- only one interior line, no
    usable boundary data at all -- reads `needs_click`; one synthetic
    anchor crossing is enough to turn it `good` (plan, Stage 2.4 checks)."""
    sheet = PaperSheet("P03", ((40, 40), (40, 41)), True, False)
    model_c = _model(dtx=1200.0, dty=-300.0)
    states: dict[str, EdgeState] = {
        "m41:40": "not_seam",  # the sheet's one interior meridian
        "m40:40": "no_data",
        "m42:40": "no_data",
        "p40:40": "no_data",
        "p40:41": "no_data",
        "p41:40": "no_data",
        "p41:41": "no_data",
    }
    controls = _edge_controls(model_c, GridEdge.from_key("m41:40"))  # 5 samples

    before = fit_sheets([sheet], states, controls, [], BASE_MODEL)
    result = before.by_id["P03"]
    assert result.verdict == "needs_click", result.reason
    assert result.requested_click is not None

    anchor = _anchor_click("a1", model_c, 40, 41)
    after = fit_sheets([sheet], states, controls, [anchor], BASE_MODEL)
    assert after.by_id["P03"].verdict == "good", after.by_id["P03"].reason


def test_fit_sheets_a_wrong_seam_reads_bad() -> None:
    """A deliberately wrong seam -- one of a sheet's own two interior
    lines corrupted by a large, consistent offset, as if it had been
    mis-surveyed -- reads `bad` (plan, Stage 2.4 checks)."""
    sheet = PaperSheet("P04", ((50, 50), (50, 51), (51, 50), (51, 51)), True, False)
    model_d = _model(dtx=-800.0, dty=600.0)
    states: dict[str, EdgeState] = {
        "m51:50": "not_seam",
        "m51:51": "not_seam",
        "p51:50": "seam",  # the "deliberately wrong seam"
        "p51:51": "seam",
        "m50:50": "no_data",
        "m50:51": "no_data",
        "m52:50": "no_data",
        "m52:51": "no_data",
        "p50:50": "no_data",
        "p50:51": "no_data",
        "p52:50": "no_data",
        "p52:51": "no_data",
    }
    clean = [
        *_edge_controls(model_d, GridEdge.from_key("m51:50"), n=4),
        *_edge_controls(model_d, GridEdge.from_key("m51:51"), n=4),
    ]
    corrupted_model = _model(dtx=model_d.tx + 300.0, dty=model_d.ty - 300.0)
    wrong = [
        *_edge_controls(corrupted_model, GridEdge.from_key("p51:50"), n=4),
        *_edge_controls(corrupted_model, GridEdge.from_key("p51:51"), n=4),
    ]
    controls = clean + wrong
    fit_set = fit_sheets([sheet], states, controls, [], BASE_MODEL)
    result = fit_set.by_id["P04"]
    assert result.verdict == "bad", result.reason
