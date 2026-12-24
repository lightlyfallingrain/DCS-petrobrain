"""One wingbrain and its wingman's state.

**Isolation rule** (plan, U1): a `Wingbrain` owns all of its mutable state.
Its inputs are the poll's read-only feed snapshots; it never writes to them
and holds no reference to Petrovich's state or another wingbrain's.

The wingman's state is DCS ground truth about the unit this wingbrain flies,
not anything Petrovich perceives: it comes from the world-objects feed
(position, altitude, heading) joined by `unit_name` with the unit-velocity
feed (velocity, life), the join `perception.naked_eye_source` already uses."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Final

import tuning
from perception.motion import Vec3
from perception.naked_eye_source import _resolve_velocity_by_object_id

#: How long a wingman may be missing from a fresh unit-velocity feed (the
#: feed lists only units that exist), or report no life, before its
#: wingbrain counts it gone and stops. Long enough to ride out a dropped
#: poll or two; short enough that a wingbrain does not fly a dead wingman.
WINGMAN_GONE_AFTER_S: Final[float] = tuning.real(
    "wingbrain.wingbrain.WINGMAN_GONE_AFTER_S",
    5.0,
    lo=2.0,
    hi=60.0,
    status="judgement",
)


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


class Wingbrain:
    """One AI wingman's brain. WB-2 gives it identity, state and a tick
    clock; later stages add flying (`WB-3`) and belief (`WB-5`)."""

    def __init__(self, unit_name: str, unit_type: str, *, next_tick_at: float) -> None:
        self.unit_name = unit_name
        self.unit_type = unit_type
        self.next_tick_at = next_tick_at
        self.state: WingmanState | None = None
        self.gone = False
        self._seen = False
        self._missing_since: float | None = None

    def tick(
        self,
        world_objects: dict[str, Any] | None,
        unit_velocity: dict[str, Any] | None,
        now: float,
    ) -> None:
        """Update the wingman's state from this poll's snapshots and decide
        whether it is gone. `now` is `time.monotonic()`."""
        self._update_state(world_objects, unit_velocity)
        if self._absent(unit_velocity):
            if self._missing_since is None:
                self._missing_since = now
            elif now - self._missing_since >= WINGMAN_GONE_AFTER_S:
                self.gone = True
        else:
            self._missing_since = None

    def _update_state(
        self, world_objects: dict[str, Any] | None, unit_velocity: dict[str, Any] | None
    ) -> None:
        if world_objects is None:
            return
        objects = world_objects.get("objects")
        if not isinstance(objects, list):
            return
        matches = [obj for obj in objects if obj.get("unit_name") == self.unit_name]
        if len(matches) != 1:
            return
        obj = matches[0]
        try:
            t_sim = float(world_objects["dcs_model_time_s"])
            lat, lon = float(obj["lat_deg"]), float(obj["lon_deg"])
            alt, heading = float(obj["altitude_m"]), float(obj["heading_true_rad"])
        except (KeyError, TypeError, ValueError):
            return
        velocity_by_id, _skew = _resolve_velocity_by_object_id(
            objects, t_sim, unit_velocity
        )
        sample = velocity_by_id.get(obj.get("object_id"))
        velocity = _vec3(sample)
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
        )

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
