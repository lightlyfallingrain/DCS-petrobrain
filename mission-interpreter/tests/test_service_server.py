"""Tests for `service.server.MissionInterpreterServer` -- the HTTP surface
end to end,
against the fake Ollama/world-model doubles in `conftest.py`. Covers: the
route-read `PUT`, idempotency, key trusted as given (not re-derived from
the uploaded bytes' hash), size cap, a non-finite route point, the
full-run `POST`, each failure reason, cancel, finish-without-answers
(skip, no FACT), and dedupe (two `POST .../full` for the same key never
produce a second run)."""

from __future__ import annotations

import http.client
import io
import json
import re
import socket
import struct
import threading
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Iterator
from html import unescape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from fixtures.synthetic_mission import BRIEFING_IMAGE_FILENAME, write_synthetic_miz

from miz.mission_key import mission_key
from runtime.route_read import RouteRead
from service.help_pages import HELP_PAGES
from service.runs import RunManager
from service.server import (
    _MAX_NAV_EDIT_WAYPOINTS,
    MAX_MIZ_BODY_BYTES,
    MissionInterpreterServer,
)
from service.store import ReadingStore


@pytest.fixture
def synthetic_miz_bytes(tmp_path: Path) -> bytes:
    return write_synthetic_miz(tmp_path / "synthetic.miz").read_bytes()


@pytest.fixture
def synthetic_key(synthetic_miz_bytes: bytes) -> str:
    with io.BytesIO(synthetic_miz_bytes) as buffer:
        return mission_key(buffer)


def _running_server(
    tmp_path: Path,
    world_model_url: str,
    ollama_model: str,
    ollama_url: str,
    *,
    rebuild: bool = False,
    body_layer_url: str | None = None,
    chart_viewer_url: str | None = None,
) -> Iterator[tuple[str, ReadingStore, RunManager]]:
    store = ReadingStore(tmp_path / "readings")
    manager = RunManager(
        store,
        world_model_url=world_model_url,
        ollama_model=ollama_model,
        ollama_url=ollama_url,
        console_output=io.StringIO(),
        rebuild=rebuild,
    )
    server = MissionInterpreterServer(
        store,
        manager,
        host="127.0.0.1",
        port=0,
        body_layer_url=body_layer_url,
        chart_viewer_url=chart_viewer_url,
    )
    with server:
        # `open()` only binds/listens -- same two-step shape as
        # `BrainLayerServer`/`WorldModelAPIServer`'s own tests
        # (`brain-layer/tests/test_server.py`, `world-model/tests/
        # test_api.py`): `serve_forever()` must run on its own thread for
        # any request made from this (the test) thread to get a reply.
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        yield f"http://127.0.0.1:{server.port}", store, manager


@pytest.fixture
def running_server(
    tmp_path: Path, fake_world_model_server: str, fake_ollama_server: str
) -> Iterator[tuple[str, ReadingStore, RunManager]]:
    yield from _running_server(
        tmp_path, fake_world_model_server, "happy-model", fake_ollama_server
    )


def test_help_references_are_available_without_a_mission(
    running_server: tuple[str, ReadingStore, RunManager],
) -> None:
    base_url, _, _ = running_server
    docs = Path(__file__).resolve().parents[2] / "docs"
    with urllib.request.urlopen(base_url + "/help/command-map") as response:
        assert response.headers["Content-Type"] == "text/html; charset=utf-8"
        assert response.headers["Content-Security-Policy"] == "sandbox allow-scripts"
        assert response.read() == (docs / "status/petrovich-commands.html").read_bytes()

    with urllib.request.urlopen(base_url + "/help/formation") as response:
        assert response.headers["Content-Type"] == "text/html; charset=utf-8"
        body = response.read().decode()
    assert "<h1>Wingbrain formations</h1>" in body
    assert "<h2>Helicopters only</h2>" in body
    assert "<strong>Tight, normal, and spread</strong>" in body
    assert "/blob/main/body-layer/src/wingbrain/formation.py" in body
    markdown = (docs / "help/formation.md").read_text(encoding="utf-8")
    diagrams = re.findall(r"^```text\n(.*?)^```$", markdown, re.MULTILINE | re.DOTALL)
    assert len(diagrams) == 3
    assert [
        unescape(block) for block in re.findall(r"<pre>(.*?)</pre>", body, re.DOTALL)
    ] == diagrams

    with pytest.raises(urllib.error.HTTPError) as missing:
        urllib.request.urlopen(base_url + "/help/formation.md")
    assert missing.value.code == 404


def test_formation_help_escapes_markup_and_handles_a_missing_source(
    running_server: tuple[str, ReadingStore, RunManager],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base_url, _, _ = running_server
    source = tmp_path / "formation.md"
    source.write_text(
        "**<script>** [other](javascript:bad)\n\n```text\n    <img>\n```\n",
        encoding="utf-8",
    )
    monkeypatch.setitem(HELP_PAGES, "/help/formation", source)
    with urllib.request.urlopen(base_url + "/help/formation") as response:
        body = response.read().decode()
    assert "<strong>&lt;script&gt;</strong>" in body
    assert "[other](javascript:bad)" in body
    assert "<pre>    &lt;img&gt;\n</pre>" in body
    assert "<script>" not in body

    source.unlink()
    with pytest.raises(urllib.error.HTTPError) as missing:
        urllib.request.urlopen(base_url + "/help/formation")
    assert missing.value.code == 404
    with urllib.request.urlopen(base_url + "/help/command-map") as response:
        assert response.status == 200


def _get(base_url: str, path: str) -> tuple[int, Any]:
    try:
        with urllib.request.urlopen(f"{base_url}{path}") as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _put(base_url: str, path: str, data: bytes) -> tuple[int, Any]:
    request = urllib.request.Request(f"{base_url}{path}", data=data, method="PUT")
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _post(base_url: str, path: str) -> tuple[int, Any]:
    request = urllib.request.Request(f"{base_url}{path}", data=b"", method="POST")
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _post_json(base_url: str, path: str, body: Any) -> tuple[int, Any]:
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}{path}",
        data=data,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _wait_for_terminal_state(
    base_url: str, key: str, *, timeout_s: float = 10.0
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        status, body = _get(base_url, f"/readings/{key}")
        assert status == 200
        if body["state"] in ("done", "failed", "cancelled"):
            return body
        time.sleep(0.05)
    raise AssertionError(f"state for {key} never reached a terminal state: {body}")


def test_health(running_server: tuple[str, ReadingStore, RunManager]) -> None:
    base_url, _, _ = running_server
    status, body = _get(base_url, "/health")
    assert status == 200
    assert body == {"ok": True}


def test_page_config_without_chart_viewer(
    running_server: tuple[str, ReadingStore, RunManager],
) -> None:
    base_url, _, _ = running_server
    status, body = _get(base_url, "/page-config")
    assert status == 200
    assert body == {"chart_viewer_url": None}


def test_page_config_names_chart_viewer(tmp_path: Path) -> None:
    store = ReadingStore(tmp_path / "readings")
    manager = RunManager(
        store,
        world_model_url="http://127.0.0.1:1",
        ollama_model="m",
        ollama_url="http://127.0.0.1:1",
        console_output=io.StringIO(),
    )
    server = MissionInterpreterServer(
        store,
        manager,
        host="127.0.0.1",
        port=0,
        chart_viewer_url="http://10.0.0.2:7801/",
    )
    with server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        status, body = _get(f"http://127.0.0.1:{server.port}", "/page-config")
    assert status == 200
    assert body == {"chart_viewer_url": "http://10.0.0.2:7801/"}


def test_get_unknown_key_is_404(
    running_server: tuple[str, ReadingStore, RunManager],
) -> None:
    base_url, _, _ = running_server
    status, _ = _get(base_url, f"/readings/{'a' * 64}")
    assert status == 404


def test_get_invalid_key_is_400(
    running_server: tuple[str, ReadingStore, RunManager],
) -> None:
    base_url, _, _ = running_server
    status, _ = _get(base_url, "/readings/not-hex")
    assert status == 400


def test_put_route_read_then_get_route_ready(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    base_url, store, _ = running_server

    status, body = _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
    assert status == 200
    assert body["start_kind"] == "cold"
    assert len(body["route"]) == 3
    assert body["radio_presets_hz"] == {}

    assert store.has_route(synthetic_key)
    status, reading_body = _get(base_url, f"/readings/{synthetic_key}")
    assert status == 200
    assert reading_body["state"] == "route_ready"
    assert reading_body["start_kind"] == "cold"
    assert reading_body["radio_presets_hz"] == {}
    assert reading_body["reading"] is None
    assert reading_body["reason"] is None


@pytest.mark.parametrize("legacy_cache", [False, True])
def test_mission_start_exposes_authored_presets_without_a_full_reading(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    legacy_cache: bool,
) -> None:
    base_url, store, _ = running_server
    presets_lua = b"""
        ["Radio"] = {
            [1] = { ["channels"] = {
                [1] = 119.7, [10] = 119.7, [0] = 130, [2] = -1,
                [3] = true, [4] = "124.1", [5] = 0, ["01"] = 121.5,
            } },
            [2] = { ["channels"] = { [1] = 31.5 } },
            [3] = { ["channels"] = { [1] = 114 } },
        }
    """
    archive = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(synthetic_miz_bytes)) as source,
        zipfile.ZipFile(archive, "w") as target,
    ):
        for name in source.namelist():
            contents = source.read(name)
            if name == "mission":
                contents = contents.replace(
                    b'["skill"] = "Player" }',
                    b'["skill"] = "Player", ' + presets_lua + b"}",
                    1,
                )
            target.writestr(name, contents)
    key = mission_key(archive)
    expected = {
        "R-863": {"0": 119_700_000, "9": 119_700_000},
        "R-828": {"0": 31_500_000},
    }

    if legacy_cache:
        store.save_miz(key, archive.getvalue())
        store.miz_path(key).with_name("route.json").write_text(
            '{"route": [], "start_kind": "hot"}'
        )
        status, result = _post(base_url, f"/missions/{key}/start")
        assert result["route"] == []
        assert result["start_kind"] == "hot"
    else:
        status, result = _put(base_url, f"/missions/{key}", archive.getvalue())

    assert status == 200
    assert result["radio_presets_hz"] == expected
    status, reading = _get(base_url, f"/readings/{key}")
    assert status == 200
    assert reading["radio_presets_hz"] == expected
    assert reading["reading"] is None


@pytest.mark.parametrize("failing_operation", ["read", "save"])
def test_legacy_mission_starts_when_preset_backfill_fails(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
    monkeypatch: pytest.MonkeyPatch,
    failing_operation: str,
) -> None:
    base_url, store, manager = running_server
    store.save_miz(synthetic_key, synthetic_miz_bytes)
    route_path = store.miz_path(synthetic_key).with_name("route.json")
    legacy_route = {"route": [], "start_kind": "hot"}
    route_path.write_text(json.dumps(legacy_route))

    def deny_read(*_args: object) -> None:
        raise PermissionError("test mission cannot be read")

    def fail_save(*_args: object) -> None:
        raise OSError("test preset cache cannot be stored")

    if failing_operation == "read":
        monkeypatch.setattr("service.server.read_route", deny_read)
    else:
        monkeypatch.setattr(store, "save_route_presets", fail_save)

    status, result = _post(base_url, f"/missions/{synthetic_key}/start")

    assert status == 200
    assert len(result.pop("briefing_run_token")) == 32
    assert result == legacy_route
    assert manager.current_key() == synthetic_key
    assert json.loads(route_path.read_text()) == legacy_route


def test_put_is_idempotent_does_not_reparse(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    base_url, store, _ = running_server
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
    first_mtime = (store.miz_path(synthetic_key)).stat().st_mtime_ns

    status, body = _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)

    assert status == 200
    assert body["start_kind"] == "cold"
    assert (store.miz_path(synthetic_key)).stat().st_mtime_ns == first_mtime


def test_put_accepts_a_key_that_does_not_match_the_uploaded_bytes_hash(
    running_server: tuple[str, ReadingStore, RunManager], synthetic_miz_bytes: bytes
) -> None:
    """The uploaded bytes are always DCS's re-serialised temp copy, while
    `key` is a hash over the *original* file's tables (the collector's
    job) -- the two legitimately never match, even for an unchanged
    mission, so this is the **expected shape of every normal upload**,
    not an edge case. `key` is trusted as given; nothing here re-derives
    or checks it against the body."""
    base_url, store, _ = running_server
    key_unrelated_to_the_bytes = "b" * 64

    status, body = _put(
        base_url, f"/missions/{key_unrelated_to_the_bytes}", synthetic_miz_bytes
    )

    assert status == 200
    assert body["start_kind"] == "cold"
    assert store.has_route(key_unrelated_to_the_bytes)


def test_put_invalid_key_format_is_400(
    running_server: tuple[str, ReadingStore, RunManager], synthetic_miz_bytes: bytes
) -> None:
    base_url, _, _ = running_server
    status, _ = _put(base_url, "/missions/not-hex", synthetic_miz_bytes)
    assert status == 400


def test_put_oversized_content_length_is_400_without_reading_the_body(
    running_server: tuple[str, ReadingStore, RunManager], synthetic_key: str
) -> None:
    base_url, store, _ = running_server
    host_port = base_url.removeprefix("http://")
    conn = http.client.HTTPConnection(host_port, timeout=5.0)
    try:
        conn.request(
            "PUT",
            f"/missions/{synthetic_key}",
            body=b"short",
            headers={"Content-Length": str(MAX_MIZ_BODY_BYTES + 1)},
        )
        response = conn.getresponse()
        status = response.status
        body = json.loads(response.read())
    finally:
        conn.close()

    assert status == 400
    assert "exceeds" in body["error"]
    assert not store.has_route(synthetic_key)


def test_full_run_happy_path_no_questions(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    base_url, store, _ = running_server
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)

    status, body = _post(base_url, f"/readings/{synthetic_key}/full")
    assert status == 200
    assert body["state"] in ("queued", "running", "awaiting_answers", "done")

    final = _wait_for_terminal_state(base_url, synthetic_key)
    assert final["state"] == "done"
    assert final["reading"] is not None
    assert final["reading"]["theatre"]["value"] == "TestTheatre"

    meta = store.load_meta(synthetic_key)
    assert meta is not None
    assert meta["questions"] == "none"


def test_full_run_without_a_stored_route_is_400(
    running_server: tuple[str, ReadingStore, RunManager], synthetic_key: str
) -> None:
    base_url, _, _ = running_server
    status, body = _post(base_url, f"/readings/{synthetic_key}/full")
    assert status == 400
    assert "no stored route" in body["error"]


def test_full_run_is_deduped_second_post_does_not_start_a_second_run(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    base_url, _, _ = running_server
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
    _post(base_url, f"/readings/{synthetic_key}/full")

    _wait_for_terminal_state(base_url, synthetic_key)

    # A second request for an already-done key reports "done" immediately
    # (idempotent) rather than queuing another run.
    status, body = _post(base_url, f"/readings/{synthetic_key}/full")
    assert status == 200
    assert body["state"] == "done"


def test_mission_start_and_reused_reading_are_printed_to_the_console(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The MI terminal shows the reading, so every mission start says so and a reused reading prints
    the same briefing a fresh run does."""
    base_url, _, manager = running_server
    output = manager._output()
    assert isinstance(output, io.StringIO)
    announced = threading.Event()
    real_announce = manager.announce_mission_start

    def announce(key: str) -> None:
        real_announce(key)
        announced.set()

    # Start announces after sending its HTTP response.
    monkeypatch.setattr(manager, "announce_mission_start", announce)
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
    assert announced.wait(timeout=2)
    _post(base_url, f"/readings/{synthetic_key}/full")
    _wait_for_terminal_state(base_url, synthetic_key)
    assert f"mission start: key {synthetic_key[:12]}..." in output.getvalue()
    assert "no saved reading" in output.getvalue()
    assert "=== done: reading saved ===" in output.getvalue()

    announced.clear()
    output.seek(0)
    output.truncate()
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
    assert announced.wait(timeout=2)
    status, body = _post(base_url, f"/readings/{synthetic_key}/full")

    assert (status, body["state"]) == (200, "done")
    text = output.getvalue()
    assert "saved reading on file" in text
    assert f"=== using saved reading, key {synthetic_key[:12]}... ===" in text
    # The fixed-template brief (`service.briefing_text.
    # render_pilot_briefing`), built from the stored `understanding.json`'s
    # `briefing_facts`/`narrative` -- `HAPPY_OLLAMA_RESPONSE` (conftest.py)
    # is what the fake Ollama server always returns.
    assert "Mission: Escort a supply convoy through hostile territory." in text


def test_cancel_before_worker_picks_it_up(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    base_url, store, _ = running_server
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
    _post(base_url, f"/readings/{synthetic_key}/full")

    status, _ = _post(base_url, f"/readings/{synthetic_key}/cancel")
    assert status == 200

    # Cancelling an unknown key is also always 200 -- never an error for
    # a caller racing its own cancel against natural completion.
    status, _ = _post(base_url, f"/readings/{'c' * 64}/cancel")
    assert status == 200

    final = _wait_for_terminal_state(base_url, synthetic_key)
    assert final["state"] == "cancelled"
    assert not store.has_reading(synthetic_key)


def test_finish_without_answers_on_unknown_key_is_still_200(
    running_server: tuple[str, ReadingStore, RunManager],
) -> None:
    base_url, _, _ = running_server
    status, body = _post(base_url, f"/readings/{'d' * 64}/finish-without-answers")
    assert status == 200
    assert body == {"ok": True}


def test_failure_reason_world_model_unavailable(
    tmp_path: Path, synthetic_miz_bytes: bytes, synthetic_key: str
) -> None:
    for base_url, store, _ in _running_server(
        tmp_path, "http://127.0.0.1:1", "happy-model", "http://127.0.0.1:1"
    ):
        _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
        _post(base_url, f"/readings/{synthetic_key}/full")

        final = _wait_for_terminal_state(base_url, synthetic_key)
        assert final["state"] == "failed"
        assert final["reason"] == "world_model_unavailable"
        assert not store.has_reading(synthetic_key)


@pytest.mark.usefixtures("test_theatre_projected")
@pytest.mark.parametrize(
    "ollama_running", [False, True], ids=["unreachable", "missing-model"]
)
def test_factual_brief_and_navigation_work_without_a_model(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
    ollama_running: bool,
) -> None:
    ollama_url = fake_ollama_server if ollama_running else "http://127.0.0.1:1"
    for base_url, store, _ in _running_server(
        tmp_path, fake_world_model_server, "a-model-nobody-pulled", ollama_url
    ):
        _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
        _post(base_url, f"/readings/{synthetic_key}/full")

        final = _wait_for_terminal_state(base_url, synthetic_key)
        assert final["state"] == "done"
        assert final["reason"] is None
        assert final["reading"]["route"]
        understanding = store.load_understanding(synthetic_key)
        assert understanding is not None
        assert understanding["narrative"] is None
        assert understanding["territory"]["epistemic_status"] == "FACT"

        status, brief = _get(base_url, "/brief/current")
        assert status == 200
        assert brief["mission_summary"] is None
        assert brief["mission_name"]
        assert brief["nav_table"]

        status, rows = _post_json(
            base_url, f"/missions/{synthetic_key}/nav-recompute", []
        )
        assert status == 200
        assert rows[0]["mgrs"] is not None


def test_put_bad_mission_file_is_400_not_a_crash(
    running_server: tuple[str, ReadingStore, RunManager],
) -> None:
    # A real zip (so it is at least a valid archive) that carries none of
    # the required `.miz` members, so `read_route`'s own `read_miz` call
    # fails with `MizParseError`. The handler must turn that into a `400`,
    # not let it crash the request. `key` need not relate to the bytes at
    # all (no such check exists, see the module docstring) -- any
    # well-formed key does.
    base_url, store, _ = running_server
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("readme.txt", "not a mission file")
    garbage = buffer.getvalue()
    key = "e" * 64

    status, body = _put(base_url, f"/missions/{key}", garbage)

    assert status == 400
    assert "bad mission file" in body["error"]
    assert not store.has_route(key)


def test_put_oversized_mission_member_is_400_bad_mission_file(
    running_server: tuple[str, ReadingStore, RunManager],
) -> None:
    """A `mission` zip member over `miz.reader.
    MAX_LUA_MEMBER_BYTES` must classify the same way every other
    malformed mission file does on this route -- `400 bad mission
    file`, via `read_route`'s `read_miz` call raising `MizParseError` --
    never a crash, never a stored route. Written `ZIP_DEFLATED` so the
    oversized *decompressed* content stays a small upload (a single
    repeated character compresses to almost nothing), well under
    `MAX_MIZ_BODY_BYTES`."""
    from miz.reader import MAX_LUA_MEMBER_BYTES

    base_url, store, _ = running_server
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("mission", "x" * (MAX_LUA_MEMBER_BYTES + 1))
        archive.writestr("l10n/DEFAULT/dictionary", "dictionary = {}")
    oversized = buffer.getvalue()
    key = "f" * 64

    status, body = _put(base_url, f"/missions/{key}", oversized)

    assert status == 400
    assert "bad mission file" in body["error"]
    assert not store.has_route(key)


_NON_FINITE_ROUTE_POINT_MISSION_LUA = """
mission =
{
    ["theatre"] = "TestTheatre",
    ["date"] = { ["Year"] = 2024, ["Month"] = 1, ["Day"] = 1 },
    ["weather"] = {},
    ["trig"] = {},
    ["triggers"] = { ["zones"] = {} },
    ["trigrules"] = {},
    ["coalition"] =
    {
        ["blue"] =
        {
            ["country"] =
            {
                [1] =
                {
                    ["id"] = 1,
                    ["name"] = "USA",
                    ["helicopter"] =
                    {
                        ["group"] =
                        {
                            [1] =
                            {
                                ["groupId"] = 1,
                                ["name"] = "Visible Group",
                                ["hidden"] = false,
                                ["hiddenOnPlanner"] = false,
                                ["hiddenOnMFD"] = false,
                                ["lateActivation"] = false,
                                ["route"] =
                                {
                                    ["points"] =
                                    {
                                        [1] =
                                        {
                                            ["x"] = 1e400,
                                            ["y"] = 20,
                                            ["alt"] = 500,
                                            ["alt_type"] = "BARO",
                                            ["speed"] = 50,
                                            ["type"] = "TakeOffGround",
                                            ["action"] = "From Ground Area",
                                            ["ETA"] = 0,
                                            ["ETA_locked"] = true,
                                        },
                                    },
                                },
                                ["units"] =
                                {
                                    [1] = { ["unitId"] = 1, ["name"] = "Unit1", ["type"] = "Mi-24P", ["x"] = 10, ["y"] = 20, ["skill"] = "Player" },
                                },
                            },
                        },
                    },
                },
            },
        },
        ["red"] = { ["country"] = {} },
        ["neutrals"] = { ["country"] = {} },
    },
}
"""


def test_put_non_finite_route_point_is_400_bad_mission_file(
    running_server: tuple[str, ReadingStore, RunManager],
) -> None:
    # `1e400` is a well-formed Lua number literal (the vendored tokenizer
    # accepts digits/`.`/`e`/`-`) that Python's `float()` parses as
    # `inf` -- the one way to get a non-finite coordinate through the real
    # `.miz` parse pipeline in a test, rather than a plausible-looking
    # point. Proves the service path end to end: `route_read.read_route`'s
    # new `isfinite` check raises `MizParseError`, and `PUT /missions/
    # {key}` maps it to the same `400 bad mission file` response as any
    # other unparseable mission -- never stored, never a `route_ready`
    # state a later `GET /readings/{key}` could report.
    base_url, store, _ = running_server
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("mission", _NON_FINITE_ROUTE_POINT_MISSION_LUA)
        archive.writestr("l10n/DEFAULT/dictionary", "dictionary = {}")
        archive.writestr("theatre", "TestTheatre")
    miz_bytes = buffer.getvalue()
    key = "f" * 64

    status, body = _put(base_url, f"/missions/{key}", miz_bytes)

    assert status == 400
    assert "bad mission file" in body["error"]
    assert not store.has_route(key)

    get_status, _get_body = _get(base_url, f"/readings/{key}")
    assert get_status == 404


# -- pilot brief page -----------------------------------------------------


def test_brief_current_before_any_mission_is_404(
    running_server: tuple[str, ReadingStore, RunManager],
) -> None:
    base_url, _, _ = running_server
    status, body = _get(base_url, "/brief/current")
    assert status == 404
    assert "no mission has started" in body["error"]


def test_brief_current_before_a_reading_exists_is_404(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    """A route-only `PUT` (no `POST .../full` yet) already sets `current_
    key()` (`activate_mission`), but there is no reading yet --
    `404`, not a crash on a missing `understanding.json`."""
    base_url, _, _ = running_server
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)

    status, body = _get(base_url, "/brief/current")
    assert status == 404
    assert "no reading yet" in body["error"]


def test_brief_current_after_full_run_returns_the_page_json(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    base_url, _, _ = running_server
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
    _post(base_url, f"/readings/{synthetic_key}/full")
    _wait_for_terminal_state(base_url, synthetic_key)

    status, body = _get(base_url, "/brief/current")

    assert status == 200
    assert body["key"] == synthetic_key
    assert body["flight"]["side"] == "blue"
    assert body["images"] == []
    # The questions box's drawn rows (none in the synthetic
    # mission) and whether Send is still open.
    assert body["area_questions"] == {"drawn_areas": [], "drawn_lines": []}
    assert body["airborne"] is False
    _post(base_url, f"/missions/{synthetic_key}/airborne")
    assert _get(base_url, "/brief/current")[1]["airborne"] is True


def test_brief_current_run_id_bumps_on_every_put_of_the_same_key(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    """`run_id` is the signal the page's own `localStorage` keys on, so a re-`PUT` of the
    *same* key (reused or new, hot or cold) must bump it even though the
    mission key itself doesn't change."""
    base_url, _, _ = running_server
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
    _post(base_url, f"/readings/{synthetic_key}/full")
    _wait_for_terminal_state(base_url, synthetic_key)

    status, first = _get(base_url, "/brief/current")
    assert status == 200
    first_run_id = first["run_id"]
    assert isinstance(first_run_id, int)

    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)

    status, second = _get(base_url, "/brief/current")
    assert status == 200
    assert second["run_id"] == first_run_id + 1


# -- mission start by key -------------------------------------------------


def test_start_on_unknown_key_is_404_and_announces_nothing(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_key: str,
) -> None:
    base_url, _, manager = running_server
    status, _body = _post(base_url, f"/missions/{synthetic_key}/start")
    assert status == 404
    assert manager.current_key() is None


def test_start_invalid_key_is_400(
    running_server: tuple[str, ReadingStore, RunManager],
) -> None:
    base_url, _, _ = running_server
    status, _body = _post(base_url, "/missions/not-a-key/start")
    assert status == 400


def test_start_on_a_stored_mission_in_a_fresh_process_sets_the_current_mission(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    """An MI restarted against a mission it read before must still learn
    the current mission, though body-layer skips the `PUT`: the start
    call alone sets it, and returns what `PUT` would."""
    first = _running_server(
        tmp_path, fake_world_model_server, "happy-model", fake_ollama_server
    )
    base_url, _, _ = next(first)
    try:
        _, put_body = _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
        _post(base_url, f"/readings/{synthetic_key}/full")
        _wait_for_terminal_state(base_url, synthetic_key)
    finally:
        first.close()

    second = _running_server(
        tmp_path, fake_world_model_server, "happy-model", fake_ollama_server
    )
    base_url, _, manager = next(second)
    try:
        assert _get(base_url, "/brief/current")[0] == 404
        status, body = _post(base_url, f"/missions/{synthetic_key}/start")
        assert status == 200
        assert body.pop("briefing_run_token") != put_body.pop("briefing_run_token")
        assert body == put_body
        assert manager.current_key() == synthetic_key
        status, page = _get(base_url, "/brief/current")
        assert status == 200
        assert page["key"] == synthetic_key
    finally:
        second.close()


def test_start_bumps_run_id_like_a_put(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base_url, _, manager = running_server
    upload_path = f"/missions/{synthetic_key}"
    start_path = f"{upload_path}/start"
    send_response = BaseHTTPRequestHandler.send_response
    announced: list[tuple[str, str | None, int]] = []

    def observe_response(
        handler: BaseHTTPRequestHandler, code: int, message: str | None = None
    ) -> None:
        if code == 200 and handler.path in (upload_path, start_path):
            announced.append(
                (handler.command, manager.current_key(), manager.current_run_seq())
            )
        send_response(handler, code, message)

    monkeypatch.setattr(BaseHTTPRequestHandler, "send_response", observe_response)
    assert _post(base_url, start_path)[0] == 404
    assert _put(base_url, upload_path, synthetic_miz_bytes)[0] == 200
    assert _put(base_url, upload_path, synthetic_miz_bytes)[0] == 200
    assert _post(base_url, start_path)[0] == 200
    assert announced == [
        ("PUT", synthetic_key, 1),
        ("PUT", synthetic_key, 2),
        ("POST", synthetic_key, 3),
    ]


def test_stored_mission_start_succeeds_when_console_flush_fails(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_key: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base_url, store, manager = running_server
    store.save_route(synthetic_key, RouteRead(route=(), start_kind="hot"))
    flush_attempted = threading.Event()

    class BrokenConsole(io.StringIO):
        def flush(self) -> None:
            flush_attempted.set()
            raise BrokenPipeError("test console pipe is closed")

    console = BrokenConsole()
    monkeypatch.setattr(manager, "_out", console)
    status, route = _post(base_url, f"/missions/{synthetic_key}/start")

    assert status == 200
    assert len(route.pop("briefing_run_token")) == 32
    assert route == {"route": [], "start_kind": "hot", "radio_presets_hz": {}}
    assert manager.current_key() == synthetic_key
    assert manager.current_run_seq() == 1
    assert flush_attempted.wait(timeout=2)
    assert console.getvalue() == (
        f"--- mission start: key {synthetic_key[:12]}..., hot start, no saved reading ---\n"
    )


def test_bingo_setting_updates_brief_and_resets_on_same_mission_start(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    base_url, store, _ = running_server
    mission = f"/missions/{synthetic_key}"
    status, route = _put(base_url, mission, synthetic_miz_bytes)
    assert status == 200
    token = route["briefing_run_token"]
    setting = f"{mission}/bingo/{token}"
    assert _get(base_url, setting) == (
        200,
        {"bingo_fuel_kg": None, "bingo_revision": 0},
    )

    def save(percent: int, revision: int) -> tuple[int, Any]:
        return _put(
            base_url,
            setting,
            json.dumps({"percent": percent, "revision": revision}).encode(),
        )

    assert save(50, 0)[0] == 422
    path = store._key_dir(synthetic_key) / "understanding.json"
    path.write_text(
        json.dumps({"briefing_facts": {"value": {"loadout": {"fuel_kg": 1001}}}})
    )
    status, page = _get(base_url, "/brief/current")
    assert status == 200
    assert page["briefing_run_token"] == token
    assert page["bingo_fuel_kg"] is None
    assert page["bingo_revision"] == 0
    for invalid in (
        b'{"percent":true,"revision":0}',
        b'{"percent":101,"revision":0}',
        b'{"percent":-1,"revision":0}',
        b'{"percent":NaN,"revision":0}',
        b'{"percent":50,"revision":true}',
        b'{"percent":50}',
    ):
        assert _put(base_url, setting, invalid)[0] == 400
    assert save(50, 0) == (200, {"bingo_fuel_kg": 501, "bingo_revision": 1})
    assert _get(base_url, "/brief/current")[1]["bingo_fuel_kg"] == 501
    assert save(100, 0) == (409, {"bingo_fuel_kg": 501, "bingo_revision": 1})
    assert save(100, 1) == (200, {"bingo_fuel_kg": 1001, "bingo_revision": 2})
    assert save(0, 2) == (200, {"bingo_fuel_kg": 0, "bingo_revision": 3})
    assert _get(base_url, setting) == (200, {"bingo_fuel_kg": 0, "bingo_revision": 3})

    status, second_route = _post(base_url, f"{mission}/start")
    assert status == 200
    assert second_route["briefing_run_token"] != token
    assert _get(base_url, setting)[0] == 409
    assert save(25, 3)[0] == 409
    assert _get(base_url, "/brief/current")[1]["bingo_fuel_kg"] is None


def test_delayed_bingo_write_cannot_overwrite_a_newer_commit(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base_url, store, _ = running_server
    mission = f"/missions/{synthetic_key}"
    _, route = _put(base_url, mission, synthetic_miz_bytes)
    setting = f"{mission}/bingo/{route['briefing_run_token']}"
    path = store._key_dir(synthetic_key) / "understanding.json"
    path.write_text(
        json.dumps({"briefing_facts": {"value": {"loadout": {"fuel_kg": 1000}}}})
    )
    old_read_started, release_old_read = threading.Event(), threading.Event()
    real_load = store.load_understanding

    def load(key: str) -> dict[str, Any] | None:
        if not old_read_started.is_set():
            old_read_started.set()
            assert release_old_read.wait(timeout=5)
        return real_load(key)

    monkeypatch.setattr(store, "load_understanding", load)
    old_result: list[tuple[int, Any]] = []
    worker = threading.Thread(
        target=lambda: old_result.append(
            _put(base_url, setting, b'{"percent":50,"revision":0}')
        )
    )
    worker.start()
    try:
        assert old_read_started.wait(timeout=5)
        assert _put(base_url, setting, b'{"percent":20,"revision":0}') == (
            200,
            {"bingo_fuel_kg": 200, "bingo_revision": 1},
        )
    finally:
        release_old_read.set()
        worker.join(timeout=5)
    assert old_result == [(409, {"bingo_fuel_kg": 200, "bingo_revision": 1})]
    assert _get(base_url, setting) == (200, {"bingo_fuel_kg": 200, "bingo_revision": 1})


@pytest.mark.parametrize("old_method", ["PUT", "POST"])
@pytest.mark.parametrize("new_succeeds", [True, False])
def test_overlapping_starts_keep_the_newest_successful_run(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
    monkeypatch: pytest.MonkeyPatch,
    old_method: str,
    new_succeeds: bool,
) -> None:
    base_url, store, manager = running_server
    mission = f"/missions/{synthetic_key}"
    status, initial = _put(base_url, mission, synthetic_miz_bytes)
    assert status == 200
    initial_token = initial["briefing_run_token"]
    path = store._key_dir(synthetic_key) / "understanding.json"
    path.write_text(
        json.dumps({"briefing_facts": {"value": {"loadout": {"fuel_kg": 1000}}}})
    )
    old_read_started, release_old_read = threading.Event(), threading.Event()
    real_load = store.load_route

    def load(key: str) -> dict[str, Any] | None:
        if not old_read_started.is_set():
            old_read_started.set()
            assert release_old_read.wait(timeout=5)
        return real_load(key)

    monkeypatch.setattr(store, "load_route", load)
    old_result: list[tuple[int, Any]] = []

    def start_old() -> None:
        if old_method == "POST":
            old_result.append(_post(base_url, f"{mission}/start"))
        else:
            old_result.append(_put(base_url, mission, synthetic_miz_bytes))

    worker = threading.Thread(target=start_old)
    worker.start()
    try:
        assert old_read_started.wait(timeout=5)
        if new_succeeds:
            status, new = _post(base_url, f"{mission}/start")
            assert status == 200
            token = new["briefing_run_token"]
            setting = f"{mission}/bingo/{token}"
            assert _put(base_url, setting, b'{"percent":30,"revision":0}') == (
                200,
                {"bingo_fuel_kg": 300, "bingo_revision": 1},
            )
        else:
            missing_key = "0" * 64
            assert _post(base_url, f"/missions/{missing_key}/start")[0] == 404
            assert manager.current_briefing_run()[2] == initial_token
    finally:
        release_old_read.set()
        worker.join(timeout=5)

    assert len(old_result) == 1
    assert manager.current_run_seq() == 2
    if new_succeeds:
        assert old_result[0][0] == 409
        assert _get(base_url, setting) == (
            200,
            {"bingo_fuel_kg": 300, "bingo_revision": 1},
        )
    else:
        status, old = old_result[0]
        assert status == 200
        assert (
            manager.current_briefing_run()[2]
            == old["briefing_run_token"]
            != initial_token
        )


def test_start_clears_the_airborne_lock(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    """The questions-box lock resets on every mission start, not only
    on a `PUT`."""
    base_url, _, _ = running_server
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
    _post(base_url, f"/readings/{synthetic_key}/full")
    _wait_for_terminal_state(base_url, synthetic_key)
    _post(base_url, f"/missions/{synthetic_key}/airborne")
    assert _get(base_url, "/brief/current")[1]["airborne"] is True

    assert _post(base_url, f"/missions/{synthetic_key}/start")[0] == 200
    assert _get(base_url, "/brief/current")[1]["airborne"] is False


def test_start_with_rebuild_clears_the_stored_mission_and_is_404(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    """`--rebuild` fires on the start call: the old reading is
    cleared, the answer is `404`, and the follow-up `PUT` re-reads the
    mission -- the clear does not repeat on that `PUT`."""
    old_dir = tmp_path / "readings" / synthetic_key
    old_dir.mkdir(parents=True)
    (old_dir / "understanding.json").write_text("{}")
    (old_dir / "route.json").write_text('{"route": [], "start_kind": "hot"}')

    servers = _running_server(
        tmp_path,
        fake_world_model_server,
        "happy-model",
        fake_ollama_server,
        rebuild=True,
    )
    base_url, _, manager = next(servers)
    try:
        status, _body = _post(base_url, f"/missions/{synthetic_key}/start")
        assert status == 404
        assert not (old_dir / "understanding.json").exists()
        assert manager.current_key() is None

        status, body = _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
        assert status == 200
        assert body["start_kind"] == "cold"
        assert manager.current_key() == synthetic_key
    finally:
        servers.close()


def test_nav_recompute_before_any_route_is_404(
    running_server: tuple[str, ReadingStore, RunManager], synthetic_key: str
) -> None:
    base_url, _, _ = running_server
    status, body = _post_json(base_url, f"/missions/{synthetic_key}/nav-recompute", [])
    assert status == 404
    assert "no stored route" in body["error"]


def test_nav_recompute_before_full_run_is_404(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    """A route-only `PUT` has no theatre known yet -- `understanding.json`
    (the full run's own result) is what tags `theatre`."""
    base_url, _, _ = running_server
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)

    status, body = _post_json(base_url, f"/missions/{synthetic_key}/nav-recompute", [])
    assert status == 404
    assert "no theatre known" in body["error"]


def test_nav_recompute_invalid_key_format_is_400(
    running_server: tuple[str, ReadingStore, RunManager],
) -> None:
    base_url, _, _ = running_server
    status, _ = _post_json(base_url, "/missions/not-hex/nav-recompute", [])
    assert status == 400


@pytest.fixture
def test_theatre_projected(monkeypatch: pytest.MonkeyPatch) -> None:
    """MGRS <-> position is converted in-process by `dcs_coords`, which
    needs a registered projection; the synthetic
    mission's `TestTheatre` borrows Syria's for these tests."""
    from dcs_coords.projections import THEATRE_PROJECTIONS

    monkeypatch.setitem(
        THEATRE_PROJECTIONS, "TestTheatre", THEATRE_PROJECTIONS["Syria"]
    )


@pytest.mark.usefixtures("test_theatre_projected")
def test_nav_recompute_after_full_run_returns_rows(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    base_url, _, _ = running_server
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
    _post(base_url, f"/readings/{synthetic_key}/full")
    _wait_for_terminal_state(base_url, synthetic_key)

    status, rows = _post_json(
        base_url,
        f"/missions/{synthetic_key}/nav-recompute",
        [{"place_name": "Custom", "mgrs": "36S YD 70000 80000"}],
    )

    assert status == 200
    assert isinstance(rows, list)
    assert rows[0]["index"] == 0
    assert rows[1]["index"] == 1
    assert rows[1]["place_name"] == "Custom"
    assert rows[1]["mgrs"] == "36S YD 70000 80000"
    assert rows[1]["error"] is None
    assert isinstance(rows[1]["true_bearing_deg"], (int, float))
    assert isinstance(rows[1]["distance_m"], (int, float))


def test_nav_recompute_rejects_non_list_body(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    base_url, _, _ = running_server
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
    _post(base_url, f"/readings/{synthetic_key}/full")
    _wait_for_terminal_state(base_url, synthetic_key)

    status, body = _post_json(
        base_url, f"/missions/{synthetic_key}/nav-recompute", {"not": "a list"}
    )
    assert status == 400
    assert "error" in body


def test_nav_recompute_rejects_an_oversized_waypoint_array(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    """A waypoint array above `_MAX_NAV_EDIT_WAYPOINTS` is
    rejected with `400` before `recompute_nav_table` ever makes a
    per-row world-model call."""
    base_url, _, _ = running_server
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
    _post(base_url, f"/readings/{synthetic_key}/full")
    _wait_for_terminal_state(base_url, synthetic_key)

    oversized = [{"place_name": None, "mgrs": None}] * (_MAX_NAV_EDIT_WAYPOINTS + 1)
    status, body = _post_json(
        base_url, f"/missions/{synthetic_key}/nav-recompute", oversized
    )
    assert status == 400
    assert "error" in body


@pytest.mark.usefixtures("test_theatre_projected")
def test_nav_recompute_asks_world_model_for_no_coordinates(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    """WP0's MGRS (and every row's) is converted in-process by
    `dcs_coords` -- a recompute with no rows to name makes no world-model
    call at all."""
    from conftest import _WorldModelHandler

    base_url, _, _ = running_server
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
    _post(base_url, f"/readings/{synthetic_key}/full")
    _wait_for_terminal_state(base_url, synthetic_key)

    count_before = _WorldModelHandler.describe_position_count
    status, rows = _post_json(base_url, f"/missions/{synthetic_key}/nav-recompute", [])
    assert status == 200
    assert rows[0]["mgrs"] is not None
    assert _WorldModelHandler.describe_position_count == count_before


def test_brief_current_lists_no_images_for_the_default_fixture(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    """The default synthetic fixture's own side (`"blue"`) has no
    briefing images (only `"R"` carries one when `include_briefing_
    images=True` -- `test_filter.test_briefing_images_scoped_to_own_
    side` covers that own-side resolution directly); end to end, `PUT`
    stores an empty `images.json` for it, not an error."""
    base_url, _, _ = running_server
    _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
    _post(base_url, f"/readings/{synthetic_key}/full")
    _wait_for_terminal_state(base_url, synthetic_key)

    status, body = _get(base_url, "/brief/current")
    assert status == 200
    assert body["images"] == []


def test_brief_image_serves_png_bytes_and_404s_out_of_range(
    running_server: tuple[str, ReadingStore, RunManager], tmp_path: Path
) -> None:
    """Exercises `GET /brief/{key}/images/{n}.png` directly against a
    stored `images.json` + a `.miz` that actually carries the matching
    `l10n/DEFAULT/<filename>` zip member -- independent of which side
    `PUT`'s own ownship resolution would pick (covered separately)."""
    from miz.mission_key import mission_key

    miz_path = write_synthetic_miz(
        tmp_path / "with_images.miz", include_briefing_images=True
    )
    miz_bytes = miz_path.read_bytes()
    with io.BytesIO(miz_bytes) as buffer:
        key = mission_key(buffer)

    base_url, store, _ = running_server
    _put(base_url, f"/missions/{key}", miz_bytes)
    store.save_images(key, (BRIEFING_IMAGE_FILENAME,))

    with urllib.request.urlopen(f"{base_url}/brief/{key}/images/0.png") as response:
        assert response.status == 200
        assert response.headers["Content-Type"] == "image/png"
        assert response.read().startswith(b"\x89PNG")

    image_status, image_body = _get(base_url, f"/brief/{key}/images/9.png")
    assert image_status == 404
    assert "out of range" in image_body["error"]


def test_brief_image_unknown_key_is_404(
    running_server: tuple[str, ReadingStore, RunManager],
) -> None:
    base_url, _, _ = running_server
    status, _body = _get(base_url, f"/brief/{'a' * 64}/images/0.png")
    assert status == 404


def _rebuild_miz_with_image_member(source: Path, dest: Path, image_data: bytes) -> None:
    """Copy every member of `source` to `dest`, replacing the briefing
    image member (`l10n/DEFAULT/<BRIEFING_IMAGE_FILENAME>`) with
    `image_data`, compressed so an oversized replacement still uploads
    as a small body."""
    image_member = f"l10n/DEFAULT/{BRIEFING_IMAGE_FILENAME}"
    with zipfile.ZipFile(source) as archive:
        members = {
            name: archive.read(name)
            for name in archive.namelist()
            if name != image_member
        }
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
        archive.writestr(image_member, image_data)


def test_brief_image_oversized_member_is_404_not_a_crash(
    running_server: tuple[str, ReadingStore, RunManager], tmp_path: Path
) -> None:
    """An oversized briefing-image zip member (over
    `miz.reader.MAX_IMAGE_MEMBER_BYTES`) must `404` like a missing
    image -- never decompress unbounded, never escape as a raw
    exception."""
    from miz.reader import MAX_IMAGE_MEMBER_BYTES

    original = write_synthetic_miz(
        tmp_path / "with_images.miz", include_briefing_images=True
    )
    rebuilt = tmp_path / "oversized_image.miz"
    _rebuild_miz_with_image_member(
        original, rebuilt, b"\x89" * (MAX_IMAGE_MEMBER_BYTES + 1)
    )
    miz_bytes = rebuilt.read_bytes()
    with io.BytesIO(miz_bytes) as buffer:
        key = mission_key(buffer)

    base_url, store, _ = running_server
    _put(base_url, f"/missions/{key}", miz_bytes)
    store.save_images(key, (BRIEFING_IMAGE_FILENAME,))

    status, body = _get(base_url, f"/brief/{key}/images/0.png")
    assert status == 404
    assert "could not read image" in body["error"]


def test_brief_image_unsupported_compression_method_is_404_not_a_crash(
    running_server: tuple[str, ReadingStore, RunManager], tmp_path: Path
) -> None:
    """A briefing-image entry whose compression-method byte is
    patched to an unsupported value opens and lists cleanly, and only
    raises `NotImplementedError` once `ZipFile.open(...).read(...)`
    actually tries to decompress it -- the widened `except` in
    `_handle_get_brief_image` must turn that into a `404`, never a raw
    exception reaching the request handler."""
    miz_path = write_synthetic_miz(
        tmp_path / "with_images.miz", include_briefing_images=True
    )
    miz_bytes = bytearray(miz_path.read_bytes())
    image_member = f"l10n/DEFAULT/{BRIEFING_IMAGE_FILENAME}".encode()
    lfh_off = 0
    while True:
        lfh_off = miz_bytes.index(b"PK\x03\x04", lfh_off)
        name_len = struct.unpack_from("<H", miz_bytes, lfh_off + 26)[0]
        name = bytes(miz_bytes[lfh_off + 30 : lfh_off + 30 + name_len])
        if name == image_member:
            miz_bytes[lfh_off + 8 : lfh_off + 10] = (99).to_bytes(2, "little")
            break
        lfh_off += 4
    cdh_off = 0
    while True:
        cdh_off = miz_bytes.index(b"PK\x01\x02", cdh_off)
        name_len = struct.unpack_from("<H", miz_bytes, cdh_off + 28)[0]
        name = bytes(miz_bytes[cdh_off + 46 : cdh_off + 46 + name_len])
        if name == image_member:
            miz_bytes[cdh_off + 10 : cdh_off + 12] = (99).to_bytes(2, "little")
            break
        cdh_off += 4
    miz_bytes = bytes(miz_bytes)
    with io.BytesIO(miz_bytes) as buffer:
        key = mission_key(buffer)

    base_url, store, _ = running_server
    _put(base_url, f"/missions/{key}", miz_bytes)
    store.save_images(key, (BRIEFING_IMAGE_FILENAME,))

    status, body = _get(base_url, f"/brief/{key}/images/0.png")
    assert status == 404
    assert "could not read image" in body["error"]


def test_static_index_html_is_served_at_root(
    running_server: tuple[str, ReadingStore, RunManager],
) -> None:
    base_url, _, _ = running_server
    with urllib.request.urlopen(f"{base_url}/") as response:
        assert response.status == 200
        assert response.headers["Content-Type"].startswith("text/html")
        assert b"Pilot brief" in response.read()


def test_static_path_traversal_is_forbidden(
    running_server: tuple[str, ReadingStore, RunManager],
) -> None:
    base_url, _, _ = running_server
    status, _body = _get(base_url, "/../../etc/passwd")
    assert status == 403


def test_put_with_rebuild_clears_the_old_reading_once(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    """`--rebuild`: the first `PUT` of a key in this
    process deletes the old stored reading and re-reads the route; a
    second `PUT` of the same key stays idempotent."""
    old_dir = tmp_path / "readings" / synthetic_key
    old_dir.mkdir(parents=True)
    (old_dir / "understanding.json").write_text("{}")
    (old_dir / "route.json").write_text('{"route": [], "start_kind": "hot"}')

    servers = _running_server(
        tmp_path,
        fake_world_model_server,
        "happy-model",
        fake_ollama_server,
        rebuild=True,
    )
    base_url, store, _ = next(servers)
    try:
        status, body = _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
        assert status == 200
        assert body["start_kind"] == "cold"
        assert not (old_dir / "understanding.json").exists()
        first_mtime = store.miz_path(synthetic_key).stat().st_mtime_ns

        _put(base_url, f"/missions/{synthetic_key}", synthetic_miz_bytes)
        assert store.miz_path(synthetic_key).stat().st_mtime_ns == first_mtime
    finally:
        servers.close()


# -- send-waypoints -----------------------------------------------------------


@pytest.fixture
def fake_body_layer() -> Iterator[tuple[str, list[tuple[str, Any]]]]:
    """A stand-in for body-layer's waypoint API: records each request,
    answers like the real one."""
    requests: list[tuple[str, Any]] = []

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, body: object) -> None:
            payload = json.dumps(body).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_DELETE(self) -> None:
            requests.append(("DELETE", None))
            self._reply({"ok": True, "count": 0})

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            batch = json.loads(self.rfile.read(length))
            requests.append(("POST", batch))
            self._reply({"ok": True, "count": len(batch)})

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _closed_port_url() -> str:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{sock.getsockname()[1]}"


def _server_with_body_layer(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    body_layer_url: str | None,
) -> Iterator[tuple[str, ReadingStore, RunManager]]:
    return _running_server(
        tmp_path,
        fake_world_model_server,
        "happy-model",
        fake_ollama_server,
        body_layer_url=body_layer_url,
    )


def _ready_mission(base_url: str, miz: bytes, key: str) -> None:
    _put(base_url, f"/missions/{key}", miz)
    _post(base_url, f"/readings/{key}/full")
    _wait_for_terminal_state(base_url, key)


def test_send_waypoints_without_body_layer_url_is_503(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    base_url, _, _ = running_server
    _ready_mission(base_url, synthetic_miz_bytes, synthetic_key)
    status, body = _post_json(base_url, f"/missions/{synthetic_key}/send-waypoints", [])
    assert status == 503
    assert "--body-layer-url" in body["error"]


def test_send_waypoints_sends_resolved_rows(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    fake_body_layer: tuple[str, list[tuple[str, Any]]],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    body_layer_url, received = fake_body_layer
    servers = _server_with_body_layer(
        tmp_path, fake_world_model_server, fake_ollama_server, body_layer_url
    )
    base_url, store, _ = next(servers)
    try:
        _ready_mission(base_url, synthetic_miz_bytes, synthetic_key)
        status, body = _post_json(
            base_url,
            f"/missions/{synthetic_key}/send-waypoints",
            # WP0 only: the synthetic theatre has no MGRS projection, so an
            # MGRS row cannot resolve here (row mapping is covered in
            # test_waypoint_sender.py).
            [],
        )
        assert status == 200
        assert body == {"ok": True, "count": 1}
        assert [method for method, _ in received] == ["DELETE", "POST"]
        batch = received[1][1]
        route = store.load_route(synthetic_key)
        assert route is not None
        wp0 = route["route"][0]
        assert (batch[0]["x"], batch[0]["z"]) == (wp0["x"], wp0["y"])
        assert batch[0]["notes"] is None
    finally:
        servers.close()


def test_send_waypoints_unresolved_row_is_400_nothing_sent(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    fake_body_layer: tuple[str, list[tuple[str, Any]]],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    body_layer_url, received = fake_body_layer
    servers = _server_with_body_layer(
        tmp_path, fake_world_model_server, fake_ollama_server, body_layer_url
    )
    base_url, _, _ = next(servers)
    try:
        _ready_mission(base_url, synthetic_miz_bytes, synthetic_key)
        status, body = _post_json(
            base_url,
            f"/missions/{synthetic_key}/send-waypoints",
            [{"place_name": "Bad", "mgrs": "INVALID"}],
        )
        assert status == 400
        assert "waypoint 1 is not resolved" in body["error"]
        assert received == []
    finally:
        servers.close()


def test_send_waypoints_body_layer_down_is_502(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    servers = _server_with_body_layer(
        tmp_path, fake_world_model_server, fake_ollama_server, _closed_port_url()
    )
    base_url, _, _ = next(servers)
    try:
        _ready_mission(base_url, synthetic_miz_bytes, synthetic_key)
        status, body = _post_json(
            base_url, f"/missions/{synthetic_key}/send-waypoints", []
        )
        assert status == 502
        assert "body-layer unreachable" in body["error"]
    finally:
        servers.close()


# -- draw-route ---------------------------------------------------------------


@pytest.fixture
def fake_chart_viewer() -> Iterator[tuple[str, list[tuple[str, Any]], list[int]]]:
    """A stand-in for the chart viewer's HQ-sheet API: records each
    `(path, body)`; `marks_status[0]` sets the marks route's answer."""
    requests: list[tuple[str, Any]] = []
    marks_status = [200]

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, status: int, body: object) -> None:
            payload = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length)) if length else None
            requests.append((self.path, body))
            if self.path.endswith("/sheets"):
                self._reply(201, {"sheet_id": "s1", "state": "draft", "fit": {}})
            elif self.path.endswith("/marks"):
                if marks_status[0] == 200:
                    self._reply(200, {"marks_total": 1})
                else:
                    self._reply(
                        marks_status[0],
                        {"error": "invalid_mark", "reason": "off_chart"},
                    )
            else:
                self._reply(200, {"state": "published"})

        def do_DELETE(self) -> None:
            requests.append((self.path, "DELETE"))
            self._reply(200, {"deleted": True})

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/", requests, marks_status
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _server_with_chart_viewer(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    chart_viewer_url: str | None,
) -> Iterator[tuple[str, ReadingStore, RunManager]]:
    return _running_server(
        tmp_path,
        fake_world_model_server,
        "happy-model",
        fake_ollama_server,
        chart_viewer_url=chart_viewer_url,
    )


def test_draw_route_without_chart_viewer_url_is_503(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    base_url, _, _ = running_server
    _ready_mission(base_url, synthetic_miz_bytes, synthetic_key)
    status, body = _post_json(base_url, f"/missions/{synthetic_key}/draw-route", [])
    assert status == 503
    assert "--chart-viewer-url" in body["error"]


def test_draw_route_publishes_fpl_sheet_for_the_mission(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    fake_chart_viewer: tuple[str, list[tuple[str, Any]], list[int]],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    viewer_url, received, _ = fake_chart_viewer
    servers = _server_with_chart_viewer(
        tmp_path, fake_world_model_server, fake_ollama_server, viewer_url
    )
    base_url, store, _ = next(servers)
    try:
        _ready_mission(base_url, synthetic_miz_bytes, synthetic_key)
        # WP0 only: the synthetic theatre has no MGRS projection, so an
        # MGRS row cannot resolve here (marks are covered in
        # test_chart_route_sender.py).
        status, body = _post_json(base_url, f"/missions/{synthetic_key}/draw-route", [])
        assert status == 200
        assert body == {"ok": True, "count": 1, "sheet_id": "s1"}
        assert [path for path, _ in received] == [
            f"/api/v1/missions/{synthetic_key[:12]}/sheets",
            "/api/v1/sheets/s1/marks",
            "/api/v1/sheets/s1/publish",
        ]
        assert received[0][1]["name"] == "FPL"
        assert received[0][1]["terrain"]
        route = store.load_route(synthetic_key)
        assert route is not None
        wp0 = route["route"][0]
        circle, label = received[1][1]["marks"]
        assert circle["at"] == [wp0["x"], wp0["y"]]
        assert label["text"] == "WP0"
    finally:
        servers.close()


def test_draw_route_unresolved_row_is_400_nothing_drawn(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    fake_chart_viewer: tuple[str, list[tuple[str, Any]], list[int]],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    viewer_url, received, _ = fake_chart_viewer
    servers = _server_with_chart_viewer(
        tmp_path, fake_world_model_server, fake_ollama_server, viewer_url
    )
    base_url, _, _ = next(servers)
    try:
        _ready_mission(base_url, synthetic_miz_bytes, synthetic_key)
        status, body = _post_json(
            base_url,
            f"/missions/{synthetic_key}/draw-route",
            [{"place_name": "Bad", "mgrs": "INVALID"}],
        )
        assert status == 400
        assert "waypoint 1 is not resolved" in body["error"]
        assert received == []
    finally:
        servers.close()


def test_draw_route_viewer_refusal_is_502_with_its_reason(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    fake_chart_viewer: tuple[str, list[tuple[str, Any]], list[int]],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    viewer_url, received, marks_status = fake_chart_viewer
    marks_status[0] = 422
    servers = _server_with_chart_viewer(
        tmp_path, fake_world_model_server, fake_ollama_server, viewer_url
    )
    base_url, _, _ = next(servers)
    try:
        _ready_mission(base_url, synthetic_miz_bytes, synthetic_key)
        status, body = _post_json(base_url, f"/missions/{synthetic_key}/draw-route", [])
        assert status == 502
        assert "off_chart" in body["error"]
        assert ("/api/v1/sheets/s1", "DELETE") in received
    finally:
        servers.close()


# -- draw-allied --------------------------------------------------------------


def _plant_allied_facts(
    store: ReadingStore, key: str, side: str | None, flights: Any, ground: Any
) -> None:
    """Rewrites the stored reading's briefing facts with crafted allied
    content: the synthetic mission has no own-side flights or ground."""
    path = store._key_dir(key) / "understanding.json"
    understanding = json.loads(path.read_text(encoding="utf-8"))
    facts = understanding["briefing_facts"]["value"]
    facts["side"] = side
    facts["friendly_flights"] = flights
    facts["friendly_ground"] = ground
    path.write_text(json.dumps(understanding), encoding="utf-8")


_ALLIED_FLIGHTS = [
    {
        "callsign": "Dodge11",
        "relevant": True,
        "waypoints": [{"x": 1.0, "y": 2.0}, {"x": 3.0, "y": 4.0}],
    },
    {"callsign": "Ford21", "relevant": False, "waypoints": [{"x": 1.0, "y": 2.0}]},
]
_ALLIED_GROUND = [{"unit_type": "BTR-82A", "relevant": True, "x": 5.0, "y": 6.0}]


def test_draw_allied_without_chart_viewer_url_is_503(
    running_server: tuple[str, ReadingStore, RunManager],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    base_url, _, _ = running_server
    _ready_mission(base_url, synthetic_miz_bytes, synthetic_key)
    status, body = _post_json(base_url, f"/missions/{synthetic_key}/draw-allied", None)
    assert status == 503
    assert "--chart-viewer-url" in body["error"]


@pytest.mark.parametrize(("side", "color"), [("blue", "blue"), ("neutrals", "black")])
def test_draw_allied_publishes_both_layers_in_coalition_colour(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    fake_chart_viewer: tuple[str, list[tuple[str, Any]], list[int]],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
    side: str,
    color: str,
) -> None:
    viewer_url, received, _ = fake_chart_viewer
    servers = _server_with_chart_viewer(
        tmp_path, fake_world_model_server, fake_ollama_server, viewer_url
    )
    base_url, store, _ = next(servers)
    try:
        _ready_mission(base_url, synthetic_miz_bytes, synthetic_key)
        _plant_allied_facts(store, synthetic_key, side, _ALLIED_FLIGHTS, _ALLIED_GROUND)
        status, body = _post_json(
            base_url, f"/missions/{synthetic_key}/draw-allied", None
        )
        assert status == 200
        assert body == {"ok": True, "flights": 1, "ground": 1}
        creates = [b for path, b in received if path.endswith("/sheets")]
        assert [c["name"] for c in creates] == ["allied flights", "allied ground"]
        marks = [b["marks"] for path, b in received if path.endswith("/marks")]
        assert marks[0][0]["points"] == [[1.0, 2.0], [3.0, 4.0]]
        assert marks[1][0]["at"] == [5.0, 6.0]
        assert marks[1][0]["radius_m"] == 1000.0
        assert {m["color"] for batch in marks for m in batch} == {color}
        assert sum(path.endswith("/publish") for path, _ in received) == 2
    finally:
        servers.close()


def test_draw_allied_skips_an_empty_layer(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    fake_chart_viewer: tuple[str, list[tuple[str, Any]], list[int]],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    viewer_url, received, _ = fake_chart_viewer
    servers = _server_with_chart_viewer(
        tmp_path, fake_world_model_server, fake_ollama_server, viewer_url
    )
    base_url, store, _ = next(servers)
    try:
        _ready_mission(base_url, synthetic_miz_bytes, synthetic_key)
        _plant_allied_facts(store, synthetic_key, "red", [], _ALLIED_GROUND)
        status, body = _post_json(
            base_url, f"/missions/{synthetic_key}/draw-allied", None
        )
        assert status == 200
        assert body == {"ok": True, "flights": 0, "ground": 1}
        creates = [b for path, b in received if path.endswith("/sheets")]
        assert [c["name"] for c in creates] == ["allied ground"]
    finally:
        servers.close()


def test_draw_allied_with_nothing_listed_is_409_nothing_sent(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    fake_chart_viewer: tuple[str, list[tuple[str, Any]], list[int]],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    viewer_url, received, _ = fake_chart_viewer
    servers = _server_with_chart_viewer(
        tmp_path, fake_world_model_server, fake_ollama_server, viewer_url
    )
    base_url, store, _ = next(servers)
    try:
        _ready_mission(base_url, synthetic_miz_bytes, synthetic_key)
        _plant_allied_facts(store, synthetic_key, "blue", _ALLIED_FLIGHTS[1:], [])
        status, body = _post_json(
            base_url, f"/missions/{synthetic_key}/draw-allied", None
        )
        assert status == 409
        assert "nothing to draw" in body["error"]
        assert received == []
    finally:
        servers.close()


def test_draw_allied_viewer_refusal_is_502_with_its_reason(
    tmp_path: Path,
    fake_world_model_server: str,
    fake_ollama_server: str,
    fake_chart_viewer: tuple[str, list[tuple[str, Any]], list[int]],
    synthetic_miz_bytes: bytes,
    synthetic_key: str,
) -> None:
    viewer_url, _, marks_status = fake_chart_viewer
    marks_status[0] = 422
    servers = _server_with_chart_viewer(
        tmp_path, fake_world_model_server, fake_ollama_server, viewer_url
    )
    base_url, store, _ = next(servers)
    try:
        _ready_mission(base_url, synthetic_miz_bytes, synthetic_key)
        _plant_allied_facts(
            store, synthetic_key, "blue", _ALLIED_FLIGHTS, _ALLIED_GROUND
        )
        status, body = _post_json(
            base_url, f"/missions/{synthetic_key}/draw-allied", None
        )
        assert status == 502
        assert "off_chart" in body["error"]
    finally:
        servers.close()
