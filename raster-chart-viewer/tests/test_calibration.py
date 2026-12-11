"""The paper-sheet calibration store and its routes (plan "Stage 2,
revised (U10/U11)", Stage 2.2): `GET /api/v1/calibration/<terrain>/<tier>`
and `PUT .../results`. Schema, non-finite numbers, caps, atomic persist and
the stale-revision refusals. Synthetic charts only -- a DCS World video
game add-on, nothing real-world."""

from __future__ import annotations

import copy
import json
import threading
import urllib.error
import urllib.request
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fixtures.fake_terrain_trees import build_single_zip_terrain, full_sheet_entries
from fixtures.synthetic_dds import build_multi_mip_dds

from raster_chart_viewer import calibration as cal
from raster_chart_viewer.cache import TileCache
from raster_chart_viewer.calibration import (
    CalibrationError,
    CalibrationStore,
    chart_fingerprint,
    parse_results,
)
from raster_chart_viewer.discovery import discover_terrains
from raster_chart_viewer.server import RasterChartViewerServer

SIZE = (8192, 8192)
FP = "a" * 64
OTHER_FP = "b" * 64


def _doc(**overrides: Any) -> dict[str, Any]:
    doc: dict[str, Any] = {
        "schema": 1,
        "chart_fingerprint": FP,
        "based_on_clicks_revision": 0,
        "generated_at": "2026-12-11T10:00:00+00:00",
        "source": "test",
        "segments": [
            {
                "id": "m37:35",
                "auto": "seam",
                "override": None,
                "state": "seam",
                "measured": True,
                "trace": [[100.0, 100.0], [100.5, 900.0]],
                "signs": {"jog": True, "tint": None, "doubled": None},
                "jogs_px": [12.5, None],
                "tint_step": 3.0,
            }
        ],
        "sheets": [
            {
                "id": "P01",
                "cells": [[35, 36]],
                "outline": [[[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]]],
                "label_px": [5.0, 5.0],
                "rectangular": True,
                "unsure": False,
                "verdict": None,
                "residual_m": None,
            }
        ],
        "crossings": [{"lat": 36, "lon": 37, "px": [100.0, 100.0]}],
        "requested_clicks": [],
    }
    doc.update(overrides)
    return doc


def _store(tmp_path: Path, fingerprint: str = FP) -> CalibrationStore:
    return CalibrationStore("Syria", "32m", SIZE, lambda: fingerprint, tmp_path)


# --- parse_results ------------------------------------------------------------


def test_parse_results_accepts_a_valid_document() -> None:
    parsed = parse_results(_doc(), SIZE)
    assert parsed["segments"][0]["jogs_px"] == [12.5, None]
    assert parsed["sheets"][0]["id"] == "P01"


def _bad_path(raw: Any) -> str:
    with pytest.raises(CalibrationError) as info:
        parse_results(raw, SIZE)
    assert info.value.status == 400
    return str(info.value.extra.get("path"))


def test_parse_results_refuses_wrong_schema_and_fingerprint() -> None:
    assert _bad_path(_doc(schema=2)) == "$.schema"
    assert _bad_path(_doc(chart_fingerprint="xyz")) == "$.chart_fingerprint"
    assert _bad_path([]) == "$"


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_parse_results_refuses_non_finite_numbers(bad: float) -> None:
    doc = _doc()
    doc["segments"][0]["trace"][1][0] = bad
    assert _bad_path(doc).startswith("$.segments[0].trace[1]")
    doc = _doc()
    doc["segments"][0]["jogs_px"][0] = bad
    assert _bad_path(doc) == "$.segments[0].jogs_px[0]"
    doc = _doc()
    doc["sheets"][0]["residual_m"] = bad
    assert _bad_path(doc) == "$.sheets[0].residual_m"


def test_parse_results_refuses_px_outside_the_mosaic() -> None:
    doc = _doc()
    doc["crossings"][0]["px"] = [SIZE[0] + 1.0, 10.0]
    assert _bad_path(doc) == "$.crossings[0].px[0]"
    doc = _doc()
    doc["sheets"][0]["label_px"] = [10.0, -1.0]
    assert _bad_path(doc) == "$.sheets[0].label_px[1]"


def test_parse_results_refuses_bad_ids_and_states() -> None:
    doc = _doc()
    doc["segments"][0]["id"] = "q37:35"
    assert _bad_path(doc) == "$.segments[0].id"
    doc = _doc()
    doc["segments"].append(copy.deepcopy(doc["segments"][0]))
    assert _bad_path(doc) == "$.segments[1].id"
    doc = _doc()
    doc["segments"][0]["state"] = "maybe"
    assert _bad_path(doc) == "$.segments[0].state"
    doc = _doc()
    doc["sheets"][0]["id"] = "Sheet 1"
    assert _bad_path(doc) == "$.sheets[0].id"


def test_parse_results_requested_click_must_name_a_sheet() -> None:
    doc = _doc(
        requested_clicks=[
            {
                "kind": "crossing",
                "lat": 36,
                "lon": 37,
                "px": [10.0, 10.0],
                "sheet": "P02",
                "label": "36N 37E",
            }
        ]
    )
    assert _bad_path(doc) == "$.requested_clicks[0].sheet"


def test_parse_results_caps_trace_length_and_segment_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = _doc()
    doc["segments"][0]["trace"] = [[1.0, 1.0]] * (cal.TRACE_POINTS_MAX + 1)
    assert _bad_path(doc) == "$.segments[0].trace"
    monkeypatch.setattr(cal, "SEGMENTS_MAX", 1)
    doc = _doc()
    second = copy.deepcopy(doc["segments"][0])
    second["id"] = "m38:35"
    doc["segments"].append(second)
    assert _bad_path(doc) == "$.segments"


# --- the store ------------------------------------------------------------------


def test_store_put_then_get_round_trips_and_persists(tmp_path: Path) -> None:
    store = _store(tmp_path)
    assert store.get(None)["results"] is None
    assert store.put_results(_doc()) == {"results_revision": 1, "revision": 1}
    body = store.get(None)
    assert body["revision"] == 1
    assert body["results"]["segments"][0]["id"] == "m37:35"
    assert body["chart_changed"] is False
    # A new store over the same state dir reads the persisted results.
    again = _store(tmp_path).get(None)
    assert again["results_revision"] == 1
    assert again["results"] == body["results"]
    # Written by replace: no temporary file left behind.
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "calibration-Syria-32m.results.json"
    ]


def test_store_get_since_current_revision_omits_the_payload(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.put_results(_doc())
    body = store.get(1)
    assert body["revision"] == 1
    assert "results" not in body and "clicks" not in body
    assert "results" in store.get(0)


def test_store_refuses_results_measured_on_another_chart(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with pytest.raises(CalibrationError) as info:
        store.put_results(_doc(chart_fingerprint=OTHER_FP))
    assert (info.value.status, info.value.extra["reason"]) == (409, "chart_changed")
    assert store.get(None)["results_revision"] == 0


def test_store_refuses_results_based_on_clicks_it_has_not_seen(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with pytest.raises(CalibrationError) as info:
        store.put_results(_doc(based_on_clicks_revision=1))
    assert info.value.status == 409
    assert info.value.extra["reason"] == "clicks_revision"


def test_store_withholds_results_once_the_chart_changes(tmp_path: Path) -> None:
    _store(tmp_path).put_results(_doc())
    body = _store(tmp_path, fingerprint=OTHER_FP).get(None)
    assert body["results"] is None
    assert body["chart_changed"] is True


def test_store_ignores_an_invalid_results_file(tmp_path: Path) -> None:
    path = tmp_path / "calibration-Syria-32m.results.json"
    bad = _doc()
    bad["segments"][0]["trace"] = [[1.0, 1.0]]  # too short
    path.write_text(json.dumps({"revision": 4, "results": bad}), encoding="utf-8")
    body = _store(tmp_path).get(None)
    assert body["results"] is None
    assert body["results_revision"] == 4


def test_store_unreadable_chart_is_503(tmp_path: Path) -> None:
    def broken() -> str:
        raise zipfile.BadZipFile("truncated")

    store = CalibrationStore("Syria", "32m", SIZE, broken, tmp_path)
    with pytest.raises(CalibrationError) as info:
        store.get(None)
    assert (info.value.status, info.value.error) == (503, "chart_unreadable")


def test_chart_fingerprint_changes_with_the_zip_contents(tmp_path: Path) -> None:
    dcs = tmp_path / "dcs"
    tile = build_multi_mip_dds(1024, 11)
    build_single_zip_terrain(
        dcs, "Syria", full_sheet_entries(32, "aa", 0, lambda _x, _z: tile)
    )
    tiles = discover_terrains(dcs)["Syria"].tiles_for_label("32m")
    assert tiles is not None
    first = chart_fingerprint(tiles)
    assert len(first) == 64
    assert chart_fingerprint(tiles) == first
    dcs2 = tmp_path / "dcs2"
    other = build_multi_mip_dds(1024, 10)
    build_single_zip_terrain(
        dcs2, "Syria", full_sheet_entries(32, "aa", 0, lambda _x, _z: other)
    )
    tiles2 = discover_terrains(dcs2)["Syria"].tiles_for_label("32m")
    assert tiles2 is not None
    assert chart_fingerprint(tiles2) != first


# --- the routes ----------------------------------------------------------------


@pytest.fixture
def calib_server(tmp_path: Path) -> Iterator[RasterChartViewerServer]:
    dcs_install = tmp_path / "dcs"
    tile_data = build_multi_mip_dds(1024, 11)
    entries = full_sheet_entries(32, "aa", 0, lambda _x, _z: tile_data)
    build_single_zip_terrain(dcs_install, "Syria", entries)
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html></html>")
    server = RasterChartViewerServer(
        discover_terrains(dcs_install),
        TileCache(tmp_path / "cache"),
        static_dir,
        host="127.0.0.1",
        port=0,
        state_dir=tmp_path / "state",
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.close()
        thread.join(timeout=5)


URL = "/api/v1/calibration/Syria/32m"


def _call(
    server: RasterChartViewerServer,
    method: str,
    path: str,
    raw: bytes | None = None,
) -> tuple[int, dict[str, Any]]:
    req = urllib.request.Request(
        f"http://127.0.0.1:{server.port}{path}",
        data=raw,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def _put(
    server: RasterChartViewerServer, doc: dict[str, Any]
) -> tuple[int, dict[str, Any]]:
    return _call(server, "PUT", URL + "/results", json.dumps(doc).encode("utf-8"))


def test_route_get_then_put_then_get(calib_server: RasterChartViewerServer) -> None:
    status, body = _call(calib_server, "GET", URL)
    assert status == 200
    assert (body["revision"], body["results"]) == (0, None)
    fp = body["chart_fingerprint"]
    status, put = _put(calib_server, _doc(chart_fingerprint=fp))
    assert (status, put["revision"]) == (200, 1)
    status, body = _call(calib_server, "GET", URL)
    assert body["results"]["sheets"][0]["id"] == "P01"
    status, body = _call(calib_server, "GET", URL + "?since=1")
    assert status == 200 and "results" not in body


def test_route_put_with_another_chart_is_409(
    calib_server: RasterChartViewerServer,
) -> None:
    status, body = _put(calib_server, _doc(chart_fingerprint=OTHER_FP))
    assert status == 409
    assert body["error"] == "stale"


@pytest.mark.parametrize("token", [b"NaN", b"Infinity", b"-Infinity"])
def test_route_put_non_finite_json_is_400(
    calib_server: RasterChartViewerServer, token: bytes
) -> None:
    _status, body = _call(calib_server, "GET", URL)
    raw = json.dumps(_doc(chart_fingerprint=body["chart_fingerprint"])).encode()
    raw = raw.replace(b"12.5", token)
    assert token in raw
    status, _ = _call(calib_server, "PUT", URL + "/results", raw)
    assert status == 400


def test_route_put_invalid_document_is_400_with_path(
    calib_server: RasterChartViewerServer,
) -> None:
    status, body = _put(calib_server, _doc(schema=9))
    assert status == 400
    assert body.get("path") == "$.schema"


def test_route_put_body_over_cap_is_400(calib_server: RasterChartViewerServer) -> None:
    raw = b"{" + b" " * (cal.RESULTS_BODY_MAX_BYTES + 1) + b"}"
    status, _ = _call(calib_server, "PUT", URL + "/results", raw)
    assert status == 400


def test_route_unknown_tier_is_404(calib_server: RasterChartViewerServer) -> None:
    assert _call(calib_server, "GET", "/api/v1/calibration/Syria/64m")[0] == 404
    assert _call(calib_server, "GET", "/api/v1/calibration/Nowhere/32m")[0] == 404
