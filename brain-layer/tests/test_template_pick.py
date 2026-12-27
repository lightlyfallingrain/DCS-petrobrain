"""Template pick (`plans/bl-b174-brain-template-pick/plan.md`): the
small model picks one offered command line or none; picks run in their own
job slot.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware."""

from __future__ import annotations

import json
import threading
import time
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest

from decider import StubDecider
from ollama_client import OllamaRequestError
from server import BrainLayerServer
from template_pick import (
    MAX_OFFERED,
    StubTemplatePicker,
    TemplatePicker,
    offered_lines,
    parse_pick_reply,
)

OFFERED = [("c1", "fly heading 120"), ("c2", "altitude 120"), ("c3", "speed 120")]


def _payload(**overrides: object) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "utterance_id": "U1",
        "t_sim": 10.0,
        "mode": "template_pick",
        "transcript": "heading one two zero",
        "candidates": [{"id": c, "line": ln, "token": "x"} for c, ln in OFFERED],
    }
    payload.update(overrides)
    return payload


@dataclass
class _FakeOllama:
    scripted: str = "NONE"
    fail: bool = False
    calls: list[str] = field(default_factory=list)

    def generate(self, model: str, prompt: str, num_ctx: int, num_predict: int) -> str:
        self.calls.append(prompt)
        if self.fail:
            raise OllamaRequestError("down")
        return self.scripted


class TestParse:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("fly heading 120", "c1"),
            ('"Altitude 120."', "c2"),
            ("  speed 120\nbecause it sounds like it", "c3"),
            ("NONE", None),
            ("none.", None),
            ("", None),
        ],
    )
    def test_exact_copies_only(self, raw: str, expected: str | None) -> None:
        assert parse_pick_reply(raw, OFFERED) == expected

    @pytest.mark.parametrize(
        "raw", ["fly heading 130", "heading 120", "c1", "1", "turn heading 120"]
    )
    def test_anything_not_an_offered_line_is_none(self, raw: str) -> None:
        """A model-written value or a paraphrase never maps to a line (C2)."""
        assert parse_pick_reply(raw, OFFERED) is None


class TestOffered:
    def test_well_formed(self) -> None:
        assert offered_lines(_payload()) == OFFERED

    @pytest.mark.parametrize(
        "bad",
        [
            {"candidates": []},
            {"candidates": "c1"},
            {"candidates": [{"id": "c1"}]},
            {"candidates": [{"id": "", "line": "x"}]},
            {"candidates": [{"id": "c1", "line": "x" * 121}]},
            {
                "candidates": [
                    {"id": f"c{k}", "line": "x"} for k in range(MAX_OFFERED + 1)
                ]
            },
            {"transcript": None},
            {"transcript": "x" * 301},
        ],
    )
    def test_malformed_is_rejected(self, bad: dict[str, object]) -> None:
        assert offered_lines(_payload(**bad)) is None


class TestPicker:
    def test_picks_the_copied_line(self) -> None:
        fake = _FakeOllama(scripted="fly heading 120")
        picker = TemplatePicker(model="m", ollama_client=fake)  # type: ignore[arg-type]
        assert picker.decide(_payload()) == {"kind": "template", "choice": "c1"}
        assert 'Heard: "heading one two zero"' in fake.calls[0]
        assert "altitude 120" in fake.calls[0]

    def test_model_never_sees_tokens_or_values_beyond_the_lines(self) -> None:
        fake = _FakeOllama()
        picker = TemplatePicker(model="m", ollama_client=fake)  # type: ignore[arg-type]
        picker.decide(_payload())
        assert "token" not in fake.calls[0]

    def test_malformed_payload_makes_no_model_call(self) -> None:
        fake = _FakeOllama()
        picker = TemplatePicker(model="m", ollama_client=fake)  # type: ignore[arg-type]
        assert picker.decide(_payload(candidates=[]))["choice"] is None
        assert fake.calls == []

    def test_ollama_down_is_no_pick(self) -> None:
        fake = _FakeOllama(fail=True)
        picker = TemplatePicker(model="m", ollama_client=fake)  # type: ignore[arg-type]
        assert picker.decide(_payload()) == {"kind": "template", "choice": None}

    def test_stub_never_picks(self) -> None:
        assert StubTemplatePicker().decide(_payload())["choice"] is None


@dataclass
class _ScriptedPicker:
    choice: str | None = "c1"

    def decide(self, payload: dict[str, Any]) -> dict[str, Any]:
        return {"kind": "template", "choice": self.choice}


@pytest.fixture
def server_with_slow_turns() -> Iterator[BrainLayerServer]:
    server = BrainLayerServer(
        StubDecider(delay_s=0.4),
        host="127.0.0.1",
        port=0,
        picker=_ScriptedPicker(),
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.close()
        thread.join(timeout=5)


def _post(server: BrainLayerServer, body: object) -> int:
    request = urllib.request.Request(
        f"http://127.0.0.1:{server.port}/escalate",
        data=json.dumps(body).encode(),
        method="POST",
    )
    with urllib.request.urlopen(request) as resp:
        return int(resp.status)


def _drain_until(server: BrainLayerServer, n: int, timeout_s: float = 3.0) -> list[Any]:
    got: list[Any] = []
    deadline = time.monotonic() + timeout_s
    while len(got) < n and time.monotonic() < deadline:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{server.port}/replies/poll"
        ) as resp:
            got.extend(json.loads(resp.read()))
        time.sleep(0.05)
    return got


class TestOwnSlot:
    def test_a_pick_does_not_supersede_a_brain_turn(
        self, server_with_slow_turns: BrainLayerServer
    ) -> None:
        """Plan D5: the pilot's "Petrovich, ..." question still gets its
        answer when a garbled command is picked meanwhile."""
        server = server_with_slow_turns
        assert (
            _post(server, {"utterance_id": "T1", "t_sim": 1.0, "partial_parse": {}})
            == 202
        )
        assert _post(server, _payload(utterance_id="P1")) == 202
        replies = _drain_until(server, 2)
        by_id = {r["utterance_id"]: r for r in replies}
        assert by_id["P1"] == {
            "kind": "template",
            "choice": "c1",
            "utterance_id": "P1",
            "t_sim": 10.0,
        }
        assert "T1" in by_id

    def test_a_newer_pick_supersedes_an_older_pick(self) -> None:
        release = threading.Event()

        @dataclass
        class _Gated:
            def decide(self, payload: dict[str, Any]) -> dict[str, Any]:
                if payload["utterance_id"] == "P1":
                    release.wait(2.0)
                return {"kind": "template", "choice": "c1"}

        server = BrainLayerServer(
            StubDecider(), host="127.0.0.1", port=0, picker=_Gated()
        )
        server.open()
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            _post(server, _payload(utterance_id="P1"))
            _post(server, _payload(utterance_id="P2"))
            first = _drain_until(server, 1)
            release.set()
            time.sleep(0.3)
            rest = _drain_until(server, 1, timeout_s=0.5)
            ids = [r["utterance_id"] for r in first + rest]
            assert ids == ["P2"]
        finally:
            server.close()
            thread.join(timeout=5)


class TestKeepAlive:
    def _body(self, client: Any, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
        sent: dict[str, Any] = {}

        def fake_post(self: Any, path: str, body: dict[str, Any]) -> dict[str, Any]:
            sent.update(body)
            return {"response": "NONE"}

        monkeypatch.setattr(type(client), "_post_json", fake_post)
        client.generate(model="m", prompt="p", num_ctx=1, num_predict=1)
        return sent

    def test_sent_when_set(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from ollama_client import OllamaClient

        body = self._body(OllamaClient(keep_alive="60m"), monkeypatch)
        assert body["keep_alive"] == "60m"

    def test_absent_by_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from ollama_client import OllamaClient

        assert "keep_alive" not in self._body(OllamaClient(), monkeypatch)


class TestSharedResidency:
    """Plan D7: a pick uses the tool loop's context length and keep-alive,
    so Ollama never reloads the model between the two."""

    def test_pick_sends_shared_num_ctx_and_keep_alive(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from ollama_client import SHARED_KEEP_ALIVE, SHARED_NUM_CTX, OllamaClient

        seen: list[dict[str, Any]] = []

        def fake_post(self: Any, path: str, body: dict[str, Any]) -> dict[str, Any]:
            seen.append(body)
            return {"response": "NONE"}

        monkeypatch.setattr(OllamaClient, "_post_json", fake_post)
        TemplatePicker(model="m").decide(_payload())
        assert seen[0]["keep_alive"] == SHARED_KEEP_ALIVE
        assert seen[0]["options"]["num_ctx"] == SHARED_NUM_CTX


class TestWarmUpEndpoint:
    """`POST /warm_up` runs the configured warm-up in the background with
    the posted body (plan D7)."""

    def _serve(self, warm_up: Any) -> BrainLayerServer:
        server = BrainLayerServer(
            StubDecider(), host="127.0.0.1", port=0, warm_up=warm_up
        )
        server.open()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server

    def _post_warm(self, server: BrainLayerServer, data: bytes = b"{}") -> int:
        request = urllib.request.Request(
            f"http://127.0.0.1:{server.port}/warm_up", data=data, method="POST"
        )
        with urllib.request.urlopen(request) as resp:
            return int(resp.status)

    def test_endpoint_runs_warm_up_in_the_background(self) -> None:
        release = threading.Event()
        calls: list[int] = []

        def slow_warm(payload: dict[str, Any]) -> None:
            calls.append(1)
            release.wait(5)

        server = self._serve(slow_warm)
        try:
            assert self._post_warm(server) == 202  # answered while loading
            deadline = time.monotonic() + 3
            while not calls and time.monotonic() < deadline:
                time.sleep(0.01)
            # A second request while one is loading starts nothing.
            assert self._post_warm(server) == 202
            time.sleep(0.1)
            assert calls == [1]
            release.set()
            time.sleep(0.1)
            assert self._post_warm(server) == 202
            deadline = time.monotonic() + 3
            while len(calls) < 2 and time.monotonic() < deadline:
                time.sleep(0.01)
            assert calls == [1, 1]
        finally:
            release.set()
            server.close()

    def test_endpoint_passes_the_posted_payload(self) -> None:
        seen: list[dict[str, Any]] = []
        server = self._serve(seen.append)
        try:
            body = json.dumps({"tools": [], "commands": [{"rule": "report_all"}]})
            assert self._post_warm(server, body.encode()) == 202
            deadline = time.monotonic() + 3
            while not seen and time.monotonic() < deadline:
                time.sleep(0.01)
            assert seen == [{"tools": [], "commands": [{"rule": "report_all"}]}]
        finally:
            server.close()

    def test_endpoint_with_a_bad_body_warms_with_nothing(self) -> None:
        seen: list[dict[str, Any]] = []
        server = self._serve(seen.append)
        try:
            assert self._post_warm(server, b"not json") == 202
            deadline = time.monotonic() + 3
            while not seen and time.monotonic() < deadline:
                time.sleep(0.01)
            assert seen == [{}]
        finally:
            server.close()

    def test_endpoint_without_a_warm_up_is_a_no_op(self) -> None:
        server = self._serve(None)
        try:
            assert self._post_warm(server) == 202
        finally:
            server.close()
