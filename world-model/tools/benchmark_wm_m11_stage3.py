#!/usr/bin/env python3
"""WM-M11 Stage 3's before/after measurement tool (Implementation Plan
step 4) -- times `query.search.find_place_by_name` and `query.describe.
describe_position` against a real store, so this stage's mechanism-
grounded estimate (low-single-digit ms for the `find_place_by_name`
prefilter, `world-model/ROADMAP/WM-M11.md` Stage 3) gets measured, not
merely argued (this stage's plan, Risks & Unknowns: "must not be reported
as done until measured"). Item 2, the resident cache this docstring once
also measured, was dropped 2026-12-08 (U3) -- see `plans/wm-m11-stage3/
plan.md` and `research/2026-12-07-wm-m11-stage3-benchmark.md`; this tool's
`describe_position` timing still exercises the remaining items (1 and 3).

**Run once on `main` (before this stage's commits) and once on this
feature branch (after), against the SAME `.sqlite` file, and diff the two
JSON reports.** This tool does not itself diff two code versions -- it
only measures whichever code is checked out when it runs.

**Must be run against a real full-theatre store (`syria-full.sqlite` or
similar) to say anything about this stage's actual gain.** A store that
size does not exist on every machine (this stage's plan, Risks &
Unknowns: "no `*-full.sqlite` store exists on this machine"); against a
small test-fixture store, the numbers below are only a smoke check that
the tool runs end-to-end, not evidence of the 101x/prefilter claims.

    .venv/bin/python tools/benchmark_wm_m11_stage3.py <db_path> \\
        [--needles NEEDLE,NEEDLE,...] [--kinds KIND,KIND,...] \\
        [--positions X,Z;X,Z;...] [--iterations N]

`<db_path>` is opened read-only (`file:...?mode=ro`) -- this tool never
writes to a store. `--needles` defaults to a mix of ASCII and
diacritic-bearing text; `--positions` defaults to the built region's
centre plus two offset points derived from its own half-extent, so a run
against any store needs no store-specific knowledge to produce a result,
though a real comparison should pass real place names and positions for
the theatre being measured.
"""

import argparse
import json
import math
import sqlite3
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TypeVar

_WORLD_MODEL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_WORLD_MODEL_ROOT / "src"))
sys.path.insert(0, str(_WORLD_MODEL_ROOT.parent / "dcs-coords" / "src"))

from query.describe import PositionDescription, describe_position
from query.search import PlaceMatch, find_place_by_name
from store.reader import load_only_region

_DEFAULT_NEEDLES = ["dam", "airport", "gumusler"]
_DEFAULT_ITERATIONS = 20

T = TypeVar("T")


@dataclass(frozen=True)
class NeedleTiming:
    needle: str
    n_matches: int
    mean_ms: float


@dataclass(frozen=True)
class PositionTiming:
    x: float
    z: float
    mean_ms: float


@dataclass(frozen=True)
class BenchmarkReport:
    db_path: str
    iterations: int
    theatre: str | None
    find_place_by_name: list[NeedleTiming]
    describe_position: list[PositionTiming]


def _time_mean_ms(fn: Callable[[], T], iterations: int) -> tuple[float, T]:
    """Run `fn()` `iterations` times, return `(mean_ms, last_result)` --
    the last call's result is returned so a caller can report e.g. a match
    count without a second call."""
    start = time.monotonic()
    result: T | None = None
    for _ in range(iterations):
        result = fn()
    elapsed_ms = (time.monotonic() - start) * 1000.0
    assert result is not None or iterations == 0
    return elapsed_ms / max(iterations, 1), result  # type: ignore[return-value]


def _default_positions(conn: sqlite3.Connection) -> list[tuple[float, float]]:
    """The built region's centre plus two offset points derived from its
    own half-extent -- works against any store without needing to know
    real place names/positions for the theatre being measured."""
    region = load_only_region(conn)
    if region is None:
        return [(0.0, 0.0)]
    cx, cz = region.centre_x, region.centre_z
    half_x, half_z = region.half_extent_x_m, region.half_extent_z_m
    return [
        (cx, cz),
        (cx - half_x * 0.5, cz - half_z * 0.5),
        (cx + half_x * 0.5, cz + half_z * 0.5),
    ]


def _parse_positions(text: str) -> list[tuple[float, float]]:
    positions = []
    for pair in text.split(";"):
        x_str, z_str = pair.split(",")
        x, z = float(x_str), float(z_str)
        if not (math.isfinite(x) and math.isfinite(z)):
            raise ValueError(f"--positions entry {pair!r} is not finite")
        positions.append((x, z))
    return positions


def run_benchmark(
    conn: sqlite3.Connection,
    db_path: str,
    needles: list[str],
    kinds: list[str] | None,
    positions: list[tuple[float, float]] | None,
    iterations: int,
) -> BenchmarkReport:
    region = load_only_region(conn)
    theatre = region.theatre if region is not None else None

    needle_timings = []
    for needle in needles:

        def _run_search(n: str = needle) -> list[PlaceMatch]:
            return find_place_by_name(conn, n, kinds)

        mean_ms, matches = _time_mean_ms(_run_search, iterations)
        needle_timings.append(
            NeedleTiming(needle=needle, n_matches=len(matches), mean_ms=mean_ms)
        )

    position_timings = []
    if theatre is not None:
        resolved_positions = (
            positions if positions is not None else _default_positions(conn)
        )
        for x, z in resolved_positions:

            def _run_describe(
                px: float = x, pz: float = z, t: str = theatre
            ) -> PositionDescription:
                return describe_position(conn, t, px, pz)

            mean_ms, _ = _time_mean_ms(_run_describe, iterations)
            position_timings.append(PositionTiming(x=x, z=z, mean_ms=mean_ms))

    return BenchmarkReport(
        db_path=db_path,
        iterations=iterations,
        theatre=theatre,
        find_place_by_name=needle_timings,
        describe_position=position_timings,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db_path", type=Path)
    parser.add_argument("--needles", default=",".join(_DEFAULT_NEEDLES))
    parser.add_argument("--kinds", default=None)
    parser.add_argument("--positions", default=None)
    parser.add_argument("--iterations", type=int, default=_DEFAULT_ITERATIONS)
    args = parser.parse_args()

    kinds = args.kinds.split(",") if args.kinds else None
    needles = [n for n in args.needles.split(",") if n]
    positions = _parse_positions(args.positions) if args.positions else None

    conn = sqlite3.connect(f"file:{args.db_path}?mode=ro", uri=True)
    try:
        report = run_benchmark(
            conn, str(args.db_path), needles, kinds, positions, args.iterations
        )
    finally:
        conn.close()

    print(json.dumps(asdict(report), indent=2))


if __name__ == "__main__":
    main()
