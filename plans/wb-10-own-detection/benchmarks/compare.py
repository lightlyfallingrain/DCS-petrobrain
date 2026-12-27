"""Offline WB-10 comparison. Run with the body-layer Python from the repo root.

Passes share clear, level conditions, one-second samples and true ranges.
Petrovich uses the unaided free-scan source in every-poll mode. CPU timings
include decoding and belief upkeep, but exclude fixture creation and result
collection. The three-observer case repeats the same geometry independently
to avoid changing the workload between implementations.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sqlite3
import statistics
import sys
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, cast

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [
    str(ROOT / project / "src")
    for project in ("body-layer", "world-model", "dcs-coords")
]

from aircraft_client import AircraftLayerClient
from belief.contacts import ContactStore
from dcs_coords import dcs_to_wgs84
from perception.gaze import SCAN_CYCLE_PERIOD_S
from perception.naked_eye_source import NakedEyePerceptionSource
from perception.source import Observation, OwnshipState

THEATRE = "Syria"
TARGET_ID = 1
OBSERVER_ID = 0
TYPES = ("T-72B", "BTR-80")
PASS_RANGES_M = range(6000, 499, -100)


class Source(Protocol):
    def object_ids_for(self, observation_ids: list[str]) -> frozenset[int]: ...


class ClearAircraft:
    """Supply prebuilt wire snapshots with current clear LOS and no emitters."""

    def __init__(self) -> None:
        self.world: dict[str, Any] = {}
        self.los: dict[str, Any] = {}

    def get_world_objects_latest(self) -> dict[str, Any]:
        return self.world

    def get_line_of_sight_latest(self) -> dict[str, Any]:
        return self.los

    def get_unit_velocity_latest(self) -> None:
        return None

    def get_firing_latest(self) -> None:
        return None


@dataclass(frozen=True)
class Frame:
    ownship: OwnshipState
    range_m: int
    world: dict[str, Any]
    los: dict[str, Any]


def unit(object_id: int, kind: str, x: float, z: float) -> dict[str, Any]:
    lat, lon = dcs_to_wgs84(THEATRE, x, z)
    return {
        "object_id": object_id,
        "unit_name": f"unit_{object_id}",
        "object_type": kind,
        "lat_deg": lat,
        "lon_deg": lon,
        "altitude_m": 500.0,
        "heading_true_rad": 0.0,
        "coalition": 1,
        "category": 2,
        "subcategory": 0,
        "is_ownship": False,
    }


def frames(kind: str, azimuth: int, seed: int, count: int) -> list[Frame]:
    """Build a straight, closing pass with a fixed heading-relative angle."""
    scene_rng = random.Random(seed)
    dx = math.cos(math.radians(azimuth))
    dz = math.sin(math.radians(azimuth))
    # Phase varies both within and between Petrovich's scan legs.
    start = 100.0 + scene_rng.randrange(int(SCAN_CYCLE_PERIOD_S))
    objects = [unit(TARGET_ID, kind, 0.0, 0.0)]
    for index in range(1, count):
        x = scene_rng.uniform(-1500.0, 2500.0)
        z = scene_rng.uniform(-3000.0, 3000.0)
        objects.append(unit(index + 1, TYPES[index % len(TYPES)], x, z))
    verdicts = {
        obj["unit_name"]: {"building_clear": True, "terrain_clear": True}
        for obj in objects
    }
    return [
        Frame(
            OwnshipState(
                t_sim=start + step,
                x=-distance * dx,
                z=-distance * dz,
                alt_m=550.0,
                heading_true_deg=0.0,
            ),
            distance,
            {"objects": objects, "dcs_model_time_s": start + step},
            {"verdicts": verdicts, "dcs_model_time_s": start + step},
        )
        for step, distance in enumerate(PASS_RANGES_M)
    ]


def sees_target(source: Source, observations: list[Observation]) -> bool:
    return bool(observations) and TARGET_ID in source.object_ids_for(
        [observation.id for observation in observations]
    )


def run(
    model: str,
    snapshots: list[Frame],
    observers: int,
    seed: int,
    *,
    measure: bool,
) -> tuple[float, tuple[int, int] | None]:
    first = None
    stores = [ContactStore() for _ in range(observers)]
    with closing(sqlite3.connect(":memory:")) as conn:
        if model == "petrovich":
            aircraft = ClearAircraft()
            sources = [
                NakedEyePerceptionSource(
                    cast(AircraftLayerClient, aircraft),
                    THEATRE,
                    conn,
                    emit_mode="every_poll",
                )
                for _ in stores
            ]

            def petrovich_dispatch(
                frame: Frame,
            ) -> list[tuple[Source, list[Observation]]]:
                aircraft.world = frame.world
                aircraft.los = frame.los
                return [
                    (source, source.poll(frame.ownship.t_sim, frame.ownship))
                    for source in sources
                ]

            dispatch = petrovich_dispatch
        else:
            from perception.wingman_source import WingmanPerception
            from wingbrain.manager import _decode_candidates

            wingmen = [
                WingmanPerception(random.Random(seed * observers + index))
                for index in range(observers)
            ]

            def wingman_dispatch(
                frame: Frame,
            ) -> list[tuple[Source, list[Observation]]]:
                candidates = _decode_candidates(frame.world, THEATRE)
                return [
                    (
                        source,
                        source.scan(
                            frame.ownship, OBSERVER_ID, candidates, time.time()
                        ),
                    )
                    for source in wingmen
                ]

            dispatch = wingman_dispatch

        start = time.process_time()
        for step, frame in enumerate(snapshots):
            now = frame.ownship.t_sim
            for store, (source, observations) in zip(
                stores, dispatch(frame), strict=True
            ):
                if observations or model == "petrovich":
                    store.ingest(observations, now)
                ownship = frame.ownship if model == "petrovich" else None
                store.tick(now, ownship=ownship)
                if not measure and first is None and sees_target(source, observations):
                    first = step, frame.range_m
        cpu_ms = (time.process_time() - start) * 1000
    return cpu_ms, first


def percentiles(values: list[int]) -> list[float]:
    if len(values) < 2:
        return [float(values[0])] * 3 if values else []
    cuts = statistics.quantiles(values, n=10, method="inclusive")
    return [cuts[0], cuts[4], cuts[8]]


def detection_summary(
    model: str, kind: str, azimuth: int, trials: int
) -> dict[str, Any]:
    hits = [
        hit
        for seed in range(trials)
        if (
            hit := run(model, frames(kind, azimuth, seed, 1), 1, seed, measure=False)[1]
        )
        is not None
    ]
    return {
        "model": model,
        "airframe_relative_azimuth_deg": azimuth,
        "target_type": kind,
        "trials": trials,
        "misses": trials - len(hits),
        "first_sample_detections": sum(step == 0 for step, _ in hits),
        "first_detection_elapsed_s_p10_p50_p90": percentiles(
            [step for step, _ in hits]
        ),
        "first_detection_horizontal_m_p10_p50_p90": percentiles(
            [distance for _, distance in hits]
        ),
    }


def cpu_summary(models: tuple[str, ...], repeats: int) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for count in (12, 72):
        snapshots = frames(TYPES[0], 15, 852, count)
        for observers in (1, 3):
            timings = {model: [] for model in models}
            for repeat in range(repeats):
                order = models if repeat % 2 == 0 else models[::-1]
                for model in order:
                    elapsed, _ = run(model, snapshots, observers, repeat, measure=True)
                    timings[model].append(elapsed / len(snapshots))
            medians = {
                model: statistics.median(values) for model, values in timings.items()
            }
            row: dict[str, Any] = {
                "candidates": count,
                "observers": observers,
                "repeats": repeats,
                "median_process_cpu_ms_per_sample": medians,
            }
            if len(models) == 2:
                row["wingman_fraction_of_petrovich_cpu"] = (
                    medians["wingman"] / medians["petrovich"]
                )
            results.append(row)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-only", action="store_true")
    parser.add_argument("--trials", type=int, default=32)
    parser.add_argument("--cpu-repeats", type=int, default=5)
    args = parser.parse_args()
    if args.trials < 1 or args.cpu_repeats < 1:
        parser.error("trial and CPU repeat counts must be positive")
    models = ("petrovich",) if args.baseline_only else ("petrovich", "wingman")
    result = {
        "pass_start_m": PASS_RANGES_M[0],
        "pass_end_m": PASS_RANGES_M[-1],
        "sample_interval_s": 1,
        "detection": [
            detection_summary(model, kind, azimuth, args.trials)
            for azimuth in (0, 30)
            for kind in TYPES
            for model in models
        ],
        "cpu": cpu_summary(models, args.cpu_repeats),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
