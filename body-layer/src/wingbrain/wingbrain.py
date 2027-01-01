"""One wingbrain and its wingman's state.

**Isolation rule** (plan, U1): a `Wingbrain` owns all of its mutable state.
Its inputs are the poll's read-only feed snapshots; it never writes to them
and holds no reference to Petrovich's state or another wingbrain's.

The wingman's state is DCS ground truth about the unit this wingbrain flies,
not anything Petrovich perceives: it comes from the world-objects feed
(position, altitude, heading) joined by `unit_name` with the unit-velocity
feed (velocity, life), the join `perception.naked_eye_source` already uses.

WB-3 (`plans/wb-3-flight-control/plan.md`): a wingbrain holds one `Goal`
(`wingbrain.commands`) and resends it every tick with its `goal_id`, so a
lost message costs a tick; the aircraft layer applies each `goal_id` once.
`rejoin` is sent `REJOIN_SENDS` times, then the wingbrain goes quiet. A
fly-to switches to hold-at-point or rejoin once the wingman is within
`ARRIVAL_RADIUS_M` of the point.

WB-6 (`plans/wb-6-attack/plan.md`): an attack goal ends -- the wingbrain
adopts `rejoin`, which resets the wingman's task -- when the target burns
(`perception.emitters.is_burning`, the threshold Petrovich's perception
uses; U6), its life reaches 0, or it is missing from the unit-velocity
feed for `WINGMAN_GONE_AFTER_S`. No time limit (U4): otherwise it lasts
until a new goal.

WB-4 (`plans/wb-4-radio-commands/plan.md`): the tick records the wingman
triggers of its own state -- arrived, damaged, separated -- for the manager
to collect (`take_triggers`); the rules run after the manager's poll.

WB-7 (`plans/wb-7-target-engage/plan.md`): `set_target` makes a belief
contact the wingbrain's target. `engage` attacks the live unit of that
contact nearest the wingman (`wingbrain.target`); when that attack ends the
next live unit follows. An exhausted or lost target ends the engagement,
records the corresponding trigger and rejoins. Other goals end the
engagement and keep the target."""

from __future__ import annotations

import itertools
import logging
import math
import time
from collections import deque
from dataclasses import dataclass
from threading import Lock
from typing import Any, Final

import tuning
from belief.contacts import ContactStore
from belief.decay import certainty_of
from belief.optic_policy import SIGHT_STEADY_RATE_LIMIT_DEG_S, is_steady
from dcs_coords import wgs84_to_dcs
from perception.association import WorldObjectCandidate
from perception.emitters import is_burning
from perception.motion import Vec3
from perception.naked_eye_source import _resolve_velocity_by_object_id
from perception.source import OwnshipState
from perception.wingman_source import (
    ModeledFlare,
    PointSightlineGate,
    SightlineGate,
    WingmanPerception,
)
from wingbrain.commands import (
    MAX_ALTITUDE_M,
    MAX_COORD_ABS_M,
    MAX_SPEED_KMH,
    CannotFill,
    Direction,
    Goal,
    Weapon,
    WingmanCommand,
    resolve,
)
from wingbrain.target import RadioObjectIndex, contact_object_ids, live_members, nearest
from wingbrain.triggers import (
    WINGMAN_ARRIVED,
    WINGMAN_DAMAGED,
    WINGMAN_SEPARATED,
    WINGMAN_TARGET_DESTROYED,
    WINGMAN_TARGET_LOST,
)

logger = logging.getLogger(__name__)

#: How long a wingman may be missing from a fresh unit-velocity feed (the
#: feed lists only units that exist), or report no life, before its
#: wingbrain counts it gone and stops. Long enough to ride out a dropped
#: poll or two; short enough that a wingbrain does not fly a dead wingman.
#: An attack's target missing this long ends the attack (WB-6).
WINGMAN_GONE_AFTER_S: Final[float] = tuning.real(
    "wingbrain.wingbrain.WINGMAN_GONE_AFTER_S",
    5.0,
    lo=2.0,
    hi=60.0,
    status="judgement",
)

#: How close a fly-to wingman must come to its point to count as there.
#: The wingbrain checks once a tick: a helicopter covers under 100 m a tick,
#: well inside it.
ARRIVAL_RADIUS_M: Final[float] = tuning.real(
    "wingbrain.wingbrain.ARRIVAL_RADIUS_M",
    300.0,
    lo=50.0,
    hi=2000.0,
    status="judgement",
)

#: Distance beyond the arrival radius for a break waypoint.
BREAK_WAYPOINT_MARGIN_M: Final[float] = tuning.real(
    "wingbrain.wingbrain.BREAK_WAYPOINT_MARGIN_M",
    1200.0,
    lo=100.0,
    hi=3000.0,
    status="judgement",
)

#: How far from the player a wingman flying formation must be for
#: `wingman-separated` to fire. Several formation spacings, so a loose or
#: lagging formation does not fire it.
SEPARATED_M: Final[float] = tuning.real(
    "wingbrain.wingbrain.SEPARATED_M",
    3000.0,
    lo=500.0,
    hi=20000.0,
    status="judgement",
)

#: How close it must come back before `wingman-separated` can fire again;
#: below `SEPARATED_M` (a larger value acts as `SEPARATED_M`). The gap keeps
#: a wingman hovering at the limit from firing it every tick.
REJOINED_M: Final[float] = tuning.real(
    "wingbrain.wingbrain.REJOINED_M",
    2000.0,
    lo=200.0,
    hi=20000.0,
    status="judgement",
)

#: Shortest time between two `wingman-damaged` triggers. A burning unit
#: loses life every tick; one call per drop would repeat it every second.
#: Drops inside the window are not reported later.
DAMAGED_COOLDOWN_S: Final[float] = tuning.real(
    "wingbrain.wingbrain.DAMAGED_COOLDOWN_S",
    30.0,
    lo=5.0,
    hi=300.0,
    status="judgement",
)

#: Maximum climb or descent rate for steady use of the simulated wingman sight.
SIGHT_MAX_VERTICAL_SPEED_MPS: Final[float] = tuning.real(
    "wingbrain.wingbrain.SIGHT_MAX_VERTICAL_SPEED_MPS",
    3.0,
    lo=0.25,
    hi=8.0,
    status="judgement",
)

_SIGHT_AIRCRAFT: Final = frozenset({"Mi-24P", "Mi-24V"})
_SIGHT_MAX_BANK_RAD: Final = math.radians(20.0)

#: Mean Earth radius for the short ground distances the separation check
#: measures.
_EARTH_RADIUS_M: Final = 6_371_000.0

#: How many ticks `rejoin` is sent: enough to survive a lost message. Other
#: goals are sent every tick while held.
REJOIN_SENDS: Final = 3

#: Goal ids are unique across body-layer restarts within one mission: the
#: aircraft layer drops a repeat of the id it last applied.
_GOAL_IDS = itertools.count(int(time.time()) % 1_000_000 * 1000)
_ACTOR_GENERATIONS = itertools.count(1)


@dataclass(frozen=True, slots=True)
class WingmanState:
    """The wingman's DCS state at one world-objects poll. `velocity`,
    `speed_mps` and `life` are `None` when the velocity feed did not
    resolve for that poll, never a guessed zero."""

    dcs_model_time_s: float
    lat_deg: float
    lon_deg: float
    alt_m: float
    heading_true_rad: float
    velocity: Vec3 | None
    speed_mps: float | None
    life: float | None
    #: DCS `x`/`z` and the direction of true north in that grid, from the
    #: loaded theatre; `None` without one.
    x_m: float | None = None
    z_m: float | None = None
    grid_north_rad: float | None = None


class Wingbrain:
    """One AI wingman's brain: identity, state, tick clock (WB-2), the goal
    it flies or attacks (WB-3, WB-6), its belief (WB-10) and its target
    (WB-7)."""

    def __init__(
        self,
        unit_name: str,
        unit_type: str,
        *,
        number: int,
        next_tick_at: float,
    ) -> None:
        self.unit_name = unit_name
        self.unit_type = unit_type
        self.number = number
        self.rule_generation = next(_ACTOR_GENERATIONS)
        self.next_tick_at = next_tick_at
        self.belief = ContactStore()
        # The poll thread writes; typed crew rules can read from the REPL thread.
        self.contact_state_lock = Lock()
        self.perception = WingmanPerception()
        self.rule_sight_pose: tuple[int, OwnshipState, bool] | None = None
        self._sight_attitudes: deque[tuple[float, float, float, float]] = deque(
            maxlen=2
        )
        self.radio_objects = RadioObjectIndex()
        self.marks: dict[int, str] = {}
        self._belief_time: float | None = None
        #: The belief contact the player set as this wingman's target (WB-7).
        self.target_contact: str | None = None
        #: Whether an engage on `target_contact` is running.
        self.engaging = False
        self._engage_weapon: Weapon | None = None
        #: Units of the target already attacked in this engagement.
        self._attacked: set[str] = set()
        self._pick_pending = False
        self.state: WingmanState | None = None
        self.gone = False
        self.goal: Goal | None = None
        self.goal_id: int | None = None
        self._sends_left: int | None = None
        self._seen = False
        self._missing_since: float | None = None
        self._separated = False
        self._damaged_at: float | None = None
        self._target_missing_since: float | None = None
        #: Wingman triggers recorded since the manager last collected them.
        self._triggers: list[str] = []

    def take_triggers(self) -> list[str]:
        """The wingman triggers this wingbrain recorded since the last call,
        in order (`wingbrain.triggers`)."""
        triggers, self._triggers = self._triggers, []
        return triggers

    def target_objects(
        self, contact_id: str, now_sim: float | None = None
    ) -> frozenset[int]:
        contact = self.belief.contact(contact_id)
        now = now_sim if now_sim is not None else self._belief_time
        if contact is None or (
            now is not None and certainty_of(contact, now) == "lost"
        ):
            return frozenset()
        return contact_object_ids(
            self.belief, (self.perception, self.radio_objects), contact_id
        )

    def command(self, command: WingmanCommand, now_sim: float | None = None) -> bool:
        """Adopt the goal `command` asks for. False (and the current goal
        kept) when a left-out value has nothing to fill it from, or when
        there is no new goal to send (`set_target`, an engage with nothing
        to attack)."""
        if command.kind == "set_target":
            if command.contact is None or not self.target_objects(
                command.contact, now_sim
            ):
                return False
            # Selecting another contact alone never authorises attacking it.
            if command.contact != self.target_contact:
                self.engaging = False
                self._pick_pending = False
            self.target_contact = command.contact
            logger.info(
                "wingman %d (%s) target: %s",
                self.number,
                self.unit_name,
                command.contact,
            )
            return False
        if command.kind == "engage":
            if command.contact is not None and command.contact != self.target_contact:
                self._triggers.append(WINGMAN_TARGET_LOST)
                return False
            return self._engage(command.weapon, now_sim)
        try:
            goal = (
                self._break_goal(command.direction)
                if command.kind == "break_turn"
                else resolve(command, self.goal, self.state)
            )
        except CannotFill as exc:
            logger.warning(
                "wingman %d (%s): %s dropped: %s",
                self.number,
                self.unit_name,
                command.kind,
                exc,
            )
            return False
        self.adopt_flight_goal(goal)
        return True

    def adopt_flight_goal(self, goal: Goal) -> None:
        """Apply a resolved replacement goal, ending any pending engagement."""
        self.engaging = False
        self._pick_pending = False
        self._adopt(goal)

    def _break_goal(self, direction: Direction | None) -> Goal:
        state = self.state
        if (
            direction is None
            or state is None
            or state.x_m is None
            or state.z_m is None
            or state.grid_north_rad is None
            or state.speed_mps is None
        ):
            raise CannotFill("break direction or flight state unknown")
        speed_kmh = state.speed_mps * 3.6
        turn_rad = math.pi / 2 if direction == "right" else -math.pi / 2
        bearing_rad = state.heading_true_rad + state.grid_north_rad + turn_rad
        inputs = (state.x_m, state.z_m, state.alt_m, speed_kmh, bearing_rad)
        if not all(map(math.isfinite, inputs)):
            raise CannotFill("break flight state is not finite")
        distance_m = ARRIVAL_RADIUS_M + BREAK_WAYPOINT_MARGIN_M
        x = round(state.x_m + distance_m * math.cos(bearing_rad))
        z = round(state.z_m + distance_m * math.sin(bearing_rad))
        if max(abs(x), abs(z)) > MAX_COORD_ABS_M:
            raise CannotFill("break waypoint outside command bounds")
        return Goal(
            kind="fly_to",
            x=x,
            z=z,
            then="rejoin",
            altitude_m=max(0, min(MAX_ALTITUDE_M, round(state.alt_m))),
            ref="msl",
            speed_kmh=max(200, min(MAX_SPEED_KMH, round(speed_kmh))),
        )

    def _engage(self, weapon: Weapon | None, now_sim: float | None) -> bool:
        if self.target_contact is None or not self.target_objects(
            self.target_contact, now_sim
        ):
            logger.info("wingman %d: engage without a current target", self.number)
            if self.target_contact is not None:
                self._triggers.append(WINGMAN_TARGET_LOST)
            return False
        self.engaging = True
        self._engage_weapon = weapon
        self._attacked = set()
        # Commands drain before the tick. Wait for fresh feeds, including
        # on a newly started wingman whose first tick is staggered.
        self._pick_pending = True
        return False

    def _attack_next(
        self, world_objects: dict[str, Any], unit_velocity: dict[str, Any] | None
    ) -> None:
        self._pick_pending = False
        assert self.target_contact is not None
        object_ids = self.target_objects(self.target_contact)
        if not object_ids:
            self._finish_engagement(WINGMAN_TARGET_LOST)
            return
        state = self.state
        member = nearest(
            live_members(object_ids, world_objects, unit_velocity, self._attacked),
            state.lat_deg if state is not None else None,
            state.lon_deg if state is not None else None,
        )
        if member is not None:
            self._attacked.add(member.unit_name)
            self._adopt(
                resolve(
                    WingmanCommand(
                        kind="attack",
                        target=member.unit_name,
                        weapon=self._engage_weapon,
                    ),
                    None,
                    None,
                )
            )
            return
        logger.info(
            "wingman %d (%s): no live unit of target %s left",
            self.number,
            self.unit_name,
            self.target_contact,
        )
        self._finish_engagement(
            WINGMAN_TARGET_DESTROYED if self._attacked else WINGMAN_TARGET_LOST
        )

    def _finish_engagement(self, trigger: str) -> None:
        self.engaging = False
        self.target_contact = None
        self._triggers.append(trigger)
        self._adopt(Goal(kind="rejoin"))

    def outgoing(self, sequence: int) -> dict[str, object] | None:
        """The goal message to send now (`POST /command/wingman`), or
        `None` when there is nothing to send."""
        goal = self.goal
        if goal is None or self.goal_id is None or self._sends_left == 0:
            return None
        if self._sends_left is not None:
            self._sends_left -= 1
        message: dict[str, object] = {
            "sequence": sequence,
            "number": self.number,
            "goal_id": self.goal_id,
            "kind": goal.kind,
        }
        if goal.kind == "fly":
            assert goal.heading_deg is not None
            grid_north = self.state.grid_north_rad if self.state is not None else None
            message["heading_deg"] = (
                round(goal.heading_deg + math.degrees(grid_north or 0.0)) % 360
            )
        if goal.kind in ("fly", "fly_to", "recover_to", "rendezvous"):
            message.update(
                speed_kmh=goal.speed_kmh, altitude_m=goal.altitude_m, ref=goal.ref
            )
        if goal.x is not None and goal.z is not None:
            message.update(x=goal.x, z=goal.z)
        if goal.kind == "attack":
            message.update(target=goal.target, weapons=list(goal.weapons))
        if goal.kind == "follow":
            message.update(goal.describe())
        return message

    def _sight_attitude_is_steady(self, ownship: OwnshipState | None) -> bool:
        history = self._sight_attitudes
        if ownship is None or self.unit_type not in _SIGHT_AIRCRAFT:
            history.clear()
            return False
        sample = (
            ownship.t_sim,
            ownship.pitch_deg,
            ownship.bank_deg,
            ownship.heading_true_deg,
        )
        if not all(map(math.isfinite, sample)):
            history.clear()
            return False
        if not history or sample[0] > history[-1][0]:
            history.append(sample)
        elif sample != history[-1]:
            return False
        # Keeping the prior distinct timestamp preserves the measured rate
        # when a repeated simulator sample arrives with a deferred LOS answer.
        return is_steady(tuple(history), rate_limit_deg_s=SIGHT_STEADY_RATE_LIMIT_DEG_S)

    def tick(
        self,
        world_objects: dict[str, Any] | None,
        unit_velocity: dict[str, Any] | None,
        now: float,
        theatre: str | None = None,
        *,
        candidates: tuple[WorldObjectCandidate, ...] | None = None,
        belief_time: float | None = None,
        sightline: SightlineGate | None = None,
        lead_ids: frozenset[int] = frozenset(),
        lead_sightline: SightlineGate | None = None,
        flares: tuple[ModeledFlare, ...] = (),
        flare_visibility_m: float | None = None,
        point_sightline: PointSightlineGate | None = None,
        attitude_rad: tuple[float, float] | None = None,
        detached: bool = False,
        mission_ids: dict[int, int] | None = None,
    ) -> None:
        """Update the wingman's state from this poll's snapshots, decide
        whether it is gone, and switch a fly-to at its point. `now` is
        `time.monotonic()`."""
        self.rule_sight_pose = None
        own_object_id = self._update_state(world_objects, unit_velocity, theatre, now)
        state = self.state
        if (
            candidates is not None
            and own_object_id is not None
            and state is not None
            and state.x_m is not None
            and state.z_m is not None
            and state.grid_north_rad is not None
        ):
            pitch, bank = attitude_rad if attitude_rad is not None else (0.0, 0.0)
            ownship = OwnshipState(
                t_sim=state.dcs_model_time_s,
                x=state.x_m,
                z=state.z_m,
                alt_m=state.alt_m,
                heading_true_deg=math.degrees(
                    state.heading_true_rad + state.grid_north_rad
                ),
                pitch_deg=math.degrees(pitch),
                bank_deg=math.degrees(bank),
                aircraft_type=self.unit_type,
            )
            self.rule_sight_pose = (own_object_id, ownship, attitude_rad is not None)
            velocity = state.velocity
            sight_stable = (
                self._sight_attitude_is_steady(
                    ownship if attitude_rad is not None else None
                )
                and abs(bank) <= _SIGHT_MAX_BANK_RAD
                and velocity is not None
                and math.isfinite(velocity.x)
                and math.isfinite(velocity.z)
                and abs(velocity.y) <= SIGHT_MAX_VERTICAL_SPEED_MPS
            )
            observations = self.perception.scan(
                ownship,
                own_object_id,
                candidates,
                time.time(),
                sightline,
                sight_stable=sight_stable,
                lead_ids=lead_ids,
                lead_sightline=lead_sightline,
                flares=flares,
                flare_visibility_m=flare_visibility_m,
                point_sightline=point_sightline,
                mission_ids=mission_ids,
            )
            if observations:
                self.belief.ingest(observations, ownship.t_sim)
        else:
            self._sight_attitudes.clear()
            self.perception.invalidate_lead_sightings()
        if belief_time is not None and (
            self._belief_time is None or belief_time > self._belief_time
        ):
            self._belief_time = belief_time
            self.belief.tick(belief_time)
        self._check_arrival()
        if not self._pick_pending:
            self._check_attack(unit_velocity, now)
        if (
            self._pick_pending
            and world_objects is not None
            and isinstance(world_objects.get("objects"), list)
        ):
            self._attack_next(world_objects, unit_velocity)
        self._check_separation(world_objects, detached=detached)
        if self._absent(unit_velocity):
            if self._missing_since is None:
                self._missing_since = now
            elif now - self._missing_since >= WINGMAN_GONE_AFTER_S:
                self.gone = True
        else:
            self._missing_since = None

    def _adopt(self, goal: Goal) -> None:
        self.goal = goal
        self.goal_id = next(_GOAL_IDS)
        self._sends_left = REJOIN_SENDS if goal.kind == "rejoin" else None
        self._target_missing_since = None
        logger.info(
            "wingman %d (%s) goal %d: %s",
            self.number,
            self.unit_name,
            self.goal_id,
            goal.describe(),
        )

    def _check_arrival(self) -> None:
        goal, state = self.goal, self.state
        if goal is None or goal.kind != "fly_to" or state is None:
            return
        if state.x_m is None or state.z_m is None:
            return
        assert goal.x is not None and goal.z is not None
        if math.hypot(goal.x - state.x_m, goal.z - state.z_m) > ARRIVAL_RADIUS_M:
            return
        if goal.then == "hold":
            self._adopt(Goal(kind="hold", x=goal.x, z=goal.z))
        else:
            self._adopt(Goal(kind="rejoin"))
        self._triggers.append(WINGMAN_ARRIVED)

    def _check_attack(self, unit_velocity: dict[str, Any] | None, now: float) -> None:
        """End an attack whose target burns, is dead or is gone. An
        unavailable feed proves nothing either way."""
        goal = self.goal
        if goal is None or goal.kind != "attack" or unit_velocity is None:
            return
        samples = unit_velocity.get("samples")
        if not isinstance(samples, dict):
            return
        sample = samples.get(goal.target)
        if isinstance(sample, dict):
            self._target_missing_since = None
            life = _number(sample.get("life"))
            if is_burning(sample.get("life"), sample.get("life0")):
                reason = "target burning"
            elif life is not None and life <= 0.0:
                reason = "target destroyed"
            else:
                return
        else:
            if self._target_missing_since is None:
                self._target_missing_since = now
            if now - self._target_missing_since < WINGMAN_GONE_AFTER_S:
                return
            reason = "target gone"
        logger.info(
            "wingman %d (%s): attack on %s ended: %s",
            self.number,
            self.unit_name,
            goal.target,
            reason,
        )
        if self.engaging and self.target_contact is not None:
            self._pick_pending = True
            return
        self._adopt(Goal(kind="rejoin"))

    def _check_separation(
        self, world_objects: dict[str, Any] | None, *, detached: bool
    ) -> None:
        """Warn once for distance from the assembled flight and rearm nearby."""
        state = self.state
        if (
            state is None
            or detached
            or (self.goal is not None and self.goal.kind not in ("follow", "rejoin"))
        ):
            return
        player = _player_position(world_objects)
        if player is None:
            return
        distance = _ground_distance_m(state.lat_deg, state.lon_deg, *player)
        if not self._separated and distance > SEPARATED_M:
            self._separated = True
            self._triggers.append(WINGMAN_SEPARATED)
        elif self._separated and distance < min(REJOINED_M, SEPARATED_M):
            self._separated = False

    def _update_state(
        self,
        world_objects: dict[str, Any] | None,
        unit_velocity: dict[str, Any] | None,
        theatre: str | None,
        now: float,
    ) -> int | None:
        if world_objects is None:
            return None
        objects = world_objects.get("objects")
        if not isinstance(objects, list):
            return None
        objects = [obj for obj in objects if isinstance(obj, dict)]
        matches = [obj for obj in objects if obj.get("unit_name") == self.unit_name]
        if len(matches) != 1:
            return None
        obj = matches[0]
        try:
            t_sim = float(world_objects["dcs_model_time_s"])
            lat, lon = float(obj["lat_deg"]), float(obj["lon_deg"])
            alt, heading = float(obj["altitude_m"]), float(obj["heading_true_rad"])
        except (KeyError, TypeError, ValueError, OverflowError):
            return None
        if not all(map(math.isfinite, (t_sim, lat, lon, alt, heading))):
            return None
        velocity_by_id, _skew = _resolve_velocity_by_object_id(
            objects, t_sim, unit_velocity
        )
        sample = velocity_by_id.get(obj.get("object_id"))
        velocity = _vec3(sample)
        x_m, z_m, grid_north = grid_frame(theatre, lat, lon)
        previous_life = self.state.life if self.state is not None else None
        self.state = WingmanState(
            dcs_model_time_s=t_sim,
            lat_deg=lat,
            lon_deg=lon,
            alt_m=alt,
            heading_true_rad=heading,
            velocity=velocity,
            speed_mps=(
                math.sqrt(velocity.x**2 + velocity.y**2 + velocity.z**2)
                if velocity is not None
                else None
            ),
            life=_number(sample.get("life")) if sample is not None else None,
            x_m=x_m,
            z_m=z_m,
            grid_north_rad=grid_north,
        )
        life = self.state.life
        if (
            previous_life is not None
            and life is not None
            and life < previous_life
            and (
                self._damaged_at is None or now - self._damaged_at >= DAMAGED_COOLDOWN_S
            )
        ):
            self._damaged_at = now
            self._triggers.append(WINGMAN_DAMAGED)
        object_id = obj.get("object_id")
        return object_id if type(object_id) is int else None

    def _absent(self, unit_velocity: dict[str, Any] | None) -> bool:
        """Absent from the velocity feed, or reporting no life. An
        unavailable feed proves nothing either way, and neither does absence
        before the wingman was first seen: the feed may still be the
        previous mission's."""
        if unit_velocity is None:
            return False
        samples = unit_velocity.get("samples")
        if not isinstance(samples, dict):
            return False
        sample = samples.get(self.unit_name)
        if not isinstance(sample, dict):
            return self._seen
        self._seen = True
        life = _number(sample.get("life"))
        return life is not None and life <= 0.0


def _player_position(
    world_objects: dict[str, Any] | None,
) -> tuple[float, float] | None:
    """The player's aircraft (`is_ownship`) in this poll's world objects, as
    latitude and longitude; `None` when it is not there."""
    if world_objects is None:
        return None
    objects = world_objects.get("objects")
    if not isinstance(objects, list):
        return None
    for obj in objects:
        if isinstance(obj, dict) and obj.get("is_ownship") is True:
            lat, lon = _number(obj.get("lat_deg")), _number(obj.get("lon_deg"))
            if lat is not None and lon is not None:
                return lat, lon
    return None


def _ground_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Ground distance between two nearby points, equirectangular: within a
    metre of great-circle distance at the few kilometres it is used for."""
    mean_lat = math.radians((lat1 + lat2) / 2.0)
    dx = math.radians(lon2 - lon1) * math.cos(mean_lat)
    dy = math.radians(lat2 - lat1)
    return _EARTH_RADIUS_M * math.hypot(dx, dy)


def grid_frame(
    theatre: str | None, lat: float, lon: float
) -> tuple[float | None, float | None, float | None]:
    """DCS `x`/`z` at `lat`/`lon` and the angle of true north from grid
    north (clockwise, radians), on `theatre`'s projection. The hook steers
    in the grid, commands give true headings."""
    if theatre is None:
        return None, None, None
    try:
        x, z = wgs84_to_dcs(theatre, lat, lon)
        xn, zn = wgs84_to_dcs(theatre, lat + 0.01, lon)
    except ValueError:
        return None, None, None
    return x, z, math.atan2(zn - z, xn - x)


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _vec3(sample: dict[str, Any] | None) -> Vec3 | None:
    if sample is None:
        return None
    vx, vy, vz = (_number(sample.get(k)) for k in ("vx", "vy", "vz"))
    if vx is None or vy is None or vz is None:
        return None
    return Vec3(x=vx, y=vy, z=vz)
