"""Road snapping and airbase wire (WM-M15, `plans/wm-m15/plan.md`).

**Roads.** Request (`POST /command/roads`, relayed as the Hook's `roads`
op): the `gather` request shape and bounds (`schema.gather`). Answer (its
own datagram on the LOS port): `{"roads": "<seq>|<theatre>|<x>,<z>;...",
"bridge_call_ms": <float>}`, one token per lattice point in request order:
the nearest road point `land.getClosestPointOnRoads` gave, in whole
metres, or `-` when it gave none.

**Airbases.** Request (`POST /command/airbases`): `{"seq": n}`. Answer:
`{"airbases": "<seq>|<theatre>|<status>|<bases>|<runways>",
"bridge_call_ms": <float>}`. `<bases>` is `<name>,<category>,<x>,<z>;...`
in `world.getAirbases()` order; `<runways>` is
`<base>,<name>,<course>,<length>,<width>,<x>,<z>;...`, `<base>` the 1-based
index of its airbase and `<course>` `getRunways`' own value in radians.
`<status>` is `0` (all), `1` (capped at `MAX_AIRBASES`/`MAX_RUNWAYS`) or `E`
(`getAirbases` raised: nothing listed). Category is DCS's desc category,
`-1` when unreadable. The bounds match the Hook's own constants exactly.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from enum import Enum
from typing import Any

from schema.gather import MAX_GATHER_POINTS

ROADS_COORD_ABS_MAX = 2_000_000
MAX_AIRBASES = 400
MAX_RUNWAYS = 400
AIRBASE_NAME_MAX = 48
RUNWAY_NAME_MAX = 16
AIRBASES_COORD_ABS_MAX = 2_000_000
AIRBASES_SEQ_MAX = 2_147_483_647

_THEATRE_RE = re.compile(r"[A-Za-z0-9_]{0,64}")
#: Printable ASCII without the separators, as the Hook leaves names.
_NAME_RE = re.compile(r'[^\x00-\x1f\x7f-\U0010ffff|;,"\\]*')
_COURSE_ABS_MAX = 7.0
_RUNWAY_LENGTH_MAX_M = 10_000.0
_RUNWAY_WIDTH_MAX_M = 1_000.0


class RoadsParseError(ValueError):
    """A malformed `roads` answer string."""


class AirbasesRequestError(ValueError):
    """An `airbases` request that breaks the shape or bounds above."""


class AirbasesParseError(ValueError):
    """A malformed `airbases` answer string."""


class AirbasesStatus(Enum):
    COMPLETE = "complete"
    CAPPED = "capped"
    FAILED = "failed"


_STATUS = {
    "0": AirbasesStatus.COMPLETE,
    "1": AirbasesStatus.CAPPED,
    "E": AirbasesStatus.FAILED,
}


def _split_head(raw: str, fields: int, what: str) -> list[str]:
    parts = raw.split("|")
    if len(parts) != fields:
        raise ValueError(f"{what} answer needs {fields} fields: {raw[:80]!r}")
    return parts


def _seq(text: str) -> int:
    try:
        return int(text)
    except ValueError as exc:
        raise ValueError(f"seq must be an integer: {text!r}") from exc


@dataclass(frozen=True, slots=True)
class RoadsAnswer:
    """One served `roads` request: per lattice point, in request order, the
    nearest road point's DCS `(x, z)` in metres, `None` where DCS gave none."""

    seq: int
    theatre: str | None
    points: tuple[tuple[int, int] | None, ...]
    bridge_call_ms: float
    received_wall_clock_s: float

    @staticmethod
    def from_wire(
        raw: str, *, bridge_call_ms: float, received_wall_clock_s: float
    ) -> RoadsAnswer:
        """Parse the answer; `RoadsParseError` when malformed, and the
        receiver drops it whole."""
        try:
            seq_str, theatre, body = _split_head(raw, 3, "roads")
            seq = _seq(seq_str)
        except ValueError as exc:
            raise RoadsParseError(str(exc)) from exc
        if _THEATRE_RE.fullmatch(theatre) is None:
            raise RoadsParseError(f"bad roads theatre {theatre[:80]!r}")
        tokens = body.split(";") if body else []
        if len(tokens) > MAX_GATHER_POINTS:
            raise RoadsParseError(f"roads answer has {len(tokens)} points")
        points: list[tuple[int, int] | None] = []
        for token in tokens:
            if token == "-":
                points.append(None)
                continue
            parts = token.split(",")
            try:
                x, z = (int(p) for p in parts)
            except ValueError as exc:
                raise RoadsParseError(f"bad roads token {token!r}") from exc
            if abs(x) > ROADS_COORD_ABS_MAX or abs(z) > ROADS_COORD_ABS_MAX:
                raise RoadsParseError(f"roads token out of bounds {token!r}")
            points.append((x, z))
        return RoadsAnswer(
            seq=seq,
            theatre=theatre or None,
            points=tuple(points),
            bridge_call_ms=bridge_call_ms,
            received_wall_clock_s=received_wall_clock_s,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "theatre": self.theatre,
            "points": [None if p is None else list(p) for p in self.points],
            "bridge_call_ms": self.bridge_call_ms,
            "received_wall_clock_s": self.received_wall_clock_s,
        }


def validate_airbases_request(data: object) -> int:
    """The `seq` of a decoded body, or `AirbasesRequestError`."""
    if not isinstance(data, dict):
        raise AirbasesRequestError("body must be a JSON object")
    seq = data.get("seq")
    if (
        not isinstance(seq, int)
        or isinstance(seq, bool)
        or not 0 <= seq <= AIRBASES_SEQ_MAX
    ):
        raise AirbasesRequestError(
            f"'seq' must be an integer in [0, {AIRBASES_SEQ_MAX}], got {seq!r}"
        )
    return seq


@dataclass(frozen=True, slots=True)
class Airbase:
    name: str
    #: DCS desc category; -1 when the Hook could not read it.
    category: int
    x: int
    z: int


@dataclass(frozen=True, slots=True)
class Runway:
    #: 0-based index into `AirbasesAnswer.airbases`.
    airbase: int
    name: str
    #: `getRunways`' `course`, radians, as DCS gives it.
    course_rad: float
    length_m: float
    width_m: float
    x: int
    z: int


@dataclass(frozen=True, slots=True)
class AirbasesAnswer:
    seq: int
    theatre: str | None
    status: AirbasesStatus
    airbases: tuple[Airbase, ...]
    runways: tuple[Runway, ...]
    bridge_call_ms: float
    received_wall_clock_s: float

    @staticmethod
    def from_wire(
        raw: str, *, bridge_call_ms: float, received_wall_clock_s: float
    ) -> AirbasesAnswer:
        """Parse the answer; `AirbasesParseError` when malformed, and the
        receiver drops it whole."""
        try:
            seq_str, theatre, status_str, bases_str, runways_str = _split_head(
                raw, 5, "airbases"
            )
            seq = _seq(seq_str)
        except ValueError as exc:
            raise AirbasesParseError(str(exc)) from exc
        if _THEATRE_RE.fullmatch(theatre) is None:
            raise AirbasesParseError(f"bad airbases theatre {theatre[:80]!r}")
        status = _STATUS.get(status_str)
        if status is None:
            raise AirbasesParseError(f"bad airbases status {status_str!r}")
        base_tokens = bases_str.split(";") if bases_str else []
        runway_tokens = runways_str.split(";") if runways_str else []
        if len(base_tokens) > MAX_AIRBASES or len(runway_tokens) > MAX_RUNWAYS:
            raise AirbasesParseError("airbases answer over its caps")
        if status is AirbasesStatus.FAILED and (base_tokens or runway_tokens):
            raise AirbasesParseError("a failed airbases answer lists nothing")
        airbases = tuple(_airbase(t) for t in base_tokens)
        runways = tuple(_runway(t, len(airbases)) for t in runway_tokens)
        return AirbasesAnswer(
            seq=seq,
            theatre=theatre or None,
            status=status,
            airbases=airbases,
            runways=runways,
            bridge_call_ms=bridge_call_ms,
            received_wall_clock_s=received_wall_clock_s,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "theatre": self.theatre,
            "status": self.status.value,
            "airbases": [[a.name, a.category, a.x, a.z] for a in self.airbases],
            "runways": [
                [r.airbase, r.name, r.course_rad, r.length_m, r.width_m, r.x, r.z]
                for r in self.runways
            ],
            "bridge_call_ms": self.bridge_call_ms,
            "received_wall_clock_s": self.received_wall_clock_s,
        }


def _name(text: str, limit: int, token: str) -> str:
    if len(text) > limit or _NAME_RE.fullmatch(text) is None:
        raise AirbasesParseError(f"bad name in {token!r}")
    return text


def _coord(text: str, token: str) -> int:
    try:
        value = int(text)
    except ValueError as exc:
        raise AirbasesParseError(f"bad coordinate in {token!r}") from exc
    if abs(value) > AIRBASES_COORD_ABS_MAX:
        raise AirbasesParseError(f"coordinate out of bounds in {token!r}")
    return value


def _airbase(token: str) -> Airbase:
    parts = token.split(",")
    if len(parts) != 4:
        raise AirbasesParseError(f"airbase token needs 4 fields: {token!r}")
    try:
        category = int(parts[1])
    except ValueError as exc:
        raise AirbasesParseError(f"bad category in {token!r}") from exc
    if not -1 <= category <= 9:
        raise AirbasesParseError(f"bad category in {token!r}")
    return Airbase(
        name=_name(parts[0], AIRBASE_NAME_MAX, token),
        category=category,
        x=_coord(parts[2], token),
        z=_coord(parts[3], token),
    )


def _bounded_float(text: str, lo: float, hi: float, token: str) -> float:
    try:
        value = float(text)
    except ValueError as exc:
        raise AirbasesParseError(f"bad number in {token!r}") from exc
    if not math.isfinite(value) or not lo <= value <= hi:
        raise AirbasesParseError(f"number out of bounds in {token!r}")
    return value


def _runway(token: str, airbase_count: int) -> Runway:
    parts = token.split(",")
    if len(parts) != 7:
        raise AirbasesParseError(f"runway token needs 7 fields: {token!r}")
    try:
        base = int(parts[0])
    except ValueError as exc:
        raise AirbasesParseError(f"bad airbase index in {token!r}") from exc
    if not 1 <= base <= airbase_count:
        raise AirbasesParseError(f"airbase index out of range in {token!r}")
    return Runway(
        airbase=base - 1,
        name=_name(parts[1], RUNWAY_NAME_MAX, token),
        course_rad=_bounded_float(parts[2], -_COURSE_ABS_MAX, _COURSE_ABS_MAX, token),
        length_m=_bounded_float(parts[3], 0.0, _RUNWAY_LENGTH_MAX_M, token),
        width_m=_bounded_float(parts[4], 0.0, _RUNWAY_WIDTH_MAX_M, token),
        x=_coord(parts[5], token),
        z=_coord(parts[6], token),
    )
