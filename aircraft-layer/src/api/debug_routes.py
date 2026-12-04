"""The collector's `/debug/*` endpoints -- testing aid, user direction
2026-12-04 (DCS World video game add-on; nothing here controls real
hardware). Served only when the collector runs with `--debug-api`;
otherwise every `/debug/*` path answers 404 like any unknown path.

- `GET /debug/trace?since=<t>&fields=a,b&limit=<n>&every=<k>` -- the
  flight trace rows `Export.lua` forwarded (`collector.debug_buffer`).
- `GET /debug/acks?since=<n>` -- `Export.lua`'s answers to the debug ops.
- `POST /debug/pulse` `{"axis", "offset", "hold_s", "min_agl_m"?}` -- one
  control movement on top of the law's command (`debug_api.lua`).
- `POST /debug/hold` `{"axis", "value", "hold_s", "ramp_s"?, "min_agl_m"?,
  "release_s"?}`
  -- one control written at an absolute value, the law's output on it
  ignored, reached over `ramp_s` (`debug_api.lua`).
- `POST /debug/release` `{}` -- end every hold and the pulse.
- `POST /debug/profile` `{"key", "value"}` or `{"reset": true}` -- change
  one numeric law setting for this mission, or restore them all.

The POSTs only say whether the op was sent; whether `Export.lua` took it
arrives in `/debug/acks`, like `fd_acks` for the flight channel.
"""

from __future__ import annotations

import math
import re
from typing import Any
from urllib.parse import parse_qs

from collector.command_sender import CommandSender, CommandSendError
from collector.debug_buffer import TRACE_MAX_ROWS, DebugBuffer

TRACE_PATH = "/debug/trace"
ACKS_PATH = "/debug/acks"
PULSE_PATH = "/debug/pulse"
PROFILE_PATH = "/debug/profile"
HOLD_PATH = "/debug/hold"
RELEASE_PATH = "/debug/release"

_AXES = ("pitch", "roll", "pedals", "collective")
_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
_FIELD_RE = re.compile(r"^[A-Za-z0-9_+\-]{1,64}$")

Response = tuple[int, Any]


def _num(value: object) -> float | None:
    """A finite JSON number as a float, else None (bools are not numbers)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def _one(query: dict[str, list[str]], name: str) -> str | None:
    values = query.get(name)
    return values[-1] if values else None


def handle_get(path: str, query_string: str, buffer: DebugBuffer) -> Response:
    query = parse_qs(query_string)
    if path == TRACE_PATH:
        since: float | None = None
        raw_since = _one(query, "since")
        if raw_since is not None:
            try:
                since = float(raw_since)
            except ValueError:
                return 400, {"error": "'since' must be a number"}
            if not math.isfinite(since):
                return 400, {"error": "'since' must be finite"}
        fields: list[str] | None = None
        raw_fields = _one(query, "fields")
        if raw_fields:
            fields = [f for f in raw_fields.split(",") if f]
            if not all(_FIELD_RE.match(f) for f in fields):
                return 400, {"error": "'fields' must be comma-separated names"}
        try:
            limit = int(_one(query, "limit") or TRACE_MAX_ROWS)
            every = int(_one(query, "every") or 1)
        except ValueError:
            return 400, {"error": "'limit' and 'every' must be whole numbers"}
        if not (1 <= limit <= TRACE_MAX_ROWS) or not (1 <= every <= 1000):
            return 400, {
                "error": f"'limit' must be 1..{TRACE_MAX_ROWS}, 'every' 1..1000"
            }
        return 200, buffer.trace_since(since, fields, limit, every)
    if path == ACKS_PATH:
        try:
            since_n = int(_one(query, "since") or 0)
        except ValueError:
            return 400, {"error": "'since' must be a whole number"}
        return 200, {"acks": buffer.acks_since(since_n)}
    return 404, {"error": f"not found: {path}"}


def _validate_pulse(data: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    axis = data.get("axis")
    if axis not in _AXES:
        return None, f"'axis' must be one of {list(_AXES)}"
    offset = _num(data.get("offset"))
    if offset is None or not (-2.0 <= offset <= 2.0):
        return None, "'offset' must be a number from -2 to 2"
    hold_s = _num(data.get("hold_s"))
    if hold_s is None or not (0.0 < hold_s <= 60.0):
        return None, "'hold_s' must be a number over 0 and at most 60"
    op: dict[str, Any] = {
        "op": "debug_pulse",
        "axis": axis,
        "offset": offset,
        "hold_s": hold_s,
    }
    if "min_agl_m" in data:
        min_agl_m = _num(data["min_agl_m"])
        if min_agl_m is None or min_agl_m < 0.0:
            return None, "'min_agl_m' must be a number, 0 or more"
        op["min_agl_m"] = min_agl_m
    return op, None


def _validate_hold(data: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    axis = data.get("axis")
    if axis not in _AXES:
        return None, f"'axis' must be one of {list(_AXES)}"
    value = _num(data.get("value"))
    if value is None or not (-1.0 <= value <= 1.0):
        return None, "'value' must be a number from -1 to 1"
    hold_s = _num(data.get("hold_s"))
    if hold_s is None or not (0.0 < hold_s <= 60.0):
        return None, "'hold_s' must be a number over 0 and at most 60"
    op: dict[str, Any] = {
        "op": "debug_hold",
        "axis": axis,
        "value": value,
        "hold_s": hold_s,
    }
    if "ramp_s" in data:
        ramp_s = _num(data["ramp_s"])
        if ramp_s is None or not (0.0 <= ramp_s <= 30.0):
            return None, "'ramp_s' must be a number from 0 to 30"
        op["ramp_s"] = ramp_s
    if "min_agl_m" in data:
        min_agl_m = _num(data["min_agl_m"])
        if min_agl_m is None or min_agl_m < 0.0:
            return None, "'min_agl_m' must be a number, 0 or more"
        op["min_agl_m"] = min_agl_m
    if "release_s" in data:
        release_s = _num(data["release_s"])
        if release_s is None or not (0.0 <= release_s <= 10.0):
            return None, "'release_s' must be a number from 0 to 10"
        op["release_s"] = release_s
    return op, None


def _validate_profile(
    data: dict[str, Any],
) -> tuple[dict[str, Any] | None, str | None]:
    if data.get("reset") is True:
        return {"op": "debug_profile", "reset": True}, None
    key = data.get("key")
    if not isinstance(key, str) or not _KEY_RE.match(key):
        return None, "'key' must be a plain setting name"
    value = _num(data.get("value"))
    if value is None:
        return None, "'value' must be a finite number"
    return {"op": "debug_profile", "key": key, "value": value}, None


def handle_post(
    path: str, data: object, command_sender: CommandSender | None
) -> Response:
    if path not in (PULSE_PATH, PROFILE_PATH, HOLD_PATH, RELEASE_PATH):
        return 404, {"error": f"not found: {path}"}
    if command_sender is None:
        return 503, {"error": "command channel not configured"}
    if not isinstance(data, dict):
        return 400, {"error": "body must be a JSON object"}
    if path == PULSE_PATH:
        op, error = _validate_pulse(data)
    elif path == HOLD_PATH:
        op, error = _validate_hold(data)
    elif path == RELEASE_PATH:
        op, error = {"op": "debug_release"}, None
    else:
        op, error = _validate_profile(data)
    if op is None:
        return 400, {"error": error}
    try:
        command_sender.send_debug(op)
    except CommandSendError as exc:
        return 502, {"error": str(exc)}
    return 200, {"sent": op}
