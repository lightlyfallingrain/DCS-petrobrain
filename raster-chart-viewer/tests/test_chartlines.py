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
from raster_chart_viewer.chartfit_solve import initial_projection_model
from raster_chart_viewer.paper_sheets import GridEdge, Override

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


# --- the seed's optional survey area (RC-B5) -------------------------------


def test_seed_without_area_surveys_the_whole_picture_from_syrias_model() -> None:
    area = cl.parse_seed_area(_seed_json())
    assert area == cl.SurveyArea(None, None, cl.SURVEY_TM_LON0_DEG)


def test_seed_area_parses_box_and_meridian() -> None:
    raw = {**_seed_json(), "area": {"lat": [40, 46], "lon": [36, 47], "tm_lon0": 41}}
    assert cl.parse_seed_area(raw) == cl.SurveyArea((40, 46), (36, 47), 41.0)
    assert cl.parse_seed(raw)  # the crossings still parse beside it


@pytest.mark.parametrize(
    "area",
    [
        {"lat": [46, 40]},
        {"lat": [40, 40]},
        {"lat": [40.5, 46]},
        {"lon": [36]},
        {"lat": [-91, 0]},
        {"tm_lon0": math.nan},
        {"tm_lon0": True},
        {"box": [1, 2]},
        {"max_line_width_px": math.inf},
        {"max_line_width_px": True},
        {"max_line_width_px": 4},
        {"max_line_width_px": cl.MAX_LINE_WIDTH_LIMIT_PX + 1},
    ],
)
def test_seed_area_refuses_bad_values(area: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        cl.parse_seed_area({**_seed_json(), "area": area})


# --- a chart printing its graticule wider (RC-B7, Kola 32m) ------------------


def test_seed_area_line_width_defaults_to_syrias_and_parses() -> None:
    assert cl.parse_seed_area(_seed_json()).max_line_width_px == cl.MAX_FWHM_PX
    raw = {**_seed_json(), "area": {"max_line_width_px": 14}}
    assert cl.parse_seed_area(raw).max_line_width_px == 14.0


def test_a_wide_line_is_read_only_with_a_wider_limit() -> None:
    """A 10 px line, as Kola's graticule prints, is no line at the 8 px
    default -- the survey then lost ~70% of Kola's samples -- and is read
    to half a pixel once the seed's width allows it."""
    src = cl.ImagePixelSource(_render(lambda d: _vline(d, CENTRE, 0, SIZE, w=10.0)))
    edge = GridEdge("meridian", 36, 36)
    narrow = cl.survey_edge(src, edge, predict, 20, with_sides=False)
    assert not any(s.profile.accepted for s in narrow)
    assert {s.profile.reason for s in narrow} == {"fwhm"}
    wide = cl.survey_edge(src, edge, predict, 20, with_sides=False, max_fwhm_px=14.0)
    assert wide and all(s.profile.accepted for s in wide)
    # Drawn southward: the normal points east (+x), as in the test above.
    p0, p1 = (CENTRE - 3.0, 300.0), (CENTRE - 3.0, 500.0)
    prof = cl.localise(src, "black", p0, p1, 0.0, 10, max_fwhm_px=14.0)
    assert prof.accepted, prof.reason
    assert abs(p0[0] + prof.offset - CENTRE) <= 0.5
    start, end = cl.edge_ends(src, wide, 14.0)
    assert start is not None and start[1] and end is not None and end[1]


def test_seed_area_must_be_an_object() -> None:
    with pytest.raises(TypeError):
        cl.parse_seed_area({**_seed_json(), "area": [40, 46]})


def test_clip_range_intersects_and_refuses_no_overlap() -> None:
    assert cl.clip_range((25, 50), None) == (25, 50)
    assert cl.clip_range((25, 50), (36, 47)) == (36, 47)
    assert cl.clip_range((37, 48), (40, 50)) == (40, 48)
    with pytest.raises(ValueError, match="overlap"):
        cl.clip_range((25, 35), (36, 47))


def test_survey_range_clips_the_picture_to_the_seed_area() -> None:
    points = [
        (predict(lat, lon), float(lat), float(lon))
        for lat, lon in ((35, 35), (35, 37), (37, 35), (37, 37))
    ]
    model = initial_projection_model("tmerc", 36.0, points)
    covered = cl.survey_range(model, (SIZE, SIZE), cl.SurveyArea())
    assert covered == cl.graticule_range(model, (SIZE, SIZE))
    lat, lon = covered
    boxed = cl.survey_range(
        model, (SIZE, SIZE), cl.SurveyArea((lat[0] + 1, 90), (-180, lon[1] - 1))
    )
    assert boxed == ((lat[0] + 1, lat[1]), (lon[0], lon[1] - 1))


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
        (cl.Cut("row", 1024, 1.69),),
    )
    again = cl.survey_from_json(cl.survey_to_json(with_cut))
    assert again.cuts == (cl.Cut("row", 1024, 1.69),)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_survey_from_json_refuses_a_non_finite_cut_score(bad: float) -> None:
    survey = _synthetic_survey(_graticule())
    raw = cl.survey_to_json(survey)
    raw["cuts"] = [["row", 1024, bad]]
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


def test_data_cells_stay_inside_the_surveyed_range() -> None:
    """RC-B5: an edge on the range's border also borders a cell outside
    it; that cell has one side only and must not be listed."""
    import dataclasses

    survey = _synthetic_survey(_graticule())
    whole = cl.data_cells(survey)
    assert whole == {(35, 35), (35, 36), (36, 35), (36, 36)}
    narrowed = dataclasses.replace(survey, lat_range=(35, 36))
    assert cl.data_cells(narrowed) == {(35, 35), (35, 36)}
