"""The aircraft-layer collector API as the gatherer uses it: theatre,
ownship, and the `gather` request/answer pair (`aircraft-layer/src/schema/
gather.py` owns the wire)."""

import json
import math
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, TypeGuard

from .lattice import Run


class CollectorUnavailable(Exception):
    """The collector did not answer, or answered something unusable."""


@dataclass(frozen=True)
class Ownship:
    x: float
    z: float
    heading_rad: float
    #: True airspeed; 0 when the sample has none (a cold start reads ~0).
    speed_mps: float = 0.0


@dataclass(frozen=True)
class GatherAnswer:
    seq: int
    #: The mission's theatre when DCS read the heights; `None` when unread.
    theatre: str | None
    heights_m: list[float | None]
    surface_types: list[int | None]
    bridge_call_ms: float


class CollectorClient:
    def __init__(self, base_url: str, timeout_s: float = 2.0) -> None:
        self._base = base_url.rstrip("/")
        self._timeout_s = timeout_s

    def _call(self, path: str, body: dict[str, Any] | None = None) -> Any:
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            self._base + path,
            data=data,
            method="GET" if body is None else "POST",
            headers={} if body is None else {"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_s) as resp:
                return json.loads(resp.read())
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise CollectorUnavailable(f"{path}: {exc}") from exc

    def theatre(self) -> str | None:
        event = self._call("/mission_start/latest")
        theatre = event.get("theatre") if isinstance(event, dict) else None
        return theatre if isinstance(theatre, str) and theatre else None

    def ownship(self) -> Ownship | None:
        sample = self._call("/telemetry/latest")
        if not isinstance(sample, dict):
            return None
        values: list[float] = []
        for key in ("position_x_m", "position_z_m", "heading_true_rad"):
            value = sample.get(key)
            if not _is_finite_number(value):
                return None
            values.append(float(value))
        x, z, heading = values
        tas = sample.get("tas_mps")
        speed = float(tas) if _is_finite_number(tas) else 0.0
        return Ownship(x, z, heading, speed)

    def send_gather(self, seq: int, runs: list[Run]) -> None:
        self._call("/command/gather", {"seq": seq, "runs": [list(r) for r in runs]})

    def latest_gather(self) -> GatherAnswer | None:
        answer = self._call("/gather/latest")
        if not isinstance(answer, dict):
            return None
        seq = answer.get("seq")
        theatre = answer.get("theatre")
        heights = answer.get("heights_m")
        surfaces = answer.get("surface_types")
        bridge_call_ms = answer.get("bridge_call_ms")
        if (
            not isinstance(seq, int)
            or not (theatre is None or isinstance(theatre, str))
            or not isinstance(heights, list)
            or not isinstance(surfaces, list)
            or not _is_finite_number(bridge_call_ms)
            or not all(h is None or _is_finite_number(h) for h in heights)
            or not all(
                v is None or (isinstance(v, int) and not isinstance(v, bool))
                for v in surfaces
            )
        ):
            return None
        return GatherAnswer(
            seq=seq,
            theatre=theatre,
            heights_m=[None if h is None else float(h) for h in heights],
            surface_types=surfaces,
            bridge_call_ms=float(bridge_call_ms),
        )


def _is_finite_number(value: object) -> TypeGuard[int | float]:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(value)
    )
