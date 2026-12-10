"""Shared test constants and fixtures.

`REAL_SAMPLE_MIZ_PATH` points at the real, gitignored sample mission
(`mission-interpreter/research/samples/Mission 02-Bagram.miz` -- see the
repo root `.gitignore`, third-party campaign content not licensed for
redistribution). Tests that depend on it must guard with
`@pytest.mark.skipif(not REAL_SAMPLE_MIZ_PATH.exists(), reason=...)` so the
suite still passes in a checkout that doesn't have this file locally.

`fake_ollama_server`/`fake_world_model_server` (BL-15 Stage 2,
`plans/bl15-mission-start/plan-stage2.md`) are the MI service's own
loopback `http.server` doubles -- the same "real server, not a mocked
`urllib`" convention `test_world_model_client.py`/
`test_synth_ollama_client.py` already use, factored here so
`test_service_server.py`/`test_service_runs.py` share one pair rather
than each hand-rolling its own (module independence is about not
importing world-model's/Ollama's own server code, not about duplicating
test doubles across this subproject's own test files)."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

REAL_SAMPLE_MIZ_PATH = (
    Path(__file__).resolve().parents[1]
    / "research"
    / "samples"
    / "Mission 02-Bagram.miz"
)

#: The two example missions `plans/mi-briefing-reading/plan.md` was
#: written against -- third-party content under `win-mac-sync/`, never
#: copied into this repo (root `CLAUDE.md`'s `world-model/data/`
#: posture extends to any third-party mission file). Not present in
#: every checkout; guard with `@pytest.mark.skipif(not <path>.exists(),
#: ...)`, same convention as `REAL_SAMPLE_MIZ_PATH`.
REAL_FLAMING_ALEPPO_MIZ_PATH = (
    Path(__file__).resolve().parents[2]
    / "win-mac-sync"
    / "from-windows"
    / "t"
    / "mi-24-syria-flaming-aleppo"
    / "M04.miz"
)
REAL_RESCUE_ANGELS_MIZ_PATH = (
    Path(__file__).resolve().parents[2]
    / "win-mac-sync"
    / "from-windows"
    / "t"
    / "Mi-8-syria-resque-angels"
    / "Mi-8MTV2 - Syria - Rescue Angels.miz"
)

#: `plans/mi-brief-prose/plan.md` (MI-8) -- the CSAR mission this plan
#: was written against, shipped by DCS **unpacked** (a directory, not a
#: `.miz` zip -- `mission-interpreter/research/
#: 2026-12-08-pilot-brief-real-bytes.md`). Not present in every checkout;
#: guard with `@pytest.mark.skipif(not REAL_CSAR_MISSION_DIR.exists(),
#: ...)`, same convention as `REAL_SAMPLE_MIZ_PATH`. Use
#: `zip_real_csar_mission` to get a real `.miz` file `miz.reader.read_miz`
#: can open.
REAL_CSAR_MISSION_DIR = (
    Path(__file__).resolve().parents[2]
    / "win-mac-sync"
    / "from-windows"
    / "mission-files"
    / "mi-24-syria-csar"
)


def zip_real_csar_mission(tmp_path: Path) -> Path:
    """Zips `REAL_CSAR_MISSION_DIR`'s unpacked members into a real
    `.miz` file under `tmp_path` and returns its path. Callers must
    guard on `REAL_CSAR_MISSION_DIR.exists()` first."""
    import zipfile

    miz_path = tmp_path / "mi-24-syria-csar.miz"
    with zipfile.ZipFile(miz_path, "w") as archive:
        for member in sorted(REAL_CSAR_MISSION_DIR.rglob("*")):
            if member.is_file():
                archive.write(member, member.relative_to(REAL_CSAR_MISSION_DIR))
    return miz_path


#: Shape `synth.synthesize._parse_response` requires -- copied from
#: `test_synth_synthesize.py`'s own `_HAPPY_RESPONSE`, not imported (that
#: module is a test file, not a fixture module). Restructured
#: `plans/mi-briefing-reading/plan.md` Stage 5: one `narrative` object
#: replaces the original `purpose`/`task` fields.
HAPPY_OLLAMA_RESPONSE: dict[str, Any] = {
    "narrative": {
        "value": {
            "mission_summary": "Escort a supply convoy through hostile territory.",
            "threat": "Scattered insurgent activity near the convoy route.",
            "support": ["2 x Mi-24 CAP"],
            "friendly_operations": ["2 x Mi-24 CAP, callsigns 241, 242"],
        },
        "epistemic_status": "INFERENCE",
        "basis": "briefing text",
        "confidence": "medium",
    },
}


def _respond_json(handler: BaseHTTPRequestHandler, status: int, body: Any) -> None:
    payload = json.dumps(body).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(payload)))
    handler.end_headers()
    handler.wfile.write(payload)


class _WorldModelHandler(BaseHTTPRequestHandler):
    #: Counts `/describe_position` requests this process has served --
    #: reset to `0` by `fake_world_model_server` on each test's setup.
    #: Lets a test assert a cached value (e.g. WP0's MGRS,
    #: `plans/mi-brief-nav-edit/performance-review.md` finding 1) is not
    #: re-resolved on a second call, without a second, hand-rolled fake
    #: server.
    describe_position_count: int = 0

    def do_GET(self) -> None:
        if self.path.startswith("/describe_position"):
            _WorldModelHandler.describe_position_count += 1
            _respond_json(self, 200, {"nearest_settlement": None})
        elif self.path.startswith("/find_place_by_name"):
            _respond_json(self, 200, [])
        elif self.path.startswith("/line_of_sight"):
            _respond_json(self, 200, {"clear": True})
        elif self.path.startswith("/mgrs_to_position"):
            # `plans/mi-brief-nav-edit/plan.md` -- a fixed, shape-valid
            # answer; tests that need the actual numbers back use the
            # dedicated `test_service_nav_edit.py` double instead.
            _respond_json(self, 200, {"x": 1000.0, "z": 2000.0})
        else:
            _respond_json(self, 404, {"error": "not found"})

    def log_message(self, format: str, *args: object) -> None:
        pass


class _OllamaHandler(BaseHTTPRequestHandler):
    #: Model names this fake daemon reports as already pulled -- a model
    #: not in this set hits `OllamaModelNotPulledError`'s own `/api/tags`
    #: preflight (see `ollama_client.chat_json`).
    pulled_models: tuple[str, ...] = ("happy-model",)

    def do_GET(self) -> None:
        if self.path != "/api/tags":
            _respond_json(self, 404, {"error": "not found"})
            return
        _respond_json(
            self, 200, {"models": [{"name": name} for name in self.pulled_models]}
        )

    def do_POST(self) -> None:
        if self.path != "/api/chat":
            _respond_json(self, 404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length)
        request = json.loads(raw_body) if raw_body else {}
        model = request.get("model")
        if model == "server-error":
            _respond_json(self, 500, {"error": "boom"})
            return
        content = json.dumps(HAPPY_OLLAMA_RESPONSE)
        _respond_json(self, 200, {"message": {"content": content}})

    def log_message(self, format: str, *args: object) -> None:
        pass


def _serve(handler_cls: type[BaseHTTPRequestHandler]) -> Iterator[str]:
    server = HTTPServer(("127.0.0.1", 0), handler_cls)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture
def fake_world_model_server() -> Iterator[str]:
    """Base URL of a running fake world-model API -- accepts any theatre,
    any coordinates, always answers something shape-valid."""
    _WorldModelHandler.describe_position_count = 0
    yield from _serve(_WorldModelHandler)


@pytest.fixture
def fake_ollama_server() -> Iterator[str]:
    """Base URL of a running fake Ollama daemon -- `POST /api/chat` with
    `model="happy-model"` (the only model `/api/tags` reports as pulled)
    always returns `HAPPY_OLLAMA_RESPONSE`; `model="server-error"` always
    `500`s."""
    yield from _serve(_OllamaHandler)
