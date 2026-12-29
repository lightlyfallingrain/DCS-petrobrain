"""`python -m gather --collector http://<host>:<port> --world-model-dir <dir>`:
gathers terrain height and surface type from the running DCS mission into
`<dir>/<theatre>-full-probe.sqlite` (WM-M12), and derives ridge/valley lines
from them into `<dir>/<theatre>-full.sqlite`, created when missing (WM-M13);
searches scenery and derives settlements, named from `towns.lua` (WM-M14);
snaps lattice points to roads and chains them into lines, and stores
airfields, runways and navaids from DCS (WM-M15)."""

import argparse
import logging
from pathlib import Path

from dcs_coords.projections import THEATRE_PROJECTIONS

from .client import CollectorClient
from .planner import PlannerSettings
from .processing import ensure_theatre_store
from .runner import Gatherer, GatherSettings
from .throttle import ThrottleSettings
from .trace import GatherTrace


def main() -> None:
    parser = argparse.ArgumentParser(description="World-model in-flight gathering")
    parser.add_argument(
        "--collector", required=True, help="aircraft-layer API base URL"
    )
    parser.add_argument("--world-model-dir", type=Path, required=True)
    parser.add_argument(
        "--interval-s",
        type=float,
        default=GatherSettings.interval_s,
        help="seconds between requests (default: the LOS Hook's floor)",
    )
    parser.add_argument(
        "--radius-km",
        type=float,
        default=PlannerSettings.radius_m / 1000.0,
        help="cells farther than this drop out of the queue",
    )
    parser.add_argument(
        "--frame-budget-ms",
        type=float,
        default=ThrottleSettings.budget_ms,
        help="DCS time one request may take before requests shrink (P1 retunes)",
    )
    parser.add_argument(
        "--no-scenery",
        action="store_true",
        help="gather heights only, no scenery search (WM-M14 settlements)",
    )
    parser.add_argument(
        "--no-roads",
        action="store_true",
        help="no road snapping (WM-M15 roads)",
    )
    parser.add_argument(
        "--gather-log",
        type=Path,
        default=None,
        help="JSONL trace of every gather step (gather.trace); off when omitted",
    )
    args = parser.parse_args()
    if not 0.25 <= args.interval_s <= 60.0:
        parser.error("--interval-s must be within 0.25-60 s")
    if not 2.0 <= args.radius_km <= 60.0:
        parser.error("--radius-km must be within 2-60 km")
    if not 0.5 <= args.frame_budget_ms <= 20.0:
        parser.error("--frame-budget-ms must be within 0.5-20 ms")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    settings = GatherSettings(
        planner=PlannerSettings(radius_m=args.radius_km * 1000.0),
        throttle=ThrottleSettings(budget_ms=args.frame_budget_ms),
        road_throttle=ThrottleSettings(budget_ms=args.frame_budget_ms),
        interval_s=args.interval_s,
        scenery=not args.no_scenery,
        roads=not args.no_roads,
    )
    try:
        trace = GatherTrace(args.gather_log)
    except OSError as exc:
        parser.error(f"--gather-log: {exc}")
    # body-layer refuses commands when the theatre's store is missing at
    # mission start, so every theatre's store exists before any mission.
    for theatre in THEATRE_PROJECTIONS:
        ensure_theatre_store(args.world_model_dir, theatre)
    gatherer = Gatherer(
        CollectorClient(args.collector), args.world_model_dir, settings, trace=trace
    )
    try:
        gatherer.run_forever()
    except KeyboardInterrupt:
        pass
    finally:
        gatherer.close()
        trace.close()


if __name__ == "__main__":
    main()
