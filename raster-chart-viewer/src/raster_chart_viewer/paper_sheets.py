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
from typing import Any, Literal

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
