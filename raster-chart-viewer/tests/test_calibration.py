"""The paper-sheet calibration store and its routes (plan "Stage 2,
revised (U10/U11)", Stage 2.2/2.3): `GET /api/v1/calibration/<terrain>/<tier>`,
`PUT .../results`, `POST`/`DELETE .../clicks`. Schema, non-finite numbers,
caps, atomic persist, the stale-revision refusals and the click/undo
revision bumps. Synthetic charts only -- a DCS World video game add-on,
nothing real-world."""

from __future__ import annotations

import copy
import json
import math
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
    parse_click_request,
    parse_results,
)
from raster_chart_viewer.discovery import discover_terrains
from raster_chart_viewer.server import RasterChartViewerServer
from raster_chart_viewer.sheets import BODY_MAX_BYTES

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
        "cells": [],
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
    assert parsed["navaid_gate"] == []  # absent in the doc -- defaults, not refused


# --- Stage 2.5 (U15): navaid_gate rings -----------------------------------


def _ring(**overrides: Any) -> dict[str, Any]:
    ring: dict[str, Any] = {"id": "ADA", "ring_px": [200.0, 300.0], "radius_px": 95.0}
    ring.update(overrides)
    return ring


def test_parse_results_accepts_navaid_gate_rings() -> None:
    parsed = parse_results(_doc(navaid_gate=[_ring(), _ring(id="KTN")]), SIZE)
    assert [r["id"] for r in parsed["navaid_gate"]] == ["ADA", "KTN"]
    assert parsed["navaid_gate"][0]["ring_px"] == [200.0, 300.0]
    assert parsed["navaid_gate"][0]["radius_px"] == 95.0


def test_parse_results_refuses_navaid_gate_duplicate_id() -> None:
    path = _bad_path(_doc(navaid_gate=[_ring(), _ring()]))
    assert path == "$.navaid_gate[1].id"


@pytest.mark.parametrize(
    "overrides",
    [
        {"id": ""},
        {"id": "has a space"},
        {"radius_px": 0.0},
        {"radius_px": -1.0},
        {"radius_px": float("nan")},
        {"radius_px": cal.NAVAID_RING_RADIUS_PX_MAX + 1.0},
    ],
)
def test_parse_results_refuses_a_malformed_navaid_gate_ring(
    overrides: dict[str, Any],
) -> None:
    with pytest.raises(CalibrationError) as info:
        parse_results(_doc(navaid_gate=[_ring(**overrides)]), SIZE)
    assert info.value.status == 400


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


def _border_cell(south_a: list[float]) -> dict[str, Any]:
    side = {"a_px": [10.0, 10.0], "b_px": [500.0, 10.0], "bow": 0.0, "n": 5}
    return {
        "cell": [30, 35],
        "sheet": "P01",
        "verdict": "needs_click",
        "n_sides": 3,
        "held_out_median_m": None,
        "held_out_max_m": None,
        "reason": "test",
        "model": {
            "south": {**side, "a_px": south_a},
            "east": side,
            "north": side,
            "west": side,
        },
    }


def test_parse_results_cell_side_may_lie_beyond_the_image() -> None:
    """A border cell's side (30N under the bottom edge) has chord corners
    outside the image; up to one cell beyond is accepted, further is not."""
    below = [100.0, SIZE[1] + 3000.0]
    parsed = parse_results(_doc(cells=[_border_cell(below)]), SIZE)
    assert parsed["cells"][0]["model"]["south"]["a_px"] == below
    far = [100.0, SIZE[1] + cal.CURVE_CORNER_MARGIN_PX + 1.0]
    with pytest.raises(CalibrationError) as info:
        parse_results(_doc(cells=[_border_cell(far)]), SIZE)
    assert "a_px" in str(info.value.extra.get("path"))


def test_parse_results_requested_click_names_a_cell() -> None:
    """Stage 2.4b (U20): a requested click is keyed by cell, not by
    paper sheet -- a cell outside the document's own whole-degree
    range is still accepted (no cross-validation against `cells`, by
    design: `implementation.md`), but a malformed one is refused."""
    doc = _doc(
        requested_clicks=[
            {
                "kind": "anchor",
                "lat": 36,
                "lon": 37,
                "px": [10.0, 10.0],
                "cell": [35, 36],
                "label": "36N 37E",
            }
        ]
    )
    parsed = parse_results(doc, SIZE)
    assert parsed["requested_clicks"][0]["cell"] == [35, 36]
    doc["requested_clicks"][0]["cell"] = [35]
    assert _bad_path(doc) == "$.requested_clicks[0].cell"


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


# --- parse_click_request (plan "Stage 2.3: clicks") ----------------------------


def _seam_toggle(**overrides: Any) -> dict[str, Any]:
    doc: dict[str, Any] = {
        "kind": "seam_toggle",
        "edge": "m37:35",
        "override": "seam",
        "px": [100.0, 100.0],
    }
    doc.update(overrides)
    return doc


def _anchor(**overrides: Any) -> dict[str, Any]:
    doc: dict[str, Any] = {
        "kind": "anchor",
        "lat": 36,
        "lon": 37,
        "px": [100.0, 100.0],
    }
    doc.update(overrides)
    return doc


def _navaid(**overrides: Any) -> dict[str, Any]:
    doc: dict[str, Any] = {
        "kind": "navaid",
        "navaid_id": "ADA",
        "px": [100.0, 100.0],
    }
    doc.update(overrides)
    return doc


def _bad_click_path(raw: Any) -> tuple[str, str]:
    with pytest.raises(CalibrationError) as info:
        parse_click_request(raw, SIZE)
    assert info.value.status == 400
    assert info.value.error == "invalid_click"
    return str(info.value.extra.get("path")), str(info.value.extra.get("reason"))


def test_parse_click_request_accepts_a_seam_toggle() -> None:
    parsed = parse_click_request(_seam_toggle(), SIZE)
    assert parsed == {
        "kind": "seam_toggle",
        "px": [100.0, 100.0],
        "edge": "m37:35",
        "override": "seam",
        "uncertainty_m": None,
    }


def test_parse_click_request_accepts_a_null_override_and_an_uncertainty() -> None:
    parsed = parse_click_request(_seam_toggle(override=None, uncertainty_m=48.0), SIZE)
    assert parsed["override"] is None
    assert parsed["uncertainty_m"] == 48.0


def test_parse_click_request_accepts_a_labelled_crossing() -> None:
    parsed = parse_click_request(_anchor(), SIZE)
    assert parsed == {
        "kind": "anchor",
        "px": [100.0, 100.0],
        "lat": 36,
        "lon": 37,
        "uncertainty_m": None,
    }


@pytest.mark.parametrize("kind", ["seed", "check"])
def test_parse_click_request_accepts_every_crossing_kind(kind: str) -> None:
    assert parse_click_request(_anchor(kind=kind), SIZE)["kind"] == kind


def test_parse_click_request_accepts_a_navaid_click() -> None:
    # Stage 2.5 (U20 adaptation, not fully spelled out by the plan): a
    # navaid is almost never *on* a whole-degree crossing, so it is
    # identified by `navaid_id`, not `lat`/`lon` -- unlike the other
    # crossing kinds (`_CROSSING_CLICK_KINDS`), which really are exactly
    # a graticule intersection.
    parsed = parse_click_request(_navaid(), SIZE)
    assert parsed == {
        "kind": "navaid",
        "px": [100.0, 100.0],
        "navaid_id": "ADA",
        "uncertainty_m": None,
    }


def test_parse_click_request_refuses_a_navaid_click_without_navaid_id() -> None:
    assert _bad_click_path(_navaid(navaid_id=None))[0] == "$.navaid_id"
    assert _bad_click_path(_navaid(navaid_id=""))[0] == "$.navaid_id"


def test_parse_click_request_refuses_an_unknown_kind() -> None:
    assert _bad_click_path(_anchor(kind="maybe"))[0] == "$.kind"


def test_parse_click_request_refuses_a_bad_edge_key() -> None:
    assert _bad_click_path(_seam_toggle(edge="not-an-edge"))[0] == "$.edge"


def test_parse_click_request_refuses_an_override_not_in_the_allowed_set() -> None:
    assert _bad_click_path(_seam_toggle(override="maybe"))[0] == "$.override"


def test_parse_click_request_refuses_a_fractional_or_out_of_range_lat_lon() -> None:
    assert _bad_click_path(_anchor(lat=36.5))[0] == "$.lat"
    assert _bad_click_path(_anchor(lon=200))[0] == "$.lon"


def test_parse_click_request_refuses_px_outside_the_mosaic() -> None:
    assert _bad_click_path(_anchor(px=[SIZE[0] + 1.0, 10.0]))[0] == "$.px[0]"


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_parse_click_request_refuses_non_finite_numbers(bad: float) -> None:
    assert _bad_click_path(_anchor(px=[bad, 10.0]))[0] == "$.px[0]"
    assert _bad_click_path(_seam_toggle(uncertainty_m=bad))[0] == "$.uncertainty_m"


def test_parse_click_request_refuses_a_non_object_body() -> None:
    path, _ = _bad_click_path([])
    assert path == "$"


# --- the store: clicks (plan "Stage 2.3: clicks") -------------------------------


def test_store_add_click_assigns_an_id_and_bumps_the_clicks_revision(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    result = store.add_click(_seam_toggle())
    assert result["clicks_revision"] == 1
    assert isinstance(result["id"], str) and result["id"]
    body = store.get(None)
    assert body["clicks_revision"] == 1
    assert body["clicks"][0]["id"] == result["id"]
    assert body["clicks"][0]["kind"] == "seam_toggle"
    assert isinstance(body["clicks"][0]["created_at"], float)


def test_store_add_click_persists_across_a_new_store(tmp_path: Path) -> None:
    _store(tmp_path).add_click(_seam_toggle())
    again = _store(tmp_path)
    assert again.get(None)["clicks_revision"] == 1
    assert len(again.get(None)["clicks"]) == 1


def test_store_delete_click_bumps_the_revision_and_removes_it(tmp_path: Path) -> None:
    store = _store(tmp_path)
    added = store.add_click(_seam_toggle())
    assert store.delete_click(added["id"]) == {"clicks_revision": 2}
    body = store.get(None)
    assert body["clicks_revision"] == 2
    assert body["clicks"] == []


def test_store_delete_click_unknown_id_is_404(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with pytest.raises(CalibrationError) as info:
        store.delete_click("does-not-exist")
    assert (info.value.status, info.value.error) == (404, "unknown_click")
    # A failed delete never bumps the revision -- nothing changed.
    assert store.get(None)["clicks_revision"] == 0


def test_store_add_click_429_at_the_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cal, "CLICKS_MAX", 2)
    store = _store(tmp_path)
    store.add_click(_seam_toggle())
    store.add_click(_seam_toggle())
    with pytest.raises(CalibrationError) as info:
        store.add_click(_seam_toggle())
    assert (info.value.status, info.value.error) == (429, "too_many_clicks")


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


def _many_segments_doc(n: int, **overrides: Any) -> dict[str, Any]:
    base = _doc()["segments"][0]
    segments = []
    for i in range(n):
        seg = copy.deepcopy(base)
        seg["id"] = f"m{(i % 90) + 1}:{(i // 90) + 1}"
        segments.append(seg)
    return _doc(segments=segments, sheets=[], crossings=[], **overrides)


def test_route_put_body_between_sheets_cap_and_results_cap_succeeds(
    calib_server: RasterChartViewerServer,
) -> None:
    """Regression for the 2 MiB cap being *reachable*, not only bounded
    above (reviewer, Stage 2.1/2.2 review, Optional Refinements): a body
    over `sheets.BODY_MAX_BYTES` (256 KiB) -- the cap every other route
    on this server still uses -- but under `RESULTS_BODY_MAX_BYTES`
    succeeds here, which it would not if this route were still silently
    capped at the smaller, shared value."""
    _status, body = _call(calib_server, "GET", URL)
    doc = _many_segments_doc(1200, chart_fingerprint=body["chart_fingerprint"])
    raw = json.dumps(doc).encode("utf-8")
    assert BODY_MAX_BYTES < len(raw) < cal.RESULTS_BODY_MAX_BYTES
    status, put_body = _call(calib_server, "PUT", URL + "/results", raw)
    assert status == 200
    assert put_body["results_revision"] == 1


def test_route_unknown_tier_is_404(calib_server: RasterChartViewerServer) -> None:
    assert _call(calib_server, "GET", "/api/v1/calibration/Syria/64m")[0] == 404
    assert _call(calib_server, "GET", "/api/v1/calibration/Nowhere/32m")[0] == 404


# --- the click routes (plan "Stage 2.3: clicks") --------------------------------


def test_route_post_click_then_delete_bumps_revision_each_time(
    calib_server: RasterChartViewerServer,
) -> None:
    status, body = _call(calib_server, "GET", URL)
    assert (status, body["revision"]) == (200, 0)
    status, posted = _call(
        calib_server, "POST", URL + "/clicks", json.dumps(_seam_toggle()).encode()
    )
    assert status == 201
    assert posted["clicks_revision"] == 1
    click_id = posted["id"]
    status, body = _call(calib_server, "GET", URL)
    assert body["revision"] == 1
    assert body["clicks"][0]["id"] == click_id
    status, deleted = _call(calib_server, "DELETE", URL + "/clicks/" + click_id)
    assert status == 200
    assert deleted["clicks_revision"] == 2
    status, body = _call(calib_server, "GET", URL)
    assert body["revision"] == 2
    assert body["clicks"] == []


def test_route_post_click_invalid_body_is_400(
    calib_server: RasterChartViewerServer,
) -> None:
    status, body = _call(
        calib_server, "POST", URL + "/clicks", json.dumps({"kind": "maybe"}).encode()
    )
    assert status == 400
    assert body["error"] == "invalid_click"


def test_route_delete_unknown_click_is_404(
    calib_server: RasterChartViewerServer,
) -> None:
    status, body = _call(calib_server, "DELETE", URL + "/clicks/does-not-exist")
    assert status == 404
    assert body["error"] == "unknown_click"


def test_route_clicks_unknown_tier_is_404(
    calib_server: RasterChartViewerServer,
) -> None:
    status, _ = _call(
        calib_server,
        "POST",
        "/api/v1/calibration/Nowhere/32m/clicks",
        json.dumps(_seam_toggle()).encode(),
    )
    assert status == 404


def test_parse_results_keeps_a_cut_cells_parts_and_their_skew() -> None:
    upper = {**_border_cell([100.0, 10.0]), "clip": [1, 0.0, 400.0]}
    lower = {**_border_cell([100.0, 10.0]), "clip": [1, 400.0, 900.0]}
    lower["model"]["east"] = {**lower["model"]["east"], "skew": -3.5}
    cells = parse_results(_doc(cells=[upper, lower]), SIZE)["cells"]
    assert [c["clip"] for c in cells] == [[1, 0.0, 400.0], [1, 400.0, 900.0]]
    assert cells[1]["model"]["east"]["skew"] == -3.5
    assert cells[0]["model"]["east"]["skew"] == 0.0  # absent in an older file


@pytest.mark.parametrize(
    "clip",
    [[2, 0.0, 400.0], [1, 400.0, 400.0], [1, -1.0, 400.0], [1, 0.0, 1e9], [1, 0.0]]
    + [[1, 0.0, math.nan]],
)
def test_parse_results_refuses_a_bad_clip(clip: list[float]) -> None:
    cell = {**_border_cell([100.0, 10.0]), "clip": clip}
    with pytest.raises(CalibrationError) as info:
        parse_results(_doc(cells=[cell]), SIZE)
    assert ".clip" in str(info.value.extra.get("path"))
