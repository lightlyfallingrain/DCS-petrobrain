"""Wingman commands and goals (WB-3, `plans/wb-3-flight-control/plan.md`;
`attack` WB-6, `plans/wb-6-attack/plan.md`; `set_target` and `engage`
WB-7, `plans/wb-7-target-engage/plan.md`).

A `WingmanCommand` is what a rule action or the debug API asks for. A `Goal`
is what a wingbrain holds once it has filled any omitted flight parameters
from its current goal or the wingman's state.

| kind | command fields | goal |
|---|---|---|
| fly | heading_deg (true), speed_kmh, altitude_m + ref | all four |
| fly_to | x, z (DCS metres), then, speed_kmh, altitude_m + ref | all |
| break_turn | direction (left/right) | fly_to from the current state, then rejoin |
| hold | x and z, or neither (where it is) | as given |
| hold_position | – | circle at current position |
| rejoin | – | – |
| attack | target (DCS unit name), weapon | target, weapons |
| set_target | contact (belief contact id) | – (wingbrain state) |
| engage | weapon | attack on a member of the target contact |

`altitude_m` and `ref` (`agl`/`msl`) come together or not at all (U4); an
altitude filled from the wingman's state is `msl`. `then` is what a fly-to
does at the point: `hold` there or `rejoin` (the default, U2). `number`
picks one wingman by flight number; left out, every wingman.

An attack's `weapon`, when given, is the only one the wingman uses (U5:
so it does not attack AAA with a short-range weapon); left out, the goal
lists `DEFAULT_WEAPON_ORDER` and the wingman takes the first it carries.
The target name goes to DCS only, the narrow no-omniscience exception
WB-6 allows; which units a wingbrain knows still comes from its belief."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal, cast

if TYPE_CHECKING:
    from wingbrain.wingbrain import WingmanState

Kind = Literal[
    "fly",
    "fly_to",
    "hold",
    "hold_position",
    "rejoin",
    "attack",
    "follow",
    "recover_to",
    "rendezvous",
]
#: `set_target` and `engage` change what a wingbrain is after, not a goal
#: directly: the wingbrain turns an engage into `attack` goals (WB-7).
CommandKind = Literal[
    "fly",
    "fly_to",
    "hold",
    "hold_position",
    "rejoin",
    "attack",
    "set_target",
    "engage",
    "break_turn",
]
Direction = Literal["left", "right"]
Ref = Literal["agl", "msl"]
Then = Literal["hold", "rejoin"]
Weapon = Literal["atgm", "cannon", "rockets"]

#: Input bounds. The aircraft layer checks the same bounds, and its hook
#: clamps to the unit's category, so these are limits on input, not flight.
MAX_FLIGHT_NUMBER: Final = 16
MAX_SPEED_KMH: Final = 2000
MAX_ALTITUDE_M: Final = 20_000
MAX_COORD_ABS_M: Final = 2_000_000
MAX_FORMATION_OFFSET_M: Final = 3000
MAX_UNIT_ID: Final = (1 << 53) - 1
#: The aircraft layer checks the same bound before splicing the name.
MAX_TARGET_BYTES: Final = 128

WEAPONS: Final[tuple[Weapon, ...]] = ("atgm", "cannon", "rockets")
#: Without a named weapon: ATGM and cannon each killed a single vehicle in
#: the 2026-12-22 probe, 33 rockets hit nothing
#: (`wingbrain/research/2026-12-19-wingman-attack-control.md`).
DEFAULT_WEAPON_ORDER: Final[tuple[Weapon, ...]] = ("atgm", "cannon", "rockets")
#: The weapon words Petrovich's `engage` hears (audio-adapter
#: `vocabulary.WEAPON_WORDS`) as wingman weapons.
SPOKEN_WEAPONS: Final[dict[str, Weapon]] = {
    "missiles": "atgm",
    "guns": "cannon",
    "rockets": "rockets",
}
#: A belief contact id is short; anything longer is a caller bug.
MAX_CONTACT_ID_CHARS: Final = 64

_KINDS: Final[tuple[CommandKind, ...]] = (
    "fly",
    "fly_to",
    "break_turn",
    "hold",
    "hold_position",
    "rejoin",
    "attack",
    "set_target",
    "engage",
)
_FIELDS: Final[dict[str, tuple[str, ...]]] = {
    "fly": ("heading_deg", "speed_kmh", "altitude_m", "ref"),
    "fly_to": ("x", "z", "then", "speed_kmh", "altitude_m", "ref"),
    "break_turn": ("direction",),
    "hold": ("x", "z"),
    "hold_position": (),
    "rejoin": (),
    "attack": ("target", "weapon"),
    "set_target": ("contact",),
    "engage": ("weapon", "contact"),
}
_BOUNDS: Final[dict[str, tuple[int, int]]] = {
    "number": (1, MAX_FLIGHT_NUMBER),
    "heading_deg": (0, 359),
    "speed_kmh": (0, MAX_SPEED_KMH),
    "altitude_m": (0, MAX_ALTITUDE_M),
    "x": (-MAX_COORD_ABS_M, MAX_COORD_ABS_M),
    "z": (-MAX_COORD_ABS_M, MAX_COORD_ABS_M),
}


class WingmanCommandError(ValueError):
    """A command that does not fit its kind: a bug in the caller."""


@dataclass(frozen=True, slots=True)
class WingmanCommand:
    kind: CommandKind
    number: int | None = None
    heading_deg: int | None = None
    speed_kmh: int | None = None
    altitude_m: int | None = None
    ref: Ref | None = None
    x: int | None = None
    z: int | None = None
    then: Then = "rejoin"
    target: str | None = None
    weapon: Weapon | None = None
    contact: str | None = None
    direction: Direction | None = None


@dataclass(frozen=True, slots=True)
class Goal:
    kind: Kind
    heading_deg: float | None = None
    speed_kmh: int | None = None
    altitude_m: int | None = None
    ref: Ref | None = None
    x: int | None = None
    z: int | None = None
    then: Then = "rejoin"
    target: str | None = None
    weapons: tuple[Weapon, ...] = ()
    leader: int | None = None
    lead_slot: int | None = None
    lead_unit_id: int | None = None
    forward_m: int | None = None
    right_m: int | None = None
    up_m: int | None = None
    formation: str | None = None

    def describe(self) -> dict[str, object]:
        return {
            key: value
            for key, value in (
                ("kind", self.kind),
                ("heading_deg", self.heading_deg),
                ("speed_kmh", self.speed_kmh),
                ("altitude_m", self.altitude_m),
                ("ref", self.ref),
                ("x", self.x),
                ("z", self.z),
                ("then", self.then if self.kind == "fly_to" else None),
                ("target", self.target),
                ("leader", self.leader),
                ("lead_slot", self.lead_slot),
                ("lead_unit_id", self.lead_unit_id),
                ("forward_m", self.forward_m),
                ("right_m", self.right_m),
                ("up_m", self.up_m),
                ("formation", self.formation),
                ("weapons", list(self.weapons) if self.weapons else None),
            )
            if value is not None
        }


def parse_command(data: Mapping[str, object]) -> WingmanCommand:
    """The command `data` names (`None` values count as left out). Raises
    `WingmanCommandError` naming the first problem."""
    kind = data.get("kind")
    if kind not in _KINDS:
        raise WingmanCommandError(f"'kind' must be one of {_KINDS}, got {kind!r}")
    allowed = ("kind", "number", *_FIELDS[cast(str, kind)])
    unknown = sorted(set(data) - set(allowed))
    if unknown:
        raise WingmanCommandError(f"fields not allowed for {kind!r}: {unknown}")
    given = {key: value for key, value in data.items() if value is not None}
    values: dict[str, object] = {}
    for key in allowed[1:]:
        if key in given:
            values[key] = _checked(key, given[key])
    if (values.get("altitude_m") is None) != (values.get("ref") is None):
        raise WingmanCommandError("'altitude_m' and 'ref' come together or not at all")
    if kind == "fly_to" and ("x" not in values or "z" not in values):
        raise WingmanCommandError("'x' and 'z' are required for 'fly_to'")
    if kind == "break_turn" and "direction" not in values:
        raise WingmanCommandError("'direction' is required for 'break_turn'")
    if kind == "hold" and ("x" in values) != ("z" in values):
        raise WingmanCommandError("'x' and 'z' come together or not at all")
    if kind == "attack" and "target" not in values:
        raise WingmanCommandError("'target' is required for 'attack'")
    if kind == "set_target" and "contact" not in values:
        raise WingmanCommandError("'contact' is required for 'set_target'")
    return WingmanCommand(kind=kind, **values)  # type: ignore[arg-type]


def _checked(key: str, value: object) -> object:
    if key == "direction":
        if value not in ("left", "right"):
            raise WingmanCommandError(
                f"'direction' must be 'left' or 'right', got {value!r}"
            )
        return value
    if key == "ref":
        if value not in ("agl", "msl"):
            raise WingmanCommandError(f"'ref' must be 'agl' or 'msl', got {value!r}")
        return value
    if key == "then":
        if value not in ("hold", "rejoin"):
            raise WingmanCommandError(
                f"'then' must be 'hold' or 'rejoin', got {value!r}"
            )
        return value
    if key == "target":
        if (
            not isinstance(value, str)
            or not 1 <= len(value.encode("utf-8")) <= MAX_TARGET_BYTES
            or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)
        ):
            raise WingmanCommandError(
                f"'target' must be a unit name of 1-{MAX_TARGET_BYTES} bytes"
                f" without control characters, got {value!r}"
            )
        return value
    if key == "contact":
        if (
            not isinstance(value, str)
            or not 1 <= len(value) <= MAX_CONTACT_ID_CHARS
            or not value.isprintable()
        ):
            raise WingmanCommandError(
                f"'contact' must be a contact id of 1-{MAX_CONTACT_ID_CHARS}"
                f" printable characters, got {value!r}"
            )
        return value
    if key == "weapon":
        if value not in WEAPONS:
            raise WingmanCommandError(
                f"'weapon' must be one of {WEAPONS}, got {value!r}"
            )
        return value
    lo, hi = _BOUNDS[key]
    if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
        raise WingmanCommandError(
            f"{key!r} must be an integer in [{lo}, {hi}], got {value!r}"
        )
    return value


class CannotFill(Exception):
    """A left-out value with nothing to fill it from: no current goal holds
    it and the wingman's state does not report it."""


def resolve(
    command: WingmanCommand, current: Goal | None, state: WingmanState | None
) -> Goal:
    """The goal `command` asks for, its gaps filled from `current` (a fly or
    fly-to goal), else from `state`. Raises `CannotFill`; `set_target` and
    `engage` and `break_turn` are handled by `Wingbrain.command`."""
    if command.kind in ("set_target", "engage", "break_turn"):
        raise WingmanCommandError(f"{command.kind!r} requires wingbrain resolution")
    if command.kind in ("rejoin", "hold_position"):
        return Goal(kind=command.kind)
    if command.kind == "hold":
        return Goal(kind="hold", x=command.x, z=command.z)
    if command.kind == "attack":
        return Goal(
            kind="attack",
            target=command.target,
            weapons=(command.weapon,) if command.weapon else DEFAULT_WEAPON_ORDER,
        )
    flying = (
        current if current is not None and current.kind in ("fly", "fly_to") else None
    )
    speed = command.speed_kmh
    if speed is None and flying is not None:
        speed = flying.speed_kmh
    if speed is None and state is not None and state.speed_mps is not None:
        speed = round(state.speed_mps * 3.6)
    altitude, ref = command.altitude_m, command.ref
    if altitude is None and flying is not None:
        altitude, ref = flying.altitude_m, flying.ref
    if altitude is None and state is not None:
        altitude, ref = round(state.alt_m), "msl"
    if speed is None or altitude is None or ref is None:
        raise CannotFill("speed or altitude unknown")
    altitude = max(0, min(MAX_ALTITUDE_M, altitude))
    speed = max(0, min(MAX_SPEED_KMH, speed))
    if command.kind == "fly_to":
        return Goal(
            kind="fly_to",
            speed_kmh=speed,
            altitude_m=altitude,
            ref=ref,
            x=command.x,
            z=command.z,
            then=command.then,
        )
    heading: float | None = command.heading_deg
    if heading is None and flying is not None and flying.kind == "fly":
        heading = flying.heading_deg
    if heading is None and state is not None:
        heading = math.degrees(state.heading_true_rad) % 360.0
    if heading is None:
        raise CannotFill("heading unknown")
    return Goal(
        kind="fly", heading_deg=heading, speed_kmh=speed, altitude_m=altitude, ref=ref
    )
