"""Tests for `service.nav_edit.recompute_nav_table` (`plans/
mi-brief-nav-edit/plan.md`, Implementation Plan step 3) -- a clean edit,
a bad row that doesn't cascade to later rows, a blank-Place lookup, and
an out-of-theatre/unparseable refusal. Exercised against a real
loopback `http.server` double (mirrors `test_world_model_client.py`'s
own pattern), not a mocked `WorldModelClient`."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from service.nav_edit import NavEditWaypoint, recompute_nav_table
from world_enrich.world_model_client import WorldModelClient

_THEATRE = "TestTheatre"

#: `mgrs` query value -> response body (or `None` for a 400 "refused").
_MGRS_TO_POSITION: dict[str, dict[str, float] | None] = {
    "37S BV 10000 10000": {"x": 100.0, "z": 200.0},
    "37S BV 99999 99999": None,  # the deliberately "out of theatre" row
    "37S BV 10000 20000": {"x": 500.0, "z": 600.0},
    "37S BV 10000 00000": {"x": 100.0, "z": 0.0},
}

#: `(x, z)` query values -> `/describe_position` response body.
_DESCRIBE_POSITION: dict[tuple[float, float], dict[str, object]] = {
    (0.0, 0.0): {"mgrs": "37S BV 00000 00000"},
    # Leg-defined rows: 0.1 km on 000° from WP0; 0.1 km on 090° from WP0
    # lands on a point world-model then refuses as outside the region.
    (100.0, 0.0): {"mgrs": "37S BV 10000 00000"},
    (0.0, 100.0): {"mgrs": "37S BV 99999 99999"},
    (100.0, 200.0): {
        "mgrs": "37S BV 10000 10000",
        "nearest_settlement": {"name": "Jablah", "distance_m": 50.0},
        "inside_settlement": None,
        "nearest_airfield": None,
        "nearest_runway": None,
    },
}


def _make_handler() -> type[BaseHTTPRequestHandler]:
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            if parsed.path == "/describe_position":
                key = (float(params["x"]), float(params["z"]))
                body = _DESCRIBE_POSITION.get(key, {"mgrs": None})
                self._respond(200, body)
            elif parsed.path == "/mgrs_to_position":
                mgrs = params.get("mgrs", "")
                body = _MGRS_TO_POSITION.get(mgrs)
                if body is None:
                    self._respond(
                        400, {"error": f"MGRS {mgrs!r} outside the built region"}
                    )
                else:
                    self._respond(200, body)
            else:
                self._respond(404, {"error": "not found"})

        def _respond(self, status: int, body: object) -> None:
            payload = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            pass

    return _Handler


@pytest.fixture
def world_client() -> Iterator[WorldModelClient]:
    httpd = HTTPServer(("127.0.0.1", 0), _make_handler())
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield WorldModelClient(
            base_url=f"http://127.0.0.1:{httpd.server_address[1]}", theatre=_THEATRE
        )
    finally:
        httpd.shutdown()
        httpd.server_close()


_WP0 = {"index": 0, "x": 0.0, "y": 0.0, "place_name": "Home Base"}
#: WP0's own resolved MGRS -- the real caller (`service.server`) now
#: resolves this once (`resolve_wp0_mgrs`) and threads it in, rather
#: than `recompute_nav_table` re-deriving it on every call (see that
#: function's own docstring); matches `_DESCRIBE_POSITION[(0.0, 0.0)]`.
_WP0_MGRS = "37S BV 00000 00000"


def test_clean_edit_computes_leg_and_blank_place_lookup(
    world_client: WorldModelClient,
) -> None:
    waypoints = [NavEditWaypoint(place_name=None, mgrs="37S BV 10000 10000")]

    rows = recompute_nav_table(waypoints, _WP0, world_client, _WP0_MGRS)

    assert len(rows) == 2
    assert rows[0].index == 0
    assert rows[0].place_name == "Home Base"
    assert rows[0].mgrs == "37S BV 00000 00000"
    assert rows[0].error is None

    row1 = rows[1]
    assert row1.error is None
    assert row1.mgrs == "37S BV 10000 10000"
    # Blank Place looked up from the world model (within 400 m).
    assert row1.place_name == "Jablah"
    assert row1.true_bearing_deg is not None
    assert row1.distance_m is not None


def test_edit_to_done_with_nothing_typed_is_the_callers_job(
    world_client: WorldModelClient,
) -> None:
    # E3 holds structurally in the browser (no waypoints array means no
    # call at all) -- here, an empty array still recomputes to "just
    # WP0", which is the expected shape for that structural guarantee.
    rows = recompute_nav_table([], _WP0, world_client, _WP0_MGRS)
    assert len(rows) == 1
    assert rows[0].true_bearing_deg is None
    assert rows[0].distance_m is None


def test_bad_row_does_not_cascade_to_later_rows(world_client: WorldModelClient) -> None:
    waypoints = [
        NavEditWaypoint(place_name=None, mgrs="37S BV 10000 10000"),  # resolves
        NavEditWaypoint(place_name="Typed Name", mgrs="BV 99999 99999"),  # refused
        NavEditWaypoint(place_name="Named", mgrs="10000 20000"),  # digits-only
    ]

    rows = recompute_nav_table(waypoints, _WP0, world_client, _WP0_MGRS)

    assert len(rows) == 4
    row1, row2, row3 = rows[1], rows[2], rows[3]

    assert row1.error is None

    # Row 2 is refused -- error set, no position, no leg.
    assert row2.error is not None
    assert row2.place_name == "Typed Name"  # stays exactly as typed
    assert row2.true_bearing_deg is None
    assert row2.distance_m is None
    assert row2.mgrs is None

    # Row 3's own shorthand completes against row 1 (the nearest row that
    # actually resolved), not row 2 -- so it still resolves even though
    # its immediate predecessor failed.
    assert row3.error is None
    assert row3.mgrs == "37S BV 10000 20000"
    assert row3.place_name == "Named"

    # But row 3's *leg* is blank -- it touches the failed row 2, so no
    # course/distance is computed across that gap (Finding 1 / E6: only
    # the two legs touching a bad row go blank, not the rest of the row).
    assert row3.true_bearing_deg is None
    assert row3.distance_m is None


def test_typed_place_name_is_never_overwritten_by_a_lookup(
    world_client: WorldModelClient,
) -> None:
    waypoints = [NavEditWaypoint(place_name="My Own Name", mgrs="37S BV 10000 10000")]

    rows = recompute_nav_table(waypoints, _WP0, world_client, _WP0_MGRS)

    assert rows[1].place_name == "My Own Name"


def test_unparseable_mgrs_shorthand_is_refused_before_any_lookup(
    world_client: WorldModelClient,
) -> None:
    waypoints = [NavEditWaypoint(place_name=None, mgrs="not an mgrs string")]

    rows = recompute_nav_table(waypoints, _WP0, world_client, _WP0_MGRS)

    assert rows[1].error is not None
    assert rows[1].mgrs is None


def test_no_position_typed_is_its_own_error(world_client: WorldModelClient) -> None:
    waypoints = [NavEditWaypoint(place_name="Somewhere", mgrs=None)]
    rows = recompute_nav_table(waypoints, _WP0, world_client, _WP0_MGRS)
    assert rows[1].error is not None
    assert rows[1].place_name == "Somewhere"


def _leg(course: float | None, distance_km: float | None) -> NavEditWaypoint:
    return NavEditWaypoint(
        place_name="Leg",
        mgrs=None,
        defined_by="leg",
        course_deg=course,
        distance_km=distance_km,
    )


def test_leg_defined_row_gets_its_mgrs_from_course_and_distance(
    world_client: WorldModelClient,
) -> None:
    """2026-12-11, user: "set course and distance (edit the fields) ->
    MGRS calculated"."""
    rows = recompute_nav_table([_leg(0.0, 0.1)], _WP0, world_client, _WP0_MGRS)

    assert rows[1].error is None
    assert rows[1].mgrs == "37S BV 10000 00000"
    assert rows[1].true_bearing_deg == pytest.approx(0.0)
    assert rows[1].distance_m == pytest.approx(100.0)


def test_leg_defined_row_refused_outside_the_region(
    world_client: WorldModelClient,
) -> None:
    rows = recompute_nav_table([_leg(90.0, 0.1)], _WP0, world_client, _WP0_MGRS)
    assert rows[1].mgrs is None
    assert rows[1].error is not None
    assert "outside" in rows[1].error


@pytest.mark.parametrize(
    ("course", "distance_km"),
    [(None, 1.0), (10.0, None), (-1.0, 1.0), (361.0, 1.0), (10.0, 0.0), (10.0, 5000.0)],
)
def test_leg_defined_row_with_insane_values_is_refused(
    world_client: WorldModelClient, course: float | None, distance_km: float | None
) -> None:
    rows = recompute_nav_table(
        [_leg(course, distance_km)], _WP0, world_client, _WP0_MGRS
    )
    assert rows[1].mgrs is None
    assert rows[1].error is not None


def test_leg_defined_row_after_a_failed_row_fails(
    world_client: WorldModelClient,
) -> None:
    waypoints = [
        NavEditWaypoint(place_name="Bad", mgrs="not an mgrs string"),
        _leg(0.0, 0.1),
    ]
    rows = recompute_nav_table(waypoints, _WP0, world_client, _WP0_MGRS)
    assert rows[2].mgrs is None
    assert rows[2].error == "previous waypoint has no position to measure from"
