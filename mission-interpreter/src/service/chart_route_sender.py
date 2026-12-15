"""Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware.

`plans/mi-b10-draw-route/plan.md` -- the brief page's "Draw on map". Turns
the resolved `NavEditRow`s into the raster chart viewer's HQ-sheet marks and
lays them on the chart: create a draft sheet "FPL", add the marks, publish
(`raster-chart-viewer/CLAUDE.md`, "API"). Called only from
`POST /missions/{key}/draw-route`, i.e. only when the pilot presses the
button.

Every press makes a new sheet; nothing is replaced, the player bins the old
one in the viewer (user, `plans/hq-chart-layers/plan.md` explore round 3).
The call is made here, server-side, because the viewer sends no CORS headers
-- the brief page's browser could not reach its API directly.

No retry: a failure is reported to the page, and the pilot presses again.
"""

from __future__ import annotations

import json
import math
import urllib.error
import urllib.request
from collections.abc import Sequence
from urllib.parse import quote, urlsplit

from service.nav_edit import NavEditRow

#: One HTTP exchange with the chart viewer, seconds. The pilot is waiting
#: on the brief page; the viewer answers in milliseconds on the LAN at
#: route sizes. A first cut, not measured (`waypoint_sender.SEND_TIMEOUT_S`
#: precedent).
SEND_TIMEOUT_S = 3.0

#: The sheet's name, as the viewer's layer list shows it (user, 2026-12-15).
SHEET_NAME = "FPL"

#: Mark colour (user, 2026-12-15: "use black color").
COLOR = "black"

#: Waypoint circle radius (user, 2026-12-15, plan U2: "use 300 m"; 50 m was
#: ~3 screen px across at the viewer's full zoom on the 32 m/px chart. Then,
#: once the line was 256 m wide: "double the WP circle radius").
WAYPOINT_RADIUS_M = 600.0

#: Pen width for circles and the route line. Must be given: the viewer's
#: default is 512 m (16 chart px), which buries the circles. 256 m = 8 chart
#: px at 32 m/px, half the viewer's own pen (user, 2026-12-15: the first cut,
#: 64 m = 2 chart px, drew "very thin"; "256m").
LINE_WIDTH_M = 256.0


class ChartRouteError(Exception):
    """The exchange with the chart viewer failed or was refused."""


def chart_mission_key(key: str) -> str:
    """The viewer's mission key for MI's 64-hex mission key: its first 12
    characters -- the same rule as the brief page's Map tab
    (`static/edit-sync.js`'s `chartMissionKey`), so the sheet lands on the
    chart the Map tab shows."""
    return key[:12]


def rows_to_marks(rows: Sequence[NavEditRow]) -> list[dict[str, object]]:
    """Rows -> viewer marks: one circle per row, in row order, then one
    polyline through every row (when there are at least two). Raises
    `ValueError` at the first row that is not resolved or not finite: a
    route with a hole would join the wrong waypoints, so nothing is drawn.
    Coordinates are `.miz` `[x, y]` (north, east), the viewer API's own
    convention."""
    points: list[list[float]] = []
    for row in rows:
        if row.error is not None or row.x is None or row.y is None:
            raise ValueError(
                f"waypoint {row.index} is not resolved: {row.error or 'no position'}"
            )
        if not (math.isfinite(row.x) and math.isfinite(row.y)):
            raise ValueError(f"waypoint {row.index} has a non-finite position")
        points.append([row.x, row.y])
    marks: list[dict[str, object]] = [
        {
            "kind": "circle",
            "at": point,
            "radius_m": WAYPOINT_RADIUS_M,
            "width_m": LINE_WIDTH_M,
            "color": COLOR,
        }
        for point in points
    ]
    if len(points) >= 2:
        marks.append(
            {
                "kind": "polyline",
                "points": points,
                "width_m": LINE_WIDTH_M,
                "color": COLOR,
            }
        )
    return marks


def _refusal_text(exc: urllib.error.HTTPError) -> str:
    """The viewer's own `{"error", "reason"?}` body, so the page can show
    why (e.g. `terrain_not_fitted`); the bare status when there is none."""
    try:
        body = json.loads(exc.read().decode("utf-8"))
    except (UnicodeDecodeError, ValueError, OSError):
        return str(exc.code)
    if not isinstance(body, dict):
        return str(exc.code)
    parts = [str(body[k]) for k in ("error", "reason") if body.get(k) is not None]
    return f"{exc.code} {': '.join(parts)}" if parts else str(exc.code)


def _exchange(
    method: str, url: str, body: object | None, timeout_s: float
) -> dict[str, object]:
    data = None if body is None else json.dumps(body, allow_nan=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    what = f"{method} {urlsplit(url).path}"
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        raise ChartRouteError(f"{what} answered {_refusal_text(exc)}") from exc
    except (urllib.error.URLError, OSError) as exc:
        # `OSError` covers a timeout while reading, which `urlopen` does not
        # wrap in `URLError`.
        raise ChartRouteError(f"{what} failed: {exc}") from exc
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ChartRouteError(f"{what} bad response: {exc}") from exc
    if not isinstance(payload, dict):
        raise ChartRouteError(f"{what} bad response: {payload!r}")
    return payload


def draw_route(
    viewer_url: str,
    mission_short_key: str,
    terrain: str,
    marks: list[dict[str, object]],
    timeout_s: float = SEND_TIMEOUT_S,
) -> str:
    """Create draft "FPL" for the mission, add `marks`, publish; returns the
    sheet id. A failure after the draft exists deletes it (best effort) so a
    refused route leaves no half-drawn draft behind. Raises
    `ChartRouteError` on any failure."""
    base = viewer_url.rstrip("/") + "/api/v1"
    created = _exchange(
        "POST",
        f"{base}/missions/{quote(mission_short_key, safe='')}/sheets",
        {"name": SHEET_NAME, "terrain": terrain},
        timeout_s,
    )
    sheet_id = created.get("sheet_id")
    if not isinstance(sheet_id, str) or not sheet_id:
        raise ChartRouteError(f"create sheet gave no sheet_id: {created!r}")
    sheet_url = f"{base}/sheets/{quote(sheet_id, safe='')}"
    try:
        _exchange("POST", f"{sheet_url}/marks", {"marks": marks}, timeout_s)
        _exchange("POST", f"{sheet_url}/publish", {}, timeout_s)
    except ChartRouteError:
        try:
            _exchange("DELETE", sheet_url, None, timeout_s)
        except ChartRouteError:
            pass  # the viewer sweeps unpublished drafts itself (DRAFT_TTL_S)
        raise
    return sheet_id
