"""Live mission-phase sequencing. Consumes mission-interpreter's
`--emit-compact` JSON artifact
(`mission-interpreter/src/runtime/compact.py`'s `RuntimeMissionUnderstanding`,
written via `dataclasses.asdict`) as a plain file read + JSON parse, never a
Python import of mission-interpreter's own code -- mission-interpreter is
not the world-model exception root `CLAUDE.md`'s "Module independence"
section carves out, so the subproject boundary here is the same
HTTP/JSON-or-file-read discipline every other cross-subproject seam in this
codebase uses.

This module hand-parses the compact artifact's fields it needs
(`phases`, `route`, `theatre`) rather than importing `schema.tags.Tagged`/
`schema.understanding.MissionPhase`/`runtime.compact.CompactRoutePoint` --
`CompactRoutePoint`/`MissionPhaseInfo` below are small local mirrors of
those shapes, each still carrying `epistemic_status`/`basis` alongside the
value (root `CLAUDE.md`: "preserve provenance... on every feature derived
from mixing DCS + external sources"), not collapsed to a bare value.
`key_locations` is deliberately not parsed here -- `CompactLocation` (that
artifact's shape) carries no position field, so relevance can only be
scored against route waypoints.

`MissionPhaseTracker` is the live state engine: it walks ownship position
against the loaded route's waypoints and reports which mission phase is
currently active. **Monotonic** -- `last_reached_waypoint_index` never
decrements, even if ownship temporarily regresses past a waypoint's capture
radius (e.g. a turn that briefly increases range to the last-reached
waypoint). `update()` checks every not-yet-reached waypoint each poll, not
just the immediate next one, so a poll gap that jumps past an intermediate
waypoint (a coarse poll interval, or DCS itself skipping the aircraft ahead
in a replay) still advances the tracker past it rather than stalling on a
waypoint ownship never gets within radius of again.

Gated (`scan_reached`): a point past the route's start is only a candidate
once ownship has left the start point's radius, so a same-base route's
landing point -- coincident with the start -- is not "reached" on the ramp.
`HeldWaypointReachedTracker` runs the same scan over Petrovich's held
waypoint list (`belief.waypoints.WaypointList`), gated on that list's own
first point and reset whenever the list is replaced.

`WAYPOINT_CAPTURE_RADIUS_M` is a guessed placeholder pending live-flight
calibration -- same debt class as `perception.visibility`'s already-flagged,
still-uncalibrated tier constants (see that module's own docstring). Do not
treat the value below as validated.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

import tuning
from perception.geometry import GeoPosition, range_m

if TYPE_CHECKING:
    from belief.waypoints import Waypoint

#: Capture radius (metres) within which ownship is considered to have
#: reached a route waypoint. Placeholder pending live-flight calibration --
#: do not treat as validated (see module docstring).
WAYPOINT_CAPTURE_RADIUS_M: Final[float] = tuning.real(
    "belief.mission_phase.WAYPOINT_CAPTURE_RADIUS_M",
    3000.0,
    lo=500.0,
    hi=10000.0,
    status="uncalibrated",
)


@dataclass(frozen=True, slots=True)
class CompactRoutePoint:
    """Local mirror of `runtime.compact.CompactRoutePoint`'s value shape,
    plus the `Tagged` envelope's `epistemic_status`/`basis` -- `x`/`y` are
    DCS-native planar coordinates (`x` = northing, `z`/`y` = easting per
    `world-model/research/2026-09-02-m1-coordinate-transform.md`), mapping
    directly onto `perception.geometry.GeoPosition(x=x, z=y, ...)`, the same
    convention every other body-layer position already uses."""

    index: int
    x: float
    y: float
    place_name: str | None
    epistemic_status: str
    basis: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MissionPhaseInfo:
    """Local mirror of `schema.understanding.MissionPhase`'s value shape,
    plus the `Tagged` envelope's `epistemic_status`/`basis`."""

    name: str
    waypoint_index: int
    epistemic_status: str
    basis: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TaggedTheatre:
    """Local mirror of `runtime.compact.RuntimeMissionUnderstanding.theatre`'s
    `Tagged[str]` envelope --
    `value` is the plain DCS theatre name (e.g. `"Afghanistan"`), matched
    exactly against `body.py`'s derived store path and
    `dcs_coords.projections.THEATRE_PROJECTIONS`'s registry keys."""

    value: str
    epistemic_status: str
    basis: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MissionUnderstandingData:
    """Immutable, loaded once by `load_mission_understanding`. `phases` is
    defensively re-sorted ascending by `waypoint_index` even though
    mission-interpreter already guarantees that order -- cheap, and this is the one place a
    violated upstream guarantee would silently break phase sequencing.

    `theatre` defaults to `None` so tests that construct this dataclass
    directly (not through `load_mission_understanding`) for phase/route
    logic need not supply it -- `load_mission_understanding` itself always
    populates it
    (required, fail-loud, same posture as `phases`/`route`) from a real
    compact artifact, which always carries the field."""

    phases: tuple[MissionPhaseInfo, ...]
    route: tuple[CompactRoutePoint, ...]
    theatre: TaggedTheatre | None = None


def _require_list(raw: object, key: str) -> list[object]:
    if not isinstance(raw, dict):
        raise ValueError("mission understanding artifact root is not a JSON object")  # noqa: TRY004
    value = raw.get(key)
    if not isinstance(value, list):
        raise ValueError(f"mission understanding artifact missing '{key}' list")  # noqa: TRY004
    return value


def _unwrap_tagged(
    item: object, field_name: str
) -> tuple[dict[str, object], str, tuple[str, ...]]:
    """Unwraps one `Tagged`-shaped JSON object (`{value, epistemic_status,
    basis, confidence}`) -- `confidence` is not read. Raises `ValueError` with a clear message on any missing/malformed
    field, per this module's "fail loudly at startup" posture (this is a
    one-time load, not a per-poll hot path)."""
    if not isinstance(item, dict):
        raise ValueError(f"{field_name} entry is not a Tagged-shaped object: {item!r}")  # noqa: TRY004
    value = item.get("value")
    epistemic_status = item.get("epistemic_status")
    basis = item.get("basis")
    if not isinstance(value, dict):
        raise ValueError(f"{field_name} entry has no 'value' object: {item!r}")  # noqa: TRY004
    if not isinstance(epistemic_status, str):
        raise ValueError(f"{field_name} entry missing 'epistemic_status': {item!r}")  # noqa: TRY004
    if not isinstance(basis, list) or not all(isinstance(b, str) for b in basis):
        raise ValueError(f"{field_name} entry has malformed 'basis': {item!r}")
    return value, epistemic_status, tuple(basis)


def _parse_theatre(item: object) -> TaggedTheatre:
    """Unwraps the `theatre` field's `Tagged[str]` envelope -- its `value`
    is a plain string, unlike `phases`/`route`'s dict-shaped `value`, so
    this cannot reuse `_unwrap_tagged` (which asserts `value` is a dict)."""
    if not isinstance(item, dict):
        raise ValueError(f"theatre entry is not a Tagged-shaped object: {item!r}")  # noqa: TRY004
    value = item.get("value")
    epistemic_status = item.get("epistemic_status")
    basis = item.get("basis")
    if not isinstance(value, str):
        raise ValueError(f"theatre entry has no string 'value': {item!r}")  # noqa: TRY004
    if not isinstance(epistemic_status, str):
        raise ValueError(f"theatre entry missing 'epistemic_status': {item!r}")  # noqa: TRY004
    if not isinstance(basis, list) or not all(isinstance(b, str) for b in basis):
        raise ValueError(f"theatre entry has malformed 'basis': {item!r}")
    return TaggedTheatre(
        value=value, epistemic_status=epistemic_status, basis=tuple(basis)
    )


def _parse_phase(item: object) -> MissionPhaseInfo:
    value, epistemic_status, basis = _unwrap_tagged(item, "phases")
    name = value.get("name")
    waypoint_index = value.get("waypoint_index")
    if not isinstance(name, str) or not isinstance(waypoint_index, int):
        raise ValueError(f"malformed phase value: {value!r}")  # noqa: TRY004
    return MissionPhaseInfo(
        name=name,
        waypoint_index=waypoint_index,
        epistemic_status=epistemic_status,
        basis=basis,
    )


def _parse_route_point(item: object) -> CompactRoutePoint:
    value, epistemic_status, basis = _unwrap_tagged(item, "route")
    index = value.get("index")
    x = value.get("x")
    y = value.get("y")
    place_name = value.get("place_name")
    if (
        not isinstance(index, int)
        or isinstance(x, bool)
        or not isinstance(x, (int, float))
        or isinstance(y, bool)
        or not isinstance(y, (int, float))
    ):
        raise ValueError(f"malformed route point value: {value!r}")  # noqa: TRY004
    # `json.loads` accepts the non-standard `NaN`/`Infinity` tokens, so a
    # route point crossing this wire boundary (a file read or a live MI
    # service response) is checked here, the one place every route
    # point funnels through regardless of caller -- a bad value rejects the
    # whole artifact, never a plausible-looking point (root CLAUDE.md,
    # "Sane values, always").
    if not (math.isfinite(x) and math.isfinite(y)):
        raise ValueError(f"non-finite route point coordinate: x={x!r} y={y!r}")
    if place_name is not None and not isinstance(place_name, str):
        raise ValueError(f"malformed route point place_name: {value!r}")
    return CompactRoutePoint(
        index=index,
        x=float(x),
        y=float(y),
        place_name=place_name,
        epistemic_status=epistemic_status,
        basis=basis,
    )


def load_mission_understanding(path: Path) -> MissionUnderstandingData:
    """Reads mission-interpreter's `--emit-compact` JSON output (a file on
    disk), unwraps
    each `Tagged` envelope, and builds `MissionUnderstandingData`. Raises a
    plain `ValueError` with a clear message on any missing/malformed field
    -- this is a one-time startup load, not a per-poll hot path, so failing
    loudly here (rather than degrading silently) is the right posture,
    mirroring `aircraft_client`'s raise-on-write-failure precedent.

    Thin wrapper over `load_mission_understanding_data` (same parser) --
    the only thing this function does that the other doesn't is the file
    read + JSON parse."""
    raw = json.loads(path.read_text())
    return load_mission_understanding_data(raw)


def load_mission_understanding_data(raw: object) -> MissionUnderstandingData:
    """Same parser as `load_mission_understanding` above, over an
    already-parsed JSON object rather than a file path -- `belief.
    mission_reading_client.MissionInterpreterClient` is the one caller
    that needs this form: the MI service's `GET /readings/{key}` response
    is a live-received
    HTTP body, already `json.loads`-parsed by that client, carrying the
    same compact-artifact shape this module has always read from disk.

    Empty `phases`/`route` lists are valid (not an error) -- they degrade
    to `MissionPhaseTracker.current_phase() is None` rather than raising;
    only a missing or malformed field is treated as a schema violation.
    `theatre` is required here
    -- every real compact artifact carries it (`schema/build.py`'s
    `Tagged[str]` field) -- and raises `ValueError` if missing or
    malformed, same fail-loud posture as `phases`/`route`.
    """
    if not isinstance(raw, dict):
        raise ValueError("mission understanding artifact root is not a JSON object")  # noqa: TRY004
    phases = tuple(
        sorted(
            (_parse_phase(item) for item in _require_list(raw, "phases")),
            key=lambda phase: phase.waypoint_index,
        )
    )
    route = tuple(_parse_route_point(item) for item in _require_list(raw, "route"))
    if "theatre" not in raw:
        raise ValueError("mission understanding artifact missing 'theatre' field")
    theatre = _parse_theatre(raw["theatre"])
    return MissionUnderstandingData(phases=phases, route=route, theatre=theatre)


def _route_point_distance_m(position: GeoPosition, point: CompactRoutePoint) -> float:
    """Straight-line distance from `position` to `point`, via `perception.
    geometry.range_m` -- coordinate math stays in the dedicated coordinate
    subsystem, never reimplemented inline here. `point` carries no altitude
    (the compact artifact doesn't have one), so the target is placed at
    `position`'s own altitude, collapsing the vertical component -- adequate
    for a capture-radius/relevance check, not a claim of true slant range."""
    target = GeoPosition(x=point.x, z=point.y, alt_m=position.alt_m)
    return range_m(position, target)


def _planar_distance_m(position: GeoPosition, x: float, z: float) -> float:
    return range_m(position, GeoPosition(x=x, z=z, alt_m=position.alt_m))


def scan_reached(
    points: Iterable[tuple[int, float, float]],
    position: GeoPosition,
    last_reached_index: int,
    departed: bool,
    gate_index: int | None,
    radius_m: float,
) -> tuple[int, bool]:
    """One poll of "which waypoint has ownship reached", over `(index, x, z)`
    points; returns `(last_reached_index, departed)`.

    Advances to the highest not-yet-reached index within `radius_m` -- every
    candidate, not just the next one, so a poll gap that jumps past a point
    still advances. **Never decrements.** Points with `index > gate_index`
    are candidates only once `departed`, which flips the first poll ownship
    is outside `radius_m` of the gate point; points up to the gate stay
    reachable from the start. No gate point (`gate_index` `None` or absent
    from `points`) -> nothing to gate against, already departed."""
    pts = tuple(points)
    if not departed:
        gate = next((p for p in pts if p[0] == gate_index), None)
        if gate is None or _planar_distance_m(position, gate[1], gate[2]) > radius_m:
            departed = True
    candidate = last_reached_index
    for index, x, z in pts:
        if index <= last_reached_index:
            continue
        if gate_index is not None and index > gate_index and not departed:
            continue
        if _planar_distance_m(position, x, z) <= radius_m:
            candidate = max(candidate, index)
    return candidate, departed


def _route_gate_index(data: MissionUnderstandingData) -> int | None:
    """The route's start point: the `DEPARTURE` phase's waypoint, else the
    lowest route index (a route-only reading has no phases yet)."""
    departures = [p.waypoint_index for p in data.phases if p.name == "DEPARTURE"]
    if departures:
        return min(departures)
    return min((p.index for p in data.route), default=None)


def route_geometry(
    route: Sequence[CompactRoutePoint],
) -> tuple[tuple[int, float, float], ...]:
    """`(index, x, y)` per point -- what makes two readings' routes the same
    index space. The route-only and full readings carry different
    provenance on the same points, so whole-point equality never matches."""
    return tuple((p.index, p.x, p.y) for p in route)


@dataclass
class MissionPhaseTracker:
    """The live state engine, one instance per session. `data` is the
    immutable loaded artifact; `last_reached_waypoint_index` starts at -1
    ("before" the route) and only ever advances (see `update`'s docstring).
    `has_departed`: ownship has left the start point (`scan_reached`)."""

    data: MissionUnderstandingData
    last_reached_waypoint_index: int = -1
    has_departed: bool = False

    @property
    def gate_index(self) -> int | None:
        return _route_gate_index(self.data)

    def update(self, position: GeoPosition) -> None:
        """One gated `scan_reached` poll over the route."""
        self.last_reached_waypoint_index, self.has_departed = scan_reached(
            route_geometry(self.data.route),
            position,
            self.last_reached_waypoint_index,
            self.has_departed,
            self.gate_index,
            WAYPOINT_CAPTURE_RADIUS_M,
        )

    def rebuilt(self, data: MissionUnderstandingData) -> MissionPhaseTracker:
        """The tracker for a newly loaded reading. Progress carries over
        only when the route is the same index space under the same gate
        (phases arriving after a route-only reading); otherwise fresh."""
        tracker = MissionPhaseTracker(data=data)
        if (
            route_geometry(data.route) == route_geometry(self.data.route)
            and tracker.gate_index == self.gate_index
        ):
            tracker.last_reached_waypoint_index = self.last_reached_waypoint_index
            tracker.has_departed = self.has_departed
        return tracker

    def current_phase(self) -> MissionPhaseInfo | None:
        """The last phase (by `waypoint_index`) whose `waypoint_index <=
        last_reached_waypoint_index`, or `None` if the route hasn't reached
        the first phase's waypoint yet (or no phases were loaded)."""
        eligible = [
            phase
            for phase in self.data.phases
            if phase.waypoint_index <= self.last_reached_waypoint_index
        ]
        if not eligible:
            return None
        return max(eligible, key=lambda phase: phase.waypoint_index)


@dataclass
class HeldWaypointReachedTracker:
    """The last-reached index on Petrovich's held waypoint list -- the list
    `waypoint.get`/`fly_to` index, which the pilot's Send replaces. A new
    list generation renumbers it, so index and gate reset with it; the
    gate is the current list's own first point."""

    last_reached_index: int = -1
    departed: bool = False
    last_generation: int | None = None

    def update(
        self, generation: int, points: Sequence[Waypoint], position: GeoPosition
    ) -> None:
        if generation != self.last_generation:
            self.last_reached_index = -1
            self.departed = False
            self.last_generation = generation
        self.last_reached_index, self.departed = scan_reached(
            ((p.index, p.x, p.z) for p in points),
            position,
            self.last_reached_index,
            self.departed,
            min((p.index for p in points), default=None),
            WAYPOINT_CAPTURE_RADIUS_M,
        )

    def reached(self) -> int | None:
        return None if self.last_reached_index < 0 else self.last_reached_index


def value_arrived_edge(prev: object, new: object) -> bool:
    """`True` when a value arrives or changes; never on a reset to `None`."""
    return new is not None and new != prev


def mission_phase_relevance(
    position: GeoPosition,
    phase: MissionPhaseInfo | None,
    route: tuple[CompactRoutePoint, ...],
) -> float | None:
    """Distance in metres from `position` to the active `phase`'s waypoint,
    or `None` if there is no active phase or that waypoint index isn't in
    `route`. Smaller means more relevant. Deliberately a plain distance, not
    a normalized 0..1 score -- nothing downstream needs normalization yet."""
    if phase is None:
        return None
    for point in route:
        if point.index == phase.waypoint_index:
            return _route_point_distance_m(position, point)
    return None
