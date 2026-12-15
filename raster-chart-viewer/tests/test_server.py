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
from fixtures.fake_terrain_trees import build_single_zip_terrain, full_sheet_entries
from fixtures.synthetic_dds import build_multi_mip_dds
from PIL import Image

from raster_chart_viewer.cache import TileCache
from raster_chart_viewer.discovery import discover_terrains
from raster_chart_viewer.server import RasterChartViewerServer


@pytest.fixture
def running_server(tmp_path: Path) -> Iterator[RasterChartViewerServer]:
    dcs_install = tmp_path / "dcs"
    tile_data = build_multi_mip_dds(1024, 11)
    entries = full_sheet_entries(32, "aa", 0, lambda _x, _z: tile_data)
    build_single_zip_terrain(dcs_install, "Syria", entries)

    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html><body>viewer</body></html>")
    (static_dir / "openseadragon").mkdir()
    (static_dir / "openseadragon" / "openseadragon.min.js").write_text("/* osd */")

    terrains = discover_terrains(dcs_install)
    cache = TileCache(tmp_path / "cache")
    server = RasterChartViewerServer(
        terrains, cache, static_dir, host="127.0.0.1", port=0
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.close()
        thread.join(timeout=5)


def _write_syria_32m_fit(fits_dir: Path) -> None:
    """A synthetic fit, 1 chart px per DCS metre over a 100 km box --
    plan Stage 3 tests against a synthetic `ChartFit`, never waiting on
    the real one (Stage 2, not yet built)."""
    fits_dir.mkdir(parents=True, exist_ok=True)
    (fits_dir / "Syria-32m.json").write_text(
        json.dumps(
            {
                "terrain": "Syria",
                "tier": "32m",
                "fit_id": "test-fit",
                "source": "synthetic, for tests",
                "confidence": "provisional",
                "dcs_version": "2.9.32",
                "accept_median_m": 42.0,
                "accept_max_m": 95.0,
                "pieces": [
                    {
                        "x_min": -100_000.0,
                        "x_max": 100_000.0,
                        "z_min": -100_000.0,
                        "z_max": 100_000.0,
                        "a": 1.0,
                        "b": 0.0,
                        "c": 0.0,
                        "d": 0.0,
                        "e": 1.0,
                        "f": 0.0,
                    }
                ],
            }
        )
    )


@pytest.fixture
def hq_server(tmp_path: Path) -> Iterator[RasterChartViewerServer]:
    """Like `running_server`, plus a fitted `Syria`/`32m` so the HQ
    chart layers routes (plan Stage 3) answer instead of 409. Also
    discovers a second, genuinely known tier (`16m`, no fit loaded for
    it) so a `PUT /api/v1/fits` test can exercise a real terrain/tier
    mismatch between two *known* tiers, distinct from an unknown-tier
    404 (`tests/test_server.py`'s own `test_put_fit_unknown_tier_is_404`
    and the two traversal tests below)."""
    dcs_install = tmp_path / "dcs"
    tile_data = build_multi_mip_dds(1024, 11)
    entries = dict(full_sheet_entries(32, "aa", 0, lambda _x, _z: tile_data))
    entries.update(full_sheet_entries(16, "aa", 0, lambda _x, _z: tile_data))
    build_single_zip_terrain(dcs_install, "Syria", entries)

    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html><body>viewer</body></html>")

    fits_dir = tmp_path / "fits"
    _write_syria_32m_fit(fits_dir)

    terrains = discover_terrains(dcs_install)
    cache = TileCache(tmp_path / "cache")
    server = RasterChartViewerServer(
        terrains,
        cache,
        static_dir,
        host="127.0.0.1",
        port=0,
        fits_dir=fits_dir,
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


def _get(server: RasterChartViewerServer, path: str) -> tuple[int, bytes, str]:
    url = f"http://127.0.0.1:{server.port}{path}"
    try:
        with urllib.request.urlopen(url) as resp:
            return resp.status, resp.read(), resp.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers.get("Content-Type", "")


def _get_json(server: RasterChartViewerServer, path: str) -> tuple[int, dict[str, Any]]:
    status, body, _ct = _get(server, path)
    return status, (json.loads(body) if body else {})


def _request(
    server: RasterChartViewerServer,
    method: str,
    path: str,
    body: object = None,
    raw_body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any]]:
    """A JSON POST/DELETE helper for the HQ chart layers routes (plan
    Stage 3). `raw_body`/`headers` let a test send a malformed body or
    a bad `Content-Length` directly, bypassing `json.dumps`."""
    url = f"http://127.0.0.1:{server.port}{path}"
    if raw_body is not None:
        data = raw_body
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
    else:
        data = b""
    req = urllib.request.Request(url, data=data, method=method)
    if headers:
        for key, value in headers.items():
            req.add_header(key, value)
    try:
        with urllib.request.urlopen(req) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        return exc.code, (json.loads(raw) if raw else {})


def test_terrains_lists_every_discovered_terrain(
    running_server: RasterChartViewerServer,
) -> None:
    status, body, content_type = _get(running_server, "/terrains")
    assert status == 200
    assert "json" in content_type
    assert json.loads(body) == {"terrains": ["Syria"]}


def test_tiers_lists_every_discovered_tier(
    running_server: RasterChartViewerServer,
) -> None:
    status, body, _ct = _get(running_server, "/terrains/Syria/tiers")
    assert status == 200
    assert json.loads(body) == {"tiers": ["32m"]}


def test_tiers_unknown_terrain_404(running_server: RasterChartViewerServer) -> None:
    status, body, _ct = _get(running_server, "/terrains/Nowhere/tiers")
    assert status == 404
    assert "error" in json.loads(body)


def test_tier_info_returns_grid_metadata(
    running_server: RasterChartViewerServer,
) -> None:
    status, body, _ct = _get(running_server, "/terrains/Syria/tiers/32m")
    assert status == 200
    info = json.loads(body)
    assert info == {
        "tiles_wide": 8,
        "tiles_tall": 8,
        "max_level": 3,
        "tile_size_px": 1024,
    }


def test_tier_info_unknown_tier_404(running_server: RasterChartViewerServer) -> None:
    status, _body, _ct = _get(running_server, "/terrains/Syria/tiers/999m")
    assert status == 404


def test_tile_request_returns_valid_jpeg(
    running_server: RasterChartViewerServer,
) -> None:
    # One sheet, 8x8 -> max_level = 3. Full-res tile at (0, 0).
    status, body, content_type = _get(running_server, "/tile/Syria/32m/3/0/0.jpg")
    assert status == 200
    assert content_type == "image/jpeg"
    image = Image.open(io.BytesIO(body))
    assert image.format == "JPEG"
    assert image.size == (1024, 1024)


def test_tile_request_level_out_of_range_404(
    running_server: RasterChartViewerServer,
) -> None:
    status, _body, _ct = _get(running_server, "/tile/Syria/32m/99/0/0.jpg")
    assert status == 404


def test_tile_request_unknown_tier_404(
    running_server: RasterChartViewerServer,
) -> None:
    status, _body, _ct = _get(running_server, "/tile/Syria/999m/0/0/0.jpg")
    assert status == 404


def test_tile_request_out_of_bounds_xy_is_blank_not_error(
    running_server: RasterChartViewerServer,
) -> None:
    # vx/vy outside the grid's extent compose to an all-blank tile
    # (every covered cell's MosaicGrid.key_at returns None), same as a
    # sparse-sheet gap -- never an error.
    status, body, _ct = _get(running_server, "/tile/Syria/32m/3/99/99.jpg")
    assert status == 200
    image = Image.open(io.BytesIO(body))
    assert image.size == (1024, 1024)


def test_static_index_served_at_root(running_server: RasterChartViewerServer) -> None:
    status, body, content_type = _get(running_server, "/")
    assert status == 200
    assert "html" in content_type
    assert b"viewer" in body


def test_static_vendored_asset_served(
    running_server: RasterChartViewerServer,
) -> None:
    status, body, content_type = _get(
        running_server, "/openseadragon/openseadragon.min.js"
    )
    assert status == 200
    assert "javascript" in content_type
    assert b"osd" in body


def test_static_path_traversal_rejected(
    running_server: RasterChartViewerServer,
) -> None:
    status, _body, _ct = _get(running_server, "/../pyproject.toml")
    assert status in (403, 404)


def test_unknown_path_returns_404(running_server: RasterChartViewerServer) -> None:
    status, _body, _ct = _get(running_server, "/nope-not-a-real-path")
    assert status == 404


# --- HQ chart layers (plan Stage 3/4) -------------------------------------

#: Mission short key used by every HQ-sheet test below -- any
#: 12-lowercase-hex string is valid (RC-5: sheets are now keyed by
#: mission, not terrain; `terrain` moves into the create request's
#: own body, plan "Affected Modules", `server.py`).
_KEY = "aaaaaaaaaaaa"


def _circle_mark(x: float = 100.0, y: float = 200.0) -> dict[str, object]:
    return {"kind": "circle", "at": [x, y], "radius_m": 500.0, "color": "red"}


def test_create_sheet_unfitted_terrain_returns_409(
    running_server: RasterChartViewerServer,
) -> None:
    # running_server (not hq_server) has no --fits-dir at all.
    status, body = _request(
        running_server,
        "POST",
        f"/api/v1/missions/{_KEY}/sheets",
        body={"name": "Route", "terrain": "Syria"},
    )
    assert status == 409
    assert body["error"] == "terrain_not_fitted"


def test_create_sheet_unknown_terrain_returns_404(
    hq_server: RasterChartViewerServer,
) -> None:
    status, _body = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_KEY}/sheets",
        body={"name": "Route", "terrain": "Nowhere"},
    )
    assert status == 404


def test_full_create_marks_publish_poll_bin_cycle(
    hq_server: RasterChartViewerServer,
) -> None:
    status, created = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_KEY}/sheets",
        body={"name": "Route 1", "terrain": "Syria"},
    )
    assert status == 201
    assert created["state"] == "draft"
    assert created["fit"]["confidence"] == "provisional"
    sheet_id = created["sheet_id"]

    status, poll_body = _get_json(hq_server, f"/api/v1/missions/{_KEY}/sheets?since=0")
    assert poll_body["revision"] == 0  # not published yet -- invisible

    status, marks_resp = _request(
        hq_server,
        "POST",
        f"/api/v1/sheets/{sheet_id}/marks",
        body={"marks": [_circle_mark()]},
    )
    assert status == 200
    assert marks_resp["marks_total"] == 1

    status, publish_resp = _request(
        hq_server, "POST", f"/api/v1/sheets/{sheet_id}/publish"
    )
    assert status == 200
    assert publish_resp["state"] == "published"

    status, body = _get_json(hq_server, f"/api/v1/missions/{_KEY}/sheets?since=0")
    assert body["revision"] == 1
    assert len(body["sheets"]) == 1
    assert body["sheets"][0]["id"] == sheet_id
    assert body["sheets"][0]["marks_px"][0]["kind"] == "circle"
    assert body["sheets"][0]["marks_px"][0]["at"] == [100.0, 200.0]

    # since=1 (the current revision): unchanged, no sheets array.
    status, unchanged = _get_json(hq_server, f"/api/v1/missions/{_KEY}/sheets?since=1")
    assert unchanged == {"revision": 1}

    status, bin_resp = _request(hq_server, "POST", f"/api/v1/sheets/{sheet_id}/bin")
    assert status == 200
    assert bin_resp["state"] == "binned"

    status, after = _get_json(hq_server, f"/api/v1/missions/{_KEY}/sheets?since=1")
    assert after["revision"] == 2
    assert after["sheets"] == []


def test_list_sheets_unseen_mission_key_returns_revision_zero(
    hq_server: RasterChartViewerServer,
) -> None:
    status, body = _get_json(hq_server, f"/api/v1/missions/{_KEY}/sheets?since=0")
    assert status == 200
    assert body == {"revision": 0}


def test_publish_without_marks_is_409(hq_server: RasterChartViewerServer) -> None:
    _status, created = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_KEY}/sheets",
        body={"name": "Empty", "terrain": "Syria"},
    )
    status, body = _request(
        hq_server, "POST", f"/api/v1/sheets/{created['sheet_id']}/publish"
    )
    assert status == 409
    assert body["error"] == "no_marks"


def test_marks_on_unknown_sheet_404(hq_server: RasterChartViewerServer) -> None:
    status, _body = _request(
        hq_server,
        "POST",
        "/api/v1/sheets/does-not-exist/marks",
        body={"marks": [_circle_mark()]},
    )
    assert status == 404


def test_marks_on_published_sheet_409(hq_server: RasterChartViewerServer) -> None:
    _status, created = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_KEY}/sheets",
        body={"name": "Route", "terrain": "Syria"},
    )
    sheet_id = created["sheet_id"]
    _request(
        hq_server,
        "POST",
        f"/api/v1/sheets/{sheet_id}/marks",
        body={"marks": [_circle_mark()]},
    )
    _request(hq_server, "POST", f"/api/v1/sheets/{sheet_id}/publish")
    status, body = _request(
        hq_server,
        "POST",
        f"/api/v1/sheets/{sheet_id}/marks",
        body={"marks": [_circle_mark()]},
    )
    assert status == 409
    assert body["error"] == "not_a_draft"


def test_marks_invalid_mark_returns_422_with_index_and_reason(
    hq_server: RasterChartViewerServer,
) -> None:
    _status, created = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_KEY}/sheets",
        body={"name": "Route", "terrain": "Syria"},
    )
    sheet_id = created["sheet_id"]
    status, body = _request(
        hq_server,
        "POST",
        f"/api/v1/sheets/{sheet_id}/marks",
        body={
            "marks": [
                _circle_mark(),
                {"kind": "circle", "at": [0, 0], "radius_m": -5, "color": "red"},
            ]
        },
    )
    assert status == 422
    assert body["mark_index"] == 1
    assert "reason" in body


def test_marks_atomic_batch_nothing_stored_on_failure(
    hq_server: RasterChartViewerServer,
) -> None:
    _status, created = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_KEY}/sheets",
        body={"name": "Route", "terrain": "Syria"},
    )
    sheet_id = created["sheet_id"]
    _request(
        hq_server,
        "POST",
        f"/api/v1/sheets/{sheet_id}/marks",
        body={
            "marks": [
                _circle_mark(),
                {"kind": "circle", "at": [0, 0], "radius_m": -5, "color": "red"},
            ]
        },
    )
    status, publish_resp = _request(
        hq_server, "POST", f"/api/v1/sheets/{sheet_id}/publish"
    )
    assert status == 409
    assert publish_resp["error"] == "no_marks"  # the whole failed batch stored nothing


def test_marks_nan_in_json_is_400(hq_server: RasterChartViewerServer) -> None:
    _status, created = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_KEY}/sheets",
        body={"name": "Route", "terrain": "Syria"},
    )
    sheet_id = created["sheet_id"]
    raw = b'{"marks": [{"kind": "circle", "at": [100.0, NaN], "radius_m": 500.0, "color": "red"}]}'
    status, body = _request(
        hq_server,
        "POST",
        f"/api/v1/sheets/{sheet_id}/marks",
        raw_body=raw,
        headers={"Content-Length": str(len(raw)), "Content-Type": "application/json"},
    )
    assert status == 400
    assert "error" in body


def test_marks_infinity_in_json_is_400(hq_server: RasterChartViewerServer) -> None:
    _status, created = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_KEY}/sheets",
        body={"name": "Route", "terrain": "Syria"},
    )
    sheet_id = created["sheet_id"]
    raw = b'{"marks": [{"kind": "circle", "at": [100.0, Infinity], "radius_m": 500.0, "color": "red"}]}'
    status, _body = _request(
        hq_server,
        "POST",
        f"/api/v1/sheets/{sheet_id}/marks",
        raw_body=raw,
        headers={"Content-Length": str(len(raw)), "Content-Type": "application/json"},
    )
    assert status == 400


def test_body_over_cap_is_400(hq_server: RasterChartViewerServer) -> None:
    _status, created = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_KEY}/sheets",
        body={"name": "Route", "terrain": "Syria"},
    )
    sheet_id = created["sheet_id"]
    from raster_chart_viewer.sheets import BODY_MAX_BYTES

    oversized = b"{" + b" " * (BODY_MAX_BYTES + 1) + b"}"
    status, body = _request(
        hq_server,
        "POST",
        f"/api/v1/sheets/{sheet_id}/marks",
        raw_body=oversized,
        headers={"Content-Length": str(len(oversized))},
    )
    assert status == 400
    assert "error" in body


def test_delete_draft_sheet(hq_server: RasterChartViewerServer) -> None:
    _status, created = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_KEY}/sheets",
        body={"name": "Route", "terrain": "Syria"},
    )
    sheet_id = created["sheet_id"]
    status, _body = _request(hq_server, "DELETE", f"/api/v1/sheets/{sheet_id}")
    assert status == 204
    status, _body = _request(
        hq_server,
        "POST",
        f"/api/v1/sheets/{sheet_id}/marks",
        body={"marks": [_circle_mark()]},
    )
    assert status == 404  # gone


def test_delete_published_sheet_409(hq_server: RasterChartViewerServer) -> None:
    _status, created = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_KEY}/sheets",
        body={"name": "Route", "terrain": "Syria"},
    )
    sheet_id = created["sheet_id"]
    _request(
        hq_server,
        "POST",
        f"/api/v1/sheets/{sheet_id}/marks",
        body={"marks": [_circle_mark()]},
    )
    _request(hq_server, "POST", f"/api/v1/sheets/{sheet_id}/publish")
    status, body = _request(hq_server, "DELETE", f"/api/v1/sheets/{sheet_id}")
    assert status == 409
    assert body["error"] == "published"


def test_bin_unknown_sheet_404(hq_server: RasterChartViewerServer) -> None:
    status, _body = _request(hq_server, "POST", "/api/v1/sheets/does-not-exist/bin")
    assert status == 404


def test_api_point_to_xz_pinned_with_real_beacon(
    hq_server: RasterChartViewerServer,
) -> None:
    """The one axis mapping (`api_point_to_xz`, `sheets.py`) is pinned
    directly in `test_sheets.py::test_api_point_to_xz_maps_y_to_z`
    against the real Latakia beacon quoted in `world-model/src/
    dcs_data/beacons.py`'s own docstring. This end-to-end variant
    confirms the same mapping through the live HTTP route: a mark's
    `[x, y]` lands on chart px at `(x, y)` under the identity-scale
    synthetic fit, which only holds if `y` really became the DCS `z`
    the fit's `x/z` box expects -- a swapped axis would send this
    point's `y` through as a bogus `x`, landing it outside the box and
    refusing with 422 `off_chart` instead."""
    _status, created = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_KEY}/sheets",
        body={"name": "Route", "terrain": "Syria"},
    )
    sheet_id = created["sheet_id"]
    status, body = _request(
        hq_server,
        "POST",
        f"/api/v1/sheets/{sheet_id}/marks",
        body={"marks": [_circle_mark(43058.035156, 5704.970703)]},
    )
    assert status == 200
    assert body["marks_total"] == 1


def test_persistence_across_server_restart(tmp_path: Path) -> None:
    dcs_install = tmp_path / "dcs"
    tile_data = build_multi_mip_dds(1024, 11)
    entries = full_sheet_entries(32, "aa", 0, lambda _x, _z: tile_data)
    build_single_zip_terrain(dcs_install, "Syria", entries)
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html></html>")
    fits_dir = tmp_path / "fits"
    _write_syria_32m_fit(fits_dir)
    state_dir = tmp_path / "state"
    terrains = discover_terrains(dcs_install)

    def start() -> tuple[RasterChartViewerServer, threading.Thread]:
        srv = RasterChartViewerServer(
            terrains,
            TileCache(tmp_path / "cache"),
            static_dir,
            host="127.0.0.1",
            port=0,
            fits_dir=fits_dir,
            state_dir=state_dir,
        )
        srv.open()
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        return srv, t

    server, thread = start()
    try:
        _status, created = _request(
            server,
            "POST",
            f"/api/v1/missions/{_KEY}/sheets",
            body={"name": "Route", "terrain": "Syria"},
        )
        sheet_id = created["sheet_id"]
        _request(
            server,
            "POST",
            f"/api/v1/sheets/{sheet_id}/marks",
            body={"marks": [_circle_mark()]},
        )
        _request(server, "POST", f"/api/v1/sheets/{sheet_id}/publish")
    finally:
        server.close()
        thread.join(timeout=5)

    server2, thread2 = start()
    try:
        _status, body = _get_json(server2, f"/api/v1/missions/{_KEY}/sheets?since=0")
        assert body["revision"] == 1
        assert body["sheets"][0]["id"] == sheet_id
    finally:
        server2.close()
        thread2.join(timeout=5)


def test_create_sheet_second_create_ignores_a_different_terrain_field(
    hq_server: RasterChartViewerServer,
) -> None:
    """RC-5 Decision: a mission is always exactly one terrain, set the
    first time a sheet is created for that key -- a later create
    request naming a different (even unknown) terrain still succeeds
    and uses the store's own, already-fixed terrain/fit."""
    status, created = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_KEY}/sheets",
        body={"name": "First", "terrain": "Syria"},
    )
    assert status == 201
    status, second = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_KEY}/sheets",
        body={"name": "Second", "terrain": "Nowhere"},
    )
    assert status == 201
    assert second["fit"]["confidence"] == created["fit"]["confidence"]


def test_list_sheets_invalid_key_is_400(hq_server: RasterChartViewerServer) -> None:
    """Optional refinement, RC-5 review round 1: parity with the
    already-tested mission-layers routes' own malformed-key check --
    `_handle_list_sheets` runs the same `is_valid_mission_key` guard."""
    status, _body = _get_json(hq_server, "/api/v1/missions/not-hex/sheets")
    assert status == 400


def test_create_sheet_invalid_key_is_400(hq_server: RasterChartViewerServer) -> None:
    """Same parity as test_list_sheets_invalid_key_is_400, for
    `_handle_create_sheet`'s own identical guard."""
    status, _body = _request(
        hq_server,
        "POST",
        "/api/v1/missions/not-hex/sheets",
        body={"name": "x", "terrain": "Syria"},
    )
    assert status == 400


# --- Kneeboard sync: mission chart layers (plan Stage 2) -------------------

_LAYERS_KEY = "bbbbbbbbbbbb"


def test_get_mission_layers_unseen_key_returns_fresh_document(
    hq_server: RasterChartViewerServer,
) -> None:
    status, body = _get_json(hq_server, f"/api/v1/missions/{_LAYERS_KEY}/layers")
    assert status == 200
    assert body["revision"] == 0
    assert len(body["layers"]) == 1
    assert body["layers"][0]["id"] == "L1"
    assert body["layers"][0]["strokes"] == []


def test_get_mission_layers_invalid_key_is_400(
    hq_server: RasterChartViewerServer,
) -> None:
    status, _body = _get_json(hq_server, "/api/v1/missions/not-hex/layers")
    assert status == 400


def _add_stroke_op(stroke_id: str = "S1") -> dict[str, object]:
    return {
        "op": "add_stroke",
        "layerId": "L1",
        "strokeId": stroke_id,
        "color": "red",
        "points": [[1.0, 2.0], [3.0, 4.0]],
    }


def test_mission_ops_add_stroke_then_poll(
    hq_server: RasterChartViewerServer,
) -> None:
    status, body = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_LAYERS_KEY}/ops",
        body={"ops": [_add_stroke_op()]},
    )
    assert status == 200
    assert body["revision"] == 1

    status, polled = _get_json(
        hq_server, f"/api/v1/missions/{_LAYERS_KEY}/layers?since=0"
    )
    assert status == 200
    assert polled["revision"] == 1
    assert polled["layers"][0]["strokes"][0]["id"] == "S1"

    status, unchanged = _get_json(
        hq_server, f"/api/v1/missions/{_LAYERS_KEY}/layers?since=1"
    )
    assert unchanged == {"revision": 1}


def test_mission_ops_invalid_op_returns_422_with_index_and_persists_nothing(
    hq_server: RasterChartViewerServer,
) -> None:
    status, body = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_LAYERS_KEY}/ops",
        body={
            "ops": [
                _add_stroke_op(),
                {"op": "rename_layer", "layerId": "does-not-exist", "name": "x"},
            ]
        },
    )
    assert status == 422
    assert body["op_index"] == 1
    status, polled = _get_json(
        hq_server, f"/api/v1/missions/{_LAYERS_KEY}/layers?since=0"
    )
    assert polled["revision"] == 0  # the whole batch stored nothing


def test_mission_ops_invalid_key_is_400(hq_server: RasterChartViewerServer) -> None:
    status, _body = _request(
        hq_server,
        "POST",
        "/api/v1/missions/not-hex/ops",
        body={"ops": [_add_stroke_op()]},
    )
    assert status == 400


def test_mission_ops_nan_point_is_400(hq_server: RasterChartViewerServer) -> None:
    raw = (
        b'{"ops": [{"op": "add_stroke", "layerId": "L1", "strokeId": "S1", '
        b'"color": "red", "points": [[1.0, NaN]]}]}'
    )
    status, body = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_LAYERS_KEY}/ops",
        raw_body=raw,
        headers={"Content-Length": str(len(raw)), "Content-Type": "application/json"},
    )
    assert status == 400
    assert "error" in body


def test_mission_ops_body_over_cap_is_400(hq_server: RasterChartViewerServer) -> None:
    from raster_chart_viewer.mission_layers import OPS_BODY_MAX_BYTES

    oversized = b"{" + b" " * (OPS_BODY_MAX_BYTES + 1) + b"}"
    status, body = _request(
        hq_server,
        "POST",
        f"/api/v1/missions/{_LAYERS_KEY}/ops",
        raw_body=oversized,
        headers={"Content-Length": str(len(oversized))},
    )
    assert status == 400
    assert "error" in body


def test_mission_ops_disabled_without_state_dir_is_404(
    running_server: RasterChartViewerServer,
) -> None:
    # running_server has no --state-dir at all.
    status, body = _request(
        running_server,
        "POST",
        f"/api/v1/missions/{_LAYERS_KEY}/ops",
        body={"ops": [_add_stroke_op()]},
    )
    assert status == 404
    assert body["error"] == "mission_layers_not_enabled"


def test_mission_layers_persist_across_server_restart(tmp_path: Path) -> None:
    dcs_install = tmp_path / "dcs"
    tile_data = build_multi_mip_dds(1024, 11)
    entries = full_sheet_entries(32, "aa", 0, lambda _x, _z: tile_data)
    build_single_zip_terrain(dcs_install, "Syria", entries)
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html></html>")
    state_dir = tmp_path / "state"
    terrains = discover_terrains(dcs_install)

    def start() -> tuple[RasterChartViewerServer, threading.Thread]:
        srv = RasterChartViewerServer(
            terrains,
            TileCache(tmp_path / "cache"),
            static_dir,
            host="127.0.0.1",
            port=0,
            state_dir=state_dir,
        )
        srv.open()
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        return srv, t

    server, thread = start()
    try:
        status, _body = _request(
            server,
            "POST",
            f"/api/v1/missions/{_LAYERS_KEY}/ops",
            body={"ops": [_add_stroke_op()]},
        )
        assert status == 200
    finally:
        server.close()
        thread.join(timeout=5)

    server2, thread2 = start()
    try:
        _status, polled = _get_json(
            server2, f"/api/v1/missions/{_LAYERS_KEY}/layers?since=0"
        )
        assert polled["revision"] == 1
        assert polled["layers"][0]["strokes"][0]["id"] == "S1"
    finally:
        server2.close()
        thread2.join(timeout=5)


# --- the runtime fit itself (Stage 2.5, U20): `PUT /api/v1/fits/<t>/<tier>` --


def _fit_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "terrain": "Syria",
        "tier": "32m",
        "fit_id": "candidate-fit",
        "source": "navaid-gate, for tests",
        "confidence": "provisional",
        "dcs_version": "2.9.32",
        "accept_median_m": 42.0,
        "accept_max_m": 95.0,
        "pieces": [
            {
                "x_min": -100_000.0,
                "x_max": 100_000.0,
                "z_min": -100_000.0,
                "z_max": 100_000.0,
                "a": 1.0,
                "b": 0.0,
                "c": 0.0,
                "d": 0.0,
                "e": 1.0,
                "f": 0.0,
            }
        ],
    }
    body.update(overrides)
    return body


def test_put_fit_accepted_and_written_to_fits_dir(
    hq_server: RasterChartViewerServer, tmp_path: Path
) -> None:
    status, body = _request(
        hq_server, "PUT", "/api/v1/fits/Syria/32m", body=_fit_body()
    )
    assert status == 200
    assert body["fit_id"] == "candidate-fit"
    written = json.loads((tmp_path / "fits" / "Syria-32m.json").read_text())
    assert written["fit_id"] == "candidate-fit"


def test_put_fit_gate_not_passed_is_409_and_not_written(
    hq_server: RasterChartViewerServer, tmp_path: Path
) -> None:
    # `_write_syria_32m_fit`'s fixture fit (fit_id "test-fit") sits at
    # `Syria-32m.json`, the very file this PUT would write (the route's
    # own naming, same as every committed fit). A refused PUT must leave
    # it untouched and add no other file. One name for both, rather than
    # a lowercase fixture name, keeps the check meaningful on
    # case-insensitive filesystems (macOS, Windows), RC-B15.
    status, body = _request(
        hq_server,
        "PUT",
        "/api/v1/fits/Syria/32m",
        body=_fit_body(accept_median_m=1500.0),
    )
    assert status == 409
    assert body["error"] == "gate_not_passed"
    assert sorted(p.name for p in (tmp_path / "fits").iterdir()) == ["Syria-32m.json"]
    written = json.loads((tmp_path / "fits" / "Syria-32m.json").read_text())
    assert written["fit_id"] == "test-fit"


def test_put_fit_terrain_tier_mismatch_is_400(
    hq_server: RasterChartViewerServer,
) -> None:
    # `16m` is a genuinely discovered tier for Syria in this fixture
    # (not merely absent), so this exercises the mismatch check itself
    # rather than the unknown-tier 404 the tests below cover.
    status, body = _request(
        hq_server, "PUT", "/api/v1/fits/Syria/16m", body=_fit_body()
    )
    assert status == 400
    assert body["error"] == "terrain_tier_mismatch"


def test_put_fit_malformed_body_is_400(hq_server: RasterChartViewerServer) -> None:
    status, body = _request(
        hq_server, "PUT", "/api/v1/fits/Syria/32m", body=_fit_body(pieces=[])
    )
    assert status == 400
    assert body["error"] == "invalid_fit"


def test_put_fit_unknown_terrain_is_404(hq_server: RasterChartViewerServer) -> None:
    status, _body = _request(
        hq_server,
        "PUT",
        "/api/v1/fits/Narnia/32m",
        body=_fit_body(terrain="Narnia", tier="32m"),
    )
    assert status == 404


def test_put_fit_unknown_tier_is_404(
    hq_server: RasterChartViewerServer, tmp_path: Path
) -> None:
    """A `tier` that is not one of Syria's discovered tiers (`16m`,
    `32m`) must 404 before anything is written -- `review-stage2-4-6.md`'s
    required fix: the old code only checked `terrain`, so this alone
    used to reach `parse_fit`/the gate check/the write."""
    status, _body = _request(
        hq_server,
        "PUT",
        "/api/v1/fits/Syria/999m",
        body=_fit_body(tier="999m"),
    )
    assert status == 404
    assert sorted(p.name for p in (tmp_path / "fits").iterdir()) == ["Syria-32m.json"]


def test_put_fit_backslash_traversal_tier_raw_is_404(
    hq_server: RasterChartViewerServer, tmp_path: Path
) -> None:
    """A literal Windows backslash in the URL's `tier` segment -- the
    path-traversal primitive `review-stage2-4-6.md` found, since
    `_API_FITS_RE`'s `[^/]+` excludes `/` but not `\\`, and
    `_write_json_atomic` would `mkdir(parents=True)` along whatever
    `fits_dir / f"{terrain}-{tier}.json"` resolves to. Confirmed to
    reach, and fail at, the server unencoded: `urllib.request` sends a
    literal backslash on the wire unchanged (checked directly against a
    throwaway `http.server` instance before writing this test)."""
    malicious_tier = r"x\..\..\..\..\Windows\Tasks\evil"
    status, _body = _request(
        hq_server,
        "PUT",
        f"/api/v1/fits/Syria/{malicious_tier}",
        body=_fit_body(tier=malicious_tier),
    )
    assert status == 404
    # Nothing new in `fits_dir` -- on this (Linux) test host `pathlib`
    # does not treat `\` as a separator, so an unfixed server would
    # still write one odd-looking file *inside* `fits_dir` rather than
    # escape it; the fix must mean there is no such file at all, which
    # is the one guarantee this test can make without a Windows host.
    assert sorted(p.name for p in (tmp_path / "fits").iterdir()) == ["Syria-32m.json"]


def test_put_fit_backslash_traversal_tier_percent_encoded_is_404(
    hq_server: RasterChartViewerServer, tmp_path: Path
) -> None:
    """The percent-encoded spelling of the same backslash climb --
    this server never calls `unquote` on a matched URL segment
    (`server.py` only ever calls `urlparse(self.path).path`), so the
    literal `%5C` text never becomes a backslash here; still must 404,
    since `%5C` is just as absent from Syria's known tiers as the raw
    form."""
    malicious_tier = "x%5C..%5C..%5C..%5C..%5CWindows%5CTasks%5Cevil"
    status, _body = _request(
        hq_server,
        "PUT",
        f"/api/v1/fits/Syria/{malicious_tier}",
        body=_fit_body(tier=malicious_tier),
    )
    assert status == 404
    assert sorted(p.name for p in (tmp_path / "fits").iterdir()) == ["Syria-32m.json"]


def test_put_fit_nan_accept_median_m_is_400(
    hq_server: RasterChartViewerServer,
) -> None:
    """`accept_median_m`/`accept_max_m` are compared against a gate
    threshold with a bare `>` (`_handle_put_fit`); `nan > threshold` is
    `False`, so a NaN here must never reach that comparison looking like
    a passing value. `chartfit.parse_fit`'s own `_is_finite_number`
    check is what actually closes this -- already in place, not part of
    this batch's fix -- and `_read_json_body`'s `_reject_json_constants`
    closes it a layer earlier still, before `parse_fit` ever runs."""
    status, _body = _request(
        hq_server,
        "PUT",
        "/api/v1/fits/Syria/32m",
        body=_fit_body(accept_median_m=float("nan")),
    )
    assert status == 400


def test_put_fit_disabled_when_server_has_no_fits_dir(
    running_server: RasterChartViewerServer,
) -> None:
    status, body = _request(
        running_server, "PUT", "/api/v1/fits/Syria/32m", body=_fit_body()
    )
    assert status == 404
    assert body["error"] == "fits_not_enabled"
