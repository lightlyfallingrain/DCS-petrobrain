"""Wingman command wire format (WB-3, `plans/wb-3-flight-control/plan.md`;
`attack` WB-6, `plans/wb-6-attack/plan.md`).

Body-layer posts one wingbrain goal to `POST /command/wingman`; the
collector checks it here and forwards it to `petrobrain-mission-start-hook.
lua`'s listener with `"op": "wingman"` added. The hook checks and clamps
again by unit category, so the bounds here are input limits, not flight
limits.

    {"sequence": <int>, "number": <int>, "goal_id": <int>,
     "kind": "fly"|"fly_to"|"hold"|"hold_position"|"rejoin"|"attack"|"follow"
             |"recover_to"|"rendezvous"|"signal_flare", ...}

| kind | fields |
|---|---|
| fly | heading_deg (grid), speed_kmh, altitude_m, ref |
| fly_to | x, z, speed_kmh, altitude_m, ref |
| recover_to | x, z, speed_kmh, altitude_m, ref |
| rendezvous | x, z, speed_kmh, altitude_m, ref |
| hold | x and z, or neither (where it is) |
| rejoin | none |
| follow | forward_m, right_m and either leader with formation, or lead_slot / lead_unit_id with up_m. Optional visual_required boolean |
| signal_flare | color (red, green, yellow or white) |
| attack | target (DCS unit name), weapons (1-3 distinct of `atgm`, `cannon`, `rockets`, in preference order) |

A formation request uses `{"kind": "formation", "sequence": <int>,
"formation": <name>}` and applies to the flight as a group option.

All numbers are integers; `ref` is `agl` or `msl`. `target` is spliced
into bridged Lua by the hook (with `%q`), so it is held to
`MAX_TARGET_BYTES` UTF-8 bytes and no control characters here and again
in the hook. Unknown or missing
fields are rejected. A field that is `null` counts as left out."""

from __future__ import annotations

from typing import Any, Final

#: Input bounds; must match the hook's own (`MAX_*` in the hook).
MAX_FLIGHT_NUMBER: Final = 16
MAX_GOAL_ID: Final = 2_147_483_647
MAX_SPEED_KMH: Final = 2000
MAX_ALTITUDE_M: Final = 20_000
MAX_COORD_ABS_M: Final = 2_000_000
MAX_TARGET_BYTES: Final = 128
WEAPONS: Final = ("atgm", "cannon", "rockets")

_FORMATIONS: Final = (
    "line abreast",
    "trail",
    "wedge",
    "echelon right",
    "echelon left",
    "finger four",
    "spread four",
    "front right",
    "front left",
    "column",
)
_FLIGHT_FIELDS: Final = ("speed_kmh", "altitude_m", "ref")
_FIELDS_BY_KIND: Final[dict[str, tuple[str, ...]]] = {
    "fly": ("heading_deg", *_FLIGHT_FIELDS),
    "fly_to": ("x", "z", *_FLIGHT_FIELDS),
    "recover_to": ("x", "z", *_FLIGHT_FIELDS),
    "rendezvous": ("x", "z", *_FLIGHT_FIELDS),
    "signal_flare": ("color",),
    "hold": ("x", "z"),
    "hold_position": (),
    "rejoin": (),
    "attack": ("target", "weapons"),
    "formation": ("formation",),
    "follow": (
        "forward_m",
        "right_m",
        "leader",
        "formation",
        "lead_slot",
        "lead_unit_id",
        "up_m",
        "visual_required",
    ),
}
_BOUNDS: Final[dict[str, tuple[int, int]]] = {
    "sequence": (0, MAX_GOAL_ID),
    "number": (1, MAX_FLIGHT_NUMBER),
    "goal_id": (0, MAX_GOAL_ID),
    "heading_deg": (0, 359),
    "leader": (1, 3),
    "lead_slot": (1, MAX_FLIGHT_NUMBER),
    "lead_unit_id": (1, (1 << 53) - 1),
    "up_m": (-3000, 3000),
    "forward_m": (-3000, 3000),
    "right_m": (-3000, 3000),
    "speed_kmh": (0, MAX_SPEED_KMH),
    "altitude_m": (0, MAX_ALTITUDE_M),
    "x": (-MAX_COORD_ABS_M, MAX_COORD_ABS_M),
    "z": (-MAX_COORD_ABS_M, MAX_COORD_ABS_M),
}


class WingmanCommandError(ValueError):
    """The command does not match the wire format."""


def parse_wingman_command(data: Any) -> dict[str, Any]:
    """The checked command, with left-out fields dropped. Raises
    `WingmanCommandError` naming the first problem."""
    if not isinstance(data, dict):
        raise WingmanCommandError("body must be a JSON object")
    kind = data.get("kind")
    if not isinstance(kind, str) or kind not in _FIELDS_BY_KIND:
        raise WingmanCommandError(
            f"'kind' must be one of {tuple(_FIELDS_BY_KIND)}, got {kind!r}"
        )
    identity = (
        ("sequence",) if kind == "formation" else ("sequence", "number", "goal_id")
    )
    allowed = (*identity, "kind", *_FIELDS_BY_KIND[kind])
    unknown = sorted(set(data) - set(allowed))
    if unknown:
        raise WingmanCommandError(f"fields not allowed for {kind!r}: {unknown}")
    given = {key: value for key, value in data.items() if value is not None}
    if kind == "follow":
        custom = "lead_slot" in given or "lead_unit_id" in given
        lead_fields = (
            ({"lead_slot"} if "lead_slot" in given else {"lead_unit_id"}) | {"up_m"}
            if custom
            else {"leader", "formation"}
        )
        expected = {*identity, "kind", "forward_m", "right_m", *lead_fields}
        if "visual_required" in given:
            expected.add("visual_required")
        if set(given) != expected:
            raise WingmanCommandError("invalid follow goal fields")
        allowed = tuple(key for key in allowed if key in expected)
    command: dict[str, Any] = {"kind": kind}
    for key in allowed:
        if key == "kind":
            continue
        if key not in given:
            if kind == "hold" and key in ("x", "z"):
                continue
            raise WingmanCommandError(f"{key!r} is required for {kind!r}")
        command[key] = _checked(key, given[key])
    if kind == "hold" and ("x" in command) != ("z" in command):
        raise WingmanCommandError("'x' and 'z' come together or not at all")
    if "leader" in command and (command["number"], command["leader"]) not in (
        (2, 1),
        (3, 1),
        (4, 3),
    ):
        raise WingmanCommandError("unsupported formation leader and follower")
    if (
        command.get("lead_slot") is not None
        and command["lead_slot"] == command["number"]
    ):
        raise WingmanCommandError("wingman cannot follow itself")
    return command


def _checked(key: str, value: Any) -> Any:
    if key == "visual_required":
        if not isinstance(value, bool):
            raise WingmanCommandError("'visual_required' must be a boolean")
        return value
    if key == "color":
        if value not in ("red", "green", "yellow", "white"):
            raise WingmanCommandError("'color' must be red, green, yellow or white")
        return value
    if key == "ref":
        if value not in ("agl", "msl"):
            raise WingmanCommandError(f"'ref' must be 'agl' or 'msl', got {value!r}")
        return value
    if key == "formation":
        if value not in _FORMATIONS:
            raise WingmanCommandError(
                f"'formation' must be one of {_FORMATIONS}, got {value!r}"
            )
        return value
    if key == "target":
        return check_target(value)
    if key == "weapons":
        return _checked_weapons(value)
    lo, hi = _BOUNDS[key]
    if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
        raise WingmanCommandError(
            f"{key!r} must be an integer in [{lo}, {hi}], got {value!r}"
        )
    return value


def check_target(value: Any) -> str:
    """A DCS unit name fit to splice: a string of 1 to `MAX_TARGET_BYTES`
    UTF-8 bytes without control characters. Raises `WingmanCommandError`."""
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


def _checked_weapons(value: Any) -> list[str]:
    if (
        not isinstance(value, list)
        or not 1 <= len(value) <= len(WEAPONS)
        or any(not isinstance(w, str) or w not in WEAPONS for w in value)
        or len(set(value)) != len(value)
    ):
        raise WingmanCommandError(
            f"'weapons' must list 1-{len(WEAPONS)} distinct of {WEAPONS}, got {value!r}"
        )
    return list(value)
