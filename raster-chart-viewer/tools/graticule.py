"""Reads the printed graticule of a RasterCharts mosaic straight off the
picture: every 1-degree cell's corners, the points along its sides, and the
places where the picture itself is cut (U20 correction 6,
`plans/hq-chart-layers/plan.md`).

Video game add-on context: the chart is DCS World's in-game RasterCharts
picture; nothing here touches real hardware.

`chartlines.py`'s survey finds the graticule and says which cells share a
paper sheet. Its traces are sparse next to labels and roads, so the per-cell
fit built from them (`paper_sheets.fit_cells`) is only good to a few tens of
px at a corner. That is enough to know **which** printed line is meant, and
this module uses it for nothing else:

1. `read_vertices`: at every whole-degree vertex, every cell looks along its
   own two sides for dark straight lines, keeps all candidates, and the cells
   of one paper sheet vote. Starting from the per-cell fit rather than the
   chart-wide projection matters: the projection is off by more than the
   distance to the next tick row or road in places.
2. `read_side`: the printed line's position at stations between two corners.
3. `follow_to_cut` / `read_ticks`: where the picture is cut across a cell
   (`chartlines.detect_cuts`), the line is followed from the real corner to
   the cut, and the minute ticks along it say what latitude or longitude the
   cut is at. Each side of the cut becomes its own `CellPart`.

Pillow only, like `chartlines`. Coordinates are continuous chart px.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Concatenate, ParamSpec, TypeVar

from chartlines import Layer, PixelSource, Survey, fit_states, rough_fits
from PIL import Image, ImageChops

from raster_chart_viewer.chartfit_solve import ResidualStats
from raster_chart_viewer.paper_sheets import (
    Cell,
    CellFitResult,
    CellModel,
    Clip,
    Corner,
    EdgeCurve,
    EdgeState,
    Override,
    RequestedClick,
    Side,
    Verdict,
    requested_click,
    sheet_groups,
)

Px = tuple[float, float]
P = ParamSpec("P")
T = TypeVar("T")


class RememberingSource:
    """A picture that remembers what was read from it. Reading the lines is
    nearly all of the work and depends on nothing but the picture, so after a
    correction click only what the click moved is read again."""

    def __init__(self, source: PixelSource) -> None:
        self._source = source
        self.seen: dict[object, Any] = {}

    @property
    def size(self) -> tuple[int, int]:
        return self._source.size

    def window(self, layer: Layer, box: tuple[int, int, int, int]) -> Image.Image:
        return self._source.window(layer, box)


def _once(
    read: Callable[Concatenate[PixelSource, P], T],
) -> Callable[Concatenate[PixelSource, P], T]:
    """Reads a `RememberingSource` once per set of (hashable) arguments."""

    def reading(source: PixelSource, /, *args: P.args, **kwargs: P.kwargs) -> T:
        if not isinstance(source, RememberingSource):
            return read(source, *args, **kwargs)
        key = read.__name__, args, tuple(sorted(kwargs.items()))
        if key not in source.seen:
            source.seen[key] = read(source, *args, **kwargs)
        found: T = source.seen[key]
        return found

    reading.__doc__ = read.__doc__
    return reading


# Tool-side constants: the tuning loader exists only in body-layer, and nothing
# Petrovich does depends on these.

#: A line pixel has at least this much more black ink than the paper
#: `RIDGE_PX` to both sides of it (`chartlines.black_score`, 0-255, which a
#: coloured road scores low on however dark it is).
RIDGE_PX = (4, 5)
RIDGE_MIN = 22
#: Sub-pixel steps across the line.
STEPS_PER_PX = 2
#: Corner search: from this far to this far along the side, this far to
#: either side of the prior, and how much of that stretch must be line.
CORNER_START_PX = 10
CORNER_END_PX = 64
CORNER_REACH_PX = 60
CORNER_MIN_HIT = 0.72
#: Second look, around the first vote: the first is read where the prior
#: crosses, and a sloping line moves by a few px between there and the corner.
CORNER_REFINE_REACH_PX = 8
#: Slopes tried around the prior's own (px per px).
SLOPES = (-0.04, -0.02, 0.0, 0.02, 0.04)
#: Two candidates closer than this are one line.
SAME_LINE_PX = 5.0
#: Cells agree on a line when their readings are this close.
VOTE_PX = 4.0
#: This far from the prior costs a candidate as much as one lost vote.
VOTE_PRIOR_PX = 60.0

#: Stations along a side: half their length, their reach, and how many.
STATION_HALF_PX = 30
STATION_REACH_PX = 44
STATION_MIN_HIT = 0.75
STATIONS = 22


@dataclass(frozen=True, slots=True)
class LineHit:
    """A printed line found across a search direction: `offset` px along the
    search normal, `slope` relative to the search direction, `score` the part
    of the stretch that is line, `ink` how much blacker than the paper it is
    (0-255)."""

    score: float
    offset: float
    slope: float
    ink: float


@_once
def line_hits(
    source: PixelSource,
    origin: Px,
    direction: Px,
    span: tuple[float, float],
    reach: float,
    slopes: Sequence[float],
    min_hit: float,
) -> list[LineHit]:
    """Dark straight lines running along `direction` (a unit vector), seen
    between `span[0]` and `span[1]` px from `origin`, within `reach` px to
    either side. Offsets are along the normal `(-dy, dx)`, at `origin`
    itself. Best score first, lines closer than `SAME_LINE_PX` merged."""
    dx, dy = direction
    nx, ny = -dy, dx
    start, end = span
    margin = max(RIDGE_PX) + 1
    lean = max(abs(s) for s in slopes) * max(abs(start), abs(end))
    wide = reach + margin + lean
    xs = [origin[0] + t * dx + o * nx for t in span for o in (-wide, wide)]
    ys = [origin[1] + t * dy + o * ny for t in span for o in (-wide, wide)]
    box = (
        math.floor(min(xs)) - 2,
        math.floor(min(ys)) - 2,
        math.ceil(max(xs)) + 2,
        math.ceil(max(ys)) + 2,
    )
    width, height = source.size
    if box[2] <= 0 or box[3] <= 0 or box[0] >= width or box[1] >= height:
        return []
    window = source.window("black", box)
    cols = round(2 * (reach + margin) * STEPS_PER_PX) + 1
    rows = max(1, round(end - start))
    low = -(reach + margin)
    best = [(0.0, 0.0, 0.0)] * cols
    for slope in slopes:
        across = low - 0.5 / STEPS_PER_PX + slope * (start - 0.5)
        strip = window.transform(
            (cols, rows),
            Image.Transform.AFFINE,
            (
                nx / STEPS_PER_PX,
                dx + slope * nx,
                origin[0] - box[0] + (start - 0.5) * dx + across * nx,
                ny / STEPS_PER_PX,
                dy + slope * ny,
                origin[1] - box[1] + (start - 0.5) * dy + across * ny,
            ),
            Image.Resampling.BILINEAR,
        )
        ridge = _ridge(strip)
        share = ridge.point([255 if v >= RIDGE_MIN else 0 for v in range(256)])
        shares = share.resize((cols, 1), Image.Resampling.BOX).tobytes()
        inks = ridge.resize((cols, 1), Image.Resampling.BOX).tobytes()
        for i, (value, ink) in enumerate(zip(shares, inks, strict=True)):
            if value / 255.0 > best[i][0]:
                best[i] = (value / 255.0, slope, float(ink))
    edge = margin * STEPS_PER_PX
    found = [
        LineHit(best[i][0], low + i / STEPS_PER_PX, best[i][1], best[i][2])
        for i in range(edge, cols - edge)
    ]
    out: list[LineHit] = []
    for hit in sorted(found, key=lambda h: -h.score):
        if hit.score < min_hit:
            break
        if any(abs(hit.offset - k.offset) <= SAME_LINE_PX for k in out):
            continue
        near = [
            h
            for h in found
            if h.score >= hit.score - 0.06 and abs(h.offset - hit.offset) <= 2.5
        ]
        middle = statistics.fmean(h.offset for h in near)
        out.append(LineHit(hit.score, middle, hit.slope, max(h.ink for h in near)))
    return out


def _ridge(strip: Image.Image) -> Image.Image:
    """How much more ink a strip's pixels have than the paper beside them."""
    out = Image.new("L", strip.size, 0)
    for px in RIDGE_PX:
        k = px * STEPS_PER_PX
        left = Image.new("L", strip.size, 255)
        left.paste(strip.crop((0, 0, strip.width - k, strip.height)), (k, 0))
        right = Image.new("L", strip.size, 255)
        right.paste(strip.crop((k, 0, strip.width, strip.height)), (0, 0))
        flank = ImageChops.lighter(left, right)
        out = ImageChops.lighter(out, ImageChops.subtract(strip, flank))
    return out


# --------------------------------------------------------------------------
# Corners.
# --------------------------------------------------------------------------

#: Which sides meet at a corner, and which end of each side it is
#: (`EdgeCurve` runs west to east and north to south).
_AT_CORNER: dict[Corner, tuple[tuple[Side, bool], tuple[Side, bool]]] = {
    (0, 0): (("south", True), ("west", False)),
    (0, 1): (("south", False), ("east", False)),
    (1, 0): (("north", True), ("west", True)),
    (1, 1): (("north", False), ("east", True)),
}


@dataclass(frozen=True, slots=True)
class Vertex:
    """A whole-degree crossing as one paper sheet prints it. `read` says
    whether the parallel and the meridian were both found on the picture;
    `dissent` lists the cells that looked and saw no line where the sheet's
    vote put it, which is what a paper border marked "not a border" looks
    like. `cells`: the sheet's cells around the crossing."""

    px: Px
    read: tuple[bool, bool]
    dissent: frozenset[Cell] = frozenset()
    cells: frozenset[Cell] = frozenset()


def _direction(curve: EdgeCurve, from_start: bool) -> Px:
    (ax, ay), (bx, by) = curve.a_px, curve.b_px
    length = math.hypot(bx - ax, by - ay)
    sign = 1.0 if from_start else -1.0
    return sign * (bx - ax) / length, sign * (by - ay) / length


def _vote(
    hits: Mapping[Cell, Sequence[LineHit]],
) -> tuple[LineHit | None, frozenset[Cell]]:
    """The line most cells see, then the blackest, then the one nearest the
    prior (offset 0). A road can run straight through a crossing and be seen by
    all four cells, but the graticule is printed in black."""
    every = [(h, cell) for cell, hs in hits.items() for h in hs]
    if not every:
        return None, frozenset()

    blackest = max(h.ink for h, _ in every) or 1.0

    def worth(item: tuple[LineHit, Cell]) -> float:
        near = [(h, c) for h, c in every if abs(h.offset - item[0].offset) <= VOTE_PX]
        ink = statistics.median(h.ink for h, _ in near) / blackest
        votes = len({c for _, c in near})
        return votes + ink - abs(item[0].offset) / VOTE_PRIOR_PX

    top = max(every, key=worth)[0]
    near = [h for h, _ in every if abs(h.offset - top.offset) <= VOTE_PX]
    line = LineHit(
        top.score,
        statistics.fmean(h.offset for h in near),
        statistics.fmean(h.slope for h in near),
        top.ink,
    )
    dissent = frozenset(
        cell
        for cell, hs in hits.items()
        if hs and all(abs(h.offset - line.offset) > VOTE_PX for h in hs)
    )
    return line, dissent


def _read_vertex(
    source: PixelSource, rough: Mapping[Cell, CellModel], vertex: Cell, cells: set[Cell]
) -> Vertex:
    """One sheet's crossing. Both lines are looked for from a common origin,
    so the cells' offsets compare; the second round starts at the first's
    answer with a short reach."""
    looks: dict[Cell, tuple[Px, Px]] = {}
    priors: list[Px] = []
    for cell in sorted(cells):
        model = rough[cell]
        corner = (vertex[0] - cell[0], vertex[1] - cell[1])
        (par, par_start), (mer, mer_start) = _AT_CORNER[corner]
        curve: EdgeCurve = getattr(model, par)
        priors.append(curve.a_px if par_start else curve.b_px)
        looks[cell] = (
            _direction(curve, par_start),
            _direction(getattr(model, mer), mer_start),
        )
    x = statistics.median(p[0] for p in priors)
    y = statistics.median(p[1] for p in priors)
    read = [False, False]
    dissent: frozenset[Cell] = frozenset()
    for look in range(3):
        found: list[float | None] = []
        against: set[Cell] = set()
        for axis in (0, 1):
            # A line missed so far is looked for again from the better place.
            reach = CORNER_REFINE_REACH_PX if read[axis] else CORNER_REACH_PX
            # Offsets along +y for a parallel and +x for a meridian,
            # whichever way the cell lies from the corner.
            hits: dict[Cell, list[LineHit]] = {}
            for cell, dirs in looks.items():
                d = dirs[axis]
                flip = 1.0 if (d[0] if axis == 0 else -d[1]) > 0 else -1.0
                hits[cell] = [
                    LineHit(h.score, flip * h.offset, h.slope, h.ink)
                    for h in line_hits(
                        source,
                        (x, y),
                        d,
                        (CORNER_START_PX, CORNER_END_PX),
                        reach,
                        SLOPES,
                        CORNER_MIN_HIT,
                    )
                ]
            line, no = _vote(hits)
            found.append(None if line is None else line.offset)
            against |= no
        for axis in (0, 1):
            offset = found[axis]
            if offset is not None:
                read[axis] = True
                if axis == 0:
                    y += offset
                else:
                    x += offset
        if look == 0:
            dissent = frozenset(against)
    return Vertex((x, y), (read[0], read[1]), dissent, frozenset(cells))


def _is_half(dissent: frozenset[Cell], group: set[Cell]) -> bool:
    """Two neighbouring cells of a full ring agreeing on a line the other two
    do not have: a paper border nobody marked. One cell alone is a misread."""
    if len(group) != 4 or len(dissent) != 2:
        return False
    a, b = sorted(dissent)
    return a[0] == b[0] or a[1] == b[1]


def read_vertices(
    source: PixelSource,
    rough: Mapping[Cell, CellModel],
    states: Mapping[str, EdgeState],
) -> dict[tuple[Cell, Corner], Vertex]:
    """Every cell's four corners, one position per paper sheet."""
    out: dict[tuple[Cell, Corner], Vertex] = {}
    vertices = {
        (la + i, lo + j): None for la, lo in rough for i in (0, 1) for j in (0, 1)
    }
    for la, lo in sorted(vertices):
        around = {
            (la - i, lo - j)
            for i in (0, 1)
            for j in (0, 1)
            if (la - i, lo - j) in rough
        }
        for group in sheet_groups((la, lo), around, states):
            found = _read_vertex(source, rough, (la, lo), group)
            halves = [group]
            if _is_half(found.dissent, group):
                halves = [group - found.dissent, set(found.dissent)]
            for half in halves:
                if len(halves) > 1:
                    found = _read_vertex(source, rough, (la, lo), half)
                for cell in half:
                    out[cell, (la - cell[0], lo - cell[1])] = found
    return out


# --------------------------------------------------------------------------
# Lines: the curve of a side, and where it meets a cut.
# --------------------------------------------------------------------------

#: A station this far off the side's own curve is not on the line (a road
#: or a label), as long as few are: see `SideRead.missed`.
STATION_OUTLIER_PX = 12.0
#: Following a line from a corner towards a cut.
FOLLOW_STEP_PX = 40
FOLLOW_REACH_PX = 12


@dataclass(frozen=True, slots=True)
class SideRead:
    """The printed line along one side. `points`: (t, offset) relative to
    the chord, the same offsets `EdgeCurve` bends by. `missed`: stations
    where the only line seen was somewhere else."""

    points: tuple[tuple[float, float], ...]
    missed: int


def _bend_fit(points: Sequence[tuple[float, float]]) -> tuple[float, float]:
    """(bow, skew) by least squares; bow alone below 6 points."""
    rows = [(t * (1 - t), t * (1 - t) * (2 * t - 1), o) for t, o in points]
    aa = sum(a * a for a, _, _ in rows)
    if aa <= 1e-9:
        return 0.0, 0.0
    ay = sum(a * y for a, _, y in rows)
    ab = sum(a * b for a, b, _ in rows)
    bb = sum(b * b for _, b, _ in rows)
    by = sum(b * y for _, b, y in rows)
    det = aa * bb - ab * ab
    if len(points) < 6 or det <= 1e-6 * aa:
        return ay / aa, 0.0
    return (ay * bb - by * ab) / det, (aa * by - ab * ay) / det


def _bend_at(bend: tuple[float, float], t: float) -> float:
    return (bend[0] + bend[1] * (2 * t - 1)) * t * (1 - t)


def read_side(
    source: PixelSource, a: Px, b: Px, span: tuple[float, float] = (0.0, 1.0)
) -> SideRead:
    """The printed line between two corners, at up to `STATIONS` places
    between `span` of the chord. At each, the candidate nearest the curve
    through the others is taken, starting from the chord."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    d = dx / length, dy / length
    seen: list[tuple[float, list[LineHit]]] = []
    for i in range(STATIONS):
        t = (i + 0.5) / STATIONS
        half = STATION_HALF_PX / length
        if not (span[0] + half <= t <= span[1] - half):
            continue
        hits = line_hits(
            source,
            (a[0] + dx * t, a[1] + dy * t),
            d,
            (-STATION_HALF_PX, STATION_HALF_PX),
            STATION_REACH_PX,
            (-0.03, -0.015, 0.0, 0.015, 0.03),
            STATION_MIN_HIT,
        )
        if hits:
            seen.append((t, hits))
    bend = 0.0, 0.0
    points: list[tuple[float, float]] = []
    for _ in range(4):
        picked = [
            (t, min((h.offset for h in hits), key=lambda o: abs(o - _bend_at(bend, t))))
            for t, hits in seen
        ]
        points = [
            p for p in picked if abs(p[1] - _bend_at(bend, p[0])) <= STATION_OUTLIER_PX
        ]
        if len(points) < max(3, len(picked) // 2):
            points = picked
        bend = _bend_fit(points)
    return SideRead(tuple(points), len(seen) - len(points))


def side_curve(a: Px, b: Px, side: SideRead) -> EdgeCurve:
    bow, skew = _bend_fit(side.points)
    return EdgeCurve(a, b, bow, len(side.points), skew)


def held_out_px(side: SideRead) -> list[float]:
    """Each station's distance from the curve through the other half."""
    out: list[float] = []
    for fold in (0, 1):
        bend = _bend_fit(side.points[1 - fold :: 2])
        out += [abs(o - _bend_at(bend, t)) for t, o in side.points[fold::2]]
    return out


@dataclass(frozen=True, slots=True)
class Followed:
    """A line followed from a corner towards a cut: a straight line plus a
    quadratic term, by distance from the corner."""

    origin: Px
    direction: Px
    tilt: float
    curl: float
    length: float

    def at(self, s: float) -> Px:
        dx, dy = self.direction
        o = self.tilt * s + self.curl * s * s
        return self.origin[0] + s * dx - o * dy, self.origin[1] + s * dy + o * dx


def follow_to_cut(
    source: PixelSource, corner: Px, towards: Px, axis: int, cut: float
) -> Followed:
    """The line from `corner` in direction `towards` up to image coordinate
    `cut` on `axis` (0 = x, 1 = y), never looking across the cut."""
    speed = towards[axis]
    length = (cut - corner[axis]) / speed
    path = Followed(corner, towards, 0.0, 0.0, length)
    points: list[tuple[float, float]] = []
    s = float(CORNER_START_PX + STATION_HALF_PX)
    while s + STATION_HALF_PX < length:
        expected = path.tilt * s + path.curl * s * s
        hits = line_hits(
            source,
            path.at(s),
            towards,
            (-STATION_HALF_PX, STATION_HALF_PX),
            FOLLOW_REACH_PX,
            tuple(path.tilt + v for v in SLOPES),
            STATION_MIN_HIT,
        )
        if hits:
            near = min(hits, key=lambda h: abs(h.offset))
            points.append((s, expected + near.offset))
            tilt, curl = _through_origin(points)
            path = Followed(corner, towards, tilt, curl, length)
        s += FOLLOW_STEP_PX
    return path


def _through_origin(points: Sequence[tuple[float, float]]) -> tuple[float, float]:
    """`o = tilt*s + curl*s^2`, the quadratic only once 10 points carry it."""
    s2 = sum(s * s for s, _ in points)
    so = sum(s * o for s, o in points)
    if len(points) < 10:
        return so / s2, 0.0
    s3 = sum(s**3 for s, _ in points)
    s4 = sum(s**4 for s, _ in points)
    sso = sum(s * s * o for s, o in points)
    det = s2 * s4 - s3 * s3
    return (so * s4 - sso * s3) / det, (s2 * sso - s3 * so) / det


# --------------------------------------------------------------------------
# Minute ticks: the scale along a line.
# --------------------------------------------------------------------------

#: Ticks stick out this far from the line, on one side of it.
TICK_BAND_PX = (6, 14)
TICK_FLANK_PX = 6
#: The spacing is looked for within this part of the expected one.
TICK_SPACING_RANGE = 0.02
#: Part of the expected ticks that must be there.
TICK_MIN_SEEN = 0.6


@dataclass(frozen=True, slots=True)
class Ticks:
    """`spacing` px per minute of arc; the first whole minute is `phase` px
    from the corner the line was followed from."""

    spacing: float
    phase: float
    seen: float


@_once
def read_ticks(
    source: PixelSource, path: Followed, expected: float, max_phase: float = 0.0
) -> Ticks | None:
    """The minute ticks along a followed line. `max_phase` lets the start
    move, for a corner whose own cross line is not printed."""
    best: Ticks | None = None
    best_marks: list[float] = []
    best_score = 0.0
    for side in (1, -1):
        marks = _tick_profile(source, path, side)
        n = len(marks)
        for i in range(-50, 51):
            spacing = expected * (1 + TICK_SPACING_RANGE * i / 50)
            steps = round(max_phase)
            for phase in range(-steps, steps + 1, 2) if steps else (0,):
                k = 2
                hit = total = 0
                strength = 0.0
                while (at := round(phase + spacing * k)) < n - 2:
                    if at > 1:
                        value = max(marks[at - 1 : at + 2])
                        strength += min(value, 80.0)
                        hit += value >= RIDGE_MIN
                        total += 1
                    k += 1
                if total < 4:
                    continue
                if strength / total > best_score:
                    best_score = strength / total
                    best = Ticks(spacing, float(phase), hit / total)
                    best_marks = marks
    if best is None or best.seen < TICK_MIN_SEEN:
        return None
    return _fit_ticks(best_marks, best, free_phase=max_phase > 0)


def _fit_ticks(marks: Sequence[float], rough: Ticks, free_phase: bool) -> Ticks:
    """`rough` fitted to where its ticks actually are. The search above only
    has to name the right ticks: many spacings touch all of them."""
    found: list[tuple[int, float]] = []
    k = 2
    while (at := round(rough.phase + rough.spacing * k)) < len(marks) - 4:
        near = range(max(0, at - 3), at + 4)
        weight = sum(max(0.0, marks[i]) for i in near)
        if max(marks[i] for i in near) >= RIDGE_MIN:
            found.append(
                (k, sum(max(0.0, marks[i]) * (i + 0.5) for i in near) / weight)
            )
        k += 1
    n = len(found)
    if n < 4:
        return rough
    kk = sum(k * k for k, _ in found)
    kp = sum(k * p for k, p in found)
    if not free_phase:
        return Ticks(kp / kk, 0.0, rough.seen)
    k1, p1 = sum(k for k, _ in found), sum(p for _, p in found)
    spacing = (n * kp - k1 * p1) / (n * kk - k1 * k1)
    return Ticks(spacing, (p1 - spacing * k1) / n, rough.seen)


def _tick_profile(source: PixelSource, path: Followed, side: int) -> list[float]:
    """Darkness beside the line against its own surroundings, per px along."""
    lo, hi = TICK_BAND_PX
    dark: list[float] = []
    step = 64
    for s in range(0, int(path.length), step):
        n = min(step, int(path.length) - s)
        p, q = path.at(s), path.at(s + n)
        dx, dy = (q[0] - p[0]) / n, (q[1] - p[1]) / n
        nx, ny = -dy * side, dx * side
        xs = [c[0] + o * nx for c in (p, q) for o in (lo, hi)]
        ys = [c[1] + o * ny for c in (p, q) for o in (lo, hi)]
        box = (
            math.floor(min(xs)) - 2,
            math.floor(min(ys)) - 2,
            math.ceil(max(xs)) + 2,
            math.ceil(max(ys)) + 2,
        )
        strip = source.window("black", box).transform(
            (hi - lo, n),
            Image.Transform.AFFINE,
            (nx, dx, p[0] - box[0] + lo * nx, ny, dy, p[1] - box[1] + lo * ny),
            Image.Resampling.BILINEAR,
        )
        dark += list(strip.resize((1, n), Image.Resampling.BOX).tobytes())
    f = TICK_FLANK_PX
    return [
        dark[i] - max(dark[i - f], dark[i + f]) if f <= i < len(dark) - f else 0.0
        for i in range(len(dark))
    ]


# --------------------------------------------------------------------------
# Cells.
# --------------------------------------------------------------------------

#: A border corner moves to where the ticks put it only when they disagree
#: with the printed parallel by more than this: the parallel next to a paper
#: border may be the neighbouring sheet's.
BORDER_TICK_PX = 6.0
#: Two sheets side by side each print the meridian between them, this far apart
#: at most; on a near tie between the two, a sheet's own is the one further in.
DOUBLED_PX = 25.0
OWN_SIDE_PX = 3.0
#: A side crossed by a cut closer than this to its end is not split there.
CUT_MARGIN_PX = 2 * STATION_HALF_PX
#: Too many stations seeing something else than the curve: not one line.
MAX_MISSED_SHARE = 0.25

_OPPOSITE: dict[Side, Side] = {
    "south": "north",
    "north": "south",
    "west": "east",
    "east": "west",
}
#: Each side's corners, in `EdgeCurve` order.
_ENDS: dict[Side, tuple[Corner, Corner]] = {
    "south": ((0, 0), (0, 1)),
    "east": ((1, 1), (0, 1)),
    "north": ((1, 0), (1, 1)),
    "west": ((1, 0), (0, 0)),
}


@dataclass(frozen=True, slots=True)
class CellPart:
    """One cell, or its part on one side of a cut. `model` always spans the
    whole degree: beyond a cut it continues the line and the tick scale of
    this side, so `clip` is what says where it holds. `held_out_px`: every
    station against a curve it took no part in. `doubts`: what was not read
    off the picture, in words; empty when everything was. `unread`: corners
    on the picture that a click would help."""

    cell: Cell
    model: CellModel
    clip: Clip | None
    held_out_px: tuple[float, ...]
    doubts: tuple[str, ...]
    unread: tuple[Corner, ...] = ()


class _Reader:
    """One reading of one chart: the corners, plus what several cells share."""

    def __init__(
        self,
        source: PixelSource,
        rough: Mapping[Cell, CellModel],
        states: Mapping[str, EdgeState],
        cuts: Sequence[tuple[int, int]],
    ) -> None:
        self.source = source
        self.rough = rough
        self.states = states
        self.cuts = cuts
        self.vertices = read_vertices(source, rough, states)
        self.sides: dict[tuple[Px, Px, float, float], SideRead] = {}
        self.walks: dict[tuple[Px, int, float], tuple[Followed, Ticks | None]] = {}
        self.minute = self._meridian_minute()
        self._settle_doubled_meridians()

    def on_picture(self, p: Px) -> bool:
        w, h = self.source.size
        m = CORNER_END_PX
        return m <= p[0] <= w - m and m <= p[1] <= h - m

    def known(self, cell: Cell, corner: Corner) -> bool:
        v = self.vertices[cell, corner]
        return all(v.read) and self.on_picture(v.px)

    def _meridian_minute(self) -> float:
        lengths = [
            math.dist(self.vertices[c, (1, 0)].px, self.vertices[c, (0, 0)].px) / 60
            for c in self.rough
            if self.known(c, (1, 0)) and self.known(c, (0, 0))
        ]
        if not lengths:
            raise ValueError("no cell has both corners of a meridian side")
        return statistics.median(lengths)

    def _settle_doubled_meridians(self) -> None:
        """At a border along a meridian every cell there sees both sheets'
        lines, so the vote cannot say whose is whose. The minute ticks along a
        sheet's own parallel, counted from its next meridian, can."""
        settled: dict[tuple[Cell, Corner], Vertex] = {}
        for (cell, corner), v in self.vertices.items():
            lon = cell[1] + corner[1]
            opposite = (cell[0], cell[1] + (1 if corner[1] else -1))
            one_side = len({c[1] for c in v.cells}) == 1
            if not one_side or opposite not in self.rough or not all(v.read):
                continue
            lines = self._meridians_at(v, lon)
            ticks: list[float] = []
            for mate in v.cells:
                row = cell[0] + corner[0] - mate[0]
                if self.known(mate, (row, 1 - corner[1])):
                    side, at_start = _AT_CORNER[row, corner[1]][0]
                    placed, ticked = self.walk(mate, side, not at_start)
                    if ticked:
                        ticks.append(placed[0])
            if len(lines) < 2 or not ticks:
                continue
            x = statistics.median(ticks)
            # A sheet's own line is the one further into it.
            own = max(lines) if corner[1] == 0 else min(lines)
            best = min(
                (abs(line - x) - (OWN_SIDE_PX if line == own else 0.0), line)
                for line in lines
            )[1]
            settled[cell, corner] = Vertex((best, v.px[1]), v.read, v.dissent, v.cells)
        self.vertices.update(settled)
        self.walks.clear()

    def _meridians_at(self, v: Vertex, lon: int) -> list[float]:
        """Where every cell of a vertex sees a meridian, near the one read."""
        seen: list[list[float]] = []
        for cell in sorted(v.cells):
            model = self.rough[cell]
            curve = model.east if cell[1] < lon else model.west
            south = math.dist(curve.b_px, v.px) < math.dist(curve.a_px, v.px)
            heading = _direction(curve, not south)
            hits = line_hits(
                self.source,
                v.px,
                heading,
                (CORNER_START_PX, CORNER_END_PX),
                DOUBLED_PX,
                SLOPES,
                CORNER_MIN_HIT,
            )
            seen.append([v.px[0] - h.offset * heading[1] for h in hits])
        return [
            statistics.fmean([min(xs, key=lambda q: abs(q - x)) for xs in seen])
            for x in seen[0]
            if all(any(abs(q - x) <= VOTE_PX for q in xs) for xs in seen)
        ]

    def expected_minute(self, cell: Cell, side: Side) -> float:
        if side in ("west", "east"):
            return self.minute
        lat = cell[0] + (1 if side == "north" else 0)
        return self.minute * math.cos(math.radians(lat))

    def cut_between(self, a: Px, b: Px) -> tuple[int, int] | None:
        for axis, at in self.cuts:
            lo, hi = sorted((a[axis], b[axis]))
            if lo + CUT_MARGIN_PX < at < hi - CUT_MARGIN_PX:
                return axis, at
        return None

    def walk(
        self, cell: Cell, side: Side, from_start: bool, near: Px | None = None
    ) -> tuple[Px, bool]:
        """The far corner of a side, from the near one: along the line as
        far as it can be seen (the cut, the edge of the picture), then 60
        minutes by its ticks. False when the ticks were not readable and the
        expected scale was used."""
        curve: EdgeCurve = getattr(self.rough[cell], side)
        if near is None:
            near = self.vertices[cell, _ENDS[side][0 if from_start else 1]].px
        heading = _direction(curve, from_start)
        axis = 1 if side in ("west", "east") else 0
        expected = self.expected_minute(cell, side)
        far = near[axis] + heading[axis] * 60 * expected
        stop = min(max(far, 2.0), self.source.size[axis] - 2.0)
        for cut_axis, at in self.cuts:
            if cut_axis == axis and min(near[axis], stop) < at < max(near[axis], stop):
                stop = float(at)
        key = near, axis, math.copysign(1.0, heading[axis])
        if key not in self.walks:
            path = follow_to_cut(self.source, near, heading, axis, stop)
            self.walks[key] = path, read_ticks(self.source, path, expected)
        path, ticks = self.walks[key]
        spacing = expected if ticks is None else ticks.spacing
        return path.at(60 * spacing), ticks is not None

    def _at_border(self, cell: Cell, corner: Corner) -> bool:
        """Whether another sheet's cells lie across the parallel at a corner.
        Where the chart just ends, the printed parallel is the cell's own."""
        row = cell[0] + (1 if corner[0] else -1)
        lon = cell[1] + corner[1]
        across = [(row, lon - 1), (row, lon)]
        own = self.vertices[cell, corner].cells
        return any(c in self.rough for c in across) and not any(
            c in own for c in across
        )

    def corners(
        self, cell: Cell
    ) -> tuple[dict[Corner, Px], set[Side], list[Corner], list[str]]:
        """A cell's corners as its own sheet has them: a corner that could
        not be read, or whose parallel is a paper border, is placed by the
        ticks from the other end of its meridian (from its own end when a cut
        lies between). Also the sides whose printed line is therefore the
        neighbouring sheet's, and what stays in doubt."""
        out = {k: self.vertices[cell, k].px for k in _AT_CORNER}
        hidden: set[Side] = set()
        unread: list[Corner] = []
        doubts: list[str] = []
        for corner, ((par, _), (mer, mer_start)) in _AT_CORNER.items():
            v = self.vertices[cell, corner]
            name = f"{cell[0] + corner[0]}N {cell[1] + corner[1]}E"
            if cell in v.dissent:
                doubts.append(f"{name}: this cell sees a different line")
            border = self._at_border(cell, corner)
            if self.known(cell, corner) and not border:
                continue
            other = (1 - corner[0], corner[1])
            if self.cut_between(v.px, self.vertices[cell, other].px) is not None:
                placed = None if self.known(cell, corner) else self._phase(cell, corner)
            elif self.known(cell, other):
                placed, ticked = self.walk(cell, mer, not mer_start)
                if not ticked:
                    placed = self._phase(cell, corner, placed)
            else:
                placed = None
            if placed is not None:
                if abs(placed[1] - v.px[1]) > BORDER_TICK_PX or not all(v.read):
                    out[corner] = placed
                    hidden.add(par)
            elif not self.known(cell, corner):
                for side, at_start in _AT_CORNER[corner]:
                    start, end = _ENDS[side]
                    if self.known(cell, end if at_start else start):
                        out[corner], _ = self.walk(cell, side, not at_start)
                        break
                if self.on_picture(v.px):
                    unread.append(corner)
                    doubts.append(f"{name}: not read")
        return out, hidden, unread, doubts

    def _phase(self, cell: Cell, corner: Corner, prior: Px | None = None) -> Px | None:
        """A corner whose parallel is not printed, moved along its meridian
        to the nearest minute tick. Good while the prior is within half a
        minute, so the prior is the far corner's word, or the other sheet's line there."""
        mer, at_start = _AT_CORNER[corner][1]
        x, y = self.vertices[cell, corner].px
        across = (cell[0] + (1 if corner[0] else -1), cell[1])
        twin = self.vertices.get((across, (1 - corner[0], corner[1])))
        if prior is not None:
            y = prior[1]
        elif twin is not None and twin.read[0]:
            y = twin.px[1]
        heading = _direction(getattr(self.rough[cell], mer), at_start)
        stop = y + heading[1] * 60 * self.minute
        for axis, at in self.cuts:
            if axis == 1 and min(y, stop) < at < max(y, stop):
                stop = float(at)
        path = follow_to_cut(self.source, (x, y), heading, 1, stop)
        ticks = read_ticks(self.source, path, self.minute, self.minute / 2 - 2)
        return None if ticks is None else path.at(ticks.phase)

    def side(self, a: Px, b: Px, span: tuple[float, float] = (0.0, 1.0)) -> SideRead:
        key = a, b, *span
        if key not in self.sides:
            self.sides[key] = read_side(self.source, a, b, span)
        return self.sides[key]


def _part(
    reader: _Reader,
    cell: Cell,
    corners: Mapping[Corner, Px],
    hidden: set[Side],
    clip: Clip | None,
    unread: Sequence[Corner],
    doubts: Sequence[str],
) -> CellPart:
    """Reads the sides of one part and fits its model."""
    curves: dict[Side, EdgeCurve] = {}
    errors: list[float] = []
    notes = list(doubts)
    blind: list[Side] = []
    for side, (ka, kb) in _ENDS.items():
        a, b = corners[ka], corners[kb]
        span = _span(a, b, clip)
        if span is None or side in hidden:
            blind.append(side)
            continue
        read = reader.side(a, b, span)
        curves[side] = side_curve(a, b, read)
        errors += held_out_px(read)
        if read.missed > MAX_MISSED_SHARE * (read.missed + len(read.points)):
            notes.append(f"{side} side: {read.missed} stations see another line")
    for side in blind:
        a, b = (corners[k] for k in _ENDS[side])
        twin = curves.get(_OPPOSITE[side])
        curves[side] = EdgeCurve(
            a, b, twin.bow if twin else 0.0, 0, twin.skew if twin else 0.0
        )
    model = CellModel(
        cell, curves["south"], curves["east"], curves["north"], curves["west"]
    )
    return CellPart(cell, model, clip, tuple(errors), tuple(notes), tuple(unread))


def _span(a: Px, b: Px, clip: Clip | None) -> tuple[float, float] | None:
    """The stretch of a chord inside `clip`; None when there is none."""
    if clip is None:
        return 0.0, 1.0
    pa, pb = a[clip.axis], b[clip.axis]
    if abs(pb - pa) < 4 * CUT_MARGIN_PX:
        return (0.0, 1.0) if clip.lo <= (pa + pb) / 2 <= clip.hi else None
    ts = sorted(((clip.lo - pa) / (pb - pa), (clip.hi - pa) / (pb - pa)))
    lo, hi = max(0.0, ts[0]), min(1.0, ts[1])
    return (lo, hi) if hi > lo else None


def read_cells(
    source: PixelSource,
    rough: Mapping[Cell, CellModel],
    states: Mapping[str, EdgeState],
    cuts: Iterable[tuple[int, int]] = (),
) -> list[CellPart]:
    """Every cell of `rough`, read off the picture. `rough` only has to be
    nearer to the right line than to the next one; `cuts` are `(axis,
    coordinate)`, axis 0 = x, 1 = y."""
    reader = _Reader(source, rough, states, tuple(cuts))
    out: list[CellPart] = []
    size = source.size
    for cell in sorted(rough):
        corners, hidden, unread, doubts = reader.corners(cell)
        crossing = [
            c
            for a, b in _ENDS.values()
            if (c := reader.cut_between(corners[a], corners[b])) is not None
        ]
        if not crossing:
            out.append(_part(reader, cell, corners, hidden, None, unread, doubts))
            continue
        axis, at = crossing[0]
        if len(crossing) != 2 or crossing[1] != crossing[0]:
            note = "a picture cut leaves this cell through a corner"
            out.append(
                _part(reader, cell, corners, hidden, None, unread, [*doubts, note])
            )
            continue
        long_sides: tuple[Side, Side] = (
            ("west", "east") if axis == 1 else ("south", "north")
        )
        for first in (True, False):
            mine = dict(corners)
            notes = list(doubts)
            for side in long_sides:
                start, end = _ENDS[side]
                near, far = (start, end) if first else (end, start)
                mine[far], ticked = reader.walk(cell, side, first, corners[near])
                if not ticked and reader.on_picture(corners[near]):
                    notes.append(f"{side} side: no minute ticks up to the cut")
            for side, twin in (long_sides, long_sides[::-1]):
                near, far = _ENDS[side] if first else _ENDS[side][::-1]
                near2, far2 = _ENDS[twin] if first else _ENDS[twin][::-1]
                if not reader.on_picture(mine[near]) and reader.on_picture(mine[near2]):
                    (x, y), (x1, y1), (x2, y2) = mine[near], mine[near2], mine[far2]
                    mine[far] = x + x2 - x1, y + y2 - y1
            clip = (
                Clip(axis, 0.0, float(at))
                if first
                else Clip(axis, float(at), float(size[axis]))
            )
            out.append(_part(reader, cell, mine, hidden, clip, unread, notes))
    return out


# --------------------------------------------------------------------------
# The whole chart.
# --------------------------------------------------------------------------

#: The bar for `good`, over every station against a curve it took no part in:
#: U20's 50 m median, and its 150 m for 95% of the stations rather than for
#: every single one. U20 set "max" when a cell had 15-50 traced samples; now
#: it has ~88, and the paper itself has waves a smooth side cannot follow. The
#: maximum is still reported.
GOOD_MEDIAN_M = 50.0
GOOD_P95_M = 150.0
#: This many times either bar is `bad`.
BAD_FACTOR = 3.0


def _judge(part: CellPart, metres_per_px: float) -> tuple[ResidualStats, Verdict, str]:
    errors = sorted(e * metres_per_px for e in part.held_out_px)
    stats = ResidualStats.from_values(errors)
    if not errors:
        return stats, "needs_click", "no printed line read on any side"
    p95 = errors[min(len(errors) - 1, int(0.95 * len(errors)))]
    detail = (
        f"held-out median {stats.median_m:.0f} m, 95% within {p95:.0f} m, "
        f"max {stats.max_m:.0f} m"
    )
    worst = max(stats.median_m / GOOD_MEDIAN_M, p95 / GOOD_P95_M)
    if worst > BAD_FACTOR:
        return stats, "bad", detail
    if part.doubts:
        return stats, "needs_click", f"{detail}; {'; '.join(part.doubts)}"
    return stats, ("good" if worst <= 1.0 else "needs_click"), detail


def cell_fits(
    source: PixelSource,
    survey: Survey,
    overrides: Mapping[str, Override],
    clicks: Sequence[Mapping[str, Any]],
    metres_per_px: float,
) -> list[CellFitResult]:
    """The per-cell fit of the whole chart, read off the picture: one result
    per cell, two where the picture is cut through it. A cell the survey saw
    too little of to know its lines keeps its rough result and its request."""
    states = fit_states(survey, overrides)
    rough = rough_fits(survey, overrides, clicks, metres_per_px)
    models = {c: r.model for c, r in rough.items() if r.model is not None}
    parts = read_cells(
        source,
        models,
        states,
        [(1 if c.axis == "row" else 0, c.at) for c in survey.cuts],
    )
    out = [r for c, r in rough.items() if c not in models]
    for part in parts:
        stats, verdict, reason = _judge(part, metres_per_px)
        ask: RequestedClick | None = None
        if part.unread and (part.clip is None or part.clip.lo == 0.0):
            ask = requested_click(part.cell, part.unread[0], states)
        four = (part.model.south, part.model.east, part.model.north, part.model.west)
        out.append(
            CellFitResult(
                cell=part.cell,
                model=part.model,
                n_sides=sum(1 for s in four if s.n_samples > 0),
                held_out=stats,
                check_errors=(),
                verdict=verdict,
                reason=reason,
                requested_click=ask,
                clip=part.clip,
            )
        )
    return sorted(out, key=lambda r: (r.cell, r.clip.lo if r.clip else 0.0))
