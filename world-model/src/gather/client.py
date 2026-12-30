"""The aircraft-layer collector API as the gatherer uses it: the mission
start (theatre, sequence), ownship, the `gather`, `scenery`, `roads` and
`airbases` request/answer pairs (`aircraft-layer/src/schema/gather.py`,
`scenery.py` and `roads_airbases.py` own the wire), and from the DCS
install the installed terrains and a terrain's `towns.lua`/`beacons.lua`,
asked with `If-Modified-Since` so an unchanged file is not sent (WM-M17)."""

import json
import math
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, TypeGuard

from .lattice import Run

#: `towns.lua` is about 100 KB on Syria, `beacons.lua` smaller; the
#: collector refuses past 4 MiB.
_TEXT_MAX_BYTES = 4 * 1024 * 1024


class CollectorUnavailable(Exception):
    """The collector did not answer, or answered something unusable."""


@dataclass(frozen=True)
class MissionStart:
    theatre: str
    #: The collector's mission-start count: a new value is a new mission.
    sequence: int


@dataclass(frozen=True)
class DcsFile:
    text: str
    #: The collector's `Last-Modified`, sent back as `If-Modified-Since`.
    last_modified: str | None


#: `dcs_file`'s answer when the file is unchanged since the version given.
UNCHANGED = "unchanged"

_TERRAINS_MAX = 256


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


@dataclass(frozen=True)
class SceneryAnswer:
    seq: int
    theatre: str | None
    #: `complete`, `truncated` (the Hook's object cap) or `failed`.
    status: str
    #: `(x, z, DCS type name)`; the name is "" when DCS gave none.
    objects: list[tuple[int, int, str]]
    bridge_call_ms: float


@dataclass(frozen=True)
class RoadsAnswer:
    seq: int
    theatre: str | None
    #: Per lattice point, in request order: the nearest road point, or
    #: `None` when DCS gave none.
    points: list[tuple[int, int] | None]
    bridge_call_ms: float


@dataclass(frozen=True)
class AirbasesAnswer:
    seq: int
    theatre: str | None
    #: `complete`, `capped` (the Hook's caps) or `failed`.
    status: str
    #: `(name, DCS category, x, z)` in `world.getAirbases()` order.
    airbases: list[tuple[str, int, int, int]]
    #: `(airbase index, name, course rad, length m, width m, x, z)`.
    runways: list[tuple[int, str, float, float, float, int, int]]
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

    def mission(self) -> MissionStart | None:
        event = self._call("/mission_start/latest")
        if not isinstance(event, dict):
            return None
        theatre = event.get("theatre")
        sequence = event.get("sequence")
        if not isinstance(theatre, str) or not theatre:
            return None
        if not isinstance(sequence, int) or isinstance(sequence, bool):
            return None
        return MissionStart(theatre, sequence)

    def terrains(self) -> list[str] | None:
        """Installed terrain folder names; `None` when the collector has no
        DCS install configured."""
        request = urllib.request.Request(f"{self._base}/dcs_files/")
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_s) as resp:
                answer = json.loads(resp.read(_TEXT_MAX_BYTES))
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 503):
                return None
            raise CollectorUnavailable(f"terrains: {exc}") from exc
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise CollectorUnavailable(f"terrains: {exc}") from exc
        names = answer.get("terrains") if isinstance(answer, dict) else None
        if not isinstance(names, list) or len(names) > _TERRAINS_MAX:
            raise CollectorUnavailable("terrains: unusable answer")
        return [n for n in names if isinstance(n, str)]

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

    def send_scenery(
        self, seq: int, x0: int, y0: int, z0: int, x1: int, y1: int, z1: int
    ) -> None:
        self._call(
            "/command/scenery",
            {"seq": seq, "x0": x0, "y0": y0, "z0": z0, "x1": x1, "y1": y1, "z1": z1},
        )

    def latest_scenery(self) -> SceneryAnswer | None:
        answer = self._call("/scenery/latest")
        if not isinstance(answer, dict):
            return None
        seq = answer.get("seq")
        theatre = answer.get("theatre")
        status = answer.get("status")
        objects = answer.get("objects")
        bridge_call_ms = answer.get("bridge_call_ms")
        if (
            not isinstance(seq, int)
            or not (theatre is None or isinstance(theatre, str))
            or status not in ("complete", "truncated", "failed")
            or not isinstance(objects, list)
            or not _is_finite_number(bridge_call_ms)
            or not all(_is_object(o) for o in objects)
        ):
            return None
        return SceneryAnswer(
            seq=seq,
            theatre=theatre,
            status=status,
            objects=[(o[0], o[1], o[2]) for o in objects],
            bridge_call_ms=float(bridge_call_ms),
        )

    def send_roads(self, seq: int, runs: list[Run]) -> None:
        self._call("/command/roads", {"seq": seq, "runs": [list(r) for r in runs]})

    def latest_roads(self) -> RoadsAnswer | None:
        answer = self._call("/roads/latest")
        if not isinstance(answer, dict):
            return None
        seq = answer.get("seq")
        theatre = answer.get("theatre")
        points = answer.get("points")
        bridge_call_ms = answer.get("bridge_call_ms")
        if (
            not isinstance(seq, int)
            or not (theatre is None or isinstance(theatre, str))
            or not isinstance(points, list)
            or not _is_finite_number(bridge_call_ms)
            or not all(p is None or _is_int_pair(p) for p in points)
        ):
            return None
        return RoadsAnswer(
            seq=seq,
            theatre=theatre,
            points=[None if p is None else (p[0], p[1]) for p in points],
            bridge_call_ms=float(bridge_call_ms),
        )

    def send_airbases(self, seq: int) -> None:
        self._call("/command/airbases", {"seq": seq})

    def latest_airbases(self) -> AirbasesAnswer | None:
        answer = self._call("/airbases/latest")
        if not isinstance(answer, dict):
            return None
        seq = answer.get("seq")
        theatre = answer.get("theatre")
        status = answer.get("status")
        airbases = answer.get("airbases")
        runways = answer.get("runways")
        bridge_call_ms = answer.get("bridge_call_ms")
        if (
            not isinstance(seq, int)
            or not (theatre is None or isinstance(theatre, str))
            or status not in ("complete", "capped", "failed")
            or not isinstance(airbases, list)
            or not isinstance(runways, list)
            or not _is_finite_number(bridge_call_ms)
            or not all(_is_airbase(a) for a in airbases)
            or not all(_is_runway(r, len(airbases)) for r in runways)
        ):
            return None
        return AirbasesAnswer(
            seq=seq,
            theatre=theatre,
            status=status,
            airbases=[(a[0], a[1], a[2], a[3]) for a in airbases],
            runways=[
                (r[0], r[1], float(r[2]), float(r[3]), float(r[4]), r[5], r[6])
                for r in runways
            ],
            bridge_call_ms=float(bridge_call_ms),
        )

    def dcs_file(
        self, theatre: str, name: str, if_modified_since: str | None = None
    ) -> DcsFile | str | None:
        """The terrain's file `name` (`towns.lua`, `beacons.lua`);
        `UNCHANGED` when the collector says it is unchanged since
        `if_modified_since`; `None` when not served (no `--dcs-install`, no
        such file, or not text)."""
        headers = {}
        if if_modified_since is not None:
            headers["If-Modified-Since"] = if_modified_since
        request = urllib.request.Request(
            f"{self._base}/dcs_files/{urllib.parse.quote(theatre)}/{name}",
            headers=headers,
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_s) as resp:
                data: bytes = resp.read(_TEXT_MAX_BYTES + 1)
                last_modified = resp.headers.get("Last-Modified")
        except urllib.error.HTTPError as exc:
            if exc.code == 304:
                return UNCHANGED
            if exc.code in (404, 503):
                return None
            raise CollectorUnavailable(f"{name}: {exc}") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise CollectorUnavailable(f"{name}: {exc}") from exc
        if len(data) > _TEXT_MAX_BYTES:
            return None
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            return None
        if last_modified is not None and len(last_modified) > 64:
            last_modified = None
        return DcsFile(text, last_modified)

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


def _is_object(value: object) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 3
        and all(isinstance(v, int) and not isinstance(v, bool) for v in value[:2])
        and isinstance(value[2], str)
    )


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_airbase(value: object) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 4
        and isinstance(value[0], str)
        and all(_is_int(v) for v in value[1:])
    )


def _is_runway(value: object, airbase_count: int) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 7
        and _is_int(value[0])
        and 0 <= value[0] < airbase_count
        and isinstance(value[1], str)
        and all(_is_finite_number(v) for v in value[2:5])
        and all(_is_int(v) for v in value[5:])
    )


def _is_int_pair(value: object) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 2
        and all(isinstance(v, int) and not isinstance(v, bool) for v in value)
    )


def _is_finite_number(value: object) -> TypeGuard[int | float]:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(value)
    )
