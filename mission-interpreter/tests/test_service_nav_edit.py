"""Tests for `service.nav_edit.recompute_nav_table` (`plans/
mi-brief-nav-edit/plan.md`, Implementation Plan step 3) -- a clean edit,
a bad row that doesn't cascade to later rows, a blank-Place lookup, and
an unparseable refusal, and course/distance-defined rows. MGRS <-> DCS
position is converted in-process by `dcs_coords` on a real theatre
(user, 2026-12-11), so expected MGRS values are real grid references;
world-model is only asked for place names, via a real loopback
`http.server` double (mirrors `test_world_model_client.py`'s own
pattern), not a mocked `WorldModelClient`."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

import pytest

from service.nav_edit import NavEditWaypoint, recompute_nav_table
from world_enrich.world_model_client import WorldModelClient

_THEATRE = "Syria"

#: Every `/describe_position` answer -- only place names are asked of
#: world-model now; any coordinate gets the same nearby settlement.
_DESCRIBE_POSITION: dict[str, object] = {
    "nearest_settlement": {"name": "Jablah", "distance_m": 50.0},
    "inside_settlement": None,
    "nearest_airfield": None,
    "nearest_runway": None,
}


def _make_handler() -> type[BaseHTTPRequestHandler]:
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/describe_position":
                self._respond(200, _DESCRIBE_POSITION)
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
#: WP0's own resolved MGRS -- the real caller (`service.server`) resolves
#: this once (`resolve_wp0_mgrs`) and threads it in; DCS (0, 0) on Syria.
_WP0_MGRS = "36S YD 64649 79320"


def test_clean_edit_computes_leg_and_blank_place_lookup(
    world_client: WorldModelClient,
) -> None:
    waypoints = [NavEditWaypoint(place_name=None, mgrs="36S YD 70000 80000")]

    rows = recompute_nav_table(waypoints, _WP0, world_client, _WP0_MGRS)

    assert len(rows) == 2
    assert rows[0].index == 0
    assert rows[0].place_name == "Home Base"
    assert rows[0].mgrs == _WP0_MGRS
    assert rows[0].error is None

    row1 = rows[1]
    assert row1.error is None
    assert row1.mgrs == "36S YD 70000 80000"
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
        NavEditWaypoint(place_name=None, mgrs="36S YD 70000 80000"),  # resolves
        # I is never an MGRS letter -- refused by the conversion.
        NavEditWaypoint(place_name="Typed Name", mgrs="IJ 99999 99999"),
        NavEditWaypoint(place_name="Named", mgrs="70000 90000"),  # digits-only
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
    assert row3.mgrs == "36S YD 70000 90000"
    assert row3.place_name == "Named"

    # But row 3's *leg* is blank -- it touches the failed row 2, so no
    # course/distance is computed across that gap (Finding 1 / E6: only
    # the two legs touching a bad row go blank, not the rest of the row).
    assert row3.true_bearing_deg is None
    assert row3.distance_m is None


def test_typed_place_name_is_never_overwritten_by_a_lookup(
    world_client: WorldModelClient,
) -> None:
    waypoints = [NavEditWaypoint(place_name="My Own Name", mgrs="36S YD 70000 80000")]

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
    assert rows[1].mgrs == "36S YD 64643 79419"
    assert rows[1].true_bearing_deg == pytest.approx(0.0)
    assert rows[1].distance_m == pytest.approx(100.0)


def test_leg_defined_row_far_away_is_not_refused(
    world_client: WorldModelClient,
) -> None:
    """No region-bounds refusal any more (user decision D1 "c",
    2026-12-11): a leg ending 900 km east is converted like any other."""
    rows = recompute_nav_table([_leg(90.0, 900.0)], _WP0, world_client, _WP0_MGRS)
    assert rows[1].error is None
    assert rows[1].mgrs == "38S ND 68353 59283"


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


def _snail(text: str | None) -> NavEditWaypoint:
    return NavEditWaypoint(place_name="S", mgrs=None, defined_by="snail", snail=text)


def test_snail_rows_resolve_and_every_row_carries_a_snail_reference(
    world_client: WorldModelClient,
) -> None:
    """User, 2026-12-11: snail as an input and display alternative to
    MGRS. A short reference takes its zone from the row before; the typed
    depth is kept; MGRS is worked out at the cell centre."""
    waypoints = [
        NavEditWaypoint(place_name=None, mgrs="36S YD 70000 80000"),
        _snail("yd 9 - 9"),
    ]
    rows = recompute_nav_table(waypoints, _WP0, world_client, _WP0_MGRS)

    assert rows[0].snail is not None and rows[0].snail.startswith("36S YD ")
    assert rows[1].snail is not None and len(rows[1].snail.split()[2].split("-")) == 4
    assert rows[2].error is None
    assert rows[2].snail == "36S YD 9-9"
    # Centre of 9-9: 50 km, 50 km into the square (to within the 1 m the
    # projection round trip and MGRS truncation cost).
    assert rows[2].mgrs is not None
    _, square, east, north = rows[2].mgrs.split()
    assert square == "YD"
    assert abs(int(east) - 50000) <= 1 and abs(int(north) - 50000) <= 1
    assert rows[2].true_bearing_deg is not None


@pytest.mark.parametrize("bad", [None, "", "YD 0-1", "YD", "5-8-2", "YD 5-8-x"])
def test_unreadable_snail_is_refused(
    world_client: WorldModelClient, bad: str | None
) -> None:
    rows = recompute_nav_table([_snail(bad)], _WP0, world_client, _WP0_MGRS)
    assert rows[1].error is not None
    assert rows[1].mgrs is None and rows[1].snail is None


def test_rows_carry_resolved_positions(
    world_client: WorldModelClient,
) -> None:
    """Extended from the S2-P1 packet's packet-specified test.
    Row 0 (WP0) gets x/y from wp0 dict; resolved rows get their own x/y."""
    rows = recompute_nav_table(
        [
            NavEditWaypoint(place_name="Hama", mgrs="36S YD 64649 79320"),
            NavEditWaypoint(place_name="Sukhoi", mgrs="36S YD 81000 91000"),
        ],
        _WP0,
        world_client,
        _WP0_MGRS,
    )
    assert (rows[0].x, rows[0].y) == (float(_WP0["x"]), float(_WP0["y"]))
    assert isinstance(rows[1].x, float)
    assert isinstance(rows[1].y, float)
    # Their place names are carried through
    assert rows[0].place_name == "Home Base"
    assert rows[1].place_name == "Hama"


def test_error_row_has_no_position(
    world_client: WorldModelClient,
) -> None:
    """A row that cannot be resolved has x None and y None."""
    rows = recompute_nav_table(
        [NavEditWaypoint(place_name="Bad", mgrs="INVALID")],
        _WP0,
        world_client,
        _WP0_MGRS,
    )
    assert rows[1].x is None
    assert rows[1].y is None
    assert rows[1].error is not None


def test_typed_snail_deeper_than_shown_places_at_its_own_depth(
    world_client: WorldModelClient,
) -> None:
    """User, 2026-12-11: show depth up to 4, but allow more precise input.
    A depth-6 reference keeps its depth and places at that cell's centre."""
    rows = recompute_nav_table(
        [_snail("YD 9-9-9-9-9-9")], _WP0, world_client, _WP0_MGRS
    )
    assert rows[1].snail == "36S YD 9-9-9-9-9-9"
    assert rows[1].mgrs is not None
    _, _, east, north = rows[1].mgrs.split()
    # Within 2 m: cell-centre arithmetic, MGRS truncation and the projection
    # round trip each cost under a metre.
    assert abs(int(east) - 50000) <= 2 and abs(int(north) - 50000) <= 2
