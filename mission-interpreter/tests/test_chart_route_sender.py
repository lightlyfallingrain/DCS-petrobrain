"""`service.chart_route_sender` (`plans/mi-b10-draw-route/plan.md`) -- DCS
World video game add-on. `rows_to_marks` mapping, and `draw_route` against a
recording loopback server on port 0 standing in for the raster chart viewer's
HQ-sheet API."""

from __future__ import annotations

import json
import math
import socket
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from service.chart_route_sender import (
    ALLIED_GROUND_MERGE_DISTANCE_M,
    ALLIED_GROUND_RADIUS_M,
    COLOR,
    LABEL_GAP_M,
    LABEL_SIZE_M,
    LINE_WIDTH_M,
    SHEET_NAME,
    TAG_DISTANCE_M,
    TAG_LINE_WIDTH_M,
    WAYPOINT_RADIUS_M,
    ChartRouteError,
    allied_flight_marks,
    allied_ground_marks,
    chart_mission_key,
    coalition_color,
    draw_route,
    ground_label,
    publish_sheet,
    rows_to_marks,
    shape_count,
)
from service.nav_edit import NavEditRow


def _row(
    index: int, x: float | None, y: float | None, error: str | None = None
) -> NavEditRow:
    return NavEditRow(
        index=index,
        place_name=f"P{index}",
        true_bearing_deg=None,
        distance_m=None,
        mgrs=None,
        error=error,
        x=x,
        y=y,
    )


# -- rows_to_marks -------------------------------------------------------


def test_marks_are_one_circle_per_row_then_one_line_in_row_order() -> None:
    marks = rows_to_marks([_row(0, 10.0, 20.0), _row(1, 30.0, 40.0), _row(2, 5.0, 6.0)])
    circles = [m for m in marks if m["kind"] == "circle"]
    lines = [m for m in marks if m["kind"] == "polyline"]
    assert [c["at"] for c in circles] == [[10.0, 20.0], [30.0, 40.0], [5.0, 6.0]]
    assert len(lines) == 1
    assert lines[0]["points"] == [[10.0, 20.0], [30.0, 40.0], [5.0, 6.0]]
    for mark in marks:
        assert mark["color"] == COLOR == "black"
    for mark in circles + lines:
        assert mark["width_m"] == LINE_WIDTH_M
    assert all(c["radius_m"] == WAYPOINT_RADIUS_M == 600.0 for c in circles)


def test_each_waypoint_is_labelled_wp_n_beside_its_circle() -> None:
    marks = rows_to_marks([_row(0, 10.0, 20.0), _row(1, 30.0, 40.0)])
    labels = [m for m in marks if m["kind"] == "text"]
    assert [m["text"] for m in labels] == ["WP0", "WP1"]
    assert labels[1]["at"] == [30.0, 40.0 + WAYPOINT_RADIUS_M + LABEL_GAP_M]
    assert all(m["size_m"] == LABEL_SIZE_M == 1200.0 for m in labels)


def test_single_waypoint_is_a_circle_and_no_line() -> None:
    marks = rows_to_marks([_row(0, 1.0, 2.0)])
    assert [m["kind"] for m in marks] == ["circle", "text"]


def test_unresolved_row_refuses_the_whole_route() -> None:
    with pytest.raises(ValueError, match="waypoint 1 is not resolved: bad MGRS"):
        rows_to_marks([_row(0, 1.0, 2.0), _row(1, None, None, error="bad MGRS")])


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_position_refuses_the_whole_route(bad: float) -> None:
    with pytest.raises(ValueError, match="waypoint 1 has a non-finite position"):
        rows_to_marks([_row(0, 1.0, 2.0), _row(1, bad, 2.0)])


def test_chart_mission_key_is_first_twelve_hex() -> None:
    assert chart_mission_key("0123456789ab" + "f" * 52) == "0123456789ab"


# -- allied operations (`plans/mi-b13-draw-allied/plan.md`) ---------------


def _flight(relevant: bool, *points: tuple[float, float]) -> dict[str, object]:
    return {
        "callsign": "Dodge11",
        "relevant": relevant,
        "waypoints": [{"index": i, "x": x, "y": y} for i, (x, y) in enumerate(points)],
    }


@pytest.mark.parametrize(
    ("side", "color"),
    [
        ("red", "red"),
        ("blue", "blue"),
        ("neutrals", "black"),
        (None, "black"),
        (3, "black"),
    ],
)
def test_coalition_color(side: object, color: str) -> None:
    assert coalition_color(side) == color


def test_allied_flights_are_one_line_per_listed_flight_in_route_order() -> None:
    marks = allied_flight_marks(
        [
            _flight(True, (1.0, 2.0), (3.0, 4.0), (5.0, 6.0)),
            _flight(False, (7.0, 8.0), (9.0, 10.0)),
            _flight(True, (11.0, 12.0), (13.0, 14.0)),
        ],
        "blue",
    )
    lines = [
        m for m in marks if m["kind"] == "polyline" and m["width_m"] == LINE_WIDTH_M
    ]
    assert shape_count(marks) == 2
    assert [m["points"] for m in lines] == [
        [[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]],
        [[11.0, 12.0], [13.0, 14.0]],
    ]
    assert all(m["color"] == "blue" and m["width_m"] == LINE_WIDTH_M for m in lines)


def test_allied_flight_gets_a_boxed_callsign_tag_led_to_its_start() -> None:
    """User, 2026-12-15: "a tag and tag line pointing to the route. Kinda
    like navaids" -- the first build's bare callsign sat on the lines."""
    marks = allied_flight_marks([_flight(True, (0.0, 0.0), (3000.0, 4000.0))], "red")
    route, leader, box, text = marks
    assert route["width_m"] == LINE_WIDTH_M
    assert leader["width_m"] == box["width_m"] == TAG_LINE_WIDTH_M
    assert {leader["color"], box["color"], text["color"]} == {"red"}
    # Leader: from the route's start to the tag, TAG_DISTANCE_M back from
    # the first leg (first leg runs north-east, so the tag lies south-west).
    (sx, sy), (tx, ty) = leader["points"]
    assert (sx, sy) == (0.0, 0.0)
    assert math.isclose(tx, -0.6 * TAG_DISTANCE_M)
    assert math.isclose(ty, -0.8 * TAG_DISTANCE_M)
    # Box: closed, the tag point on its east side (it lies west of the
    # start), and it holds the text anchor.
    corners = box["points"]
    assert corners[0] == corners[-1] and len(corners) == 5
    assert box["fill"] == "backdrop"
    xs = [c[0] for c in corners]
    ys = [c[1] for c in corners]
    assert max(ys) == ty and min(xs) < tx < max(xs)
    assert text["text"] == "Dodge11"
    assert min(ys) < text["at"][1] < max(ys) and text["at"][0] == tx
    # No waypoint labels on an allied flight.
    assert [m["kind"] for m in marks].count("text") == 1


def test_tag_puts_the_aircraft_type_below_the_callsign_inside_the_box() -> None:
    """User, 2026-12-16: "add aircraft type below callsign"."""
    flight = _flight(True, (0.0, 0.0), (3000.0, 4000.0))
    flight["aircraft_type"] = "Ka-50_3"
    _, _, box, top, bottom = allied_flight_marks([flight], "red")
    assert (top["text"], bottom["text"]) == ("Dodge11", "Ka-50_3")
    assert top["at"][0] > bottom["at"][0]  # x is north: callsign above
    assert top["at"][1] == bottom["at"][1]
    xs = [c[0] for c in box["points"]]
    ys = [c[1] for c in box["points"]]
    for text in (top, bottom):
        assert min(xs) < text["at"][0] < max(xs)
        assert min(ys) < text["at"][1] < max(ys)
    # Box is taller than the one-line tag.
    single = allied_flight_marks([_flight(True, (0.0, 0.0), (3000.0, 4000.0))], "red")
    single_xs = [c[0] for c in single[2]["points"]]
    assert max(xs) - min(xs) > max(single_xs) - min(single_xs)


def test_tag_box_extends_east_when_the_tag_lies_east_of_the_start() -> None:
    marks = allied_flight_marks([_flight(True, (0.0, 0.0), (0.0, -5000.0))], "blue")
    _, leader, box, _ = marks
    (_, _), (_, ty) = leader["points"]
    assert ty == TAG_DISTANCE_M
    assert min(c[1] for c in box["points"]) == ty


def test_tag_for_a_route_that_never_leaves_its_start_goes_west() -> None:
    marks = allied_flight_marks([_flight(True, (5.0, 5.0), (5.0, 5.0))], "blue")
    _, leader, _, _ = marks
    assert leader["points"][1] == [5.0, 5.0 - TAG_DISTANCE_M]


def test_allied_flight_without_callsign_is_labelled_by_type_or_not_at_all() -> None:
    by_type = _flight(True, (1.0, 2.0), (3.0, 4.0))
    by_type["callsign"] = None
    by_type["aircraft_type"] = "Mi-8MT"
    unnamed = _flight(True, (1.0, 2.0), (3.0, 4.0))
    unnamed["callsign"] = ""
    marks = allied_flight_marks([by_type, unnamed], "red")
    assert [m["text"] for m in marks if m["kind"] == "text"] == ["Mi-8MT"]
    assert shape_count(marks) == 2


def test_allied_flight_with_one_route_point_is_skipped() -> None:
    assert allied_flight_marks([_flight(True, (1.0, 2.0))], "red") == []


def test_allied_input_that_is_not_a_list_draws_nothing() -> None:
    assert allied_flight_marks(None, "red") == []
    assert allied_ground_marks({"x": 1}, "red") == []


@pytest.mark.parametrize(
    "bad", [float("nan"), float("inf"), float("-inf"), True, None, "1"]
)
def test_allied_flight_with_bad_stored_point_is_refused(bad: object) -> None:
    flight = _flight(True, (1.0, 2.0), (3.0, 4.0))
    flight["waypoints"][1]["x"] = bad  # type: ignore[index]
    with pytest.raises(
        ValueError, match="allied flight Dodge11 has no finite position"
    ):
        allied_flight_marks([flight], "red")


def test_allied_ground_is_one_1km_circle_per_listed_group() -> None:
    marks = allied_ground_marks(
        [
            {"unit_type": "BTR-82A", "relevant": True, "x": 100.0, "y": 200},
            {"unit_type": "T-72B", "relevant": False, "x": 1.0, "y": 2.0},
        ],
        "red",
    )
    assert marks[0] == {
        "kind": "circle",
        "at": [100.0, 200.0],
        "radius_m": ALLIED_GROUND_RADIUS_M,
        "width_m": LINE_WIDTH_M,
        "color": "red",
    }
    _, leader, box, text = marks
    assert text["text"] == "armor"  # old reading: unit_type stands in
    assert {leader["color"], box["color"], text["color"]} == {"red"}
    # Tag goes north-east: leader from the circle's edge, box east of it,
    # 4 km out from the centre.
    (lx0, ly0), (lx1, ly1) = leader["points"]
    assert math.isclose(math.hypot(lx0 - 100.0, ly0 - 200.0), ALLIED_GROUND_RADIUS_M)
    assert math.isclose(math.hypot(lx1 - 100.0, ly1 - 200.0), TAG_DISTANCE_M)
    assert lx1 > 100.0 and ly1 > 200.0
    assert min(c[1] for c in box["points"]) == ly1
    assert len(marks) == 4
    assert ALLIED_GROUND_RADIUS_M == 1000.0


@pytest.mark.parametrize(
    ("types", "label"),
    [
        (["T-72B", "T-72B", "BMP-2", "Infantry AK"], "armor INF"),
        (["Infantry AK", "Infantry AK", "T-72B"], "INF armor"),
        (["ZSU-23-4 Shilka", "Kub 2P25 ln", "T-72B"], "armor AAA SAM"),
        (["T-72B", "ZU-23 Emplacement", "Kub 2P25 ln", "Infantry AK"], "armor AAA SAM"),
        (["KAMAZ Truck", "UAZ-469"], "KAMAZ Truck"),
        (["KAMAZ Truck", "Infantry AK"], "INF"),
        ([], None),
    ],
)
def test_ground_label_is_up_to_three_main_categories(
    types: list[str], label: str | None
) -> None:
    assert ground_label(types) == label


def test_ground_label_uses_stored_unit_types() -> None:
    marks = allied_ground_marks(
        [
            {
                "unit_type": "T-72B",
                "unit_types": ["T-72B", "Infantry AK", "Infantry AK"],
                "relevant": True,
                "x": 1.0,
                "y": 2.0,
            }
        ],
        "blue",
    )
    assert [m["text"] for m in marks if m["kind"] == "text"] == ["INF armor"]


def test_ground_tag_shows_callsign_over_class_when_it_has_one() -> None:
    """User, 2026-12-16: "most don't, mission important ones may have"."""
    marks = allied_ground_marks(
        [
            {
                "unit_type": "T-72B",
                "unit_types": ["T-72B"],
                "callsign": "Axeman",
                "relevant": True,
                "x": 1.0,
                "y": 2.0,
            }
        ],
        "blue",
    )
    texts = [m for m in marks if m["kind"] == "text"]
    assert [t["text"] for t in texts] == ["Axeman", "armor"]
    assert texts[0]["at"][0] > texts[1]["at"][0]


def _ground(
    unit_type: str, north: float, east: float, **extra: object
) -> dict[str, object]:
    return {
        "unit_type": unit_type,
        "unit_types": [unit_type],
        "relevant": True,
        "x": north,
        "y": east,
        **extra,
    }


#: The user's example (2026-12-16), MGRS 37T EJ easting/northing in metres:
#: seven groups beside WP0 drawn as a tangle of circles and tags.
_WP0_GROUPS = [
    ("SA-11 Buk SR 9S18M1", 11034.0, 78795.0),
    ("Tor 9A331", 9756.0, 78906.0),
    ("T-80UD", 10462.0, 76558.0),
    ("SKP-11", 9425.0, 75871.0),
    ("SKP-11", 10220.0, 76150.0),
    ("SKP-11", 10029.0, 75994.0),
    ("SKP-11", 10015.0, 76236.0),
]


def test_close_ground_groups_are_one_circle_covering_all_listing_unique_classes() -> (
    None
):
    """User, 2026-12-16: "just draw one circle that covers all of them"."""
    grounds = [_ground(t, n, e) for t, n, e in _WP0_GROUPS]
    marks = allied_ground_marks(grounds, "blue")
    circles = [m for m in marks if m["kind"] == "circle"]
    assert len(circles) == 1
    (cx, cy), radius = circles[0]["at"], circles[0]["radius_m"]
    for _, n, e in _WP0_GROUPS:
        assert math.hypot(n - cx, e - cy) + ALLIED_GROUND_RADIUS_M <= radius + 1e-6
    texts = [m["text"] for m in marks if m["kind"] == "text"]
    assert texts == ["SA-11 Buk SR 9S18M1", "Tor 9A331", "T-80UD", "SKP-11"]
    # One tag: one leader, one box.
    assert sum(m["kind"] == "polyline" for m in marks) == 2
    assert shape_count(marks) == 1


def test_cluster_tag_lists_unique_callsigns_before_classes() -> None:
    marks = allied_ground_marks(
        [
            _ground("T-72B", 0.0, 0.0, callsign="Axeman"),
            _ground("T-72B", 0.0, 1500.0),
            _ground("Infantry AK", 1500.0, 0.0, callsign="Axeman"),
        ],
        "red",
    )
    assert [m["text"] for m in marks if m["kind"] == "text"] == [
        "Axeman",
        "armor",
        "INF",
    ]


def test_far_ground_groups_stay_separate_circles() -> None:
    marks = allied_ground_marks(
        [
            _ground("T-72B", 0.0, 0.0),
            _ground("T-72B", 0.0, ALLIED_GROUND_MERGE_DISTANCE_M + 1.0),
        ],
        "red",
    )
    circles = [m for m in marks if m["kind"] == "circle"]
    assert [c["radius_m"] for c in circles] == [ALLIED_GROUND_RADIUS_M] * 2


def test_closeness_chains_through_a_middle_group() -> None:
    step = ALLIED_GROUND_MERGE_DISTANCE_M - 1.0
    marks = allied_ground_marks(
        [_ground("T-72B", 0.0, i * step) for i in (0, 2, 1)], "red"
    )
    (circle,) = [m for m in marks if m["kind"] == "circle"]
    assert circle["at"] == [0.0, step]
    assert math.isclose(circle["radius_m"], step + ALLIED_GROUND_RADIUS_M)


def test_label_text_is_clipped_to_forty_characters() -> None:
    flight = _flight(True, (1.0, 2.0), (3.0, 4.0))
    flight["callsign"] = "X" * 60 + "\n"
    (label,) = [m for m in allied_flight_marks([flight], "red") if m["kind"] == "text"]
    assert label["text"] == "X" * 40


def test_allied_ground_with_non_finite_position_is_refused() -> None:
    with pytest.raises(ValueError, match="friendly ground BTR-82A"):
        allied_ground_marks(
            [{"unit_type": "BTR-82A", "relevant": True, "x": float("nan"), "y": 2.0}],
            "red",
        )


# -- draw_route against a fake viewer -------------------------------------


@dataclass
class _FakeViewer:
    url: str = ""
    requests: list[tuple[str, str, object]] = field(default_factory=list)
    marks_status: int = 200
    marks_reply: object = field(default_factory=lambda: {"marks_total": 1})


@pytest.fixture
def fake_viewer() -> Iterator[_FakeViewer]:
    fake = _FakeViewer()

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, status: int, body: object) -> None:
            payload = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def _body(self) -> object:
            length = int(self.headers.get("Content-Length", "0"))
            return json.loads(self.rfile.read(length)) if length else None

        def do_POST(self) -> None:
            body = self._body()
            fake.requests.append(("POST", self.path, body))
            if self.path.endswith("/sheets"):
                self._reply(201, {"sheet_id": "s1", "state": "draft", "fit": {}})
            elif self.path.endswith("/marks"):
                self._reply(fake.marks_status, fake.marks_reply)
            else:
                self._reply(200, {"state": "published"})

        def do_DELETE(self) -> None:
            fake.requests.append(("DELETE", self.path, None))
            self._reply(200, {"deleted": True})

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    fake.url = f"http://127.0.0.1:{server.server_address[1]}/"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield fake
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_draw_route_creates_adds_marks_and_publishes(fake_viewer: _FakeViewer) -> None:
    marks = rows_to_marks([_row(0, 10.0, 20.0), _row(1, 30.0, 40.0)])
    sheet_id = draw_route(fake_viewer.url, "0123456789ab", "Syria", marks)
    assert sheet_id == "s1"
    assert [(m, p) for m, p, _ in fake_viewer.requests] == [
        ("POST", "/api/v1/missions/0123456789ab/sheets"),
        ("POST", "/api/v1/sheets/s1/marks"),
        ("POST", "/api/v1/sheets/s1/publish"),
    ]
    assert fake_viewer.requests[0][2] == {"name": SHEET_NAME, "terrain": "Syria"}
    assert fake_viewer.requests[1][2] == {"marks": marks}


def test_refused_marks_delete_the_draft_and_relay_the_reason(
    fake_viewer: _FakeViewer,
) -> None:
    fake_viewer.marks_status = 422
    fake_viewer.marks_reply = {"error": "invalid_mark", "reason": "off_chart"}
    with pytest.raises(ChartRouteError, match="422 invalid_mark: off_chart"):
        draw_route(fake_viewer.url, "0123456789ab", "Syria", [])
    assert ("DELETE", "/api/v1/sheets/s1", None) in fake_viewer.requests
    assert not any(p.endswith("/publish") for _, p, _ in fake_viewer.requests)


def test_unreachable_viewer_is_a_chart_route_error() -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    with pytest.raises(ChartRouteError, match="failed"):
        draw_route(url, "0123456789ab", "Syria", [], timeout_s=1.0)


def test_publish_sheet_uses_the_given_name(fake_viewer: _FakeViewer) -> None:
    publish_sheet(fake_viewer.url, "0123456789ab", "Syria", "allied ground", [])
    assert fake_viewer.requests[0][2] == {"name": "allied ground", "terrain": "Syria"}


# -- BL-B12 Stage 2: the questions box's "areas" sheet ---------------------


def test_areas_marks_colours_by_side_and_labels_each_entry_once() -> None:
    from service.chart_route_sender import areas_marks

    square = [[0.0, 0.0], [0.0, 100.0], [100.0, 100.0], [100.0, 0.0]]
    picture = {
        "frontlines": [
            {
                "points": [[0.0, 0.0], [10_000.0, 0.0]],
                "friendly_side": "left",
                "text": "f",
            }
        ],
        "areas": [
            {"kind": "enemy", "outline": square, "text": "area(a, b)"},
            {"kind": "enemy", "outline": square, "text": "area(a, b)"},
            {"kind": "friendly", "outline": square, "text": "CU 7"},
            {"kind": "neutral", "outline": square, "text": "CU 8"},
        ],
    }
    marks = areas_marks(picture, "blue")
    lines = [m for m in marks if m["kind"] == "polyline"]
    texts = [(m["text"], m["color"]) for m in marks if m["kind"] == "text"]
    assert lines[0]["color"] == "black"  # the front
    assert [m["color"] for m in lines[1:]] == ["red", "red", "blue", "black"]
    assert all(m["points"][0] == m["points"][-1] for m in lines[1:])  # closed
    assert texts == [
        ("friendly", "blue"),
        ("ENEMY", "red"),
        ("FRIENDLY", "blue"),
        ("NEUTRAL", "black"),
    ]
    # The front runs north; its left (friendly) side is west, z < 0.
    friendly_word = next(m for m in marks if m.get("text") == "friendly")
    assert friendly_word["at"][1] < 0


def test_areas_marks_refuse_a_non_finite_stored_point() -> None:
    import math as _math

    import pytest as _pytest

    from service.chart_route_sender import areas_marks

    with _pytest.raises(ValueError):
        areas_marks(
            {"areas": [{"kind": "enemy", "outline": [[0, 0], [1, _math.nan], [2, 2]]}]},
            "red",
        )
    assert areas_marks(None, "red") == []
