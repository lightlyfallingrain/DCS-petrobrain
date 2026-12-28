"""Turn gathered heights into ridge/valley rows of the theatre store.

The theatre store (`<theatre>-full.sqlite`, what body-layer and the API
query) is derived from the probe store, so it is written in place here and
can be deleted at any time: it is created again when missing and refilled
cell by cell from the probe store. Each processing cell's rows are replaced
whole (`store.writer.replace_features_by_ref_prefix`); a cell whose window
was complete is recorded final in the store's `meta` and not processed
again.

A cell needs processing when a height in its window was stored; at start
every cell holding gathered heights does, so a replaced store refills. One
cell per pass, nearest the aircraft first.
"""

import datetime
import functools
import logging
import math
import sqlite3
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import numpy as np

from build.region import REGIONS
from dcs_coords.snail import (
    canonical_snail_ref,
    dcs_to_snail,
    parse_snail,
    snail_to_dcs,
)
from probe_store.reader import load_grid_window, queried_cells_with_data
from probe_store.schema import PROBE_SPACING_M
from store.models import Region, Source, StoredFeature
from store.schema import check_schema_version
from store.writer import (
    create_store_if_missing,
    insert_source,
    replace_features_by_ref_prefix,
)

from .landform import LANDFORM_VERSION, LandformSettings, window_extent, window_lines
from .lattice import cell_index_bounds, cell_mask
from .trace import GatherTrace

logger = logging.getLogger(__name__)

SOURCE_NAME = "in-flight gather, derived (WM-M13 ridges and valleys)"
_FINAL_KEY = "landform_final:"
#: Spacing of the points sampled to find the cells whose window holds a
#: stored cell; well under the 11.1 km processing cell.
_NEIGHBOUR_STEP_M = 1000.0


def theatre_store_path(world_model_dir: Path, theatre: str) -> Path:
    return world_model_dir / f"{theatre.lower()}-full.sqlite"


def ensure_theatre_store(world_model_dir: Path, theatre: str) -> bool:
    """Create the theatre's store, empty but for its region row, unless it
    exists. False also when the theatre has no registered full region."""
    definition = REGIONS.get(f"{theatre.lower()}-full")
    if definition is None or definition.theatre != theatre:
        return False
    created = create_store_if_missing(
        theatre_store_path(world_model_dir, theatre),
        Region(
            name=definition.name,
            theatre=definition.theatre,
            centre_x=definition.centre_x,
            centre_z=definition.centre_z,
            half_extent_x_m=definition.half_extent_x_m,
            half_extent_z_m=definition.half_extent_z_m,
            built_at=datetime.datetime.now(datetime.UTC).isoformat(),
        ),
    )
    if created:
        logger.info("created world-model store for %s", theatre)
    return created


def parent_cell(ref: str, depth: int) -> str | None:
    """`ref`'s ancestor at `depth`, or None when `ref` is shallower."""
    zone_band, square, digits = parse_snail(ref)
    if len(digits) < depth:
        return None
    return canonical_snail_ref(
        f"{zone_band} {square} " + "-".join(map(str, digits[:depth]))
    )


class LandformProcessor:
    def __init__(
        self,
        theatre: str,
        probe_conn: sqlite3.Connection,
        world_model_dir: Path,
        settings: LandformSettings,
        clock: Callable[[], float] = time.monotonic,
        trace: GatherTrace | None = None,
    ) -> None:
        self._theatre = theatre
        self._probe = probe_conn
        self._dir = world_model_dir
        self._settings = settings
        self._clock = clock
        self._trace = trace if trace is not None else GatherTrace(None)
        self._last_pass = -math.inf
        self._dirty: set[str] = set()
        for ref in queried_cells_with_data(probe_conn, "elevation"):
            parent = parent_cell(ref, settings.cell_depth)
            if parent is not None:
                self._dirty.add(parent)
        self._bounds = functools.lru_cache(maxsize=4096)(self._cell_bounds)
        self._centre = functools.lru_cache(maxsize=4096)(self._cell_centre)

    @property
    def dirty(self) -> frozenset[str]:
        return frozenset(self._dirty)

    def _cell_bounds(self, ref: str) -> tuple[int, int, int, int]:
        return cell_index_bounds(self._theatre, ref)

    def _cell_centre(self, ref: str) -> tuple[float, float]:
        return snail_to_dcs(self._theatre, ref)

    def mark_stored(self, ref: str) -> None:
        """Heights of cell `ref` were stored: every processing cell whose
        window holds one of them needs processing."""
        ix_min, ix_max, iz_min, iz_max = self._bounds(ref)
        reach = self._reach_cells()
        lo_x, hi_x = (
            (ix_min - reach) * PROBE_SPACING_M,
            (ix_max + reach) * PROBE_SPACING_M,
        )
        lo_z, hi_z = (
            (iz_min - reach) * PROBE_SPACING_M,
            (iz_max + reach) * PROBE_SPACING_M,
        )
        depth = self._settings.cell_depth
        candidates: set[str] = set()
        for x in _steps(lo_x, hi_x, _NEIGHBOUR_STEP_M):
            for z in _steps(lo_z, hi_z, _NEIGHBOUR_STEP_M):
                try:
                    candidates.add(
                        canonical_snail_ref(dcs_to_snail(self._theatre, x, z, depth))
                    )
                except ValueError:
                    continue
        for cell in candidates:
            c_ix_min, c_ix_max, c_iz_min, c_iz_max = self._bounds(cell)
            if (
                c_ix_min - reach <= ix_max
                and c_ix_max + reach >= ix_min
                and c_iz_min - reach <= iz_max
                and c_iz_max + reach >= iz_min
            ):
                self._dirty.add(cell)

    def _reach_cells(self) -> int:
        return self._settings.margin_cells + math.ceil(
            self._settings.pad_m / PROBE_SPACING_M
        )

    def maybe_pass(self, x: float | None, z: float | None) -> str | None:
        """Process the dirty cell nearest `(x, z)` if a pass is due; the
        cell processed, or None."""
        if not self._dirty:
            return None
        now = self._clock()
        if now - self._last_pass < self._settings.pass_interval_s:
            return None
        self._last_pass = now
        # Cells already final cost no pass: after a restart most are.
        while self._dirty:
            if x is None or z is None:
                cell = min(self._dirty)
            else:
                cell = min(
                    self._dirty,
                    key=lambda c: math.dist((x, z), self._centre(c)),
                )
            self._dirty.discard(cell)
            if self.process(cell):
                return cell
        return None

    def process(self, cell: str) -> bool:
        """Process `cell`; False when it was final already, so no work."""
        started = time.perf_counter()
        path = theatre_store_path(self._dir, self._theatre)
        try:
            ensure_theatre_store(self._dir, self._theatre)
            store = sqlite3.connect(f"file:{path}?mode=rw", uri=True)
        except (sqlite3.Error, OSError) as exc:
            logger.warning("landform %s: store %s unavailable: %s", cell, path, exc)
            self._trace.write("landform", cell=cell, outcome="no_store")
            return True
        try:
            check_schema_version(store)
            if _is_final(store, cell):
                return False
            ix_min, ix_max, iz_min, iz_max = self._bounds(cell)
            ix0, iz0, n_rows, n_cols = window_extent(
                ix_min, ix_max, iz_min, iz_max, PROBE_SPACING_M, self._settings
            )
            dem = load_grid_window(self._probe, "elevation", ix0, iz0, n_rows, n_cols)
            core = cell_mask(self._theatre, cell, ix0, iz0, n_rows, n_cols)
            result = window_lines(
                dem,
                core,
                ix0 * PROBE_SPACING_M,
                iz0 * PROBE_SPACING_M,
                PROBE_SPACING_M,
                self._settings,
            )
            if result is None:
                self._trace.write(
                    "landform",
                    cell=cell,
                    outcome="waiting",
                    gathered=round(float(np.mean(~np.isnan(dem))), 3),
                )
                return True
            source_id = _source_id(store)
            prefix = f"{cell}/"
            features = [
                _for_cell(feature, cell, prefix, source_id)
                for feature in result.features
            ]
            replace_features_by_ref_prefix(store, source_id, prefix, features)
            if result.final:
                store.execute(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                    (_FINAL_KEY + cell, str(LANDFORM_VERSION)),
                )
                store.commit()
            provisional = sum(1 for f in features if f.tags.get("provisional"))
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            logger.info(
                "landform %s: %d lines (%d provisional)%s, %.0f ms",
                cell,
                len(features),
                provisional,
                ", final" if result.final else "",
                elapsed_ms,
            )
            self._trace.write(
                "landform",
                cell=cell,
                outcome="stored",
                ridges=sum(1 for f in features if f.kind == "ridge"),
                valleys=sum(1 for f in features if f.kind == "valley"),
                provisional=provisional,
                final=result.final,
                ms=round(elapsed_ms, 1),
            )
        except (sqlite3.Error, ValueError) as exc:
            logger.warning("landform %s: store %s not written: %s", cell, path, exc)
            self._trace.write("landform", cell=cell, outcome="store_error")
        finally:
            store.close()
        return True


def _steps(lo: float, hi: float, step: float) -> list[float]:
    count = max(1, math.ceil((hi - lo) / step))
    return [lo + (hi - lo) * k / count for k in range(count + 1)]


def _is_final(store: sqlite3.Connection, cell: str) -> bool:
    row = store.execute(
        "SELECT value FROM meta WHERE key = ?", (_FINAL_KEY + cell,)
    ).fetchone()
    return row is not None and row[0] == str(LANDFORM_VERSION)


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
            notes="derived from the theatre's probe store",
        ),
    )


def _for_cell(
    feature: StoredFeature, cell: str, prefix: str, source_id: int
) -> StoredFeature:
    return replace(
        feature,
        source_id=source_id,
        source_ref=prefix + (feature.source_ref or ""),
        tags={**feature.tags, "snail_cell": cell},
    )
