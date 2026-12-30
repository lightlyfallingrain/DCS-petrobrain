"""WB-3 wingman flight control in body-layer (`plans/wb-3-flight-control/
plan.md`), DCS World video game add-on: commands through
`WingbrainManager.submit`, fill rules, the goal messages each tick, arrival,
release on shutdown, the `wingman.*` actions, `POST /debug/wingman` and the
client's `POST /command/wingman`."""

from __future__ import annotations

import json
import logging
import math
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from test_wingbrain_lifecycle import FakeFeeds, _roster

from aircraft_client import AircraftLayerClient, AircraftLayerError
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from dcs_coords import dcs_to_wgs84, wgs84_to_dcs
from debug_api import DebugStateServer, SaidLog
from rules.actions import WINGMAN_ACTIONS, ActionContext
from wingbrain.commands import WingmanCommandError
from wingbrain.manager import (
    WINGBRAIN_TICK_S,
    WORLD_SAMPLE_MAX_SKEW_S,
    WingbrainManager,
)
from wingbrain.wingbrain import ARRIVAL_RADIUS_M, BREAK_WAYPOINT_MARGIN_M, REJOIN_SENDS

THEATRE = "Caucasus"
# FakeFeeds puts every unit at 42.0 N 41.0 E, 300 m, true heading 1.5 rad,
# velocity (30, 0, 40) m/s: 180 km/h.
WINGMAN_X, WINGMAN_Z = wgs84_to_dcs(THEATRE, 42.0, 41.0)
_XN, _ZN = wgs84_to_dcs(THEATRE, 42.01, 41.0)
GRID_NORTH_DEG = math.degrees(math.atan2(_ZN - WINGMAN_Z, _XN - WINGMAN_X))


def _manager(
    feeds: FakeFeeds, *names: str, theatre: str | None = THEATRE
) -> WingbrainManager:
    feeds.roster = _roster(1, *((name, "Mi-24P", False) for name in names))
    feeds.units = {name: (index + 10, 1.0) for index, name in enumerate(names)}
    manager = WingbrainManager(feeds, theatre=lambda: theatre)
    manager.poll(1, 0.0)
    feeds.sent.clear()
    return manager


def _tick(manager: WingbrainManager, ticks: int = 1, start: float = 0.0) -> float:
    now = start
    for _ in range(ticks):
        now += WINGBRAIN_TICK_S
        manager.poll(1, now)
    return now


@pytest.fixture
def feeds() -> FakeFeeds:
    return FakeFeeds()


class TestSubmit:
    def test_no_wingman(self, feeds: FakeFeeds) -> None:
        manager = WingbrainManager(feeds)
        assert manager.submit({"kind": "rejoin"}) == {
            "ok": False,
            "reason": "NO_WINGMAN",
        }

    def test_no_such_wingman(self, feeds: FakeFeeds) -> None:
        manager = _manager(feeds, "Two")
        assert manager.submit({"kind": "rejoin", "number": 3}) == {
            "ok": False,
            "reason": "NO_SUCH_WINGMAN",
        }

    @pytest.mark.parametrize(
        "data",
        [
            {"kind": "fly", "altitude_m": 100},
            {"kind": "fly", "ref": "agl"},
            {"kind": "fly", "x": 1},
            {"kind": "fly_to", "x": 1},
            {"kind": "fly_to", "x": 1, "z": 1, "then": "loiter"},
            {"kind": "hold", "z": 1},
            {"kind": "hold_position", "x": 1},
            {"kind": "fly", "heading_deg": 360},
            {"kind": "fly", "speed_kmh": "fast"},
            {"kind": "climb"},
            {"kind": "break_turn"},
            {"kind": "break_turn", "direction": "up"},
            {"kind": "break_turn", "direction": "left", "speed_kmh": 300},
        ],
    )
    def test_malformed_raises(self, feeds: FakeFeeds, data: dict[str, Any]) -> None:
        manager = _manager(feeds, "Two")
        with pytest.raises(WingmanCommandError):
            manager.submit(data)


class TestGoals:
    def test_fly_sends_grid_heading(self, feeds: FakeFeeds) -> None:
        manager = _manager(feeds, "Two")
        manager.submit(
            {
                "kind": "fly",
                "heading_deg": 90,
                "speed_kmh": 200,
                "altitude_m": 150,
                "ref": "agl",
                "number": 2,
            }
        )
        _tick(manager)
        message = feeds.sent[0]
        assert message["kind"] == "fly"
        assert (message["sequence"], message["number"]) == (1, 2)
        assert message["heading_deg"] == round(90 + GRID_NORTH_DEG) % 360
        assert (message["speed_kmh"], message["altitude_m"], message["ref"]) == (
            200,
            150,
            "agl",
        )

    def test_left_out_values_come_from_state(self, feeds: FakeFeeds) -> None:
        manager = _manager(feeds, "Two")
        _tick(manager)  # first state
        manager.submit({"kind": "fly", "heading_deg": 0})
        _tick(manager, start=1.0)
        message = feeds.sent[-1]
        assert (message["speed_kmh"], message["altitude_m"], message["ref"]) == (
            180,
            300,
            "msl",
        )

    def test_left_out_values_come_from_current_goal(self, feeds: FakeFeeds) -> None:
        manager = _manager(feeds, "Two")
        manager.submit(
            {
                "kind": "fly",
                "heading_deg": 90,
                "speed_kmh": 200,
                "altitude_m": 150,
                "ref": "agl",
            }
        )
        manager.submit({"kind": "fly", "heading_deg": 180})
        _tick(manager)
        message = feeds.sent[-1]
        assert message["heading_deg"] == round(180 + GRID_NORTH_DEG) % 360
        assert (message["speed_kmh"], message["altitude_m"], message["ref"]) == (
            200,
            150,
            "agl",
        )

    def test_heading_comes_from_state(self, feeds: FakeFeeds) -> None:
        manager = _manager(feeds, "Two")
        _tick(manager)
        manager.submit({"kind": "fly", "speed_kmh": 150})
        _tick(manager, start=1.0)
        expected = round(math.degrees(1.5) + GRID_NORTH_DEG) % 360
        assert feeds.sent[-1]["heading_deg"] == expected

    def test_nothing_to_fill_from_drops_the_command(
        self, feeds: FakeFeeds, caplog: pytest.LogCaptureFixture
    ) -> None:
        feeds.roster = _roster(1, ("Two", "Mi-24P", False))
        manager = WingbrainManager(feeds, theatre=lambda: THEATRE)
        manager.poll(1, 0.0)  # wingman not in the feeds: no state yet
        with caplog.at_level(logging.WARNING, logger="wingbrain.wingbrain"):
            manager.submit({"kind": "fly", "heading_deg": 10})
            _tick(manager)
        assert feeds.sent == []
        assert "fly dropped" in caplog.text

    def test_goal_resent_each_tick_rejoin_three_times(self, feeds: FakeFeeds) -> None:
        manager = _manager(feeds, "Two")
        manager.submit({"kind": "hold"})
        _tick(manager, ticks=3)
        assert [m["kind"] for m in feeds.sent] == ["hold"] * 4
        assert len({m["goal_id"] for m in feeds.sent}) == 1
        feeds.sent.clear()
        manager.submit({"kind": "rejoin"})
        _tick(manager, ticks=5, start=3.0)
        assert [m["kind"] for m in feeds.sent] == ["rejoin"] * REJOIN_SENDS

    def test_no_number_commands_every_wingman(self, feeds: FakeFeeds) -> None:
        manager = _manager(feeds, "Two", "Three")
        manager.submit({"kind": "hold", "x": 5, "z": 6})
        assert sorted(m["number"] for m in feeds.sent) == []
        manager.poll(1, 0.1)
        assert sorted(m["number"] for m in feeds.sent) == [2, 3]
        assert all((m["x"], m["z"]) == (5, 6) for m in feeds.sent)

    def test_send_failure_warns_once_and_retries(
        self, feeds: FakeFeeds, caplog: pytest.LogCaptureFixture
    ) -> None:
        manager = _manager(feeds, "Two")
        manager.submit({"kind": "hold"})

        def fail(message: dict[str, object]) -> None:
            raise AircraftLayerError("404")

        feeds.post_wingman_goal = fail  # type: ignore[method-assign]
        with caplog.at_level(logging.WARNING, logger="wingbrain.manager"):
            manager.poll(1, 0.1)
            manager.poll(1, 1.1)
        assert caplog.text.count("not sent") == 1


class TestBreakTurn:
    @pytest.mark.parametrize(
        ("direction", "offset_deg", "speed_mps", "expected_speed"),
        [("left", -90.0, 50.0, 200), ("right", 90.0, 70.0, 252)],
    )
    def test_break_uses_current_flight_state(
        self,
        feeds: FakeFeeds,
        direction: str,
        offset_deg: float,
        speed_mps: float,
        expected_speed: int,
    ) -> None:
        manager = _manager(feeds, "Two")
        manager.submit(
            {
                "kind": "fly",
                "heading_deg": 210,
                "speed_kmh": 300,
                "altitude_m": 800,
                "ref": "agl",
            }
        )
        now = _tick(manager)
        brain = manager.wingbrains[0]
        assert brain.state is not None
        brain.state = replace(brain.state, speed_mps=speed_mps)

        manager.submit({"kind": "break_turn", "direction": direction})
        manager.poll(1, now + 0.1)

        goal = feeds.sent[-1]
        heading = 1.5 + math.radians(GRID_NORTH_DEG + offset_deg)
        distance = ARRIVAL_RADIUS_M + BREAK_WAYPOINT_MARGIN_M
        assert goal["kind"] == "fly_to"
        assert goal["x"] == round(WINGMAN_X + distance * math.cos(heading))
        assert goal["z"] == round(WINGMAN_Z + distance * math.sin(heading))
        assert (goal["speed_kmh"], goal["altitude_m"], goal["ref"]) == (
            expected_speed,
            300,
            "msl",
        )

    @pytest.mark.parametrize("speed_mps", [None, math.nan])
    def test_break_with_unusable_speed_preserves_existing_goal(
        self, feeds: FakeFeeds, speed_mps: float | None
    ) -> None:
        manager = _manager(feeds, "Two")
        manager.submit({"kind": "hold"})
        now = _tick(manager)
        brain = manager.wingbrains[0]
        assert brain.state is not None
        brain.state = replace(brain.state, speed_mps=speed_mps)
        prior_goal = brain.goal

        manager.submit({"kind": "break_turn", "direction": "left"})
        manager.poll(1, now + 0.1)

        assert brain.goal is prior_goal
        assert all(message["kind"] == "hold" for message in feeds.sent)

    @pytest.mark.parametrize(
        ("clock_offset_s", "expected_kind"),
        [
            (WORLD_SAMPLE_MAX_SKEW_S, "fly_to"),
            (-WORLD_SAMPLE_MAX_SKEW_S, "fly_to"),
            (30.0, "hold"),
            (-30.0, "hold"),
        ],
    )
    def test_break_rejects_out_of_sync_state(
        self,
        feeds: FakeFeeds,
        monkeypatch: pytest.MonkeyPatch,
        clock_offset_s: float,
        expected_kind: str,
    ) -> None:
        manager = _manager(feeds, "Two")
        manager.submit({"kind": "hold"})
        now = _tick(manager)
        brain = manager.wingbrains[0]
        prior_goal = brain.goal
        feeds.sent.clear()
        monkeypatch.setattr(feeds, "get_world_objects_latest", lambda: None)

        manager.submit({"kind": "break_turn", "direction": "left"})
        manager.poll(1, now + WINGBRAIN_TICK_S, now_sim=feeds.t_sim + clock_offset_s)

        assert feeds.sent
        assert {message["kind"] for message in feeds.sent} == {expected_kind}
        if expected_kind == "hold":
            assert brain.goal is prior_goal

    def test_break_rejoins_at_waypoint(
        self, feeds: FakeFeeds, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        manager = _manager(feeds, "Two")
        manager.submit({"kind": "break_turn", "direction": "right"})
        now = _tick(manager)
        goal = feeds.sent[-1]
        assert goal["kind"] == "fly_to"
        x, z = goal["x"], goal["z"]
        assert isinstance(x, int) and isinstance(z, int)
        latitude, longitude = dcs_to_wgs84(THEATRE, x, z)
        snapshot = feeds.get_world_objects_latest()
        assert snapshot is not None
        snapshot["objects"][0].update(lat_deg=latitude, lon_deg=longitude)
        monkeypatch.setattr(feeds, "get_world_objects_latest", lambda: snapshot)

        _tick(manager, start=now)

        assert feeds.sent[-1]["kind"] == "rejoin"

    def test_later_command_supersedes_break(self, feeds: FakeFeeds) -> None:
        manager = _manager(feeds, "Two")
        manager.submit({"kind": "break_turn", "direction": "right"})
        now = _tick(manager)
        assert feeds.sent[-1]["kind"] == "fly_to"

        manager.submit({"kind": "hold"})
        _tick(manager, start=now)

        assert feeds.sent[-1]["kind"] == "hold"


class TestArrival:
    def _fly_to(self, feeds: FakeFeeds, offset_m: float, then: str) -> FakeFeeds:
        manager = _manager(feeds, "Two")
        manager.submit(
            {
                "kind": "fly_to",
                "x": round(WINGMAN_X + offset_m),
                "z": round(WINGMAN_Z),
                "then": then,
            }
        )
        manager.poll(1, 0.1)
        _tick(manager)
        return feeds

    def test_arrival_then_hold_holds_at_the_point(self, feeds: FakeFeeds) -> None:
        sent = self._fly_to(feeds, ARRIVAL_RADIUS_M / 2, "hold").sent
        assert [m["kind"] for m in sent] == ["fly_to", "hold"]
        assert (sent[1]["x"], sent[1]["z"]) == (sent[0]["x"], sent[0]["z"])
        assert sent[1]["goal_id"] != sent[0]["goal_id"]

    def test_arrival_otherwise_rejoins(self, feeds: FakeFeeds) -> None:
        sent = self._fly_to(feeds, ARRIVAL_RADIUS_M / 2, "rejoin").sent
        assert [m["kind"] for m in sent] == ["fly_to", "rejoin"]

    def test_short_of_the_point_keeps_flying(self, feeds: FakeFeeds) -> None:
        sent = self._fly_to(feeds, ARRIVAL_RADIUS_M * 3, "hold").sent
        assert [m["kind"] for m in sent] == ["fly_to", "fly_to"]

    def test_without_theatre_heading_unconverted_and_no_arrival(
        self, feeds: FakeFeeds
    ) -> None:
        manager = _manager(feeds, "Two", theatre=None)
        manager.submit({"kind": "fly", "heading_deg": 90})
        manager.submit({"kind": "fly_to", "x": 0, "z": 0, "then": "hold"})
        _tick(manager, ticks=2)
        assert feeds.sent[0]["heading_deg"] == 90
        assert {m["kind"] for m in feeds.sent[1:]} == {"fly_to"}


class TestShutdownAndView:
    def test_shutdown_sends_commanded_wingmen_back(self, feeds: FakeFeeds) -> None:
        manager = _manager(feeds, "Two", "Three")
        manager.submit({"kind": "hold", "number": 2})
        manager.poll(1, 0.1)
        feeds.sent.clear()
        manager.shutdown()
        assert [(m["number"], m["kind"]) for m in feeds.sent] == [(2, "rejoin")]
        assert manager.wingbrains == ()

    def test_view_lists_number_unit_and_goal(self, feeds: FakeFeeds) -> None:
        manager = _manager(feeds, "Two")
        assert manager.view == (
            {
                "number": 2,
                "unit_name": "Two",
                "unit_type": "Mi-24P",
                "goal": None,
                "target": None,
                "belief_contacts": 0,
            },
        )
        manager.submit({"kind": "hold", "x": 1, "z": 2})
        manager.poll(1, 0.1)
        assert manager.view[0]["goal"] == {"kind": "hold", "x": 1, "z": 2}


def _action(name: str) -> Any:
    return next(action for action in WINGMAN_ACTIONS if action.name == name)


class TestRuleActions:
    def test_fly_action_queues_with_number(self) -> None:
        received: list[dict[str, object]] = []

        def submit(data: dict[str, object]) -> dict[str, object]:
            received.append(data)
            return {"ok": True}

        ctx = ActionContext(
            console=CrewConsole(store=ContactStore()), wingman_command=submit
        )
        result = _action("fly").invoke(
            ctx,
            {
                "heading_deg": 90,
                "speed_kmh": None,
                "altitude_m": 100,
                "ref": "agl",
                "wingman": 2,
            },
        )
        assert result == {"ok": True, "barometric": False}
        assert received == [
            {
                "kind": "fly",
                "heading_deg": 90,
                "altitude_m": 100,
                "ref": "agl",
                "number": 2,
            }
        ]

    def test_without_manager_not_ready(self) -> None:
        ctx = ActionContext(console=CrewConsole(store=ContactStore()))
        assert _action("rejoin").invoke(ctx, {"wingman": None}) == {
            "ok": False,
            "reason": "NOT_READY",
        }

    def test_bad_combination_is_a_rule_error(self, feeds: FakeFeeds) -> None:
        """A reference without an altitude. (An altitude without a reference
        takes Petrovich's default, WB-4.)"""
        manager = _manager(feeds, "Two")
        ctx = ActionContext(
            console=CrewConsole(store=ContactStore()), wingman_command=manager.submit
        )
        with pytest.raises(ValueError):
            _action("fly").invoke(
                ctx,
                {
                    "heading_deg": None,
                    "speed_kmh": None,
                    "altitude_m": None,
                    "ref": "agl",
                    "wingman": None,
                },
            )


def _post(url: str, body: object) -> tuple[int, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


class TestDebugApi:
    def _server(self, wingman: Any) -> DebugStateServer:
        import io

        server = DebugStateServer(
            dict, SaidLog(io.StringIO(), lambda: None), port=0, wingman=wingman
        )
        server.open()
        return server

    def test_post_queues_and_answers(self, feeds: FakeFeeds) -> None:
        manager = _manager(feeds, "Two")
        server = self._server(manager.submit)
        base = f"http://127.0.0.1:{server.port}/debug/wingman"
        try:
            ok = _post(base, {"kind": "hold", "number": 2})
            bad = _post(base, {"kind": "fly", "ref": "agl"})
            missing = _post(base, {"kind": "rejoin", "number": 4})
        finally:
            server.close()
        assert ok == (200, {"ok": True, "numbers": [2]})
        assert bad[0] == 400 and "altitude_m" in bad[1]["error"]
        assert missing == (200, {"ok": False, "reason": "NO_SUCH_WINGMAN"})

    def test_no_wingman_route_without_manager(self) -> None:
        server = self._server(None)
        try:
            status, _ = _post(
                f"http://127.0.0.1:{server.port}/debug/wingman", {"kind": "rejoin"}
            )
        finally:
            server.close()
        assert status == 404


@pytest.fixture
def goal_server() -> Iterator[tuple[str, list[Any]]]:
    received: list[Any] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            received.append((self.path, json.loads(self.rfile.read(length))))
            body = b'{"ok": true}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}", received
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_client_posts_wingman_goal(goal_server: tuple[str, list[Any]]) -> None:
    url, received = goal_server
    message = {"sequence": 1, "number": 2, "goal_id": 7, "kind": "rejoin"}
    AircraftLayerClient(base_url=url).post_wingman_goal(message)
    assert received == [("/command/wingman", message)]


def test_client_posts_cover_me_without_a_target(
    goal_server: tuple[str, list[Any]],
) -> None:
    url, received = goal_server
    AircraftLayerClient(base_url=url).post_cover_me()
    assert received == [("/command/cover_me", {})]
