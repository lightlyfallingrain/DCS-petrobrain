"""BL-B12 Stage 1: the brief page's questions box -- `service.areas` against
a synthetic mission placed in a real theatre, then the `edits/areas` and
`airborne` routes end to end. DCS World video game add-on; the areas are
simulated mission ground."""

from __future__ import annotations

import io
import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fixtures.synthetic_mission import write_synthetic_miz

from coords import position_to_mgrs, position_to_snail
from runtime.route_read import read_route
from service.areas import AreasInputError, FreeTextRead, compile_areas, drawn_rows
from service.runs import RunManager, _free_text_reason
from service.server import MissionInterpreterServer
from service.store import ReadingStore
from synth.ollama_client import OllamaUnavailableError

THEATRE = "Syria"
_KEY = "c" * 64


@pytest.fixture
def miz(tmp_path: Path) -> Path:
    return write_synthetic_miz(tmp_path / "m.miz", theatre=THEATRE)


def _mgrs(x: float, z: float) -> str:
    ref = position_to_mgrs(THEATRE, x, z)
    assert ref is not None
    return ref


def _snail(x: float, z: float) -> str:
    ref = position_to_snail(THEATRE, x, z)
    assert ref is not None
    return ref


# The fixture's route is within 30 m of (10, 20). A line 5 km east of it,
# running south to north: the route (west of it) is on its left.
LINE = f"line({_mgrs(-20_000, 5_000)}, {_mgrs(20_000, 5_000)})"


def test_frontline_friendly_side_from_the_route(miz: Path) -> None:
    out = compile_areas(miz, {"boxes": {"frontline": LINE}})
    assert out["refusals"] == []
    (front,) = out["picture"]["frontlines"]
    assert front["friendly_side"] == "left" and len(front["points"]) == 2
    assert out["side_unknown"] is False


def test_side_override_and_unknown_side(miz: Path) -> None:
    far = f"line({_mgrs(50_000, 50_000)}, {_mgrs(60_000, 50_000)})"
    out = compile_areas(miz, {"boxes": {"frontline": far}})
    assert out["side_unknown"] is True
    out = compile_areas(miz, {"boxes": {"frontline": far}, "frontline_side": "right"})
    assert out["picture"]["frontlines"][0]["friendly_side"] == "right"


def test_snail_squares_short_and_full_and_known_enemy_point(miz: Path) -> None:
    full = _snail(3_000, 3_000)  # depth 4, in WP0's zone and square
    short = " ".join(full.split()[1:])
    depth2 = short.rsplit("-", 2)[0]
    out = compile_areas(
        miz,
        {
            "boxes": {
                "enemy": f"{short}\narea({depth2}, {full})",
                "known_enemy": _mgrs(4_000, 4_000),
                "neutral": "nonsense",
            }
        },
    )
    kinds = [a["kind"] for a in out["picture"]["areas"]]
    assert kinds == ["enemy", "enemy", "enemy", "known_enemy"]
    assert [r["text"] for r in out["refusals"]] == ["nonsense"]


def test_short_reference_takes_wp0_zone_and_square(miz: Path) -> None:
    # WP0 is in 36S; a short snail meant for another zone does not resolve.
    other = " ".join(_snail(30_000, 30_000).split()[1:])
    out = compile_areas(miz, {"boxes": {"enemy": other}})
    assert out["picture"]["areas"] == [] and len(out["refusals"]) == 1


def test_malformed_document_raises(miz: Path) -> None:
    for doc in (
        [],
        {"boxes": {"bogus": "x"}},
        {"boxes": {"enemy": 3}},
        {"drawn_areas": {"0xff0000ff": "maybe"}},
        {"drawn_lines": {"0": "yes"}},
        {"frontline_side": "up"},
        {"free_text": "x" * 5000},
    ):
        with pytest.raises(AreasInputError):
            compile_areas(miz, doc)


def test_compile_alone_does_not_read_the_free_text(miz: Path) -> None:
    # The model reads it before compile (Stage 3); without a reading the
    # text is stored and counts for nothing.
    out = compile_areas(miz, {"free_text": "CU 5 is friendly"})
    assert out["input"]["free_text"] == "CU 5 is friendly"
    assert out["picture"] == {"frontlines": [], "areas": []}
    assert out["free_text_read"]["status"] == "empty"


def test_model_entries_go_through_the_same_parser(miz: Path) -> None:
    square = _snail(10, 20)
    read = FreeTextRead(
        "read",
        {"enemy": [square], "neutral": ["polygon(nonsense)"]},
        [{"box": "friendly", "text": "CU 9", "reason": "not in your text: CU 9"}],
    )
    out = compile_areas(miz, {"free_text": "whatever"}, read)
    (area,) = out["picture"]["areas"]
    assert area["kind"] == "enemy" and area["text"].startswith("from your text:")
    text_read = out["free_text_read"]
    assert text_read["entries"] == [{"box": "enemy", "text": square}]
    # The model's own refusal and the parser's refusal are both listed.
    assert [r["box"] for r in text_read["refusals"]] == ["friendly", "neutral"]
    assert out["refusals"] == []  # the typed boxes' list is untouched


def test_a_model_that_did_not_answer_counts_nothing(miz: Path) -> None:
    read = FreeTextRead("not_read", {}, [], reason="the model is not running")
    out = compile_areas(miz, {"boxes": {"frontline": LINE}, "free_text": "x"}, read)
    assert len(out["picture"]["frontlines"]) == 1
    assert out["picture"]["areas"] == []
    assert out["free_text_read"]["reason"] == "the model is not running"


def test_an_over_long_box_from_the_model_lists_nothing_as_read(miz: Path) -> None:
    # 20 entries x 400 chars fits the model's bounds but not one box.
    square = _snail(10, 20)
    entries = [square + " " + "x" * 380 for _ in range(20)]
    read = FreeTextRead("read", {"enemy": entries}, [])
    out = compile_areas(miz, {"free_text": "whatever"}, read)
    text_read = out["free_text_read"]
    assert text_read["entries"] == []
    assert [r["reason"] for r in text_read["refusals"]] == [
        "longer than 4000 characters"
    ]
    assert out["picture"]["areas"] == []


def test_a_model_timeout_is_not_said_as_not_running() -> None:
    def _unavailable(cause: BaseException) -> OllamaUnavailableError:
        try:
            raise OllamaUnavailableError("x") from cause
        except OllamaUnavailableError as exc:
            return exc

    assert _free_text_reason(_unavailable(TimeoutError())).startswith(
        "the model took too long"
    )
    connect_timeout = urllib.error.URLError(TimeoutError())
    assert _free_text_reason(_unavailable(connect_timeout)).startswith(
        "the model took too long"
    )
    refused = urllib.error.URLError(ConnectionRefusedError())
    assert _free_text_reason(_unavailable(refused)) == "the model is not running"


def test_drawn_rows_empty_without_drawings(miz: Path) -> None:
    assert drawn_rows(miz) == {"drawn_areas": [], "drawn_lines": []}


# -- HTTP -----------------------------------------------------------------


@pytest.fixture
def server(tmp_path: Path, miz: Path) -> Iterator[str]:
    store = ReadingStore(tmp_path / "readings")
    store.save_miz(_KEY, miz.read_bytes())
    store.save_route(_KEY, read_route(miz))
    manager = RunManager(
        store,
        world_model_url="http://127.0.0.1:9",
        ollama_model="unused",
        ollama_url="http://127.0.0.1:9",
        console_output=io.StringIO(),
    )
    with MissionInterpreterServer(store, manager, host="127.0.0.1", port=0) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{srv.port}"


def _call(base: str, method: str, path: str, body: Any = None) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(f"{base}{path}", data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_send_stores_compiled_document_and_get_since(server: str) -> None:
    status, body = _call(
        server, "PUT", f"/missions/{_KEY}/edits/areas", {"boxes": {"frontline": LINE}}
    )
    assert status == 200 and body["revision"] == 1
    assert body["edits"]["picture"]["frontlines"][0]["friendly_side"] == "left"
    status, body = _call(server, "GET", f"/missions/{_KEY}/edits/areas")
    assert (
        body["revision"] == 1 and body["edits"]["input"]["boxes"]["frontline"] == LINE
    )
    status, body = _call(server, "GET", f"/missions/{_KEY}/edits/areas?since=1")
    assert body == {"revision": 1}


def test_bad_document_is_400(server: str) -> None:
    status, _ = _call(
        server, "PUT", f"/missions/{_KEY}/edits/areas", {"boxes": {"x": "y"}}
    )
    assert status == 400


def test_send_refused_once_airborne_and_reopened_by_mission_start(
    server: str, miz: Path
) -> None:
    assert _call(server, "POST", f"/missions/{_KEY}/airborne")[0] == 200
    status, body = _call(server, "PUT", f"/missions/{_KEY}/edits/areas", {"boxes": {}})
    assert status == 409 and "ground" in body["error"]
    assert _call(server, "DELETE", f"/missions/{_KEY}/edits/areas")[0] == 409
    request = urllib.request.Request(
        f"{server}/missions/{_KEY}", data=miz.read_bytes(), method="PUT"
    )
    with urllib.request.urlopen(request) as response:
        assert response.status == 200
    assert (
        _call(server, "PUT", f"/missions/{_KEY}/edits/areas", {"boxes": {}})[0] == 200
    )


def test_draw_areas_needs_a_viewer_and_a_reading(server: str, tmp_path: Path) -> None:
    status, body = _call(server, "POST", f"/missions/{_KEY}/draw-areas")
    assert status == 503 and "chart viewer" in body["error"]


def test_airborne_for_an_unknown_key_is_not_remembered(server: str) -> None:
    other = "d" * 64
    assert _call(server, "POST", f"/missions/{other}/airborne")[0] == 200
    # Our own mission is unaffected, and nothing was recorded for `other`:
    # marking our key afterwards is what locks it.
    assert (
        _call(server, "PUT", f"/missions/{_KEY}/edits/areas", {"boxes": {}})[0] == 200
    )


def test_send_with_free_text_and_no_model_still_counts_the_boxes(server: str) -> None:
    doc = {"boxes": {"frontline": LINE}, "free_text": "CU 5 is friendly"}
    status, body = _call(server, "PUT", f"/missions/{_KEY}/edits/areas", doc)
    assert status == 200
    assert body["edits"]["free_text_read"]["status"] == "not_read"
    assert body["edits"]["free_text_read"]["reason"] == "the model is not running"
    assert len(body["edits"]["picture"]["frontlines"]) == 1


def test_a_resend_with_the_same_text_does_not_ask_the_model_again(
    server: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    square = _snail(10, 20)
    asked: list[str] = []

    def fake_read(self: RunManager, text: str) -> FreeTextRead:
        asked.append(text)
        return FreeTextRead("read", {"enemy": [square]}, [])

    monkeypatch.setattr(RunManager, "read_free_text", fake_read)
    doc = {"free_text": f"{square} has enemy units"}
    for _ in range(2):
        status, body = _call(server, "PUT", f"/missions/{_KEY}/edits/areas", doc)
        assert status == 200
        assert body["edits"]["free_text_read"]["entries"] == [
            {"box": "enemy", "text": square}
        ]
    assert len(asked) == 1
    doc["free_text"] = f"{square} is enemy ground"
    _call(server, "PUT", f"/missions/{_KEY}/edits/areas", doc)
    assert len(asked) == 2


def test_lift_off_while_the_model_reads_refuses_the_send(
    server: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def read_then_lift_off(self: RunManager, text: str) -> FreeTextRead:
        assert _call(server, "POST", f"/missions/{_KEY}/airborne")[0] == 200
        return FreeTextRead("read", {}, [])

    monkeypatch.setattr(RunManager, "read_free_text", read_then_lift_off)
    status, body = _call(
        server, "PUT", f"/missions/{_KEY}/edits/areas", {"free_text": "CU 5 is enemy"}
    )
    assert status == 409 and "ground" in body["error"]
    assert _call(server, "GET", f"/missions/{_KEY}/edits/areas")[1]["revision"] == 0
