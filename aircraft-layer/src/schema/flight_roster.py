"""Flight roster wire format (WB-2, `plans/wb-2-lifecycle/plan.md`).

`petrobrain-mission-start-hook.lua` sends two more message kinds on the
mission-start channel, each carrying the mission start's own `sequence`:

    {"kind": "roster", "sequence": <int>, "payload": "<census string>",
     "category": "helicopter"|"airplane" (optional)}
    {"kind": "stop", "sequence": <int>}

`roster` is sent once per mission start, as soon as the player's unit
exists. Its `payload` is the census string the Hook's `CENSUS_CODE` returns
from the mission-scripting state, relayed unparsed (the same split
`schema.unit_velocity` uses): `<player_name>\\t<unit_id>` on the first line,
then `<unit_name>\\t<type>\\t<human>\\t<number>\\t<unit_id>` for each other
unit of the player's group. `human` is `1` when DCS names a player in that
unit. `number` is the unit's position in the group (its
flight number, which WB-3 wingman commands address,
`plans/wb-3-flight-control/plan.md`). A flight of one is a roster with no
members. The last field of each line is optional and carries mission-scripting
`Unit:getID()`. `stop` is sent from `onSimulationStop`.

The line format requires unit names without tabs or newlines.

The collector applies no rules: which members get a wingbrain (AI only),
and whether a roster is current, is body-layer's decision."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

#: Largest flight number accepted: an input bound well above any DCS
#: group size, not a model of one.
MAX_FLIGHT_NUMBER = 16
# Largest safely representable integer in mission-scripting Lua's number type.
_MAX_UNIT_ID = (1 << 53) - 1


class FlightRosterParseError(ValueError):
    """Raised when a roster or stop message does not match the wire shape."""


@dataclass(frozen=True, slots=True)
class FlightRosterMember:
    """One other unit of the player's group, as DCS reported it."""

    unit_name: str
    unit_type: str
    human: bool
    number: int
    unit_id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "unit_name": self.unit_name,
            "unit_type": self.unit_type,
            "human": self.human,
            "number": self.number,
            **({"unit_id": self.unit_id} if self.unit_id is not None else {}),
        }


@dataclass(frozen=True, slots=True)
class FlightRosterState:
    """The latest roster or stop message. `phase == "stop"` carries no
    player or members."""

    sequence: int
    phase: Literal["roster", "stop"]
    received_wall_clock_s: float
    player_unit: str | None = None
    members: tuple[FlightRosterMember, ...] = ()
    category: Literal["helicopter", "airplane"] | None = None
    player_unit_id: int | None = None

    @staticmethod
    def from_dict(
        data: dict[str, Any], *, received_wall_clock_s: float
    ) -> FlightRosterState:
        kind = data.get("kind")
        sequence = data.get("sequence")
        if isinstance(sequence, bool) or not isinstance(sequence, int):
            raise FlightRosterParseError(
                f"field 'sequence' must be an integer, got {sequence!r}"
            )
        if kind == "stop":
            return FlightRosterState(
                sequence=sequence,
                phase="stop",
                received_wall_clock_s=received_wall_clock_s,
            )
        if kind != "roster":
            raise FlightRosterParseError(
                f"field 'kind' must be 'roster' or 'stop', got {kind!r}"
            )
        payload = data.get("payload")
        if not isinstance(payload, str):
            raise FlightRosterParseError(
                f"field 'payload' must be a string, got {payload!r}"
            )
        player_unit, player_unit_id, members = _parse_census(payload)
        category = data.get("category")
        if category not in (None, "helicopter", "airplane"):
            raise FlightRosterParseError(f"unknown flight category {category!r}")
        return FlightRosterState(
            sequence=sequence,
            phase="roster",
            received_wall_clock_s=received_wall_clock_s,
            player_unit=player_unit,
            player_unit_id=player_unit_id,
            members=members,
            category=category,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "sequence": self.sequence,
            "phase": self.phase,
            "received_wall_clock_s": self.received_wall_clock_s,
            "player_unit": self.player_unit,
            **(
                {"player_unit_id": self.player_unit_id}
                if self.player_unit_id is not None
                else {}
            ),
            "members": [member.to_dict() for member in self.members],
            **({"category": self.category} if self.category is not None else {}),
        }


def _unit_id(field: str) -> int | None:
    if not (field.isascii() and field.isdecimal() and len(field) <= 16):
        return None
    value = int(field)
    return value if 0 < value <= _MAX_UNIT_ID else None


def _parse_census(
    payload: str,
) -> tuple[str, int | None, tuple[FlightRosterMember, ...]]:
    lines = payload.split("\n")
    player_unit, _, player_id = lines[0].partition("\t")
    if not player_unit:
        raise FlightRosterParseError("census payload has no player unit")
    members = []
    for line in lines[1:]:
        fields = line.split("\t")
        if (
            len(fields) not in (4, 5)
            or not fields[0]
            or fields[2] not in ("0", "1")
            or not (fields[3].isascii() and fields[3].isdigit())
            or not 1 <= int(fields[3]) <= MAX_FLIGHT_NUMBER
        ):
            raise FlightRosterParseError(f"malformed census member line {line!r}")
        members.append(
            FlightRosterMember(
                unit_name=fields[0],
                unit_type=fields[1],
                human=fields[2] == "1",
                number=int(fields[3]),
                unit_id=_unit_id(fields[4]) if len(fields) == 5 else None,
            )
        )
    return player_unit, _unit_id(player_id), tuple(members)
