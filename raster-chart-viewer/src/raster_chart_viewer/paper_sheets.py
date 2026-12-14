"""Paper sheets: the sheet map of a RasterCharts mosaic (plan
`plans/hq-chart-layers/plan.md`, "Stage 2, revised (U10/U11)").

Video game add-on context: the chart is DCS World's in-game RasterCharts
picture; nothing here touches real hardware.

The 32m mosaic is a stitch of separately placed **paper sheets** whose
seams lie on whole-degree graticule lines (gate run 4). "Sheet" already
means two other things in this subproject -- a DDS file
(`chartfit_solve.sheet_id_for_px`) and an HQ overlay (`sheets.py`) -- so
code here always says *paper sheet* (`PaperSheet`, ids `P01...`).

Pure and offline-half, like `chartfit_solve.py`: it decides, it never
looks at pixels. `tools/chartlines.py` measures each graticule edge's raw
signs; this module turns them into a seam verdict per edge
(`classify_edge`), joins 1 x 1 degree cells across non-seams into paper
sheets (`assemble_sheets`) and walks each sheet's outline
(`sheet_boundary`). A user's override always beats the automated verdict
(`effective_state`).
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from raster_chart_viewer.chartfit import poly_piece_basis
from raster_chart_viewer.chartfit_solve import (
    ChartControl,
    ProjectionModel,
    ResidualStats,
)

LineKind = Literal["meridian", "parallel"]
EdgeState = Literal["seam", "not_seam", "unsure", "no_data"]
EDGE_STATES: tuple[EdgeState, ...] = ("seam", "not_seam", "unsure", "no_data")
Override = Literal["seam", "not_seam"]
#: A 1 x 1 degree cell, by its south-west corner `(lat, lon)`.
Cell = tuple[int, int]

#: A jog above this many px at a crossing counts toward a seam (plan, "The
#: sheet map"). A jog near 0 never refutes one: two sheets can line up by
#: chance (run 4 saw <= 4 px at 33/35/37N).
JOG_SEAM_PX = 4.0
#: ... on at least this many of the edge's crossings.
JOG_SEAM_MIN_CROSSINGS = 2
#: The background colour either side of the line steps by more than this
#: many times its own variation along the edge: a tint step.
TINT_STEP_RATIO = 3.0
#: ... and by at least this much (RGB distance), so a perfectly even
#: background does not turn noise into a step.
TINT_MIN_STEP = 8.0
#: Fewer measured segments than this and the tint sign says nothing.
TINT_MIN_SEGMENTS = 3
#: At least this fraction of an edge's segments show a second line
#: alongside: the hidden neighbour's neatline peeking through.
DOUBLED_MIN_FRACTION = 0.3
#: ... and at least this many segments.
DOUBLED_MIN_SEGMENTS = 2


@dataclass(frozen=True, slots=True)
class GridEdge:
    """One whole-degree graticule segment between two adjacent crossings:
    the meridian `value` from latitude `lo` to `lo + 1`, or the parallel
    `value` from longitude `lo` to `lo + 1`."""

    kind: LineKind
    value: int
    lo: int

    @property
    def key(self) -> str:
        """`m37:35` (meridian 37E, 35-36N) or `p36:37` (parallel 36N,
        37-38E): the id the results file and the page use."""
        return f"{'m' if self.kind == 'meridian' else 'p'}{self.value}:{self.lo}"

    @staticmethod
    def from_key(key: str) -> GridEdge:
        kind: LineKind
        if key.startswith("m"):
            kind = "meridian"
        elif key.startswith("p"):
            kind = "parallel"
        else:
            raise ValueError(f"not a grid edge key: {key!r}")
        value, _, lo = key[1:].partition(":")
        return GridEdge(kind, int(value), int(lo))

    def ends(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """Start and end `(lat, lon)` in the direction the edge is drawn:
        a meridian north -> south, a parallel west -> east."""
        if self.kind == "meridian":
            return (self.lo + 1.0, float(self.value)), (
                float(self.lo),
                float(self.value),
            )
        return (float(self.value), float(self.lo)), (float(self.value), self.lo + 1.0)

    def latlon_at(self, t: float) -> tuple[float, float]:
        (a_lat, a_lon), (b_lat, b_lon) = self.ends()
        return a_lat + (b_lat - a_lat) * t, a_lon + (b_lon - a_lon) * t

    def cells(self) -> tuple[Cell, Cell]:
        """The two cells this edge separates: (west, east) for a meridian,
        (south, north) for a parallel."""
        if self.kind == "meridian":
            return (self.lo, self.value - 1), (self.lo, self.value)
        return (self.value - 1, self.lo), (self.value, self.lo)


def cell_edges(cell: Cell) -> tuple[GridEdge, GridEdge, GridEdge, GridEdge]:
    """A cell's four edges: south, east, north, west."""
    lat, lon = cell
    return (
        GridEdge("parallel", lat, lon),
        GridEdge("meridian", lon + 1, lat),
        GridEdge("parallel", lat + 1, lon),
        GridEdge("meridian", lon, lat),
    )


# --------------------------------------------------------------------------
# Signs and the seam verdict.
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SeamSigns:
    """The three signs for one edge (plan, "The sheet map"). Each is `True`
    (says seam), `False` (says not a seam) or `None` (says nothing). Only
    the tint can say `False`: a jog near 0 and a single line are both
    possible at a real seam."""

    jog: bool | None
    tint: bool | None
    doubled: bool | None

    def positives(self) -> int:
        return sum(1 for s in (self.jog, self.tint, self.doubled) if s is True)

    def negatives(self) -> int:
        return sum(1 for s in (self.jog, self.tint, self.doubled) if s is False)


def jog_sign(jogs_px: Sequence[float | None]) -> bool | None:
    """`True` when at least `JOG_SEAM_MIN_CROSSINGS` of the edge's
    crossings jog by more than `JOG_SEAM_PX`; otherwise `None`, never
    `False`. Non-finite values count as unmeasured."""
    big = sum(
        1
        for j in jogs_px
        if j is not None and math.isfinite(j) and abs(j) > JOG_SEAM_PX
    )
    return True if big >= JOG_SEAM_MIN_CROSSINGS else None


@dataclass(frozen=True, slots=True)
class TintStep:
    """The tint measurement behind `tint_sign`: the median colour step
    across the line and its variation along the edge (RGB distance)."""

    step: float
    spread: float
    segments: int


def tint_step(
    diffs: Sequence[tuple[float, float, float]],
) -> TintStep | None:
    """From each segment's background-colour difference across the line
    (positive side minus negative side, RGB): the step is the length of
    the per-channel median difference, the spread the median distance of
    a segment's difference from it.

    Comparing the *difference* along the edge, rather than each side's own
    colour, keeps terrain tints out: the ground a few px either side of a
    line has the same elevation tint, so away from a seam the difference
    is near zero however much the tint changes along the edge, while a
    seam's two papers differ by a steady tone. `None` with fewer than
    `TINT_MIN_SEGMENTS` finite differences."""
    finite = [d for d in diffs if all(math.isfinite(c) for c in d)]
    if len(finite) < TINT_MIN_SEGMENTS:
        return None
    med = tuple(statistics.median(d[i] for d in finite) for i in range(3))
    step = math.sqrt(sum(c * c for c in med))
    spread = statistics.median(
        math.sqrt(sum((d[i] - med[i]) ** 2 for i in range(3))) for d in finite
    )
    return TintStep(step=step, spread=spread, segments=len(finite))


def tint_sign(step: TintStep | None) -> bool | None:
    if step is None:
        return None
    return step.step >= TINT_MIN_STEP and step.step > TINT_STEP_RATIO * step.spread


def doubled_sign(doubled: Sequence[bool]) -> bool | None:
    """`True` when at least `DOUBLED_MIN_FRACTION` (and
    `DOUBLED_MIN_SEGMENTS`) of the edge's localised segments show a
    second line alongside; otherwise `None`, never `False` -- the hidden
    neatline may lie exactly under the visible one."""
    if not doubled:
        return None
    count = sum(1 for d in doubled if d)
    if count >= DOUBLED_MIN_SEGMENTS and count / len(doubled) >= DOUBLED_MIN_FRACTION:
        return True
    return None


def classify_edge(signs: SeamSigns, has_data: bool) -> EdgeState:
    """`no_data` when nothing was measured on the edge; `seam` when a sign
    says seam and none says otherwise; `unsure` when the signs disagree;
    `not_seam` when no sign says seam."""
    if not has_data:
        return "no_data"
    if signs.positives() == 0:
        return "not_seam"
    if signs.negatives() > 0:
        return "unsure"
    return "seam"


def effective_state(auto: EdgeState, override: Override | None) -> EdgeState:
    """The user's override, when there is one, always beats automation."""
    return auto if override is None else override


def overrides_from_clicks(
    clicks: Iterable[Mapping[str, Any]],
) -> dict[str, Override]:
    """The seam overrides `chartlines.build_results` takes, from the
    stored `seam_toggle` clicks (plan "Stage 2.3: clicks") in the order
    they were made: the latest click for an edge wins, and
    `override: null` clears it back to automatic -- the edge is then
    absent from the returned dict, so `effective_state` falls through to
    `auto` for it, exactly as if it had never been clicked.

    Takes plain mappings (the server's own JSON shape, as `calibrate
    --watch` receives it over HTTP) rather than a `calibration.py` type,
    so this pure, offline-half module stays decoupled from the runtime
    store (plan "Where code runs": `paper_sheets.py` is pure and never
    imports the server side). A click of any other kind, or missing an
    `edge`/`override` field, is ignored rather than raised on -- the
    server already validated what it stored (`calibration.
    parse_click_request`); a malformed entry here would only come from a
    hand-edited state file, and is better skipped than fatal to a watch
    loop."""
    overrides: dict[str, Override] = {}
    for click in clicks:
        if click.get("kind") != "seam_toggle":
            continue
        edge = click.get("edge")
        if not isinstance(edge, str):
            continue
        override = click.get("override")
        if override == "seam" or override == "not_seam":
            overrides[edge] = override
        else:
            overrides.pop(edge, None)
    return overrides


#: The near-Cyprus off-grid border (U20; coordinator instruction,
#: 2026-12-11): the real border runs about 0.2 deg north of the 36N
#: graticule line here, so these four segments are forced to `seam`
#: for PAPER-SHEET BOOKKEEPING ONLY (`bookkeeping_states`) -- the
#: overlay's outlines and labels then split P01/P02 north/south of 36N
#: to match the real tint blocks. The per-cell fit (`fit_cells`) must
#: *not* treat these as a two-sided seam: both adjacent cells read the
#: one printed line as ordinary, shared data (`FIT_EXEMPT_SEAM_EDGES`,
#: same four keys, opposite effect).
OFF_GRID_BORDER_EDGES: tuple[str, ...] = ("p36:29", "p36:30", "p36:31", "p36:32")
#: Alias at the per-cell fit's own call site, read-alike with the
#: bookkeeping constant above but deliberately not the same name --
#: the two call sites force opposite verdicts from the same four keys,
#: and a single shared name would read as "the same decision twice".
FIT_EXEMPT_SEAM_EDGES: frozenset[str] = frozenset(OFF_GRID_BORDER_EDGES)


def edge_is_seam(key: str, states: Mapping[str, EdgeState]) -> bool:
    """Whether `key`'s edge is a seam for per-cell-fit purposes: the one
    definition `_cell_samples` reads for which side's samples a cell
    may use, and `_sheet_groups` (U20 correction 4) reads for whether a
    vertex's incident cells share one paper sheet -- so the two can
    never silently disagree about what counts as a seam.
    `FIT_EXEMPT_SEAM_EDGES` is bookkeeping-only (module comment above)
    -- never a seam here, whatever `states` says."""
    return key not in FIT_EXEMPT_SEAM_EDGES and states.get(key, "no_data") in (
        "seam",
        "unsure",
    )


def bookkeeping_states(
    auto: Mapping[str, EdgeState], overrides: Mapping[str, Override]
) -> dict[str, EdgeState]:
    """`auto`'s states with `OFF_GRID_BORDER_EDGES` forced to `seam` as
    a baseline, for paper-sheet *assembly* only -- so the overlay's
    sheet outlines and labels split there even though nothing in the
    jog/tint/doubled signs necessarily does. The user's own
    `overrides` (a seam toggle) still beats the forced baseline, same
    as any other edge (`effective_state`): this is a default, not a
    floor."""
    return {
        key: effective_state(
            "seam" if key in OFF_GRID_BORDER_EDGES else state, overrides.get(key)
        )
        for key, state in auto.items()
    }


# --------------------------------------------------------------------------
# Assembly.
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PaperSheet:
    """One paper sheet: the cells joined across non-seams. `rectangular`
    is whether those cells fill their lat/lon bounding box; `unsure` is
    set when it is not, or when an edge inside or around it is `unsure`
    or a seam runs into it without closing it off."""

    id: str
    cells: tuple[Cell, ...]
    rectangular: bool
    unsure: bool

    @property
    def bounds(self) -> tuple[int, int, int, int]:
        """`(lat_min, lon_min, lat_max, lon_max)` of the cells' corners."""
        lats = [c[0] for c in self.cells]
        lons = [c[1] for c in self.cells]
        return min(lats), min(lons), max(lats) + 1, max(lons) + 1


def _find(parent: dict[Cell, Cell], c: Cell) -> Cell:
    while parent[c] != c:
        parent[c] = parent[parent[c]]
        c = parent[c]
    return c


def assemble_sheets(
    cells: Iterable[Cell], states: Mapping[str, EdgeState]
) -> list[PaperSheet]:
    """Join `cells` across every edge whose state is `not_seam` or
    `no_data` -- an edge nothing was measured on gives no reason to split
    a sheet -- and number the groups `P01...` from the north-west, row by
    row. An edge missing from `states` counts as `no_data`."""
    cell_set = set(cells)
    parent = {c: c for c in cell_set}
    for c in sorted(cell_set):
        for e in cell_edges(c):
            a, b = e.cells()
            if a not in cell_set or b not in cell_set:
                continue
            if states.get(e.key, "no_data") in ("not_seam", "no_data"):
                ra, rb = _find(parent, a), _find(parent, b)
                if ra != rb:
                    parent[rb] = ra
    groups: dict[Cell, list[Cell]] = {}
    for c in cell_set:
        groups.setdefault(_find(parent, c), []).append(c)
    ordered = sorted(
        (sorted(g) for g in groups.values()),
        key=lambda g: (-max(c[0] for c in g), min(c[1] for c in g)),
    )
    width = max(2, len(str(len(ordered))))
    sheets: list[PaperSheet] = []
    for i, group in enumerate(ordered, start=1):
        members = set(group)
        lat0 = min(c[0] for c in group)
        lat1 = max(c[0] for c in group)
        lon0 = min(c[1] for c in group)
        lon1 = max(c[1] for c in group)
        rectangular = len(group) == (lat1 - lat0 + 1) * (lon1 - lon0 + 1)
        unsure = not rectangular
        for c in group:
            for e in cell_edges(c):
                state = states.get(e.key, "no_data")
                a, b = e.cells()
                inside = a in members and b in members
                if state == "unsure" or (inside and state == "seam"):
                    unsure = True
        sheets.append(
            PaperSheet(
                id=f"P{i:0{width}d}",
                cells=tuple(group),
                rectangular=rectangular,
                unsure=unsure,
            )
        )
    return sheets


#: A corner of the cell grid, `(lat, lon)`.
Corner = tuple[int, int]


def sheet_boundary(cells: Iterable[Cell]) -> list[list[Corner]]:
    """The outline(s) of a set of cells as closed loops of grid corners,
    one unit step apart, counter-clockwise on a north-up chart (east, then
    north, then west, then south around a single cell). A step between
    consecutive corners is always one `GridEdge` (`edge_between`). The
    loop does not repeat its first corner at the end."""
    directed: set[tuple[Corner, Corner]] = set()
    for lat, lon in cells:
        ring = [(lat, lon), (lat, lon + 1), (lat + 1, lon + 1), (lat + 1, lon)]
        for i in range(4):
            a, b = ring[i], ring[(i + 1) % 4]
            if (b, a) in directed:
                directed.remove((b, a))
            else:
                directed.add((a, b))
    outgoing: dict[Corner, list[Corner]] = {}
    for a, b in sorted(directed):
        outgoing.setdefault(a, []).append(b)
    loops: list[list[Corner]] = []
    while outgoing:
        start = min(outgoing)
        loop = [start]
        current = start
        while True:
            nexts = outgoing[current]
            nxt = nexts.pop()
            if not nexts:
                del outgoing[current]
            if nxt == start:
                break
            loop.append(nxt)
            current = nxt
        loops.append(loop)
    return loops


def edge_between(a: Corner, b: Corner) -> tuple[GridEdge, bool]:
    """The grid edge joining adjacent corners `a` and `b`, and whether
    going `a -> b` follows the edge's own drawing direction (a meridian
    north -> south, a parallel west -> east)."""
    (lat_a, lon_a), (lat_b, lon_b) = a, b
    if lon_a == lon_b and abs(lat_a - lat_b) == 1:
        return GridEdge("meridian", lon_a, min(lat_a, lat_b)), lat_b < lat_a
    if lat_a == lat_b and abs(lon_a - lon_b) == 1:
        return GridEdge("parallel", lat_a, min(lon_a, lon_b)), lon_b > lon_a
    raise ValueError(f"corners {a} and {b} are not adjacent")


# --------------------------------------------------------------------------
# Per-cell fit, ownership, held-out checks and verdicts (Stage 2.4b, U20).
#
# U20 (plan, "fit per 1 deg cell, not per sheet"): one affine per paper
# sheet held out at 110-230 m even with the sheets correctly assembled
# (`implementation.md`, "Main-loop experiment after Stage 2.4") -- the
# paper is warped *within* a sheet. This section replaces the per-sheet
# affine with a per-cell correction field, built from the cell's own four
# bounding lines, and keeps paper sheets as seam bookkeeping only: they
# say which side of a jogged line a cell uses (`resolve_cell_seam_ownership`
# below works directly on cells, not sheets, which is also why Stage
# 2.4's per-sheet ownership comparison -- too coarse on an 8 deg x 7 deg
# merged sheet to discriminate at all, the real-run finding above --
# does not recur here: the comparison unit is now a single 1x1 cell).
#
# U20 correction (the real Syria run, 2026-12-11, `implementation.md`
# "Stage 2.4b (U20), pixel-space correction"): the first cut of this
# patch built every `EdgeCurve` from `measured_px - base_model.
# latlon_to_px(...)` ("offset space") and held out at a 481 m median --
# worse than the per-sheet affine it replaced, on fully-measured cells.
# A direct measurement of the real chart's own `segments[].trace` showed
# the *paper* bows only 1-3 px from a straight chord between its own two
# corners, both for meridians and for parallels; the offset-space curve
# for the very same edge bowed up to 40 px, because the base TM model
# does not match this (visibly conic) chart far from its own central
# meridian, and that mismatch is itself curved. So every `EdgeCurve`/
# `CellModel` below is now a curve/patch of absolute chart px, fit
# directly from the edge's own measured samples; `base_model` survives
# only as a *rough, position-independent* bootstrap for ordering a
# sample along its edge (`_rough_chord`) and as the last-resort corner
# guess for an edge with no data at all -- never as the thing being
# corrected. `resolve_cell_seam_ownership` below is unchanged: it is a
# same-vs-different-sheet classification, not a position estimate, and
# was not the mechanism the real run's held-out error implicated.
#
# U20 correction 2 (main loop, from the live clicks, 2026-12-11,
# `implementation.md` "anchors at seam crossings must apply per side"):
# two further defects on the same real chart. First, an `anchor` click
# at a seam crossing was handed to every cell whose bounds touch that
# corner, but the two sheets print the crossing at two different
# positions -- wrong for the cells on the side the click was not taken
# on. Fixed by attributing each anchor per cell, against that cell's
# own measured sides (`_anchor_fits_cell`/`_attribute_anchor_clicks`).
# Second, and the bigger of the two: a side's own chord (`a_px`/`b_px`)
# was each edge's own extrapolation, along its own length, out to where
# the samples stopped (ink clutter at a crossing keeps the nearest real
# sample 5-30 px short of it) -- the one direction a degree-1 fit's
# slope is least certain. 40 real anchors agreed with their own nearest
# traces to 0-2 px *perpendicular*, yet cells built from that
# extrapolated corner still held out 480-500 m. Fixed by `_cell_corners`:
# a cell's own 4 corners are now the intersection of the two sides that
# meet there, which pins each one using the *other* side's perpendicular
# position instead of either side's own along-the-line guess. Anchor
# attribution checks perpendicular distance for the same reason -- a
# side's own along-the-line corner is exactly the unreliable quantity
# `_cell_corners` exists to fix, so a check that leans on it would be
# circular.
#
# U20 correction 3 (2026-12-14, `implementation.md`, "Desk check, first
# look"): even with both of the above, a different cell sharing a corner
# through a different 1-degree edge of the same meridian/parallel -- no
# seam anywhere between them -- could still intersect to a different
# position: 24 such corners disagreed by 150 m-1.9 km. First fixed by
# pooling a direct near-crossing measurement into each side's own
# regression; that improved but did not resolve it (23 of the corners
# stayed over 150 m, because the far-field chords it was pooled into are
# still fit from samples well short of the crossing).
#
# U20 correction 4 (2026-12-14, `plan.md`'s own section): fixed properly
# by reading each cell's own corner directly off the chart, along that
# cell's own two sides only (`chartlines.read_corners`), voting across
# whichever cells share one paper sheet there (`resolve_corners`), and
# overriding `_cell_corners`' own intersection with that reading
# wherever one exists (`fit_cells`'s own `given_corners` parameter) --
# see `_cell_corners`'s own docstring for why this one, unlike the
# post-hoc override correction 2 rejected, is safe.
# --------------------------------------------------------------------------

Verdict = Literal["good", "needs_click", "bad", "no_data"]
Side = Literal["south", "east", "north", "west"]
SIDES: tuple[Side, ...] = ("south", "east", "north", "west")
#: Each side's own *opposite* side -- where `_predict_side` borrows a
#: bow term from first (plan, "Check"/"Missing sides"): the real chart's
#: own bow is a property of the paper along one direction (meridian or
#: parallel), not of this cell's other, perpendicular lines, so the
#: better-conditioned estimate is the same cell's other side running the
#: same way, not its cross-ways neighbours (the pre-correction design).
_OPPOSITE: dict[Side, Side] = {
    "south": "north",
    "north": "south",
    "west": "east",
    "east": "west",
}
#: Each side's own `GridEdge.kind` (`cell_edges`'s own order) -- which
#: pool of other edges' bows `_predict_side` falls back to when a cell's
#: own opposite side has no data either.
_SIDE_KIND: dict[Side, LineKind] = {
    "south": "parallel",
    "north": "parallel",
    "west": "meridian",
    "east": "meridian",
}
#: Which of a cell's two grid corners (as `(d_lat, d_lon)` offsets from
#: its own south-west corner) each side's two ends are.
_CORNERS_FOR_SIDE: dict[Side, tuple[Corner, Corner]] = {
    "south": ((0, 0), (0, 1)),
    "north": ((1, 0), (1, 1)),
    "west": ((0, 0), (1, 0)),
    "east": ((0, 1), (1, 1)),
}

#: Each side's own two ends, in `GridEdge.ends()`'s own order (`t=0`
#: first) -- unlike `_CORNERS_FOR_SIDE` above, which does not promise an
#: order, `_cell_corners` needs to know which end is `curve.a_px` and
#: which is `curve.b_px`.
_SIDE_ENDS: dict[Side, tuple[Corner, Corner]] = {
    "south": ((0, 0), (0, 1)),
    "east": ((1, 1), (0, 1)),
    "north": ((1, 0), (1, 1)),
    "west": ((1, 0), (0, 0)),
}
#: The two sides of a cell that meet at each of its own 4 corners -- the
#: inverse of `_SIDE_ENDS`, grouped by corner rather than by side. Used
#: both by `_cell_corners` (U20 correction 2, below) and by anchor
#: attribution (`_anchor_fits_cell`): a corner's own two sides are the
#: cell's own "meridian side and parallel side" through it.
_SIDES_FOR_CORNER: dict[Corner, tuple[Side, Side]] = {
    (0, 0): ("south", "west"),
    (0, 1): ("south", "east"),
    (1, 0): ("north", "west"),
    (1, 1): ("north", "east"),
}
#: An anchor click's own perpendicular distance from a cell's own
#: measured side must fall inside this many px to be attributed to that
#: cell (plan, "anchors at seam crossings must apply per side"; main
#: loop's own correction, "check perpendicular distance only, never
#: distance along a line"). From the control measurement of the real
#: chart's own paper noise (`implementation.md`, "Stage 2.4b
#: correction": bow-removed max ~8.6 px on a meridian, ~2.6 px on a
#: parallel): 6 px sits above the parallel's own noise ceiling and
#: inside the meridian's, loose enough not to reject an honestly-placed
#: click on a well-measured line, tight enough to reject the ~10 px
#: seam jog the real crossings showed.
ANCHOR_CORNER_TOLERANCE_PX = 6.0

#: A seam's samples go to whichever neighbour cell explains them within
#: this many robust sigmas of that cell's own fit (plan, "Seam
#: ownership, automated first": "within 2 robust sigmas") -- unchanged
#: from Stage 2.4, just compared cell-by-cell now rather than
#: sheet-by-sheet.
OWNERSHIP_SIGMA_K = 2.0
#: Floor under a cell's own robust sigma for that check, so a cell whose
#: own fit is already near-perfect (sigma near zero) does not fail every
#: seam sample on a technicality.
OWNERSHIP_SIGMA_FLOOR_M = 10.0

#: A cell's "other 3 edges" candidate needs at least this many of its
#: own `(dx, dy)` offsets before its median/sigma is trusted for
#: ownership comparison at all.
MIN_CONTROLS_FOR_OWNERSHIP_FIT = 6

#: An edge's own chord (both corners) is fit from its own measured
#: samples once it has at least this many (plan, "a low-order
#: polynomial per edge" -- U20's pixel-space correction keeps the same
#: two-tier escalation, now over the chord-plus-bow fit rather than an
#: offset polynomial); fewer than this and the edge falls back to its
#: rough (`_rough_chord`) corners outright.
EDGE_CURVE_LINEAR_MIN_SAMPLES = 2
#: ... and promoted to also fit its own single bow term once it has at
#: least this many, so a short or sparse edge is never over-fit to its
#: own noise (a straight chord between two corners is itself a
#: reasonable curve with too few samples to trust a bow from).
EDGE_CURVE_QUADRATIC_MIN_SAMPLES = 8

#: A cell needs at least this many of its own four sides built from real
#: (not ruled-surface-synthesised) data before any model is attempted at
#: all (plan, "Missing sides": "fewer than 3 usable sides" -> verdict
#: `needs_click`).
MIN_USABLE_SIDES = 3

#: U20's own first cut of the "Check" bar (plan): the held-out-side
#: median/max for a "good" verdict. Half of the U6/U7 navaid gate's own
#: 100 m/200 m bar, same reasoning as Stage 2.4's U14 -- it leaves room
#: for picking the navaid symbol itself and any DCS-vs-chart offset.
CELL_GOOD_HELDOUT_MEDIAN_M = 50.0
CELL_GOOD_HELDOUT_MAX_M = 150.0
#: "bad: above 3x that" (plan) -- applied to each bound independently.
CELL_BAD_FACTOR = 3.0


@dataclass(frozen=True, slots=True)
class RequestedClick:
    """One crossing the tool wants the user to click (plan, "What the
    user clicks"): `label` is ready to show as-is, e.g. `"click 35N
    37E"`."""

    kind: Literal["seed", "anchor", "check"]
    lat: int
    lon: int
    label: str


def _format_click_label(lat: int, lon: int) -> str:
    lat_dir = "N" if lat >= 0 else "S"
    lon_dir = "E" if lon >= 0 else "W"
    return f"click {abs(lat)}{lat_dir} {abs(lon)}{lon_dir}"


def _sheet_position_label(
    cell: Cell, lat: int, lon: int, states: Mapping[str, EdgeState]
) -> str:
    """`" (south sheet)"` / `" (north sheet)"` / `" (west)"` / `" (east)"`
    naming `cell`'s own position relative to the seam at `(lat, lon)`
    (plan, "Requests per side": a seam crossing has one position per
    sheet, so the click request must say which one) -- or `""` away
    from a seam. Checked against the *two* sides of `cell` that meet at
    that corner (`_SIDES_FOR_CORNER`), not every side of the cell, so an
    unrelated seam elsewhere on the cell's boundary does not mislabel
    it. A cell's own `south`/`north` side being the seam means the
    *opposite* direction names this cell (its south side on the seam
    puts the cell north of it); same for `east`/`west`. A true 4-way
    seam corner (both directions at once) is not expected on this
    chart's own graticule (`implementation.md`'s own real-sheet survey)
    and is not specially handled -- whichever check runs first wins."""
    sides = _SIDES_FOR_CORNER.get((lat - cell[0], lon - cell[1]))
    if sides is None:
        return ""
    by_side = dict(zip(SIDES, cell_edges(cell), strict=True))
    is_seam = {
        side: states.get(by_side[side].key, "no_data") in ("seam", "unsure")
        for side in sides
    }
    if is_seam.get("south"):
        return " (north sheet)"
    if is_seam.get("north"):
        return " (south sheet)"
    if is_seam.get("east"):
        return " (west)"
    if is_seam.get("west"):
        return " (east)"
    return ""


def _requested_click_for_cell(
    cell: Cell, missing: Sequence[Side], states: Mapping[str, EdgeState]
) -> RequestedClick:
    """A corner of `cell` worth clicking: next to its first missing
    side, or the cell's own south-west corner when nothing is missing
    (plan, "Missing sides": "uses an anchor click on its corners"). The
    label names which sheet this cell is on when that corner is a seam
    crossing (`_sheet_position_label`), since a crossing has one
    position per sheet and an unlabelled click cannot say which."""
    lat0, lon0 = cell
    d_lat, d_lon = _CORNERS_FOR_SIDE[missing[0]][0] if missing else (0, 0)
    lat, lon = lat0 + d_lat, lon0 + d_lon
    label = _format_click_label(lat, lon) + _sheet_position_label(
        cell, lat, lon, states
    )
    return RequestedClick("anchor", lat, lon, label)


def _anchor_control(click: Mapping[str, Any]) -> ChartControl | None:
    """One `anchor`/`check` click as a 2-D `point` `ChartControl`, or
    `None` for anything malformed -- this module stays independently
    defensive about a value that crossed the tool's own HTTP boundary
    (root `CLAUDE.md`, "every float that crosses a boundary"), rather
    than trusting the server already validated it."""
    lat, lon, px = click.get("lat"), click.get("lon"), click.get("px")
    if (
        not isinstance(lat, int)
        or isinstance(lat, bool)
        or not isinstance(lon, int)
        or isinstance(lon, bool)
        or not isinstance(px, (list, tuple))
        or len(px) != 2
    ):
        return None
    try:
        col, row = float(px[0]), float(px[1])
    except (TypeError, ValueError):
        return None
    click_id = click.get("id")
    group = f"click:{click_id}" if isinstance(click_id, str) and click_id else "click:?"
    try:
        return ChartControl(
            px=(col, row),
            kind="point",
            value=float(lat),
            value2=float(lon),
            group=group,
        )
    except ValueError:
        return None


def _offset_stats(
    offsets: Sequence[tuple[float, float]],
) -> tuple[float, float, float]:
    """Median `(dx, dy)` px offset and robust sigma (px, 1.4826*MAD) of
    a set of offsets from the base projection."""
    mdx = statistics.median(o[0] for o in offsets)
    mdy = statistics.median(o[1] for o in offsets)
    dev = [math.hypot(o[0] - mdx, o[1] - mdy) for o in offsets]
    sigma_px = 1.4826 * statistics.median(dev) + 1e-6
    return mdx, mdy, sigma_px


def _offset_of(
    ctrl: ChartControl, base_model: ProjectionModel
) -> tuple[float, float] | None:
    """An anchor click's own `(dx, dy)` offset from the base projection
    -- `ctrl.value`/`value2` are already its exact lat/lon, so (unlike
    `_edge_sample`) no edge is needed to know the target position."""
    if ctrl.kind != "point":
        return None
    base_px = base_model.latlon_to_px(ctrl.value, ctrl.value2)
    return ctrl.px[0] - base_px[0], ctrl.px[1] - base_px[1]


def _resolve_one_seam(
    sample_offsets: Sequence[tuple[float, float]],
    base_offsets_by_id: Mapping[str, Sequence[tuple[float, float]]],
    metres_per_px: float,
) -> str | None:
    """`sample_offsets` (one seam edge's own accepted-line offsets from
    the base projection) go to whichever candidate's own offsets
    explain them within `OWNERSHIP_SIGMA_K` robust sigmas of that
    candidate's own scale (floored at `OWNERSHIP_SIGMA_FLOOR_M`),
    compared directly in `_edge_sample`'s offset field, not a refit
    projection model -- ownership is a same-vs-different-sheet
    classification, which this offset's shared TM-vs-chart bias does
    not corrupt (every nearby candidate carries roughly the same bias);
    the per-cell fit itself moved away from this offset field in U20's
    pixel-space correction (`EdgeCurve`'s own module comment), but this
    function did not need to, and keeps it. A refit was tried first and
    rejected:
    a cell's own three non-seam edges are always two lines in one
    direction and one in the other, which cannot identify a general
    6-parameter affine uniquely (two solutions residual-free on the
    training lines but hundreds of metres apart on the ground); Gauss-
    Newton then locked onto whichever residual-free solution happened
    to sit near the shared seed, independent of which candidate was
    actually right. Caught by `test_fit_cells_seam_cell_uses_own_side`
    reading unresolved before this was fixed. A tie (both candidates
    explain the samples, or neither does) is left unresolved: the
    plan's "needs a click". Generic over what a candidate *is* --
    Stage 2.4 called this with one candidate per paper sheet,
    `resolve_cell_seam_ownership` below with one per cell."""
    ok: list[str] = []
    for candidate_id, offsets in base_offsets_by_id.items():
        if len(offsets) < MIN_CONTROLS_FOR_OWNERSHIP_FIT:
            continue
        mdx, mdy, sigma_px = _offset_stats(offsets)
        errors_m = [
            metres_per_px * math.hypot(dx - mdx, dy - mdy) for dx, dy in sample_offsets
        ]
        threshold = OWNERSHIP_SIGMA_K * max(
            metres_per_px * sigma_px, OWNERSHIP_SIGMA_FLOOR_M
        )
        if statistics.median(errors_m) <= threshold:
            ok.append(candidate_id)
    if len(ok) == 1:
        return ok[0]
    return None


def _cell_key(cell: Cell) -> str:
    return f"{cell[0]}_{cell[1]}"


def resolve_cell_seam_ownership(
    all_cells: set[Cell],
    states: Mapping[str, EdgeState],
    controls_by_edge: Mapping[str, Sequence[ChartControl]],
    anchor_by_cell: Mapping[Cell, Sequence[ChartControl]],
    base_model: ProjectionModel,
    metres_per_px: float,
) -> dict[str, Cell | None]:
    """The owning cell for every `seam`/`unsure` edge (`FIT_EXEMPT_SEAM_EDGES`
    excluded -- U20's off-grid border is never a two-sided seam for the
    fit) with at least one accepted sample, between two cells that both
    have data -- or `None` when unresolved. Each candidate's own base is
    its *other* three edges' own measured samples plus its anchor
    clicks, which is what fixes Stage 2.4's real-run failure: a whole
    paper sheet's interior was too sloppy a model to discriminate
    (`implementation.md`); a single cell's other three edges are not."""
    owner: dict[str, Cell | None] = {}
    seen: set[str] = set()
    for cell in all_cells:
        for edge in cell_edges(cell):
            key = edge.key
            if key in seen or key in FIT_EXEMPT_SEAM_EDGES:
                continue
            if states.get(key, "no_data") not in ("seam", "unsure"):
                continue
            samples = controls_by_edge.get(key, [])
            if not samples:
                continue
            a, b = edge.cells()
            if a not in all_cells or b not in all_cells:
                continue
            seen.add(key)
            sample_offsets = [
                (s[1], s[2])
                for c in samples
                if (s := _edge_sample(edge, c, base_model)) is not None
            ]
            if not sample_offsets:
                owner[key] = None
                continue
            base_offsets_by_id: dict[str, list[tuple[float, float]]] = {}
            for c in (a, b):
                own: list[tuple[float, float]] = []
                for other_edge in cell_edges(c):
                    if other_edge.key == key:
                        continue
                    for ctrl in controls_by_edge.get(other_edge.key, []):
                        s = _edge_sample(other_edge, ctrl, base_model)
                        if s is not None:
                            own.append((s[1], s[2]))
                for ctrl in anchor_by_cell.get(c, []):
                    o = _offset_of(ctrl, base_model)
                    if o is not None:
                        own.append(o)
                base_offsets_by_id[_cell_key(c)] = own
            resolved = _resolve_one_seam(
                sample_offsets, base_offsets_by_id, metres_per_px
            )
            owner[key] = (
                None if resolved is None else (a if resolved == _cell_key(a) else b)
            )
    return owner


def _fraction_along(edge: GridEdge, lat: float, lon: float) -> float:
    """`lat`/`lon`'s own fraction along `edge` (`0.0` at `edge.ends()`'s
    first end, `1.0` at its second), unclamped."""
    (lat0, lon0), (lat1, lon1) = edge.ends()
    if edge.kind == "meridian":
        span = lat1 - lat0
        return 0.0 if span == 0.0 else (lat - lat0) / span
    span = lon1 - lon0
    return 0.0 if span == 0.0 else (lon - lon0) / span


def _edge_sample(
    edge: GridEdge, ctrl: ChartControl, base_model: ProjectionModel
) -> tuple[float, float, float] | None:
    """`ctrl`'s own `(t, dx, dy)` sample for `edge`'s offset curve:
    `measured_px - base_model.latlon_to_px(true lat/lon)` at `ctrl`'s
    own position along the edge; `None` if `ctrl` is not a sample of
    this edge at all.

    Seam-ownership only (`resolve_cell_seam_ownership`) since the U20
    pixel-space correction (`implementation.md`): deciding *which*
    nearby cell a contested sample belongs to tolerates this offset's
    systematic TM-vs-real-chart bias (it affects every nearby candidate
    alike), which is why ownership was not the thing the real run's
    481 m held-out error implicated. The per-cell fit itself
    (`fit_edge_curve_px`) no longer uses this -- it needs the bias
    itself to be near zero, which this offset is not, far from
    `base_model.shape`.

    `meridian`/`parallel`: `ctrl.group` already names the exact
    `GridEdge` it was measured on (`chartlines._controls`/
    `_secondary_controls`); `t` comes from the base projection's own
    inverse at the measured px, close enough to order/parameterise the
    sample -- the across-line error being modelled is tens of px
    against a ~90 km edge.

    `point` (an anchor/check click, always at a whole-degree crossing,
    `_anchor_control`): `ctrl.value`/`value2` are the crossing's *exact*
    lat/lon, so this only matches when that crossing is one of `edge`'s
    own two ends, and `t` is then exactly `0.0` or `1.0`."""
    if ctrl.kind in ("meridian", "parallel"):
        if ctrl.group != edge.key:
            return None
        lat, lon = base_model.px_to_latlon(*ctrl.px)
        t = min(1.0, max(0.0, _fraction_along(edge, lat, lon)))
        target_lat, target_lon = edge.latlon_at(t)
    elif ctrl.kind == "point":
        (lat0, lon0), (lat1, lon1) = edge.ends()
        if (ctrl.value, ctrl.value2) not in ((lat0, lon0), (lat1, lon1)):
            return None
        target_lat, target_lon = ctrl.value, ctrl.value2
    else:
        return None
    base_px = base_model.latlon_to_px(target_lat, target_lon)
    t_final = _fraction_along(edge, target_lat, target_lon)
    return t_final, ctrl.px[0] - base_px[0], ctrl.px[1] - base_px[1]


@dataclass(frozen=True, slots=True)
class EdgeCurve:
    """One `GridEdge`'s own curve, directly in chart px (U20's
    pixel-space correction, module comment above): the straight chord
    between its own two corners `a_px`/`b_px` (at `t=0`/`t=1`), plus a
    single scalar bow term perpendicular to that chord,
    `bow * t*(1-t)`. A Coons patch built from four of these is exact at
    the cell's boundary (plan, "Cell model"). `n_samples` is `0` for a
    curve this fit never measured -- borrowed by `_predict_side` for a
    held-out check, or for a genuinely missing side -- the distinction a
    report needs to tell "measured" from "borrowed"."""

    a_px: tuple[float, float]
    b_px: tuple[float, float]
    bow: float
    n_samples: int

    def px_at(self, t: float) -> tuple[float, float]:
        ax, ay = self.a_px
        bx, by = self.b_px
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        nx, ny = (-dy / length, dx / length) if length > 1e-9 else (0.0, 0.0)
        bend = self.bow * t * (1.0 - t)
        return ax + dx * t + bend * nx, ay + dy * t + bend * ny


def _poly1d_fit(
    ts: Sequence[float], ys: Sequence[float], degree: int
) -> tuple[float, ...]:
    """Ordinary least squares, `y ~ sum(c_k * t**k)`: small and
    self-contained (at most 2 unknowns, `fit_edge_curve_px`'s own degree
    1 chord fit) -- not the projection maths `chartfit_solve.
    _weighted_least_squares` solves, so that module's (deliberately
    module-private) solver is not reached into. Raises `ValueError` if
    the normal-equation system is singular (e.g. every sample at the
    same `t`)."""
    n = degree + 1
    rows = [[t**k for k in range(n)] for t in ts]
    xtx = [[0.0] * n for _ in range(n)]
    xty = [0.0] * n
    for row, y in zip(rows, ys, strict=True):
        for i in range(n):
            xty[i] += row[i] * y
            for j in range(n):
                xtx[i][j] += row[i] * row[j]
    aug = [xtx[i] + [xty[i]] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-9:
            raise ValueError("singular edge-curve fit")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        factor = aug[col][col]
        aug[col] = [v / factor for v in aug[col]]
        for r in range(n):
            if r == col:
                continue
            f = aug[r][col]
            if f != 0.0:
                aug[r] = [v - f * aug[col][i] for i, v in enumerate(aug[r])]
    return tuple(aug[r][n] for r in range(n))


def _chord_param(
    a_px: tuple[float, float], b_px: tuple[float, float], px: tuple[float, float]
) -> tuple[float, float]:
    """`px`'s own `(t, perp)` against the chord `a_px -> b_px`: `t` its
    fractional projection onto the chord (`0` at `a_px`, `1` at `b_px`),
    `perp` its signed perpendicular distance from it, both in chart px.
    Pure pixel geometry -- no projection model, which is the whole point
    of U20's correction (module comment above)."""
    ax, ay = a_px
    bx, by = b_px
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    if length < 1e-9:
        return 0.0, 0.0
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux
    rx, ry = px[0] - ax, px[1] - ay
    return (rx * ux + ry * uy) / length, rx * nx + ry * ny


def _rough_chord(
    edge: GridEdge, base_model: ProjectionModel
) -> tuple[tuple[float, float], tuple[float, float]]:
    """`edge`'s own two corners as the base projection predicts them --
    a bootstrap for ordering a real sample along the edge
    (`fit_edge_curve_px`'s own rough `t`) and the last-resort corners
    for an edge with no data at all. Never the fitted chord or the
    bow's own reference once real samples exist: using this for
    *position*, not just rough ordering/direction, is what U20's real
    run showed carries tens of px of TM-vs-real-chart curvature (module
    comment above)."""
    (lat0, lon0), (lat1, lon1) = edge.ends()
    return base_model.latlon_to_px(lat0, lon0), base_model.latlon_to_px(lat1, lon1)


def _fit_bow(
    a_px: tuple[float, float],
    b_px: tuple[float, float],
    samples_px: Sequence[tuple[float, float]],
) -> float:
    """The single scalar bow (`EdgeCurve.bow`, perpendicular to the
    chord `a_px -> b_px`, `bow * t*(1-t)`) that best fits `samples_px`
    against that chord, gated by `EDGE_CURVE_QUADRATIC_MIN_SAMPLES` so a
    short or sparse edge is never over-fit to its own noise. Shared by
    `fit_edge_curve_px`'s own chord-then-bow fit and `_cell_corners`'
    corner-pinned rebuild (module comment, "U20 correction 2") -- both
    need the same residual fit, against two different chords."""
    if len(samples_px) < EDGE_CURVE_QUADRATIC_MIN_SAMPLES:
        return 0.0
    perp_pts = [_chord_param(a_px, b_px, p) for p in samples_px]
    num = sum(t * (1 - t) * perp for t, perp in perp_pts)
    den = sum((t * (1 - t)) ** 2 for t, perp in perp_pts)
    return num / den if den > 1e-9 else 0.0


def fit_edge_curve_px(
    rough_a: tuple[float, float],
    rough_b: tuple[float, float],
    samples_px: Sequence[tuple[float, float]],
) -> EdgeCurve:
    """`edge`'s own curve, fit directly from `samples_px` (its own
    measured chart px, any order) -- the chord by ordinary least squares
    against each sample's rough `t` (projected onto `rough_a`/
    `rough_b`, bootstrap-only, `_rough_chord`), then one scalar bow term
    from the perpendicular residual against *that* fitted chord.
    `EDGE_CURVE_LINEAR_MIN_SAMPLES`/`_QUADRATIC_MIN_SAMPLES` gate the
    two stages; with too few samples (or a singular fit -- every sample
    at the same rough `t`) falls back to the rough corners themselves,
    `bow=0.0`, except a *single* sample near one rough end replaces
    that end exactly -- an anchor click is always at a whole-degree
    crossing (`_anchor_control`), so with exactly one real sample it is
    nearly always this, and using it for that corner is strictly better
    than discarding it (found via
    `test_fit_cells_missing_side_needs_click_then_good_after_anchor`:
    discarding it left the held-out check comparing against a rough,
    uncorrected corner tens of px off). Called with an empty
    `samples_px` for a genuinely missing side, where it is the same as
    the rough-corner fallback."""
    if len(samples_px) < EDGE_CURVE_LINEAR_MIN_SAMPLES:
        if len(samples_px) == 1:
            t, _ = _chord_param(rough_a, rough_b, samples_px[0])
            if t < 0.5:
                return EdgeCurve(samples_px[0], rough_b, 0.0, 1)
            return EdgeCurve(rough_a, samples_px[0], 0.0, 1)
        return EdgeCurve(rough_a, rough_b, 0.0, len(samples_px))
    ts = [_chord_param(rough_a, rough_b, p)[0] for p in samples_px]
    xs = [p[0] for p in samples_px]
    ys = [p[1] for p in samples_px]
    try:
        cx = _poly1d_fit(ts, xs, 1)
        cy = _poly1d_fit(ts, ys, 1)
    except ValueError:
        return EdgeCurve(rough_a, rough_b, 0.0, len(samples_px))
    a_px = (cx[0], cy[0])
    b_px = (cx[0] + cx[1], cy[0] + cy[1])
    return EdgeCurve(a_px, b_px, _fit_bow(a_px, b_px, samples_px), len(samples_px))


def _predict_side(
    side: Side,
    curves: Mapping[Side, EdgeCurve],
    fallback_bow_by_kind: Mapping[LineKind, float],
) -> EdgeCurve:
    """`side`'s own corners (from `curves[side]`, real or already a
    rough fallback -- the caller always has one) with a *borrowed* bow:
    its own opposite side's bow if that side has real data
    (`_OPPOSITE`), the survey-wide median bow for an edge of this kind
    otherwise (`fallback_bow_by_kind`, `_SIDE_KIND`) -- "a single bow
    term per edge from the opposite side or the neighbours" (U20's
    pixel-space correction, `implementation.md`): the real chart's bow
    is a property of one direction's own paper, not of this cell's
    cross-ways lines, which is why this reads the opposite side rather
    than the two perpendicular ones the pre-correction design used.
    Used both to synthesise a genuinely missing side so the Coons patch
    still has all four, and, with a held-out side's own real corners,
    to predict that side for the held-out check."""
    own = curves[side]
    opposite = curves[_OPPOSITE[side]]
    bow = (
        opposite.bow
        if opposite.n_samples > 0
        else fallback_bow_by_kind.get(_SIDE_KIND[side], 0.0)
    )
    return EdgeCurve(own.a_px, own.b_px, bow, 0)


def _fallback_bow_by_kind(
    cells: Iterable[Cell], curve_by_key: Mapping[str, EdgeCurve]
) -> dict[LineKind, float]:
    """The survey-wide median bow of every edge with a real
    (`n_samples > 0`) curve, one figure per `meridian`/`parallel` --
    `_predict_side`'s "neighbours" fallback when a side's own opposite
    side has no data either. Built once per `fit_cells` call, not once
    per cell: a global median is the whole point (U20's own
    observation that the real chart's parallels bow the same way)."""
    by_kind: dict[LineKind, list[float]] = {"meridian": [], "parallel": []}
    seen: set[str] = set()
    for cell in cells:
        for edge in cell_edges(cell):
            if edge.key in seen:
                continue
            seen.add(edge.key)
            curve = curve_by_key.get(edge.key)
            if curve is not None and curve.n_samples > 0:
                by_kind[edge.kind].append(curve.bow)
    return {kind: statistics.median(bows) for kind, bows in by_kind.items() if bows}


def _line_intersection(
    a1: tuple[float, float],
    a2: tuple[float, float],
    b1: tuple[float, float],
    b2: tuple[float, float],
) -> tuple[float, float] | None:
    """The point where the infinite line through `a1`/`a2` crosses the
    infinite line through `b1`/`b2`; `None` when the two are parallel
    (or nearly so) to the floating-point noise floor -- a meridian and
    a parallel chord are never genuinely parallel on this chart, so
    this is a numerical guard (`_cell_corners`'s own fallback), not a
    case the real data is expected to hit."""
    x1, y1 = a1
    x2, y2 = a2
    x3, y3 = b1
    x4, y4 = b2
    denom = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(denom) < 1e-9:
        return None
    cross_a = x1 * y2 - y1 * x2
    cross_b = x3 * y4 - y3 * x4
    return (
        (cross_a * (x3 - x4) - (x1 - x2) * cross_b) / denom,
        (cross_a * (y3 - y4) - (y1 - y2) * cross_b) / denom,
    )


#: One chart position, px.
Px = tuple[float, float]

#: Whether a corner's final position came from a direct chart reading
#: (`chartlines.read_corners`, U20 correction 4), a user click used as
#: a fallback for an unreadable axis, or neither -- `fit_cells`' own
#: pre-correction-4 chord intersection (`_cell_corners`), the one case
#: this type itself never names (there is nothing to resolve to).
CornerSource = Literal["measured", "click"]


@dataclass(frozen=True, slots=True)
class CornerRead:
    """One cell's own direct reading of one of its 4 corners, from the
    chart ink next to it, extending only along that cell's own two
    sides (U20 correction 4 -- `implementation.md`'s own account of
    why a corner must be read, not inferred from a far-field chord;
    `chartlines.read_corners` builds these). `xs` is the meridian's own
    candidate columns there, `ys` the parallel's own candidate rows,
    read **independently** -- like `chartlines.crossing_measurements`
    before this correction, and for the same reason (that module's own
    docstring): blending a well-measured axis with a less-reliable one
    only drags the good one down.

    **`xs`/`ys` carry every candidate that cleared the half-line
    search's own peak bar, best (highest-scoring) first, never
    collapsed to one (U20 correction 5)**: U20 correction 4, as
    shipped, kept only the single best-scoring peak per axis, which is
    exactly what let a tick row, a road, a green grid line or a
    neighbouring sheet's own line win a corner outright on the real
    Syria 32m chart (23+ corners, some by >1 km, `plan.md`'s dated
    "U20 correction 5" note) -- with one candidate per cell, no later
    cross-cell vote (`_vote`, `resolve_corners`) could ever recover
    from a wrong one, because the true line's own candidate was
    already discarded before voting ever saw it. Either tuple is empty
    where nothing next to this corner, on this cell's own side,
    cleared the dominance bar on that axis at all. `x`/`y` are the
    convenience top candidate, for a caller that only ever wants one
    (`corner_quality_report`, this type's own JSON round-trip);
    `prior` is the base-model prediction this corner's own search
    started from -- `_vote`'s own "nearest the prior" tie-break needs
    it per corner, not per group (ported from the corner-reading
    prototype, evidence directory `corner-reading-2026-12-14`,
    `pick.py`'s own `vote()`)."""

    xs: tuple[float, ...] = ()
    ys: tuple[float, ...] = ()
    prior: Px = (0.0, 0.0)

    @property
    def x(self) -> float | None:
        return self.xs[0] if self.xs else None

    @property
    def y(self) -> float | None:
        return self.ys[0] if self.ys else None


#: `resolve_corners`'s own clustering tolerance when a vertex's
#: incident cells (sharing one paper sheet) disagree slightly:
#: candidates within this many px of each other count as the same
#: reading. From the corner-reading prototype (evidence directory
#: `corner-reading-2026-12-14`, `pick.py`'s own `vote()`), which used
#: the same figure against the real Syria 32m chart.
CORNER_VOTE_CLUSTER_PX = 4.0

#: `_vote`'s own tie-break scale: this many px of distance from the
#: group's prior costs a candidate cluster as much as one fewer
#: distinct supporting cell. From the corner-reading prototype
#: (`pick.py vote()`'s own `/60`), unchanged -- the real Syria survey
#: never needed it retuned (`plan.md`'s U20 correction 5 section).
CORNER_VOTE_PRIOR_SCALE_PX = 60.0


def _vote(
    candidates: Sequence[tuple[float, int]], prior: float
) -> tuple[float, int] | None:
    """The position supported by the largest number of *distinct*
    members, among every candidate any member offered on this axis
    (`candidates`: `(position, member_index)` pairs, several per
    member -- U20 correction 5 restores this against U20 correction
    4's own collapse to one candidate per member, `CornerRead`'s own
    docstring has the reason). For every candidate position, its own
    cluster is every candidate (from any member) within
    `CORNER_VOTE_CLUSTER_PX` of it; the winning cluster is the one
    whose *distinct* member count is highest, ties broken by nearness
    to `prior` (`CORNER_VOTE_PRIOR_SCALE_PX`) -- the corner-reading
    prototype's own `pick.py vote()`, restored rather than reinvented.
    Returns that cluster's own median position and its distinct-member
    count, or `None` when `candidates` is empty (nothing to vote on at
    all, never called with it empty by `resolve_corners` either, which
    checks first)."""
    if not candidates:
        return None
    best: tuple[float, float, int] | None = None  # (score, position, n)
    for p, _ in candidates:
        near = [(q, m) for q, m in candidates if abs(q - p) <= CORNER_VOTE_CLUSTER_PX]
        n = len({m for _, m in near})
        score = n - abs(p - prior) / CORNER_VOTE_PRIOR_SCALE_PX
        if best is None or score > best[0]:
            best = (score, statistics.median(q for q, _ in near), n)
    assert best is not None
    return best[1], best[2]


def _sheet_groups(
    vertex: tuple[int, int], cells: set[Cell], states: Mapping[str, EdgeState]
) -> list[set[Cell]]:
    """`cells` (the up to 4 incident on whole-degree `vertex`), split
    into the groups that share one paper sheet there -- joined across
    a non-seam edge, split at a seam (`edge_is_seam`, the same
    definition `fit_cells` itself reads), the same rule
    `assemble_sheets` applies chart-wide, here applied locally to one
    vertex's own 4 neighbours. Ported from the corner-reading
    prototype's own `pick.py groups()` (evidence directory
    `corner-reading-2026-12-14`). By border label only -- a group this
    returns can still disagree internally on real evidence
    (`_evidence_groups`, called after this by `resolve_corners`, is
    what catches that)."""
    lat, lon = vertex
    nw, ne, sw, se = (lat, lon - 1), (lat, lon), (lat - 1, lon - 1), (lat - 1, lon)
    links = (
        (nw, ne, GridEdge("meridian", lon, lat).key),
        (sw, se, GridEdge("meridian", lon, lat - 1).key),
        (nw, sw, GridEdge("parallel", lat, lon - 1).key),
        (ne, se, GridEdge("parallel", lat, lon).key),
    )
    groups: dict[Cell, set[Cell]] = {c: {c} for c in cells}
    for a, b, key in links:
        if a in groups and b in groups and not edge_is_seam(key, states):
            merged = groups[a] | groups[b]
            for c in merged:
                groups[c] = merged
    out: list[set[Cell]] = []
    for g in groups.values():
        if g not in out:
            out.append(g)
    return out


def _clearly_disagrees(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    """Whether every one of `a`'s own candidates sits more than
    `CORNER_VOTE_CLUSTER_PX` from every one of `b`'s -- "clearly read
    at different positions" (`plan.md`'s U20 correction 5 section),
    not merely "disagree on their own best guess": a member's own top
    candidate can be wrong (`CornerRead`'s own docstring) without its
    *other* candidates disagreeing with a real sheet-mate, so this
    checks every pairing before calling it a genuine split. `False`
    (nothing to disagree with) when either is empty."""
    if not a or not b:
        return False
    return all(abs(x - y) > CORNER_VOTE_CLUSTER_PX for x in a for y in b)


def _evidence_groups(
    members: Sequence[tuple[Cell, Corner]],
    reads: Mapping[tuple[Cell, Corner], CornerRead],
) -> list[list[tuple[Cell, Corner]]]:
    """`members` (one paper-sheet group's own incident cells at a
    vertex, already grouped by border label, `_sheet_groups`), split
    further by evidence (`plan.md`'s U20 correction 5 section): two
    members whose own readings *clearly* disagree (`_clearly_
    disagrees`, either axis) do not share a corner, whatever the
    border labels around them say -- a vertex's border can be labelled
    `not_seam` everywhere and still carry a real jog between two of its
    own sheets (the known 36N 36E vertex; also 36N 34E-36E, found by
    this correction). Pairwise union-find: two members merge when they
    agree, or when at least one has nothing to disagree with on every
    axis (silence is never evidence of a split) -- never when they
    clearly disagree. Never changes a stored border label -- this only
    decides which of a border group's own members get voted together,
    nothing `assemble_sheets`/`bookkeeping_states` read."""
    parent: dict[tuple[Cell, Corner], tuple[Cell, Corner]] = {m: m for m in members}

    def find(m: tuple[Cell, Corner]) -> tuple[Cell, Corner]:
        while parent[m] != m:
            parent[m] = parent[parent[m]]
            m = parent[m]
        return m

    def union(a: tuple[Cell, Corner], b: tuple[Cell, Corner]) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for i, a in enumerate(members):
        for b in members[i + 1 :]:
            ra, rb = reads.get(a), reads.get(b)
            if ra is None or rb is None:
                union(a, b)
                continue
            if _clearly_disagrees(ra.xs, rb.xs) or _clearly_disagrees(ra.ys, rb.ys):
                continue
            union(a, b)

    out: dict[tuple[Cell, Corner], list[tuple[Cell, Corner]]] = {}
    for m in members:
        out.setdefault(find(m), []).append(m)
    return list(out.values())


def resolve_corners(
    cells: Iterable[Cell],
    states: Mapping[str, EdgeState],
    reads: Mapping[tuple[Cell, Corner], CornerRead],
    crossing_clicks: Iterable[Mapping[str, Any]],
) -> dict[tuple[Cell, Corner], tuple[Px, CornerSource]]:
    """U20 correction 4: one position per paper sheet per whole-degree
    vertex, from each incident cell's own direct chart reading
    (`reads`, `chartlines.read_corners`) rather than `fit_cells`' own
    per-cell chord intersection (`_cell_corners`, still the fallback
    for whatever this leaves unresolved). Pure and offline-half, like
    the rest of this module -- `reads` is already measured; this only
    groups and votes, so it costs nothing to re-run on every `--watch`
    poll iteration, unlike `reads` itself (`chartlines.read_corners`'s
    own docstring).

    Per vertex: split its up to 4 incident cells into the groups that
    share one paper sheet by border label (`_sheet_groups`), then split
    each of those further by evidence (`_evidence_groups`, U20
    correction 5: "where the sheets on two sides are clearly read at
    different positions, they don't share a corner, even if the border
    is labelled `not_seam`" -- `plan.md`'s own dated note). Within each
    resulting sub-group, vote `x` and `y` **independently** across
    every member's own candidates (`_vote`, several per member, never
    blending the two axes -- `CornerRead`'s own docstring has the
    reason for both). A sub-group resolved on both axes gets
    `"measured"` -- **but only for the members whose own reading
    actually agrees with the vote** (within `CORNER_VOTE_CLUSTER_PX` on
    every candidate it has for an axis): `_evidence_groups` already
    removes a *clear* disagreement, but "within tolerance of the
    winning cluster" and "clearly disagrees with every other member"
    are not quite the same test, so a member can still slip through
    evidence-grouping and land on the losing side of its own
    sub-group's vote; this is the same safety net U20 correction 4
    shipped, kept unchanged.

    **A sub-group of exactly one member, split out of a border group
    that had more than one, is never treated as its own measured
    sheet** -- one member disagreeing with the rest of a real sheet
    group is at least as likely to be a single bad reading (found on
    the real Syria 32m survey: one cell's own read landed on a nearby
    feature, not the true line) as a genuinely distinct one-cell sheet
    fragment, so it falls through to `_cell_corners`'s own
    intersection instead, same as an unread corner -- the discipline
    U20 correction 4 shipped for its own single-winner vote, carried
    forward here for the sub-group case. A border group that was
    *already* a singleton (an isolated cell with no sheet-mate at this
    vertex at all) is unaffected: it still votes on its own candidates
    (`_vote`'s own "nearest the prior" tie-break is exactly for this).
    A sub-group left short on either axis falls back whole to the mean
    of whatever `anchor`/`seed` click(s) landed at that vertex -- a
    seam crossing's own click is sometimes one compromise position
    shared by both sheets (finding 1, `plan.md`'s U20 correction 4
    section: the user made one click midway between two sheets'
    differing printed positions), as `"click"`. A sub-group with
    neither is left out of the result entirely -- `_cell_corners`'s
    own intersection fallback continues to apply for it, unchanged;
    this function has nothing further to say about it (a caller
    reports that case as `"inferred"`, this type's one value this
    function itself never returns)."""
    cell_set = set(cells)
    by_vertex: dict[tuple[int, int], set[Cell]] = {}
    for cell in cell_set:
        for d_lat in (0, 1):
            for d_lon in (0, 1):
                by_vertex.setdefault((cell[0] + d_lat, cell[1] + d_lon), set()).add(
                    cell
                )
    clicks_by_vertex: dict[tuple[int, int], list[Px]] = {}
    for click in crossing_clicks:
        if click.get("kind") not in ("anchor", "seed"):
            continue
        ctrl = _anchor_control(click)
        if ctrl is None:
            continue
        clicks_by_vertex.setdefault((int(ctrl.value), int(ctrl.value2)), []).append(
            ctrl.px
        )

    out: dict[tuple[Cell, Corner], tuple[Px, CornerSource]] = {}
    for vertex, incident in by_vertex.items():
        for border_group in _sheet_groups(vertex, incident, states):
            border_members = [
                (cell, (vertex[0] - cell[0], vertex[1] - cell[1]))
                for cell in border_group
            ]
            for members in _evidence_groups(border_members, reads):
                if len(members) == 1 and len(border_members) > 1:
                    continue  # a lone disagreement within a real sheet group
                x_candidates = [
                    (v, i)
                    for i, key in enumerate(members)
                    for v in (reads[key].xs if key in reads else ())
                ]
                y_candidates = [
                    (v, i)
                    for i, key in enumerate(members)
                    for v in (reads[key].ys if key in reads else ())
                ]
                priors = [reads[key].prior for key in members if key in reads]
                prior_x = statistics.median(p[0] for p in priors) if priors else 0.0
                prior_y = statistics.median(p[1] for p in priors) if priors else 0.0
                vote_x = _vote(x_candidates, prior_x)
                vote_y = _vote(y_candidates, prior_y)
                if vote_x is not None and vote_y is not None:
                    px = (vote_x[0], vote_y[0])
                    for key in members:
                        read = reads.get(key)
                        if read is not None and (
                            (
                                read.xs
                                and all(
                                    abs(v - px[0]) > CORNER_VOTE_CLUSTER_PX
                                    for v in read.xs
                                )
                            )
                            or (
                                read.ys
                                and all(
                                    abs(v - px[1]) > CORNER_VOTE_CLUSTER_PX
                                    for v in read.ys
                                )
                            )
                        ):
                            continue  # disagrees with the vote on every candidate
                        out[key] = (px, "measured")
                    continue
                click_pts = clicks_by_vertex.get(vertex)
                if click_pts:
                    click_px = (
                        statistics.mean(p[0] for p in click_pts),
                        statistics.mean(p[1] for p in click_pts),
                    )
                    for key in members:
                        out[key] = (click_px, "click")
    return out


def _cell_corners(
    cell: Cell,
    curves: Mapping[Side, EdgeCurve],
) -> dict[Corner, tuple[float, float]]:
    """`cell`'s own 4 corner positions (U20 correction 2, main loop,
    2026-12-11, `implementation.md`): each the intersection of the two
    sides that meet there, never either side's own extrapolated
    endpoint alone. A side's own chord (`fit_edge_curve_px`) is fit
    from samples that stop short of the real crossing (ink clutter --
    labels, ticks -- right at a seam/graticule intersection), so
    evaluating it *along its own length*, out to where it says `t=0`
    or `1`, extrapolates across that gap in the one direction its own
    fit constrains worst (`_poly1d_fit`'s slope has the most variance
    exactly along the fitted line, least across it). Intersecting with
    the *other*, roughly perpendicular side instead pins that same
    point using the other line's own perpendicular position, which
    does not need extrapolating along anything -- a live-data finding,
    not a synthetic one: 40 user anchors agreed with their own nearest
    traces to 0-2 px perpendicular while the traces themselves stopped
    5-30 px short of the crossing along the line, and cells built from
    the old (single-side-extrapolated) corners held out 480-500 m
    regardless.

    U20 correction 3 (`implementation.md`, "Desk check, first look": 24
    non-seam corners disagreeing by 150 m-1.9 km) found correction 2
    alone still not enough -- a *different* cell sharing this corner
    through a *different* 1-degree edge of the same meridian/parallel
    independently intersects its own two sides and can land somewhere
    else with no seam anywhere between them. Correction 3's own fix
    (pooling `near_crossing_point`'s offset into each side's
    regression, never a post-hoc override) improved this but left 23
    non-seam corners still over 150 m, because it was still built from
    the same far-field chords, just nudged.

    U20 correction 4 (`implementation.md`, "corner reading") replaces
    that: `fit_cells` now overrides the corner this function computes
    outright, **before** the bow refit below ever runs, whenever a
    direct chart reading exists for it (`given_corners`,
    `chartlines.read_corners`/`resolve_corners`) -- a post-hoc
    override, which correction 3's own account above warned against
    for a *different* source (a neighbour edge's unrelated, biased
    extrapolation). What makes this one safe where that one was not:
    `_fit_bow` (below) always refits the bow fresh against the side's
    own real samples and whatever chord results, so the only way an
    override can still blow up the bow is if the override itself
    disagrees badly with those real samples -- and a direct reading of
    the chart's own ink right at this corner, on this cell's own side,
    has no structural reason to, the way an unrelated neighbour's
    intersection did. This function's own intersection (above) is
    still what a corner falls back to wherever nothing could be read
    or clicked there.

    Falls back to the one available side's own endpoint when its
    partner at a corner has no real data (`n_samples == 0`), and to the
    rough (base-model) corner when neither does."""
    corners: dict[Corner, tuple[float, float]] = {}
    for corner, (side_a, side_b) in _SIDES_FOR_CORNER.items():
        ca, cb = curves[side_a], curves[side_b]
        pa = ca.a_px if _SIDE_ENDS[side_a][0] == corner else ca.b_px
        pb = cb.a_px if _SIDE_ENDS[side_b][0] == corner else cb.b_px
        if ca.n_samples > 0 and cb.n_samples > 0:
            crossing = _line_intersection(ca.a_px, ca.b_px, cb.a_px, cb.b_px)
            corners[corner] = pa if crossing is None else crossing
        elif ca.n_samples > 0:
            corners[corner] = pa
        elif cb.n_samples > 0:
            corners[corner] = pb
        else:
            corners[corner] = pa
    return corners


@dataclass(frozen=True, slots=True)
class CellModel:
    """The per-cell correction field, directly in chart px (U20's
    pixel-space correction, module comment above): `px_at(u, v)` is the
    Coons/transfinite patch of the four boundary curves (plan, "Cell
    model"), `u`/`v` the cell-local fraction in `[0, 1]` (`u` =
    longitude fraction, `v` = latitude fraction, `(0, 0)` at the cell's
    own south-west corner)."""

    cell: Cell
    south: EdgeCurve
    east: EdgeCurve
    north: EdgeCurve
    west: EdgeCurve

    def px_at(self, u: float, v: float) -> tuple[float, float]:
        c0x, c0y = self.south.px_at(u)
        c1x, c1y = self.north.px_at(u)
        d0x, d0y = self.west.px_at(1.0 - v)
        d1x, d1y = self.east.px_at(1.0 - v)
        c00x, c00y = self.south.px_at(0.0)
        c10x, c10y = self.south.px_at(1.0)
        c01x, c01y = self.north.px_at(0.0)
        c11x, c11y = self.north.px_at(1.0)
        bx = (1 - u) * (1 - v) * c00x + u * (1 - v) * c10x
        bx += (1 - u) * v * c01x + u * v * c11x
        by = (1 - u) * (1 - v) * c00y + u * (1 - v) * c10y
        by += (1 - u) * v * c01y + u * v * c11y
        return (
            (1 - v) * c0x + v * c1x + (1 - u) * d0x + u * d1x - bx,
            (1 - v) * c0y + v * c1y + (1 - u) * d0y + u * d1y - by,
        )

    def predict_px(self, lat: float, lon: float) -> tuple[float, float]:
        lat0, lon0 = self.cell
        u, v = lon - lon0, lat - lat0
        return self.px_at(u, v)


def _control_error_px(model: CellModel, ctrl: ChartControl) -> float:
    predicted = model.predict_px(ctrl.value, ctrl.value2)
    return math.hypot(predicted[0] - ctrl.px[0], predicted[1] - ctrl.px[1])


def _verdict_for_cell(
    held_out: ResidualStats, check_errors: Sequence[float]
) -> tuple[Verdict, str]:
    good = (
        held_out.median_m <= CELL_GOOD_HELDOUT_MEDIAN_M
        and held_out.max_m <= CELL_GOOD_HELDOUT_MAX_M
        and (not check_errors or max(check_errors) <= CELL_GOOD_HELDOUT_MAX_M)
    )
    detail = f"held-out median {held_out.median_m:.1f} m / max {held_out.max_m:.1f} m"
    if good:
        return "good", f"{detail}, within U20's first-cut bar"
    bad = (
        held_out.median_m > CELL_BAD_FACTOR * CELL_GOOD_HELDOUT_MEDIAN_M
        or held_out.max_m > CELL_BAD_FACTOR * CELL_GOOD_HELDOUT_MAX_M
    )
    if bad:
        return "bad", f"{detail}, exceeds {CELL_BAD_FACTOR:g}x the good bar"
    return "needs_click", f"{detail}, between good and bad"


@dataclass(frozen=True, slots=True)
class CellFitResult:
    """One 1x1 cell's Stage 2.4b outcome. `model` is `None` exactly when
    `verdict` is `no_data` or `needs_click` for having fewer than
    `MIN_USABLE_SIDES` real sides -- there is nothing to build a Coons
    patch from yet. `held_out` is the ruled-surface check (plan,
    "Check": predicting each side from the other three); `check_errors`
    are the user's optional, never-fitted check clicks against the
    final model, in ground metres."""

    cell: Cell
    model: CellModel | None
    n_sides: int
    held_out: ResidualStats
    check_errors: tuple[float, ...]
    verdict: Verdict
    reason: str
    requested_click: RequestedClick | None


def _cell_samples(
    cell: Cell,
    states: Mapping[str, EdgeState],
    controls_by_edge: Mapping[str, Sequence[ChartControl]],
    secondary_by_edge: Mapping[str, Sequence[ChartControl]],
    anchor_controls: Sequence[ChartControl],
    owner: Mapping[str, Cell | None],
) -> dict[Side, list[tuple[float, float]]]:
    """`cell`'s own measured chart px for each of its four sides (plan,
    "Seams": "each cell uses its own sheet's side of the line") --
    U20's pixel-space correction (module comment above) needs the raw
    px, not an offset, so there is no projection model to pass in here
    any more. A non-seam edge (`FIT_EXEMPT_SEAM_EDGES` included) is
    shared data -- both neighbour cells read the identical measured
    samples, so they agree there automatically. On a seam edge, the
    owning cell (per `resolve_cell_seam_ownership`) uses the measured
    ("primary") samples as normal; the other cell, and either cell when
    ownership did not resolve, uses "the measured jog" -- the doubled
    line's own measured samples (`secondary_by_edge`, wherever a
    segment showed one) -- falling through to a genuinely missing side
    if there is none.

    This is also the held-out check's own ground truth (`fit_cells`'s
    `held_errors_px` loop): every point this function returns is
    later asked "does the fitted curve predict you correctly", so it
    must hold only genuine chart measurements, never a modelling
    input -- U20 correction 4's own directly-read corners
    (`given_corners`) are applied to `_cell_corners`' own output
    afterward, never folded in here, for exactly that reason (`fit_cells`'
    own comment)."""
    south, east, north, west = cell_edges(cell)
    edges: dict[Side, GridEdge] = {
        "south": south,
        "east": east,
        "north": north,
        "west": west,
    }
    out: dict[Side, list[tuple[float, float]]] = {}
    for side, edge in edges.items():
        is_seam = edge_is_seam(edge.key, states)
        use_secondary = is_seam and owner.get(edge.key) != cell
        source = secondary_by_edge if use_secondary else controls_by_edge
        # An anchor only ever constrains the two sides it actually sits
        # on a corner of (`edge.ends()`) -- appending it to every side
        # regardless, the way the previous (offset-space) version could
        # afford to because `_edge_sample`'s own point-matching filtered
        # it back out, corrupted an unrelated side's chord by tens of
        # thousands of metres (found via
        # `test_fit_cells_missing_side_needs_click_then_good_after_anchor`).
        ends = edge.ends()
        out[side] = [
            c.px
            for c in (*source.get(edge.key, ()), *anchor_controls)
            if c.kind != "point" or (c.value, c.value2) in ends
        ]
    return out


def _anchor_fits_cell(
    cell: Cell,
    lat: int,
    lon: int,
    px: tuple[float, float],
    states: Mapping[str, EdgeState],
    controls_by_edge: Mapping[str, Sequence[ChartControl]],
    secondary_by_edge: Mapping[str, Sequence[ChartControl]],
    owner: Mapping[str, Cell | None],
    rough_by_key: Mapping[str, tuple[tuple[float, float], tuple[float, float]]],
) -> bool:
    """Whether an anchor click at `(lat, lon)`/`px` belongs to `cell`
    (plan, "anchors at seam crossings must apply per side"; main
    loop's own correction, "check perpendicular distance only, never
    distance along a line"): project it onto `cell`'s own two measured
    sides through that corner -- its meridian side and its parallel
    side (`_SIDES_FOR_CORNER`), each built from graticule samples only,
    never another anchor, so two anchors at one crossing (one per side)
    settle independently of each other. Accepted when every side with
    real data (`n_samples > 0`) agrees within `ANCHOR_CORNER_TOLERANCE_PX`
    *perpendicular* to that side's own chord (`_chord_param`'s `perp`,
    not the Euclidean distance to its corner -- a side's own corner
    position is exactly the unreliable quantity `_cell_corners` exists
    to fix, so this check must not lean on it); a side with no real
    data says nothing. `True` when neither side has real data -- there
    is nothing to check the click against, which is exactly a cell
    that would have requested this very click (plan, "accept it for
    the cells that requested it")."""
    sides = _SIDES_FOR_CORNER.get((lat - cell[0], lon - cell[1]))
    if sides is None:
        return False
    by_side = dict(zip(SIDES, cell_edges(cell), strict=True))
    samples_by_side = _cell_samples(
        cell, states, controls_by_edge, secondary_by_edge, (), owner
    )
    for side in sides:
        edge = by_side[side]
        curve = fit_edge_curve_px(*rough_by_key[edge.key], samples_by_side[side])
        if curve.n_samples == 0:
            continue
        _, perp = _chord_param(curve.a_px, curve.b_px, px)
        if abs(perp) > ANCHOR_CORNER_TOLERANCE_PX:
            return False
    return True


def _attribute_anchor_clicks(
    cell_list: Sequence[Cell],
    crossing_clicks: Sequence[Mapping[str, Any]],
    states: Mapping[str, EdgeState],
    controls_by_edge: Mapping[str, Sequence[ChartControl]],
    secondary_by_edge: Mapping[str, Sequence[ChartControl]],
    owner: Mapping[str, Cell | None],
    rough_by_key: Mapping[str, tuple[tuple[float, float], tuple[float, float]]],
) -> dict[Cell, list[ChartControl]]:
    """Every accepted `anchor` click, attributed per cell (plan,
    "anchors at seam crossings must apply per side"): at a seam
    crossing, the two sheets print the same degree line at two
    different positions, so an anchor placed at one sheet's own
    printed crossing is wrong for the cells on the other side of the
    seam -- this tests each candidate cell (every cell whose bounds
    contain the click's lat/lon, up to four at an ordinary crossing)
    against its own measured lines (`_anchor_fits_cell`) rather than
    handing the click to all of them. Processed in `crossing_clicks`'
    own order, so a later accepted click at the same `(cell, corner)`
    replaces an earlier one rather than being averaged in with it
    (same "latest wins" convention as `overrides_from_clicks`) -- two
    anchors at one crossing, one per side, still each go to their own
    cells independently, since acceptance never looks at other
    anchors, only at graticule samples."""
    attributed: dict[Cell, dict[tuple[int, int], ChartControl]] = {
        c: {} for c in cell_list
    }
    for click in crossing_clicks:
        if click.get("kind") != "anchor":
            continue
        ctrl = _anchor_control(click)
        if ctrl is None:
            continue
        lat, lon = int(ctrl.value), int(ctrl.value2)
        for cell in cell_list:
            if not (cell[0] <= lat <= cell[0] + 1 and cell[1] <= lon <= cell[1] + 1):
                continue
            if _anchor_fits_cell(
                cell,
                lat,
                lon,
                ctrl.px,
                states,
                controls_by_edge,
                secondary_by_edge,
                owner,
                rough_by_key,
            ):
                attributed[cell][(lat, lon)] = ctrl
    return {cell: list(corners.values()) for cell, corners in attributed.items()}


def fit_cells(
    cells: Iterable[Cell],
    states: Mapping[str, EdgeState],
    controls: Sequence[ChartControl],
    secondary_controls: Sequence[ChartControl],
    crossing_clicks: Iterable[Mapping[str, Any]],
    base_model: ProjectionModel,
    metres_per_px: float,
    given_corners: Mapping[tuple[Cell, Corner], tuple[Px, CornerSource]] | None = None,
) -> dict[Cell, CellFitResult]:
    """Stage 2.4b / U20: the per-cell Coons-patch correction field, seam
    ownership, held-out checks and the verdict, for every cell in
    `cells` (plan, "Cell model" / "Seams" / "Missing sides" / "Check").

    `controls` is every accepted graticule sample
    (`chartlines._controls`'s shape: `.group` is the `GridEdge` key it
    was measured on); `secondary_controls` is the hidden neighbour's own
    doubled-line samples (`chartlines._secondary_controls`), same
    shape. `given_corners` is U20 correction 4's own directly-read
    corner positions (`resolve_corners`, keyed by this cell and its own
    corner offset, `_SIDES_FOR_CORNER`'s convention) -- wherever one is
    given, it replaces `_cell_corners`' own chord-intersection estimate
    outright, below, rather than nudging it; wherever one is not, that
    corner keeps the intersection, unchanged from before this
    correction. Defaults to empty (not a mutable default's own state:
    never written to) so a caller that has not measured any corner
    directly, such as most of this module's own tests, is unaffected
    and gets exactly the pre-correction-4 behaviour. An `anchor` click
    is attributed per cell (`_attribute_anchor_clicks`,
    "anchors at seam crossings must apply per side") rather than
    contributing to every cell whose bounds contain its lat/lon --
    a seam crossing has one position per sheet, so a click at one
    sheet's own printed crossing is wrong for the cells on the other
    side. Seam *ownership* (`resolve_cell_seam_ownership`) still reads
    every candidate cell's anchors unattributed -- it is a
    same-vs-different-sheet classification that tolerates a wrong
    anchor on one side (module comment above `_OPPOSITE`), not a
    position estimate, so it does not need the attribution step below.
    `check` is held out only, never fitted, and never attributed --
    every other click kind is ignored here."""
    cell_list = list(cells)
    all_cells = set(cell_list)
    controls_by_edge: dict[str, list[ChartControl]] = {}
    for c in controls:
        controls_by_edge.setdefault(c.group, []).append(c)
    secondary_by_edge: dict[str, list[ChartControl]] = {}
    for c in secondary_controls:
        secondary_by_edge.setdefault(c.group, []).append(c)
    crossing_clicks_list = list(crossing_clicks)

    anchor_by_cell_unattributed: dict[Cell, list[ChartControl]] = {
        c: [] for c in cell_list
    }
    check_by_cell: dict[Cell, list[ChartControl]] = {c: [] for c in cell_list}
    for click in crossing_clicks_list:
        kind = click.get("kind")
        if kind not in ("anchor", "check"):
            continue
        ctrl = _anchor_control(click)
        if ctrl is None:
            continue
        lat, lon = int(ctrl.value), int(ctrl.value2)
        target = anchor_by_cell_unattributed if kind == "anchor" else check_by_cell
        for cell in cell_list:
            if cell[0] <= lat <= cell[0] + 1 and cell[1] <= lon <= cell[1] + 1:
                target[cell].append(ctrl)

    owner = resolve_cell_seam_ownership(
        all_cells,
        states,
        controls_by_edge,
        anchor_by_cell_unattributed,
        base_model,
        metres_per_px,
    )

    # The survey-wide "neighbours" bow prior (`_predict_side`), from
    # every edge's own *primary* samples -- computed once here, not per
    # cell, since a global median is the fallback's whole point. Also
    # `_anchor_fits_cell`'s own bootstrap (rough `t` for ordering a
    # sample along its edge), so it is computed before attribution.
    rough_by_key = {
        edge.key: _rough_chord(edge, base_model)
        for cell in cell_list
        for edge in cell_edges(cell)
    }
    anchor_by_cell = _attribute_anchor_clicks(
        cell_list,
        crossing_clicks_list,
        states,
        controls_by_edge,
        secondary_by_edge,
        owner,
        rough_by_key,
    )
    curve_by_key = {
        key: fit_edge_curve_px(*rough_by_key[key], [c.px for c in samples])
        for key, samples in controls_by_edge.items()
        if key in rough_by_key
    }
    fallback_bow_by_kind = _fallback_bow_by_kind(cell_list, curve_by_key)
    corner_overrides = given_corners or {}

    results: dict[Cell, CellFitResult] = {}
    for cell in cell_list:
        samples = _cell_samples(
            cell,
            states,
            controls_by_edge,
            secondary_by_edge,
            anchor_by_cell.get(cell, []),
            owner,
        )
        cell_edge_list = cell_edges(cell)
        curves: dict[Side, EdgeCurve] = {
            side: fit_edge_curve_px(*_rough_chord(edge, base_model), samples[side])
            for side, edge in zip(SIDES, cell_edge_list, strict=True)
        }
        # Each side's own chord is pinned to the cell's own 4 corner
        # positions -- `_cell_corners`'s own chord-intersection
        # ("U20 correction 2"), or, wherever one was given directly
        # (U20 correction 4: `given_corners`, read from the chart next
        # to that corner, along this cell's own two sides,
        # `chartlines.read_corners`/`resolve_corners`), that reading
        # outright -- rather than left as its own independently-
        # extrapolated endpoint; `bow` is then refit against that
        # pinned chord (`_fit_bow`). `n_samples` is carried over
        # unchanged -- pinning only moves a_px/b_px, never changes how
        # much real data a side has.
        corners = _cell_corners(cell, curves)
        corner_sources: dict[Corner, CornerSource | None] = dict.fromkeys(corners)
        for rel in corners:
            entry = corner_overrides.get((cell, rel))
            if entry is not None:
                corners[rel], corner_sources[rel] = entry
        curves = {
            side: EdgeCurve(
                corners[_SIDE_ENDS[side][0]],
                corners[_SIDE_ENDS[side][1]],
                _fit_bow(
                    corners[_SIDE_ENDS[side][0]],
                    corners[_SIDE_ENDS[side][1]],
                    samples[side],
                ),
                curves[side].n_samples,
            )
            for side in SIDES
        }
        n_sides = sum(1 for c in curves.values() if c.n_samples > 0)
        empty = ResidualStats.from_values([])
        if n_sides == 0:
            results[cell] = CellFitResult(
                cell,
                None,
                0,
                empty,
                (),
                "no_data",
                "no graticule samples or anchor clicks on this cell",
                None,
            )
            continue
        if n_sides < MIN_USABLE_SIDES:
            missing = [s for s in SIDES if curves[s].n_samples == 0]
            results[cell] = CellFitResult(
                cell,
                None,
                n_sides,
                empty,
                (),
                "needs_click",
                f"only {n_sides} usable side(s) of 4, need at least {MIN_USABLE_SIDES}",
                _requested_click_for_cell(cell, missing, states),
            )
            continue
        held_errors_px: list[float] = []
        for side in SIDES:
            if curves[side].n_samples == 0:
                continue
            predicted = _predict_side(side, curves, fallback_bow_by_kind)
            for p in samples[side]:
                t, _ = _chord_param(curves[side].a_px, curves[side].b_px, p)
                pred_px = predicted.px_at(t)
                held_errors_px.append(math.hypot(pred_px[0] - p[0], pred_px[1] - p[1]))
        held_out = ResidualStats.from_values(
            [e * metres_per_px for e in held_errors_px]
        )
        full_curves = {
            side: curves[side]
            if curves[side].n_samples > 0
            else _predict_side(side, curves, fallback_bow_by_kind)
            for side in SIDES
        }
        model = CellModel(
            cell,
            full_curves["south"],
            full_curves["east"],
            full_curves["north"],
            full_curves["west"],
        )
        check_errors = tuple(
            _control_error_px(model, c) * metres_per_px
            for c in check_by_cell.get(cell, [])
        )
        verdict, reason = _verdict_for_cell(held_out, check_errors)
        # U20 correction 4: "good" also needs every one of this cell's
        # 4 corners measured or clicked, never just inferred from this
        # cell's own chord intersection -- gated on `given_corners is
        # not None` (not merely non-empty) so a caller that has not
        # engaged with corner reading at all (every pre-correction-4
        # test in this module, and any future test narrowly targeting
        # something else) keeps exactly the old behaviour; a real
        # caller (`chartlines.build_results`) always passes a dict,
        # even an empty one when nothing read at all, so this applies
        # to it unconditionally.
        if (
            verdict == "good"
            and given_corners is not None
            and any(src is None for src in corner_sources.values())
        ):
            verdict = "needs_click"
            reason = (
                f"{reason}, but a corner is still inferred, not measured "
                "or clicked (U20 correction 4)"
            )
        requested = None
        if verdict != "good":
            missing = [s for s in SIDES if curves[s].n_samples == 0]
            requested = _requested_click_for_cell(cell, missing, states)
        results[cell] = CellFitResult(
            cell, model, n_sides, held_out, check_errors, verdict, reason, requested
        )
    return results


# --------------------------------------------------------------------------
# Runtime fit (Stage 2.5, U20): one `chartfit.PolyPiece` per 1x1 cell, built
# from `fit_cells`'s own per-cell `CellModel` (plan, "Runtime fit format",
# adapted from a per-sheet `AffinePiece` to a per-cell piece the same way
# Stage 2.4b adapted the fit itself -- see this section's own module
# comment above). A plain affine cannot approximate a Coons patch's own
# bow term to the plan's 5 m bar (the bow is tens of px, `EdgeCurve`'s own
# docstring), so `build_runtime_pieces` instead densely samples each
# cell's `CellModel.predict_px` (exact, by construction -- it is the
# already-fit correction field, not a further approximation) against the
# DCS x/z the injected `latlon_to_xz` callback gives each sample's own
# lat/lon, and fits a pair of independently-fit bivariate polynomials
# (`chartfit.poly_piece_basis`), escalating degree only until the
# measured max error (over the *same* dense, deterministic samples --
# there is no noise to overfit, so this is a direct measurement of the
# approximation, not a held-out estimate) clears the bar.
# --------------------------------------------------------------------------

#: `build_runtime_pieces`'s own dense sample grid, per cell axis
#: (`samples_per_axis**2` points per cell). 7 gives 49 points, at least
#: 4x `poly_piece_basis`'s own term count at the highest degree tried
#: (10, at degree 3) -- a cell's own fit is never underdetermined even
#: at the richest basis this reaches for.
RUNTIME_PIECE_SAMPLES_PER_AXIS = 7
#: Stage 2.5's own bar (plan, "Runtime fit format"): "refuses to write a
#: piece whose error is above 5 m" -- generalised from a whole sheet to
#: one cell, since a cell is now the fitted unit (module comment above).
RUNTIME_PIECE_MAX_ERROR_M = 5.0
#: Degrees tried, lowest first -- plan: "A quadratic piece is added only
#: if a measured piece exceeds 5 m," extended one step further than the
#: plan's own per-sheet design anticipated, since a Coons patch's bow
#: term is not representable by a plain quadratic either in general
#: (`chartfit.PolyPiece`'s own docstring has the reasoning).
RUNTIME_PIECE_DEGREES: tuple[int, ...] = (1, 2, 3)


@dataclass(frozen=True, slots=True)
class SkippedCell:
    """One cell `build_runtime_pieces` could not write a piece for, and
    why -- either no model anywhere nearby to borrow (`reason` says
    `"no_model"`), or every degree tried still exceeded
    `RUNTIME_PIECE_MAX_ERROR_M` (`reason` names the final error): the
    plan's own "refuses to write a piece whose error is above 5 m,"
    reported rather than silently dropped, so `fit_chart.py`'s own
    `build-fit` command can tell the operator which cells are missing
    from the runtime fit and why."""

    cell: Cell
    reason: str


#: `(d_lat, d_lon)` of a cell's own 4 immediate neighbours, in the fixed
#: order `build_runtime_pieces` tries them when its own cell has no
#: model to build a piece from -- deterministic, so a re-run without any
#: new clicks always borrows the same neighbour.
_NEIGHBOUR_OFFSETS: tuple[Corner, ...] = ((1, 0), (-1, 0), (0, 1), (0, -1))


def _dense_cell_samples(
    cell: Cell,
    model: CellModel,
    latlon_to_xz: Callable[[float, float], tuple[float, float]],
    samples_per_axis: int,
) -> list[tuple[float, float, float, float]]:
    """A `samples_per_axis x samples_per_axis` grid of `(x, z, px, py)`
    across `cell`'s own 1x1 degree lat/lon box, inclusive of every
    corner. `px`/`py` is `model.predict_px` at that exact lat/lon --
    when `model` is a *borrowed* neighbour's (`build_runtime_pieces`),
    this evaluates that neighbour's own Coons patch extrapolated past
    its own cell, which is the documented, flagged approximation this
    makes, not a bug. `x`/`z` is the injected `latlon_to_xz` -- the one
    place this otherwise-pure function reaches outside itself, same
    pattern as `base_model` elsewhere in this module."""
    lat0, lon0 = cell
    out: list[tuple[float, float, float, float]] = []
    for i in range(samples_per_axis):
        v = i / (samples_per_axis - 1)
        for j in range(samples_per_axis):
            u = j / (samples_per_axis - 1)
            lat, lon = lat0 + v, lon0 + u
            x, z = latlon_to_xz(lat, lon)
            px, py = model.predict_px(lat, lon)
            out.append((x, z, px, py))
    return out


def _fit_basis(
    rows: Sequence[Sequence[float]], ys: Sequence[float]
) -> tuple[float, ...]:
    """Ordinary least squares, `y ~ sum(c_k * rows[row][k])`, against an
    arbitrary precomputed basis -- the same Gauss-elimination normal-
    equation solve as `_poly1d_fit` above, generalised to take its rows
    already built (`chartfit.poly_piece_basis`'s own output) rather than
    a plain power series; kept separate from `_poly1d_fit` rather than
    merged into it, so Stage 2.4b's already-tested one-variable solver is
    not touched for an unrelated need. Raises `ValueError` if the normal-
    equation system is singular."""
    n = len(rows[0])
    xtx = [[0.0] * n for _ in range(n)]
    xty = [0.0] * n
    for row, y in zip(rows, ys, strict=True):
        for i in range(n):
            xty[i] += row[i] * y
            for j in range(n):
                xtx[i][j] += row[i] * row[j]
    aug = [xtx[i] + [xty[i]] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-9:
            raise ValueError("singular runtime-piece basis fit")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        factor = aug[col][col]
        aug[col] = [v / factor for v in aug[col]]
        for r in range(n):
            if r == col:
                continue
            f = aug[r][col]
            if f != 0.0:
                aug[r] = [v - f * aug[col][i] for i, v in enumerate(aug[r])]
    return tuple(aug[r][n] for r in range(n))


def _fit_poly_with_escalation(
    inputs: Sequence[tuple[float, float]],
    outputs: Sequence[tuple[float, float]],
    degrees: Sequence[int],
    max_error: float,
) -> tuple[int, tuple[float, ...], tuple[float, ...], float]:
    """Fits `inputs -> outputs[*][0]` and `inputs -> outputs[*][1]`
    independently (two separate OLS solves -- never one inverted) at
    the lowest `degrees` entry whose max residual, measured directly
    against `outputs` (a deterministic function densely sampled, not
    held-out data -- module comment above), clears `max_error`; the
    last degree tried otherwise,
    so a caller can still see (and reject) a fit that never got there."""
    degree = degrees[-1]
    coeffs_a: tuple[float, ...] = ()
    coeffs_b: tuple[float, ...] = ()
    max_err = math.inf
    for candidate_degree in degrees:
        rows = [poly_piece_basis(u, v, candidate_degree) for u, v in inputs]
        try:
            candidate_a = _fit_basis(rows, [o[0] for o in outputs])
            candidate_b = _fit_basis(rows, [o[1] for o in outputs])
        except ValueError:
            continue
        errors = [
            math.hypot(
                sum(c * t for c, t in zip(candidate_a, row, strict=True)) - out[0],
                sum(c * t for c, t in zip(candidate_b, row, strict=True)) - out[1],
            )
            for row, out in zip(rows, outputs, strict=True)
        ]
        degree, coeffs_a, coeffs_b, max_err = (
            candidate_degree,
            candidate_a,
            candidate_b,
            max(errors),
        )
        if max_err <= max_error:
            break
    return degree, coeffs_a, coeffs_b, max_err


def build_runtime_pieces(
    cell_results: Mapping[Cell, CellFitResult],
    latlon_to_xz: Callable[[float, float], tuple[float, float]],
    metres_per_px: float,
    samples_per_axis: int = RUNTIME_PIECE_SAMPLES_PER_AXIS,
) -> tuple[tuple[dict[str, Any], ...], tuple[SkippedCell, ...]]:
    """The runtime fit `chartfit.py` consumes, built from Stage 2.4b's
    per-cell results: one JSON-ready `chartfit.PolyPiece` document (plain
    dicts, never a `chartfit` dataclass -- this module stays decoupled
    from the runtime store, same reasoning as `overrides_from_clicks`'s
    own docstring) per cell that has a model to build one from, plus the
    cells that could not get one and why (`SkippedCell`).

    A cell with its own model (`CellFitResult.model is not None`, i.e.
    at least `MIN_USABLE_SIDES`) uses it regardless of `verdict` --
    `good`, `needs_click` *and* `bad` all get a piece, since all three
    have at least 3 measured sides to build a Coons patch from; only a
    verdict other than `good` is noted in the piece's own `"note"` field
    so a consumer can flag it. A cell with no model of its own borrows
    its nearest neighbour's (`_NEIGHBOUR_OFFSETS`' fixed order), flagged
    the same way with `"borrowed from cell ..."`; a cell with neither is
    `SkippedCell("no_model")` -- left out of the runtime fit entirely,
    same as the plan's own "a sheet with no data is left out of the fit,
    so an HQ mark there is refused as off-chart, never guessed," applied
    per cell.

    `latlon_to_xz` is the one place this otherwise pyproj-free module
    reaches outside itself (plan, "Affected Modules": "the projection
    callback injected so the module stays pyproj-free") -- the real
    caller (`fit_chart.py`) passes `dcs_coords.wgs84_to_dcs` bound to the
    terrain; tests pass a synthetic affine/curved stand-in."""
    if metres_per_px <= 0.0:
        raise ValueError(f"metres_per_px must be positive, got {metres_per_px!r}")
    pieces: list[dict[str, Any]] = []
    skipped: list[SkippedCell] = []
    for cell in sorted(cell_results):
        result = cell_results[cell]
        model = result.model
        borrowed_from: Cell | None = None
        if model is None:
            for d_lat, d_lon in _NEIGHBOUR_OFFSETS:
                neighbour = (cell[0] + d_lat, cell[1] + d_lon)
                neighbour_result = cell_results.get(neighbour)
                if neighbour_result is not None and neighbour_result.model is not None:
                    model = neighbour_result.model
                    borrowed_from = neighbour
                    break
        if model is None:
            skipped.append(SkippedCell(cell, "no_model"))
            continue

        samples = _dense_cell_samples(cell, model, latlon_to_xz, samples_per_axis)
        xz_inputs = [(s[0], s[1]) for s in samples]
        px_outputs = [(s[2], s[3]) for s in samples]

        fwd_cx = statistics.fmean(p[0] for p in xz_inputs)
        fwd_cz = statistics.fmean(p[1] for p in xz_inputs)
        fwd_scale = max(
            max(abs(p[0] - fwd_cx) for p in xz_inputs),
            max(abs(p[1] - fwd_cz) for p in xz_inputs),
            1.0,
        )
        norm_xz = [
            ((x - fwd_cx) / fwd_scale, (z - fwd_cz) / fwd_scale) for x, z in xz_inputs
        ]
        degree, coeffs_px, coeffs_py, max_err_px = _fit_poly_with_escalation(
            norm_xz,
            px_outputs,
            RUNTIME_PIECE_DEGREES,
            RUNTIME_PIECE_MAX_ERROR_M / metres_per_px,
        )
        approx_error_m = max_err_px * metres_per_px
        if approx_error_m > RUNTIME_PIECE_MAX_ERROR_M:
            skipped.append(
                SkippedCell(cell, f"forward approximation error {approx_error_m:.1f} m")
            )
            continue

        inv_cx = statistics.fmean(p[0] for p in px_outputs)
        inv_cz = statistics.fmean(p[1] for p in px_outputs)
        inv_scale = max(
            max(abs(p[0] - inv_cx) for p in px_outputs),
            max(abs(p[1] - inv_cz) for p in px_outputs),
            1.0,
        )
        norm_px = [
            ((px - inv_cx) / inv_scale, (py - inv_cz) / inv_scale)
            for px, py in px_outputs
        ]
        inv_degree, coeffs_x, coeffs_z, max_err_inv_m = _fit_poly_with_escalation(
            norm_px, xz_inputs, RUNTIME_PIECE_DEGREES, RUNTIME_PIECE_MAX_ERROR_M
        )
        if max_err_inv_m > RUNTIME_PIECE_MAX_ERROR_M:
            skipped.append(
                SkippedCell(cell, f"inverse approximation error {max_err_inv_m:.1f} m")
            )
            continue

        lat0, lon0 = cell
        region = [
            latlon_to_xz(lat0, lon0),
            latlon_to_xz(lat0, lon0 + 1),
            latlon_to_xz(lat0 + 1, lon0 + 1),
            latlon_to_xz(lat0 + 1, lon0),
        ]
        xs = [p[0] for p in region]
        zs = [p[1] for p in region]
        flagged = borrowed_from is not None or result.verdict != "good"
        note = f"verdict {result.verdict}"
        if borrowed_from is not None:
            note = f"borrowed from cell {borrowed_from}, {note}"
        pieces.append(
            {
                "kind": "poly",
                "x_min": min(xs),
                "x_max": max(xs),
                "z_min": min(zs),
                "z_max": max(zs),
                "region": [list(p) for p in region],
                "fwd_cx": fwd_cx,
                "fwd_cz": fwd_cz,
                "fwd_scale": fwd_scale,
                "degree": degree,
                "coeffs_px": list(coeffs_px),
                "coeffs_py": list(coeffs_py),
                "inv_cx": inv_cx,
                "inv_cz": inv_cz,
                "inv_scale": inv_scale,
                "inv_degree": inv_degree,
                "coeffs_x": list(coeffs_x),
                "coeffs_z": list(coeffs_z),
                "approx_error_m": approx_error_m,
                "cell": list(cell),
                "flagged": flagged,
                "note": note,
            }
        )
    return tuple(pieces), tuple(skipped)
