"""The gather loop: one cell per step, at most one request in flight.

Each step reads theatre and ownship from the collector, recomputes the
queue (`planner.plan_queue`), sends the head cell's lattice runs, waits for
the answer with the same `seq`, and stores it. No answer within
`answer_timeout_s` (DCS paused, stopped, or the Hook not deployed) stores
nothing; the cell stays queued.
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

from .client import CollectorClient, CollectorUnavailable
from .ingest import IngestOutcome, ingest_cell, mark_empty_cell
from .lattice import cell_runs
from .planner import LeafIndex, PlannerSettings, lead_point, plan_queue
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
    #: Provisional, to be retuned from the P1 probe flight.
    interval_s: float = 1.0
    answer_timeout_s: float = 3.0
    answer_poll_s: float = 0.1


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
        self._theatre: str | None = None
        self._conn: sqlite3.Connection | None = None
        self._index: LeafIndex | None = None
        self._source_id: int | None = None
        #: Cells left out for the rest of this session: oversized (a wrong
        #: leaf depth) or answered with a failed point. Either would
        #: otherwise stay at the head of the queue and stall it; a later
        #: session asks again.
        self._skipped: set[str] = set()

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _use_theatre(self, theatre: str) -> None:
        if theatre == self._theatre:
            return
        self.close()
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
        self._conn = conn
        self._theatre = theatre
        self._index = LeafIndex(theatre, self._settings.planner.leaf_depth)
        self._skipped = set()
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
        for ref in queue:
            runs = cell_runs(theatre, ref)
            if not runs:
                mark_empty_cell(conn, ref)
                self._trace.write("empty_cell", cell=ref)
                empties += 1
                if empties >= _MAX_EMPTY_PER_STEP:
                    return IngestOutcome.EMPTY_CELL
                continue
            if (
                len(runs) > MAX_GATHER_RUNS
                or sum(n for *_, n in runs) > MAX_GATHER_POINTS
            ):
                logger.error("cell %s too big for one request; skipped", ref)
                self._skipped.add(ref)
                self._trace.write("skip", cell=ref, reason="oversized", runs=len(runs))
                continue
            return self._ask(conn, ref, runs)
        if not empties:
            self._trace.write("idle", reason="queue_empty")
        return IngestOutcome.EMPTY_CELL if empties else None

    def _ask(
        self, conn: sqlite3.Connection, ref: str, runs: list[tuple[int, int, int]]
    ) -> IngestOutcome | None:
        self._seq += 1
        seq = self._seq
        points = sum(n for *_, n in runs)
        self._client.send_gather(seq, runs)
        self._trace.write("request", seq=seq, cell=ref, runs=len(runs), points=points)
        sent_at = self._clock()
        deadline = sent_at + self._settings.answer_timeout_s
        latest_seq: int | None = None
        while self._clock() < deadline:
            self._sleep(self._settings.answer_poll_s)
            answer = self._client.latest_gather()
            latest_seq = None if answer is None else answer.seq
            if answer is not None and answer.seq == seq:
                outcome = ingest_cell(
                    conn,
                    ref,
                    runs,
                    answer.heights_m,
                    answer.surface_types,
                    self._source_id,
                )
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
