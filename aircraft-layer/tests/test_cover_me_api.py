"""Exercise the fixed Cover Me request over HTTP and the loopback UDP wire."""

from __future__ import annotations

import json
import socket
import threading

import pytest
from test_petrovich_search_api import _post

from api.server import TelemetryAPIServer
from collector.cache import TelemetryCache
from collector.command_sender import CommandSender


def test_cover_me_forwards_only_an_empty_request() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
        receiver.bind(("127.0.0.1", 0))
        receiver.settimeout(2.0)
        with CommandSender(port=receiver.getsockname()[1]) as sender:
            server = TelemetryAPIServer(
                TelemetryCache(), host="127.0.0.1", port=0, command_sender=sender
            )
            server.open()
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for body in (
                    {"number": 2},
                    {"cmd": 119},
                    [],
                    b"bad",
                    b" " * 64 + b"{}",
                ):
                    assert _post(server, "/command/cover_me", body)[0] == 400
                assert _post(server, "/command/cover_me", {}) == (200, {"ok": True})
                datagram, _ = receiver.recvfrom(1024)
                assert json.loads(datagram) == {"op": "cover_me"}
                receiver.setblocking(False)
                with pytest.raises(BlockingIOError):
                    receiver.recvfrom(1024)

                assert sender._socket is not None
                sender._socket.close()
                assert _post(server, "/command/cover_me", {})[0] == 500
            finally:
                server.close()
                thread.join(timeout=5)
