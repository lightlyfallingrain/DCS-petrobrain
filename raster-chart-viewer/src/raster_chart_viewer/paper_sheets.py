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

from raster_chart_viewer.chartfit_solve import (
    ChartControl,
    ProjectionFit,
    ProjectionModel,
    ResidualStats,
    control_error_m,
    fit_projection_model,
    holdout_by_group,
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
# Per-sheet fit, ownership, held-out checks and verdicts (Stage 2.4).
# --------------------------------------------------------------------------

Verdict = Literal["good", "needs_click", "bad", "no_data"]

#: 1-D scan range/step for the shared TM shape (plan, "The model": "found
#: by a 1-D scan over the shape ... every sheet's affine is fitted
#: independently ... and the robust total residual is summed"). Centred
#: on whatever shape the caller's seed model already carries (the
#: survey's own globally-refit predictor), so this module names no
#: chart-specific meridian itself.
SHAPE_SCAN_RANGE_DEG = 1.0
SHAPE_SCAN_STEP_DEG = 0.1

#: A seam's samples go to whichever neighbour sheet explains them within
#: this many robust sigmas of that sheet's own fit (plan, "Seam
#: ownership, automated first": "within 2 robust sigmas").
OWNERSHIP_SIGMA_K = 2.0
#: Floor under a sheet's own robust sigma for that check, so a sheet
#: whose own fit is already near-perfect (sigma near zero) does not fail
#: every seam sample on a technicality.
OWNERSHIP_SIGMA_FLOOR_M = 10.0

#: A sheet needs at least this many scalar residuals before a 6-parameter
#: affine (shape fixed) is even attempted -- `_weighted_least_squares`'s
#: own floor, restated here since `fit_projection_model` counts controls,
#: not residuals, and a `point` control (an anchor click) contributes
#: two residuals where a `meridian`/`parallel` sample contributes one.
MIN_CONTROLS_FOR_SHEET_FIT = 6

#: U14, first cut (plan, "The model"): leave-one-line-out median/max for
#: a "good" verdict, and the largest tolerated rejected fraction.
GOOD_HOLDOUT_MEDIAN_M = 40.0
GOOD_HOLDOUT_MAX_M = 100.0
GOOD_MAX_REJECTED_FRACTION = 0.2


def group_key(ctrl: ChartControl) -> str:
    """Which printed line, or clicked crossing, `ctrl` belongs to, for
    leave-one-line-out (plan, Stage 2.4 checks: "a neatline counts as a
    line"). Every sample on the same whole-degree meridian or parallel
    is the same line regardless of which 1-degree `GridEdge` segment
    (`lo`) it was measured on -- unlike `ctrl.group`, which is the edge
    key and so would split one printed line into several groups inside
    a sheet taller or wider than one degree. A crossing click's own
    `.group` (`"click:<id>"`, `_anchor_control`) is left as its own
    singleton group: with `holdout_by_group`'s `min_group_size=2` that
    means a click is never the one thing held out, matching the plan's
    "lines", never clicks."""
    if ctrl.kind in ("meridian", "parallel"):
        return f"{ctrl.kind}:{ctrl.value:g}"
    return ctrl.group or f"{ctrl.kind}:{ctrl.value:g}:{ctrl.value2:g}"


def _sheet_edges(sheet: PaperSheet, all_cells: set[Cell]) -> tuple[set[str], set[str]]:
    """`sheet`'s own edges, split into `owned` (the far cell is this
    sheet's own, or has no data anywhere -- the mosaic's own edge, or an
    interior line -- never an ownership question) and `contested` (the
    far cell belongs to a *different* sheet in `all_cells`). Only a
    `contested` edge can be `seam`/`unsure`: `assemble_sheets` already
    joined every `not_seam`/`no_data` edge between two different cells
    into one sheet, so an edge surviving as a boundary between two
    *different* sheets is a real seam question -- the rare case of a
    `seam`/`unsure` edge whose both cells end up in the *same* sheet by
    another path (`PaperSheet.unsure`'s own case) counts as `owned`
    here: there is no other sheet to give it to either way."""
    members = set(sheet.cells)
    owned: set[str] = set()
    contested: set[str] = set()
    for c in sheet.cells:
        for e in cell_edges(c):
            a, b = e.cells()
            other = b if a == c else a
            if other in members or other not in all_cells:
                owned.add(e.key)
            else:
                contested.add(e.key)
    return owned, contested


def _seed_from(base_model: ProjectionModel, shape: float) -> ProjectionModel:
    return ProjectionModel(
        base_model.kind,
        shape,
        base_model.m11,
        base_model.m12,
        base_model.m21,
        base_model.m22,
        base_model.tx,
        base_model.ty,
    )


def _fit_with_extra(
    base: Sequence[ChartControl],
    extra: Sequence[ChartControl],
    seed: ProjectionModel,
) -> ProjectionFit | None:
    combined = [*base, *extra]
    if len(combined) < MIN_CONTROLS_FOR_SHEET_FIT:
        return None
    try:
        return fit_projection_model(combined, seed, fit_shape=False, iterations=20)
    except ValueError:
        return None


def _resolve_one_seam(
    samples: Sequence[ChartControl],
    base_by_sheet: Mapping[str, Sequence[ChartControl]],
    seed: ProjectionModel,
) -> str | None:
    """`samples` (one seam edge's accepted line samples) go to whichever
    sheet's own fit -- its interior controls plus `samples` -- explains
    them within `OWNERSHIP_SIGMA_K` robust sigmas of that fit's own
    scale (floored at `OWNERSHIP_SIGMA_FLOOR_M`). A tie (both sheets
    explain them, or neither does) is left unresolved: the plan's
    "needs a click"."""
    ok: list[str] = []
    for sheet_id, base in base_by_sheet.items():
        fit = _fit_with_extra(base, samples, seed)
        if fit is None:
            continue
        errors = [control_error_m(fit.model, c) for c in samples]
        threshold = OWNERSHIP_SIGMA_K * max(fit.robust_sigma_m, OWNERSHIP_SIGMA_FLOOR_M)
        if statistics.median(errors) <= threshold:
            ok.append(sheet_id)
    if len(ok) == 1:
        return ok[0]
    return None


def resolve_ownership(
    sheets: Sequence[PaperSheet],
    states: Mapping[str, EdgeState],
    controls_by_edge: Mapping[str, Sequence[ChartControl]],
    interior_controls: Mapping[str, Sequence[ChartControl]],
    seed: ProjectionModel,
) -> dict[str, str | None]:
    """The owning sheet id for every `seam`/`unsure` edge with at least
    one accepted sample -- or `None` when unresolved. An edge touching
    only one sheet (the mosaic's own outer edge, or both its cells
    already in the same sheet) is never ambiguous and costs no fit."""
    sheet_of_cell: dict[Cell, str] = {c: s.id for s in sheets for c in s.cells}
    owner: dict[str, str | None] = {}
    for key, state in states.items():
        if state not in ("seam", "unsure"):
            continue
        samples = controls_by_edge.get(key, [])
        if not samples:
            continue
        edge = GridEdge.from_key(key)
        a, b = edge.cells()
        sa, sb = sheet_of_cell.get(a), sheet_of_cell.get(b)
        if sa is None or sb is None or sa == sb:
            owner[key] = sa if sa is not None else sb
            continue
        owner[key] = _resolve_one_seam(
            samples,
            {
                sa: interior_controls.get(sa, []),
                sb: interior_controls.get(sb, []),
            },
            seed,
        )
    return owner


def scan_shared_shape(
    sheet_controls: Mapping[str, Sequence[ChartControl]],
    base_model: ProjectionModel,
    *,
    scan_range_deg: float = SHAPE_SCAN_RANGE_DEG,
    scan_step_deg: float = SHAPE_SCAN_STEP_DEG,
) -> float:
    """The shared projection shape: the candidate in
    `base_model.shape +/- scan_range_deg` (step `scan_step_deg`) whose
    independent per-sheet fits have the lowest summed robust sigma
    (`fit_projection_model`'s own Huber scale estimate, one per sheet
    with enough controls to fit at all -- a sheet with too few says
    nothing about the shape either way). Falls back to `base_model.shape`
    unchanged if no candidate fits any sheet."""
    n_steps = max(1, round(scan_range_deg / max(scan_step_deg, 1e-9)))
    candidates = [
        base_model.shape + i * scan_step_deg for i in range(-n_steps, n_steps + 1)
    ]
    best_shape = base_model.shape
    best_total = math.inf
    for shape in candidates:
        seed = _seed_from(base_model, shape)
        total = 0.0
        any_fit = False
        for controls in sheet_controls.values():
            if len(controls) < MIN_CONTROLS_FOR_SHEET_FIT:
                continue
            try:
                fit = fit_projection_model(
                    controls, seed, fit_shape=False, iterations=20
                )
            except ValueError:
                continue
            total += fit.robust_sigma_m
            any_fit = True
        if any_fit and total < best_total:
            best_total = total
            best_shape = shape
    return best_shape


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


def _requested_click_for(
    sheet: PaperSheet, unresolved_edges: Sequence[str]
) -> RequestedClick:
    """ "the interior crossing nearest the sheet centre, otherwise a
    corner on its own side of a seam" (plan, "Held-out validation, per
    sheet"). A sheet at least 2 degrees on each side has a true interior
    crossing at its centre; otherwise the nearest unresolved seam's own
    end-point stands in, and failing that (no seam at all -- just too
    few controls) the sheet's own south-west corner."""
    lat0, lon0, lat1, lon1 = sheet.bounds
    if lat1 - lat0 >= 2 and lon1 - lon0 >= 2:
        lat, lon = (lat0 + lat1) // 2, (lon0 + lon1) // 2
        return RequestedClick("anchor", lat, lon, _format_click_label(lat, lon))
    if unresolved_edges:
        edge = GridEdge.from_key(min(unresolved_edges))
        (lat_a, lon_a), _ = edge.ends()
        lat, lon = round(lat_a), round(lon_a)
        return RequestedClick("anchor", lat, lon, _format_click_label(lat, lon))
    return RequestedClick("anchor", lat0, lon0, _format_click_label(lat0, lon0))


def _verdict_for(
    holdout: ResidualStats, rejected_fraction: float, check_errors: Sequence[float]
) -> tuple[Verdict, str]:
    if holdout.n == 0:
        # No line to spare for leave-one-out (e.g. a sheet owning a
        # single short neatline): judge on the fit's own rejection rate.
        if rejected_fraction > GOOD_MAX_REJECTED_FRACTION:
            return (
                "bad",
                (
                    f"{rejected_fraction:.0%} of controls rejected, "
                    "no held-out line to check"
                ),
            )
        return "good", "fit converged; too few lines to hold one out"
    if (
        holdout.median_m <= GOOD_HOLDOUT_MEDIAN_M
        and holdout.max_m <= GOOD_HOLDOUT_MAX_M
        and rejected_fraction <= GOOD_MAX_REJECTED_FRACTION
        and (not check_errors or max(check_errors) <= GOOD_HOLDOUT_MAX_M)
    ):
        return "good", "held-out median/max and rejection rate within U14's bar"
    return (
        "bad",
        (
            f"held-out median {holdout.median_m:.1f} m / max {holdout.max_m:.1f} m, "
            f"{rejected_fraction:.0%} rejected"
        ),
    )


@dataclass(frozen=True, slots=True)
class SheetFitResult:
    """One sheet's Stage 2.4 outcome. `model` is `None` exactly when
    `verdict` is `no_data` or `needs_click` -- there is nothing to build
    a runtime piece from yet. `holdout` is leave-one-line-out over the
    sheet's own printed lines (`group_key`); `check_errors` are the
    user's optional, never-fitted check clicks under the final fit, in
    ground metres."""

    sheet_id: str
    model: ProjectionModel | None
    n_fit_controls: int
    n_rejected: int
    holdout: ResidualStats
    check_errors: tuple[float, ...]
    verdict: Verdict
    reason: str
    requested_click: RequestedClick | None


def _fit_one_sheet(
    sheet: PaperSheet,
    fit_controls: Sequence[ChartControl],
    check_controls: Sequence[ChartControl],
    unresolved_edges: Sequence[str],
    base_model: ProjectionModel,
    shape: float,
) -> SheetFitResult:
    empty = ResidualStats.from_values([])
    if not fit_controls:
        return SheetFitResult(
            sheet.id,
            None,
            0,
            0,
            empty,
            (),
            "no_data",
            "no graticule samples or anchor clicks on this sheet",
            None,
        )
    if unresolved_edges or len(fit_controls) < MIN_CONTROLS_FOR_SHEET_FIT:
        reason = (
            f"seam ownership unresolved on {len(unresolved_edges)} edge(s)"
            if unresolved_edges
            else (
                f"only {len(fit_controls)} controls, need at least "
                f"{MIN_CONTROLS_FOR_SHEET_FIT}"
            )
        )
        return SheetFitResult(
            sheet.id,
            None,
            len(fit_controls),
            0,
            empty,
            (),
            "needs_click",
            reason,
            _requested_click_for(sheet, unresolved_edges),
        )
    seed = _seed_from(base_model, shape)
    try:
        fit = fit_projection_model(fit_controls, seed, fit_shape=False, iterations=40)
    except ValueError as exc:
        return SheetFitResult(
            sheet.id,
            None,
            len(fit_controls),
            0,
            empty,
            (),
            "needs_click",
            str(exc),
            _requested_click_for(sheet, unresolved_edges),
        )
    rejected_fraction = len(fit.rejected) / len(fit_controls)
    try:
        # Leaving out a whole line can itself drop below
        # `MIN_CONTROLS_FOR_SHEET_FIT` on a sparse sheet (few lines, or
        # one line plus a single anchor) -- `fit_projection_model` then
        # raises inside `holdout_by_group`. Treated the same as "too few
        # lines to hold one out", never a crash.
        overall_holdout = holdout_by_group(
            fit_controls,
            seed,
            group_key,
            fit_shape=False,
            iterations=20,
            min_group_size=2,
        ).overall
    except ValueError:
        overall_holdout = empty
    check_errors = tuple(control_error_m(fit.model, c) for c in check_controls)
    verdict, reason = _verdict_for(overall_holdout, rejected_fraction, check_errors)
    if verdict == "bad":
        by_edge_rejected: dict[str, int] = {}
        for ctrl, kept in zip(fit_controls, fit.kept, strict=True):
            if not kept:
                by_edge_rejected[ctrl.group] = by_edge_rejected.get(ctrl.group, 0) + 1
        if by_edge_rejected:
            worst = max(by_edge_rejected, key=lambda k: by_edge_rejected[k])
            reason += f"; most rejected samples on {worst} ({by_edge_rejected[worst]})"
    return SheetFitResult(
        sheet.id,
        fit.model,
        len(fit_controls),
        len(fit.rejected),
        overall_holdout,
        check_errors,
        verdict,
        reason,
        None,
    )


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


@dataclass(frozen=True, slots=True)
class SheetFitSet:
    shape: float
    by_id: dict[str, SheetFitResult]


def fit_sheets(
    sheets: Sequence[PaperSheet],
    states: Mapping[str, EdgeState],
    controls: Sequence[ChartControl],
    crossing_clicks: Iterable[Mapping[str, Any]],
    base_model: ProjectionModel,
) -> SheetFitSet:
    """Stage 2.4: the shape scan, seam ownership, the per-sheet affine on
    the shared shape, held-out checks and the verdict, for every sheet in
    `sheets` (plan, "The model" / "The sheet map").

    `controls` is every accepted graticule sample (`chartlines._controls`'
    shape: `.group` is the `GridEdge` key it was measured on). An
    `anchor` click contributes to the fit of every sheet whose bounds
    contain its lat/lon (on a shared corner, that is both neighbours --
    exactly how it "settles seam ownership as a side effect", plan);
    `check` is held out only, never fitted; every other click kind is
    ignored here."""
    by_edge: dict[str, list[ChartControl]] = {}
    for c in controls:
        by_edge.setdefault(c.group, []).append(c)

    anchor_by_sheet: dict[str, list[ChartControl]] = {s.id: [] for s in sheets}
    check_by_sheet: dict[str, list[ChartControl]] = {s.id: [] for s in sheets}
    for click in crossing_clicks:
        kind = click.get("kind")
        if kind not in ("anchor", "check"):
            continue
        ctrl = _anchor_control(click)
        if ctrl is None:
            continue
        lat, lon = int(ctrl.value), int(ctrl.value2)
        target = anchor_by_sheet if kind == "anchor" else check_by_sheet
        for sheet in sheets:
            lat0, lon0, lat1, lon1 = sheet.bounds
            if lat0 <= lat <= lat1 and lon0 <= lon <= lon1:
                target[sheet.id].append(ctrl)

    all_cells: set[Cell] = {c for s in sheets for c in s.cells}
    edges_by_sheet = {s.id: _sheet_edges(s, all_cells) for s in sheets}
    owned_edges = {sid: e[0] for sid, e in edges_by_sheet.items()}
    contested_edges = {sid: e[1] for sid, e in edges_by_sheet.items()}
    interior_controls: dict[str, list[ChartControl]] = {
        s.id: [c for key in owned_edges[s.id] for c in by_edge.get(key, [])]
        + anchor_by_sheet[s.id]
        for s in sheets
    }

    owner = resolve_ownership(sheets, states, by_edge, interior_controls, base_model)

    final_controls: dict[str, list[ChartControl]] = {
        s.id: list(interior_controls[s.id]) for s in sheets
    }
    unresolved: dict[str, list[str]] = {s.id: [] for s in sheets}
    for s in sheets:
        for key in sorted(contested_edges[s.id]):
            if states.get(key, "no_data") not in ("seam", "unsure"):
                continue
            samples = by_edge.get(key, [])
            if not samples:
                continue
            assigned = owner.get(key)
            if assigned == s.id:
                final_controls[s.id].extend(samples)
            elif assigned is None:
                unresolved[s.id].append(key)

    shape = scan_shared_shape(final_controls, base_model)
    results = {
        s.id: _fit_one_sheet(
            s,
            final_controls[s.id],
            check_by_sheet[s.id],
            unresolved[s.id],
            base_model,
            shape,
        )
        for s in sheets
    }
    return SheetFitSet(shape=shape, by_id=results)
