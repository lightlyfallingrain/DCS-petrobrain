"""World data gathering wire (WM-M12, `plans/wm-m12/plan.md`).

world-model asks the LOS Hook for raw `land.getHeight` and
`land.getSurfaceType` on runs of 100 m lattice points; the collector relays
the request and keeps the latest answer.

Request (`POST /command/gather`, relayed as the Hook's `gather` op):
`{"seq": n, "runs": [[ix, iz0, n], ...]}`, lattice indices. A run is `n`
points at `x = ix * 100`, `z = (iz0 + k) * 100` for `k` in `0..n-1`. The
bounds below match the Hook's own `MAX_GATHER_*` constants exactly; the
Hook checks them again.

Answer (Hook -> collector, its own datagram on the LOS port):
`{"gather": "<seq>|<theatre>|<h>,<s>;...", "bridge_call_ms": <float>}`,
one token per point in request order. An empty height or surface field is
a failed or non-finite engine answer, kept as missing, never guessed.
`<theatre>` is the running mission's `env.mission.theatre`, read in the
same call as the heights (empty when unreadable): the caller stores an
answer only for the theatre it planned the request in.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

MAX_GATHER_RUNS = 32
MAX_GATHER_POINTS = 256
GATHER_INDEX_ABS_MAX = 20_000
GATHER_SEQ_MAX = 2_147_483_647

Run = tuple[int, int, int]

#: What the Hook leaves of `env.mission.theatre`.
_THEATRE_RE = re.compile(r"[A-Za-z0-9_]{0,64}")


class GatherRequestError(ValueError):
    """A `gather` request that breaks the shape or bounds above."""


class GatherParseError(ValueError):
    """A malformed `gather` answer string."""


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_gather_request(data: object) -> tuple[int, list[Run]]:
    """Return `(seq, runs)` from a decoded request body, or raise
    `GatherRequestError` naming the first broken rule."""
    if not isinstance(data, dict):
        raise GatherRequestError("body must be a JSON object")
    seq = data.get("seq")
    if (
        not isinstance(seq, int)
        or isinstance(seq, bool)
        or not 0 <= seq <= GATHER_SEQ_MAX
    ):
        raise GatherRequestError(
            f"'seq' must be an integer in [0, {GATHER_SEQ_MAX}], got {seq!r}"
        )
    runs_raw = data.get("runs")
    if not isinstance(runs_raw, list) or not 1 <= len(runs_raw) <= MAX_GATHER_RUNS:
        raise GatherRequestError(
            f"'runs' must be a list of 1 to {MAX_GATHER_RUNS} [ix, iz0, n] runs"
        )
    runs: list[Run] = []
    total = 0
    for run in runs_raw:
        if (
            not isinstance(run, list)
            or len(run) != 3
            or not all(_is_int(v) for v in run)
            or not all(-GATHER_INDEX_ABS_MAX <= v <= GATHER_INDEX_ABS_MAX for v in run)
            or run[2] < 1
        ):
            raise GatherRequestError(
                "each run must be [ix, iz0, n] integers with |value| <= "
                f"{GATHER_INDEX_ABS_MAX} and n >= 1, got {run!r}"
            )
        total += run[2]
        runs.append((run[0], run[1], run[2]))
    if total > MAX_GATHER_POINTS:
        raise GatherRequestError(
            f"runs hold {total} points, more than {MAX_GATHER_POINTS}"
        )
    return seq, runs


@dataclass(frozen=True, slots=True)
class GatherAnswer:
    """One served `gather` request: per point, in request order, the
    terrain height in metres and the `land.SurfaceType` code, each `None`
    where the engine gave no usable answer."""

    seq: int
    #: The mission's theatre when the heights were read; `None` when the
    #: Hook could not read it.
    theatre: str | None
    heights_m: tuple[float | None, ...]
    surface_types: tuple[int | None, ...]
    bridge_call_ms: float
    received_wall_clock_s: float

    @staticmethod
    def from_wire(
        raw: str, *, bridge_call_ms: float, received_wall_clock_s: float
    ) -> GatherAnswer:
        """Parse `"<seq>|<theatre>|<h>,<s>;..."`. Raises `GatherParseError`
        when malformed; the receiver drops such an answer whole."""
        seq_str, sep, rest = raw.partition("|")
        theatre, sep2, body = rest.partition("|")
        if not sep or not sep2:
            raise GatherParseError(f"gather answer needs two '|': {raw[:80]!r}")
        if _THEATRE_RE.fullmatch(theatre) is None:
            raise GatherParseError(f"bad gather theatre {theatre[:80]!r}")
        try:
            seq = int(seq_str)
        except ValueError as exc:
            raise GatherParseError(
                f"gather seq must be an integer: {seq_str!r}"
            ) from exc
        tokens = body.split(";") if body else []
        if len(tokens) > MAX_GATHER_POINTS:
            raise GatherParseError(f"gather answer has {len(tokens)} points")
        heights: list[float | None] = []
        surfaces: list[int | None] = []
        for token in tokens:
            height_str, comma, surface_str = token.partition(",")
            if not comma:
                raise GatherParseError(f"gather token needs 'h,s': {token!r}")
            try:
                height = float(height_str) if height_str else None
                surface = int(surface_str) if surface_str else None
            except ValueError as exc:
                raise GatherParseError(f"bad gather token {token!r}") from exc
            if height is not None and not math.isfinite(height):
                height = None
            heights.append(height)
            surfaces.append(surface)
        return GatherAnswer(
            seq=seq,
            theatre=theatre or None,
            heights_m=tuple(heights),
            surface_types=tuple(surfaces),
            bridge_call_ms=bridge_call_ms,
            received_wall_clock_s=received_wall_clock_s,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "theatre": self.theatre,
            "heights_m": list(self.heights_m),
            "surface_types": list(self.surface_types),
            "bridge_call_ms": self.bridge_call_ms,
            "received_wall_clock_s": self.received_wall_clock_s,
        }
