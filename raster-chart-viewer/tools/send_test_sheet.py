#!/usr/bin/env python3
"""Stand-in for the Mission Interpreter (plan Stage 3/5, [[RC-4]]): sends
one HQ sheet to a running raster chart viewer through its REST API.

DCS World video game add-on -- this posts drawing instructions (circles,
a polyline, text labels) to a browser-based chart viewer over the LAN;
nothing here touches real hardware or any live DCS process.

Two modes:

  --route POINTS.json
      Numbered waypoint circles (WP 0, WP 1, ...) joined by one
      polyline, from a JSON list of `[x, y]` pairs -- the API's DCS
      map/`.miz` convention (x north, y east, metres; plan "Axis
      naming", U0: "the start point is WP 0").

  --fit-check --points POINTS.json
      One circle and text label per `"acceptance"`-role control point
      in POINTS.json (`tools/fit_chart.py fit-points`'s own output --
      there is no committed default any more, U12: a fit, and anything
      measured off ED's chart pictures, stays on the user's own
      machine), so the user can judge the fit's quality by eye against
      the chart underneath it (Stage 5's desk check: "lays every
      acceptance feature on the chart"). **Refuses cleanly, no
      traceback**, if POINTS.json does not exist or has no qualifying
      record.

Every mode: create a draft, add every mark as one batch, publish --
refusing cleanly before the first request if that batch would exceed
`MARKS_PER_BATCH` (the server's own per-sheet cap, mirrored here rather
than imported, since this script deliberately pulls in no in-repo
package).

**`--mission <key>` (plan Stage 4, [[RC-5]])**: HQ sheets are now kept
per mission short key, not per terrain (`sheets.SheetStore`'s own
module docstring) -- `--terrain` is still required (it picks which
`ChartFit` a sheet is drawn against, and is only ever consulted by the
server the *first* time a given mission key gets a sheet), but the
sheet itself lives under `--mission`.

`urllib.request` only (stdlib) -- this is a throwaway test/ops script,
not pipeline code, so it does not pull in `dcs_coords` or any other
in-repo dependency.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_BASE_URL = "http://127.0.0.1:7801"

#: Mirrors `raster_chart_viewer.mission_layers.is_valid_mission_key`'s
#: own pattern (12 lowercase hex characters) -- this script imports no
#: in-repo package (module docstring), so a plain re-check here gives a
#: clean error before the first request rather than a bare 400/404 from
#: the server.
_MISSION_KEY_RE = re.compile(r"^[0-9a-f]{12}$")

#: Mirrors `raster_chart_viewer.sheets.MARKS_PER_SHEET_MAX` -- this
#: script deliberately does not import any in-repo package (module
#: docstring), so it cannot read that constant directly. A fresh sheet
#: starts at 0 marks, so this is also this script's own per-sheet
#: ceiling; `fit-points` over a terrain with many navaids/graticule
#: crossings is the one caller that could plausibly reach it.
MARKS_PER_BATCH = 500

#: Waypoint circle radius/width and the fit-check feature circle's own,
#: in ground metres -- first cuts, chosen so a circle is clearly visible
#: on the 32m chart without hiding the feature it marks. Not behaviour-
#: affecting (nothing Petrovich does depends on this throwaway tool), so
#: a plain constant rather than the tuning mechanism.
WAYPOINT_RADIUS_M = 300.0
#: A fit-check mark is a thin open ring with its label to the side: the
#: user judges whether the printed crossing sits in the middle, so the
#: ink must not cover it (the pen's default 512 m line would fill it in).
FIT_CHECK_RADIUS_M = 500.0
FIT_CHECK_WIDTH_M = 64.0
FIT_CHECK_LABEL_OFFSET_M = 700.0
LABEL_SIZE_M = 300.0


def _post(base_url: str, path: str, body: dict[str, Any]) -> dict[str, Any]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}{path}",
        data=data,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        detail = json.loads(raw) if raw else {}
        raise SystemExit(f"{path}: HTTP {exc.code}: {detail}") from exc


def _create_draft(
    base_url: str, mission: str, terrain: str, name: str
) -> dict[str, Any]:
    return _post(
        base_url,
        f"/api/v1/missions/{mission}/sheets",
        {"name": name, "terrain": terrain},
    )


def _add_marks(
    base_url: str, sheet_id: str, marks: list[dict[str, Any]]
) -> dict[str, Any]:
    return _post(base_url, f"/api/v1/sheets/{sheet_id}/marks", {"marks": marks})


def _publish(base_url: str, sheet_id: str) -> dict[str, Any]:
    return _post(base_url, f"/api/v1/sheets/{sheet_id}/publish", {})


def _send_sheet(
    base_url: str, mission: str, terrain: str, name: str, marks: list[dict[str, Any]]
) -> str:
    if len(marks) > MARKS_PER_BATCH:
        raise SystemExit(
            f"{len(marks)} marks exceeds the server's per-sheet cap of "
            f"{MARKS_PER_BATCH} -- split the points file and send more than "
            "one sheet, rather than one that the server will refuse."
        )
    created = _create_draft(base_url, mission, terrain, name)
    sheet_id = str(created["sheet_id"])
    print(f"draft {sheet_id} (fit confidence: {created['fit']['confidence']})")
    _add_marks(base_url, sheet_id, marks)
    print(f"added {len(marks)} marks")
    _publish(base_url, sheet_id)
    print(f"published {sheet_id} on mission {mission} ({terrain})")
    return sheet_id


def _route_marks(points: list[list[float]], color: str) -> list[dict[str, Any]]:
    """Numbered waypoint circles (WP 0 at `points[0]`, per U0) joined by
    one polyline through every point in order."""
    marks: list[dict[str, Any]] = []
    for i, point in enumerate(points):
        marks.append(
            {
                "kind": "circle",
                "at": point,
                "radius_m": WAYPOINT_RADIUS_M,
                "color": color,
            }
        )
        marks.append(
            {
                "kind": "text",
                "at": point,
                "text": f"WP{i}",
                "size_m": LABEL_SIZE_M,
                "color": color,
            }
        )
    if len(points) >= 2:
        marks.append({"kind": "polyline", "points": points, "color": color})
    return marks


def _load_route(path: Path) -> list[list[float]]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise SystemExit(f"--route: cannot read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise SystemExit(f"--route: {path} is not valid JSON: {exc}") from exc
    if not isinstance(raw, list) or not all(
        isinstance(p, list) and len(p) == 2 for p in raw
    ):
        raise SystemExit(f"--route: {path} must be a JSON list of [x, y] pairs")
    return [[float(p[0]), float(p[1])] for p in raw]


def _fit_check_marks(points_path: Path, color: str) -> list[dict[str, Any]]:
    """One circle and text label per `role == "acceptance"` record in
    `points_path` -- `tools/fit_chart.py fit-points`'s own output
    (Stage 2.6; there is no committed points file any more, U12). Each
    record's `dcs_x`/`dcs_z` goes through the API's own `[x, y]`
    convention (`y` is the DCS `z`) -- the same mapping `sheets.py`'s
    `api_point_to_xz` applies on the server, so a feature placed
    through this tool and a feature placed by the Mission Interpreter
    later take the exact same path."""
    if not points_path.is_file():
        raise SystemExit(
            f"--fit-check: no points file at {points_path} -- run "
            "`fit_chart.py fit-points --fit <fit.json> --dcs-install ... "
            f"--out {points_path}` first."
        )
    try:
        raw = json.loads(points_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(
            f"--fit-check: {points_path} is not valid JSON: {exc}"
        ) from exc
    if not isinstance(raw, list):
        raise SystemExit(f"--fit-check: {points_path} must be a JSON list of records")

    marks: list[dict[str, Any]] = []
    for record in raw:
        if not isinstance(record, dict) or record.get("role") != "acceptance":
            continue
        try:
            x = float(record["dcs_x"])
            z = float(record["dcs_z"])
        except (KeyError, TypeError, ValueError) as exc:
            raise SystemExit(
                f"--fit-check: {points_path}: record {record.get('id', '?')!r} "
                f"is missing a finite dcs_x/dcs_z: {exc}"
            ) from exc
        label = str(record.get("id", "?"))
        marks.append(
            {
                "kind": "circle",
                "at": [x, z],
                "radius_m": FIT_CHECK_RADIUS_M,
                "width_m": FIT_CHECK_WIDTH_M,
                "color": color,
            }
        )
        if record.get("no_label") is True:
            continue
        # `fit_chart.py fit-points` names an on-fit label spot (RC-B5: the
        # default east one can fall off a fit's own border); an older
        # points file without one keeps the default.
        try:
            label_at = [
                float(record.get("label_dcs_x", x)),
                float(record.get("label_dcs_z", z + FIT_CHECK_LABEL_OFFSET_M)),
            ]
        except (TypeError, ValueError) as exc:
            raise SystemExit(
                f"--fit-check: {points_path}: record {label!r} has a bad label position: {exc}"
            ) from exc
        if not all(math.isfinite(v) for v in label_at):
            raise SystemExit(
                f"--fit-check: {points_path}: record {label!r} has a non-finite label position"
            )
        marks.append(
            {
                "kind": "text",
                "at": label_at,
                "text": label,
                "size_m": LABEL_SIZE_M,
                "color": color,
            }
        )
    if not marks:
        raise SystemExit(
            f"--fit-check: {points_path} has no role=='acceptance' records"
        )
    return marks


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--route",
        type=Path,
        metavar="POINTS.json",
        help="JSON list of [x, y] waypoints.",
    )
    mode.add_argument(
        "--fit-check", action="store_true", help="Send every acceptance control point."
    )
    parser.add_argument(
        "--base-url", default=DEFAULT_BASE_URL, help="Viewer server base URL."
    )
    parser.add_argument(
        "--mission",
        required=True,
        help=(
            "Mission short key (12 lowercase hex characters) the sheet "
            "belongs to -- RC-5: HQ sheets are kept per mission, not per "
            "terrain any more."
        ),
    )
    parser.add_argument(
        "--terrain",
        default="Syria",
        help=(
            "Terrain name, to pick the fit -- only consulted by the "
            "server the first time --mission's key gets a sheet."
        ),
    )
    parser.add_argument(
        "--name", default=None, help="Sheet name (default depends on mode)."
    )
    parser.add_argument("--color", default="red", choices=("red", "blue", "black"))
    parser.add_argument(
        "--points",
        type=Path,
        default=None,
        help=(
            "Control points file for --fit-check -- required: "
            "`fit_chart.py fit-points`'s own output. There is no "
            "committed default any more (U12)."
        ),
    )
    args = parser.parse_args(argv)
    if args.fit_check and args.points is None:
        parser.error(
            "--fit-check requires --points (the output of "
            "`fit_chart.py fit-points` -- there is no committed default "
            "any more, U12)"
        )
    if not _MISSION_KEY_RE.match(args.mission):
        parser.error(f"--mission {args.mission!r} must be 12 lowercase hex characters")
    return args


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)

    if args.route is not None:
        points = _load_route(args.route)
        marks = _route_marks(points, args.color)
        name = args.name or f"Route ({len(points)} WP)"
    else:
        marks = _fit_check_marks(args.points, args.color)
        name = args.name or "Fit check"

    _send_sheet(args.base_url, args.mission, args.terrain, name, marks)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
