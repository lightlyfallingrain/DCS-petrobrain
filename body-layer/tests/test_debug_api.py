"""`debug_api` (body-layer half of the debug API, testing aid, 2026-12-04;
DCS World video game add-on): the said-lines ring and the loopback state
server."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from debug_api import DebugStateServer, SaidLog


@dataclass(frozen=True)
class _Authority:
    fd_mode: str = "m1"
    heading_deg: float | None = 270.0
    alt_m: float = float("nan")


def _get(port: int, path: str) -> tuple[int, object]:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}") as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_said_log_passes_through_and_numbers_lines() -> None:
    inner = io.StringIO()
    t = [10.0]
    said = SaidLog(inner, lambda: t[0], max_lines=3)
    said.write("Copy, heading 270.\nHalf a")
    t[0] = 11.0
    said.write(" line\n\n")
    said.write("a\nb\n")
    assert inner.getvalue() == "Copy, heading 270.\nHalf a line\n\na\nb\n"
    entries = said.since(0)
    assert [e["n"] for e in entries] == [2, 3, 4]  # ring of 3 kept the newest
    assert entries[0] == {"n": 2, "t_sim": 11.0, "text": "Half a line"}
    assert [e["text"] for e in said.since(3)] == ["b"]


def test_state_server_serves_state_and_said() -> None:
    said = SaidLog(io.StringIO(), lambda: 5.0)
    said.write("You have controls!\n")
    server = DebugStateServer(
        lambda: {"has_controls": True, "flight_authority": _Authority()}, said, port=0
    )
    server.open()
    try:
        status, body = _get(server.port, "/debug/state")
        assert status == 200
        assert body == {
            "has_controls": True,
            "flight_authority": {"fd_mode": "m1", "heading_deg": 270.0, "alt_m": None},
        }
        status, body = _get(server.port, "/debug/said?since=0")
        assert status == 200
        assert body == {"said": [{"n": 1, "t_sim": 5.0, "text": "You have controls!"}]}
        assert _get(server.port, "/debug/said?since=x")[0] == 400
        assert _get(server.port, "/debug/other")[0] == 404
    finally:
        server.close()


def test_state_error_is_a_500_not_a_crash() -> None:
    def broken() -> dict[str, object]:
        raise RuntimeError("boom")

    server = DebugStateServer(broken, SaidLog(io.StringIO(), lambda: None), port=0)
    server.open()
    try:
        assert _get(server.port, "/debug/state")[0] == 500
    finally:
        server.close()
