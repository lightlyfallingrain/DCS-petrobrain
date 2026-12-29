"""Road lines from gathered road points (WM-M15, `plans/wm-m15/plan.md`).

```
probe store road_point rows ──► links ≤ link_m apart (cKDTree)
  ──► minimum spanning forest: each point joins its nearest neighbours,
      no loops
  ──► split at points of degree ≠ 2 → one line per chain, simplified
  ──► provisional while an end may still grow: a leaf within link_m of
      either end has no road points in yet
  ──► theatre store: every gathered-road row replaced
```

Snapped points sit on DCS's own roads (P1: median 2 m from `.routes`
geometry), but the chaining between them is inferred: two roads closer
than `link_m` can be joined, and a bend sampled sparsely is cut short. The
rows therefore carry `dcs_derived` geometry and half the lattice step as
uncertainty. A point with no neighbour stays a zero-length line, so "near a
road" still answers there. Junctions are not derived (nothing reads them).
"""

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
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import minimum_spanning_tree
from scipy.spatial import cKDTree

from dcs_coords.snail import canonical_snail_ref, dcs_to_snail
from geometry import Point, bearing_deg, simplify_polyline
from probe_store.reader import queried_cells
from store.models import Source, StoredFeature
from store.schema import check_schema_version
from store.writer import insert_source, replace_features_by_ref_prefix

from . import roads
from .processing import ensure_theatre_store, theatre_store_path
from .trace import GatherTrace

logger = logging.getLogger(__name__)

SOURCE_NAME = "in-flight gather, derived (WM-M15 roads)"
REF_PREFIX = "road/"


@dataclass(frozen=True)
class RoadSettings:
    """First guesses: `link_m` is 1.5 lattice steps, so points snapped from
    neighbouring lattice points along one road join; not tuned against a
    flown area yet."""

    link_m: float = 150.0
    simplify_m: float = 10.0
    uncertainty_m: float = 50.0
    pass_interval_s: float = 30.0


@dataclass(frozen=True)
class RoadLine:
    points: list[Point]
    provisional: bool


def road_lines(points: npt.NDArray[np.float64], link_m: float) -> list[list[int]]:
    """Index chains over `points` (N x 2): the minimum spanning forest of
    links ≤ `link_m`, cut at every point of degree ≠ 2. A point with no
    link is a chain of one."""
    n = len(points)
    if n == 0:
        return []
    pairs = cKDTree(points).query_pairs(link_m, output_type="ndarray")
    if len(pairs):
        lengths = np.hypot(*(points[pairs[:, 0]] - points[pairs[:, 1]]).T)
        # A zero weight reads as "no edge" to scipy; duplicates are
        # removed on ingest, so a floor only guards rounding.
        graph = coo_matrix(
            (np.maximum(lengths, 1e-6), (pairs[:, 0], pairs[:, 1])), shape=(n, n)
        )
        tree = minimum_spanning_tree(graph).tocoo()
        edges = list(zip(tree.row.tolist(), tree.col.tolist(), strict=True))
    else:
        edges = []
    neighbours: list[list[int]] = [[] for _ in range(n)]
    for a, b in edges:
        neighbours[a].append(b)
        neighbours[b].append(a)
    chains: list[list[int]] = []
    used: set[tuple[int, int]] = set()
    for start in range(n):
        if not neighbours[start]:
            chains.append([start])
            continue
        if len(neighbours[start]) == 2:
            continue
        for nxt in neighbours[start]:
            if (start, nxt) in used:
                continue
            chain = [start]
            prev, cur = start, nxt
            used.add((prev, cur))
            used.add((cur, prev))
            chain.append(cur)
            while len(neighbours[cur]) == 2:
                a, b = neighbours[cur]
                prev, cur = cur, b if a == prev else a
                used.add((prev, cur))
                used.add((cur, prev))
                chain.append(cur)
            chains.append(chain)
    return chains


class RoadNetworkProcessor:
    def __init__(
        self,
        theatre: str,
        probe_conn: sqlite3.Connection,
        world_model_dir: Path,
        settings: RoadSettings,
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
        self._dirty = bool(queried_cells(probe_conn, roads.KIND))

    @property
    def dirty(self) -> bool:
        return self._dirty

    def mark_stored(self) -> None:
        self._dirty = True

    def maybe_pass(self) -> bool:
        """Run a pass when road points were stored and the interval is over."""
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
        points = self._load_points()
        done = roads.roads_done(
            queried_cells(self._probe, roads.KIND), self._leaf_depth
        )
        lines = [
            RoadLine(
                simplify_polyline(
                    [(float(points[i, 0]), float(points[i, 1])) for i in chain],
                    self._settings.simplify_m,
                )
                if len(chain) > 1
                else [(float(points[chain[0], 0]), float(points[chain[0], 1]))] * 2,
                provisional=not (
                    self._end_covered(points[chain[0]], done)
                    and self._end_covered(points[chain[-1]], done)
                ),
            )
            for chain in road_lines(points, self._settings.link_m)
        ]
        path = theatre_store_path(self._dir, self._theatre)
        try:
            ensure_theatre_store(self._dir, self._theatre)
            store = sqlite3.connect(f"file:{path}?mode=rw", uri=True)
        except (sqlite3.Error, OSError) as exc:
            logger.warning("roads: store %s unavailable: %s", path, exc)
            self._trace.write("roads", outcome="no_store")
            return
        try:
            check_schema_version(store)
            source_id = _source_id(store)
            features = [
                _feature(k, line, source_id, self._settings)
                for k, line in enumerate(lines)
            ]
            replace_features_by_ref_prefix(store, source_id, REF_PREFIX, features)
        except (sqlite3.Error, ValueError) as exc:
            logger.warning("roads: store %s not written: %s", path, exc)
            self._trace.write("roads", outcome="store_error")
            return
        finally:
            store.close()
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        provisional = sum(1 for line in lines if line.provisional)
        logger.info(
            "roads: %d lines (%d provisional) from %d road points, %.0f ms",
            len(lines),
            provisional,
            len(points),
            elapsed_ms,
        )
        self._trace.write(
            "roads",
            outcome="stored",
            road_points=len(points),
            lines=len(lines),
            provisional=provisional,
            ms=round(elapsed_ms, 1),
        )

    def _load_points(self) -> npt.NDArray[np.float64]:
        rows = self._probe.execute(
            "SELECT b.min_x, b.min_z FROM feature f "
            "JOIN feature_bbox b ON b.id = f.id WHERE f.kind = ?",
            (roads.KIND,),
        ).fetchall()
        unique = sorted({(float(r[0]), float(r[1])) for r in rows})
        return np.array(unique, dtype=np.float64).reshape(-1, 2)

    def _end_covered(self, end: npt.NDArray[np.float64], done: set[str]) -> bool:
        """The leaves at a line's end and `link_m` around it all have their
        road points in: nothing ungathered can still extend the line."""
        reach = self._settings.link_m
        x, z = float(end[0]), float(end[1])
        for dx, dz in (
            (0.0, 0.0),
            (reach, 0.0),
            (-reach, 0.0),
            (0.0, reach),
            (0.0, -reach),
        ):
            try:
                leaf = canonical_snail_ref(
                    dcs_to_snail(self._theatre, x + dx, z + dz, self._leaf_depth)
                )
            except ValueError:
                continue
            if leaf not in done:
                return False
        return True


def _feature(
    k: int, line: RoadLine, source_id: int, settings: RoadSettings
) -> StoredFeature:
    a, b = line.points[0], line.points[1]
    orientation = bearing_deg(a, b) if a != b else None
    return StoredFeature(
        kind="road",
        geom_type="LineString",
        geometry=line.points,
        name=None,
        subtype=None,
        tags={
            "point_count": len(line.points),
            "orientation_deg": orientation,
            "provisional": line.provisional,
        },
        source_id=source_id,
        source_ref=f"{REF_PREFIX}{k}",
        provenance={"geometry": "dcs_derived"},
        confidence={"geometry": "medium"},
        position_uncertainty_m=settings.uncertainty_m,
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
            notes="derived from the theatre's probe store road points",
        ),
    )
