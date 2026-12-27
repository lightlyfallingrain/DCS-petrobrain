"""BL-B182 `POST /command/message` (`plans/briefing-url-text/plan.md`), DCS
World video game add-on: the wire check in `schema.screen_message` and the
route forwarding checked text to the mission-start Hook's listener over a
real loopback socket."""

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
from schema.screen_message import (
    MAX_TEXT_BYTES,
    ScreenMessageError,
    parse_screen_message,
)


class TestParse:
    @pytest.mark.parametrize(
        "text", ["Open briefing at http://host:7802/", "Брифинг", "a" * MAX_TEXT_BYTES]
    )
    def test_valid_text_passes_unchanged(self, text: str) -> None:
        assert parse_screen_message({"text": text}) == text

    @pytest.mark.parametrize(
        "data",
        [
            None,
            [],
            {},
            {"text": ""},
            {"text": None},
            {"text": 42},
            {"text": "a\nb"},
            {"text": "a\x7fb"},
            {"text": "a" * (MAX_TEXT_BYTES + 1)},
            {"text": "Б" * (MAX_TEXT_BYTES // 2 + 1)},
            {"text": "ok", "seconds": 5},
        ],
    )
    def test_malformed_message_is_rejected(self, data: Any) -> None:
        with pytest.raises(ScreenMessageError):
            parse_screen_message(data)


def _post(port: int, body: object) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/command/message",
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
    def test_checked_text_reaches_the_hook_listener(self) -> None:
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
            status, body = _post(server.port, {"text": "Open briefing at http://h/"})
            datagram = json.loads(hook.recv(4096))
            bad_status, bad_body = _post(server.port, {"text": "a\nb"})
        finally:
            server.close()
            sender.close()
            hook.close()
        assert (status, body) == (200, {"ok": True})
        assert datagram == {"op": "message", "text": "Open briefing at http://h/"}
        assert bad_status == 400 and "'text'" in bad_body["error"]

    def test_unconfigured_channel_answers_503(self) -> None:
        server = TelemetryAPIServer(TelemetryCache(), host="127.0.0.1", port=0)
        server.open()
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            status, _ = _post(server.port, {"text": "x"})
        finally:
            server.close()
        assert status == 503
