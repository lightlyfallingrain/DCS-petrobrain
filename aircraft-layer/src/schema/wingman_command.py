"""Wingman command wire format (WB-3, `plans/wb-3-flight-control/plan.md`).

Body-layer posts one wingbrain goal to `POST /command/wingman`; the
collector checks it here and forwards it to `petrobrain-mission-start-hook.
lua`'s listener with `"op": "wingman"` added. The hook checks and clamps
again by unit category, so the bounds here are input limits, not flight
limits.

    {"sequence": <int>, "number": <int>, "goal_id": <int>,
     "kind": "fly"|"fly_to"|"hold"|"rejoin", ...}

| kind | fields |
|---|---|
| fly | heading_deg (grid), speed_kmh, altitude_m, ref |
| fly_to | x, z, speed_kmh, altitude_m, ref |
| hold | x and z, or neither (where it is) |
| rejoin | none |

All numbers are integers; `ref` is `agl` or `msl`. Unknown or missing
fields are rejected. A field that is `null` counts as left out."""

from __future__ import annotations

from typing import Any, Final

#: Input bounds; must match the hook's own (`MAX_*` in the hook).
MAX_FLIGHT_NUMBER: Final = 16
MAX_GOAL_ID: Final = 2_147_483_647
MAX_SPEED_KMH: Final = 2000
MAX_ALTITUDE_M: Final = 20_000
MAX_COORD_ABS_M: Final = 2_000_000

_FLIGHT_FIELDS: Final = ("speed_kmh", "altitude_m", "ref")
_FIELDS_BY_KIND: Final[dict[str, tuple[str, ...]]] = {
    "fly": ("heading_deg", *_FLIGHT_FIELDS),
    "fly_to": ("x", "z", *_FLIGHT_FIELDS),
    "hold": ("x", "z"),
    "rejoin": (),
}
_BOUNDS: Final[dict[str, tuple[int, int]]] = {
    "sequence": (0, MAX_GOAL_ID),
    "number": (1, MAX_FLIGHT_NUMBER),
    "goal_id": (0, MAX_GOAL_ID),
    "heading_deg": (0, 359),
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
    if kind not in _FIELDS_BY_KIND:
        raise WingmanCommandError(
            f"'kind' must be one of {tuple(_FIELDS_BY_KIND)}, got {kind!r}"
        )
    allowed = ("sequence", "number", "goal_id", "kind", *_FIELDS_BY_KIND[kind])
    unknown = sorted(set(data) - set(allowed))
    if unknown:
        raise WingmanCommandError(f"fields not allowed for {kind!r}: {unknown}")
    given = {key: value for key, value in data.items() if value is not None}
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
    return command


def _checked(key: str, value: Any) -> Any:
    if key == "ref":
        if value not in ("agl", "msl"):
            raise WingmanCommandError(f"'ref' must be 'agl' or 'msl', got {value!r}")
        return value
    lo, hi = _BOUNDS[key]
    if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
        raise WingmanCommandError(
            f"{key!r} must be an integer in [{lo}, {hi}], got {value!r}"
        )
    return value
