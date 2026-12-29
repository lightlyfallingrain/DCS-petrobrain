"""Scenery gathering wire (WM-M14, `plans/wm-m14/plan.md`).

world-model asks the LOS Hook for the scenery objects (buildings, street
furniture, bridges...) inside one box; the collector relays the request
and keeps the latest answer.

Request (`POST /command/scenery`, relayed as the Hook's `scenery` op):
`{"seq": n, "x0": m, "y0": m, "z0": m, "x1": m, "y1": m, "z1": m}`,
integers in metres: the box's low and high corners in DCS x/y/z
(`world.VolumeType.BOX` `min`/`max`), each high corner above its low one
and each horizontal side at most `SCENERY_SIZE_MAX`. The bounds below match
the Hook's own `SCENERY_*` constants exactly; the Hook checks them again.

Answer (Hook -> collector, its own datagram on the LOS port):
`{"scenery": "<seq>|<theatre>|<status>|<type>,...|<x>,<z>,<i>;...",
"bridge_call_ms": <float>}`. `<status>` is `0` (every object in the
box), `1` (truncated at `MAX_SCENERY_OBJECTS`: the caller asks smaller
boxes) or `E` (the search failed: no objects). `<i>` is a 1-based index
into the type list. Type names and `<theatre>` hold letters, digits and
`_` only, as the Hook strips them. `<theatre>` names the mission the
search ran in (empty when unreadable).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any

MAX_SCENERY_OBJECTS = 500
SCENERY_COORD_ABS_MAX = 2_000_000
SCENERY_Y_MIN = -1_000
SCENERY_Y_MAX = 10_000
SCENERY_SIZE_MAX = 6_000
SCENERY_SEQ_MAX = 2_147_483_647

_NAME_RE = re.compile(r"[A-Za-z0-9_]{0,64}")


class SceneryRequestError(ValueError):
    """A `scenery` request that breaks the shape or bounds above."""


class SceneryParseError(ValueError):
    """A malformed `scenery` answer string."""


class SceneryStatus(Enum):
    COMPLETE = "complete"
    TRUNCATED = "truncated"
    FAILED = "failed"


_STATUS = {
    "0": SceneryStatus.COMPLETE,
    "1": SceneryStatus.TRUNCATED,
    "E": SceneryStatus.FAILED,
}


@dataclass(frozen=True, slots=True)
class SceneryRequest:
    seq: int
    x0: int
    y0: int
    z0: int
    x1: int
    y1: int
    z1: int


def _int_in(data: dict[str, Any], key: str, lo: int, hi: int) -> int:
    value = data.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or not lo <= value <= hi:
        raise SceneryRequestError(
            f"{key!r} must be an integer in [{lo}, {hi}], got {value!r}"
        )
    return value


def validate_scenery_request(data: object) -> SceneryRequest:
    """The request in a decoded body, or `SceneryRequestError` naming the
    first broken rule."""
    if not isinstance(data, dict):
        raise SceneryRequestError("body must be a JSON object")
    coord = (-SCENERY_COORD_ABS_MAX, SCENERY_COORD_ABS_MAX)
    request = SceneryRequest(
        seq=_int_in(data, "seq", 0, SCENERY_SEQ_MAX),
        x0=_int_in(data, "x0", *coord),
        y0=_int_in(data, "y0", SCENERY_Y_MIN, SCENERY_Y_MAX),
        z0=_int_in(data, "z0", *coord),
        x1=_int_in(data, "x1", *coord),
        y1=_int_in(data, "y1", SCENERY_Y_MIN, SCENERY_Y_MAX),
        z1=_int_in(data, "z1", *coord),
    )
    if not (
        1 <= request.x1 - request.x0 <= SCENERY_SIZE_MAX
        and 1 <= request.z1 - request.z0 <= SCENERY_SIZE_MAX
        and request.y1 > request.y0
    ):
        raise SceneryRequestError(
            "box needs each high corner above its low one and horizontal "
            f"sides of at most {SCENERY_SIZE_MAX} m"
        )
    return request


@dataclass(frozen=True, slots=True)
class SceneryAnswer:
    """One served `scenery` request: each object's DCS x/z in metres and
    its DCS type name ("" when unreadable)."""

    seq: int
    theatre: str | None
    status: SceneryStatus
    objects: tuple[tuple[int, int, str], ...]
    bridge_call_ms: float
    received_wall_clock_s: float

    @staticmethod
    def from_wire(
        raw: str, *, bridge_call_ms: float, received_wall_clock_s: float
    ) -> SceneryAnswer:
        """Parse the answer string; `SceneryParseError` when malformed, and
        the receiver drops it whole."""
        fields = raw.split("|")
        if len(fields) != 5:
            raise SceneryParseError(f"scenery answer needs five fields: {raw[:80]!r}")
        seq_str, theatre, status_str, types_str, body = fields
        try:
            seq = int(seq_str)
        except ValueError as exc:
            raise SceneryParseError(
                f"scenery seq must be an integer: {seq_str!r}"
            ) from exc
        if _NAME_RE.fullmatch(theatre) is None:
            raise SceneryParseError(f"bad scenery theatre {theatre[:80]!r}")
        status = _STATUS.get(status_str)
        if status is None:
            raise SceneryParseError(f"bad scenery status {status_str!r}")
        types = types_str.split(",") if types_str else []
        if len(types) > MAX_SCENERY_OBJECTS or not all(
            _NAME_RE.fullmatch(t) for t in types
        ):
            raise SceneryParseError(f"bad scenery type list {types_str[:80]!r}")
        tokens = body.split(";") if body else []
        if len(tokens) > MAX_SCENERY_OBJECTS:
            raise SceneryParseError(f"scenery answer has {len(tokens)} objects")
        if status is SceneryStatus.FAILED and tokens:
            raise SceneryParseError("a failed scenery search carries no objects")
        objects: list[tuple[int, int, str]] = []
        for token in tokens:
            parts = token.split(",")
            if len(parts) != 3:
                raise SceneryParseError(f"scenery token needs 'x,z,i': {token!r}")
            try:
                x, z, index = (int(p) for p in parts)
            except ValueError as exc:
                raise SceneryParseError(f"bad scenery token {token!r}") from exc
            if (
                not 1 <= index <= len(types)
                or abs(x) > SCENERY_COORD_ABS_MAX
                or abs(z) > SCENERY_COORD_ABS_MAX
            ):
                raise SceneryParseError(f"bad scenery token {token!r}")
            objects.append((x, z, types[index - 1]))
        return SceneryAnswer(
            seq=seq,
            theatre=theatre or None,
            status=status,
            objects=tuple(objects),
            bridge_call_ms=bridge_call_ms,
            received_wall_clock_s=received_wall_clock_s,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "theatre": self.theatre,
            "status": self.status.value,
            "objects": [list(o) for o in self.objects],
            "bridge_call_ms": self.bridge_call_ms,
            "received_wall_clock_s": self.received_wall_clock_s,
        }
