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
import math
import time
from collections import Counter, deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from threading import Lock
from typing import TYPE_CHECKING, Any, Final, Protocol

import tuning
from aircraft_client import AircraftLayerError
from perception.association import WorldObjectCandidate
from perception.motion import MOTION_VELOCITY_MAX_SKEW_S
from wingbrain.commands import (
    CannotFill,
    Goal,
    WingmanCommand,
    WingmanCommandError,
    parse_command,
    resolve,
)
from wingbrain.formation import CONTROLLER, follow_goal, supports_shape, valid_formation
from wingbrain.sightlines import SightlineFeeds, WingmanSightlines
from wingbrain.status import nonnegative_number, status_report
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
class _QueuedCommand:
    command: WingmanCommand
    recipients: tuple[Wingbrain, ...]
    element: bool = False


@dataclass(frozen=True)
class _Element:
    members: tuple[Wingbrain, ...]
    goals: tuple[Goal, Goal]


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
    ) -> None:
        self._feeds = feeds
        self._theatre = theatre
        self._sightlines = (
            WingmanSightlines(sightline_feeds) if sightline_feeds is not None else None
        )
        self._wingbrains: dict[str, Wingbrain] = {}
        self._finished: set[str] = set()
        self._finished_sequence: int | None = None
        self._link_down_since: float | None = None
        self._sequence: int | None = None
        self._unit_velocity: dict[str, Any] | None = None
        self._unit_velocity_request_started_s: float | None = None
        self._commands: deque[_QueuedCommand] = deque()
        self._four_ship = False
        self._element: _Element | None = None
        self._formation = ("wedge", "normal")
        self._formation_category = ""
        self._command_lock = Lock()
        self._published = _PublishedFlight()
        self._candidate_key: tuple[str, float] | None = None
        self._candidates: tuple[WorldObjectCandidate, ...] = ()
        self._roster_started_at: float | None = None
        self.player_number: int | None = None
        # Rules on other threads read one snapshot with its mission sequence.
        self._rule_unit_ids: (
            tuple[int, int | None, tuple[tuple[int, int], ...]] | None
        ) = None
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
                if entry.command.kind == "set_target"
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
        self, mission_sequence: int | None, now: float, now_sim: float | None = None
    ) -> None:
        """One crew poll. `mission_sequence` is body-layer's current
        mission-start sequence (`None` before any); `now` is
        `time.monotonic()`. `now_sim` is the current player telemetry clock."""
        self._unit_velocity = None
        self._unit_velocity_request_started_s = None
        if mission_sequence != self._sequence:
            self.player_number = None
        try:
            roster = self._feeds.get_flight_roster_latest()
        except AircraftLayerError:
            self._rule_unit_ids = None
            if self._link_down_since is None:
                self._link_down_since = now
            elif now - self._link_down_since >= LINK_LOSS_STOP_S:
                self.stop_all("aircraft layer unreachable")
            return
        self._link_down_since = None

        if mission_sequence != self._finished_sequence:
            self.stop_all("new mission")
            self._candidate_key = None
            self._candidates = ()
            self._roster_started_at = None
            self._finished.clear()
            self._formation = ("wedge", "normal")
            self._finished_sequence = mission_sequence
        self._sequence = mission_sequence
        wanted, reason = _wanted_members(roster, mission_sequence)
        self.player_number = _player_number(roster, mission_sequence)
        self._four_ship = bool(wanted) and _player_leads_four_ship(roster)
        category = (
            roster.get("category") if self._four_ship and roster is not None else None
        )
        self._formation_category = category if isinstance(category, str) else ""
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

        for brain in self._release_superseded_element():
            self._send(brain)
        self._drain_commands(now_sim)
        if self._wingbrains:
            self._tick(now, now_sim)
        elif self._sightlines is not None:
            self._sightlines.reset()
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
        self._element = None
        self._four_ship = False
        with self._command_lock:
            self._commands.clear()
        if self._sightlines is not None:
            self._sightlines.reset()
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

    def _drain_commands(self, now_sim: float | None) -> None:
        while True:
            with self._command_lock:
                if not self._commands:
                    return
                entry = self._commands.popleft()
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
                if brain.command(command, now_sim):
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
        if not self._four_ship or not self._element_ready(members, now_sim):
            logger.warning("second element %s dropped: pair unavailable", command.kind)
            return
        three = members[0]
        try:
            goal = resolve(command, three.goal, three.state)
        except (CannotFill, OverflowError, ValueError) as exc:
            logger.warning("second element %s dropped: %s", command.kind, exc)
            return
        four = members[1]
        wing_goal = follow_goal(4, *self._formation) if CONTROLLER == 1 else goal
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
        remaining = tuple(
            brain
            for brain, goal in zip(element.members, element.goals, strict=True)
            if self._wingbrains.get(brain.unit_name) is brain and brain.goal is goal
        )
        if self._four_ship and len(remaining) == len(element.members):
            return ()
        self._element = None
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
            key = (theatre, world_time)
            if self._candidate_key != key:
                self._candidates = _decode_candidates(world_objects, theatre)
                self._candidate_key = key
            candidates = self._candidates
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
                )
            else:
                sightlines.reset()
        for brain in due:
            name = brain.unit_name
            brain.next_tick_at += WINGBRAIN_TICK_S
            if brain.next_tick_at <= now:
                brain.next_tick_at = now + WINGBRAIN_TICK_S
            brain.tick(
                world_objects,
                unit_velocity,
                now,
                theatre,
                candidates=candidates,
                attitude_rad=self._attitude_for(name, world_time),
                detached=self._element is not None
                and brain is self._element.members[1],
                belief_time=now_sim if now_sim is not None else world_time,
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
        if CONTROLLER == 1:
            self._update_formation(now_sim)
        for brain in due:
            if not brain.gone:
                self._send(brain)
        for brain in released:
            if brain not in due:
                self._send(brain)
        if sightlines is not None:
            sightlines.send()

    def _update_formation(self, now_sim: float | None) -> None:
        three = self._for_number(3)
        element = self._element
        for brain in self.wingbrains:
            if brain.number not in (2, 3, 4):
                continue
            current = brain.goal
            if brain.engaging or (
                current is not None and current.kind not in ("follow", "rejoin")
            ):
                continue
            available = self._four_ship and self._element_ready((brain,), now_sim)
            if brain.number == 4:
                available = (
                    available
                    and three is not None
                    and self._element_ready((three,), now_sim)
                    and (
                        element is not None
                        or three.goal is None
                        or three.goal.kind in ("follow", "rejoin")
                    )
                )
            if not available:
                if current is not None and current.kind == "follow":
                    if element is not None and brain is element.members[1]:
                        # Keep the paired lease while the mission hook checks the
                        # live units. Roster loss is handled by paired release.
                        continue
                    brain.adopt_flight_goal(Goal(kind="rejoin"))
                    self._send(brain)
                continue
            follow = follow_goal(brain.number, *self._formation)
            if follow == current:
                continue
            brain.adopt_flight_goal(follow)
            if element is not None and brain is element.members[1]:
                self._element = _Element(element.members, (element.goals[0], follow))
            self._send(brain)

    def request_formation(self, formation: str) -> bool:
        """Set the selected controller's formation from the crew poll."""
        shape, _, spacing = formation.partition(":")
        spacing = spacing or "normal"
        if (
            self._sequence is None
            or not self._wingbrains
            or not valid_formation(shape, spacing)
        ):
            return False
        if CONTROLLER == 1 and self._four_ship:
            if not supports_shape(self._formation_category, shape):
                return False
            self._formation = (shape, spacing)
            return True
        if spacing != "normal":
            return False
        try:
            self._feeds.post_wingman_goal(
                {
                    "kind": "formation",
                    "sequence": self._sequence,
                    "formation": shape,
                }
            )
        except AircraftLayerError as exc:
            logger.warning("formation request not sent: %s", exc)
            return False
        return True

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
        self._warned_goal.pop(name, None)
        logger.info("wingbrain stopped: %s (%s)", brain.unit_name, reason)


def _unit_id(value: object) -> int | None:
    return value if type(value) is int and 0 < value < 1 << 53 else None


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
