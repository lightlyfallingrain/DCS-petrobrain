"""The gather loop: one cell per step, at most one request in flight.

Each step reads theatre and ownship from the collector, recomputes the
queue (`planner.plan_queue`), sends the head cell's lattice runs, waits for
the answer with the same `seq`, and stores it. No answer within
`answer_timeout_s` (DCS paused, stopped, or the Hook not deployed) stores
nothing; the cell stays queued. Neither does an answer naming another
theatre than the store's: the mission switched after the request was
planned, so its heights belong to other terrain.

The head leaf is asked for whole, or as its parts one depth deeper while
the throttle says calls cost too much (`throttle`). A leaf with some parts
stored is always finished part by part.

Scenery (WM-M14, `gather.scenery`) has its own queue from the same planner,
over leaves whose heights are in; while both queues have work the two kinds
take turns, one request per step. Settlement outlines are derived from
the stored scenery (`gather.settlements`), and the theatre's `towns.lua`
places are fetched once from the collector to name them (`gather.towns`).

Roads (WM-M15, `gather.roads`) are a third queue over leaves whose heights
are in: each lattice point snapped to the nearest road. Snapping costs more
per point than a height, so road requests have their own throttle
(decision D1). All kinds with work take turns, one request per step.
Airfields and runways are asked once per theatre session
(`world.getAirbases()`), navaids read once from `beacons.lua`
(`gather.airfields`).
"""

import datetime
import logging
import math
import random
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from dcs_coords.projections import THEATRE_PROJECTIONS
from probe_store.paths import probe_store_path
from probe_store.reader import queried_cells
from probe_store.writer import insert_source, open_probe_store
from store.models import Source
from store.schema import SCHEMA_VERSION as BASE_SCHEMA_VERSION

from . import airfields, roads, scenery, towns
from .client import CollectorClient, CollectorUnavailable, Ownship
from .ingest import IngestOutcome, ingest_cell, mark_empty_cell
from .landform import LandformSettings
from .lattice import Run, cell_runs
from .planner import (
    LeafIndex,
    PlannerSettings,
    finished_by_parts,
    lead_point,
    leaf_parts,
    plan_queue,
)
from .processing import LandformProcessor, ensure_theatre_store, theatre_store_path
from .road_network import RoadNetworkProcessor, RoadSettings
from .settlements import SettlementProcessor, SettlementSettings
from .throttle import Throttle, ThrottleSettings
from .trace import GatherTrace

logger = logging.getLogger(__name__)

#: Bound of `aircraft-layer/src/schema/gather.py`; a depth-4 cell holds
#: about 152 points, so a bigger one means a wrong leaf depth, not data.
MAX_GATHER_POINTS = 256
MAX_GATHER_RUNS = 32
#: Empty cells (past a UTM zone edge) cost no request; this bounds how many
#: one step marks before it yields.
_MAX_EMPTY_PER_STEP = 20


@dataclass(frozen=True)
class GatherSettings:
    planner: PlannerSettings = field(default_factory=PlannerSettings)
    throttle: ThrottleSettings = field(default_factory=ThrottleSettings)
    landform: LandformSettings = field(default_factory=LandformSettings)
    settlements: SettlementSettings = field(default_factory=SettlementSettings)
    road_network: RoadSettings = field(default_factory=RoadSettings)
    #: The LOS Hook's own floor (`GATHER_MIN_INTERVAL_S`); 4 calls/s were
    #: not felt in the P1 probe flight
    #: (`world-model/research/2026-12-28-wm-b21-p1-gather-probe.md`).
    interval_s: float = 0.25
    answer_timeout_s: float = 3.0
    answer_poll_s: float = 0.1
    #: Search scenery as well as heights (WM-M14); off, heights only.
    scenery: bool = True
    #: Snap lattice points to roads (WM-M15).
    roads: bool = True
    #: Road requests' own size control: snapping costs about five heights
    #: a point (decision D1).
    road_throttle: ThrottleSettings = field(default_factory=ThrottleSettings)
    #: Until the collector serves the theatre's `towns.lua` or
    #: `beacons.lua`, or DCS answers the airbases, ask again this often.
    towns_retry_s: float = 60.0
    #: Airfields, runways (getAirbases) and navaids (beacons.lua), WM-M15.
    airfields: bool = True


def theatre_probe_path(world_model_dir: Path, theatre: str) -> Path:
    """The theatre's probe store, beside its `<theatre>-full.sqlite` base."""
    return probe_store_path(world_model_dir / f"{theatre.lower()}-full.sqlite")


class Gatherer:
    def __init__(
        self,
        client: CollectorClient,
        world_model_dir: Path,
        settings: GatherSettings,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        trace: GatherTrace | None = None,
    ) -> None:
        self._client = client
        self._trace = trace if trace is not None else GatherTrace(None)
        self._dir = world_model_dir
        self._settings = settings
        self._clock = clock
        self._sleep = sleep
        self._seq = random.randrange(1, 1_000_000)
        #: Frame cost belongs to the DCS machine, so it outlives a theatre.
        self._throttle = Throttle(settings.throttle)
        self._road_throttle = Throttle(settings.road_throttle)
        self._theatre: str | None = None
        self._conn: sqlite3.Connection | None = None
        self._index: LeafIndex | None = None
        self._source_id: int | None = None
        self._landform: LandformProcessor | None = None
        #: Cells left out for the rest of this session: oversized (a wrong
        #: leaf depth) or answered with a failed point. Either would
        #: otherwise stay at the head of the queue and stall it; a later
        #: session asks again.
        self._skipped: set[str] = set()
        self._scenery_source_id: int | None = None
        #: Scenery cells answered "truncated" this session; asked in parts.
        self._scenery_split: set[str] = set()
        self._scenery_skipped: set[str] = set()
        self._roads_source_id: int | None = None
        #: Road cells answered short this session (a wrong point count).
        self._roads_skipped: set[str] = set()
        self._road_network: RoadNetworkProcessor | None = None
        #: Index of the kind that goes first next step (they take turns).
        self._next_kind = 0
        self._settlements: SettlementProcessor | None = None
        self._towns_done = False
        self._towns_next_try = -math.inf
        self._airbases_done = False
        self._airbases_next_try = -math.inf
        self._beacons_done = False
        self._beacons_next_try = -math.inf

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _use_theatre(self, theatre: str) -> None:
        if theatre == self._theatre:
            return
        self.close()
        ensure_theatre_store(self._dir, theatre)
        path = theatre_probe_path(self._dir, theatre)
        conn = open_probe_store(path, theatre, BASE_SCHEMA_VERSION)
        self._source_id = insert_source(
            conn,
            Source(
                name="in-flight gather (land.getHeight + land.getSurfaceType)",
                fetched_at=datetime.datetime.now(datetime.UTC).isoformat(),
                raw_path="",
                attribution="DCS live mission scripting (Eagle Dynamics)",
                notes="WM-M12 gather session",
            ),
        )
        self._scenery_source_id = insert_source(
            conn,
            Source(
                name="in-flight gather (world.searchObjects SCENERY)",
                fetched_at=datetime.datetime.now(datetime.UTC).isoformat(),
                raw_path="",
                attribution="DCS live mission scripting (Eagle Dynamics)",
                notes="WM-M14 gather session",
            ),
        )
        self._roads_source_id = insert_source(
            conn,
            Source(
                name="in-flight gather (land.getClosestPointOnRoads)",
                fetched_at=datetime.datetime.now(datetime.UTC).isoformat(),
                raw_path="",
                attribution="DCS live mission scripting (Eagle Dynamics)",
                notes="WM-M15 gather session",
            ),
        )
        self._conn = conn
        self._theatre = theatre
        self._index = LeafIndex(theatre, self._settings.planner.leaf_depth)
        self._skipped = set()
        self._scenery_split = set()
        self._scenery_skipped = set()
        self._roads_skipped = set()
        self._towns_done = False
        self._towns_next_try = -math.inf
        self._airbases_done = False
        self._airbases_next_try = -math.inf
        self._beacons_done = False
        self._beacons_next_try = -math.inf
        self._settlements = (
            SettlementProcessor(
                theatre,
                conn,
                self._dir,
                self._settings.settlements,
                self._settings.planner.leaf_depth,
                clock=self._clock,
                trace=self._trace,
            )
            if self._settings.scenery
            else None
        )
        self._road_network = (
            RoadNetworkProcessor(
                theatre,
                conn,
                self._dir,
                self._settings.road_network,
                self._settings.planner.leaf_depth,
                clock=self._clock,
                trace=self._trace,
            )
            if self._settings.roads
            else None
        )
        self._landform = LandformProcessor(
            theatre,
            conn,
            self._dir,
            self._settings.landform,
            clock=self._clock,
            trace=self._trace,
        )
        logger.info("gathering for %s into %s", theatre, path)
        planner = self._settings.planner
        self._trace.write(
            "session",
            theatre=theatre,
            probe_store=str(path),
            leaf_depth=planner.leaf_depth,
            radius_m=planner.radius_m,
            lead_time_s=planner.lead_time_s,
            lead_max_m=planner.lead_max_m,
            moving_mps=planner.moving_mps,
            interval_s=self._settings.interval_s,
            answer_timeout_s=self._settings.answer_timeout_s,
            budget_ms=self._settings.throttle.budget_ms,
            deep=self._throttle.deep,
        )

    def step(self) -> IngestOutcome | None:
        """One cell at most. `None` when nothing was stored or marked."""
        theatre = self._client.theatre()
        if theatre is None:
            self._trace.write("idle", reason="no_theatre")
            return None
        if theatre not in THEATRE_PROJECTIONS:
            self._trace.write("idle", reason="unknown_theatre", theatre=theatre[:64])
            return None
        self._use_theatre(theatre)
        conn, index = self._conn, self._index
        assert conn is not None and index is not None
        ownship = self._client.ownship()
        if ownship is None:
            self._trace.write("idle", reason="no_ownship")
            return None
        assert self._landform is not None
        self._landform.maybe_pass(ownship.x, ownship.z)
        if self._settlements is not None:
            self._ensure_towns(theatre)
            self._settlements.maybe_pass()
        if self._road_network is not None:
            self._road_network.maybe_pass()
        if self._settings.airfields:
            self._ensure_beacons(theatre)
            asked, outcome = self._ensure_airbases(theatre)
            if asked:
                return outcome
        kinds = [self._step_elevation]
        if self._settings.scenery:
            kinds.append(self._step_scenery)
        if self._settings.roads:
            kinds.append(self._step_roads)
        first = self._next_kind % len(kinds)
        for k in range(len(kinds)):
            position = (first + k) % len(kinds)
            asked, outcome = kinds[position](conn, index, theatre, ownship)
            if asked:
                self._next_kind = position + 1
                return outcome
        self._trace.write("idle", reason="queue_empty")
        return None

    def _step_elevation(
        self,
        conn: sqlite3.Connection,
        index: LeafIndex,
        theatre: str,
        ownship: Ownship,
    ) -> tuple[bool, IngestOutcome | None]:
        """`(asked, outcome)`: `asked` is False when no elevation cell
        needed anything."""
        queried = queried_cells(conn, "elevation") | self._skipped
        queue = plan_queue(
            index,
            ownship.x,
            ownship.z,
            ownship.heading_rad,
            ownship.speed_mps,
            queried,
            self._settings.planner,
        )
        if self._trace.enabled:
            lead_x, lead_z, lead_m = lead_point(
                ownship.x,
                ownship.z,
                ownship.heading_rad,
                ownship.speed_mps,
                self._settings.planner,
            )
            self._trace.write(
                "plan",
                kind="elevation",
                x=round(ownship.x, 1),
                z=round(ownship.z, 1),
                heading_deg=round(math.degrees(ownship.heading_rad) % 360.0, 1),
                speed_mps=round(ownship.speed_mps, 1),
                lead_x=round(lead_x, 1),
                lead_z=round(lead_z, 1),
                lead_m=round(lead_m, 1),
                queried=len(queried),
                skipped=len(self._skipped),
                queue_len=len(queue),
                head=queue[:5],
            )
        empties = 0
        for leaf in queue:
            leaf_runs = cell_runs(theatre, leaf)
            if not leaf_runs:
                self._mark_empty(conn, leaf, leaf)
                empties += 1
                if empties >= _MAX_EMPTY_PER_STEP:
                    return True, IngestOutcome.EMPTY_CELL
                continue
            leaf_points = _points(leaf_runs)
            parts = leaf_parts(leaf)
            pending = [part for part in parts if part not in queried]
            if not self._throttle.deep and len(pending) == len(parts):
                if self._fits(leaf, leaf_runs, self._skipped):
                    return True, self._ask(conn, leaf, leaf, leaf_runs, leaf_points)
                continue
            for part in pending:
                runs = cell_runs(theatre, part)
                if not runs:
                    self._mark_empty(conn, part, leaf)
                    empties += 1
                    if empties >= _MAX_EMPTY_PER_STEP:
                        return True, IngestOutcome.EMPTY_CELL
                    continue
                if self._fits(part, runs, self._skipped):
                    return True, self._ask(conn, part, leaf, runs, leaf_points)
        return (True, IngestOutcome.EMPTY_CELL) if empties else (False, None)

    def _step_scenery(
        self,
        conn: sqlite3.Connection,
        index: LeafIndex,
        theatre: str,
        ownship: Ownship,
    ) -> tuple[bool, IngestOutcome | None]:
        """One scenery search for the first leaf, in queue order, whose
        heights are in and whose scenery is not."""
        depth = self._settings.planner.leaf_depth
        heights = queried_cells(conn, "elevation")
        heights |= finished_by_parts(heights, depth)
        done = scenery.scenery_done(
            queried_cells(conn, scenery.KIND) | self._scenery_skipped, depth
        )
        queue = plan_queue(
            index,
            ownship.x,
            ownship.z,
            ownship.heading_rad,
            ownship.speed_mps,
            done,
            self._settings.planner,
        )
        voids = 0
        for leaf in queue:
            if leaf not in heights:
                continue
            target = scenery.scenery_target(leaf, done, self._scenery_split)
            while target is not None:
                box = scenery.cell_box(conn, theatre, target)
                if isinstance(box, scenery.Box):
                    return True, self._ask_scenery(conn, target, leaf, box)
                if box == scenery.CellState.WAIT:
                    break
                scenery.mark_scenery_void(conn, target)
                if self._settlements is not None:
                    self._settlements.mark_stored()
                self._trace.write("scenery_void", cell=target, leaf=leaf, reason=box)
                voids += 1
                if voids >= _MAX_EMPTY_PER_STEP:
                    return True, IngestOutcome.EMPTY_CELL
                done.add(target)
                done = scenery.scenery_done(done, depth)
                target = scenery.scenery_target(leaf, done, self._scenery_split)
        return (True, IngestOutcome.EMPTY_CELL) if voids else (False, None)

    def _ask_scenery(
        self,
        conn: sqlite3.Connection,
        ref: str,
        leaf: str,
        box: "scenery.Box",
    ) -> IngestOutcome | None:
        self._seq += 1
        seq = self._seq
        self._client.send_scenery(seq, box.x0, box.y0, box.z0, box.x1, box.y1, box.z1)
        self._trace.write(
            "scenery_request",
            seq=seq,
            cell=ref,
            leaf=leaf,
            x0=box.x0,
            y0=box.y0,
            z0=box.z0,
            x1=box.x1,
            y1=box.y1,
            z1=box.z1,
        )
        sent_at = self._clock()
        deadline = sent_at + self._settings.answer_timeout_s
        latest_seq: int | None = None
        while self._clock() < deadline:
            self._sleep(self._settings.answer_poll_s)
            answer = self._client.latest_scenery()
            latest_seq = None if answer is None else answer.seq
            if answer is None or answer.seq != seq:
                continue
            fields = {
                "seq": seq,
                "cell": ref,
                "status": answer.status,
                "objects": len(answer.objects),
                "wait_s": round(self._clock() - sent_at, 3),
                "bridge_call_ms": round(answer.bridge_call_ms, 3),
            }
            if answer.theatre != self._theatre:
                self._trace.write(
                    "discard",
                    seq=seq,
                    cell=ref,
                    reason="theatre_mismatch",
                    answer_theatre=None
                    if answer.theatre is None
                    else answer.theatre[:64],
                    store_theatre=self._theatre,
                )
                return None
            if answer.status == "failed":
                self._scenery_skipped.add(ref)
                self._trace.write("scenery_answer", outcome="failed", **fields)
                return IngestOutcome.INCOMPLETE
            floor = scenery.scenery_depth(ref) >= scenery.FLOOR_DEPTH
            if answer.status == "truncated" and not floor:
                self._scenery_split.add(ref)
                self._trace.write("scenery_answer", outcome="split", **fields)
                return IngestOutcome.SPLIT
            assert self._theatre is not None
            stored = scenery.ingest_scenery(
                conn,
                self._theatre,
                ref,
                answer.objects,
                self._scenery_source_id,
                capped=answer.status == "truncated",
            )
            if self._settlements is not None:
                self._settlements.mark_stored()
            self._trace.write(
                "scenery_answer",
                outcome="capped" if answer.status == "truncated" else "stored",
                stored=stored,
                **fields,
            )
            logger.info(
                "scenery %s: %d objects stored, bridge %.2f ms",
                ref,
                stored,
                answer.bridge_call_ms,
            )
            return IngestOutcome.STORED
        self._trace.write(
            "timeout",
            seq=seq,
            cell=ref,
            kind="scenery",
            wait_s=round(self._clock() - sent_at, 3),
            latest_seq=latest_seq,
        )
        return None

    def _step_roads(
        self,
        conn: sqlite3.Connection,
        index: LeafIndex,
        theatre: str,
        ownship: Ownship,
    ) -> tuple[bool, IngestOutcome | None]:
        """One road request for the first leaf, in queue order, whose
        heights are in and whose roads are not: the whole leaf, or its
        pending parts while road calls cost too much."""
        depth = self._settings.planner.leaf_depth
        heights = queried_cells(conn, "elevation")
        heights |= finished_by_parts(heights, depth)
        queried = queried_cells(conn, roads.KIND) | self._roads_skipped
        queue = plan_queue(
            index,
            ownship.x,
            ownship.z,
            ownship.heading_rad,
            ownship.speed_mps,
            roads.roads_done(queried, depth),
            self._settings.planner,
        )
        voids = 0
        for leaf in queue:
            if leaf not in heights:
                continue
            parts = leaf_parts(leaf)
            pending = [part for part in parts if part not in queried]
            whole = not self._road_throttle.deep and len(pending) == len(parts)
            for target in [leaf] if whole else pending:
                state = scenery.cell_heights(conn, theatre, target)
                if isinstance(state, str) and state == scenery.CellState.WAIT:
                    break
                runs = [] if isinstance(state, str) else cell_runs(theatre, target)
                if not runs:
                    roads.mark_roads_void(conn, target)
                    if self._road_network is not None:
                        self._road_network.mark_stored()
                    self._trace.write(
                        "roads_void",
                        cell=target,
                        leaf=leaf,
                        reason=state if isinstance(state, str) else "empty",
                    )
                    voids += 1
                    if voids >= _MAX_EMPTY_PER_STEP:
                        return True, IngestOutcome.EMPTY_CELL
                    continue
                if self._fits(target, runs, self._roads_skipped):
                    leaf_points = _points(cell_runs(theatre, leaf))
                    return True, self._ask_roads(conn, target, leaf, runs, leaf_points)
        return (True, IngestOutcome.EMPTY_CELL) if voids else (False, None)

    def _ask_roads(
        self,
        conn: sqlite3.Connection,
        ref: str,
        leaf: str,
        runs: list[Run],
        leaf_points: int,
    ) -> IngestOutcome | None:
        self._seq += 1
        seq = self._seq
        points = _points(runs)
        self._client.send_roads(seq, runs)
        self._trace.write(
            "roads_request", seq=seq, cell=ref, leaf=leaf, runs=len(runs), points=points
        )
        sent_at = self._clock()
        deadline = sent_at + self._settings.answer_timeout_s
        latest_seq: int | None = None
        while self._clock() < deadline:
            self._sleep(self._settings.answer_poll_s)
            answer = self._client.latest_roads()
            latest_seq = None if answer is None else answer.seq
            if answer is None or answer.seq != seq:
                continue
            if answer.theatre != self._theatre:
                self._trace.write(
                    "discard",
                    seq=seq,
                    cell=ref,
                    reason="theatre_mismatch",
                    answer_theatre=None
                    if answer.theatre is None
                    else answer.theatre[:64],
                    store_theatre=self._theatre,
                )
                return None
            assert self._theatre is not None
            stored = roads.ingest_roads(
                conn, self._theatre, ref, points, answer.points, self._roads_source_id
            )
            fields = {
                "seq": seq,
                "cell": ref,
                "points_asked": points,
                "points_answered": len(answer.points),
                "no_road": sum(p is None for p in answer.points),
                "wait_s": round(self._clock() - sent_at, 3),
                "bridge_call_ms": round(answer.bridge_call_ms, 3),
            }
            if stored is None:
                self._roads_skipped.add(ref)
                self._trace.write("roads_answer", outcome="incomplete", **fields)
                return IngestOutcome.INCOMPLETE
            if self._road_network is not None:
                self._road_network.mark_stored()
            self._trace.write("roads_answer", outcome="stored", stored=stored, **fields)
            logger.info(
                "roads %s: %d road points stored, bridge %.2f ms",
                ref,
                stored,
                answer.bridge_call_ms,
            )
            change = self._road_throttle.observe(
                answer.bridge_call_ms, points, leaf_points
            )
            if change is not None:
                logger.info(
                    "road requests now %s (bridge %.2f ms, whole leaf ~%.2f ms)",
                    "leaf parts" if change.deep else "whole leaves",
                    change.bridge_call_ms,
                    change.leaf_projection_ms,
                )
                self._trace.write(
                    "throttle",
                    kind="roads",
                    deep=change.deep,
                    bridge_call_ms=round(change.bridge_call_ms, 3),
                    leaf_projection_ms=round(change.leaf_projection_ms, 3),
                    budget_ms=self._settings.road_throttle.budget_ms,
                )
            return IngestOutcome.STORED
        self._trace.write(
            "timeout",
            seq=seq,
            cell=ref,
            kind="roads",
            wait_s=round(self._clock() - sent_at, 3),
            latest_seq=latest_seq,
        )
        return None

    def _ensure_towns(self, theatre: str) -> None:
        """Fetch and store the theatre's `towns.lua` places once, unless
        the store has them already (`towns.has_named_places`)."""
        now = self._clock()
        if self._towns_done or now < self._towns_next_try:
            return
        self._towns_next_try = now + self._settings.towns_retry_s
        path = theatre_store_path(self._dir, theatre)
        try:
            if towns.has_named_places(path):
                self._towns_done = True
                return
        except sqlite3.Error as exc:
            logger.warning("towns: store %s unreadable: %s", path, exc)
            return
        text = self._client.towns_lua(theatre)
        if text is None:
            self._trace.write("towns", outcome="unavailable", theatre=theatre)
            return
        self._towns_done = True
        try:
            count = towns.store_towns(path, theatre, text)
        except (ValueError, sqlite3.Error) as exc:
            # A changed or foreign file: say so once, gather on without it.
            logger.error("towns: %s towns.lua not stored: %s", theatre, exc)
            self._trace.write(
                "towns", outcome="not_stored", theatre=theatre, error=str(exc)[:200]
            )
            return
        logger.info("towns: %d places stored for %s", count, theatre)
        self._trace.write("towns", outcome="stored", theatre=theatre, places=count)
        if self._settlements is not None:
            self._settlements.mark_stored()

    def _ensure_airbases(self, theatre: str) -> tuple[bool, IngestOutcome | None]:
        """Ask DCS for its airbases once per theatre session and store the
        theatre's own (`gather.airfields`); `(asked, outcome)`."""
        now = self._clock()
        if self._airbases_done or now < self._airbases_next_try:
            return False, None
        self._airbases_next_try = now + self._settings.towns_retry_s
        self._seq += 1
        seq = self._seq
        self._client.send_airbases(seq)
        sent_at = now
        deadline = sent_at + self._settings.answer_timeout_s
        while self._clock() < deadline:
            self._sleep(self._settings.answer_poll_s)
            answer = self._client.latest_airbases()
            if answer is None or answer.seq != seq:
                continue
            fields = {
                "seq": seq,
                "status": answer.status,
                "listed": len(answer.airbases),
                "bridge_call_ms": round(answer.bridge_call_ms, 3),
            }
            if answer.theatre != theatre:
                self._trace.write("airbases", outcome="theatre_mismatch", **fields)
                return True, None
            if answer.status == "failed":
                self._trace.write("airbases", outcome="failed", **fields)
                return True, None
            path = theatre_store_path(self._dir, theatre)
            try:
                counts = airfields.store_airbases(
                    path,
                    [
                        airfields.Airbase(n, c, float(x), float(z))
                        for n, c, x, z in answer.airbases
                    ],
                    [
                        airfields.Runway(
                            b, n, course, length, width, float(x), float(z)
                        )
                        for b, n, course, length, width, x, z in answer.runways
                    ],
                )
            except (sqlite3.Error, ValueError) as exc:
                logger.error("airbases: %s not stored: %s", theatre, exc)
                self._trace.write(
                    "airbases", outcome="not_stored", error=str(exc)[:200], **fields
                )
                return True, None
            self._airbases_done = True
            logger.info(
                "airbases: %d airfields, %d helipads, %d runways stored for %s",
                counts.airfields,
                counts.helipads,
                counts.runways,
                theatre,
            )
            self._trace.write(
                "airbases",
                outcome="stored",
                airfields=counts.airfields,
                helipads=counts.helipads,
                runways=counts.runways,
                dropped={str(k): v for k, v in sorted(counts.dropped.items())},
                **fields,
            )
            return True, IngestOutcome.STORED
        self._trace.write(
            "timeout",
            seq=seq,
            kind="airbases",
            wait_s=round(self._clock() - sent_at, 3),
        )
        return True, None

    def _ensure_beacons(self, theatre: str) -> None:
        """Fetch and store the theatre's `beacons.lua` navaids once, unless
        the store has navaids already (a theatre build)."""
        now = self._clock()
        if self._beacons_done or now < self._beacons_next_try:
            return
        self._beacons_next_try = now + self._settings.towns_retry_s
        path = theatre_store_path(self._dir, theatre)
        try:
            if airfields.has_navaids(path):
                self._beacons_done = True
                return
        except sqlite3.Error as exc:
            logger.warning("beacons: store %s unreadable: %s", path, exc)
            return
        text = self._client.beacons_lua(theatre)
        if text is None:
            self._trace.write("beacons", outcome="unavailable", theatre=theatre)
            return
        self._beacons_done = True
        try:
            count = airfields.store_navaids(path, theatre, text)
        except (ValueError, sqlite3.Error) as exc:
            # A changed or foreign file: say so once, gather on without it.
            logger.error("beacons: %s beacons.lua not stored: %s", theatre, exc)
            self._trace.write(
                "beacons", outcome="not_stored", theatre=theatre, error=str(exc)[:200]
            )
            return
        logger.info("beacons: %d navaids stored for %s", count, theatre)
        self._trace.write("beacons", outcome="stored", theatre=theatre, navaids=count)

    def _mark_empty(self, conn: sqlite3.Connection, ref: str, leaf: str) -> None:
        mark_empty_cell(conn, ref)
        self._trace.write("empty_cell", cell=ref, leaf=leaf)

    def _fits(self, ref: str, runs: list[Run], skipped: set[str]) -> bool:
        if len(runs) <= MAX_GATHER_RUNS and _points(runs) <= MAX_GATHER_POINTS:
            return True
        logger.error("cell %s too big for one request; skipped", ref)
        skipped.add(ref)
        self._trace.write("skip", cell=ref, reason="oversized", runs=len(runs))
        return False

    def _ask(
        self,
        conn: sqlite3.Connection,
        ref: str,
        leaf: str,
        runs: list[Run],
        leaf_points: int,
    ) -> IngestOutcome | None:
        self._seq += 1
        seq = self._seq
        points = _points(runs)
        self._client.send_gather(seq, runs)
        self._trace.write(
            "request", seq=seq, cell=ref, leaf=leaf, runs=len(runs), points=points
        )
        sent_at = self._clock()
        deadline = sent_at + self._settings.answer_timeout_s
        latest_seq: int | None = None
        while self._clock() < deadline:
            self._sleep(self._settings.answer_poll_s)
            answer = self._client.latest_gather()
            latest_seq = None if answer is None else answer.seq
            if answer is not None and answer.seq == seq:
                if answer.theatre != self._theatre:
                    logger.warning(
                        "cell %s: answer from theatre %r, store is %r; discarded",
                        ref,
                        answer.theatre,
                        self._theatre,
                    )
                    self._trace.write(
                        "discard",
                        seq=seq,
                        cell=ref,
                        reason="theatre_mismatch",
                        answer_theatre=None
                        if answer.theatre is None
                        else answer.theatre[:64],
                        store_theatre=self._theatre,
                    )
                    return None
                outcome = ingest_cell(
                    conn,
                    ref,
                    runs,
                    answer.heights_m,
                    answer.surface_types,
                    self._source_id,
                )
                if outcome is IngestOutcome.STORED and self._landform is not None:
                    self._landform.mark_stored(ref)
                if outcome is IngestOutcome.INCOMPLETE:
                    self._skipped.add(ref)
                    self._trace.write("skip", cell=ref, reason="incomplete")
                heights = [h for h in answer.heights_m if h is not None]
                self._trace.write(
                    "answer",
                    seq=seq,
                    cell=ref,
                    outcome=outcome.value,
                    wait_s=round(self._clock() - sent_at, 3),
                    bridge_call_ms=round(answer.bridge_call_ms, 3),
                    points_asked=points,
                    points_answered=len(answer.heights_m),
                    failed_heights=sum(h is None for h in answer.heights_m),
                    failed_surfaces=sum(v is None for v in answer.surface_types),
                    height_min_m=min(heights) if heights else None,
                    height_max_m=max(heights) if heights else None,
                )
                logger.info(
                    "cell %s: %s, %d points, bridge %.2f ms",
                    ref,
                    outcome.value,
                    len(answer.heights_m),
                    answer.bridge_call_ms,
                )
                change = self._throttle.observe(
                    answer.bridge_call_ms, points, leaf_points
                )
                if change is not None:
                    logger.info(
                        "requests now %s (bridge %.2f ms, whole leaf ~%.2f ms)",
                        "leaf parts" if change.deep else "whole leaves",
                        change.bridge_call_ms,
                        change.leaf_projection_ms,
                    )
                    self._trace.write(
                        "throttle",
                        deep=change.deep,
                        bridge_call_ms=round(change.bridge_call_ms, 3),
                        leaf_projection_ms=round(change.leaf_projection_ms, 3),
                        budget_ms=self._settings.throttle.budget_ms,
                    )
                return outcome
        logger.info(
            "cell %s: no answer in %.1f s", ref, self._settings.answer_timeout_s
        )
        self._trace.write(
            "timeout",
            seq=seq,
            cell=ref,
            wait_s=round(self._clock() - sent_at, 3),
            latest_seq=latest_seq,
        )
        return None

    def run_forever(self) -> None:
        while True:
            started = self._clock()
            try:
                self.step()
            except CollectorUnavailable as exc:
                logger.info("collector unavailable: %s", exc)
                self._trace.write(
                    "idle", reason="collector_unavailable", detail=str(exc)[:200]
                )
            remaining = self._settings.interval_s - (self._clock() - started)
            if remaining > 0:
                self._sleep(remaining)


def _points(runs: list[Run]) -> int:
    return sum(n for *_, n in runs)
