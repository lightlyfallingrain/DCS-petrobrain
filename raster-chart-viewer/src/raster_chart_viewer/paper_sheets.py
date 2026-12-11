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
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, cast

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
# affine with a per-cell correction field (a Coons/transfinite patch of
# `measured_px - base_projection_px`, built from the cell's own four
# bounding lines) and keeps paper sheets as seam bookkeeping only: they
# say which side of a jogged line a cell uses (`resolve_cell_seam_ownership`
# below works directly on cells, not sheets, which is also why Stage
# 2.4's per-sheet ownership comparison -- too coarse on an 8 deg x 7 deg
# merged sheet to discriminate at all, the real-run finding above --
# does not recur here: the comparison unit is now a single 1x1 cell).
# --------------------------------------------------------------------------

Verdict = Literal["good", "needs_click", "bad", "no_data"]
Side = Literal["south", "east", "north", "west"]
SIDES: tuple[Side, ...] = ("south", "east", "north", "west")
#: Each side's own two *perpendicular* sides (never the opposite one) --
#: the pair a Coons patch's ruled-surface estimate of that side is built
#: from (plan, "Check": "predict each side from the other three ... by a
#: ruled surface between the opposite sides").
_PERPENDICULAR: dict[Side, tuple[Side, Side]] = {
    "south": ("west", "east"),
    "north": ("west", "east"),
    "west": ("south", "north"),
    "east": ("south", "north"),
}
#: Which of a cell's two grid corners (as `(d_lat, d_lon)` offsets from
#: its own south-west corner) each side's two ends are.
_CORNERS_FOR_SIDE: dict[Side, tuple[Corner, Corner]] = {
    "south": ((0, 0), (0, 1)),
    "north": ((1, 0), (1, 1)),
    "west": ((0, 0), (1, 0)),
    "east": ((0, 1), (1, 1)),
}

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

#: An edge's own offset-curve fit is linear once it has at least this
#: many samples (plan, "a low-order polynomial per edge"); fewer than
#: this and the curve is a flat constant (one sample).
EDGE_CURVE_LINEAR_MIN_SAMPLES = 2
#: ... and promoted to quadratic once it has at least this many, so a
#: short or sparse edge is never over-fit to its own noise.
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


def _requested_click_for_cell(cell: Cell, missing: Sequence[Side]) -> RequestedClick:
    """A corner of `cell` worth clicking: next to its first missing
    side, or the cell's own south-west corner when nothing is missing
    (plan, "Missing sides": "uses an anchor click on its corners")."""
    lat0, lon0 = cell
    d_lat, d_lon = _CORNERS_FOR_SIDE[missing[0]][0] if missing else (0, 0)
    lat, lon = lat0 + d_lat, lon0 + d_lon
    return RequestedClick("anchor", lat, lon, _format_click_label(lat, lon))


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
    compared directly in the offset field -- `EdgeCurve`'s own domain,
    not a refit projection model. A refit was tried first and rejected:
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
    """A low-order polynomial fit of the offset field `measured_px -
    base_projection_px` along one `GridEdge`, in the edge's own
    parameter `t` (`0` at `GridEdge.ends()`'s first end). A Coons patch
    built from four of these is exact at the cell's boundary (plan,
    "Cell model"). `n_samples` is `0` for a curve synthesised by
    `_predict_side`'s ruled surface rather than fit from real data --
    the distinction a report needs to tell "measured" from "borrowed"."""

    degree: int
    coeffs_dx: tuple[float, ...]
    coeffs_dy: tuple[float, ...]
    n_samples: int

    def offset_at(self, t: float) -> tuple[float, float]:
        basis = [t**k for k in range(self.degree + 1)]
        dx = sum(c * b for c, b in zip(self.coeffs_dx, basis, strict=True))
        dy = sum(c * b for c, b in zip(self.coeffs_dy, basis, strict=True))
        return dx, dy


def _poly1d_fit(
    ts: Sequence[float], ys: Sequence[float], degree: int
) -> tuple[float, ...]:
    """Ordinary least squares, `y ~ sum(c_k * t**k)`: small and
    self-contained (at most 3 unknowns, `EDGE_CURVE_QUADRATIC_MIN_SAMPLES`'s
    own degree 2) -- this is the offset field's own curve-smoothing
    concern, not the projection maths `chartfit_solve.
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


def fit_edge_curve(samples: Sequence[tuple[float, float, float]]) -> EdgeCurve | None:
    """`samples`: `(t, dx, dy)` triples (`_edge_sample`). `None` with
    none at all -- a genuinely missing side. Degree 0 (constant) with
    exactly one sample; degree 1 from `EDGE_CURVE_LINEAR_MIN_SAMPLES`;
    degree 2 from `EDGE_CURVE_QUADRATIC_MIN_SAMPLES`."""
    if not samples:
        return None
    ts = [s[0] for s in samples]
    dxs = [s[1] for s in samples]
    dys = [s[2] for s in samples]
    if len(samples) >= EDGE_CURVE_QUADRATIC_MIN_SAMPLES:
        degree = 2
    elif len(samples) >= EDGE_CURVE_LINEAR_MIN_SAMPLES:
        degree = 1
    else:
        degree = 0
    try:
        coeffs_dx = _poly1d_fit(ts, dxs, degree)
        coeffs_dy = _poly1d_fit(ts, dys, degree)
    except ValueError:
        # Collinear/duplicate `t`s at the attempted degree (e.g. every
        # sample fell at the same crossing) -- the mean offset is
        # always solvable with >= 1 sample.
        coeffs_dx = (statistics.mean(dxs),)
        coeffs_dy = (statistics.mean(dys),)
        degree = 0
    return EdgeCurve(degree, coeffs_dx, coeffs_dy, len(samples))


def _ruled_surface_curve(
    at_u0: tuple[float, float], at_u1: tuple[float, float]
) -> EdgeCurve:
    """A degree-1 stand-in curve, `(1-t)*at_u0 + t*at_u1` (plan,
    "Check": "a ruled surface between the opposite sides") -- used both
    to synthesise a genuinely missing side so the Coons patch still has
    all four, and, with a held-out side's own corners substituted for
    `at_u0`/`at_u1`, to predict that side for the held-out check."""
    return EdgeCurve(
        1,
        (at_u0[0], at_u1[0] - at_u0[0]),
        (at_u0[1], at_u1[1] - at_u0[1]),
        0,
    )


#: For each side, which two perpendicular sides its ruled-surface
#: estimate comes from -- the first at the predicted side's own `t=0`
#: end, the second at its own `t=1` end -- and at which of *their* own
#: parameters. `south`/`north` (`parallel`, `t` = `u`, west to east)
#: read west/east the same way round; `west`/`east` (`meridian`, `t` =
#: `1 - v`, since `GridEdge.ends()` runs north -> south) must read
#: `north` first and `south` second, the opposite order, or the
#: predicted curve's own `t=0`/`t=1` land on the wrong corner -- a
#: shared formula/order for all four sides got this wrong twice
#: (silently -- no type error or crash): once in the `t` values
#: (caught by manual re-derivation before any test ran), and once more
#: in this argument order, caught only by
#: `test_predict_side_reads_each_perpendiculars_own_t_correctly`
#: actually failing after the first fix.
_RULED_SURFACE_PARAMS: dict[Side, tuple[Side, float, Side, float]] = {
    "south": ("west", 1.0, "east", 1.0),
    "north": ("west", 0.0, "east", 0.0),
    "west": ("north", 0.0, "south", 0.0),
    "east": ("north", 1.0, "south", 1.0),
}


def _predict_side(side: Side, curves: Mapping[Side, EdgeCurve]) -> EdgeCurve:
    """`side`'s ruled-surface estimate from its own two *perpendicular*
    sides in `curves` (both must be present -- the caller checks)."""
    perp_a, t_a, perp_b, t_b = _RULED_SURFACE_PARAMS[side]
    return _ruled_surface_curve(
        curves[perp_a].offset_at(t_a), curves[perp_b].offset_at(t_b)
    )


@dataclass(frozen=True, slots=True)
class CellModel:
    """The per-cell correction field: `measured_px(lat, lon) =
    base_model.latlon_to_px(lat, lon) + offset_at(u, v)`, `u`/`v` the
    cell-local fraction in `[0, 1]` (`u` = longitude fraction, `v` =
    latitude fraction, `(0, 0)` at the cell's own south-west corner).
    `offset_at` is the Coons/transfinite patch of the four boundary
    curves (plan, "Cell model")."""

    cell: Cell
    south: EdgeCurve
    east: EdgeCurve
    north: EdgeCurve
    west: EdgeCurve

    def offset_at(self, u: float, v: float) -> tuple[float, float]:
        c0x, c0y = self.south.offset_at(u)
        c1x, c1y = self.north.offset_at(u)
        d0x, d0y = self.west.offset_at(1.0 - v)
        d1x, d1y = self.east.offset_at(1.0 - v)
        c00x, c00y = self.south.offset_at(0.0)
        c10x, c10y = self.south.offset_at(1.0)
        c01x, c01y = self.north.offset_at(0.0)
        c11x, c11y = self.north.offset_at(1.0)
        bx = (1 - u) * (1 - v) * c00x + u * (1 - v) * c10x
        bx += (1 - u) * v * c01x + u * v * c11x
        by = (1 - u) * (1 - v) * c00y + u * (1 - v) * c10y
        by += (1 - u) * v * c01y + u * v * c11y
        return (
            (1 - v) * c0x + v * c1x + (1 - u) * d0x + u * d1x - bx,
            (1 - v) * c0y + v * c1y + (1 - u) * d0y + u * d1y - by,
        )

    def predict_px(
        self, base_model: ProjectionModel, lat: float, lon: float
    ) -> tuple[float, float]:
        lat0, lon0 = self.cell
        u, v = lon - lon0, lat - lat0
        base_px = base_model.latlon_to_px(lat, lon)
        dx, dy = self.offset_at(u, v)
        return base_px[0] + dx, base_px[1] + dy


def _control_error_px(
    model: CellModel, base_model: ProjectionModel, ctrl: ChartControl
) -> float:
    predicted = model.predict_px(base_model, ctrl.value, ctrl.value2)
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
    base_model: ProjectionModel,
) -> dict[Side, list[tuple[float, float, float]]]:
    """`cell`'s own `(t, dx, dy)` samples for each of its four sides
    (plan, "Seams": "each cell uses its own sheet's side of the line").
    A non-seam edge (`FIT_EXEMPT_SEAM_EDGES` included) is shared data --
    both neighbour cells read the identical measured samples, so they
    agree there automatically. On a seam edge, the owning cell (per
    `resolve_cell_seam_ownership`) uses the measured ("primary") samples
    as normal; the other cell, and either cell when ownership did not
    resolve, uses "the measured jog" -- the doubled line's own measured
    samples (`secondary_by_edge`, wherever a segment showed one) --
    falling through to a genuinely missing side if there is none."""
    south, east, north, west = cell_edges(cell)
    edges: dict[Side, GridEdge] = {
        "south": south,
        "east": east,
        "north": north,
        "west": west,
    }
    out: dict[Side, list[tuple[float, float, float]]] = {}
    for side, edge in edges.items():
        is_seam = edge.key not in FIT_EXEMPT_SEAM_EDGES and states.get(
            edge.key, "no_data"
        ) in ("seam", "unsure")
        use_secondary = is_seam and owner.get(edge.key) != cell
        source = secondary_by_edge if use_secondary else controls_by_edge
        samples = [
            s
            for c in (*source.get(edge.key, ()), *anchor_controls)
            if (s := _edge_sample(edge, c, base_model)) is not None
        ]
        out[side] = samples
    return out


def fit_cells(
    cells: Iterable[Cell],
    states: Mapping[str, EdgeState],
    controls: Sequence[ChartControl],
    secondary_controls: Sequence[ChartControl],
    crossing_clicks: Iterable[Mapping[str, Any]],
    base_model: ProjectionModel,
    metres_per_px: float,
) -> dict[Cell, CellFitResult]:
    """Stage 2.4b / U20: the per-cell Coons-patch correction field, seam
    ownership, held-out checks and the verdict, for every cell in
    `cells` (plan, "Cell model" / "Seams" / "Missing sides" / "Check").

    `controls` is every accepted graticule sample
    (`chartlines._controls`'s shape: `.group` is the `GridEdge` key it
    was measured on); `secondary_controls` is the hidden neighbour's own
    doubled-line samples (`chartlines._secondary_controls`), same
    shape. An `anchor` click contributes to every cell whose bounds
    contain its lat/lon (on a shared corner, that is up to four
    neighbours); `check` is held out only, never fitted; every other
    click kind is ignored here."""
    cell_list = list(cells)
    all_cells = set(cell_list)
    controls_by_edge: dict[str, list[ChartControl]] = {}
    for c in controls:
        controls_by_edge.setdefault(c.group, []).append(c)
    secondary_by_edge: dict[str, list[ChartControl]] = {}
    for c in secondary_controls:
        secondary_by_edge.setdefault(c.group, []).append(c)

    anchor_by_cell: dict[Cell, list[ChartControl]] = {c: [] for c in cell_list}
    check_by_cell: dict[Cell, list[ChartControl]] = {c: [] for c in cell_list}
    for click in crossing_clicks:
        kind = click.get("kind")
        if kind not in ("anchor", "check"):
            continue
        ctrl = _anchor_control(click)
        if ctrl is None:
            continue
        lat, lon = int(ctrl.value), int(ctrl.value2)
        target = anchor_by_cell if kind == "anchor" else check_by_cell
        for cell in cell_list:
            if cell[0] <= lat <= cell[0] + 1 and cell[1] <= lon <= cell[1] + 1:
                target[cell].append(ctrl)

    owner = resolve_cell_seam_ownership(
        all_cells, states, controls_by_edge, anchor_by_cell, base_model, metres_per_px
    )

    results: dict[Cell, CellFitResult] = {}
    for cell in cell_list:
        samples = _cell_samples(
            cell,
            states,
            controls_by_edge,
            secondary_by_edge,
            anchor_by_cell.get(cell, []),
            owner,
            base_model,
        )
        curves: dict[Side, EdgeCurve | None] = {
            side: fit_edge_curve(samples[side]) for side in SIDES
        }
        n_sides = sum(1 for c in curves.values() if c is not None)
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
            missing = [s for s in SIDES if curves[s] is None]
            results[cell] = CellFitResult(
                cell,
                None,
                n_sides,
                empty,
                (),
                "needs_click",
                f"only {n_sides} usable side(s) of 4, need at least {MIN_USABLE_SIDES}",
                _requested_click_for_cell(cell, missing),
            )
            continue
        held_errors_px: list[float] = []
        for side in SIDES:
            perp = _PERPENDICULAR[side]
            if curves[side] is None or any(curves[p] is None for p in perp):
                continue
            predicted = _predict_side(side, cast("dict[Side, EdgeCurve]", curves))
            for t, dx, dy in samples[side]:
                pdx, pdy = predicted.offset_at(t)
                held_errors_px.append(math.hypot(dx - pdx, dy - pdy))
        held_out = ResidualStats.from_values(
            [e * metres_per_px for e in held_errors_px]
        )
        full_curves = dict(curves)
        for side in SIDES:
            if full_curves[side] is None:
                full_curves[side] = _predict_side(
                    side, cast("dict[Side, EdgeCurve]", curves)
                )
        model = CellModel(
            cell,
            cast("EdgeCurve", full_curves["south"]),
            cast("EdgeCurve", full_curves["east"]),
            cast("EdgeCurve", full_curves["north"]),
            cast("EdgeCurve", full_curves["west"]),
        )
        check_errors = tuple(
            _control_error_px(model, base_model, c) * metres_per_px
            for c in check_by_cell.get(cell, [])
        )
        verdict, reason = _verdict_for_cell(held_out, check_errors)
        requested = None
        if verdict != "good":
            missing = [s for s in SIDES if curves[s] is None]
            requested = _requested_click_for_cell(cell, missing)
        results[cell] = CellFitResult(
            cell, model, n_sides, held_out, check_errors, verdict, reason, requested
        )
    return results
