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
read-only snapshots.

WB-3 (`plans/wb-3-flight-control/plan.md`): rule actions and the debug API
call `submit` from their own threads; it checks the command and only
enqueues it. `poll` drains the queue on the poll thread, hands each command
to its wingbrain (by flight number, or every one), and posts each
wingbrain's goal to the aircraft layer. Other threads read `view`, a tuple
the poll replaces whole. `shutdown` sends every commanded wingman back to
formation before body-layer stops.

WB-4 (`plans/wb-4-radio-commands/plan.md`): each poll collects the wingman
triggers (`wingbrain.triggers`) -- start and lost here, the rest from the
wingbrains' ticks -- for body-layer to run after the poll (`take_triggers`)."""

from __future__ import annotations

import logging
import queue
import time
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any, Final, Protocol

import tuning
from aircraft_client import AircraftLayerError
from wingbrain.commands import WingmanCommand, parse_command
from wingbrain.status import nonnegative_number, status_report
from wingbrain.target import TargetObjects
from wingbrain.triggers import WINGMAN_LOST, WINGMAN_START
from wingbrain.wingbrain import Wingbrain

if TYPE_CHECKING:
    from belief.contacts import ContactStore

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


#: Maximum age of a wingman status sample at the one-second telemetry cadence.
STATUS_MAX_AGE_S: Final[float] = tuning.real(
    "wingbrain.manager.STATUS_MAX_AGE_S", 3.0, lo=1.0, hi=10.0, status="judgement"
)


class FlightFeeds(Protocol):
    """The aircraft-layer reads the manager needs; `AircraftLayerClient`
    satisfies it. Each raises `AircraftLayerError` on failure."""

    def get_flight_roster_latest(self) -> dict[str, Any] | None: ...

    def get_world_objects_latest(self) -> dict[str, Any] | None: ...

    def get_unit_velocity_latest(self) -> dict[str, Any] | None: ...

    def post_wingman_goal(self, message: dict[str, object]) -> None: ...


class WingbrainManager:
    """Owns the running wingbrains. `poll`, `stop_all` and `shutdown` run on
    one thread; `submit` and `view` are safe from any."""

    def __init__(
        self,
        feeds: FlightFeeds,
        theatre: Callable[[], str | None] = lambda: None,
        belief: ContactStore | None = None,
        target_objects: TargetObjects | None = None,
    ) -> None:
        self._feeds = feeds
        self._theatre = theatre
        self._belief = belief
        self._target_objects = target_objects
        self._wingbrains: dict[str, Wingbrain] = {}
        self._finished: set[str] = set()
        self._finished_sequence: int | None = None
        self._link_down_since: float | None = None
        self._sequence: int | None = None
        self._unit_velocity: dict[str, Any] | None = None
        self._commands: queue.SimpleQueue[WingmanCommand] = queue.SimpleQueue()
        self._view: tuple[dict[str, object], ...] = ()
        self._warned_goal: dict[str, int] = {}
        self._triggers: list[tuple[str, int]] = []

    @property
    def wingbrains(self) -> tuple[Wingbrain, ...]:
        return tuple(self._wingbrains.values())

    @property
    def view(self) -> tuple[dict[str, object], ...]:
        """The running wingbrains as of the last poll: flight number, unit,
        type, goal and how many contacts its belief holds."""
        return self._view

    def status(self, flight_number: int) -> str:
        """Capture a radio report from the latest mission-matched crew poll."""
        for brain in self._wingbrains.values():
            if brain.number == flight_number:
                fields = self.status_fields(brain)
                samples = (self._unit_velocity or {}).get("samples")
                sample = (
                    samples.get(brain.unit_name) if isinstance(samples, dict) else None
                )
                return status_report(fields, sample if fields is not None else None)
        return status_report(None, None)

    def status_fields(self, brain: Wingbrain) -> dict[str, Any] | None:
        """Latest usable own-aircraft telemetry for a current wingbrain."""
        snapshot = self._unit_velocity or {}
        sidecar = snapshot.get("wingman_status")
        received = nonnegative_number(snapshot.get("received_wall_clock_s"))
        if (
            self._wingbrains.get(brain.unit_name) is not brain
            or self._sequence is None
            or not isinstance(sidecar, dict)
            or sidecar.get("sequence") != self._sequence
            or received is None
            or not 0 <= time.time() - received <= STATUS_MAX_AGE_S
        ):
            return None
        wingmen = sidecar.get("wingmen")
        fields = wingmen.get(brain.unit_name) if isinstance(wingmen, dict) else None
        return fields if isinstance(fields, dict) else None

    def submit(self, data: Mapping[str, object]) -> dict[str, object]:
        """Queue one command. `{"ok": True, "numbers": [...]}` with the
        flight numbers it addresses, or `{"ok": False, "reason":
        "NO_WINGMAN" | "NO_SUCH_WINGMAN"}`; raises `WingmanCommandError` for
        a malformed one."""
        command = parse_command(data)
        numbers = sorted(int(str(entry["number"])) for entry in self._view)
        if not numbers:
            return {"ok": False, "reason": "NO_WINGMAN"}
        if command.number is not None and command.number not in numbers:
            return {"ok": False, "reason": "NO_SUCH_WINGMAN"}
        self._commands.put(command)
        return {
            "ok": True,
            "numbers": numbers if command.number is None else [command.number],
        }

    def take_triggers(self) -> list[tuple[str, int]]:
        """The wingman triggers recorded since the last call, as `(trigger,
        flight number)` in the order they happened. Poll thread only."""
        triggers, self._triggers = self._triggers, []
        return triggers

    def poll(self, mission_sequence: int | None, now: float) -> None:
        """One crew poll. `mission_sequence` is body-layer's current
        mission-start sequence (`None` before any); `now` is
        `time.monotonic()`."""
        self._unit_velocity = None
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
        self._sequence = mission_sequence
        wanted, reason = _wanted_members(roster, mission_sequence)
        wanted = {
            name: member
            for name, member in wanted.items()
            if name not in self._finished
        }
        for name in [n for n in self._wingbrains if n not in wanted]:
            self._stop(name, reason)
        for index, (name, (unit_type, number)) in enumerate(wanted.items()):
            if name not in self._wingbrains:
                offset = WINGBRAIN_TICK_S * index / max(len(wanted), 1)
                self._wingbrains[name] = Wingbrain(
                    name,
                    unit_type,
                    number=number,
                    next_tick_at=now + offset,
                    belief=self._belief,
                    target_objects=self._target_objects,
                )
                logger.info("wingbrain started: %s (%s, #%d)", name, unit_type, number)
                self._triggers.append((WINGMAN_START, number))

        self._drain_commands()
        if self._wingbrains:
            self._tick(now)
        self._publish()

    def stop_all(self, reason: str) -> None:
        self._unit_velocity = None
        for name in list(self._wingbrains):
            self._stop(name, reason)
        self._publish()

    def shutdown(self) -> None:
        """Send every wingman flying a goal back to formation, once, then
        stop all wingbrains."""
        for brain in self._wingbrains.values():
            if brain.goal is not None and brain.goal.kind != "rejoin":
                brain.command(WingmanCommand(kind="rejoin"))
                self._send(brain)
        self.stop_all("body-layer stopping")

    def _drain_commands(self) -> None:
        while True:
            try:
                command = self._commands.get_nowait()
            except queue.Empty:
                return
            for brain in self._wingbrains.values():
                if command.number in (None, brain.number) and brain.command(command):
                    self._send(brain)

    def _tick(self, now: float) -> None:
        world_objects = _degradable(self._feeds.get_world_objects_latest)
        unit_velocity = _degradable(self._feeds.get_unit_velocity_latest)
        self._unit_velocity = unit_velocity
        theatre = self._theatre()
        for name, brain in list(self._wingbrains.items()):
            if now < brain.next_tick_at:
                continue
            brain.next_tick_at += WINGBRAIN_TICK_S
            if brain.next_tick_at <= now:
                brain.next_tick_at = now + WINGBRAIN_TICK_S
            brain.tick(world_objects, unit_velocity, now, theatre)
            self._triggers.extend(
                (trigger, brain.number) for trigger in brain.take_triggers()
            )
            if brain.gone:
                self._finished.add(name)
                self._stop(name, "wingman gone")
                self._triggers.append((WINGMAN_LOST, brain.number))
                continue
            self._send(brain)

    def _send(self, brain: Wingbrain) -> None:
        if self._sequence is None:
            return
        message = brain.outgoing(self._sequence)
        if message is None:
            return
        try:
            self._feeds.post_wingman_goal(message)
        except AircraftLayerError as exc:
            # One warning per goal; the next tick resends anyway.
            if self._warned_goal.get(brain.unit_name) != brain.goal_id:
                self._warned_goal[brain.unit_name] = brain.goal_id or 0
                logger.warning(
                    "wingman %d goal %s not sent: %s", brain.number, brain.goal_id, exc
                )

    def _publish(self) -> None:
        self._view = tuple(
            {
                "number": brain.number,
                "unit_name": brain.unit_name,
                "unit_type": brain.unit_type,
                "target": brain.target_contact,
                "goal": brain.goal.describe() if brain.goal is not None else None,
                "belief_contacts": (
                    len(brain.belief.contacts) if brain.belief is not None else 0
                ),
            }
            for brain in self._wingbrains.values()
        )

    def _stop(self, name: str, reason: str) -> None:
        brain = self._wingbrains.pop(name)
        self._warned_goal.pop(name, None)
        logger.info("wingbrain stopped: %s (%s)", brain.unit_name, reason)


def _wanted_members(
    roster: dict[str, Any] | None, mission_sequence: int | None
) -> tuple[dict[str, tuple[str, int]], str]:
    """AI members (unit name -> type and flight number) the current mission
    wants, and the reason any other running wingbrain stops."""
    if roster is None or mission_sequence is None:
        return {}, "no flight roster"
    if roster.get("sequence") != mission_sequence:
        return {}, "new mission"
    if roster.get("phase") == "stop":
        return {}, "mission stopped"
    members = roster.get("members")
    if roster.get("phase") != "roster" or not isinstance(members, list):
        return {}, "no flight roster"
    wanted: dict[str, tuple[str, int]] = {}
    for member in members:
        if not isinstance(member, dict) or member.get("human") is not False:
            continue
        name, unit_type = member.get("unit_name"), member.get("unit_type")
        number = member.get("number")
        if (
            isinstance(name, str)
            and name
            and isinstance(unit_type, str)
            and isinstance(number, int)
            and not isinstance(number, bool)
        ):
            wanted[name] = (unit_type, number)
    return wanted, "left the flight roster"


def _degradable(read: Callable[[], Any]) -> dict[str, Any] | None:
    """A feed read that degrades to `None` on failure: a missing feed
    leaves state unchanged and proves no wingman gone."""
    try:
        result = read()
    except AircraftLayerError:
        return None
    return result if isinstance(result, dict) else None
