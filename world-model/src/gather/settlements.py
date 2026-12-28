"""Settlement outlines from gathered buildings (WM-M14, `plans/wm-m14/plan.md`).

```
probe store scenery rows ──► buildings (type-name words, decision D1)
  ──► link buildings ≤ link_m apart → clusters of ≥ min_buildings
  ──► outline: raster, dilate (link_m / 2 + one pixel), fill holes,
      erode back to margin_m past the outer buildings, trace, simplify
  ──► provisional unless every leaf under the cluster (plus link_m) has
      its scenery in (decision D2)
  ──► name: a towns.lua place inside the outline, nearest the buildings'
      centre; else the nearest within name_reach_m; one place names one
      outline
  ──► theatre store: every gathered-settlement row replaced
```

The theatre store is derived and rebuildable (see `gather.processing`), so
each pass replaces all rows of this source: an outline that grew, merged,
or gained a name leaves nothing stale behind. Raw type names stay in the
probe store; a pass logs the commonest names it did not count as
buildings, so later flights can extend `BUILDING_WORDS`.
"""

import collections
import datetime
import logging
import math
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from dcs_coords.snail import canonical_snail_ref, dcs_to_snail
from geometry import (
    Point,
    distance_point_polyline,
    point_in_polygon,
    ring_area_m2,
    simplify_ring,
)
from probe_store.reader import queried_cells
from store.models import Source, StoredFeature
from store.reader import features_in_bbox
from store.schema import check_schema_version
from store.writer import insert_source, replace_features_by_ref_prefix

from . import scenery
from .processing import ensure_theatre_store, theatre_store_path
from .trace import GatherTrace

logger = logging.getLogger(__name__)

SOURCE_NAME = "in-flight gather, derived (WM-M14 settlements)"
REF_PREFIX = "settlement/"
#: Decision D1: a DCS scenery type is a building when its name holds one
#: of these words. P1 types: SYRIA_CITY_HOUSE_05, HOUSE_VILLAGE_11,
#: SYRIA_BLOCK_BUILDING_06, ISRAEL_TOWN_HOUSE_01, BENGAL_COMERCIAL_
#: BUILDING_03, BAGRAM_INDUSTRIAL_01, AIRBASE_WAREHOUSE_01, ...; left out:
#: TRASH_CAN, TRAFFIC_LIGHT_EU_01, WOODEN_SUPPORT, GREENHOUSE1, bridges.
BUILDING_WORDS = (
    "HOUSE",
    "BUILDING",
    "BLOCK",
    "COMERCIAL",
    "COMMERCIAL",
    "INDUSTRIAL",
    "WAREHOUSE",
)
#: `GREENHOUSE` holds `HOUSE`, but a greenhouse field is not a village.
_NOT_BUILDINGS = ("GREENHOUSE",)
_UNCLASSIFIED_LOGGED = 10


@dataclass(frozen=True)
class SettlementSettings:
    """First guesses, to be tuned against flown areas; none was measured
    against a real village/town spread."""

    link_m: float = 150.0
    min_buildings: int = 5
    margin_m: float = 50.0
    raster_m: float = 25.0
    simplify_m: float = 25.0
    name_reach_m: float = 500.0
    pass_interval_s: float = 30.0


def is_building(type_name: str | None) -> bool:
    if not type_name:
        return False
    upper = type_name.upper()
    if any(word in upper for word in _NOT_BUILDINGS):
        return False
    return any(word in upper for word in BUILDING_WORDS)


@dataclass(frozen=True)
class Outline:
    ring: list[Point]
    area_m2: float
    buildings: int
    centre: Point
    provisional: bool


@dataclass(frozen=True)
class Town:
    name: str
    x: float
    z: float


def clusters(
    points: npt.NDArray[np.float64], link_m: float
) -> list[npt.NDArray[np.int64]]:
    """Indices of `points` (N x 2), grouped by single linkage at `link_m`."""
    if len(points) == 0:
        return []
    pairs = cKDTree(points).query_pairs(link_m, output_type="ndarray")
    n = len(points)
    graph = coo_matrix(
        (np.ones(len(pairs), dtype=np.int8), (pairs[:, 0], pairs[:, 1])), shape=(n, n)
    )
    count, labels = connected_components(graph, directed=False)
    order = np.argsort(labels, kind="stable")
    bounds = np.searchsorted(labels[order], np.arange(count + 1))
    return [order[bounds[i] : bounds[i + 1]] for i in range(count)]


def outline_rings(
    points: npt.NDArray[np.float64], settings: SettlementSettings
) -> list[list[Point]]:
    """Outer rings around one cluster's buildings, largest first: usually
    one; more only where the raster splits a thin link."""
    step = settings.raster_m
    grow = settings.link_m / 2.0 + step
    shrink = grow - settings.margin_m
    pad = math.ceil(grow / step) + 2
    x0 = math.floor(points[:, 0].min() / step) - pad
    z0 = math.floor(points[:, 1].min() / step) - pad
    rows = math.floor(points[:, 0].max() / step) - x0 + pad + 1
    cols = math.floor(points[:, 1].max() / step) - z0 + pad + 1
    grid = np.zeros((rows, cols), dtype=bool)
    grid[
        np.floor(points[:, 0] / step).astype(np.int64) - x0,
        np.floor(points[:, 1] / step).astype(np.int64) - z0,
    ] = True
    grid = ndimage.binary_dilation(grid, structure=_disk(grow / step))
    grid = ndimage.binary_fill_holes(grid)
    if shrink > 0:
        grid = ndimage.binary_erosion(grid, structure=_disk(shrink / step))
    labels, count = ndimage.label(grid)
    rings: list[list[Point]] = []
    for label in range(1, count + 1):
        for loop in _trace_loops(labels == label):
            ring = [((i + x0) * step, (j + z0) * step) for i, j in loop]
            simplified = simplify_ring([*ring, ring[0]], settings.simplify_m)
            if simplified is not None:
                rings.append(simplified)
    rings.sort(key=ring_area_m2, reverse=True)
    return rings


def _disk(radius_px: float) -> npt.NDArray[np.bool_]:
    r = math.floor(radius_px)
    ys, xs = np.mgrid[-r : r + 1, -r : r + 1]
    disk: npt.NDArray[np.bool_] = xs * xs + ys * ys <= radius_px * radius_px
    return disk


#: Turn preference at a corner where two boundary paths meet (two pixels
#: touching only diagonally): right first keeps the component one loop.
def _turns(dx: int, dy: int) -> list[tuple[int, int]]:
    return [(dy, -dx), (dx, dy), (-dy, dx)]


def _trace_loops(mask: npt.NDArray[np.bool_]) -> list[list[tuple[int, int]]]:
    """Closed loops of pixel-corner points around `mask`'s pixels, interior
    on the left; collinear corners dropped. Pixel `(i, j)` spans corners
    `(i, j)` to `(i + 1, j + 1)`."""
    padded = np.pad(mask, 1)
    inner = padded[1:-1, 1:-1]
    edges: dict[tuple[int, int], list[tuple[int, int]]] = collections.defaultdict(list)

    def add(sel: npt.NDArray[np.bool_], a: tuple[int, int], b: tuple[int, int]) -> None:
        for i, j in zip(*np.nonzero(sel), strict=True):
            start = (int(i) + a[0], int(j) + a[1])
            edges[start].append((int(i) + b[0], int(j) + b[1]))

    add(inner & ~padded[1:-1, :-2], (0, 0), (1, 0))  # side j, low neighbour empty
    add(inner & ~padded[2:, 1:-1], (1, 0), (1, 1))  # side i + 1
    add(inner & ~padded[1:-1, 2:], (1, 1), (0, 1))  # side j + 1
    add(inner & ~padded[:-2, 1:-1], (0, 1), (0, 0))  # side i
    loops: list[list[tuple[int, int]]] = []
    while edges:
        start = next(iter(edges))
        loop = [start]
        here = start
        direction: tuple[int, int] | None = None
        while True:
            outs = edges[here]
            if direction is None or len(outs) == 1:
                nxt = outs[0]
            else:
                wanted = [(here[0] + dx, here[1] + dy) for dx, dy in _turns(*direction)]
                nxt = next(p for p in wanted if p in outs)
            outs.remove(nxt)
            if not outs:
                del edges[here]
            direction = (nxt[0] - here[0], nxt[1] - here[1])
            here = nxt
            if here == start:
                break
            loop.append(here)
        loops.append(_drop_collinear(loop))
    return loops


def _drop_collinear(loop: list[tuple[int, int]]) -> list[tuple[int, int]]:
    kept = []
    n = len(loop)
    for k in range(n):
        a, b, c = loop[k - 1], loop[k], loop[(k + 1) % n]
        if (b[0] - a[0]) * (c[1] - b[1]) != (b[1] - a[1]) * (c[0] - b[0]):
            kept.append(b)
    return kept


def name_outlines(
    outlines: list[Outline], towns: list[Town], reach_m: float
) -> list[str | None]:
    """One name or None per outline. Each place names the outline holding
    it, else the nearest within `reach_m`; an outline claimed by several
    places takes the one nearest its buildings' centre."""
    claims: dict[int, list[Town]] = collections.defaultdict(list)
    for town in towns:
        point = (town.x, town.z)
        holder = next(
            (k for k, o in enumerate(outlines) if point_in_polygon(point, o.ring)), None
        )
        if holder is None:
            near = [
                (distance_point_polyline(point, o.ring), k)
                for k, o in enumerate(outlines)
            ]
            near = [(d, k) for d, k in near if d <= reach_m]
            if near:
                holder = min(near)[1]
        if holder is not None:
            claims[holder].append(town)
    names: list[str | None] = []
    for k, outline in enumerate(outlines):
        candidates = claims.get(k)
        if not candidates:
            names.append(None)
            continue
        cx, cz = outline.centre
        names.append(min(candidates, key=lambda t: math.hypot(t.x - cx, t.z - cz)).name)
    return names


class SettlementProcessor:
    def __init__(
        self,
        theatre: str,
        probe_conn: sqlite3.Connection,
        world_model_dir: Path,
        settings: SettlementSettings,
        leaf_depth: int,
        clock: Callable[[], float] = time.monotonic,
        trace: GatherTrace | None = None,
    ) -> None:
        self._theatre = theatre
        self._probe = probe_conn
        self._dir = world_model_dir
        self._settings = settings
        self._leaf_depth = leaf_depth
        self._clock = clock
        self._trace = trace if trace is not None else GatherTrace(None)
        self._last_pass = -math.inf
        #: At start, so a replaced theatre store refills.
        self._dirty = bool(queried_cells(probe_conn, scenery.KIND))

    @property
    def dirty(self) -> bool:
        return self._dirty

    def mark_stored(self) -> None:
        self._dirty = True

    def maybe_pass(self) -> bool:
        """Run a pass when scenery was stored and the interval is over."""
        if not self._dirty:
            return False
        now = self._clock()
        if now - self._last_pass < self._settings.pass_interval_s:
            return False
        self._last_pass = now
        self._dirty = False
        self.process()
        return True

    def process(self) -> None:
        started = time.perf_counter()
        points, types = self._load_objects()
        building = np.array([is_building(t) for t in types], dtype=bool)
        unclassified = collections.Counter(
            t or "" for t, b in zip(types, building, strict=True) if not b
        )
        found = points[building] if len(points) else np.zeros((0, 2))
        done = scenery.scenery_done(
            queried_cells(self._probe, scenery.KIND), self._leaf_depth
        )
        outlines: list[Outline] = []
        for members in clusters(found, self._settings.link_m):
            if len(members) < self._settings.min_buildings:
                continue
            cluster = found[members]
            provisional = not self._covered(cluster, done)
            centre = (float(cluster[:, 0].mean()), float(cluster[:, 1].mean()))
            rings = outline_rings(cluster, self._settings)
            for ring in rings:
                inside = len(cluster)
                if len(rings) > 1:
                    inside = sum(
                        point_in_polygon((float(p[0]), float(p[1])), ring)
                        for p in cluster
                    )
                outlines.append(
                    Outline(ring, ring_area_m2(ring), inside, centre, provisional)
                )
        path = theatre_store_path(self._dir, self._theatre)
        try:
            ensure_theatre_store(self._dir, self._theatre)
            store = sqlite3.connect(f"file:{path}?mode=rw", uri=True)
        except (sqlite3.Error, OSError) as exc:
            logger.warning("settlements: store %s unavailable: %s", path, exc)
            self._trace.write("settlements", outcome="no_store")
            return
        try:
            check_schema_version(store)
            names = name_outlines(
                outlines, self._towns(store, outlines), self._settings.name_reach_m
            )
            source_id = _source_id(store)
            features = [
                _feature(k, outline, name, source_id, self._settings)
                for k, (outline, name) in enumerate(zip(outlines, names, strict=True))
            ]
            replace_features_by_ref_prefix(store, source_id, REF_PREFIX, features)
        except (sqlite3.Error, ValueError) as exc:
            logger.warning("settlements: store %s not written: %s", path, exc)
            self._trace.write("settlements", outcome="store_error")
            return
        finally:
            store.close()
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        logger.info(
            "settlements: %d outlines (%d named, %d provisional) from %d buildings, %.0f ms",
            len(features),
            sum(1 for n in names if n is not None),
            sum(1 for o in outlines if o.provisional),
            int(building.sum()),
            elapsed_ms,
        )
        self._trace.write(
            "settlements",
            outcome="stored",
            objects=len(types),
            buildings=int(building.sum()),
            outlines=len(features),
            named=sum(1 for n in names if n is not None),
            provisional=sum(1 for o in outlines if o.provisional),
            unclassified=dict(unclassified.most_common(_UNCLASSIFIED_LOGGED)),
            ms=round(elapsed_ms, 1),
        )

    def _load_objects(self) -> tuple[npt.NDArray[np.float64], list[str | None]]:
        rows = self._probe.execute(
            "SELECT b.min_x, b.min_z, f.subtype FROM feature f "
            "JOIN feature_bbox b ON b.id = f.id WHERE f.kind = ?",
            (scenery.KIND,),
        ).fetchall()
        points = np.array([(r[0], r[1]) for r in rows], dtype=np.float64).reshape(-1, 2)
        return points, [r[2] for r in rows]

    def _covered(self, cluster: npt.NDArray[np.float64], done: set[str]) -> bool:
        """Every leaf under the cluster's bounds, widened by `link_m`, has
        its scenery in: no building out of reach can still join it."""
        reach = self._settings.link_m
        step = 200.0
        lo_x, hi_x = cluster[:, 0].min() - reach, cluster[:, 0].max() + reach
        lo_z, hi_z = cluster[:, 1].min() - reach, cluster[:, 1].max() + reach
        for x in np.linspace(lo_x, hi_x, max(2, math.ceil((hi_x - lo_x) / step) + 1)):
            for z in np.linspace(
                lo_z, hi_z, max(2, math.ceil((hi_z - lo_z) / step) + 1)
            ):
                try:
                    leaf = canonical_snail_ref(
                        dcs_to_snail(
                            self._theatre, float(x), float(z), self._leaf_depth
                        )
                    )
                except ValueError:
                    continue
                if leaf not in done:
                    return False
        return True

    def _towns(self, store: sqlite3.Connection, outlines: list[Outline]) -> list[Town]:
        """`towns.lua` places (named places from DCS, no subtype) near any
        outline."""
        if not outlines:
            return []
        reach = self._settings.name_reach_m
        xs = [p[0] for o in outlines for p in o.ring]
        zs = [p[1] for o in outlines for p in o.ring]
        rows = features_in_bbox(
            store,
            ["named_place"],
            (min(xs) - reach, max(xs) + reach, min(zs) - reach, max(zs) + reach),
        )
        return [
            Town(f.name, f.geometry[0][0], f.geometry[0][1])
            for f in rows
            if f.name and f.subtype is None and f.provenance.get("name") == "dcs"
        ]


def _feature(
    k: int,
    outline: Outline,
    name: str | None,
    source_id: int,
    settings: SettlementSettings,
) -> StoredFeature:
    tags: dict[str, object] = {
        "area_m2": outline.area_m2,
        "building_count": outline.buildings,
        "landcover_class": "built_up",
        "provisional": outline.provisional,
    }
    provenance = {"geometry": "dcs_derived"}
    confidence = {"geometry": "medium"}
    if name is not None:
        provenance["name"] = "dcs"
        confidence["name"] = "medium"
    return StoredFeature(
        kind="settlement",
        geom_type="Polygon",
        geometry=outline.ring,
        name=name,
        subtype="built_up",
        tags=tags,
        source_id=source_id,
        source_ref=f"{REF_PREFIX}{k}",
        provenance=provenance,
        confidence=confidence,
        position_uncertainty_m=settings.margin_m,
    )


def _source_id(store: sqlite3.Connection) -> int:
    row = store.execute(
        "SELECT id FROM source WHERE name = ? ORDER BY id LIMIT 1", (SOURCE_NAME,)
    ).fetchone()
    if row is not None:
        return int(row[0])
    return insert_source(
        store,
        Source(
            name=SOURCE_NAME,
            fetched_at=datetime.datetime.now(datetime.UTC).isoformat(),
            raw_path="",
            attribution="DCS live mission scripting (Eagle Dynamics)",
            notes="derived from the theatre's probe store; names from towns.lua",
        ),
    )
