"""WB-3 `POST /command/wingman` (`plans/wb-3-flight-control/plan.md`), DCS
World video game add-on: the wire check in `schema.wingman_command` and the
route forwarding a checked command to the mission-start Hook's listener
over a real loopback socket."""

from __future__ import annotations

import json
import socket
import threading
import urllib.error
import urllib.request
from typing import Any

import pytest

from api.server import TelemetryAPIServer
from collector.cache import TelemetryCache
from collector.command_sender import WingmanSender
from schema.wingman_command import WingmanCommandError, parse_wingman_command

_BASE = {"sequence": 3, "number": 2, "goal_id": 41}
_FLY = {
    **_BASE,
    "kind": "fly",
    "heading_deg": 270,
    "speed_kmh": 220,
    "altitude_m": 150,
    "ref": "agl",
}

_ATTACK = {**_BASE, "kind": "attack", "target": "Tank", "weapons": ["atgm"]}


_FORMATION = {"sequence": 3, "kind": "formation", "formation": "echelon left"}


_FOLLOW = {
    **_BASE,
    "number": 4,
    "kind": "follow",
    "leader": 3,
    "formation": "wedge",
    "forward_m": -300,
    "right_m": 300,
}


_CUSTOM_FOLLOW = {
    **_BASE,
    "kind": "follow",
    "lead_unit_id": 9007199254740991,
    "forward_m": -120,
    "right_m": 45,
    "up_m": 80,
}

_RECOVER_TO = {
    **_BASE,
    "kind": "recover_to",
    "x": -1000,
    "z": 2000,
    "speed_kmh": 220,
    "altitude_m": 150,
    "ref": "agl",
}

_SIGNAL_FLARE = {**_BASE, "number": 1, "kind": "signal_flare", "color": "white"}


class TestParse:
    @pytest.mark.parametrize(
        "command",
        [
            _FLY,
            _FORMATION,
            _FOLLOW,
            _CUSTOM_FOLLOW,
            {**_CUSTOM_FOLLOW, "visual_required": True},
            {**_FOLLOW, "visual_required": False},
            _RECOVER_TO,
            {**_RECOVER_TO, "kind": "rendezvous"},
            _SIGNAL_FLARE,
            {
                key: value
                for key, value in {**_CUSTOM_FOLLOW, "lead_slot": 4}.items()
                if key != "lead_unit_id"
            },
            {
                **_BASE,
                "kind": "fly_to",
                "x": -1000,
                "z": 2000,
                "speed_kmh": 0,
                "altitude_m": 20000,
                "ref": "msl",
            },
            {**_BASE, "kind": "hold", "x": 1, "z": -1},
            {**_BASE, "kind": "hold_position"},
            {**_BASE, "kind": "rejoin"},
            {**_BASE, "kind": "attack", "target": "Tank", "weapons": ["atgm"]},
            {
                **_BASE,
                "kind": "attack",
                "target": "БТР-70 #1",
                "weapons": ["rockets", "cannon", "atgm"],
            },
        ],
    )
    def test_valid_command_passes_unchanged(self, command: dict[str, Any]) -> None:
        assert parse_wingman_command(command) == command

    def test_hold_where_it_is_drops_null_point(self) -> None:
        parsed = parse_wingman_command({**_BASE, "kind": "hold", "x": None, "z": None})
        assert parsed == {**_BASE, "kind": "hold"}

    @pytest.mark.parametrize(
        "command",
        [
            [],
            {**_BASE, "kind": "loop"},
            {**_BASE, "kind": "hold_position", "x": 1},
            {**_FORMATION, "number": 2},
            {**_FORMATION, "goal_id": 41},
            {**_FORMATION, "formation": "left"},
            {**_FORMATION, "formation": None},
            {**_FOLLOW, "leader": 1},
            {**_FOLLOW, "forward_m": -3001},
            {**_FOLLOW, "right_m": True},
            {**_CUSTOM_FOLLOW, "lead_unit_id": 9007199254740992},
            {**_CUSTOM_FOLLOW, "lead_unit_id": True},
            {**_CUSTOM_FOLLOW, "lead_slot": 3},
            {**_CUSTOM_FOLLOW, "leader": 1},
            {**_CUSTOM_FOLLOW, "up_m": -3001},
            {**_CUSTOM_FOLLOW, "lead_unit_id": None, "lead_slot": 2},
            {**_CUSTOM_FOLLOW, "visual_required": "true"},
            {**_RECOVER_TO, "x": None},
            {**_RECOVER_TO, "kind": "rendezvous", "ref": None},
            {**_SIGNAL_FLARE, "color": "blue"},
            {**_SIGNAL_FLARE, "x": 1},
            {**_BASE, "kind": "rejoin", "x": 1},
            {**_FLY, "heading_deg": 360},
            {**_FLY, "heading_deg": 90.5},
            {**_FLY, "speed_kmh": True},
            {**_FLY, "altitude_m": -1},
            {**_FLY, "ref": "qfe"},
            {**_FLY, "ref": None},
            {**_FLY, "number": 0},
            {**_FLY, "number": 17},
            {**_FLY, "goal_id": -1},
            {"number": 2, "goal_id": 1, "kind": "rejoin"},
            {**_BASE, "kind": "hold", "x": 5},
            {
                **_BASE,
                "kind": "fly_to",
                "x": 3_000_000,
                "z": 0,
                "speed_kmh": 1,
                "altitude_m": 1,
                "ref": "msl",
            },
            {**_ATTACK, "weapons": None},
            {**_ATTACK, "weapons": []},
            {**_ATTACK, "weapons": "atgm"},
            {**_ATTACK, "weapons": ["bombs"]},
            {**_ATTACK, "weapons": ["atgm", "atgm"]},
            {**_ATTACK, "weapons": ["atgm", "cannon", "rockets", "atgm"]},
            {**_ATTACK, "target": None},
            {**_ATTACK, "target": 105},
            {**_ATTACK, "target": ""},
            {**_ATTACK, "target": "Ta\nnk"},
            {**_ATTACK, "target": "Tank\x7f"},
            {**_ATTACK, "target": "a" * 129},
            {**_ATTACK, "target": "Ж" * 65},
            {**_ATTACK, "x": 1},
        ],
    )
    def test_malformed_command_is_rejected(self, command: Any) -> None:
        with pytest.raises(WingmanCommandError):
            parse_wingman_command(command)


def _post(port: int, body: object) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/command/wingman",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


class TestRoute:
    def test_checked_command_reaches_the_hook_listener(self) -> None:
        hook = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        hook.bind(("127.0.0.1", 0))
        hook.settimeout(5)
        sender = WingmanSender(port=hook.getsockname()[1])
        server = TelemetryAPIServer(
            TelemetryCache(), host="127.0.0.1", port=0, wingman_sender=sender
        )
        server.open()
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            status, body = _post(server.port, _FLY)
            datagram = json.loads(hook.recv(4096))
            attack_status, _ = _post(server.port, _ATTACK)
            attack = json.loads(hook.recv(4096))
            formation_status, _ = _post(server.port, _FORMATION)
            formation = json.loads(hook.recv(4096))
            follow_status, _ = _post(server.port, _FOLLOW)
            follow = json.loads(hook.recv(4096))
            custom_follow_status, _ = _post(server.port, _CUSTOM_FOLLOW)
            custom_follow = json.loads(hook.recv(4096))
            flare_status, _ = _post(server.port, _SIGNAL_FLARE)
            flare = json.loads(hook.recv(4096))
            bad_status, bad_body = _post(server.port, {**_FLY, "ref": "qfe"})
        finally:
            server.close()
            sender.close()
            hook.close()
        assert (status, body) == (200, {"ok": True})
        assert datagram == {"op": "wingman", **_FLY}
        assert attack_status == 200 and attack == {"op": "wingman", **_ATTACK}
        assert formation_status == 200 and formation == {"op": "wingman", **_FORMATION}
        assert follow_status == 200 and follow == {"op": "wingman", **_FOLLOW}
        assert custom_follow_status == 200
        assert custom_follow == {"op": "wingman", **_CUSTOM_FOLLOW}
        assert flare_status == 200 and flare == {"op": "wingman", **_SIGNAL_FLARE}
        assert bad_status == 400 and "'ref'" in bad_body["error"]

    def test_unconfigured_channel_answers_503(self) -> None:
        server = TelemetryAPIServer(TelemetryCache(), host="127.0.0.1", port=0)
        server.open()
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            status, _ = _post(server.port, _FLY)
        finally:
            server.close()
        assert status == 503
