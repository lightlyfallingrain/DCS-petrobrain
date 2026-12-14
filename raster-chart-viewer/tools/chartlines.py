"""Printed-line localisation on a RasterCharts mosaic (plan
`plans/hq-chart-layers/plan.md`, "Stage 2, revised (U10/U11)", Stage 2.1).

Video game add-on context: the chart is DCS World's in-game RasterCharts
picture; nothing here touches real hardware.

This is the precise line localiser of gate run 4, rebuilt from its
description in `plans/hq-chart-layers/stage2-gate-run4-progress.md` (the
scratch copy was lost on a reboot) and committed this time:

- **Line localiser.** For a short segment of a *predicted* line, sample an
  ink-score strip across it (`sample_strip`), average along the line into a
  cross-line profile, take the peak and refine it by centroid. A segment
  is accepted only with contrast >= `MIN_CONTRAST`, one dominant peak, a
  FWHM <= `MAX_FWHM_PX` and coverage >= `MIN_COVERAGE` along it.
- **Jogs.** The offset of a crossing line on either side of a crossing,
  from the nearest accepted segment on each side (`crossing_jogs`).
- **1' ticks.** Short marks along a measured line, one per minute of arc
  (`localise_ticks`).
- **Seam signs, raw.** Per segment: the second profile peak (a doubled
  line) and the background colour either side (a tint step). Turning them
  into a seam verdict is `raster_chart_viewer.paper_sheets`' job.
- **Corner reading (U20 correction 4).** Every cell's own 4 corners, read
  directly off the chart's own ink along that cell's own two sides only
  (`read_corners`) -- a half-line ridge search outward from each corner,
  never a far-field chord's own extrapolation. Grouping cells that share a
  paper sheet and voting across their own readings is
  `raster_chart_viewer.paper_sheets.resolve_corners`'s job, pure and cheap
  enough to redo per `--watch` poll; this module's own reading is the
  expensive pixel pass, cached with the survey (`Survey.corners`).

Pillow only, no numpy (U13 allowed numpy here; it is not needed, because
Pillow's affine resample and box reduce do the per-pixel work in C, and a
Pillow-only module keeps these tests in the subproject's own venv).

**Coordinates are continuous chart px**: pixel `(i, j)` covers
`[i, i+1) x [j, j+1)`, so its centre is `(i + 0.5, j + 0.5)` -- the same
convention as Pillow's resampler and OpenSeadragon's image coordinates.

Decodes tiles from the installed zip, read-only and in memory, through
`discovery`/`mosaic`/`ddsmip` (`ChartPixelSource`).
"""

from __future__ import annotations

import math
import statistics
from array import array
from collections import OrderedDict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, cast

from PIL import Image, ImageChops, ImageStat

from raster_chart_viewer.calibration import RESULTS_SCHEMA
from raster_chart_viewer.chartfit_solve import (
    ChartControl,
    ProjectionModel,
    fit_projection_model,
    initial_projection_model,
)
from raster_chart_viewer.ddsmip import decode_mip
from raster_chart_viewer.discovery import ReadTileBytes, TileLocation
from raster_chart_viewer.mosaic import TILE_SIZE_PX, MosaicGrid
from raster_chart_viewer.paper_sheets import (
    Cell,
    CellFitResult,
    Corner,
    CornerRead,
    EdgeCurve,
    EdgeState,
    GridEdge,
    Override,
    SeamSigns,
    TintStep,
    assemble_sheets,
    bookkeeping_states,
    cell_edges,
    classify_edge,
    doubled_sign,
    edge_between,
    edge_is_seam,
    effective_state,
    fit_cells,
    jog_sign,
    resolve_corners,
    sheet_boundary,
    tint_sign,
    tint_step,
)
from raster_chart_viewer.tilename import TileKey

Px = tuple[float, float]
Layer = Literal["rgb", "black", "teal"]

# --------------------------------------------------------------------------
# Thresholds. Tool-side constants: the tuning loader exists only in
# body-layer (root `CLAUDE.md`), so they are plain module constants.
# --------------------------------------------------------------------------

#: A profile peak must stand this far (ink-score units, 0-255) above the
#: profile's median to count as a line. Run 4's figure.
MIN_CONTRAST = 25.0
#: A printed graticule line is 2-4 px wide; wider is a blob or a label.
#: Run 4's figure.
MAX_FWHM_PX = 8.0
#: Fraction of the segment's length along which the ink must be present
#: at the peak. Run 4's figure.
MIN_COVERAGE = 0.75
#: A second profile peak at or above this fraction of the main peak's
#: contrast means the profile has no single dominant line.
DOMINANCE_RATIO = 0.5
#: A second peak this close or closer is the same line (a thick or
#: anti-aliased stroke), never a second one.
SECOND_PEAK_MIN_SEP_PX = 3.0
#: Background strips for the tint sign: this far either side of the line,
#: starting `TINT_GAP_PX` off it so the line's own ink stays out.
TINT_STRIP_PX = 30
TINT_GAP_PX = 5
#: A pixel scoring above this on either ink layer is ink, never background.
TINT_INK_SCORE = 40


# --------------------------------------------------------------------------
# Ink scores.
# --------------------------------------------------------------------------


def black_score(rgb: Image.Image) -> Image.Image:
    """Dark, neutral ink: `(255 - max) - (max - min)`, clipped at 0. Black
    and dark grey score high; dark red roads, blue rivers and the
    background tints do not, because the chroma term cancels them."""
    r, g, b = rgb.convert("RGB").split()
    hi = ImageChops.lighter(ImageChops.lighter(r, g), b)
    lo = ImageChops.darker(ImageChops.darker(r, g), b)
    return ImageChops.subtract(ImageChops.invert(hi), ImageChops.subtract(hi, lo))


def teal_score(rgb: Image.Image) -> Image.Image:
    """Teal UTM-grid ink: `min(g - r, b - r)`, clipped at 0."""
    r, g, b = rgb.convert("RGB").split()
    return ImageChops.darker(ImageChops.subtract(g, r), ImageChops.subtract(b, r))


# --------------------------------------------------------------------------
# Pixel sources.
# --------------------------------------------------------------------------


class PixelSource(Protocol):
    """Chart pixels by window. `window` returns an image of exactly
    `(box[2] - box[0], box[3] - box[1])`, zero (no ink, black RGB)
    wherever the mosaic has no tile."""

    @property
    def size(self) -> tuple[int, int]: ...

    def window(self, layer: Layer, box: tuple[int, int, int, int]) -> Image.Image: ...


def _layer_of(rgb: Image.Image, layer: Layer) -> Image.Image:
    if layer == "rgb":
        return rgb
    if layer == "black":
        return black_score(rgb)
    return teal_score(rgb)


class ImagePixelSource:
    """A whole chart held as one RGB image -- the synthetic charts the
    tests draw."""

    def __init__(self, rgb: Image.Image) -> None:
        self._layers: dict[Layer, Image.Image] = {
            "rgb": rgb.convert("RGB"),
            "black": black_score(rgb),
            "teal": teal_score(rgb),
        }

    @property
    def size(self) -> tuple[int, int]:
        width, height = self._layers["rgb"].size
        return width, height

    def window(self, layer: Layer, box: tuple[int, int, int, int]) -> Image.Image:
        return self._layers[layer].crop(box)


class ChartPixelSource:
    """The installed chart, decoded tile by tile on demand and kept in an
    LRU of `max_tiles` tiles per layer. `reader` reads one tile's DDS bytes
    (`discovery.batch_tile_reader()`); the zip is only ever read."""

    def __init__(
        self,
        grid: MosaicGrid,
        tiles: dict[TileKey, TileLocation],
        reader: ReadTileBytes,
        max_tiles: int = 160,
    ) -> None:
        self._grid = grid
        self._tiles = tiles
        self._reader = reader
        self._max_tiles = max_tiles
        self._cache: OrderedDict[tuple[int, int, Layer], Image.Image | None] = (
            OrderedDict()
        )

    @property
    def size(self) -> tuple[int, int]:
        return (
            self._grid.tiles_wide * TILE_SIZE_PX,
            self._grid.tiles_tall * TILE_SIZE_PX,
        )

    def _tile(self, col: int, row: int, layer: Layer) -> Image.Image | None:
        key = (col, row, layer)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        image: Image.Image | None
        if layer == "rgb":
            tile_key = self._grid.key_at(col, row)
            image = (
                None
                if tile_key is None
                else decode_mip(self._reader(self._tiles[tile_key]), 0).convert("RGB")
            )
        else:
            rgb = self._tile(col, row, "rgb")
            image = None if rgb is None else _layer_of(rgb, layer)
        self._cache[key] = image
        while len(self._cache) > self._max_tiles * 3:
            self._cache.popitem(last=False)
        return image

    def window(self, layer: Layer, box: tuple[int, int, int, int]) -> Image.Image:
        c0, r0, c1, r1 = box
        mode = "RGB" if layer == "rgb" else "L"
        out = Image.new(mode, (c1 - c0, r1 - r0), 0)
        for trow in range(max(0, r0 // TILE_SIZE_PX), (r1 - 1) // TILE_SIZE_PX + 1):
            for tcol in range(max(0, c0 // TILE_SIZE_PX), (c1 - 1) // TILE_SIZE_PX + 1):
                tile = self._tile(tcol, trow, layer)
                if tile is None:
                    continue
                tx0, ty0 = tcol * TILE_SIZE_PX, trow * TILE_SIZE_PX
                crop_box = (
                    max(c0, tx0) - tx0,
                    max(r0, ty0) - ty0,
                    min(c1, tx0 + TILE_SIZE_PX) - tx0,
                    min(r1, ty0 + TILE_SIZE_PX) - ty0,
                )
                if crop_box[2] <= crop_box[0] or crop_box[3] <= crop_box[1]:
                    continue
                out.paste(
                    tile.crop(crop_box),
                    (crop_box[0] + tx0 - c0, crop_box[1] + ty0 - r0),
                )
        return out


# --------------------------------------------------------------------------
# Strips and profiles.
# --------------------------------------------------------------------------


def _unit(p0: Px, p1: Px) -> tuple[float, float, float]:
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy)
    if length <= 0.0:
        raise ValueError(f"degenerate segment {p0} -> {p1}")
    return dx / length, dy / length, length


def normal_of(p0: Px, p1: Px) -> Px:
    """The segment's unit normal, `(d_y, -d_x)`: east for a segment drawn
    southward, north for one drawn eastward."""
    dx, dy, _ = _unit(p0, p1)
    return dy, -dx


def sample_strip(
    source: PixelSource,
    layer: Layer,
    p0: Px,
    p1: Px,
    off_lo: int,
    off_hi: int,
) -> Image.Image:
    """Resample the chart along `p0 -> p1` into a strip whose rows run
    along the segment (row `i` at distance `i + 0.5` from `p0`) and whose
    columns are the integer normal offsets `off_lo..off_hi`. Score layers
    come back as mode `F`, `rgb` as `RGB`; bilinear."""
    dx, dy, length = _unit(p0, p1)
    nx, ny = dy, -dx
    rows = max(1, round(length))
    cols = off_hi - off_lo + 1
    corners = [
        (p[0] + o * nx, p[1] + o * ny) for p in (p0, p1) for o in (off_lo, off_hi)
    ]
    wx0 = math.floor(min(c[0] for c in corners)) - 2
    wy0 = math.floor(min(c[1] for c in corners)) - 2
    wx1 = math.ceil(max(c[0] for c in corners)) + 2
    wy1 = math.ceil(max(c[1] for c in corners)) + 2
    window = source.window(layer, (wx0, wy0, wx1, wy1))
    if layer != "rgb":
        window = window.convert("F")
    # Output pixel centre (X, Y) = (x + 0.5, y + 0.5) samples the chart at
    # p0 + Y * d + (off_lo + X - 0.5) * n; Pillow passes centres in and
    # samples with centres at i + 0.5, the module's own convention.
    data = (
        nx,
        dx,
        p0[0] - wx0 + (off_lo - 0.5) * nx,
        ny,
        dy,
        p0[1] - wy0 + (off_lo - 0.5) * ny,
    )
    return window.transform(
        (cols, rows), Image.Transform.AFFINE, data, Image.Resampling.BILINEAR
    )


def _column_means(strip: Image.Image) -> list[float]:
    reduced = strip.resize((strip.width, 1), Image.Resampling.BOX)
    return [float(reduced.getpixel((x, 0))) for x in range(strip.width)]  # type: ignore[arg-type]


@dataclass(frozen=True, slots=True)
class Profile:
    """One cross-line profile's verdict. `offset` is the refined peak's
    normal offset from the segment's own centre line, in px."""

    offset: float
    contrast: float
    fwhm: float
    coverage: float
    #: The strongest other peak within `DOUBLED_MAX_SEP_PX` and further
    #: than `SECOND_PEAK_MIN_SEP_PX` away (offset, its contrast as a
    #: fraction of the main peak's, its coverage), or `None` when there
    #: is no other local maximum there.
    second_offset: float | None
    second_ratio: float
    second_coverage: float
    accepted: bool
    reason: str

    @property
    def doubled(self) -> bool:
        """Two comparable, continuous lines side by side: the hidden
        neighbour sheet's neatline peeking through at a seam."""
        return (
            self.second_offset is not None
            and self.contrast >= MIN_CONTRAST
            and self.second_ratio >= DOMINANCE_RATIO
            and self.second_coverage >= MIN_COVERAGE
        )


#: The doubled-line sign's range: a second line 3-60 px from the first
#: (plan, "The sheet map"). Also the range over which a profile must have
#: one dominant peak.
DOUBLED_MAX_SEP_PX = 60


def _coverage(strip: Image.Image, index: int, threshold: float) -> float:
    """Fraction of the strip's rows whose ink at column `index` (+-1)
    reaches `threshold`."""
    lo = max(0, index - 1)
    hi = min(strip.width, index + 2)
    band = strip.crop((lo, 0, hi, strip.height))
    width = band.width
    pixels = array("f", band.tobytes())
    covered = sum(
        1
        for y in range(band.height)
        if max(pixels[y * width : (y + 1) * width]) >= threshold
    )
    return covered / band.height


def analyse_profile(
    values: Sequence[float],
    off_lo: int,
    strip: Image.Image | None = None,
    peak_range: tuple[int, int] | None = None,
) -> Profile:
    """Peak, contrast, FWHM, dominance and (given the strip) coverage of
    one cross-line profile. The main peak is looked for within the index
    range `peak_range` (inclusive; default all of it), a competing one
    anywhere within `DOUBLED_MAX_SEP_PX` of it. Pure apart from reading
    `strip`'s pixels."""
    n = len(values)
    background = statistics.median(values)
    first, last = (0, n - 1) if peak_range is None else peak_range
    first, last = max(0, first), min(n - 1, last)
    peak = max(range(first, last + 1), key=lambda k: values[k])
    contrast = values[peak] - background
    half = background + contrast / 2.0
    left = float(peak)
    k = peak
    while k > 0 and values[k - 1] > half:
        k -= 1
    if k > 0:
        a, b = values[k - 1], values[k]
        left = (k - 1) + (half - a) / (b - a) if b != a else float(k)
    else:
        left = 0.0
    k = peak
    while k < n - 1 and values[k + 1] > half:
        k += 1
    if k < n - 1:
        a, b = values[k], values[k + 1]
        right = k + (a - half) / (a - b) if a != b else float(k)
    else:
        right = float(n - 1)
    fwhm = right - left
    radius = max(2, math.ceil(fwhm / 2.0))
    weight = 0.0
    moment = 0.0
    for j in range(max(0, peak - radius), min(n, peak + radius + 1)):
        w = max(0.0, values[j] - half)
        weight += w
        moment += w * j
    centre = moment / weight if weight > 0.0 else float(peak)
    min_sep = max(SECOND_PEAK_MIN_SEP_PX, fwhm)
    second: int | None = None
    for j in range(
        max(1, peak - DOUBLED_MAX_SEP_PX), min(n - 1, peak + DOUBLED_MAX_SEP_PX + 1)
    ):
        if abs(j - peak) <= min_sep:
            continue
        is_peak = values[j] >= values[j - 1] and values[j] >= values[j + 1]
        if is_peak and (second is None or values[j] > values[second]):
            second = j
    second_ratio = (
        (values[second] - background) / contrast
        if second is not None and contrast > 0.0
        else 0.0
    )
    coverage = 1.0
    second_coverage = 0.0
    if strip is not None and contrast > 0.0:
        coverage = _coverage(strip, peak, half)
        if second is not None:
            second_half = background + (values[second] - background) / 2.0
            second_coverage = _coverage(strip, second, second_half)
    reason = ""
    if contrast < MIN_CONTRAST:
        reason = "contrast"
    elif fwhm > MAX_FWHM_PX:
        reason = "fwhm"
    elif peak <= max(1, first) or peak >= min(n - 2, last):
        # The maximum sits on the search range's edge: the real peak, if
        # any, is outside it.
        reason = "edge"
    elif coverage < MIN_COVERAGE:
        reason = "coverage"
    elif second_ratio >= DOMINANCE_RATIO:
        reason = "not_dominant"
    return Profile(
        offset=off_lo + centre,
        contrast=contrast,
        fwhm=fwhm,
        coverage=coverage,
        second_offset=None if second is None else float(off_lo + second),
        second_ratio=second_ratio,
        second_coverage=second_coverage,
        accepted=reason == "",
        reason=reason,
    )


def localise(
    source: PixelSource,
    layer: Layer,
    p0: Px,
    p1: Px,
    centre_offset: float,
    half_window: int,
    dominance_px: int = DOUBLED_MAX_SEP_PX,
) -> Profile:
    """Localise the printed line near `p0 -> p1`: the main peak within
    `half_window` of `centre_offset`, judged for dominance against
    anything within `dominance_px` of it. The returned `offset` is
    relative to `p0 -> p1` itself, not to `centre_offset`."""
    base = round(centre_offset)
    reach = half_window + dominance_px + 2
    off_lo, off_hi = base - reach, base + reach
    strip = sample_strip(source, layer, p0, p1, off_lo, off_hi)
    centre_index = base - off_lo
    return analyse_profile(
        _column_means(strip),
        off_lo,
        strip,
        (centre_index - half_window, centre_index + half_window),
    )


def side_colours(
    source: PixelSource, p0: Px, p1: Px, line_offset: float
) -> tuple[tuple[float, float, float], tuple[float, float, float]] | None:
    """Median background colour in a `TINT_STRIP_PX` strip on the
    negative-normal side and on the positive-normal side of the measured
    line, excluding ink. `None` when either side has too few background
    pixels to say."""
    base = round(line_offset)
    out: list[tuple[float, float, float]] = []
    for lo, hi in (
        (base - TINT_GAP_PX - TINT_STRIP_PX, base - TINT_GAP_PX),
        (base + TINT_GAP_PX, base + TINT_GAP_PX + TINT_STRIP_PX),
    ):
        rgb = sample_strip(source, "rgb", p0, p1, lo, hi)
        ink = ImageChops.lighter(black_score(rgb), teal_score(rgb))
        channels: list[list[int]] = [[], [], []]
        rgb_bytes = rgb.tobytes()
        ink_bytes = ink.tobytes()
        for i, s in enumerate(ink_bytes):
            r, g, b = rgb_bytes[3 * i], rgb_bytes[3 * i + 1], rgb_bytes[3 * i + 2]
            if s <= TINT_INK_SCORE and (r or g or b):
                channels[0].append(r)
                channels[1].append(g)
                channels[2].append(b)
        if len(channels[0]) < (rgb.width * rgb.height) // 4:
            return None
        out.append(
            (
                float(statistics.median(channels[0])),
                float(statistics.median(channels[1])),
                float(statistics.median(channels[2])),
            )
        )
    return out[0], out[1]


# --------------------------------------------------------------------------
# Segments along the graticule, and the survey.
# --------------------------------------------------------------------------

#: Length of one localiser segment along its line, px. Run 4 used about 200.
SEGMENT_PX = 200.0
#: Segments start this far from a crossing, so the crossing line's own ink
#: and its label stay out of the profile.
CROSSING_GAP_PX = 15.0


@dataclass(frozen=True, slots=True)
class SegmentSample:
    """One localiser segment: its predicted ends and what was measured."""

    edge: GridEdge
    index: int
    t0: float
    t1: float
    p0: Px
    p1: Px
    profile: Profile
    #: Background colours (negative-normal side, positive-normal side) for
    #: the tint sign; `None` when not measured or not measurable.
    sides: tuple[tuple[float, float, float], tuple[float, float, float]] | None

    @property
    def normal(self) -> Px:
        return normal_of(self.p0, self.p1)

    def measured(self, t: float) -> Px:
        """The measured line's position at fraction `t` along this
        segment's predicted chord (`0` = `p0`)."""
        nx, ny = self.normal
        o = self.profile.offset
        return (
            self.p0[0] + (self.p1[0] - self.p0[0]) * t + o * nx,
            self.p0[1] + (self.p1[1] - self.p0[1]) * t + o * ny,
        )

    @property
    def mid(self) -> Px:
        return self.measured(0.5)


Predict = Callable[[float, float], Px]


def edge_segments(
    edge: GridEdge, predict: Predict
) -> list[tuple[float, float, Px, Px]]:
    """The edge cut into `SEGMENT_PX`-long pieces, `CROSSING_GAP_PX` clear
    of both crossings: `(t0, t1, p0, p1)` with the ends predicted by
    `predict(lat, lon)`, so a curved printed line is followed piecewise."""
    a = predict(*edge.latlon_at(0.0))
    b = predict(*edge.latlon_at(1.0))
    span = math.hypot(b[0] - a[0], b[1] - a[1])
    if span <= 3.0 * CROSSING_GAP_PX:
        return []
    gap = CROSSING_GAP_PX / span
    count = max(1, round((span - 2.0 * CROSSING_GAP_PX) / SEGMENT_PX))
    step = (1.0 - 2.0 * gap) / count
    out: list[tuple[float, float, Px, Px]] = []
    for i in range(count):
        t0 = gap + i * step
        t1 = t0 + step
        out.append((t0, t1, predict(*edge.latlon_at(t0)), predict(*edge.latlon_at(t1))))
    return out


def _inside(size: tuple[int, int], p: Px, margin: float) -> bool:
    return margin <= p[0] <= size[0] - margin and margin <= p[1] <= size[1] - margin


#: Accepted offsets more than this far from their edge's robust trend are
#: re-localised around the trend, or dropped.
TREND_TOLERANCE_PX = 4.0


def _robust_trend(points: Sequence[tuple[float, float]]) -> tuple[float, float] | None:
    """`offset = a + b * t` through `(t, offset)` pairs, by the median of
    pairwise slopes (Theil-Sen). `None` with fewer than two points."""
    if len(points) < 2:
        return None
    slopes = [
        (o2 - o1) / (t2 - t1)
        for i, (t1, o1) in enumerate(points)
        for (t2, o2) in points[i + 1 :]
        if t2 != t1
    ]
    if not slopes:
        return None
    b = statistics.median(slopes)
    a = statistics.median(o - b * t for t, o in points)
    return a, b


def survey_edge(
    source: PixelSource,
    edge: GridEdge,
    predict: Predict,
    half_window: int,
    *,
    layer: Layer = "black",
    refine_window: int = 8,
    with_sides: bool = True,
) -> list[SegmentSample]:
    """Localise every segment of one edge in two passes: first within
    `half_window` of the prediction; then each segment again within
    `refine_window` of the edge's robust offset trend (an edge's printed
    line is continuous between its crossings, so its offset from a smooth
    prediction is smooth too). Pass-1 picks that disagree with the trend
    are replaced by the pass-2 pick, or rejected as `off_trend`."""
    size = source.size
    pieces = [
        piece
        for piece in edge_segments(edge, predict)
        if _inside(size, piece[2], 1.0) and _inside(size, piece[3], 1.0)
    ]
    first = [
        localise(source, layer, p0, p1, 0.0, half_window) for (_, _, p0, p1) in pieces
    ]
    trend = _robust_trend(
        [
            ((t0 + t1) / 2.0, prof.offset)
            for (t0, t1, _, _), prof in zip(pieces, first, strict=True)
            if prof.accepted
        ]
    )
    out: list[SegmentSample] = []
    for i, ((t0, t1, p0, p1), prof) in enumerate(zip(pieces, first, strict=True)):
        final = prof
        if trend is not None:
            expected = trend[0] + trend[1] * (t0 + t1) / 2.0
            final = localise(source, layer, p0, p1, expected, refine_window)
            if final.accepted and abs(final.offset - expected) > TREND_TOLERANCE_PX:
                final = _rejected(final, "off_trend")
        elif prof.accepted:
            # A lone accepted segment has nothing to agree with.
            final = _rejected(prof, "no_trend")
        sides = side_colours(source, p0, p1, final.offset) if with_sides else None
        out.append(SegmentSample(edge, i, t0, t1, p0, p1, final, sides))
    return out


def _rejected(prof: Profile, reason: str) -> Profile:
    return Profile(
        offset=prof.offset,
        contrast=prof.contrast,
        fwhm=prof.fwhm,
        coverage=prof.coverage,
        second_offset=prof.second_offset,
        second_ratio=prof.second_ratio,
        second_coverage=prof.second_coverage,
        accepted=False,
        reason=reason,
    )


# --------------------------------------------------------------------------
# Jogs at crossings.
# --------------------------------------------------------------------------

#: The jog at a crossing uses the nearest accepted segment within this many
#: segments of it on each side; further away the extrapolation is not the
#: "first segment" run 4 measured.
JOG_MAX_SEGMENTS = 3


@dataclass(frozen=True, slots=True)
class CrossingJog:
    """The jogs at whole-degree crossing (`lat`, `lon`), px.

    - `meridian_px`: the meridian's column south of the parallel minus
      north of it, both taken at the crossing's row.
    - `parallel_px`: the parallel's row east of the meridian minus west of
      it, both taken at the crossing's column.

    `None` where either side has no accepted segment close enough."""

    lat: int
    lon: int
    meridian_px: float | None
    parallel_px: float | None
    #: How many of the four line ends were measured next to the crossing
    #: rather than extrapolated (`near_crossing_point`).
    measured_ends: int = 0


def end_point(samples: Sequence[SegmentSample], at_start: bool) -> Px | None:
    """Where the edge's measured line meets the crossing at its start
    (`t = 0`) or end (`t = 1`): the accepted segments among the
    `JOG_MAX_SEGMENTS` nearest that crossing give the measured offset as a
    straight-line function of `t` (one segment: a constant), extrapolated
    to the crossing and applied along the nearest segment's normal. So a
    printed line tilted against the prediction still meets the crossing
    where it really does. `None` with no accepted segment close enough."""
    ordered = list(samples) if at_start else list(reversed(samples))
    near = [s for s in ordered[:JOG_MAX_SEGMENTS] if s.profile.accepted]
    if not near:
        return None
    t_end = 0.0 if at_start else 1.0
    points = [((s.t0 + s.t1) / 2.0, s.profile.offset) for s in near]
    if len(points) >= 2:
        mean_t = sum(t for t, _ in points) / len(points)
        mean_o = sum(o for _, o in points) / len(points)
        var = sum((t - mean_t) ** 2 for t, _ in points)
        slope = (
            sum((t - mean_t) * (o - mean_o) for t, o in points) / var
            if var > 0.0
            else 0.0
        )
        offset = mean_o + slope * (t_end - mean_t)
    else:
        offset = points[0][1]
    base = _chord_at(near[0], t_end)
    nx, ny = near[0].normal
    return base[0] + offset * nx, base[1] + offset * ny


def _chord_at(sample: SegmentSample, t: float) -> Px:
    """The segment's predicted chord, extended to edge fraction `t`."""
    a, b = sample.p0, sample.p1
    f = (t - sample.t0) / (sample.t1 - sample.t0)
    return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f


#: The short segment measured right next to a crossing for its jog: this
#: long, starting `CROSSING_GAP_PX` off the crossing. Short, because a
#: printed line can bend by several px over the last 200 px before a
#: crossing (measured: meridian 37E north of 31N, about 5 px).
JOG_SEGMENT_PX = 60.0
#: The near-crossing line is looked for this close to where the edge's
#: own segments extrapolate it, with dominance judged this far out --
#: tight, because a crossing's label sits a few px beside the line.
JOG_WINDOW_PX = 6
JOG_DOMINANCE_PX = 10


def near_crossing_point(
    source: PixelSource,
    samples: Sequence[SegmentSample],
    at_start: bool,
    layer: Layer = "black",
) -> tuple[Px, bool] | None:
    """Where the edge's printed line meets the crossing at its start or
    end: measured on a `JOG_SEGMENT_PX` segment next to the crossing,
    looking where `end_point` extrapolates it. Returns the point and
    whether it was measured there (`False`: the extrapolation, because
    the short segment found no clean line). `None` with no estimate."""
    estimate = end_point(samples, at_start)
    if estimate is None:
        return None
    ordered = list(samples) if at_start else list(reversed(samples))
    nearest = next(s for s in ordered if s.profile.accepted)
    t_end = 0.0 if at_start else 1.0
    base = _chord_at(nearest, t_end)
    dx, dy, _ = _unit(nearest.p0, nearest.p1)
    sign = 1.0 if at_start else -1.0
    near_d, far_d = CROSSING_GAP_PX, CROSSING_GAP_PX + JOG_SEGMENT_PX
    a = (base[0] + sign * near_d * dx, base[1] + sign * near_d * dy)
    b = (base[0] + sign * far_d * dx, base[1] + sign * far_d * dy)
    p0, p1 = (a, b) if at_start else (b, a)
    nx, ny = dy, -dx
    expected = (estimate[0] - base[0]) * nx + (estimate[1] - base[1]) * ny
    prof = localise(
        source, layer, p0, p1, expected, JOG_WINDOW_PX, dominance_px=JOG_DOMINANCE_PX
    )
    if not prof.accepted:
        return estimate, False
    return (base[0] + prof.offset * nx, base[1] + prof.offset * ny), True


#: Where one edge's printed line meets each of its two crossings (start,
#: end), with whether that point was measured next to the crossing.
EdgeEnds = tuple[tuple[Px, bool] | None, tuple[Px, bool] | None]


def edge_ends(source: PixelSource, samples: Sequence[SegmentSample]) -> EdgeEnds:
    return (
        near_crossing_point(source, samples, at_start=True),
        near_crossing_point(source, samples, at_start=False),
    )


def crossing_jogs(ends: dict[str, EdgeEnds], lat: int, lon: int) -> CrossingJog:
    """Jogs at one crossing from the line ends of the edges around it
    (`ends` keyed by `GridEdge.key`). A meridian edge is drawn north ->
    south and a parallel west -> east, so this crossing is the end of the
    edge arriving at it and the start of the one leaving."""
    none: EdgeEnds = (None, None)
    north = ends.get(GridEdge("meridian", lon, lat).key, none)[1]
    south = ends.get(GridEdge("meridian", lon, lat - 1).key, none)[0]
    west = ends.get(GridEdge("parallel", lat, lon - 1).key, none)[1]
    east = ends.get(GridEdge("parallel", lat, lon).key, none)[0]
    meridian = None if north is None or south is None else south[0][0] - north[0][0]
    parallel = None if west is None or east is None else east[0][1] - west[0][1]
    measured = sum(1 for p in (north, south, west, east) if p is not None and p[1])
    return CrossingJog(lat, lon, meridian, parallel, measured)


#: Each cell's own 4 corners, as `(d_lat, d_lon)` offsets from its own
#: south-west corner -- `paper_sheets._SIDES_FOR_CORNER`'s own
#: convention, repeated here rather than imported so this module's own
#: pixel-reading loop does not need that module's `Side` plumbing.
_CORNER_OFFSETS: tuple[Corner, ...] = ((0, 0), (0, 1), (1, 0), (1, 1))

#: `_dark_ridge`'s own flank distances, px either side of a candidate
#: line pixel -- ported from the corner-reading prototype (evidence
#: directory `corner-reading-2026-12-14`, `corners.py`'s own `ridge`),
#: which tried both and kept the better of the two per pixel.
RIDGE_OFFSETS_PX: tuple[int, ...] = (4, 5)
#: A ridge pixel (how much more `black_score` rates it than both its
#: flanks) must clear this to count as a hit in the half-line scan
#: below. First cut, same figure the prototype's own cruder brightness-
#: difference ridge used -- re-measured against the real Syria 32m
#: chart (`implementation.md`'s "corner reading" section has the
#: number this was checked against).
CORNER_RIDGE_HIT_SCORE = 22.0
#: The half-line search's own offset reach, length and starting gap
#: off the corner, px -- the prototype's own figures (`corners.py`'s
#: `halfline`, default `reach=60, start=10, length=64`): close enough
#: to the corner that the search still reads *this* cell's own line,
#: short enough that a short, unrelated feature (a tick, a label) does
#: not accumulate the coverage a real printed line does.
CORNER_SEARCH_REACH_PX = 60
CORNER_SEARCH_START_PX = 10
CORNER_SEARCH_LENGTH_PX = 64
#: Slope corrections tried around the seed slope at each offset --
#: loose enough to track a real line's own small curvature near the
#: corner without the search becoming a second, independent line fit.
CORNER_SLOPE_DELTAS: tuple[float, ...] = (-0.04, -0.02, 0.0, 0.02, 0.04)
#: A `(off, slope)` combination needs at least this many in-bounds
#: sample points along the half-line before its hit fraction counts at
#: all -- most of `CORNER_SEARCH_START_PX..CORNER_SEARCH_LENGTH_PX`'s
#: own 55 steps, so a half-line that runs mostly off the chart or off
#: the window is not scored on the few steps it happens to have.
CORNER_SEARCH_MIN_SAMPLES = 40
#: A half-line's own hit fraction must clear this to be a peak at all.
CORNER_PEAK_MIN_HIT_FRACTION = 0.72
#: Two peaks nearer than this (px, along the offset axis) are the same
#: line, never two.
CORNER_PEAK_MIN_SEP_PX = 5.0
#: A peak's own refined offset is the mean of every candidate within
#: this much of its own score and this many px of its own offset --
#: the prototype's own figures (`corners.py`'s `peaks`).
CORNER_PEAK_REFINE_SCORE_TOLERANCE = 0.06
CORNER_PEAK_REFINE_RADIUS_PX = 2.5
#: Half the corner-reading window, px: the half-line search above
#: needs the offset axis to range the corner's prior +- `reach`
#: (60) and the along-line axis to range it +- `length` (64), each
#: with a few px of ridge margin (`RIDGE_OFFSETS_PX`) -- 75 covers
#: both with room to spare, well under the prototype's own more
#: generous (and untried-smaller) 110.
CORNER_WINDOW_HALF_PX = 75
#: The corner reader re-centres its window on its own latest estimate
#: and re-reads at most this many times (`_read_corner`) -- the first
#: pass alone is normally enough (the TM rough prior the first window
#: is centred on is rarely more than a few tens of px off), but a
#: prior further away than the search reach needs the window moved to
#: actually see the real line.
CORNER_MAX_ITERATIONS = 3
#: ... stopping early once a re-read moves by less than this many px.
CORNER_CONVERGE_PX = 2.0
#: `_local_slope`'s own two sample points either side of a corner, in
#: degrees -- small enough to stay local, far enough apart that the
#: projection model's own px/degree scale does not lose precision.
CORNER_SLOPE_SAMPLE_DEG = 0.05


def _dark_ridge(scored: Image.Image, vertical: bool) -> list[list[float]]:
    """Per pixel of `scored` (an ink-score image, `black_score`-shaped:
    high means dark, chroma-cancelled ink): how much more it scores
    than *both* its flanks `RIDGE_OFFSETS_PX` away across the direction
    being searched for -- `vertical=True` flanks left/right (to find a
    vertical line), `False` flanks up/down. High only where the centre
    sits on a real ink ridge and neither flank does; a parallel road or
    a second nearby line, itself just as inky, scores near 0 as its own
    flank cancels the centre's advantage. Ported from the corner-
    reading prototype (evidence directory `corner-reading-2026-12-14`,
    `corners.py`'s own `ridge`), generalised from that prototype's raw
    per-channel brightness to this module's own chroma-aware
    `black_score` -- the prototype's own measure would have scored a
    dark but colour-cancelled feature (a red road, a blue river) as
    highly as the real graticule line; `black_score` already exists in
    this module exactly to tell those apart (`black_score`'s own
    docstring) and every other line measurement here already uses it."""
    width, height = scored.size
    px = scored.load()
    assert px is not None
    rows = [
        [float(px[x, y]) for x in range(width)]  # type: ignore[arg-type]
        for y in range(height)
    ]
    out = [[0.0] * width for _ in range(height)]
    for y in range(height):
        row = rows[y]
        for x in range(width):
            best = 0.0
            for d in RIDGE_OFFSETS_PX:
                if vertical:
                    xa, xb = x - d, x + d
                    if 0 <= xa and xb < width:
                        best = max(best, row[x] - max(row[xa], row[xb]))
                else:
                    ya, yb = y - d, y + d
                    if 0 <= ya and yb < height:
                        best = max(best, rows[y][x] - max(rows[ya][x], rows[yb][x]))
            out[y][x] = best
    return out


def _half_line_scan(
    ridge: Sequence[Sequence[float]],
    vertical: bool,
    sign: int,
    slope0: float,
    p0: float,
    q0: float,
) -> list[tuple[float, float, float]]:
    """For every candidate perpendicular offset `off` (half-px steps
    across `CORNER_SEARCH_REACH_PX` either side of `p0`) and slope
    (`slope0` plus each of `CORNER_SLOPE_DELTAS`): the fraction of
    `ridge`'s own values along the half-line `p = p0 + off + s * (q -
    q0)`, `q = q0 + sign * t` for `t` in
    `CORNER_SEARCH_START_PX..CORNER_SEARCH_LENGTH_PX`, that clear
    `CORNER_RIDGE_HIT_SCORE` -- scored into `ridge`, window-local px,
    `vertical=True` indexing it `[row(q)][col(p)]`, `False`
    `[row(p)][col(q)]` (`ridge` is always `[row][col]`; which axis is
    which flips with the direction being searched). `sign` is which
    way from the corner this cell's own interior lies -- the half-line
    never crosses to the other side. Returns one `(hit_fraction, off,
    slope)` per `off`, the best of the 5 slopes tried, in the same
    `off` order `_half_line_peaks` needs (ascending). Ported from the
    corner-reading prototype's own `corners.py halfline`."""
    n_q = len(ridge) if vertical else (len(ridge[0]) if ridge else 0)
    n_p = len(ridge[0]) if vertical else len(ridge)
    steps = round(2 * CORNER_SEARCH_REACH_PX)
    out: list[tuple[float, float, float]] = []
    for step in range(-steps, steps + 1):
        off = step / 2.0
        best = (0.0, off, slope0)
        for delta in CORNER_SLOPE_DELTAS:
            slope = slope0 + delta
            hits = 0
            total = 0
            for t in range(CORNER_SEARCH_START_PX, CORNER_SEARCH_LENGTH_PX + 1):
                q = q0 + sign * t
                p = p0 + off + slope * (q - q0)
                qi, pi = round(q), round(p)
                if not (0 <= qi < n_q and 0 <= pi < n_p):
                    continue
                total += 1
                value = ridge[qi][pi] if vertical else ridge[pi][qi]
                if value >= CORNER_RIDGE_HIT_SCORE:
                    hits += 1
            if total >= CORNER_SEARCH_MIN_SAMPLES and hits / total > best[0]:
                best = (hits / total, off, slope)
        out.append(best)
    return out


def _half_line_peaks(
    scores: Sequence[tuple[float, float, float]],
) -> list[tuple[float, float, float]]:
    """`scores` (`_half_line_scan`'s own output), reduced to its own
    distinct peaks (at least `CORNER_PEAK_MIN_SEP_PX` apart in `off`),
    highest hit-fraction first, each refined to the mean `off` of every
    candidate within `CORNER_PEAK_REFINE_SCORE_TOLERANCE` of its own
    score and `CORNER_PEAK_REFINE_RADIUS_PX` of its own `off` -- a
    sub-half-px estimate from a half-px-stepped search. Ported from the
    corner-reading prototype's own `corners.py peaks`."""
    candidates = sorted(
        (s for s in scores if s[0] >= CORNER_PEAK_MIN_HIT_FRACTION),
        key=lambda s: -s[0],
    )
    out: list[tuple[float, float, float]] = []
    for candidate in candidates:
        if any(abs(candidate[1] - kept[1]) <= CORNER_PEAK_MIN_SEP_PX for kept in out):
            continue
        near = [
            s
            for s in scores
            if s[0] >= candidate[0] - CORNER_PEAK_REFINE_SCORE_TOLERANCE
            and abs(s[1] - candidate[1]) <= CORNER_PEAK_REFINE_RADIUS_PX
        ]
        out.append((candidate[0], sum(s[1] for s in near) / len(near), candidate[2]))
    return out


def _local_slope(
    model: ProjectionModel, lat: float, lon: float, along_lat: bool
) -> float:
    """The printed line's own local slope at `(lat, lon)`, straight
    from `model`'s own derivative there -- never a fitted curve. This
    only seeds `_half_line_scan`'s own search direction, which then
    refines the position itself by brute force over
    `CORNER_SLOPE_DELTAS` around this seed, the same "rough,
    position-independent bootstrap" role `paper_sheets._rough_chord`
    plays for a whole edge (its own docstring), here for one corner's
    own local direction instead. `along_lat=True`: the meridian's own
    `dx/dy` (two points at `lat` +- `CORNER_SLOPE_SAMPLE_DEG`, same
    `lon`); `False`: the parallel's own `dy/dx` (two points at `lon`
    +-, same `lat`)."""
    d = CORNER_SLOPE_SAMPLE_DEG
    if along_lat:
        a = model.latlon_to_px(lat - d, lon)
        b = model.latlon_to_px(lat + d, lon)
        dy = b[1] - a[1]
        return (b[0] - a[0]) / dy if dy else 0.0
    a = model.latlon_to_px(lat, lon - d)
    b = model.latlon_to_px(lat, lon + d)
    dx = b[0] - a[0]
    return (b[1] - a[1]) / dx if dx else 0.0


def _read_corner(
    source: PixelSource,
    layer: Layer,
    prior: Px,
    meridian_slope: float,
    parallel_slope: float,
    row_sign: int,
    col_sign: int,
) -> CornerRead:
    """One cell's own corner, read directly off the chart (U20
    correction 4): `x` from the meridian's own half-line search
    (`row_sign`: which way along the meridian this cell's interior
    lies), `y` from the parallel's (`col_sign`), independently -- see
    `paper_sheets.CornerRead`'s own docstring for why never blended,
    and for why **every** peak that clears the search's own bar is
    kept (U20 correction 5), not collapsed to the single best-scoring
    one here as U20 correction 4 shipped -- that collapse is what let
    a tick row, a road or a neighbouring sheet's own line win a
    corner outright, with nothing left for `paper_sheets.resolve_
    corners`' own cross-cell vote to recover with. Iterates,
    re-centring the window on its own *top* candidate each pass, when
    the prior is far enough from the truth that one `CORNER_WINDOW_
    HALF_PX`-wide window does not reach it (`CORNER_MAX_ITERATIONS`,
    `CORNER_CONVERGE_PX`) -- the final pass's own full candidate list
    is what gets returned, re-centring itself still only ever needs
    one estimate to chase."""
    size = source.size
    x, y = prior
    x_peaks: list[tuple[float, float, float]] = []
    y_peaks: list[tuple[float, float, float]] = []
    c0 = r0 = 0
    x0 = y0 = 0.0
    for _ in range(CORNER_MAX_ITERATIONS):
        c0, r0 = round(x) - CORNER_WINDOW_HALF_PX, round(y) - CORNER_WINDOW_HALF_PX
        c1, r1 = c0 + 2 * CORNER_WINDOW_HALF_PX, r0 + 2 * CORNER_WINDOW_HALF_PX
        if c1 <= 0 or r1 <= 0 or c0 >= size[0] or r0 >= size[1]:
            break
        window = source.window(layer, (c0, r0, c1, r1))
        x0, y0 = x - c0, y - r0
        x_peaks = _half_line_peaks(
            _half_line_scan(
                _dark_ridge(window, True), True, row_sign, meridian_slope, x0, y0
            )
        )
        y_peaks = _half_line_peaks(
            _half_line_scan(
                _dark_ridge(window, False), False, col_sign, parallel_slope, y0, x0
            )
        )
        new_x = c0 + x0 + x_peaks[0][1] if x_peaks else None
        new_y = r0 + y0 + y_peaks[0][1] if y_peaks else None
        if new_x is None and new_y is None:
            break
        moved = max(
            abs(new_x - x) if new_x is not None else 0.0,
            abs(new_y - y) if new_y is not None else 0.0,
        )
        x = new_x if new_x is not None else x
        y = new_y if new_y is not None else y
        if moved < CORNER_CONVERGE_PX:
            break
    xs = tuple(c0 + x0 + off for _score, off, _slope in x_peaks)
    ys = tuple(r0 + y0 + off for _score, off, _slope in y_peaks)
    return CornerRead(xs, ys, prior)


def read_corners(
    source: PixelSource,
    cells: Iterable[Cell],
    model: ProjectionModel,
    layer: Layer = "black",
) -> dict[tuple[Cell, Corner], CornerRead]:
    """U20 correction 4: every cell's own direct reading of each of its
    4 corners (`plan.md`'s own section; `implementation.md`'s "corner
    reading"), from the chart's own printed ink, extending only along
    that cell's own two sides there (`_read_corner`) -- so two cells on
    opposite sides of a seam are read from their own paper
    independently, and a cell sharing a non-seam corner with up to 3
    others is read exactly the way every one of them is, with no
    preference given to any one cell's own position
    (`paper_sheets.resolve_corners` decides how to combine them,
    afterward and offline).

    The search starts from `model`'s own raw TM prediction at every
    corner. U20 correction 5 tried seeding this from the cell's own
    already-measured samples instead -- both a whole-edge chord
    (`paper_sheets._cell_corners`' own intersection) and a purely local
    one (`near_crossing_point`'s short-segment extrapolation,
    `edge_ends`). On the real Syria 32m survey, each seed flipped
    *which* of two cells sharing an ambiguous vertex read the wrong
    one of two real, similarly-dark lines ~20-30 px apart (32N 39E, 33N
    39E, 31N 39E: every seed, including the raw prediction, left at
    least one side of the pair wrong, just a different side each
    time) -- the ambiguity is in the chart's own ink at an isolated
    corner with no sheet-mate to cross-check against, not in the
    prior's own accuracy, so a better seed only moves which side is
    wrong rather than removing the wrongness. Reverted rather than
    kept as an unused option (`implementation.md`, "corner reading,
    U20 correction 5"); the surviving fix is `corner_quality_report`'s
    own measured-gap figure, which reports exactly this disagreement
    rather than silently picking a side.

    The one pixel-reading pass in this correction -- every cell, every
    corner, up to `CORNER_MAX_ITERATIONS` window decodes each -- meant
    to be run once and cached with the survey (`Survey.corners`,
    `survey_to_json`), never re-run per `--watch` poll the way
    `paper_sheets.resolve_corners` is (that module stays pure and
    offline-half; this one does the actual pixel work, like the rest
    of this module)."""
    out: dict[tuple[Cell, Corner], CornerRead] = {}
    for cell in cells:
        for rel in _CORNER_OFFSETS:
            lat, lon = cell[0] + rel[0], cell[1] + rel[1]
            prior = model.latlon_to_px(float(lat), float(lon))
            row_sign = 1 if rel[0] == 1 else -1
            col_sign = 1 if rel[1] == 0 else -1
            out[(cell, rel)] = _read_corner(
                source,
                layer,
                prior,
                _local_slope(model, float(lat), float(lon), True),
                _local_slope(model, float(lat), float(lon), False),
                row_sign,
                col_sign,
            )
    return out


def corner_quality_report(
    cell_fits: Mapping[Cell, CellFitResult],
    states: Mapping[str, EdgeState],
    measured: Mapping[tuple[int, int], Px],
    metres_per_px: float,
) -> list[dict[str, object]]:
    """The desk check `fit_cells`' own held-out check cannot do, because
    it only ever scores a side against *its own* samples
    (`implementation.md`, "Desk check, first look": "The held-out
    check cannot see this: it scores only where a line was traced"):
    for every whole-degree corner with no seam at it (`edge_is_seam`,
    same definition `paper_sheets.fit_cells`/`resolve_corners` read),
    how far apart the cells sharing it still place it
    (`disagreement_m`, the quantity the original bug report measured
    as "24 corners, 150 m-1.9 km"), and how far every one of those
    cells' own corner sits from the chart's own printed crossing,
    measured independently of any cell's fit (`measured_gap_m`, `None`
    when nothing nearby was directly measured at all).

    **A report, never a second gate**: nothing here feeds back into
    `fit_cells`' own verdict, so a number this prints is never the one
    a later change quietly tunes to pass. A corner with only one cell
    reading it gets `disagreement_m: 0.0` (nothing to disagree with)
    but keeps its own `measured_gap_m` -- the one check that still
    applies to a single, unconfirmed side."""
    corner_views: dict[tuple[int, int], list[Px]] = {}
    for cell, fit in cell_fits.items():
        if fit.model is None:
            continue
        lat, lon = cell
        m = fit.model
        for corner, px in (
            ((lat, lon), m.south.a_px),
            ((lat, lon + 1), m.south.b_px),
            ((lat + 1, lon), m.west.a_px),
            ((lat + 1, lon + 1), m.north.b_px),
        ):
            corner_views.setdefault(corner, []).append(px)

    out: list[dict[str, object]] = []
    for corner in sorted(corner_views):
        lat, lon = corner
        incident = (
            GridEdge("meridian", lon, lat - 1).key,
            GridEdge("meridian", lon, lat).key,
            GridEdge("parallel", lat, lon - 1).key,
            GridEdge("parallel", lat, lon).key,
        )
        if any(edge_is_seam(key, states) for key in incident):
            continue
        pts = corner_views[corner]
        disagreement_px = 0.0
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                disagreement_px = max(
                    disagreement_px,
                    math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1]),
                )
        measured_pt = measured.get(corner)
        measured_gap_px = (
            max(math.hypot(p[0] - measured_pt[0], p[1] - measured_pt[1]) for p in pts)
            if measured_pt is not None
            else None
        )
        out.append(
            {
                "lat": lat,
                "lon": lon,
                "cells": len(pts),
                "disagreement_m": round(disagreement_px * metres_per_px, 1),
                "measured_gap_m": None
                if measured_gap_px is None
                else round(measured_gap_px * metres_per_px, 1),
            }
        )
    return out


# --------------------------------------------------------------------------
# 1' ticks.
# --------------------------------------------------------------------------

#: Tick marks are looked for in a band this far from the measured line, on
#: one side at a time: past the line's own ink, within a minute tick's
#: length.
TICK_BAND_PX = (3, 9)
#: A tick must stand this far above the along-line profile's median.
TICK_MIN_CONTRAST = 25.0


@dataclass(frozen=True, slots=True)
class Tick:
    """One tick: its distance along the segment from `p0` (px), the side
    (+1 positive normal, -1 negative) and its contrast."""

    along_px: float
    side: int
    contrast: float


def localise_ticks(
    source: PixelSource,
    p0: Px,
    p1: Px,
    line_offset: float,
    spacing_px: float,
    *,
    layer: Layer = "black",
) -> list[Tick]:
    """Ticks along the measured line `p0 -> p1` (shifted by `line_offset`
    along its normal): on each side, the band `TICK_BAND_PX` off the line
    is averaged across into an along-line profile, and peaks at least
    `0.6 * spacing_px` apart that clear `TICK_MIN_CONTRAST` are ticks,
    refined by centroid."""
    base = round(line_offset)
    ticks: list[Tick] = []
    for side in (1, -1):
        lo, hi = TICK_BAND_PX
        off_lo, off_hi = (base + lo, base + hi) if side > 0 else (base - hi, base - lo)
        strip = sample_strip(source, layer, p0, p1, off_lo, off_hi)
        reduced = strip.resize((1, strip.height), Image.Resampling.BOX)
        values = [float(reduced.getpixel((0, y))) for y in range(strip.height)]  # type: ignore[arg-type]
        if len(values) < 3:
            continue
        background = statistics.median(values)
        min_gap = 0.6 * spacing_px
        candidates = sorted(
            (
                y
                for y in range(1, len(values) - 1)
                if values[y] >= values[y - 1]
                and values[y] >= values[y + 1]
                and values[y] - background >= TICK_MIN_CONTRAST
            ),
            key=lambda y: -values[y],
        )
        chosen: list[int] = []
        for y in candidates:
            if all(abs(y - c) >= min_gap for c in chosen):
                chosen.append(y)
        for y in sorted(chosen):
            half = background + (values[y] - background) / 2.0
            weight = 0.0
            moment = 0.0
            for j in range(max(0, y - 3), min(len(values), y + 4)):
                w = max(0.0, values[j] - half)
                weight += w
                moment += w * j
            centre = moment / weight if weight > 0.0 else float(y)
            ticks.append(Tick(centre + 0.5, side, values[y] - background))
    return sorted(ticks, key=lambda t: (t.side, t.along_px))


def minute_spacing_px(sample: SegmentSample) -> float:
    """Chart px per minute of arc along `sample`'s edge, from its own
    predicted length: one degree is 60 ticks."""
    length = math.hypot(sample.p1[0] - sample.p0[0], sample.p1[1] - sample.p0[1])
    return length / ((sample.t1 - sample.t0) * 60.0)


# --------------------------------------------------------------------------
# Image cuts (U20 correction 5): the printed picture itself can disagree
# with itself across a whole row or column, independently of any seam
# between paper sheets -- `Cut`'s own docstring.
# --------------------------------------------------------------------------

#: Candidate cut positions are checked this often on each axis -- coarse
#: enough that a whole-chart scan finishes in one desk-tool pass; a real
#: cut's own score stands out by a wide enough margin (see
#: `CUT_MIN_SCORE`) that missing the exact row/col by less than this
#: costs nothing, since nothing downstream needs sub-pixel placement of
#: the cut itself.
CUT_SCAN_STEP_PX = 512
#: Each strip scored against a candidate spans this many px along the
#: chart, taken every `CUT_STRIP_STEP_PX`.
CUT_STRIP_SPAN_PX = 1024
CUT_STRIP_STEP_PX = 1024
#: Half the window height/width scored around a candidate -- must clear
#: every `CUT_CONTROL_OFFSETS_PX` entry plus `CUT_COMPARE_PX`.
CUT_WINDOW_HALF_PX = 150
#: Rows (or columns) compared on each side of the candidate boundary.
CUT_COMPARE_PX = 3
#: A strip whose content varies less than this (std, 0-255) carries no
#: content (open sea, a blank margin) and is skipped.
CUT_STRIP_MIN_STD = 3.0
#: Offsets either side of the candidate boundary used to estimate a
#: strip's own ordinary local jumpiness, away from the boundary itself
#: (`cuts2.py`'s prototype scan's own control points, ported).
CUT_CONTROL_OFFSETS_PX = (24, 36, 48, 60, 108, 120, 132, 144)
#: A candidate's median discontinuity-vs-control ratio, over every
#: scored strip, must clear this to be reported as a cut at all -- the
#: real Syria 32m cut (row 24576) scored 1.69; every other candidate on
#: both axes scored <=1.09 (2026-12-14 survey,
#: `research/2026-12-14-chart-image-cut.md`), so this sits with margin
#: either side of both.
CUT_MIN_SCORE = 1.3


@dataclass(frozen=True, slots=True)
class Cut:
    """A place where the printed chart picture itself disagrees with
    itself -- not a seam between paper sheets (`paper_sheets.
    EdgeState`, a *verdict* about two cells' own fits), but the picture
    itself joining two scans that do not match where they meet, so
    printed lines visibly step sideways crossing it and nearby content
    can repeat or go missing (2026-12-14, Syria 32m: image row 24576,
    9 meridians each stepping tens of px, the letters "VB" printed on
    both sides). `axis="row"`: `at` is an image y, and the picture
    above and below disagree. `axis="col"`: an image x, left and
    right. `score`: `detect_cuts`'s own median ratio, kept for the
    report; never re-checked against `CUT_MIN_SCORE` after detection."""

    axis: Literal["row", "col"]
    at: int
    score: float


def _band_profile(window: Image.Image, offset: int, width: int) -> Image.Image:
    """`window`'s own rows `offset..offset+width`, collapsed to one row
    by area averaging -- a profile along the window's own width."""
    band = window.crop((0, offset, window.width, offset + width))
    return band.resize((window.width, 1), Image.Resampling.BOX)


def _band_jump(window: Image.Image, at: int) -> float:
    """Mean grey-level jump between `CUT_COMPARE_PX` rows immediately
    above window-row `at` and `CUT_COMPARE_PX` immediately below --
    `d(k)` in `cuts2.py`'s own prototype scan, ported."""
    above = _band_profile(window, at - CUT_COMPARE_PX, CUT_COMPARE_PX)
    below = _band_profile(window, at + 1, CUT_COMPARE_PX)
    return float(ImageStat.Stat(ImageChops.difference(above, below)).mean[0])


def _cut_strip(
    source: PixelSource, axis: Literal["row", "col"], at: int, start: int, span: int
) -> Image.Image:
    """The strip straddling image coordinate `at` on `axis`, from
    `start` to `start + span` along the chart's other axis, oriented so
    `_band_jump`'s own row-wise logic always applies across the
    boundary being tested (a `col` strip is read wide then
    transposed) -- grayscale, any out-of-chart part zero
    (`PixelSource.window`'s own contract)."""
    if axis == "row":
        box = (start, at - CUT_WINDOW_HALF_PX, start + span, at + CUT_WINDOW_HALF_PX)
        return source.window("rgb", box).convert("L")
    box = (at - CUT_WINDOW_HALF_PX, start, at + CUT_WINDOW_HALF_PX, start + span)
    return source.window("rgb", box).convert("L").transpose(Image.Transpose.TRANSPOSE)


def detect_cuts(source: PixelSource) -> tuple[Cut, ...]:
    """Every place the chart picture itself disagrees with itself
    across a whole row or column (`Cut`'s own docstring) -- a generic
    scan, nothing Syria-specific: every `CUT_SCAN_STEP_PX` candidate on
    both axes, scored by how much larger its own discontinuity
    (`_band_jump`, at the window's own centre) is than a set of control
    offsets away from it, median over every strip with real content
    (`cuts2.py`'s own prototype scan, ported from numpy to Pillow).
    Sorted by score descending; only candidates clearing
    `CUT_MIN_SCORE` are returned."""
    size = source.size
    out: list[Cut] = []
    axes: tuple[Literal["row", "col"], ...] = ("row", "col")
    for axis in axes:
        across = size[1] if axis == "row" else size[0]
        along = size[0] if axis == "row" else size[1]
        for at in range(CUT_SCAN_STEP_PX, across, CUT_SCAN_STEP_PX):
            ratios: list[float] = []
            for start in range(0, along, CUT_STRIP_STEP_PX):
                span = min(CUT_STRIP_SPAN_PX, along - start)
                if span <= 0:
                    continue
                strip = _cut_strip(source, axis, at, start, span)
                if ImageStat.Stat(strip).stddev[0] < CUT_STRIP_MIN_STD:
                    continue
                centre = strip.height // 2
                at_jump = _band_jump(strip, centre)
                controls = [
                    _band_jump(strip, centre + sign * off)
                    for off in CUT_CONTROL_OFFSETS_PX
                    for sign in (1, -1)
                ]
                baseline = statistics.median(controls)
                ratios.append(at_jump / (baseline + 0.5))
            if not ratios:
                continue
            score = statistics.median(ratios)
            if score >= CUT_MIN_SCORE:
                out.append(Cut(axis, at, round(score, 2)))
    out.sort(key=lambda c: c.score, reverse=True)
    return tuple(out)


def cells_crossing_cut(
    cut: Cut,
    model: ProjectionModel,
    lat_range: tuple[int, int],
    lon_range: tuple[int, int],
) -> list[Cell]:
    """Every 1-degree cell whose own predicted pixel extent straddles
    `cut.at` (`model`'s raw prediction at its own 4 corners -- plenty
    for flagging which cells need splitting; not a measurement of the
    cut's own position within a cell, which is `read_side_stations`'
    own job, not yet built -- `implementation.md`, "U20 correction 5,
    corner reading"). A `row` cut straddles a cell whose own predicted
    corners span `cut.at` in y; a `col` cut, in x."""
    (lat0, lat1), (lon0, lon1) = lat_range, lon_range
    out: list[Cell] = []
    for lat in range(lat0, lat1):
        for lon in range(lon0, lon1):
            corners = [
                model.latlon_to_px(float(lat + d_lat), float(lon + d_lon))
                for d_lat in (0, 1)
                for d_lon in (0, 1)
            ]
            values = [p[1] if cut.axis == "row" else p[0] for p in corners]
            if min(values) < cut.at < max(values):
                out.append((lat, lon))
    return out


# --------------------------------------------------------------------------
# The whole graticule: survey, seam evidence, traces, the results document.
# --------------------------------------------------------------------------

#: The projection shape the survey's predictions start from: TM lon0, run
#: 4's best fit (plan, "The model"). The first pass refits it.
SURVEY_TM_LON0_DEG = 39.1
#: First pass: how far from the seed model's prediction a line is looked
#: for. The Syria seed crossings sit up to ~70 px off a TM fit through them.
FIRST_PASS_WINDOW_PX = 100
#: Second pass, around the model refitted to the first pass: the jogs (up
#: to ~60 px) are what that model cannot follow.
SECOND_PASS_WINDOW_PX = 50
#: Bumped whenever the survey's method or output changes, so a cached
#: survey from older code is never reused. 3 (U20 correction 5):
#: `Survey.corners` now carries every candidate per axis, not one.
SURVEY_VERSION = 3


@dataclass(frozen=True, slots=True)
class SeedCrossing:
    """An operator-read graticule crossing: whole-degree `lat`/`lon` and
    its chart px, read off a crop (runs 1-4's method)."""

    lat: int
    lon: int
    px: Px


def parse_seed(raw: object) -> list[SeedCrossing]:
    """`{"crossings": [{"lat", "lon", "px": [col, row]}, ...]}` -> at least
    three crossings with whole-degree, finite values; `TypeError` for a
    wrong shape, `ValueError` for a wrong value."""
    if not isinstance(raw, dict) or not isinstance(raw.get("crossings"), list):
        raise TypeError("seed file needs a 'crossings' list")
    out: list[SeedCrossing] = []
    for item in raw["crossings"]:
        if not isinstance(item, dict):
            raise TypeError(f"seed crossing is not an object: {item!r}")
        lat, lon, px = item.get("lat"), item.get("lon"), item.get("px")
        if (
            not isinstance(lat, int)
            or not isinstance(lon, int)
            or isinstance(lat, bool)
            or isinstance(lon, bool)
            or not -90 <= lat <= 90
            or not -180 <= lon <= 180
        ):
            raise ValueError(f"seed crossing needs whole-degree lat/lon: {item!r}")
        if (
            not isinstance(px, list)
            or len(px) != 2
            or not all(
                isinstance(v, (int, float))
                and not isinstance(v, bool)
                and math.isfinite(v)
                for v in px
            )
        ):
            raise ValueError(f"seed crossing needs a finite px pair: {item!r}")
        out.append(SeedCrossing(lat, lon, (float(px[0]), float(px[1]))))
    if len(out) < 3:
        raise ValueError(f"seed needs at least 3 crossings, got {len(out)}")
    return out


@dataclass(frozen=True, slots=True)
class Survey:
    """Every whole-degree graticule edge of one mosaic, localised: the
    samples per edge (`GridEdge.key`, drawing order), where each edge's
    line meets its two crossings, the jog at every crossing, the global
    model the predictions came from (`ProjectionModel` -- a *predictor*
    only, never the chart fit), (U20 correction 4) every cell's own
    direct corner readings (`read_corners`) -- the one pixel-reading
    pass expensive enough to cache here rather than redo per
    `build_results` call -- and (U20 correction 5) every place the
    chart picture itself disagrees with itself (`detect_cuts`, also a
    pixel-reading pass, same reasoning). Both default to empty so
    every pre-correction caller (most of this module's own tests) is
    unaffected."""

    model: ProjectionModel
    size: tuple[int, int]
    lat_range: tuple[int, int]
    lon_range: tuple[int, int]
    edges: dict[str, list[SegmentSample]]
    ends: dict[str, EdgeEnds]
    jogs: dict[tuple[int, int], CrossingJog]
    corners: dict[tuple[Cell, Corner], CornerRead] = field(default_factory=dict)
    cuts: tuple[Cut, ...] = ()

    def accepted(self) -> int:
        return sum(1 for v in self.edges.values() for s in v if s.profile.accepted)


def graticule_range(
    model: ProjectionModel, size: tuple[int, int]
) -> tuple[tuple[int, int], tuple[int, int]]:
    """Whole-degree latitude and longitude ranges (inclusive) that cover
    the mosaic's four corners under `model`."""
    corners = [model.px_to_latlon(c, r) for c in (0.0, size[0]) for r in (0.0, size[1])]
    lats = [c[0] for c in corners]
    lons = [c[1] for c in corners]
    return (
        (math.floor(min(lats)), math.ceil(max(lats))),
        (math.floor(min(lons)), math.ceil(max(lons))),
    )


def all_edges(lat_range: tuple[int, int], lon_range: tuple[int, int]) -> list[GridEdge]:
    (lat0, lat1), (lon0, lon1) = lat_range, lon_range
    return [
        GridEdge("meridian", lon, lat)
        for lon in range(lon0, lon1 + 1)
        for lat in range(lat0, lat1)
    ] + [
        GridEdge("parallel", lat, lon)
        for lat in range(lat0, lat1 + 1)
        for lon in range(lon0, lon1)
    ]


def _survey_pass(
    source: PixelSource,
    edges: Sequence[GridEdge],
    model: ProjectionModel,
    window: int,
    with_sides: bool,
) -> dict[str, list[SegmentSample]]:
    out: dict[str, list[SegmentSample]] = {}
    for edge in edges:
        samples = survey_edge(
            source, edge, model.latlon_to_px, window, with_sides=with_sides
        )
        if samples:
            out[edge.key] = samples
    return out


def _controls(edges: dict[str, list[SegmentSample]]) -> list[ChartControl]:
    return [
        ChartControl(px=s.mid, kind=s.edge.kind, value=float(s.edge.value), group=key)
        for key, samples in edges.items()
        for s in samples
        if s.profile.accepted
    ]


def _secondary_controls(edges: dict[str, list[SegmentSample]]) -> list[ChartControl]:
    """The hidden neighbour sheet's own neatline, wherever a segment's
    profile shows two comparable, continuous lines (`profile.doubled`):
    the per-cell fit's "measured jog" for whichever side of a seam the
    dominant, `_controls`-measured line does not belong to
    (`paper_sheets.fit_cells`)."""
    out: list[ChartControl] = []
    for key, samples in edges.items():
        for s in samples:
            if not s.profile.accepted or not s.profile.doubled:
                continue
            assert s.profile.second_offset is not None  # `.doubled` implies this
            nx, ny = s.normal
            mx = s.p0[0] + (s.p1[0] - s.p0[0]) * 0.5
            my = s.p0[1] + (s.p1[1] - s.p0[1]) * 0.5
            px = (
                mx + s.profile.second_offset * nx,
                my + s.profile.second_offset * ny,
            )
            out.append(
                ChartControl(
                    px=px, kind=s.edge.kind, value=float(s.edge.value), group=key
                )
            )
    return out


def survey_graticule(
    source: PixelSource,
    seed: Sequence[SeedCrossing],
    log: Callable[[str], None] | None = None,
) -> Survey:
    """Localise every whole-degree graticule edge of the mosaic: predict
    from the seed (TM at `SURVEY_TM_LON0_DEG`, affine through the seed
    crossings), survey within `FIRST_PASS_WINDOW_PX`, refit the global
    model to every accepted sample, survey again within
    `SECOND_PASS_WINDOW_PX`, measure every crossing, then (U20
    correction 4) read every data cell's own 4 corners directly off the
    chart (`read_corners`) and (U20 correction 5) scan the whole mosaic
    for a cut in the picture itself (`detect_cuts`) -- both expensive
    pixel-reading passes this function's own cache
    (`fit_chart.load_or_survey`) exists to spare a later
    `calibrate --watch` click from repeating."""
    say = log or (lambda _msg: None)
    model = initial_projection_model(
        "tmerc", SURVEY_TM_LON0_DEG, [(s.px, float(s.lat), float(s.lon)) for s in seed]
    )
    lat_range, lon_range = graticule_range(model, source.size)
    edges = all_edges(lat_range, lon_range)
    first = _survey_pass(source, edges, model, FIRST_PASS_WINDOW_PX, with_sides=False)
    controls = _controls(first)
    say(f"first pass: {len(controls)} accepted samples on {len(first)} edges")
    model = fit_projection_model(controls, model).model
    say(f"refitted predictor: TM lon0 {model.shape:.3f}")
    second = _survey_pass(source, edges, model, SECOND_PASS_WINDOW_PX, with_sides=True)
    ends = {key: edge_ends(source, samples) for key, samples in second.items()}
    jogs = {
        (lat, lon): crossing_jogs(ends, lat, lon)
        for lat in range(lat_range[0], lat_range[1] + 1)
        for lon in range(lon_range[0], lon_range[1] + 1)
    }
    cells = _data_cells_from_edges(second)
    corners = read_corners(source, cells, model)
    say(f"corner reading: {len(cells)} cells, {len(corners)} corner reads")
    cuts = detect_cuts(source)
    say(f"cut scan: {len(cuts)} cut(s) found")
    survey = Survey(
        model, source.size, lat_range, lon_range, second, ends, jogs, corners, cuts
    )
    say(f"second pass: {survey.accepted()} accepted samples on {len(second)} edges")
    return survey


# --- the survey as JSON, for the tool's on-disk cache ----------------------


def _px_json(p: Px | None) -> list[float] | None:
    return None if p is None else [p[0], p[1]]


def _finite_float(v: object) -> float:
    """`float(v)`, refusing `NaN`/`Infinity`/`-Infinity` -- the tool's own
    on-disk survey cache (keyed by content hash, read only by the
    process that wrote it) is otherwise outside the untrusted-input
    boundary root `CLAUDE.md`'s "every float that crosses a boundary"
    rule names, but a corrupted or hand-edited cache file should still
    fail loudly here rather than carrying a non-finite value into the
    seam/jog arithmetic downstream (`edge_evidence`, `jog_sign`)."""
    value = float(cast(Any, v))
    if not math.isfinite(value):
        raise ValueError(f"non-finite value in survey cache: {v!r}")
    return value


def _px_load(v: object) -> Px:
    if not isinstance(v, list) or len(v) != 2:
        raise ValueError(f"bad px {v!r}")
    return _finite_float(v[0]), _finite_float(v[1])


def survey_to_json(survey: Survey) -> dict[str, object]:
    def sample(s: SegmentSample) -> dict[str, object]:
        p = s.profile
        return {
            "index": s.index,
            "t": [s.t0, s.t1],
            "p0": _px_json(s.p0),
            "p1": _px_json(s.p1),
            "profile": [
                p.offset,
                p.contrast,
                p.fwhm,
                p.coverage,
                p.second_offset,
                p.second_ratio,
                p.second_coverage,
                p.reason,
            ],
            "sides": None if s.sides is None else [list(s.sides[0]), list(s.sides[1])],
        }

    def end(e: tuple[Px, bool] | None) -> list[object] | None:
        return None if e is None else [_px_json(e[0]), e[1]]

    def corner(read: CornerRead) -> dict[str, object]:
        return {
            "xs": list(read.xs),
            "ys": list(read.ys),
            "prior": _px_json(read.prior),
        }

    return {
        "version": SURVEY_VERSION,
        "model": {"kind": survey.model.kind, "params": survey.model.params()},
        "size": list(survey.size),
        "lat_range": list(survey.lat_range),
        "lon_range": list(survey.lon_range),
        "edges": {k: [sample(s) for s in v] for k, v in survey.edges.items()},
        "ends": {k: [end(v[0]), end(v[1])] for k, v in survey.ends.items()},
        "jogs": [
            [j.lat, j.lon, j.meridian_px, j.parallel_px, j.measured_ends]
            for j in survey.jogs.values()
        ],
        "corners": [
            {"cell": [cell[0], cell[1]], "rel": [rel[0], rel[1]], **corner(read)}
            for (cell, rel), read in survey.corners.items()
        ],
        "cuts": [{"axis": c.axis, "at": c.at, "score": c.score} for c in survey.cuts],
    }


def survey_from_json(raw: dict[str, object]) -> Survey:
    """Inverse of `survey_to_json`; `ValueError` on another version."""
    if raw.get("version") != SURVEY_VERSION:
        raise ValueError(
            f"survey cache version {raw.get('version')!r} != {SURVEY_VERSION}"
        )
    model_raw = raw["model"]
    assert isinstance(model_raw, dict)
    kind = model_raw["kind"]
    if kind not in ("lcc", "tmerc"):
        raise ValueError(f"bad model kind {kind!r}")
    model = ProjectionModel.from_params(
        kind, [_finite_float(v) for v in model_raw["params"]]
    )
    edges: dict[str, list[SegmentSample]] = {}
    edges_raw = raw["edges"]
    assert isinstance(edges_raw, dict)
    for key, samples_raw in edges_raw.items():
        edge = GridEdge.from_key(key)
        samples: list[SegmentSample] = []
        for d in samples_raw:
            (offset, contrast, fwhm, coverage, s_off, s_ratio, s_cov, reason) = d[
                "profile"
            ]
            profile = Profile(
                offset=_finite_float(offset),
                contrast=_finite_float(contrast),
                fwhm=_finite_float(fwhm),
                coverage=_finite_float(coverage),
                second_offset=None if s_off is None else _finite_float(s_off),
                second_ratio=_finite_float(s_ratio),
                second_coverage=_finite_float(s_cov),
                accepted=reason == "",
                reason=str(reason),
            )
            sides_raw = d["sides"]
            sides = (
                None
                if sides_raw is None
                else (
                    (
                        _finite_float(sides_raw[0][0]),
                        _finite_float(sides_raw[0][1]),
                        _finite_float(sides_raw[0][2]),
                    ),
                    (
                        _finite_float(sides_raw[1][0]),
                        _finite_float(sides_raw[1][1]),
                        _finite_float(sides_raw[1][2]),
                    ),
                )
            )
            samples.append(
                SegmentSample(
                    edge,
                    int(d["index"]),
                    _finite_float(d["t"][0]),
                    _finite_float(d["t"][1]),
                    _px_load(d["p0"]),
                    _px_load(d["p1"]),
                    profile,
                    sides,
                )
            )
        edges[key] = samples

    def end(v: object) -> tuple[Px, bool] | None:
        if v is None:
            return None
        assert isinstance(v, list)
        return _px_load(v[0]), bool(v[1])

    ends_raw = raw["ends"]
    assert isinstance(ends_raw, dict)
    ends = {k: (end(v[0]), end(v[1])) for k, v in ends_raw.items()}
    jogs_raw = raw["jogs"]
    assert isinstance(jogs_raw, list)
    jogs = {
        (int(j[0]), int(j[1])): CrossingJog(
            int(j[0]),
            int(j[1]),
            None if j[2] is None else _finite_float(j[2]),
            None if j[3] is None else _finite_float(j[3]),
            int(j[4]),
        )
        for j in jogs_raw
    }
    size_raw = raw["size"]
    lat_raw = raw["lat_range"]
    lon_raw = raw["lon_range"]
    assert isinstance(size_raw, list) and isinstance(lat_raw, list)
    assert isinstance(lon_raw, list)

    corners_raw = raw.get("corners", [])
    assert isinstance(corners_raw, list)
    corners: dict[tuple[Cell, Corner], CornerRead] = {}
    for c in corners_raw:
        assert isinstance(c, dict)
        cell = (int(c["cell"][0]), int(c["cell"][1]))
        rel = (int(c["rel"][0]), int(c["rel"][1]))
        corners[(cell, rel)] = CornerRead(
            tuple(_finite_float(v) for v in c["xs"]),
            tuple(_finite_float(v) for v in c["ys"]),
            _px_load(c["prior"]),
        )

    cuts_raw = raw.get("cuts", [])
    assert isinstance(cuts_raw, list)
    cuts: list[Cut] = []
    for c in cuts_raw:
        assert isinstance(c, dict)
        axis = c["axis"]
        if axis not in ("row", "col"):
            raise ValueError(f"bad cut axis {axis!r}")
        cuts.append(Cut(axis, int(c["at"]), _finite_float(c["score"])))

    return Survey(
        model,
        (int(size_raw[0]), int(size_raw[1])),
        (int(lat_raw[0]), int(lat_raw[1])),
        (int(lon_raw[0]), int(lon_raw[1])),
        edges,
        ends,
        jogs,
        corners,
        tuple(cuts),
    )


# --- seam evidence per edge ------------------------------------------------


@dataclass(frozen=True, slots=True)
class EdgeEvidence:
    """The raw seam evidence for one edge: the crossing line's jog at its
    two crossings, the tint step across it, which localised segments are
    doubled, and how many segments were accepted."""

    edge: GridEdge
    jogs_px: tuple[float | None, float | None]
    tint: TintStep | None
    doubled: tuple[bool, ...]
    accepted: int

    def signs(self) -> SeamSigns:
        return SeamSigns(
            jog=jog_sign(self.jogs_px),
            tint=tint_sign(self.tint),
            doubled=doubled_sign(self.doubled),
        )

    @property
    def has_data(self) -> bool:
        return self.accepted > 0 or bool(self.doubled)

    def state(self) -> EdgeState:
        return classify_edge(self.signs(), self.has_data)


def edge_evidence(survey: Survey, edge: GridEdge) -> EdgeEvidence:
    """A parallel's seam shows as the meridians jogging where they cross
    it, a meridian's as the parallels jogging, at the edge's two ends."""
    if edge.kind == "parallel":
        crossings = [(edge.value, edge.lo), (edge.value, edge.lo + 1)]
        jogs = [survey.jogs.get(c) for c in crossings]
        jog_values = tuple(None if j is None else j.meridian_px for j in jogs)
    else:
        crossings = [(edge.lo, edge.value), (edge.lo + 1, edge.value)]
        jogs = [survey.jogs.get(c) for c in crossings]
        jog_values = tuple(None if j is None else j.parallel_px for j in jogs)
    samples = survey.edges.get(edge.key, [])
    diffs = [
        (
            s.sides[1][0] - s.sides[0][0],
            s.sides[1][1] - s.sides[0][1],
            s.sides[1][2] - s.sides[0][2],
        )
        for s in samples
        if s.sides is not None and s.profile.contrast >= MIN_CONTRAST
    ]
    doubled = tuple(
        s.profile.doubled for s in samples if s.profile.contrast >= MIN_CONTRAST
    )
    return EdgeEvidence(
        edge=edge,
        jogs_px=(jog_values[0], jog_values[1]),
        tint=tint_step(diffs),
        doubled=doubled,
        accepted=sum(1 for s in samples if s.profile.accepted),
    )


# --- traces and the results document ----------------------------------------

#: A drawn trace keeps at most one point per this many px of its line
#: (plan, "Storage": traces decimated to 1 point per 50 px).
TRACE_MIN_SPACING_PX = 50.0


def _inside_size(size: tuple[int, int], p: Px) -> bool:
    return 0.0 <= p[0] <= size[0] and 0.0 <= p[1] <= size[1]


def edge_trace(survey: Survey, edge: GridEdge) -> tuple[list[Px], bool]:
    """The edge's line in chart px, in drawing order: where it meets its
    start crossing, both ends of every accepted segment, where it meets
    its end crossing; thinned to `TRACE_MIN_SPACING_PX`. With nothing
    accepted, the predictor's line at five points and `False` (not
    measured). Points off the mosaic are dropped."""
    samples = [s for s in survey.edges.get(edge.key, []) if s.profile.accepted]
    points: list[Px] = []
    measured = bool(samples)
    if samples:
        start, finish = survey.ends.get(edge.key, (None, None))
        if start is not None:
            points.append(start[0])
        for s in samples:
            points.extend([s.measured(0.0), s.measured(1.0)])
        if finish is not None:
            points.append(finish[0])
    else:
        points = [
            survey.model.latlon_to_px(*edge.latlon_at(t))
            for t in (0.0, 0.25, 0.5, 0.75, 1.0)
        ]
    points = [p for p in points if _inside_size(survey.size, p)]
    if len(points) < 2:
        return [], measured
    kept = [points[0]]
    for p in points[1:-1]:
        if math.hypot(p[0] - kept[-1][0], p[1] - kept[-1][1]) >= TRACE_MIN_SPACING_PX:
            kept.append(p)
    kept.append(points[-1])
    return kept, measured


def _round_px(p: Px) -> list[float]:
    return [round(p[0], 1), round(p[1], 1)]


def _clamp(size: tuple[int, int], p: Px) -> Px:
    return min(max(p[0], 0.0), float(size[0])), min(max(p[1], 0.0), float(size[1]))


def _data_cells_from_edges(edges: Mapping[str, Sequence[SegmentSample]]) -> set[Cell]:
    cells: set[Cell] = set()
    for key, samples in edges.items():
        if any(s.profile.accepted for s in samples):
            cells.update(GridEdge.from_key(key).cells())
    return cells


def data_cells(survey: Survey) -> set[Cell]:
    """Cells with at least one accepted segment on one of their edges --
    the part of the mosaic with a graticule to work from."""
    return _data_cells_from_edges(survey.edges)


def _curve_json(curve: EdgeCurve | None) -> dict[str, object] | None:
    if curve is None:
        return None
    return {
        "a_px": [round(curve.a_px[0], 1), round(curve.a_px[1], 1)],
        "b_px": [round(curve.b_px[0], 1), round(curve.b_px[1], 1)],
        "bow": round(curve.bow, 4),
        "n": curve.n_samples,
    }


def build_results(
    survey: Survey,
    overrides: dict[str, Override],
    clicks: Sequence[Mapping[str, Any]] = (),
    *,
    chart_fingerprint: str,
    clicks_revision: int,
    generated_at: str,
    metres_per_px: float,
) -> dict[str, object]:
    """The calibration results document `PUT .../results` takes
    (`raster_chart_viewer.calibration.parse_results` validates it): every
    edge touching the graticule's cells with its trace, its automated and
    effective state and its signs; the paper sheets (seam bookkeeping
    only, U20 -- their outline/label, no fit of their own) plus the
    Stage 2.4b per-cell fit (`paper_sheets.fit_cells`), verdict and Coons
    model per cell; the predicted crossings; and every requested click.
    `clicks` is the store's own click records (any kind -- only
    `anchor`/`check` feed the fit; defaults to none, so a caller with no
    clicks yet, or an older one that never passed any, still gets a
    valid document)."""
    cells = data_cells(survey)
    keys = sorted({e.key for c in cells for e in cell_edges(c)})
    evidence = {k: edge_evidence(survey, GridEdge.from_key(k)) for k in keys}
    auto = {k: ev.state() for k, ev in evidence.items()}
    # `states`: the overlay's own display/sheet-assembly states, with
    # U20's off-grid border forced to `seam` so P01/P02 split north/south
    # of 36N (`bookkeeping_states`). `fit_states` is the *unforced*
    # states the per-cell fit reads -- `paper_sheets.FIT_EXEMPT_SEAM_EDGES`
    # (the same four keys) makes `fit_cells` treat that line as ordinary,
    # shared data regardless, so the two deliberately disagree there.
    states = bookkeeping_states(auto, overrides)
    fit_states = {k: effective_state(auto[k], overrides.get(k)) for k in keys}
    traces = {k: edge_trace(survey, GridEdge.from_key(k)) for k in keys}
    segments: list[dict[str, object]] = []
    for k in keys:
        trace, measured = traces[k]
        if len(trace) < 2:
            continue
        ev = evidence[k]
        signs = ev.signs()
        segments.append(
            {
                "id": k,
                "auto": auto[k],
                "override": overrides.get(k),
                "state": states[k],
                "measured": measured,
                "trace": [_round_px(p) for p in trace],
                "signs": {
                    "jog": signs.jog,
                    "tint": signs.tint,
                    "doubled": signs.doubled,
                },
                "jogs_px": [None if j is None else round(j, 1) for j in ev.jogs_px],
                "tint_step": None if ev.tint is None else round(ev.tint.step, 1),
            }
        )
    sheet_list = assemble_sheets(cells, states)
    sheet_of_cell: dict[Cell, str] = {c: s.id for s in sheet_list for c in s.cells}
    cell_fits = fit_cells(
        cells,
        fit_states,
        _controls(survey.edges),
        _secondary_controls(survey.edges),
        clicks,
        survey.model,
        metres_per_px,
        resolve_corners(cells, fit_states, survey.corners, clicks),
    )
    sheets_out: list[dict[str, object]] = []
    for sheet in sheet_list:
        loops: list[list[list[float]]] = []
        for loop in sheet_boundary(sheet.cells):
            ring: list[Px] = []
            for i, a in enumerate(loop):
                b = loop[(i + 1) % len(loop)]
                edge, forward = edge_between(a, b)
                trace, _ = traces.get(edge.key, ([], False))
                if len(trace) < 2:
                    trace = [
                        survey.model.latlon_to_px(*edge.latlon_at(0.0)),
                        survey.model.latlon_to_px(*edge.latlon_at(1.0)),
                    ]
                piece = trace if forward else list(reversed(trace))
                ring.extend(piece[:-1])
            loops.append([_round_px(_clamp(survey.size, p)) for p in ring])
        lat0, lon0, lat1, lon1 = sheet.bounds
        centre = ((lat0 + lat1) / 2.0, (lon0 + lon1) / 2.0)
        anchor_cell = min(
            sheet.cells,
            key=lambda c: (c[0] + 0.5 - centre[0]) ** 2 + (c[1] + 0.5 - centre[1]) ** 2,
        )
        label = survey.model.latlon_to_px(anchor_cell[0] + 0.5, anchor_cell[1] + 0.5)
        sheets_out.append(
            {
                "id": sheet.id,
                "cells": [[c[0], c[1]] for c in sheet.cells],
                "outline": loops,
                "label_px": _round_px(_clamp(survey.size, label)),
                "rectangular": sheet.rectangular,
                "unsure": sheet.unsure,
                # Seam bookkeeping only, U20: a paper sheet carries no
                # fit of its own any more -- see `cells` for the verdict.
                "verdict": None,
                "residual_m": None,
            }
        )
    cells_out: list[dict[str, object]] = []
    requests: list[dict[str, object]] = []
    for cell in sorted(cells):
        fit = cell_fits.get(cell)
        if fit is None:
            continue
        model = fit.model
        cells_out.append(
            {
                "cell": [cell[0], cell[1]],
                "sheet": sheet_of_cell.get(cell),
                "verdict": fit.verdict,
                "n_sides": fit.n_sides,
                "held_out_median_m": (
                    round(fit.held_out.median_m, 1) if fit.held_out.n > 0 else None
                ),
                "held_out_max_m": (
                    round(fit.held_out.max_m, 1) if fit.held_out.n > 0 else None
                ),
                "reason": fit.reason,
                "model": None
                if model is None
                else {
                    "south": _curve_json(model.south),
                    "east": _curve_json(model.east),
                    "north": _curve_json(model.north),
                    "west": _curve_json(model.west),
                },
            }
        )
        if fit.requested_click is not None:
            rc = fit.requested_click
            click_px = survey.model.latlon_to_px(float(rc.lat), float(rc.lon))
            if _inside_size(survey.size, click_px):
                requests.append(
                    {
                        "kind": rc.kind,
                        "lat": rc.lat,
                        "lon": rc.lon,
                        "px": _round_px(_clamp(survey.size, click_px)),
                        "cell": [cell[0], cell[1]],
                        "label": rc.label,
                    }
                )
    corners = sorted(
        {(c[0] + dl, c[1] + dn) for c in cells for dl in (0, 1) for dn in (0, 1)}
    )
    crossings: list[dict[str, object]] = []
    for lat, lon in corners:
        p = survey.model.latlon_to_px(float(lat), float(lon))
        if _inside_size(survey.size, p):
            crossings.append({"lat": lat, "lon": lon, "px": _round_px(p)})
    return {
        "schema": RESULTS_SCHEMA,
        "chart_fingerprint": chart_fingerprint,
        "based_on_clicks_revision": clicks_revision,
        "generated_at": generated_at,
        "source": "fit_chart.py calibrate",
        "segments": segments,
        "sheets": sheets_out,
        "cells": cells_out,
        "crossings": crossings,
        "requested_clicks": requests,
    }
