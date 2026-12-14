"""The graticule localiser on synthetic charts drawn with Pillow (plan
"Stage 2, revised (U10/U11)", Stage 2.1): line position to half a pixel,
a jog injected at a crossing found, no seam reported on a continuous line,
the doubled-line and tint signs, and the seed file's validation. No DCS
data: this is a DCS World video game add-on's chart calibration, tested on
drawn images only."""

from __future__ import annotations

import math
from typing import cast

import chartlines as cl
import pytest
from PIL import Image, ImageDraw

from raster_chart_viewer.calibration import parse_results
from raster_chart_viewer.chartfit_solve import ProjectionModel, initial_projection_model
from raster_chart_viewer.paper_sheets import (
    Cell,
    CellFitResult,
    CellModel,
    EdgeCurve,
    GridEdge,
    Override,
    ResidualStats,
)

SIZE = 1400
#: One synthetic degree in px, and the crossing (36N, 36E) at the centre.
DEG_PX = 600.0
CENTRE = 700.0
SUPER = 8  # supersampling for sub-pixel line positions


def predict(lat: float, lon: float) -> tuple[float, float]:
    return CENTRE + (lon - 36.0) * DEG_PX, CENTRE - (lat - 36.0) * DEG_PX


def _render(
    draw_fn: object,
    background: tuple[int, int, int] = (235, 230, 215),
) -> Image.Image:
    """Draw at `SUPER`x in chart px * SUPER, then box-downsample: a line
    edge at a fractional chart px is anti-aliased the way a scan is."""
    big = Image.new("RGB", (SIZE * SUPER, SIZE * SUPER), background)
    draw_fn(ImageDraw.Draw(big))  # type: ignore[operator]
    return big.resize((SIZE, SIZE), Image.Resampling.BOX)


def _vline(
    d: ImageDraw.ImageDraw, x: float, y0: float, y1: float, w: float = 2.0
) -> None:
    """A vertical line centred on chart x (pixel i spans [i, i+1))."""
    d.rectangle(
        (
            round((x - w / 2) * SUPER),
            round(y0 * SUPER),
            round((x + w / 2) * SUPER) - 1,
            round(y1 * SUPER) - 1,
        ),
        fill=(20, 20, 20),
    )


def _hline(
    d: ImageDraw.ImageDraw, y: float, x0: float, x1: float, w: float = 2.0
) -> None:
    d.rectangle(
        (
            round(x0 * SUPER),
            round((y - w / 2) * SUPER),
            round(x1 * SUPER) - 1,
            round((y + w / 2) * SUPER) - 1,
        ),
        fill=(20, 20, 20),
    )


@pytest.mark.parametrize("x", [500.0, 500.3, 500.5, 500.8, 501.25])
def test_localise_finds_a_vertical_line_to_half_a_pixel(x: float) -> None:
    img = _render(lambda d: _vline(d, x, 0, SIZE))
    src = cl.ImagePixelSource(img)
    # Drawn southward: the normal points east (+x).
    p0, p1 = (497.0, 300.0), (497.0, 500.0)
    prof = cl.localise(src, "black", p0, p1, 0.0, 10)
    assert prof.accepted, prof.reason
    assert abs(p0[0] + prof.offset - x) <= 0.5


@pytest.mark.parametrize("y", [700.0, 700.4, 701.7])
def test_localise_finds_a_horizontal_line_to_half_a_pixel(y: float) -> None:
    img = _render(lambda d: _hline(d, y, 0, SIZE))
    src = cl.ImagePixelSource(img)
    # Drawn eastward: the normal points north (-y).
    p0, p1 = (300.0, 703.0), (500.0, 703.0)
    prof = cl.localise(src, "black", p0, p1, 0.0, 10)
    assert prof.accepted, prof.reason
    assert abs(p0[1] - prof.offset - y) <= 0.5


def test_localise_rejects_a_blank_strip() -> None:
    src = cl.ImagePixelSource(_render(lambda d: None))
    prof = cl.localise(src, "black", (500.0, 300.0), (500.0, 500.0), 0.0, 10)
    assert not prof.accepted


def _graticule(
    meridian_south_shift: float = 0.0, parallel_east_shift: float = 0.0
) -> Image.Image:
    """The 36N parallel and 36E meridian through the centre; optionally
    the meridian south of the crossing and/or the parallel east of it
    printed shifted (a sheet seam)."""

    def draw(d: ImageDraw.ImageDraw) -> None:
        _vline(d, CENTRE, 0, CENTRE)
        _vline(d, CENTRE + meridian_south_shift, CENTRE, SIZE)
        _hline(d, CENTRE, 0, CENTRE)
        _hline(d, CENTRE + parallel_east_shift, CENTRE, SIZE)

    return _render(draw)


EDGES = (
    GridEdge("meridian", 36, 36),  # north of the crossing
    GridEdge("meridian", 36, 35),  # south
    GridEdge("parallel", 36, 35),  # west
    GridEdge("parallel", 36, 36),  # east
)


def _jog(img: Image.Image) -> cl.CrossingJog:
    src = cl.ImagePixelSource(img)
    ends = {}
    for edge in EDGES:
        samples = cl.survey_edge(src, edge, predict, 20, with_sides=False)
        assert any(s.profile.accepted for s in samples), edge.key
        ends[edge.key] = cl.edge_ends(src, samples)
    return cl.crossing_jogs(ends, 36, 36)


def test_continuous_lines_show_no_jog() -> None:
    jog = _jog(_graticule())
    assert jog.meridian_px is not None and jog.parallel_px is not None
    assert abs(jog.meridian_px) < 1.0
    assert abs(jog.parallel_px) < 1.0
    assert jog.measured_ends == 4


@pytest.mark.parametrize("shift", [4.5, 6.0, -9.0, 15.0])
def test_a_meridian_jog_at_the_crossing_is_measured(shift: float) -> None:
    jog = _jog(_graticule(meridian_south_shift=shift))
    assert jog.meridian_px is not None
    assert jog.meridian_px == pytest.approx(shift, abs=1.0)
    assert jog.parallel_px is not None and abs(jog.parallel_px) < 1.0


def test_a_parallel_jog_at_the_crossing_is_measured() -> None:
    jog = _jog(_graticule(parallel_east_shift=-7.0))
    assert jog.parallel_px == pytest.approx(-7.0, abs=1.0)
    assert jog.meridian_px is not None and abs(jog.meridian_px) < 1.0


def test_a_doubled_line_is_seen_as_doubled() -> None:
    def draw(d: ImageDraw.ImageDraw) -> None:
        _vline(d, 500.0, 0, SIZE)
        _vline(d, 509.0, 0, SIZE)  # the neighbour sheet's neatline

    src = cl.ImagePixelSource(_render(draw))
    edge = GridEdge("meridian", 36, 35)
    samples = cl.survey_edge(
        src,
        edge,
        lambda lat, lon: (500.0, CENTRE - (lat - 36.0) * DEG_PX),
        20,
        with_sides=False,
    )
    profiles = [s.profile for s in samples if s.profile.contrast >= cl.MIN_CONTRAST]
    assert profiles
    assert all(p.doubled for p in profiles)


def test_a_single_line_is_not_doubled() -> None:
    src = cl.ImagePixelSource(_render(lambda d: _vline(d, 500.0, 0, SIZE)))
    edge = GridEdge("meridian", 36, 35)
    samples = cl.survey_edge(
        src,
        edge,
        lambda lat, lon: (500.0, CENTRE - (lat - 36.0) * DEG_PX),
        20,
        with_sides=False,
    )
    assert samples
    assert not any(s.profile.doubled for s in samples)


def _two_papers() -> Image.Image:
    """A vertical seam at x=500: different paper tones either side."""
    big = Image.new("RGB", (SIZE * SUPER, SIZE * SUPER), (235, 230, 215))
    d = ImageDraw.Draw(big)
    d.rectangle(
        (500 * SUPER, 0, SIZE * SUPER - 1, SIZE * SUPER - 1), fill=(200, 215, 235)
    )
    _vline(d, 500.0, 0, SIZE)
    return big.resize((SIZE, SIZE), Image.Resampling.BOX)


def test_side_colours_measure_the_two_papers() -> None:
    src = cl.ImagePixelSource(_two_papers())
    p0, p1 = (500.0, 300.0), (500.0, 500.0)  # southward: + normal is east
    sides = cl.side_colours(src, p0, p1, 0.0)
    assert sides is not None
    west, east = sides
    assert west == pytest.approx((235, 230, 215), abs=2)
    assert east == pytest.approx((200, 215, 235), abs=2)


def test_side_colours_equal_on_one_paper() -> None:
    src = cl.ImagePixelSource(_render(lambda d: _vline(d, 500.0, 0, SIZE)))
    sides = cl.side_colours(src, (500.0, 300.0), (500.0, 500.0), 0.0)
    assert sides is not None
    assert sides[0] == pytest.approx(sides[1], abs=2)


def _seed_json(px: object = None) -> dict[str, object]:
    crossings: list[dict[str, object]] = [
        {"lat": 38, "lon": 40, "px": [27951.0, 6184.4]},
        {"lat": 37, "lon": 35, "px": [14109, 9425]},
        {"lat": 33, "lon": 36, "px": [16516, 23403]},
    ]
    if px is not None:
        crossings[0]["px"] = px
    return {"crossings": crossings}


def test_parse_seed_accepts_three_crossings() -> None:
    seed = cl.parse_seed(_seed_json())
    assert [(s.lat, s.lon) for s in seed] == [(38, 40), (37, 35), (33, 36)]
    assert seed[0].px == (27951.0, 6184.4)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_parse_seed_refuses_non_finite_px(bad: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        cl.parse_seed(_seed_json([bad, 100.0]))


def test_parse_seed_refuses_bad_shapes() -> None:
    with pytest.raises(TypeError):
        cl.parse_seed([])
    with pytest.raises(TypeError):
        cl.parse_seed({"crossings": ["x"]})
    with pytest.raises(ValueError, match="whole-degree"):
        cl.parse_seed({"crossings": [{"lat": 36.5, "lon": 36, "px": [1, 2]}]})
    with pytest.raises(ValueError, match="at least 3"):
        cl.parse_seed({"crossings": _seed_json()["crossings"][:2]})  # type: ignore[index]


def _synthetic_survey(img: Image.Image) -> cl.Survey:
    src = cl.ImagePixelSource(img)
    points = [
        (predict(lat, lon), float(lat), float(lon))
        for lat, lon in ((35, 35), (35, 37), (37, 35), (37, 37))
    ]
    model = initial_projection_model("tmerc", 36.0, points)
    edges = {}
    ends = {}
    for edge in EDGES:
        samples = cl.survey_edge(src, edge, predict, 20)
        edges[edge.key] = samples
        ends[edge.key] = cl.edge_ends(src, samples)
    return cl.Survey(
        model=model,
        size=(SIZE, SIZE),
        lat_range=(35, 37),
        lon_range=(35, 37),
        edges=edges,
        ends=ends,
        jogs={(36, 36): cl.crossing_jogs(ends, 36, 36)},
    )


# --- the on-disk survey cache ---------------------------------------------


def test_survey_json_round_trips() -> None:
    survey = _synthetic_survey(_graticule())
    again = cl.survey_from_json(cl.survey_to_json(survey))
    assert again.size == survey.size
    assert again.lat_range == survey.lat_range
    assert {k: len(v) for k, v in again.edges.items()} == {
        k: len(v) for k, v in survey.edges.items()
    }
    assert again.model.params() == survey.model.params()


def test_survey_json_round_trips_its_cuts() -> None:
    survey = _synthetic_survey(_graticule())
    with_cut = cl.Survey(
        survey.model,
        survey.size,
        survey.lat_range,
        survey.lon_range,
        survey.edges,
        survey.ends,
        survey.jogs,
        survey.corners,
        (cl.Cut("row", 1024, 1.69),),
    )
    again = cl.survey_from_json(cl.survey_to_json(with_cut))
    assert again.cuts == (cl.Cut("row", 1024, 1.69),)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_survey_from_json_refuses_a_non_finite_cut_score(bad: float) -> None:
    survey = _synthetic_survey(_graticule())
    raw = cl.survey_to_json(survey)
    raw["cuts"] = [{"axis": "row", "at": 1024, "score": bad}]
    with pytest.raises(ValueError, match="non-finite"):
        cl.survey_from_json(raw)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_survey_from_json_refuses_a_non_finite_px(bad: float) -> None:
    """Reviewer optional refinement (Stage 2.1/2.2 review): every other
    parse boundary in this module already rejects non-finite values at
    the parse (`parse_seed`, `calibration.parse_results`); this is the
    cache's own, matching those."""
    survey = _synthetic_survey(_graticule())
    raw = cl.survey_to_json(survey)
    edges = cast("dict[str, list[dict[str, object]]]", raw["edges"])
    first_key = next(iter(edges))
    edges[first_key][0]["p0"] = [bad, 1.0]
    with pytest.raises(ValueError, match="non-finite"):
        cl.survey_from_json(raw)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_survey_from_json_refuses_a_non_finite_profile_field(bad: float) -> None:
    survey = _synthetic_survey(_graticule())
    raw = cl.survey_to_json(survey)
    edges = cast("dict[str, list[dict[str, object]]]", raw["edges"])
    first_key = next(iter(edges))
    profile = cast("list[object]", edges[first_key][0]["profile"])
    profile[1] = bad  # contrast
    with pytest.raises(ValueError, match="non-finite"):
        cl.survey_from_json(raw)


def test_build_results_is_a_valid_results_document() -> None:
    survey = _synthetic_survey(_graticule())
    doc = cl.build_results(
        survey,
        {},
        chart_fingerprint="f" * 64,
        clicks_revision=3,
        generated_at="2026-12-11T10:00:00+00:00",
        metres_per_px=32.0,
    )
    parsed = parse_results(doc, (SIZE, SIZE))
    assert parsed["based_on_clicks_revision"] == 3
    ids = {s["id"] for s in parsed["segments"]}
    assert {e.key for e in EDGES} <= ids
    # Continuous lines, one paper: no seam, one sheet over the four cells.
    assert all(s["state"] != "seam" for s in parsed["segments"])
    assert len(parsed["sheets"]) == 1


def test_build_results_applies_an_override() -> None:
    survey = _synthetic_survey(_graticule())
    doc = cl.build_results(
        survey,
        {"p36:35": "seam", "p36:36": "seam"},
        chart_fingerprint="f" * 64,
        clicks_revision=0,
        generated_at="2026-12-11T10:00:00+00:00",
        metres_per_px=32.0,
    )
    parsed = parse_results(doc, (SIZE, SIZE))
    by_id = {s["id"]: s for s in parsed["segments"]}
    assert by_id["p36:35"]["state"] == "seam"
    assert by_id["p36:35"]["override"] == "seam"
    # The 36N parallel now closes across both columns: north and south sheets.
    assert len(parsed["sheets"]) == 2


def test_build_results_override_beats_automation_on_every_repeated_call() -> None:
    """The exact guarantee `calibrate --watch` relies on (plan "Stage
    2.3: clicks"): the automation alone calls every edge here
    `not_seam` (continuous lines, one paper -- `test_build_results_is_a_
    valid_results_document` confirms this), yet an override forcing
    `p36:35` to `seam` wins every one of several repeated calls with the
    same survey and overrides, simulating several `--watch` poll
    iterations over an unchanged click set."""
    survey = _synthetic_survey(_graticule())
    overrides: dict[str, Override] = {"p36:35": "seam"}
    for iteration in range(3):
        doc = cl.build_results(
            survey,
            overrides,
            chart_fingerprint="f" * 64,
            clicks_revision=iteration,
            generated_at="2026-12-11T10:00:00+00:00",
            metres_per_px=32.0,
        )
        parsed = parse_results(doc, (SIZE, SIZE))
        by_id = {s["id"]: s for s in parsed["segments"]}
        assert by_id["p36:35"]["state"] == "seam", f"iteration {iteration}"
        assert by_id["p36:35"]["auto"] != "seam", f"iteration {iteration}"


# --------------------------------------------------------------------------
# U20 correction 4 (`implementation.md`'s "corner reading"): `read_corners`/
# `_read_corner`, on drawn synthetic crossings above; the desk-only
# `corner_quality_report`, on hand-built ends dicts below -- a DCS World
# video game add-on's chart calibration, nothing real-world.
# --------------------------------------------------------------------------

_DUMMY_MODEL = ProjectionModel(
    "tmerc", 36.0, m11=32000.0, m12=0.0, m21=0.0, m22=-32000.0, tx=0.0, ty=0.0
)


def _survey_with_ends(ends: dict[str, cl.EdgeEnds]) -> cl.Survey:
    return cl.Survey(
        model=_DUMMY_MODEL,
        size=(1, 1),
        lat_range=(0, 1),
        lon_range=(0, 1),
        edges={key: [] for key in ends},
        ends=ends,
        jogs={},
    )


def test_read_corner_finds_a_drawn_crossing_despite_a_wrong_prior() -> None:
    """`_read_corner`'s own re-centring (`CORNER_MAX_ITERATIONS`): a
    prior ~45 px off the true corner in both axes -- well inside the
    half-line search's own `CORNER_SEARCH_REACH_PX` (60) but nowhere
    near the drawn crossing itself -- still converges on the true
    corner, independently on each axis."""

    def draw(d: ImageDraw.ImageDraw) -> None:
        _vline(d, 500.0, 0, SIZE)
        _hline(d, 500.0, 0, SIZE)

    img = _render(draw)
    source = cl.ImagePixelSource(img)
    prior = (545.0, 455.0)
    assert math.hypot(prior[0] - 500.0, prior[1] - 500.0) > 40.0
    read = cl._read_corner(source, "black", prior, 0.0, 0.0, row_sign=1, col_sign=1)
    assert read.x == pytest.approx(500.0, abs=1.0)
    assert read.y == pytest.approx(500.0, abs=1.0)


def test_read_corner_two_sheets_at_a_seam_get_independent_positions() -> None:
    """Two cells sharing a corner with a seam between them (finding 1,
    `implementation.md`'s "corner reading"): each paper sheet prints
    its own meridian line at a slightly different x, the exact "double
    line" a seam crossing shows. Each cell's own `_read_corner` call --
    searching only *its own* side, `row_sign` picking which -- must
    recover *its own* sheet's line, never a position pooled or
    averaged between the two."""

    def draw(d: ImageDraw.ImageDraw) -> None:
        _vline(d, 500.0, 0, 500)  # north sheet's own meridian
        _vline(d, 508.0, 500, SIZE)  # south sheet's own meridian, 8 px east
        _hline(d, 500.0, 0, SIZE)  # the shared parallel, continuous

    img = _render(draw)
    source = cl.ImagePixelSource(img)
    prior = (504.0, 500.0)
    north = cl._read_corner(source, "black", prior, 0.0, 0.0, row_sign=-1, col_sign=1)
    south = cl._read_corner(source, "black", prior, 0.0, 0.0, row_sign=1, col_sign=1)
    assert north.x == pytest.approx(500.0, abs=1.0)
    assert south.x == pytest.approx(508.0, abs=1.0)


def test_read_corner_ignores_a_colored_road_near_the_line() -> None:
    """`black_score` cancels a colored line's own chroma (a red road,
    here) to near zero, so the half-line search locks onto the real
    (black, chroma-uncancelled) meridian at x=500, not the road 20 px
    west of it, well inside the search reach -- the one risk
    `_dark_ridge`'s own docstring names for the prototype's cruder
    raw-brightness ridge. The road sits on the *negative* (west) side
    of the prior, scanned *before* the true line in `off` order, so a
    ridge measure that failed to cancel its chroma would tie or beat
    the real line and win outright, never merely place second."""

    def draw(d: ImageDraw.ImageDraw) -> None:
        _vline(d, 500.0, 0, SIZE)
        d.rectangle(
            (round(479 * SUPER), 0, round(481 * SUPER) - 1, SIZE * SUPER - 1),
            fill=(180, 40, 40),
        )

    img = _render(draw)
    source = cl.ImagePixelSource(img)
    read = cl._read_corner(
        source, "black", (500.0, 500.0), 0.0, 0.0, row_sign=1, col_sign=1
    )
    assert read.x == pytest.approx(500.0, abs=1.0)


def test_read_corner_ignores_a_short_tick_near_the_line() -> None:
    """A short tick mark -- a handful of px along the search length,
    at a different offset than the real line -- never accumulates
    `CORNER_SEARCH_MIN_SAMPLES`/`CORNER_PEAK_MIN_HIT_FRACTION`'s own
    coverage the way a continuous printed line does, so the half-line
    search still finds the real line, not the tick."""

    def draw(d: ImageDraw.ImageDraw) -> None:
        _vline(d, 500.0, 0, SIZE)
        # Far short of `CORNER_SEARCH_LENGTH_PX` (64) coverage.
        _vline(d, 540.0, 505, 515)

    img = _render(draw)
    source = cl.ImagePixelSource(img)
    read = cl._read_corner(
        source, "black", (520.0, 500.0), 0.0, 0.0, row_sign=1, col_sign=1
    )
    assert read.x == pytest.approx(500.0, abs=1.0)


def test_read_corners_wires_row_and_col_sign_from_each_corner_offset() -> None:
    """`read_corners`' own per-(cell, corner) orchestration: the model's
    own prediction seeds the prior, and the signs derived from the
    corner's `(d_lat, d_lon)` offset point the search into *this*
    cell's own interior -- the one crossing drawn here is cell (35,
    35)'s own NE corner, `(1, 1)`."""

    def draw(d: ImageDraw.ImageDraw) -> None:
        _vline(d, CENTRE, 0, SIZE)
        _hline(d, CENTRE, 0, SIZE)

    img = _render(draw)
    source = cl.ImagePixelSource(img)
    points = [
        (predict(lat, lon), float(lat), float(lon))
        for lat, lon in ((35, 35), (35, 37), (37, 35), (37, 37))
    ]
    model = initial_projection_model("tmerc", 36.0, points)
    out = cl.read_corners(source, [(35, 35)], model)
    read = out[((35, 35), (1, 1))]
    assert read.x == pytest.approx(CENTRE, abs=1.0)
    assert read.y == pytest.approx(CENTRE, abs=1.0)


def _curve(a: tuple[float, float], b: tuple[float, float]) -> EdgeCurve:
    return EdgeCurve(a, b, 0.0, 5)


def test_corner_quality_report_flags_non_seam_disagreement_and_measured_gap() -> None:
    """Two cells sharing corner (31, 31) with no seam at it, through
    four distinct edges, whose own fitted corners disagree -- the
    exact shape the bug report measured as '24 corners, 150 m-1.9 km'.
    `corner_quality_report` must surface that disagreement and, given
    a `crossing_measurements`-shaped point, how far each cell's own
    corner sits from it; a seam corner must not appear at all."""
    cell_a, cell_b = (30, 30), (31, 31)
    corner_a = (100.0, 200.0)
    corner_b = (104.0, 200.0)  # 4 px = 128 m at 32 m/px away from corner_a
    model_a = CellModel(
        cell_a,
        south=_curve((90.0, 190.0), (90.0, 210.0)),
        east=_curve((90.0, 210.0), (110.0, 210.0)),
        north=_curve((90.0, 190.0), corner_a),
        west=_curve((90.0, 190.0), (90.0, 210.0)),
    )
    model_b = CellModel(
        cell_b,
        south=_curve(corner_b, (104.0, 220.0)),
        east=_curve((104.0, 220.0), (124.0, 220.0)),
        north=_curve((124.0, 200.0), (124.0, 220.0)),
        west=_curve((124.0, 200.0), corner_b),
    )
    empty = ResidualStats.from_values([])
    fits: dict[Cell, CellFitResult] = {
        cell_a: CellFitResult(cell_a, model_a, 4, empty, (), "good", "", None),
        cell_b: CellFitResult(cell_b, model_b, 4, empty, (), "good", "", None),
    }
    report = cl.corner_quality_report(
        fits, {}, {(31, 31): (102.0, 200.0)}, metres_per_px=32.0
    )
    entry = next(e for e in report if (e["lat"], e["lon"]) == (31, 31))
    assert entry["cells"] == 2
    assert entry["disagreement_m"] == pytest.approx(128.0)
    # corner_a is 2 px / 64 m from the measured point, corner_b is also 2 px.
    assert entry["measured_gap_m"] == pytest.approx(64.0)


def test_corner_quality_report_excludes_seam_corners() -> None:
    """A corner with a seam on any of its four incident edges is left
    out of the report entirely, however much its cells disagree --
    they are expected to, one position per sheet side."""
    cell_a, cell_b = (30, 30), (31, 31)
    model_a = CellModel(
        cell_a,
        south=_curve((90.0, 190.0), (90.0, 210.0)),
        east=_curve((90.0, 210.0), (100.0, 200.0)),
        north=_curve((90.0, 190.0), (110.0, 190.0)),
        west=_curve((90.0, 190.0), (90.0, 210.0)),
    )
    model_b = CellModel(
        cell_b,
        south=_curve((500.0, 500.0), (104.0, 220.0)),
        east=_curve((104.0, 220.0), (124.0, 220.0)),
        north=_curve((124.0, 200.0), (124.0, 220.0)),
        west=_curve((124.0, 200.0), (500.0, 500.0)),
    )
    empty = ResidualStats.from_values([])
    fits: dict[Cell, CellFitResult] = {
        cell_a: CellFitResult(cell_a, model_a, 4, empty, (), "good", "", None),
        cell_b: CellFitResult(cell_b, model_b, 4, empty, (), "good", "", None),
    }
    report = cl.corner_quality_report(fits, {"m31:30": "seam"}, {}, metres_per_px=32.0)
    assert all((e["lat"], e["lon"]) != (31, 31) for e in report)


# --------------------------------------------------------------------------
# Image cuts (U20 correction 5).
# --------------------------------------------------------------------------


def _cut_image(size: int, cut_row: int, shift_px: int) -> Image.Image:
    """Several vertical lines, continuous above `cut_row`, each stepping
    sideways by `shift_px` below it -- the signature the real Syria 32m
    cut showed (meridians stepping sideways crossing a single image
    row), drawn at full resolution (no anti-aliasing needed: the test
    only needs a clean discontinuity, not a sub-pixel one)."""
    img = Image.new("RGB", (size, size), (235, 230, 215))
    draw = ImageDraw.Draw(img)
    for x in range(40, size - 40, 97):
        draw.rectangle((x, 0, x + 2, cut_row - 1), fill=(20, 20, 20))
        draw.rectangle(
            (x + shift_px, cut_row, x + shift_px + 2, size - 1), fill=(20, 20, 20)
        )
    return img


def test_detect_cuts_finds_a_sideways_image_join() -> None:
    size = 2048
    cut_row = 1024  # a `CUT_SCAN_STEP_PX` multiple, so it is a candidate
    source = cl.ImagePixelSource(_cut_image(size, cut_row, shift_px=25))
    cuts = cl.detect_cuts(source)
    hits = [c for c in cuts if c.axis == "row" and c.at == cut_row]
    assert hits, f"no row cut found near {cut_row}: {cuts}"
    assert hits[0].score >= cl.CUT_MIN_SCORE
    # the sideways step is read-cell content, not a column-aligned join:
    # no column should score as a cut.
    assert not any(c.axis == "col" for c in cuts)


def test_detect_cuts_reports_nothing_on_a_continuous_chart() -> None:
    size = 2048
    source = cl.ImagePixelSource(_cut_image(size, cut_row=1024, shift_px=0))
    assert cl.detect_cuts(source) == ()
