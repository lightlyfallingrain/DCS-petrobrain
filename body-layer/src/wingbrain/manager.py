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

import itertools
import logging
import math
import time
from collections import Counter, deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import partial
from threading import Lock, RLock
from typing import TYPE_CHECKING, Any, Final, Protocol

import tuning
from aircraft_client import AircraftLayerError
from dcs_coords import dcs_to_wgs84
from perception.association import WorldObjectCandidate
from perception.motion import MOTION_VELOCITY_MAX_SKEW_S
from perception.unit_sight import (
    UnitAssociationHistory,
    UnitSight,
    follows_cutover,
    mission_ids_by_object,
)
from perception.wingman_source import FOLLOW_UP_MAX_AGE_S
from wingbrain.commands import (
    MAX_COORD_ABS_M,
    MAX_FLIGHT_NUMBER,
    MAX_UNIT_ID,
    CannotFill,
    Goal,
    WingmanCommand,
    WingmanCommandError,
    parse_command,
    resolve,
)
from wingbrain.contact_view import WingmanContactView, contact_view
from wingbrain.formation import (
    CONTROLLER,
    SPACING_FACTORS,
    follow_goal,
    formation_lead,
    formation_slot,
    supports_shape,
    valid_formation,
)
from wingbrain.formation_recovery import FormationRecovery, grid_offset
from wingbrain.sightlines import SightlineFeeds, WingmanSightlines
from wingbrain.status import nonnegative_number, status_report
from wingbrain.triggers import (
    WINGMAN_LOST,
    WINGMAN_NO_VISUAL,
    WINGMAN_RECOVERY_UPDATE,
    WINGMAN_START,
)
from wingbrain.wingbrain import ARRIVAL_RADIUS_M, Wingbrain, WingmanState, grid_frame

if TYPE_CHECKING:
    from belief.contacts import ContactStore
    from perception.source import OwnshipState
    from perception.wingman_source import ModeledFlare, VisualSighting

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


#: World objects and pilot telemetry have independent poll clocks.
WORLD_SAMPLE_MAX_SKEW_S: Final[float] = tuning.real(
    "wingbrain.manager.WORLD_SAMPLE_MAX_SKEW_S",
    3.0,
    lo=1.0,
    hi=10.0,
    status="judgement",
)


def _world_sample_matches_clock(now_sim: float | None, world_time: float) -> bool:
    return now_sim is None or abs(now_sim - world_time) <= WORLD_SAMPLE_MAX_SKEW_S


@dataclass(frozen=True)
class _PublishedFlight:
    rows: tuple[dict[str, object], ...] = ()
    members: tuple[Wingbrain, ...] = ()


@dataclass(frozen=True)
class _UnitSightSnapshot:
    sequence: int | None
    mission_receipt: float
    t_sim: float
    rows: tuple[tuple[Wingbrain, UnitSight], ...]


@dataclass(frozen=True)
class _QueuedCommand:
    command: WingmanCommand
    recipients: tuple[Wingbrain, ...]
    element: bool = False


@dataclass(frozen=True)
class _QueuedDetach:
    recipients: tuple[Wingbrain, ...]
    courses: tuple[Goal | None, ...]


@dataclass(frozen=True)
class _Element:
    members: tuple[Wingbrain, ...]
    goals: tuple[Goal | None, Goal | None]


@dataclass(frozen=True)
class _FormationAssignment:
    lead_slot: int | None = None
    lead_unit_id: int | None = None
    position: tuple[int, int, int] | None = None
    follow_in_element: bool = False


@dataclass(frozen=True)
class _FormationFlight:
    sequence: int
    members: tuple[Wingbrain, ...]
    slots: dict[int, int | None]
    player: int | None
    player_name: str | None
    four_ship: bool
    category: str


@dataclass(frozen=True)
class _PendingFormation:
    flight: _FormationFlight
    shape: str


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
        *,
        sightline_feeds: SightlineFeeds | None = None,
        visual_rejoin: bool = True,
    ) -> None:
        self._feeds = feeds
        self._theatre = theatre
        self._sightlines = (
            WingmanSightlines(sightline_feeds) if sightline_feeds is not None else None
        )
        # The pre-WB-B12 goal fixtures can exercise the original controller in
        # isolation. Missing sightline transport never disables the runtime gate.
        self._visual_rejoin = visual_rejoin
        self._recovery: dict[Wingbrain, FormationRecovery] = {}
        self._recovery_ids = itertools.count(1)
        self.recovery_effects: Callable[[], tuple[ModeledFlare, ...]] = tuple
        self._wingbrains: dict[str, Wingbrain] = {}
        self._finished: set[str] = set()
        self._finished_sequence: int | None = None
        self._link_down_since: float | None = None
        self._mission_receipt: float | None = None
        self._min_roster_receipt: float | None = None
        self._sequence: int | None = None
        self._unit_velocity: dict[str, Any] | None = None
        self._unit_velocity_request_started_s: float | None = None
        self._commands: deque[_QueuedCommand | _QueuedDetach] = deque()
        self._four_ship = False
        self._element: _Element | None = None
        self._formation = ("wedge", "normal")
        self._formation_requested = False
        self._formation_revision = 0
        self._pending_formation: _PendingFormation | None = None
        self._formation_flight: _FormationFlight | None = None
        self._formation_assignments: dict[Wingbrain, _FormationAssignment] = {}
        self._detached: set[Wingbrain] = set()
        self._command_lock = RLock()
        self._preset_lock = Lock()
        self._published = _PublishedFlight()
        self._candidate_key: tuple[str, float, float | None] | None = None
        self._candidates: tuple[WorldObjectCandidate, ...] = ()
        self._roster_started_at: float | None = None
        self.player_number: int | None = None
        # Rules on other threads read one snapshot with its mission sequence.
        self._rule_unit_ids: (
            tuple[int, int | None, tuple[tuple[int, int], ...]] | None
        ) = None
        self._unit_sight: _UnitSightSnapshot | None = None
        self._unit_associations = UnitAssociationHistory()
        self._warned_goal: dict[str, int] = {}
        self._triggers: list[tuple[str, int]] = []

    @property
    def wingbrains(self) -> tuple[Wingbrain, ...]:
        return tuple(self._wingbrains.values())

    @property
    def view(self) -> tuple[dict[str, object], ...]:
        """The running wingbrains as of the last poll: flight number, unit,
        type, goal and how many contacts its belief holds."""
        return self._published.rows

    def rule_view(self) -> tuple[dict[str, object], ...]:
        """On the poll thread, include earlier target commands awaiting application."""
        published = self._published
        with self._command_lock:
            pending = {
                brain: entry.command.contact
                for entry in self._commands
                if isinstance(entry, _QueuedCommand)
                and entry.command.kind == "set_target"
                for brain in entry.recipients
            }
        return tuple(
            {**row, "target": pending[brain]} if brain in pending else row
            for row, brain in zip(published.rows, published.members, strict=True)
        )

    def rule_unit_ids(
        self, mission_sequence: int | None
    ) -> tuple[int | None, tuple[tuple[int, int], ...]]:
        """Player ID and active wingmen's (flight number, unit ID) pairs."""
        snapshot = self._rule_unit_ids
        if snapshot is None or snapshot[0] != mission_sequence:
            return None, ()
        _, player_unit_id, wingbrain_ids = snapshot
        return player_unit_id, wingbrain_ids

    def belief(self, number: int) -> ContactStore | None:
        """The addressed wingman's store. Rule dispatch uses the poll thread."""
        brain = self._for_number(number)
        return brain.belief if brain is not None else None

    def has_target(self, number: int, contact_id: str, now_sim: float | None) -> bool:
        brain = self._for_number(number)
        return brain is not None and bool(brain.target_objects(contact_id, now_sim))

    def aircraft_type(self, number: int) -> str | None:
        brain = self._for_number(number)
        return brain.unit_type if brain is not None and not brain.gone else None

    def _for_number(self, number: int) -> Wingbrain | None:
        return next(
            (brain for brain in self._wingbrains.values() if brain.number == number),
            None,
        )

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
        if (
            self._wingbrains.get(brain.unit_name) is not brain
            or self._sequence is None
            or not isinstance(sidecar, dict)
            or sidecar.get("sequence") != self._sequence
            or not self._status_snapshot_is_fresh(snapshot)
        ):
            return None
        wingmen = sidecar.get("wingmen")
        fields = wingmen.get(brain.unit_name) if isinstance(wingmen, dict) else None
        return fields if isinstance(fields, dict) else None

    def _status_snapshot_is_fresh(self, snapshot: dict[str, Any]) -> bool:
        if "observation_age_s" not in snapshot:
            received = nonnegative_number(snapshot.get("received_wall_clock_s"))
            return (
                received is not None and 0 <= time.time() - received <= STATUS_MAX_AGE_S
            )

        age = snapshot["observation_age_s"]
        started = self._unit_velocity_request_started_s
        if (
            isinstance(age, bool)
            or not isinstance(age, int | float)
            or not 0 <= age <= STATUS_MAX_AGE_S
            or started is None
        ):
            return False
        # The full request interval conservatively bounds elapsed time since
        # the collector measured the age and includes any delay before use.
        elapsed = time.monotonic() - started
        return 0 <= elapsed <= STATUS_MAX_AGE_S - age

    def submit(
        self,
        data: Mapping[str, object],
        *,
        eligible: frozenset[int] | None = None,
    ) -> dict[str, object]:
        """Queue one command. `{"ok": True, "numbers": [...]}` with the
        flight numbers it addresses, or `{"ok": False, "reason":
        "NO_WINGMAN" | "NO_SUCH_WINGMAN"}`; raises `WingmanCommandError` for
        a malformed one."""
        command = parse_command(data)
        if command.kind == "set_target" and command.number is None:
            raise WingmanCommandError(
                "'number' is required for a wingman's local contact"
            )
        members = self._published.members
        if not members:
            return {"ok": False, "reason": "NO_WINGMAN"}
        recipients = tuple(
            brain
            for brain in members
            if command.number in (None, brain.number)
            and (eligible is None or brain.number in eligible)
        )
        if not recipients:
            return {"ok": False, "reason": "NO_SUCH_WINGMAN"}
        with self._command_lock:
            self._commands.append(_QueuedCommand(command, recipients))
        return {"ok": True, "numbers": sorted(brain.number for brain in recipients)}

    def submit_rule(
        self,
        data: dict[str, object],
        sequence: int | None,
        recipients: frozenset[int] | None = None,
        four_heard: bool | None = None,
    ) -> dict[str, object]:
        with self._command_lock:
            flight = self._formation_flight
            if data.get("kind") == "rejoin" and (
                flight is None or flight.sequence != sequence
            ):
                return {"ok": False, "reason": "NOT_READY"}
            if recipients is None:
                return self.submit(data)
            return self.submit_radio(data, recipients, four_heard)

    def submit_radio(
        self,
        data: dict[str, object],
        recipients: frozenset[int],
        four_heard: bool | None,
    ) -> dict[str, object]:
        """Preserve the radio audience and queue one batch for one order."""
        if (
            four_heard is not None
            and 3 in recipients
            and data.get("number") in (None, 3)
            and data.get("kind") in ("fly", "rejoin")
            and self._four_ship
        ):
            element_order = {**data, "number": 3}
            if CONTROLLER == 2:
                return self.submit(element_order, eligible=recipients)
            return self._submit_element(element_order, four_heard)
        unavailable: dict[str, object] = {"ok": False, "reason": "NO_WINGMAN"}
        if not recipients or ("number" in data and data["number"] not in recipients):
            return unavailable
        if len(recipients) == 1 and "number" not in data:
            data = {**data, "number": next(iter(recipients))}
        result = self.submit(data, eligible=recipients)
        return result if result["ok"] else unavailable

    def _submit_element(
        self, data: Mapping[str, object], four_heard: bool
    ) -> dict[str, object]:
        """Queue paired steering from the radio/action boundary on the poll thread.

        Failed pair admission does not fall back to Three alone.
        """
        command = parse_command(data)
        three, four = self._for_number(3), self._for_number(4)
        if (
            not four_heard
            or three is None
            or four is None
            or self._link_down_since is not None
            or (
                command.kind != "rejoin"
                and (three in self._detached or four in self._detached)
            )
            or not self._element_ready((three, four), None)
        ):
            return {"ok": False, "reason": "ELEMENT_UNAVAILABLE"}
        with self._command_lock:
            self._commands.append(_QueuedCommand(command, (three, four), element=True))
        return {"ok": True, "numbers": [3, 4]}

    def take_triggers(self) -> list[tuple[str, int]]:
        """The wingman triggers recorded since the last call, as `(trigger,
        flight number)` in the order they happened. Poll thread only."""
        triggers, self._triggers = self._triggers, []
        return triggers

    def poll(
        self,
        mission_sequence: int | None,
        now: float,
        now_sim: float | None = None,
        *,
        mission_receipt: float | None = None,
    ) -> bool:
        """Poll the current mission and return whether it has running wingbrains.

        `now` is monotonic time and `now_sim` is the player telemetry clock.
        If the roster feed is unreachable, return False even while the old
        wingbrains are retained for the link-loss grace period.
        """
        self._unit_velocity = None
        self._unit_velocity_request_started_s = None
        if mission_sequence != self._sequence:
            self._min_roster_receipt = None
            self.player_number = None
        elif (
            mission_receipt is not None
            and self._mission_receipt is not None
            and mission_receipt != self._mission_receipt
        ):
            self._min_roster_receipt = mission_receipt
            self._finished_sequence = None
            self.stop_all("new mission")
        self._mission_receipt = mission_receipt
        try:
            roster = self._feeds.get_flight_roster_latest()
        except AircraftLayerError:
            self._rule_unit_ids = None
            self._unit_sight = None
            with self._command_lock:
                self._formation_flight = None
                self._pending_formation = None
            if self._link_down_since is None:
                self._link_down_since = now
            elif now - self._link_down_since >= LINK_LOSS_STOP_S:
                self.stop_all("aircraft layer unreachable")
            return False
        self._link_down_since = None

        if mission_sequence != self._finished_sequence:
            self.stop_all("new mission")
            self._candidate_key = None
            self._candidates = ()
            self._roster_started_at = None
            self._finished.clear()
            self._finished_sequence = mission_sequence
        self._sequence = mission_sequence
        if self._min_roster_receipt is not None and (
            roster is None
            or (received := nonnegative_number(roster.get("received_wall_clock_s")))
            is None
            or received < self._min_roster_receipt
        ):
            roster = None
        wanted, reason = _wanted_members(roster, mission_sequence)
        self.player_number = _player_number(roster, mission_sequence)
        self._four_ship = bool(wanted) and _player_leads_four_ship(roster)
        if wanted and self._roster_started_at is None and roster is not None:
            self._roster_started_at = nonnegative_number(
                roster.get("received_wall_clock_s")
            )
        wanted = {
            name: member
            for name, member in wanted.items()
            if name not in self._finished
        }
        for name, brain in list(self._wingbrains.items()):
            if wanted.get(name) != (brain.unit_type, brain.number):
                self._stop(name, reason)
        for index, (name, (unit_type, number)) in enumerate(wanted.items()):
            if name not in self._wingbrains:
                offset = WINGBRAIN_TICK_S * index / max(len(wanted), 1)
                self._wingbrains[name] = Wingbrain(
                    name,
                    unit_type,
                    number=number,
                    next_tick_at=now + offset,
                )
                logger.info("wingbrain started: %s (%s, #%d)", name, unit_type, number)
                self._triggers.append((WINGMAN_START, number))

        if (
            mission_sequence is not None
            and roster is not None
            and roster.get("sequence") == mission_sequence
            and roster.get("phase") == "roster"
        ):
            category = roster.get("category")
            player_name = roster.get("player_unit")
            flight = _FormationFlight(
                mission_sequence,
                self.wingbrains,
                _formation_slots(roster, self.player_number),
                self.player_number,
                player_name if isinstance(player_name, str) else None,
                self._four_ship,
                category if isinstance(category, str) else "",
            )
        else:
            flight = None
        with self._command_lock:
            self._formation_flight = flight
            if flight is None:
                self._formation = ("wedge", "normal")
                self._formation_requested = False
                self._pending_formation = None

        for brain in self._release_superseded_element():
            self._send(brain)
        self._drain_commands(now_sim)
        if self._wingbrains:
            self._tick(now, now_sim)
        else:
            self._unit_sight = None
            if self._sightlines is not None:
                self._sightlines.reset()
        self._flush_formation()
        self._publish()
        if (
            mission_sequence is not None
            and roster is not None
            and roster.get("sequence") == mission_sequence
            and roster.get("phase") == "roster"
        ):
            self._rule_unit_ids = (
                mission_sequence,
                _unit_id(roster.get("player_unit_id")),
                self._active_member_ids(roster.get("members")),
            )
        else:
            self._rule_unit_ids = None

        return bool(self._wingbrains)

    def _active_member_ids(self, members: object) -> tuple[tuple[int, int], ...]:
        if not isinstance(members, list):
            return ()
        ids = {}
        for row in members:
            if not isinstance(row, dict) or row.get("human") is not False:
                continue
            name = row.get("unit_name")
            brain = self._wingbrains.get(name) if isinstance(name, str) else None
            number = row.get("number")
            unit_id = _unit_id(row.get("unit_id"))
            if (
                brain is not None
                and type(number) is int
                and brain.number == number
                and brain.unit_type == row.get("unit_type")
                and unit_id is not None
            ):
                ids[number] = unit_id
        return tuple(ids.items())

    def stop_all(self, reason: str) -> None:
        self._unit_velocity = None
        self._unit_velocity_request_started_s = None
        self.player_number = None
        self._rule_unit_ids = None
        self._unit_sight = None
        self._unit_associations.reset()
        self._element = None
        self._four_ship = False
        with self._command_lock:
            self._commands.clear()
            self._formation_flight = None
            self._pending_formation = None
            self._formation = ("wedge", "normal")
            self._formation_requested = False
            self._formation_assignments.clear()
        self._detached.clear()
        if self._sightlines is not None:
            self._sightlines.reset()
        for name in list(self._wingbrains):
            self._stop(name, reason)
        self._publish()

    def shutdown(self) -> None:
        """Send every wingman flying a goal back to formation, once, then
        stop all wingbrains."""
        for brain in self._wingbrains.values():
            if brain in self._detached or (
                brain.goal is not None
                and (brain.goal.kind != "rejoin" or self._guarded(brain))
            ):
                self._detached.discard(brain)
                brain.command(WingmanCommand(kind="rejoin"))
                self._send(brain, release=True)
        self.stop_all("body-layer stopping")

    def _drain_commands(self, now_sim: float | None) -> None:
        while True:
            with self._command_lock:
                if not self._commands:
                    return
                entry = self._commands.popleft()
            if isinstance(entry, _QueuedDetach):
                self._apply_detach(entry)
                continue
            command, recipients = entry.command, entry.recipients
            if entry.element:
                self._apply_element(command, recipients, now_sim)
                continue
            changed = []
            for brain in recipients:
                if self._wingbrains.get(brain.unit_name) is not brain:
                    continue
                state = brain.state
                if (
                    command.kind == "break_turn"
                    and state is not None
                    and not _world_sample_matches_clock(now_sim, state.dcs_model_time_s)
                ):
                    logger.warning(
                        "wingman %d (%s): break_turn dropped: flight state out of sync",
                        brain.number,
                        brain.unit_name,
                    )
                    continue
                with brain.contact_state_lock:
                    applied = brain.command(command, now_sim)
                if applied:
                    self._recovery.pop(brain, None)
                    if command.kind == "rejoin":
                        self._detached.discard(brain)
                    changed.append(brain)
            for brain in (*changed, *self._release_superseded_element()):
                self._send(brain)

    def _apply_detach(self, entry: _QueuedDetach) -> None:
        changed = []
        for brain, course in zip(entry.recipients, entry.courses, strict=True):
            if self._wingbrains.get(brain.unit_name) is not brain:
                continue
            idle = self._formation_idle(brain)
            self._detached.add(brain)
            self._recovery.pop(brain, None)
            if course is not None and idle:
                brain.adopt_flight_goal(course)
                changed.append(brain)
        for brain in (*changed, *self._release_superseded_element()):
            self._send(brain)

    def _element_ready(
        self, members: tuple[Wingbrain, ...], now_sim: float | None
    ) -> bool:
        for brain in members:
            state = brain.state
            if (
                self._wingbrains.get(brain.unit_name) is not brain
                or brain.gone
                or state is None
                or state.life is None
                or not math.isfinite(state.life)
                or state.life <= 0
                or not _world_sample_matches_clock(now_sim, state.dcs_model_time_s)
            ):
                return False
        return True

    def _apply_element(
        self,
        command: WingmanCommand,
        members: tuple[Wingbrain, ...],
        now_sim: float | None,
    ) -> None:
        if (
            not self._four_ship
            or not self._element_ready(members, now_sim)
            or (
                command.kind != "rejoin"
                and any(brain in self._detached for brain in members)
            )
        ):
            logger.warning("second element %s dropped: pair unavailable", command.kind)
            return
        three = members[0]
        try:
            goal = resolve(command, three.goal, three.state)
        except (CannotFill, OverflowError, ValueError) as exc:
            logger.warning("second element %s dropped: %s", command.kind, exc)
            return
        four = members[1]
        if command.kind == "rejoin":
            for brain in members:
                self._detached.discard(brain)
        wing_goal = goal
        if CONTROLLER == 1:
            with self._command_lock:
                formation = self._formation
                assignment = self._formation_assignments.get(four)
                flight = self._formation_flight
            wing_goal = follow_goal(4, *formation)
            if (
                assignment is not None
                and assignment.follow_in_element
                and flight is not None
            ):
                wing_goal = (
                    self._assigned_goal(4, assignment, flight, formation) or wing_goal
                )
        self._recovery.pop(three, None)
        if command.kind == "rejoin":
            self._recovery.pop(four, None)
        three.adopt_flight_goal(goal)
        if wing_goal.kind != "follow" or wing_goal != four.goal:
            four.adopt_flight_goal(wing_goal)
        assert four.goal is not None
        self._element = (
            _Element(members, (goal, four.goal)) if goal.kind == "fly" else None
        )
        for brain in members:
            self._send(brain)

    def _release_superseded_element(self) -> tuple[Wingbrain, ...]:
        """Retire only still-paired goals after a replacement or roster loss."""
        element = self._element
        if element is None:
            return ()
        three, four = element.members
        lead, follow = element.goals
        lead = (
            lead
            if lead is not None
            and three.goal is lead
            and self._wingbrains.get(three.unit_name) is three
            else None
        )
        follow = (
            follow
            if follow is not None
            and four.goal is follow
            and self._wingbrains.get(four.unit_name) is four
            else None
        )
        if self._four_ship:
            self._element = (
                _Element(element.members, (lead, follow))
                if lead is not None or follow is not None
                else None
            )
            return ()
        self._element = None
        remaining = tuple(
            brain
            for brain, goal in zip(element.members, (lead, follow), strict=True)
            if goal is not None
        )
        for brain in remaining:
            brain.adopt_flight_goal(Goal(kind="rejoin"))
        return remaining

    def _attitude_for(
        self, name: str, world_time: float | None
    ) -> tuple[float, float] | None:
        snapshot = self._unit_velocity or {}
        sidecar = snapshot.get("wingman_attitude")
        sample_time = nonnegative_number(snapshot.get("dcs_model_time_s"))
        received = nonnegative_number(snapshot.get("received_wall_clock_s"))
        if (
            world_time is None
            or sample_time is None
            or abs(sample_time - world_time) > MOTION_VELOCITY_MAX_SKEW_S
            or self._sequence is None
            or not isinstance(sidecar, dict)
            or type(sidecar.get("sequence")) is not int
            or sidecar["sequence"] != self._sequence
            or (
                self._roster_started_at is not None
                and (received is None or received < self._roster_started_at)
            )
        ):
            return None
        wingmen = sidecar.get("wingmen")
        fields = wingmen.get(name) if isinstance(wingmen, dict) else None
        if not isinstance(fields, dict):
            return None
        pitch, bank = fields.get("pitch_rad"), fields.get("bank_rad")
        if (
            not isinstance(pitch, (int, float))
            or not isinstance(bank, (int, float))
            or isinstance(pitch, bool)
            or isinstance(bank, bool)
            or not -math.pi / 2 <= pitch <= math.pi / 2
            or not -math.pi <= bank <= math.pi
        ):
            return None
        return float(pitch), float(bank)

    def _tick(self, now: float, now_sim: float | None) -> None:
        world_objects = _degradable(self._feeds.get_world_objects_latest)
        request_started_s = time.monotonic()
        unit_velocity = _degradable(self._feeds.get_unit_velocity_latest)
        self._unit_velocity = unit_velocity
        self._unit_velocity_request_started_s = (
            request_started_s if unit_velocity is not None else None
        )
        theatre = self._theatre()
        world_payload = world_objects or {}
        world_time = nonnegative_number(world_payload.get("dcs_model_time_s"))
        received_at = nonnegative_number(world_payload.get("received_wall_clock_s"))
        candidates = None
        if (
            theatre is not None
            and world_time is not None
            and _world_sample_matches_clock(now_sim, world_time)
            and (
                self._roster_started_at is None
                or (received_at is not None and received_at >= self._roster_started_at)
            )
        ):
            key = (theatre, world_time, received_at)
            if self._candidate_key != key:
                self._candidates = _decode_candidates(world_objects, theatre)
                self._candidate_key = key
            candidates = self._candidates
        receipt = self._mission_receipt
        mission_ids = (
            mission_ids_by_object(
                world_objects,
                unit_velocity,
                receipt,
                now_sim,
                WORLD_SAMPLE_MAX_SKEW_S,
                MOTION_VELOCITY_MAX_SKEW_S,
            )
            if candidates is not None and now_sim is not None
            else {}
        )
        if candidates is not None and world_objects is not None and now_sim is not None:
            cutovers = self._unit_associations.cutovers(
                world_objects,
                unit_velocity,
                mission_ids,
                now_sim,
                WORLD_SAMPLE_MAX_SKEW_S,
            )
            if cutovers:
                candidates = tuple(
                    candidate
                    for candidate in candidates
                    if (cutover := cutovers.get(candidate.object_id)) is None
                    or follows_cutover(world_objects, cutover)
                )
        due = tuple(
            brain for brain in self._wingbrains.values() if now >= brain.next_tick_at
        )
        sightlines = self._sightlines
        if sightlines is not None:
            if (
                world_objects is not None
                and candidates is not None
                and world_time is not None
            ):
                sightlines.begin(
                    world_objects,
                    candidates,
                    world_time,
                    self._roster_started_at,
                    self.wingbrains,
                    due,
                    mission_ids=mission_ids,
                )
            else:
                sightlines.reset()
        with self._command_lock:
            assignments = self._formation_assignments.copy()
            flight = self._formation_flight
        flares = self.recovery_effects() if self._visual_rejoin and due else ()
        for brain in due:
            name = brain.unit_name
            brain.next_tick_at += WINGBRAIN_TICK_S
            if brain.next_tick_at <= now:
                brain.next_tick_at = now + WINGBRAIN_TICK_S
            with brain.contact_state_lock:
                brain.tick(
                    world_objects,
                    unit_velocity,
                    now,
                    theatre,
                    candidates=candidates,
                    attitude_rad=self._attitude_for(name, world_time),
                    lead_ids=self._visual_ids(brain)
                    if self._visual_rejoin
                    else frozenset(),
                    lead_sightline=partial(sightlines.check, brain, independent=True)
                    if sightlines is not None and self._visual_rejoin
                    else None,
                    flares=flares,
                    flare_visibility_m=sightlines.flare_visibility(world_time)
                    if sightlines is not None and flares
                    else None,
                    point_sightline=partial(sightlines.check_point, brain)
                    if sightlines is not None and flares
                    else None,
                    detached=brain in self._detached
                    or (
                        self._element is not None
                        and self._element.goals[1] is not None
                        and brain is self._element.members[1]
                    )
                    or (
                        (assignment := assignments.get(brain)) is not None
                        and assignment.lead_unit_id is not None
                        and flight is not None
                        and assignment.lead_unit_id not in flight.slots.values()
                    ),
                    belief_time=now_sim if now_sim is not None else world_time,
                    mission_ids=mission_ids,
                    sightline=partial(sightlines.check, brain)
                    if sightlines is not None
                    else None,
                )
            self._triggers.extend(
                (trigger, brain.number) for trigger in brain.take_triggers()
            )
            if brain.gone:
                self._finished.add(name)
                self._stop(name, "wingman gone")
                self._triggers.append((WINGMAN_LOST, brain.number))
        released = self._release_superseded_element()
        if self._visual_rejoin:
            self._update_visual_formation(
                now_sim if now_sim is not None else world_time,
                observations_ready=candidates is not None and sightlines is not None,
            )
        else:
            self._update_formation(now_sim)
        for brain in due:
            if not brain.gone:
                self._send(brain)
        for brain in released:
            if brain not in due:
                self._send(brain)
        self._publish_unit_sight(candidates, mission_ids, now_sim, world_time, receipt)
        if sightlines is not None:
            sightlines.send()

    def _publish_unit_sight(
        self,
        candidates: tuple[WorldObjectCandidate, ...] | None,
        mission_ids: dict[int, int],
        now_sim: float | None,
        world_time: float | None,
        receipt: float | None,
    ) -> None:
        targets = tuple(
            candidate
            for candidate in candidates or ()
            if candidate.object_id in mission_ids
        )
        current_names = {
            candidate.object_id: candidate.unit_name for candidate in candidates or ()
        }
        rows: list[tuple[Wingbrain, UnitSight]] = []
        sightlines = self._sightlines
        for brain in self._wingbrains.values():
            pose = brain.rule_sight_pose
            if (
                pose is None
                or now_sim is None
                or brain.gone
                or current_names.get(pose[0]) != brain.unit_name
                or not _world_sample_matches_clock(now_sim, pose[1].t_sim)
                or (
                    brain.state is not None
                    and brain.state.life is not None
                    and brain.state.life <= 0
                )
            ):
                brain.perception.retain_current_detections((), {}, observer=None)
                continue
            own_id, ownship, has_attitude = pose
            detected = brain.perception.retain_current_detections(
                targets, mission_ids, observer=(own_id, mission_ids.get(own_id))
            )
            visible = (
                sightlines.rule_visible_units(brain, ownship, own_id, targets)
                if sightlines is not None
                and has_attitude
                and self._attitude_for(brain.unit_name, world_time) is not None
                else frozenset()
            )
            if visible or detected:
                rows.append((brain, UnitSight(visible=visible, detected=detected)))
        self._unit_sight = (
            _UnitSightSnapshot(self._sequence, receipt, world_time, tuple(rows))
            if receipt is not None and world_time is not None and rows
            else None
        )

    def _formation_idle(self, brain: Wingbrain) -> bool:
        recovery = self._recovery.get(brain)
        return _formation_free(brain) or (
            recovery is not None
            and recovery.course is not None
            and brain.goal is recovery.course
        )

    def _guarded(self, brain: Wingbrain) -> bool:
        return self._visual_rejoin and (
            brain in self._formation_assignments
            or brain in self._recovery
            or (CONTROLLER == 1 and self._four_ship)
        )

    def _visual_target(
        self, brain: Wingbrain, *, commanded_rendezvous: bool = False
    ) -> Goal | None:
        flight = self._formation_flight
        if (
            flight is None
            or (brain in self._detached and not commanded_rendezvous)
            or not self._guarded(brain)
        ):
            return None
        assignment = self._formation_assignments.get(brain)
        element = self._element
        if (
            element is not None
            and brain is element.members[1]
            and element.goals[1] is not None
            and assignment is not None
            and not assignment.follow_in_element
        ):
            assignment = None
        recovery = self._recovery.get(brain)
        if recovery is not None and recovery.temporary_lead is not None:
            slot = recovery.temporary_lead
            absolute = _absolute_slot(brain.number, self._formation)
            reference = _absolute_slot(slot, self._formation)
            return Goal(
                kind="follow",
                lead_slot=slot,
                forward_m=(absolute.forward_m or 0) - (reference.forward_m or 0),
                right_m=(absolute.right_m or 0) - (reference.right_m or 0),
            )
        if assignment is not None:
            return self._assigned_goal(
                brain.number, assignment, flight, self._formation
            )
        if CONTROLLER == 1 and flight.four_ship:
            return follow_goal(brain.number, *self._formation)
        return None

    def _lead_identity(self, goal: Goal) -> tuple[int | None, int | None]:
        flight = self._formation_flight
        slot = goal.lead_slot or goal.leader
        unit = goal.lead_unit_id
        if flight is not None:
            if slot is None and unit is not None:
                slot = next(
                    (key for key, value in flight.slots.items() if value == unit), None
                )
            elif unit is None and slot is not None:
                unit = flight.slots.get(slot)
            if (
                unit is not None
                and sum(value == unit for value in flight.slots.values()) > 1
            ):
                unit = None
        return slot, unit

    def _visual_ids(self, brain: Wingbrain) -> frozenset[int]:
        target = self._visual_target(brain)
        if target is None or not self._formation_idle(brain):
            return frozenset()
        _, lead_id = self._lead_identity(target)
        flight = self._formation_flight
        recovery = self._recovery.get(brain)
        three_id = (
            flight.slots.get(3)
            if flight is not None
            and recovery is not None
            and recovery.temporary_lead is not None
            else None
        )
        return frozenset(value for value in (lead_id, three_id) if value is not None)

    def _ensure_recovery(self, brain: Wingbrain, target: Goal) -> FormationRecovery:
        identity = self._lead_identity(target)
        recovery = self._recovery.get(brain)
        if recovery is None or recovery.lead != identity:
            previous = recovery
            recovery = FormationRecovery(next(self._recovery_ids), identity)
            if previous is not None:
                recovery.temporary_lead = previous.temporary_lead
                recovery.course = previous.course
                recovery.point = previous.point
            self._recovery[brain] = recovery
        return recovery

    def _refresh_visual(
        self,
        brain: Wingbrain,
        target: Goal,
        recovery: FormationRecovery,
        now_sim: float | None,
    ) -> None:
        previous = recovery.visual
        identified_other = recovery.identified_other
        flight = self._formation_flight
        if recovery.temporary_lead is not None and flight is not None:
            three_id = flight.slots.get(3)
            if three_id is not None and recovery.three_visual is not None:
                identified_other = three_id, recovery.three_visual
        recovery.visual = (
            recovery.vision.update(
                brain.perception,
                recovery.lead[1],
                now_sim,
                expected=recovery.reported
                if _fresh_cue(recovery.reported_at, now_sim)
                else None,
                identified_other=identified_other,
            )
            if recovery.lead[1] is not None and now_sim is not None
            else None
        )
        if recovery.visual is not None:
            recovery.expected = (recovery.visual.x, recovery.visual.z)
            recovery.expected_at = recovery.visual.t_sim
            recovery.reported = None
            recovery.reported_at = None
            recovery.no_visual_sent = False
        elif previous is not None:
            recovery.episode = next(self._recovery_ids)
        if (
            recovery.visual is None
            and not recovery.no_visual_sent
            and recovery.point is None
        ):
            self._triggers.append((WINGMAN_NO_VISUAL, brain.number))
            recovery.no_visual_sent = True
        self._refresh_formation_capture(brain, target, recovery, now_sim)
        ready = recovery.can_handoff()
        if ready and not recovery.handoff_ready:
            self._triggers.append((WINGMAN_RECOVERY_UPDATE, brain.number))
        recovery.handoff_ready = ready

    def _refresh_formation_capture(
        self,
        brain: Wingbrain,
        target: Goal,
        recovery: FormationRecovery,
        now_sim: float | None,
    ) -> None:
        if recovery.temporary_lead is None:
            return
        state = brain.state
        lead = recovery.visual
        if (
            state is None
            or state.x_m is None
            or state.z_m is None
            or lead is None
            or now_sim is None
        ):
            # Missing visual interrupts dwell but cannot establish that Four
            # left the slot. Keep waiting until Three is seen settled.
            recovery.own_capture.interrupt()
        else:
            recovery.own_capture.observe(
                lead.t_sim,
                (state.x_m - lead.x, state.z_m - lead.z),
                grid_offset(
                    target, state.heading_true_rad + (state.grid_north_rad or 0.0)
                ),
            )
        flight = self._formation_flight
        three_id = flight.slots.get(3) if flight is not None else None
        cue = recovery.three_cue
        lead_id = recovery.lead[1]
        recovery.three_visual = (
            recovery.three_vision.update(
                brain.perception,
                three_id,
                now_sim,
                expected=cue[0]
                if cue is not None and _fresh_cue(cue[1], now_sim)
                else None,
                identified_other=(lead_id, lead)
                if lead_id is not None and lead is not None
                else None,
            )
            if three_id is not None and now_sim is not None
            else None
        )
        three = recovery.three_visual
        if three is not None:
            recovery.three_cue = None
        if three is None or lead is None or state is None:
            recovery.three_capture.clear()
        else:
            recovery.three_capture.observe(
                min(three.t_sim, lead.t_sim),
                (three.x - lead.x, three.z - lead.z),
                grid_offset(
                    _absolute_slot(3, self._formation),
                    state.heading_true_rad + (state.grid_north_rad or 0.0),
                    origin=_absolute_slot(recovery.temporary_lead, self._formation),
                ),
            )

    def _point_allows_join(self, brain: Wingbrain, recovery: FormationRecovery) -> bool:
        point = recovery.point
        if point is None:
            return True
        sighting = recovery.visual
        state = brain.state
        return (
            sighting is not None
            and state is not None
            and state.x_m is not None
            and state.z_m is not None
            and math.dist(point, (state.x_m, state.z_m)) <= ARRIVAL_RADIUS_M
            and math.dist(point, (sighting.x, sighting.z)) <= ARRIVAL_RADIUS_M
        )

    def _install_recovery_course(
        self, brain: Wingbrain, recovery: FormationRecovery, goal: Goal
    ) -> None:
        if goal.kind == "fly":
            state = brain.state
            if state is None or state.x_m is None or state.z_m is None:
                return
            x, z = round(state.x_m), round(state.z_m)
            if max(abs(x), abs(z)) > MAX_COORD_ABS_M:
                return
            # The recovery effector checks airborne state before taking over.
            goal = replace(goal, kind="recover_to", heading_deg=None, x=x, z=z)
        recovery.course = goal
        if goal != brain.goal:
            element = self._element
            brain.adopt_flight_goal(goal)
            if (
                element is not None
                and brain is element.members[1]
                and element.goals[1] is not None
            ):
                self._element = _Element(
                    element.members, (element.goals[0], brain.goal)
                )
            self._send(brain)
        else:
            recovery.course = brain.goal

    def _update_visual_formation(
        self, now_sim: float | None, *, observations_ready: bool
    ) -> None:
        for brain in self.wingbrains:
            if brain in self._detached:
                if self._formation_idle(brain):
                    course = self._detach_course(brain, now_sim)
                    if course is not None:
                        brain.adopt_flight_goal(course)
                        self._send(brain)
                continue
            if not self._formation_idle(brain):
                self._recovery.pop(brain, None)
                continue
            target = self._visual_target(brain)
            if target is None:
                recovery = self._recovery.get(brain)
                if recovery is not None:
                    recovery.visual = None
                    if recovery.course is None:
                        course = self._detach_course(
                            brain, now_sim, require_motion=False
                        )
                        if course is not None:
                            self._install_recovery_course(brain, recovery, course)
                continue
            recovery = self._ensure_recovery(brain, target)
            ready = self._element_ready((brain,), now_sim)
            self._refresh_visual(
                brain,
                target,
                recovery,
                now_sim if observations_ready and ready else None,
            )
            if (
                recovery.visual is not None
                and self._point_allows_join(brain, recovery)
                and ready
            ):
                recovery.point = None
                recovery.course = None
                if brain.goal != target:
                    element = self._element
                    brain.adopt_flight_goal(target)
                    if (
                        element is not None
                        and brain is element.members[1]
                        and element.goals[1] is not None
                    ):
                        self._element = _Element(
                            element.members, (element.goals[0], target)
                        )
                    self._send(brain)
            elif recovery.course is None:
                course = self._detach_course(brain, now_sim, require_motion=False)
                if course is not None:
                    self._install_recovery_course(brain, recovery, course)

    def recovery_status(self, number: int, now_sim: float | None) -> dict[str, object]:
        brain = self._for_number(number)
        recovery = self._recovery.get(brain) if brain is not None else None
        if recovery is None or brain is None or not self._formation_idle(brain):
            return {}
        visual = self._recovery_fresh(recovery.visual, now_sim)
        three_visual = self._recovery_fresh(recovery.three_visual, now_sim)
        status: dict[str, object] = {
            "episode": recovery.episode,
            "visual": visual,
            "established": recovery.own_capture.established,
            "three_visual": three_visual,
            "three_established": three_visual and recovery.three_capture.established,
            "waiting_at_point": recovery.point is not None,
        }
        if recovery.lead[0] is not None:
            status["lead"] = recovery.lead[0]
        if recovery.expected is not None and _fresh_cue(recovery.expected_at, now_sim):
            status["expected_x"], status["expected_z"] = recovery.expected
        return status

    @staticmethod
    def _recovery_fresh(sighting: VisualSighting | None, now_sim: float | None) -> bool:
        return (
            sighting is not None
            and now_sim is not None
            and _world_sample_matches_clock(now_sim, sighting.t_sim)
        )

    def recovery_flare_sighting(
        self, number: int, now_sim: float | None, color: str
    ) -> tuple[float, float] | None:
        brain = self._for_number(number)
        if (
            brain is None
            or now_sim is None
            or not self.recovery_status(number, now_sim)
        ):
            return None
        sighting = brain.perception.flare_sighting(now_sim, color)
        return (sighting.x, sighting.z) if sighting is not None else None

    def recovery_action(
        self,
        number: int,
        action: str,
        now_sim: float | None,
        *,
        episode: int | None = None,
        x: int | None = None,
        z: int | None = None,
    ) -> bool:
        brain = self._for_number(number)
        if brain is None or not self._element_ready((brain,), now_sim):
            return False
        target = self._visual_target(brain, commanded_rendezvous=action == "rendezvous")
        if target is None:
            return False
        recovery = self._recovery.get(brain)
        if episode is not None and (recovery is None or episode != recovery.episode):
            return False
        if action in ("rendezvous", "recall") and recovery is None:
            recovery = self._ensure_recovery(brain, target)
        if recovery is None:
            return False
        fallback = action in ("fallback", "fallback_two")
        if fallback:
            flight = self._formation_flight
            replacement = 2 if action == "fallback_two" else 1
            if (
                number != 4
                or recovery.lead[0] != 3
                or recovery.visual is not None
                or recovery.point is not None
                or recovery.temporary_lead is not None
                or flight is None
                or flight.slots.get(replacement) is None
            ):
                return False
            if replacement == 2:
                two = self._for_number(2)
                if two is None or not self._element_ready((two,), now_sim):
                    return False
        elif action == "handoff":
            if (
                recovery.temporary_lead is None
                or not recovery.can_handoff()
                or not self._recovery_fresh(recovery.three_visual, now_sim)
            ):
                return False
            replacement = None
        else:
            replacement = recovery.temporary_lead
        if fallback or action == "handoff":
            recovery.temporary_lead = replacement
            replacement_target = self._visual_target(brain)
            if replacement_target is None:
                return False
            successor = self._ensure_recovery(brain, replacement_target)
            if fallback:
                successor.three_vision = recovery.vision
                if recovery.reported is not None and recovery.reported_at is not None:
                    successor.three_cue = recovery.reported, recovery.reported_at
            elif successor.lead[0] == 3:
                successor.vision = recovery.three_vision
                successor.visual = recovery.three_visual
                if recovery.lead[1] is not None and recovery.visual is not None:
                    successor.identified_other = recovery.lead[1], recovery.visual
            return True
        if action not in ("search", "rendezvous", "recall"):
            return False
        if action == "search" and (
            recovery.visual is not None or recovery.point is not None
        ):
            return False
        course = self._detach_course(brain, now_sim, require_motion=False)
        if course is None:
            return False
        if x is None and z is None and action != "rendezvous":
            point = None
        elif (
            type(x) is int and type(z) is int and max(abs(x), abs(z)) <= MAX_COORD_ABS_M
        ):
            point = (x, z)
        else:
            return False
        recovery.point = point if action == "rendezvous" else None
        if action == "rendezvous":
            self._detached.discard(brain)
        if point is not None:
            course = replace(
                course,
                kind="rendezvous" if action == "rendezvous" else "recover_to",
                heading_deg=None,
                x=point[0],
                z=point[1],
            )
            if action != "rendezvous":
                recovery.reported = (float(point[0]), float(point[1]))
                recovery.reported_at = now_sim
        self._install_recovery_course(brain, recovery, course)
        return True

    def _update_formation(self, now_sim: float | None) -> None:
        with self._command_lock:
            flight = self._formation_flight
            formation = self._formation
            assignments = self._formation_assignments.copy()
        if flight is None:
            return

        three = self._for_number(3)
        element = self._element
        for brain in self.wingbrains:
            if not _formation_free(brain):
                continue
            current = brain.goal
            if brain in self._detached:
                course = self._detach_course(brain, now_sim)
                if course is not None:
                    brain.adopt_flight_goal(course)
                    self._send(brain)
                continue
            assignment = assignments.get(brain)
            leased = element is not None and any(
                brain is member and goal is not None
                for member, goal in zip(element.members, element.goals, strict=True)
            )
            if leased and element is not None:
                if CONTROLLER != 1 or brain is not element.members[1]:
                    continue
                if assignment is not None and not assignment.follow_in_element:
                    assignment = None

            follow = None
            if assignment is not None and self._element_ready((brain,), now_sim):
                follow = self._assigned_goal(
                    brain.number, assignment, flight, formation
                )
            elif (
                assignment is None
                and CONTROLLER == 1
                and flight.four_ship
                and self._element_ready((brain,), now_sim)
                and (
                    brain.number != 4
                    or (
                        three is not None
                        and self._element_ready((three,), now_sim)
                        and (leased or _formation_free(three))
                    )
                )
            ):
                follow = follow_goal(brain.number, *formation)
            if follow is None:
                if current is None or current.kind != "follow":
                    continue
                if leased and element is not None and brain is element.members[1]:
                    # Keep the paired lease while the mission hook checks the
                    # live units. Roster loss is handled by paired release.
                    continue
                follow = Goal(kind="rejoin")
            if follow == current:
                continue
            brain.adopt_flight_goal(follow)
            if leased and element is not None and brain is element.members[1]:
                self._element = _Element(element.members, (element.goals[0], follow))
            self._send(brain)

    @staticmethod
    def _assigned_goal(
        number: int,
        assignment: _FormationAssignment,
        flight: _FormationFlight,
        formation: tuple[str, str],
    ) -> Goal | None:
        lead_slot = assignment.lead_slot
        if lead_slot is None and assignment.lead_unit_id is None:
            lead_slot = _default_lead(number, flight, leased=True)
        if lead_slot is None and assignment.lead_unit_id is None:
            return None
        if lead_slot is not None and lead_slot not in flight.slots:
            return None
        forward, right, up = _formation_offset(number, assignment, flight, formation)
        return Goal(
            kind="follow",
            lead_slot=lead_slot,
            lead_unit_id=assignment.lead_unit_id,
            forward_m=forward,
            right_m=right,
            up_m=up,
        )

    def _detach_course(
        self, brain: Wingbrain, now_sim: float | None, *, require_motion: bool = True
    ) -> Goal | None:
        if not self._element_ready((brain,), now_sim):
            return None
        state = brain.state
        if (
            state is None
            or state.speed_mps is None
            or (require_motion and state.speed_mps <= 0)
            or not all(
                map(
                    math.isfinite,
                    (state.speed_mps * 3.6, state.alt_m, state.heading_true_rad),
                )
            )
        ):
            return None
        return resolve(WingmanCommand(kind="fly"), None, state)

    def _rule_contact_actor(
        self, number: int, sequence: int | None, receipt: float | None
    ) -> Wingbrain | None:
        with self._command_lock:
            flight = self._formation_flight
            if (
                flight is None
                or flight.sequence != sequence
                or self._mission_receipt != receipt
            ):
                return None
            return next(
                (brain for brain in flight.members if brain.number == number), None
            )

    def rule_unit_sight(
        self,
        number: int,
        sequence: int | None,
        receipt: float | None,
        now_sim: float | None,
    ) -> UnitSight:
        snapshot = self._unit_sight
        if (
            snapshot is None
            or now_sim is None
            or sequence != snapshot.sequence
            or receipt != snapshot.mission_receipt
            or not _world_sample_matches_clock(now_sim, snapshot.t_sim)
        ):
            return UnitSight()
        brain = self._rule_contact_actor(number, sequence, receipt)
        if brain is not None and not brain.gone:
            return next(
                (sight for actor, sight in snapshot.rows if actor is brain), UnitSight()
            )
        return UnitSight()

    def rule_contacts(
        self,
        number: int,
        sequence: int | None,
        receipt: float | None,
        now_sim: float | None,
    ) -> WingmanContactView | None:
        """Copy one actor's belief for a poll-thread or typed crew rule."""
        brain = self._rule_contact_actor(number, sequence, receipt)
        if brain is None:
            return None
        with brain.contact_state_lock:
            state = brain.state
            if brain.gone or (state and state.life is not None and state.life <= 0):
                return None
            state = _rule_wingman_state(brain, now_sim) if now_sim is not None else None
            origin = None
            if (
                state is not None
                and state.x_m is not None
                and state.z_m is not None
                and math.isfinite(state.x_m)
                and math.isfinite(state.z_m)
            ):
                origin = (state.x_m, state.z_m)
            result = contact_view(brain.belief, brain.target_contact, now_sim, origin)
        # Recheck after the copy in case the poll retired this actor during the read.
        if self._rule_contact_actor(number, sequence, receipt) is brain:
            return result
        return None

    def rule_flight(
        self,
        number: int,
        sequence: int | None,
        now_sim: float | None,
        player_state: OwnshipState | None,
    ) -> dict[str, int | float] | None:
        """Aircraft readings or temporary roster loss for one Lua actor."""
        with self._command_lock:
            flight = self._formation_flight
            if flight is None:
                if (
                    sequence is None
                    or sequence != self._sequence
                    or self._link_down_since is None
                ):
                    return None
                actor = self._for_number(number)
                if actor is None or actor.gone:
                    return None
                return {
                    "actor_generation": actor.rule_generation,
                    "roster_pending": True,
                }
            if flight.sequence != sequence:
                return None
            brain = next(
                (member for member in flight.members if member.number == number), None
            )
            if brain is None or brain.gone:
                return None
            result: dict[str, int | float] = {"actor_generation": brain.rule_generation}
            assignment = self._formation_assignments.get(brain)
            if assignment is not None or (CONTROLLER == 1 and flight.four_ship):
                _, slot_right, _ = _formation_offset(
                    number,
                    assignment or _FormationAssignment(),
                    flight,
                    self._formation,
                )
                result["right_m"] = slot_right
            lead = next(
                (member for member in flight.members if member.number == 1), None
            )

        state = _rule_wingman_state(brain, now_sim)
        if state is not None:
            result.update(_rule_kinematics(state))
        if (
            flight.player == 1
            and player_state is not None
            and _world_sample_matches_clock(now_sim, player_state.t_sim)
        ):
            result.update(
                lead_heading_deg=player_state.heading_true_deg,
                lead_altitude_m=player_state.alt_m,
            )
            speed = self._rule_player_speed(flight.player_name, player_state.t_sim)
            if speed is not None:
                result["lead_ground_speed_kmh"] = speed
            if "right_m" not in result and state is not None:
                theatre = self._theatre()
                if theatre is not None:
                    try:
                        lat, lon = dcs_to_wgs84(theatre, player_state.x, player_state.z)
                    except ValueError:
                        pass
                    else:
                        _, _, grid_north = grid_frame(theatre, lat, lon)
                        right_m = _rule_right_offset(
                            state,
                            player_state.x,
                            player_state.z,
                            math.radians(player_state.heading_true_deg),
                            grid_north,
                        )
                        if right_m is not None:
                            result["right_m"] = right_m
        elif lead is not None and lead is not brain:
            lead_state = _rule_wingman_state(lead, now_sim)
            if lead_state is not None:
                result.update(
                    {
                        f"lead_{key}": value
                        for key, value in _rule_kinematics(lead_state).items()
                    }
                )
                if "right_m" not in result and state is not None:
                    right_m = _rule_right_offset(
                        state,
                        lead_state.x_m,
                        lead_state.z_m,
                        lead_state.heading_true_rad,
                        lead_state.grid_north_rad,
                    )
                    if right_m is not None:
                        result["right_m"] = right_m
        return {key: value for key, value in result.items() if math.isfinite(value)}

    def _rule_player_speed(self, name: str | None, now_sim: float) -> float | None:
        snapshot = self._unit_velocity or {}
        model_time = nonnegative_number(snapshot.get("dcs_model_time_s"))
        received = nonnegative_number(snapshot.get("received_wall_clock_s"))
        samples = snapshot.get("samples")
        if (
            name is None
            or model_time is None
            or abs(model_time - now_sim) > MOTION_VELOCITY_MAX_SKEW_S
            or not isinstance(samples, dict)
            or (
                self._roster_started_at is not None
                and (received is None or received < self._roster_started_at)
            )
        ):
            return None
        sample = samples.get(name)
        if isinstance(sample, dict):
            vx, vz = sample.get("vx"), sample.get("vz")
            if (
                isinstance(vx, int | float)
                and isinstance(vz, int | float)
                and not isinstance(vx, bool)
                and not isinstance(vz, bool)
            ):
                return math.hypot(vx, vz) * 3.6
        return None

    def formation_rule(
        self,
        action: str,
        args: dict[str, object],
        sequence: int | None,
        now_sim: float | None,
        eligible: frozenset[int] | None,
    ) -> dict[str, object]:
        """Read or edit the current Lua formation assignments atomically."""
        if action == "set_formation":
            if sequence is None:
                return {"ok": False, "reason": "NOT_READY"}
            if not self._queue_formation(
                str(args["shape"]), str(args["spacing"] or "normal"), sequence, eligible
            ):
                return {"ok": False, "reason": "FORMATION_UNAVAILABLE"}
            return {"ok": True}
        with self._command_lock:
            flight = self._formation_flight
            if action == "formation_layout":
                result: dict[str, object] = {"ok": True, "controller": CONTROLLER}
                shape = args["shape"]
                assert isinstance(shape, str)
                if (
                    CONTROLLER == 1
                    and flight is not None
                    and flight.sequence == sequence
                    and supports_shape(flight.category, shape)
                ):
                    slots = {}
                    for slot_number in range(2, 5):
                        slot_lead, slot_forward, slot_right = formation_slot(
                            slot_number, shape
                        )
                        slots[slot_number] = {
                            "lead": slot_lead,
                            "forward_m": slot_forward,
                            "right_m": slot_right,
                        }
                    result.update(slots=slots, spacing=SPACING_FACTORS.copy())
                return result
            if flight is None or flight.sequence != sequence or not flight.members:
                return {"ok": False, "reason": "NOT_READY"}
            if action == "get_formation":
                if self._formation_requested or (CONTROLLER == 1 and flight.four_ship):
                    return {
                        "ok": True,
                        "shape": self._formation[0],
                        "spacing": self._formation[1],
                    }
                return {"ok": True}
            members = tuple(
                brain
                for brain in flight.members
                if eligible is None or brain.number in eligible
            )
            recipients = tuple(
                brain
                for brain in members
                if args.get("wingman") in (None, brain.number)
            )
            if not recipients:
                return {"ok": False, "reason": "NO_SUCH_WINGMAN"}
            if action == "detach":
                courses = []
                for brain in recipients:
                    course = None
                    if self._formation_idle(brain):
                        course = self._detach_course(brain, now_sim)
                        if course is None:
                            return {"ok": False, "reason": "FLIGHT_STATE_UNAVAILABLE"}
                    courses.append(course)
                self._commands.append(_QueuedDetach(recipients, tuple(courses)))
                return {"ok": True, "numbers": [brain.number for brain in recipients]}
            brain = recipients[0]
            current = self._formation_assignments.get(brain)
            assignment = current or _FormationAssignment()
            if action == "get_lead":
                number = _assigned_lead_slot(brain.number, current, flight)
                unit_id = assignment.lead_unit_id or (
                    flight.slots.get(number) if number is not None else None
                )
                return {
                    "ok": True,
                    **({"flight_number": number} if number is not None else {}),
                    **({"unit_id": unit_id} if unit_id is not None else {}),
                }
            if action == "get_position":
                if current is None and not (CONTROLLER == 1 and flight.four_ship):
                    return {"ok": True}
                forward, right, up = _formation_offset(
                    brain.number, assignment, flight, self._formation
                )
                return {"ok": True, "forward_m": forward, "right_m": right, "up_m": up}
            if action == "set_formation_offset":
                lead, offset_x, offset_z = (
                    args["lead"],
                    args["forward_m"],
                    args["right_m"],
                )
                if (
                    CONTROLLER != 1
                    or brain.number not in (2, 3, 4)
                    or brain.gone
                    or lead != formation_lead(brain.number)
                    or lead not in flight.slots
                ):
                    return {"ok": False, "reason": "FORMATION_UNAVAILABLE"}
                assert isinstance(lead, int)
                assert isinstance(offset_x, (int, float)) and isinstance(
                    offset_z, (int, float)
                )
                assignment = _FormationAssignment(
                    lead_slot=lead,
                    position=(round(offset_x), round(offset_z), 0),
                    follow_in_element=True,
                )
            elif action == "set_position":
                x, z, y = args["forward_m"], args["right_m"], args["up_m"]
                assert isinstance(x, int) and isinstance(z, int)
                assert y is None or isinstance(y, int)
                assignment = replace(
                    assignment, position=(x, z, y or 0), follow_in_element=False
                )
            else:
                assert action == "set_lead"
                lead = args["id"]
                assert isinstance(lead, int)
                if args["kind"] == "flight_number" and lead in flight.slots:
                    assignment = replace(
                        assignment,
                        lead_slot=lead,
                        lead_unit_id=None,
                        follow_in_element=False,
                    )
                elif args["kind"] == "unit_id" and _unit_id(lead) is not None:
                    assignment = replace(
                        assignment,
                        lead_slot=None,
                        lead_unit_id=lead,
                        follow_in_element=False,
                    )
                else:
                    return {"ok": False, "reason": "INVALID_LEAD"}
            if self._would_follow_self(brain, assignment, flight):
                return {"ok": False, "reason": "FORMATION_CYCLE"}
            self._formation_assignments[brain] = assignment
            return {"ok": True, "numbers": [brain.number]}

    def _would_follow_self(
        self,
        brain: Wingbrain,
        assignment: _FormationAssignment | None,
        flight: _FormationFlight,
    ) -> bool:
        seen = {brain.number}
        leads = {member.number: member for member in flight.members}
        while (
            number := _assigned_lead_slot(brain.number, assignment, flight)
        ) is not None:
            if number in seen:
                return True
            seen.add(number)
            leader = leads.get(number)
            if leader is None:
                return False
            brain = leader
            assignment = self._formation_assignments.get(brain)
        return False

    def _formation_admission(
        self,
        shape: str,
        spacing: str,
        sequence: int | None = None,
        eligible: frozenset[int] | None = None,
    ) -> _FormationFlight | None:
        flight = self._formation_flight
        if (
            flight is None
            or not flight.members
            or (sequence is not None and flight.sequence != sequence)
            or (
                eligible is not None
                and any(brain.number not in eligible for brain in flight.members)
            )
            or not valid_formation(shape, spacing)
        ):
            return None
        leased = CONTROLLER == 1 and flight.four_ship
        if (flight.category or leased) and not supports_shape(flight.category, shape):
            return None
        if not leased and spacing != "normal":
            return None
        return flight

    def _apply_formation(self, shape: str, spacing: str) -> None:
        self._formation = (shape, spacing)
        self._formation_requested = True
        self._formation_revision += 1
        self._pending_formation = None
        self._formation_assignments = {
            brain: replace(assignment, position=None, follow_in_element=False)
            for brain, assignment in self._formation_assignments.items()
            if assignment.lead_slot is not None or assignment.lead_unit_id is not None
        }

    def _queue_formation(
        self,
        shape: str,
        spacing: str,
        sequence: int,
        eligible: frozenset[int] | None,
    ) -> bool:
        with self._command_lock:
            flight = self._formation_admission(shape, spacing, sequence, eligible)
            if flight is None:
                return False
            self._apply_formation(shape, spacing)
            if not (CONTROLLER == 1 and flight.four_ship):
                self._pending_formation = _PendingFormation(flight, shape)
            return True

    def request_formation(self, formation: str) -> bool:
        """Radio reports native transport failures as part of its readback."""
        shape, _, spacing = formation.partition(":")
        spacing = spacing or "normal"
        with self._preset_lock:
            with self._command_lock:
                flight = self._formation_admission(shape, spacing)
                if flight is None:
                    return False
                if CONTROLLER == 1 and flight.four_ship:
                    self._apply_formation(shape, spacing)
                    return True
                revision = self._formation_revision
            if not self._send_formation(flight.sequence, shape):
                return False
            with self._command_lock:
                if self._formation_flight != flight:
                    return False
                # A Lua write during the POST keeps its newer requested state
                # and will be sent by the crew poll.
                if self._formation_revision == revision:
                    self._apply_formation(shape, spacing)
                return True

    def _flush_formation(self) -> None:
        with self._preset_lock:
            with self._command_lock:
                request, self._pending_formation = self._pending_formation, None
                if request is None or request.flight != self._formation_flight:
                    return
            self._send_formation(request.flight.sequence, request.shape)

    def _send_formation(self, sequence: int, shape: str) -> bool:
        try:
            self._feeds.post_wingman_goal(
                {"kind": "formation", "sequence": sequence, "formation": shape}
            )
        except AircraftLayerError as exc:
            logger.warning("formation request not sent: %s", exc)
            return False
        return True

    def _send(self, brain: Wingbrain, *, release: bool = False) -> None:
        if self._sequence is None or (
            brain in self._detached
            and brain.goal is not None
            and brain.goal.kind == "rejoin"
        ):
            return
        goal = brain.goal
        guarded = self._guarded(brain) and not release
        if guarded and goal is not None:
            if goal.kind == "rejoin":
                return
            if goal.kind == "follow":
                recovery = self._recovery.get(brain)
                if (
                    recovery is None
                    or recovery.visual is None
                    or recovery.lead != self._lead_identity(goal)
                    or not self._point_allows_join(brain, recovery)
                ):
                    return
        message = brain.outgoing(self._sequence)
        if message is None:
            return
        if guarded and goal is not None:
            if goal.kind == "follow":
                message["visual_required"] = True
            elif goal.kind == "fly_to":
                message["kind"] = "recover_to"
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
        members = self.wingbrains
        self._published = _PublishedFlight(
            rows=tuple(
                {
                    "number": brain.number,
                    "unit_name": brain.unit_name,
                    "unit_type": brain.unit_type,
                    "target": brain.target_contact,
                    "goal": brain.goal.describe() if brain.goal is not None else None,
                    "belief_contacts": len(brain.belief.contacts),
                }
                for brain in members
            ),
            members=members,
        )

    def _stop(self, name: str, reason: str) -> None:
        brain = self._wingbrains.pop(name)
        with self._command_lock:
            self._formation_assignments.pop(brain, None)
            self._formation_flight = (
                replace(
                    self._formation_flight,
                    members=tuple(
                        member
                        for member in self._formation_flight.members
                        if member is not brain
                    ),
                )
                if self._formation_flight is not None
                else None
            )
        self._detached.discard(brain)
        self._recovery.pop(brain, None)
        self._warned_goal.pop(name, None)
        logger.info("wingbrain stopped: %s (%s)", brain.unit_name, reason)


def _rule_wingman_state(brain: Wingbrain, now_sim: float | None) -> WingmanState | None:
    state = brain.state
    if (
        brain.gone
        or state is None
        or not _world_sample_matches_clock(now_sim, state.dcs_model_time_s)
    ):
        return None
    return state


def _rule_kinematics(state: WingmanState) -> dict[str, float]:
    fields = {
        "heading_deg": math.degrees(state.heading_true_rad) % 360,
        "altitude_m": state.alt_m,
    }
    if state.velocity is not None:
        fields["ground_speed_kmh"] = (
            math.hypot(state.velocity.x, state.velocity.z) * 3.6
        )
    return fields


def _rule_right_offset(
    state: WingmanState,
    lead_x: float | None,
    lead_z: float | None,
    lead_heading_rad: float,
    grid_north: float | None,
) -> float | None:
    if (
        state.x_m is None
        or state.z_m is None
        or lead_x is None
        or lead_z is None
        or grid_north is None
        or not math.isfinite(grid_north + lead_heading_rad)
    ):
        return None
    heading = grid_north + lead_heading_rad
    return (state.z_m - lead_z) * math.cos(heading) - (state.x_m - lead_x) * math.sin(
        heading
    )


def _formation_free(brain: Wingbrain) -> bool:
    return not brain.engaging and (
        brain.goal is None or brain.goal.kind in ("follow", "rejoin")
    )


def _fresh_cue(stamp: float | None, now_sim: float | None) -> bool:
    return (
        stamp is not None
        and now_sim is not None
        and 0 <= now_sim - stamp <= FOLLOW_UP_MAX_AGE_S
    )


def _absolute_slot(number: int, formation: tuple[str, str]) -> Goal:
    if number == 1:
        return Goal(kind="follow")
    slot = follow_goal(number, *formation)
    if number == 4:
        three = follow_goal(3, *formation)
        return replace(
            slot,
            forward_m=(slot.forward_m or 0) + (three.forward_m or 0),
            right_m=(slot.right_m or 0) + (three.right_m or 0),
        )
    return slot


def _formation_offset(
    number: int,
    assignment: _FormationAssignment,
    flight: _FormationFlight,
    formation: tuple[str, str],
) -> tuple[int, int, int]:
    if assignment.position is not None:
        return assignment.position
    default = follow_goal(number if flight.four_ship else 2, *formation)
    return default.forward_m or 0, default.right_m or 0, 0


def _default_lead(number: int, flight: _FormationFlight, *, leased: bool) -> int | None:
    if leased and flight.four_ship and number == 4:
        return 3
    if number != 1 and 1 in flight.slots:
        return 1
    return flight.player if leased and flight.player != number else None


def _assigned_lead_slot(
    number: int, assignment: _FormationAssignment | None, flight: _FormationFlight
) -> int | None:
    if assignment is None:
        return _default_lead(
            number, flight, leased=CONTROLLER == 1 and flight.four_ship
        )
    if assignment.lead_unit_id is not None:
        return next(
            (
                slot
                for slot, unit_id in flight.slots.items()
                if unit_id == assignment.lead_unit_id
            ),
            None,
        )
    return assignment.lead_slot or _default_lead(number, flight, leased=True)


def _formation_slots(
    roster: dict[str, Any], player: int | None
) -> dict[int, int | None]:
    slots: dict[int, int | None] = {}
    if player is not None:
        slots[player] = _unit_id(roster.get("player_unit_id"))
    members = roster.get("members")
    if isinstance(members, list):
        for row in members:
            if isinstance(row, dict):
                number = row.get("number")
                if type(number) is int and 1 <= number <= MAX_FLIGHT_NUMBER:
                    slots[number] = _unit_id(row.get("unit_id"))
    return slots


def _unit_id(value: object) -> int | None:
    return value if type(value) is int and 0 < value <= MAX_UNIT_ID else None


def _player_number(
    roster: dict[str, Any] | None, mission_sequence: int | None
) -> int | None:
    if (
        roster is None
        or mission_sequence is None
        or roster.get("sequence") != mission_sequence
        or roster.get("phase") != "roster"
    ):
        return None
    player, members = roster.get("player_unit"), roster.get("members")
    if not isinstance(player, str) or not player or not isinstance(members, list):
        return None
    slots = {
        row["number"]
        for row in members
        if isinstance(row, dict)
        and type(row.get("number")) is int
        and isinstance(row.get("unit_name"), str)
        and row["unit_name"]
        and row["unit_name"] != player
    }
    if len(slots) != len(members) or len(members) >= 16:
        return None
    # The census keeps group slots for every other aircraft, including humans.
    # A missing or duplicate slot beyond the player's one omission is ambiguous.
    expected = set(range(1, len(members) + 2))
    omitted = expected - slots
    return omitted.pop() if len(omitted) == 1 else None


def _player_leads_four_ship(roster: dict[str, Any] | None) -> bool:
    if roster is None:
        return False
    members = roster.get("members")
    player = roster.get("player_unit")
    if (
        not isinstance(members, list)
        or len(members) != 3
        or not isinstance(player, str)
        or not player
    ):
        return False
    # The census omits the player and retains the other aircraft's group slots.
    # Three distinct other slots 2–4 identify a four-ship led by the player.
    slots = {
        row["number"]
        for row in members
        if isinstance(row, dict) and type(row.get("number")) is int
    }
    names = {
        row["unit_name"]
        for row in members
        if isinstance(row, dict)
        and isinstance(row.get("unit_name"), str)
        and row["unit_name"]
        and row["unit_name"] != player
    }
    return slots == {2, 3, 4} and len(names) == 3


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
    number_counts = Counter(number for _unit_type, number in wanted.values())
    return {
        name: member for name, member in wanted.items() if number_counts[member[1]] == 1
    }, "left the flight roster"


def _degradable(read: Callable[[], Any]) -> dict[str, Any] | None:
    """A feed read that degrades to `None` on failure: a missing feed
    leaves state unchanged and proves no wingman gone."""
    try:
        result = read()
    except AircraftLayerError:
        return None
    return result if isinstance(result, dict) else None


def _decode_candidates(
    world_objects: dict[str, Any] | None, theatre: str
) -> tuple[WorldObjectCandidate, ...]:
    raw = (world_objects or {}).get("objects")
    if not isinstance(raw, list):
        return ()
    ids = Counter(
        obj["object_id"]
        for obj in raw
        if isinstance(obj, dict) and type(obj.get("object_id")) is int
    )
    candidates = []
    for obj in raw:
        if (
            not isinstance(obj, dict)
            or type(obj.get("object_id")) is not int
            or ids[obj["object_id"]] != 1
        ):
            continue
        try:
            candidate = WorldObjectCandidate.from_dict(obj, theatre=theatre)
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if all(map(math.isfinite, (candidate.x, candidate.z, candidate.alt_m))):
            candidates.append(candidate)
    return tuple(candidates)
