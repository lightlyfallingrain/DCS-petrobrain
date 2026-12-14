"""Reading the printed graticule off a picture (U20 correction 6), on charts
drawn here with Pillow: a wrong starting point, decoy lines, paper borders,
minute ticks and a cut through the picture. No DCS data: this is a DCS World
video game add-on's chart calibration."""

from __future__ import annotations

import math
from collections.abc import Callable

import chartlines as cl
import graticule as g
import pytest
from PIL import Image, ImageDraw

from raster_chart_viewer.chartfit import parse_fit
from raster_chart_viewer.chartfit_solve import ResidualStats
from raster_chart_viewer.paper_sheets import (
    Cell,
    CellFitResult,
    CellModel,
    Clip,
    EdgeCurve,
    EdgeState,
    build_runtime_pieces,
)

SIZE = 2800
#: One drawn degree at the equator, so a minute is as long east as north.
DEG = 1200.0
MINUTE = DEG / 60.0
CENTRE = 1400.0
INK = (25, 22, 20)
PAPER = (232, 226, 205)
#: The four cells around the crossing 0N 10E, in the middle of the picture.
CELLS: list[Cell] = [(-1, 9), (-1, 10), (0, 9), (0, 10)]

Place = Callable[[float, float], tuple[float, float]]


def place(lat: float, lon: float) -> tuple[float, float]:
    return CENTRE + (lon - 10.0) * DEG, CENTRE - lat * DEG


def blank(
    size: tuple[int, int] = (SIZE, SIZE),
) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", size, PAPER)
    return img, ImageDraw.Draw(img)


def draw_cell(d: ImageDraw.ImageDraw, cell: Cell, at: Place) -> None:
    """One cell's four sides, 3 px wide, with a tick every minute."""
    lat, lon = cell
    for v in (lat, lat + 1):
        d.line((*at(v, lon), *at(v, lon + 1)), fill=INK, width=3)
        for m in range(60):
            x, y = at(v, lon + m / 60)
            d.line((x, y, x, y - 16), fill=INK, width=3)
    for u in (lon, lon + 1):
        d.line((*at(lat, u), *at(lat + 1, u)), fill=INK, width=3)
        for m in range(60):
            x, y = at(lat + m / 60, u)
            d.line((x, y, x + 16, y), fill=INK, width=3)


def rough(
    off: tuple[float, float] = (0.0, 0.0), at: Place = place
) -> dict[Cell, CellModel]:
    """Straight-sided models, `off` px away from the truth."""

    def corner(lat: int, lon: int) -> tuple[float, float]:
        x, y = at(lat, lon)
        return x + off[0], y + off[1]

    out = {}
    for lat, lon in CELLS:
        sw, se = corner(lat, lon), corner(lat, lon + 1)
        nw, ne = corner(lat + 1, lon), corner(lat + 1, lon + 1)
        out[lat, lon] = CellModel(
            (lat, lon),
            south=EdgeCurve(sw, se, 0.0, 9),
            east=EdgeCurve(ne, se, 0.0, 9),
            north=EdgeCurve(nw, ne, 0.0, 9),
            west=EdgeCurve(nw, sw, 0.0, 9),
        )
    return out


def chart() -> Image.Image:
    img, d = blank()
    for cell in CELLS:
        draw_cell(d, cell, place)
    return img


def near(a: tuple[float, float], b: tuple[float, float], px: float = 2.0) -> bool:
    return math.dist(a, b) <= px


def test_a_crossing_is_found_from_a_wrong_start() -> None:
    found = g.read_vertices(cl.ImagePixelSource(chart()), rough(off=(38.0, -31.0)), {})
    for cell in CELLS:
        corner = (0 - cell[0], 10 - cell[1])
        assert found[cell, corner].read == (True, True)
        assert near(found[cell, corner].px, place(0, 10))


def test_a_pale_coloured_line_beside_the_printed_one_is_not_it() -> None:
    img, d = blank()
    x, y = place(0, 10)
    d.line((x + 24, 0, x + 24, SIZE), fill=(120, 170, 215), width=4)
    for cell in CELLS:
        draw_cell(d, cell, place)
    found = g.read_vertices(cl.ImagePixelSource(img), rough(off=(22.0, 0.0)), {})
    assert near(found[(0, 10), (0, 0)].px, (x, y))


def test_a_line_only_one_cell_sees_is_outvoted() -> None:
    img, d = blank()
    for cell in CELLS:
        draw_cell(d, cell, place)
    x, y = place(0, 10)
    # A straight black road in the north-east cell only, nearer the start.
    d.line((x + 30, y - 8, x + 30, y - 400), fill=INK, width=3)
    found = g.read_vertices(cl.ImagePixelSource(img), rough(off=(28.0, 0.0)), {})
    assert near(found[(0, 10), (0, 0)].px, (x, y))


def two_sheets() -> tuple[Image.Image, Place]:
    """The northern cells printed on their own paper, 26 px east and 18 px
    north of where the southern sheet has them."""

    def north(lat: float, lon: float) -> tuple[float, float]:
        x, y = place(lat, lon)
        return x + 26, y - 18

    img, d = blank()
    for cell in CELLS:
        draw_cell(d, cell, north if cell[0] == 0 else place)
    return img, north


BORDER: dict[str, EdgeState] = {"p0:9": "seam", "p0:10": "seam"}


def test_each_sheet_at_a_border_gets_its_own_corners() -> None:
    """Both sheets' parallels run side by side there; the minute ticks say
    which one is whose."""
    img, north = two_sheets()
    for part in g.read_cells(cl.ImagePixelSource(img), rough(), BORDER):
        lat, lon = part.cell
        at = north if lat == 0 else place
        for v in (0, 1):
            for u in (0, 1):
                got = part.model.predict_px(lat + v, lon + u)
                assert near(got, at(lat + v, lon + u)), (part.cell, v, u)


def test_a_border_nobody_marked_is_split_or_reported() -> None:
    """Four cells around a crossing can tell a border from a misread; the two
    at the chart's edge cannot, so the crossing there is left in doubt."""
    img, north = two_sheets()
    parts = {p.cell: p for p in g.read_cells(cl.ImagePixelSource(img), rough(), {})}
    assert near(parts[0, 10].model.predict_px(0, 10), north(0, 10))
    assert near(parts[0, 9].model.predict_px(0, 10), north(0, 10))
    assert near(parts[-1, 10].model.predict_px(0, 10), place(0, 10))
    assert parts[0, 9].doubts == ("0N 9E: this cell sees a different line",)
    assert parts[0, 10].doubts == ("0N 11E: this cell sees a different line",)


def test_a_sheet_one_degree_tall_is_placed_by_its_own_ticks() -> None:
    """Borders at both ends: neither corner can vouch for the other."""
    cells = [(-1, 10), (0, 10), (1, 10)]

    def low(lat: float, lon: float) -> tuple[float, float]:
        x, y = place(lat, lon)
        return x - 1200, y + 1200

    def middle(lat: float, lon: float) -> tuple[float, float]:
        x, y = low(lat, lon)
        return x + 8, y + 8

    img, d = blank((1600, 4000))
    models = {}
    for cell in cells:
        at = middle if cell[0] == 0 else low
        draw_cell(d, cell, at)
        (la, lo) = cell
        sw, se, nw, ne = (
            low(la, lo),
            low(la, lo + 1),
            low(la + 1, lo),
            low(la + 1, lo + 1),
        )
        models[cell] = CellModel(
            cell,
            south=EdgeCurve(sw, se, 0.0, 9),
            east=EdgeCurve(ne, se, 0.0, 9),
            north=EdgeCurve(nw, ne, 0.0, 9),
            west=EdgeCurve(nw, sw, 0.0, 9),
        )
    states: dict[str, EdgeState] = {"p0:10": "seam", "p1:10": "seam"}
    parts = g.read_cells(cl.ImagePixelSource(img), models, states)
    mine = next(p for p in parts if p.cell == (0, 10))
    for v in (0, 1):
        assert near(mine.model.predict_px(v, 10.5), middle(v, 10.5), 3.0)


def test_a_side_is_read_with_its_bend() -> None:
    img, d = blank()
    a, b = (800.0, 300.0), (2000.0, 300.0)
    true = EdgeCurve(a, b, 60.0, 9, 25.0)
    d.line([true.px_at(i / 300) for i in range(301)], fill=INK, width=3)
    side = g.read_side(cl.ImagePixelSource(img), a, b)
    got = g.side_curve(a, b, side)
    assert got.n_samples >= 18
    assert all(near(got.px_at(t / 10), true.px_at(t / 10)) for t in range(11))
    assert max(g.held_out_px(side)) < 3.0


def test_minute_ticks_give_the_scale() -> None:
    src = cl.ImagePixelSource(chart())
    x, y = place(1, 10)
    path = g.follow_to_cut(src, (x, y), (0.0, 1.0), 1, y + 700)
    ticks = g.read_ticks(src, path, MINUTE * 1.012)
    assert ticks is not None
    assert ticks.spacing == pytest.approx(MINUTE, abs=0.06)


def test_no_ticks_is_no_scale() -> None:
    img, d = blank()
    d.line((1400, 0, 1400, SIZE), fill=INK, width=3)
    src = cl.ImagePixelSource(img)
    path = g.follow_to_cut(src, (1400.0, 300.0), (0.0, 1.0), 1, 1000.0)
    assert g.read_ticks(src, path, MINUTE) is None


def test_a_whole_chart_reads_to_a_pixel_or_two() -> None:
    parts = g.read_cells(cl.ImagePixelSource(chart()), rough(off=(20.0, 15.0)), {})
    assert [p.cell for p in parts] == CELLS
    for part in parts:
        assert part.clip is None and part.doubts == () and part.unread == ()
        lat, lon = part.cell
        for v, u in ((0, 0), (0.5, 0.5), (0.2, 0.9), (1, 1)):
            assert near(
                part.model.predict_px(lat + v, lon + u), place(lat + v, lon + u)
            )


#: Below this row the drawn picture has been pasted 30 px to the right and
#: 14 px down, so 14 px of ground are printed twice.
CUT = 2048
SHIFT = (30, 14)


def cut_chart() -> Image.Image:
    img = chart()
    out = img.copy()
    strip = img.crop((0, CUT - SHIFT[1], SIZE - SHIFT[0], SIZE - SHIFT[1]))
    out.paste(Image.new("RGB", (SIZE, SIZE - CUT), PAPER), (0, CUT))
    out.paste(strip, (SHIFT[0], CUT))
    return out


def cut_parts() -> list[g.CellPart]:
    def printed(lat: float, lon: float) -> tuple[float, float]:
        x, y = place(lat, lon)
        return (x + SHIFT[0], y + SHIFT[1]) if y > CUT else (x, y)

    return g.read_cells(
        cl.ImagePixelSource(cut_chart()), rough(at=printed), {}, [(1, CUT)]
    )


def test_a_cut_cell_is_read_once_per_side_of_the_cut() -> None:
    parts = [p for p in cut_parts() if p.cell == (-1, 10)]
    assert [p.clip for p in parts] == [
        Clip(1, 0.0, float(CUT)),
        Clip(1, float(CUT), float(SIZE)),
    ]
    upper, lower = parts
    for part in parts:
        assert part.doubts == ()
    for lat, lon in ((-0.1, 10.3), (-0.5, 10.7)):
        assert near(upper.model.predict_px(lat, lon), place(lat, lon), 3.0)
    for lat, lon in ((-0.6, 10.3), (-0.95, 10.7)):
        x, y = place(lat, lon)
        assert near(lower.model.predict_px(lat, lon), (x + SHIFT[0], y + SHIFT[1]), 3.0)


def test_cells_away_from_the_cut_stay_whole() -> None:
    assert [p.clip for p in cut_parts() if p.cell[0] == 0] == [None, None]


def test_a_cut_chart_converts_both_ways_on_both_sides() -> None:
    """Through the runtime fit: every picture point finds its ground, and the
    ground its picture point, except where the ground is printed twice."""
    results = [
        CellFitResult(
            cell=p.cell,
            model=p.model,
            n_sides=4,
            held_out=ResidualStats.from_values([]),
            check_errors=(),
            verdict="good",
            reason="",
            requested_click=None,
            clip=p.clip,
        )
        for p in cut_parts()
    ]
    metre = 100_000.0  # per degree
    pieces, skipped = build_runtime_pieces(
        results, lambda lat, lon: (lat * metre, lon * metre), metre / DEG
    )
    assert not skipped
    assert len(pieces) == 6
    fit = parse_fit(
        {
            "terrain": "Syria",
            "tier": "32m",
            "fit_id": "drawn",
            "source": "test",
            "confidence": "provisional",
            "dcs_version": "test",
            "accept_median_m": 1.0,
            "accept_max_m": 1.0,
            "pieces": list(pieces),
        }
    )
    for x in (400.0, 1100.0, 1800.0, 2400.0):
        for y in (400.0, 1300.0, CUT - 5.0, CUT + SHIFT[1] + 6.0, 2400.0):
            ground = fit.px_to_xz(x, y)
            assert ground is not None, (x, y)
            back = fit.xz_to_px(*ground)
            assert back is not None and near(back, (x, y), 1.0), (x, y, back)
            below = y > CUT
            true = place(ground[0] / metre, ground[1] / metre)
            want = (true[0] + SHIFT[0], true[1] + SHIFT[1]) if below else true
            assert near(want, (x, y), 3.0), (x, y, want)


@pytest.mark.parametrize(
    ("errors", "doubts", "verdict"),
    [
        ((0.5,) * 99 + (9.0,), (), "good"),  # one wave does not fail a cell
        ((0.5,) * 90 + (9.0,) * 10, (), "needs_click"),
        ((0.5,) * 90 + (20.0,) * 10, (), "bad"),
        ((0.5,) * 100, ("35N 33E: not read",), "needs_click"),
        ((), (), "needs_click"),
    ],
)
def test_verdict(
    errors: tuple[float, ...], doubts: tuple[str, ...], verdict: str
) -> None:
    part = g.CellPart((0, 10), rough()[0, 10], None, errors, doubts)
    stats, got, reason = g._judge(part, 32.0)
    assert got == verdict
    if errors:
        assert f"max {stats.max_m:.0f} m" in reason
