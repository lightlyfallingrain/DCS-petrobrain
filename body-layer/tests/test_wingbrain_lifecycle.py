"""WB-2 wingbrain lifecycle (`plans/wb-2-lifecycle/plan.md`): synthetic
roster and feeds through `WingbrainManager`, plus the client's
`GET /flight_roster/latest` over loopback HTTP."""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from aircraft_client import AircraftLayerClient, AircraftLayerError
from wingbrain.manager import LINK_LOSS_STOP_S, WINGBRAIN_TICK_S, WingbrainManager
from wingbrain.wingbrain import WINGMAN_GONE_AFTER_S


def _roster(sequence: int, *members: tuple[str, str, bool]) -> dict[str, Any]:
    return {
        "sequence": sequence,
        "phase": "roster",
        "received_wall_clock_s": 0.0,
        "player_unit": "Lead",
        "members": [
            {"unit_name": name, "unit_type": unit_type, "human": human, "number": n}
            for n, (name, unit_type, human) in enumerate(members, start=2)
        ],
    }


def _stop(sequence: int) -> dict[str, Any]:
    return {
        "sequence": sequence,
        "phase": "stop",
        "received_wall_clock_s": 0.0,
        "player_unit": None,
        "members": [],
    }


class FakeFeeds:
    """Synthetic aircraft-layer reads. `units` maps unit name to
    `(object_id, life)`; every listed unit appears in both feeds."""

    def __init__(self) -> None:
        self.roster: dict[str, Any] | None = None
        self.units: dict[str, tuple[int, float]] = {}
        self.t_sim = 100.0
        self.down = False
        self.sent: list[dict[str, object]] = []

    def _check(self) -> None:
        if self.down:
            raise AircraftLayerError("down")

    def get_flight_roster_latest(self) -> dict[str, Any] | None:
        self._check()
        return self.roster

    def get_world_objects_latest(self) -> dict[str, Any] | None:
        self._check()
        return {
            "dcs_model_time_s": self.t_sim,
            "received_wall_clock_s": 0.0,
            "objects": [
                {
                    "object_id": object_id,
                    "object_type": "Mi-24P",
                    "coalition": "Enemies",
                    "lat_deg": 42.0,
                    "lon_deg": 41.0,
                    "altitude_m": 300.0,
                    "heading_true_rad": 1.5,
                    "is_ownship": False,
                    "unit_name": name,
                    "category": 1,
                    "subcategory": None,
                }
                for name, (object_id, _life) in self.units.items()
            ],
        }

    def post_wingman_goal(self, message: dict[str, object]) -> None:
        self._check()
        self.sent.append(message)

    def get_unit_velocity_latest(self) -> dict[str, Any] | None:
        self._check()
        return {
            "dcs_model_time_s": self.t_sim,
            "received_wall_clock_s": 0.0,
            "unit_count": len(self.units),
            "bridge_call_ms": 0.1,
            "samples": {
                name: {"vx": 30.0, "vy": 0.0, "vz": 40.0, "life": life, "life0": 50.0}
                for name, (_object_id, life) in self.units.items()
            },
        }


@pytest.fixture
def feeds() -> FakeFeeds:
    return FakeFeeds()


def _names(manager: WingbrainManager) -> list[str]:
    return sorted(brain.unit_name for brain in manager.wingbrains)


def test_flight_of_one_starts_nothing(feeds: FakeFeeds) -> None:
    feeds.roster = _roster(1)
    manager = WingbrainManager(feeds)
    manager.poll(1, 0.0)
    assert manager.wingbrains == ()


@pytest.mark.parametrize("count", [1, 2, 3])
def test_one_wingbrain_per_ai_wingman(feeds: FakeFeeds, count: int) -> None:
    names = [f"Two-{i}" for i in range(count)]
    feeds.roster = _roster(1, *((name, "Mi-24P", False) for name in names))
    manager = WingbrainManager(feeds)
    manager.poll(1, 0.0)
    assert _names(manager) == names


def test_human_member_skipped_other_type_kept(feeds: FakeFeeds) -> None:
    feeds.roster = _roster(1, ("Two", "Mi-8MT", False), ("Three", "Mi-24P", True))
    manager = WingbrainManager(feeds)
    manager.poll(1, 0.0)
    [brain] = manager.wingbrains
    assert (brain.unit_name, brain.unit_type) == ("Two", "Mi-8MT")


def test_roster_of_other_mission_or_none_starts_nothing(feeds: FakeFeeds) -> None:
    feeds.roster = _roster(1, ("Two", "Mi-24P", False))
    manager = WingbrainManager(feeds)
    manager.poll(None, 0.0)
    manager.poll(2, 1.0)
    assert manager.wingbrains == ()


def test_wingman_state_joined_from_feeds(feeds: FakeFeeds) -> None:
    feeds.roster = _roster(1, ("Two", "Mi-24P", False))
    feeds.units = {"Two": (7, 45.0)}
    manager = WingbrainManager(feeds)
    manager.poll(1, 0.0)
    [brain] = manager.wingbrains
    state = brain.state
    assert state is not None
    assert (state.lat_deg, state.lon_deg, state.alt_m, state.heading_true_rad) == (
        42.0,
        41.0,
        300.0,
        1.5,
    )
    assert state.speed_mps == pytest.approx(50.0)
    assert state.life == 45.0
    assert state.dcs_model_time_s == 100.0


def test_killed_wingman_stops_and_stays_stopped(
    feeds: FakeFeeds, caplog: pytest.LogCaptureFixture
) -> None:
    feeds.roster = _roster(1, ("Two", "Mi-24P", False))
    feeds.units = {"Two": (7, 45.0)}
    manager = WingbrainManager(feeds)
    manager.poll(1, 0.0)
    del feeds.units["Two"]
    now = 0.0
    with caplog.at_level(logging.INFO, logger="wingbrain.manager"):
        while manager.wingbrains and now < 3 * WINGMAN_GONE_AFTER_S:
            now += WINGBRAIN_TICK_S
            manager.poll(1, now)
    assert manager.wingbrains == ()
    assert WINGMAN_GONE_AFTER_S <= now <= WINGMAN_GONE_AFTER_S + 2 * WINGBRAIN_TICK_S
    assert "wingbrain stopped: Two (wingman gone)" in caplog.text
    manager.poll(1, now + 1.0)
    assert manager.wingbrains == ()


def test_zero_life_counts_as_gone(feeds: FakeFeeds) -> None:
    feeds.roster = _roster(1, ("Two", "Mi-24P", False))
    feeds.units = {"Two": (7, 0.0)}
    manager = WingbrainManager(feeds)
    now = 0.0
    while manager.wingbrains or now == 0.0:
        manager.poll(1, now)
        now += WINGBRAIN_TICK_S
        assert now < 3 * WINGMAN_GONE_AFTER_S
    assert manager.wingbrains == ()


def test_never_seen_wingman_is_not_gone(feeds: FakeFeeds) -> None:
    feeds.roster = _roster(1, ("Two", "Mi-24P", False))
    manager = WingbrainManager(feeds)
    for step in range(int(3 * WINGMAN_GONE_AFTER_S / WINGBRAIN_TICK_S)):
        manager.poll(1, step * WINGBRAIN_TICK_S)
    assert _names(manager) == ["Two"]


def test_restart_stops_then_new_roster_starts_again(feeds: FakeFeeds) -> None:
    feeds.roster = _roster(1, ("Two", "Mi-24P", False))
    manager = WingbrainManager(feeds)
    manager.poll(1, 0.0)
    first = manager.wingbrains[0]
    manager.poll(2, 1.0)
    assert manager.wingbrains == ()
    feeds.roster = _roster(2, ("Two", "Mi-24P", False))
    manager.poll(2, 2.0)
    [second] = manager.wingbrains
    assert second is not first


def test_wingman_gone_last_mission_starts_in_the_next(feeds: FakeFeeds) -> None:
    feeds.roster = _roster(1, ("Two", "Mi-24P", False))
    feeds.units = {"Two": (7, 0.0)}
    manager = WingbrainManager(feeds)
    now = 0.0
    while now < 3 * WINGMAN_GONE_AFTER_S:
        manager.poll(1, now)
        now += WINGBRAIN_TICK_S
    assert manager.wingbrains == ()
    feeds.roster = _roster(2, ("Two", "Mi-24P", False))
    manager.poll(2, now)
    assert _names(manager) == ["Two"]


def test_stop_event_stops_all(
    feeds: FakeFeeds, caplog: pytest.LogCaptureFixture
) -> None:
    feeds.roster = _roster(1, ("Two", "Mi-24P", False), ("Three", "Mi-24P", False))
    manager = WingbrainManager(feeds)
    manager.poll(1, 0.0)
    feeds.roster = _stop(1)
    with caplog.at_level(logging.INFO, logger="wingbrain.manager"):
        manager.poll(1, 1.0)
    assert manager.wingbrains == ()
    assert caplog.text.count("(mission stopped)") == 2


def test_link_loss_stops_after_bound(feeds: FakeFeeds) -> None:
    feeds.roster = _roster(1, ("Two", "Mi-24P", False))
    manager = WingbrainManager(feeds)
    manager.poll(1, 0.0)
    feeds.down = True
    manager.poll(1, 1.0)
    manager.poll(1, 1.0 + LINK_LOSS_STOP_S / 2)
    assert _names(manager) == ["Two"]
    manager.poll(1, 1.0 + LINK_LOSS_STOP_S)
    assert manager.wingbrains == ()
    feeds.down = False
    manager.poll(1, 2.0 + LINK_LOSS_STOP_S)
    assert _names(manager) == ["Two"]


def test_short_link_drop_keeps_wingbrains(feeds: FakeFeeds) -> None:
    feeds.roster = _roster(1, ("Two", "Mi-24P", False))
    manager = WingbrainManager(feeds)
    manager.poll(1, 0.0)
    first = manager.wingbrains[0]
    feeds.down = True
    manager.poll(1, 1.0)
    feeds.down = False
    manager.poll(1, 2.0)
    assert manager.wingbrains == (first,)


def test_ticks_are_staggered(feeds: FakeFeeds) -> None:
    feeds.roster = _roster(1, ("Two", "Mi-24P", False), ("Three", "Mi-24P", False))
    manager = WingbrainManager(feeds)
    manager.poll(1, 0.0)
    ticks = sorted(brain.next_tick_at for brain in manager.wingbrains)
    assert ticks[1] - ticks[0] == pytest.approx(WINGBRAIN_TICK_S / 2)


def test_stop_all(feeds: FakeFeeds) -> None:
    feeds.roster = _roster(1, ("Two", "Mi-24P", False))
    manager = WingbrainManager(feeds)
    manager.poll(1, 0.0)
    manager.stop_all("body-layer stopping")
    assert manager.wingbrains == ()


@pytest.fixture
def roster_server() -> Iterator[tuple[str, dict[str, Any]]]:
    served: dict[str, Any] = {"body": None}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            payload = json.dumps(served["body"]).encode()
            self.send_response(200 if self.path == "/flight_roster/latest" else 404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *_args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", served
    finally:
        server.shutdown()
        server.server_close()


def test_client_reads_flight_roster(roster_server: tuple[str, dict[str, Any]]) -> None:
    base_url, served = roster_server
    client = AircraftLayerClient(base_url)
    assert client.get_flight_roster_latest() is None
    served["body"] = _roster(3, ("Two", "Mi-24P", False))
    assert client.get_flight_roster_latest() == served["body"]
    served["body"] = [1]
    with pytest.raises(AircraftLayerError):
        client.get_flight_roster_latest()


def test_reused_mission_sequence_drops_old_wingmen_and_queued_orders(
    feeds: FakeFeeds,
) -> None:
    feeds.roster = {
        **_roster(1, ("Two", "Mi-24P", False)),
        "received_wall_clock_s": 1.0,
    }
    manager = WingbrainManager(feeds)
    assert manager.poll(1, 0.0, mission_receipt=1.0)
    old = manager.wingbrains[0]
    assert manager.submit({"kind": "fly", "heading_deg": 90})["ok"]
    assert not manager.poll(1, 1.0, mission_receipt=2.0)
    assert not manager.wingbrains
    assert not manager._commands
    feeds.roster["received_wall_clock_s"] = 2.0
    assert manager.poll(1, 2.0, mission_receipt=2.0)
    assert manager.wingbrains[0] is not old
