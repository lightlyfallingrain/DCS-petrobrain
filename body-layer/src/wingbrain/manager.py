"""Starts and stops wingbrains with the mission.

`WingbrainManager.poll` runs once per crew poll. The wanted set is the AI
members of the latest flight roster (`GET /flight_roster/latest`, the
aircraft layer's `schema.flight_roster`), but only while that roster belongs
to body-layer's current mission (`sequence` equal to the mission-start
sequence body-layer adopted) and the mission has not stopped. Everything
else -- no roster yet, a roster from an earlier mission, a `stop` message, a
link down for `LINK_LOSS_STOP_S` -- means no wingbrains. A flight of one has
no AI members, so nothing starts.

A wingman found gone is not restarted within the same mission.

The manager fetches the world-objects and unit-velocity feeds only while a
wingbrain exists, once per poll, and hands every wingbrain the same
read-only snapshots."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, Final, Protocol

import tuning
from aircraft_client import AircraftLayerError
from wingbrain.wingbrain import Wingbrain

logger = logging.getLogger(__name__)

#: Each wingbrain's own tick period. Separate from Petrovich's poll rate
#: (plan, U1); the manager is polled at that rate, so a shorter period than
#: the poll interval has no effect.
WINGBRAIN_TICK_S: Final[float] = tuning.real(
    "wingbrain.manager.WINGBRAIN_TICK_S",
    1.0,
    lo=0.2,
    hi=10.0,
    status="judgement",
)

#: How long the aircraft layer may be unreachable before every wingbrain
#: stops. Rides out a single dropped request.
LINK_LOSS_STOP_S: Final[float] = tuning.real(
    "wingbrain.manager.LINK_LOSS_STOP_S",
    5.0,
    lo=1.0,
    hi=60.0,
    status="judgement",
)


class FlightFeeds(Protocol):
    """The aircraft-layer reads the manager needs; `AircraftLayerClient`
    satisfies it. Each raises `AircraftLayerError` on failure."""

    def get_flight_roster_latest(self) -> dict[str, Any] | None: ...

    def get_world_objects_latest(self) -> dict[str, Any] | None: ...

    def get_unit_velocity_latest(self) -> dict[str, Any] | None: ...


class WingbrainManager:
    """Owns the running wingbrains. Polled from one thread only."""

    def __init__(self, feeds: FlightFeeds) -> None:
        self._feeds = feeds
        self._wingbrains: dict[str, Wingbrain] = {}
        self._finished: set[str] = set()
        self._finished_sequence: int | None = None
        self._link_down_since: float | None = None

    @property
    def wingbrains(self) -> tuple[Wingbrain, ...]:
        return tuple(self._wingbrains.values())

    def poll(self, mission_sequence: int | None, now: float) -> None:
        """One crew poll. `mission_sequence` is body-layer's current
        mission-start sequence (`None` before any); `now` is
        `time.monotonic()`."""
        try:
            roster = self._feeds.get_flight_roster_latest()
        except AircraftLayerError:
            if self._link_down_since is None:
                self._link_down_since = now
            elif now - self._link_down_since >= LINK_LOSS_STOP_S:
                self.stop_all("aircraft layer unreachable")
            return
        self._link_down_since = None

        if mission_sequence != self._finished_sequence:
            self._finished.clear()
            self._finished_sequence = mission_sequence
        wanted, reason = _wanted_members(roster, mission_sequence)
        wanted = {
            name: unit_type
            for name, unit_type in wanted.items()
            if name not in self._finished
        }
        for name in [n for n in self._wingbrains if n not in wanted]:
            self._stop(name, reason)
        for index, (name, unit_type) in enumerate(wanted.items()):
            if name not in self._wingbrains:
                offset = WINGBRAIN_TICK_S * index / max(len(wanted), 1)
                self._wingbrains[name] = Wingbrain(
                    name, unit_type, next_tick_at=now + offset
                )
                logger.info("wingbrain started: %s (%s)", name, unit_type)

        if not self._wingbrains:
            return
        world_objects = _degradable(self._feeds.get_world_objects_latest)
        unit_velocity = _degradable(self._feeds.get_unit_velocity_latest)
        for name, brain in list(self._wingbrains.items()):
            if now < brain.next_tick_at:
                continue
            brain.next_tick_at += WINGBRAIN_TICK_S
            if brain.next_tick_at <= now:
                brain.next_tick_at = now + WINGBRAIN_TICK_S
            brain.tick(world_objects, unit_velocity, now)
            if brain.gone:
                self._finished.add(name)
                self._stop(name, "wingman gone")

    def stop_all(self, reason: str) -> None:
        for name in list(self._wingbrains):
            self._stop(name, reason)

    def _stop(self, name: str, reason: str) -> None:
        brain = self._wingbrains.pop(name)
        logger.info("wingbrain stopped: %s (%s)", brain.unit_name, reason)


def _wanted_members(
    roster: dict[str, Any] | None, mission_sequence: int | None
) -> tuple[dict[str, str], str]:
    """AI members (unit name -> type) the current mission wants, and the
    reason any other running wingbrain stops."""
    if roster is None or mission_sequence is None:
        return {}, "no flight roster"
    if roster.get("sequence") != mission_sequence:
        return {}, "new mission"
    if roster.get("phase") == "stop":
        return {}, "mission stopped"
    members = roster.get("members")
    if roster.get("phase") != "roster" or not isinstance(members, list):
        return {}, "no flight roster"
    wanted: dict[str, str] = {}
    for member in members:
        if not isinstance(member, dict) or member.get("human") is not False:
            continue
        name, unit_type = member.get("unit_name"), member.get("unit_type")
        if isinstance(name, str) and name and isinstance(unit_type, str):
            wanted[name] = unit_type
    return wanted, "left the flight roster"


def _degradable(read: Callable[[], Any]) -> dict[str, Any] | None:
    """A feed read that degrades to `None` on failure: a missing feed
    leaves state unchanged and proves no wingman gone."""
    try:
        result = read()
    except AircraftLayerError:
        return None
    return result if isinstance(result, dict) else None
