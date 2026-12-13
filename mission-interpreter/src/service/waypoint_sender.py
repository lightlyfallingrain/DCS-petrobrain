"""Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware.

`plans/waypoints/plan.md` Stage 2 -- the waypoint sender. Turns the brief
page's resolved `NavEditRow`s into body-layer's waypoint wire format and
pushes it: `DELETE /waypoints`, then `POST /waypoints`. Called only from
`POST /missions/{key}/send-waypoints`, i.e. only when the pilot presses Send
(user, 2026-12-13: *"MI sends when player pushes send -button. No other
logic."*).

Wire format (body-layer's `belief.waypoints.parse_waypoint_batch`): a JSON
array in waypoint order, the array position being the waypoint number, each
item `{"x", "z", "label", "altitude_m", "altitude_ref", "speed_mps", "tot",
"notes", "action"}`. MI's route calls the second planar coordinate `y`; the
wire calls it `z`. The extra fields are always `null` in this item.

No retry: a failure is reported to the page, and the pilot presses Send again.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Sequence

from service.nav_edit import NavEditRow

#: One HTTP exchange with body-layer, seconds. The pilot is waiting on the
#: brief page for the answer, and body-layer replies in milliseconds on the
#: LAN; a first cut, not measured.
SEND_TIMEOUT_S = 3.0


class WaypointSendError(Exception):
    """The exchange with body-layer failed or did not confirm the list."""


def rows_to_wire(rows: Sequence[NavEditRow]) -> list[dict[str, object]]:
    """Rows -> wire items, in row order. Raises `ValueError` at the first row
    that is not resolved (`error` set, or no position): a list with a hole
    would renumber every later waypoint, so nothing is sent."""
    wire: list[dict[str, object]] = []
    for row in rows:
        if row.error is not None or row.x is None or row.y is None:
            raise ValueError(
                f"waypoint {row.index} is not resolved: {row.error or 'no position'}"
            )
        wire.append(
            {
                "x": row.x,
                "z": row.y,
                "label": row.place_name,
                "altitude_m": None,
                "altitude_ref": None,
                "speed_mps": None,
                "tot": None,
                "notes": None,
                "action": None,
            }
        )
    return wire


def _exchange(
    method: str, url: str, body: bytes | None, timeout_s: float
) -> dict[str, object]:
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        raise WaypointSendError(f"{method} /waypoints answered {exc.code}") from exc
    except (urllib.error.URLError, OSError) as exc:
        # `OSError` covers a timeout while reading, which `urlopen` does not
        # wrap in `URLError`.
        raise WaypointSendError(f"{method} /waypoints failed: {exc}") from exc
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise WaypointSendError(f"{method} /waypoints bad response: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("ok") is not True:
        raise WaypointSendError(f"{method} /waypoints did not confirm: {payload!r}")
    return payload


def send_waypoints(
    body_layer_url: str,
    wire: list[dict[str, object]],
    timeout_s: float = SEND_TIMEOUT_S,
) -> int:
    """`DELETE` then `POST` `{body_layer_url}/waypoints`; returns the count
    body-layer confirms. Raises `WaypointSendError` on any failure."""
    url = body_layer_url.rstrip("/") + "/waypoints"
    _exchange("DELETE", url, None, timeout_s)
    payload = _exchange("POST", url, json.dumps(wire).encode("utf-8"), timeout_s)
    count = payload.get("count")
    if isinstance(count, bool) or not isinstance(count, int):
        raise WaypointSendError(f"POST /waypoints gave no count: {payload!r}")
    return count
