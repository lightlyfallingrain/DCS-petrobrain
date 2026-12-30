"""Tests for `api.server.WorldModelAPIServer`'s `world_model_dir` mode: a
per-request theatre swap over two small fixture regions, an unknown
theatre, a registered-but-unbuilt theatre, a built-region mismatch, and
path injection through the mission's theatre field -- the theatre is
checked to be a plain name before any path or SQLite URI is ever built --
and an unregistered terrain answered from its store's fitted projection
(WM-M17).

Mirrors `test_api.py`'s fixture-store-building pattern (`store.writer`
directly, no real DCS/OSM raw files)."""

from __future__ import annotations

import json
import sqlite3
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

import dcs_coords
from api.server import WorldModelAPIServer
from dcs_coords import dcs_to_wgs84
from dcs_coords.mgrs import wgs84_to_mgrs
from dcs_coords.projections import THEATRE_PROJECTIONS
from gather.ingest import ingest_cell
from gather.runner import theatre_probe_path
from probe_store.writer import open_probe_store
from store.models import Region, StoredFeature
from store.schema import SCHEMA_VERSION
from store.theatre import write_projection
from store.writer import insert_features, insert_region, open_for_build

_SYRIA = "Syria"
_AFGHANISTAN = "Afghanistan"


def _build_store(db_path: Path, theatre: str, place_name: str) -> None:
    conn = open_for_build(db_path)
    insert_region(
        conn,
        Region(
            name=theatre.lower(),
            theatre=theatre,
            centre_x=0.0,
            centre_z=0.0,
            half_extent_x_m=10000.0,
            half_extent_z_m=10000.0,
            built_at="2026-09-04T00:00:00+00:00",
        ),
    )
    insert_features(
        conn,
        [
            StoredFeature(
                kind="named_place",
                geom_type="Point",
                geometry=[(100.0, 200.0)],
                name=place_name,
                subtype=None,
                tags={"display_name": place_name},
                source_id=None,
                source_ref=place_name,
                provenance={"geometry": "dcs", "name": "dcs"},
                confidence={"geometry": "medium", "name": "high"},
                position_uncertainty_m=1300.0,
            ),
        ],
    )
    conn.close()


@pytest.fixture
def world_model_dir(tmp_path: Path) -> Path:
    _build_store(tmp_path / "syria-full.sqlite", _SYRIA, "Jablah")
    _build_store(tmp_path / "afghanistan-full.sqlite", _AFGHANISTAN, "Kabul")
    return tmp_path


@pytest.fixture
def running_server(world_model_dir: Path) -> Iterator[WorldModelAPIServer]:
    server = WorldModelAPIServer(
        world_model_dir=world_model_dir, host="127.0.0.1", port=0
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.close()
        thread.join(timeout=5)


def _get(server: WorldModelAPIServer, path: str) -> tuple[int, object]:
    url = f"http://127.0.0.1:{server.port}{path}"
    try:
        with urllib.request.urlopen(url) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_describe_position_swaps_store_per_request_theatre(
    running_server: WorldModelAPIServer,
) -> None:
    status, syria_body = _get(
        running_server, f"/describe_position?x=0&z=0&theatre={_SYRIA}"
    )
    assert status == 200

    status, afghanistan_body = _get(
        running_server, f"/describe_position?x=0&z=0&theatre={_AFGHANISTAN}"
    )
    assert status == 200

    # Different theatres resolve to genuinely different stores -- their
    # region centres (planted at the same local x/z=0,0 but different
    # TmercParams) give different lat/lon.
    assert syria_body["lat"] != afghanistan_body["lat"]


def test_case_variants_of_a_theatre_share_one_connection(
    running_server: WorldModelAPIServer,
) -> None:
    for theatre in (_SYRIA, _SYRIA.upper(), _SYRIA.lower()):
        status, _body = _get(
            running_server, f"/describe_position?x=0&z=0&theatre={theatre}"
        )
        assert status == 200
    cache = running_server._theatre_cache
    assert cache is not None and len(cache._connections) == 1


def test_find_place_by_name_swaps_store_per_request_theatre(
    running_server: WorldModelAPIServer,
) -> None:
    status, syria_matches = _get(
        running_server, f"/find_place_by_name?text=Jablah&theatre={_SYRIA}"
    )
    assert status == 200
    assert any(match["name"] == "Jablah" for match in syria_matches)

    status, afghanistan_matches = _get(
        running_server, f"/find_place_by_name?text=Jablah&theatre={_AFGHANISTAN}"
    )
    assert status == 200
    assert afghanistan_matches == []  # "Jablah" isn't in the Afghanistan store


def test_find_place_by_name_requires_theatre_in_multi_theatre_mode(
    running_server: WorldModelAPIServer,
) -> None:
    status, body = _get(running_server, "/find_place_by_name?text=Jablah")
    assert status == 400
    assert "theatre" in body["error"]


def test_line_of_sight_requires_theatre_and_swaps_store(
    running_server: WorldModelAPIServer,
) -> None:
    status, _ = _get(
        running_server,
        f"/line_of_sight?ox=0&oz=0&oalt=100&tx=100&tz=100&talt=100&theatre={_SYRIA}",
    )
    assert status == 200


def test_unknown_theatre_is_400_not_a_crash(
    running_server: WorldModelAPIServer,
) -> None:
    status, body = _get(running_server, "/describe_position?x=0&z=0&theatre=Narnia")
    assert status == 400
    assert "not built" in body["error"]


def test_registered_but_unbuilt_theatre_is_400(
    running_server: WorldModelAPIServer,
) -> None:
    # "Caucasus" is a real THEATRE_PROJECTIONS entry, but no
    # caucasus-full.sqlite exists under world_model_dir.
    status, body = _get(running_server, "/describe_position?x=0&z=0&theatre=Caucasus")
    assert status == 400
    assert "not built" in body["error"]


def test_built_region_theatre_mismatch_is_400(
    world_model_dir: Path,
) -> None:
    # A store built for Syria, but filed under Afghanistan's own expected
    # path -- the built-region guard must catch this even though the
    # filename alone looks right.
    mismatched_path = world_model_dir / "mismatch-full.sqlite"
    _build_store(mismatched_path, _SYRIA, "Jablah")
    (world_model_dir / "kola-full.sqlite").unlink(missing_ok=True)
    mismatched_path.replace(world_model_dir / "kola-full.sqlite")

    server = WorldModelAPIServer(
        world_model_dir=world_model_dir, host="127.0.0.1", port=0
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, body = _get(server, "/describe_position?x=0&z=0&theatre=Kola")
        assert status == 400
        assert "was built for theatre" in body["error"]
    finally:
        server.close()
        thread.join(timeout=5)


def test_path_shaped_theatre_is_rejected_before_any_path_is_built(
    running_server: WorldModelAPIServer, world_model_dir: Path
) -> None:
    before = set(world_model_dir.iterdir())
    malicious = urllib.parse.quote("../../../etc/passwd", safe="")

    status, body = _get(
        running_server, f"/describe_position?x=0&z=0&theatre={malicious}"
    )

    assert status == 400
    assert "not a theatre name" in body["error"]
    # No file was created or touched anywhere under world_model_dir --
    # the name check happens before any path is built at all
    # (`_TheatreConnectionCache.resolve`, `api/server.py`).
    assert set(world_model_dir.iterdir()) == before


def test_sqlite_uri_injection_theatre_is_rejected(
    running_server: WorldModelAPIServer,
) -> None:
    """A `theatre` value containing a bare `?` could otherwise truncate
    the SQLite URI and let an injected `mode=rwc` override the code's own
    `?mode=ro` (the exact exploit the security memory `project_mission_
    theatre_field_unsanitized_into_path_and_sqlite_uri` demonstrated) --
    rejected as no theatre name, before a URI is ever built."""
    malicious = urllib.parse.quote("Syria?mode=rwc", safe="")

    status, body = _get(
        running_server, f"/describe_position?x=0&z=0&theatre={malicious}"
    )

    assert status == 400
    assert "not a theatre name" in body["error"]


def test_an_unregistered_terrain_answers_from_its_fitted_projection(
    world_model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its store carries the projection (WM-M17); without one the theatre
    is refused. `/projection` hands the parameters to mission-interpreter."""
    monkeypatch.setattr(dcs_coords, "_REGISTERED", {})
    _build_store(world_model_dir / "elsewhere-full.sqlite", "Elsewhere", "Nowhere")
    _build_store(world_model_dir / "bare-full.sqlite", "Bare", "Nothing")
    store = sqlite3.connect(world_model_dir / "elsewhere-full.sqlite")
    fitted = replace(THEATRE_PROJECTIONS["Syria"], confidence="fitted", source="test")
    write_projection(store, fitted)
    store.close()
    server = WorldModelAPIServer(
        world_model_dir=world_model_dir, host="127.0.0.1", port=0
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, body = _get(server, "/describe_position?x=100&z=200&theatre=Elsewhere")
        assert status == 200, body
        status, body = _get(server, "/projection?theatre=Elsewhere")
        assert status == 200
        assert body["central_meridian"] == 39  # type: ignore[index]
        assert body["confidence"] == "fitted"  # type: ignore[index]
        status, body = _get(server, "/projection?theatre=Syria")
        assert status == 200 and body["confidence"] == "confirmed"  # type: ignore[index]
        status, body = _get(server, "/describe_position?x=0&z=0&theatre=Bare")
        assert status == 400 and "no projection" in body["error"]  # type: ignore[index]
        # The mission may spell the terrain in another case than its store.
        status, body = _get(server, "/describe_position?x=100&z=200&theatre=ELSEWHERE")
        assert status == 200, body
    finally:
        server.close()
        thread.join(timeout=5)
        dcs_coords._dcs_to_wgs84_transformer.cache_clear()
        dcs_coords._wgs84_to_dcs_transformer.cache_clear()


def test_mgrs_to_position_requires_theatre_and_swaps_store(
    running_server: WorldModelAPIServer,
) -> None:
    lat, lon = dcs_to_wgs84(_SYRIA, 100.0, 200.0)
    mgrs = urllib.parse.quote(wgs84_to_mgrs(lat, lon))

    status, body = _get(running_server, f"/mgrs_to_position?mgrs={mgrs}")
    assert status == 400
    assert "theatre" in body["error"]

    status, body = _get(
        running_server, f"/mgrs_to_position?mgrs={mgrs}&theatre={_SYRIA}"
    )
    assert status == 200
    assert abs(body["x"] - 100.0) < 2.0
    assert abs(body["z"] - 200.0) < 2.0


def test_connection_is_cached_not_reopened_per_request(
    running_server: WorldModelAPIServer, world_model_dir: Path
) -> None:
    status, _ = _get(running_server, f"/describe_position?x=0&z=0&theatre={_SYRIA}")
    assert status == 200

    # Remove the on-disk file after the first successful request -- a
    # second request for the same theatre must still succeed, proving the
    # connection opened on the first request is cached and reused, not
    # reopened from the (now-missing) path.
    (world_model_dir / "syria-full.sqlite").unlink()

    status, _ = _get(running_server, f"/describe_position?x=0&z=0&theatre={_SYRIA}")
    assert status == 200


def test_store_at_another_schema_version_is_400_and_says_so(
    world_model_dir: Path,
) -> None:
    # WM-M11 Stage 5: a store that exists but was built at another
    # `SCHEMA_VERSION` is refused at open, with its own wording.
    kola_path = world_model_dir / "kola-full.sqlite"
    kola_path.unlink(missing_ok=True)
    _build_store(kola_path, "Kola", "Murmansk")
    conn = sqlite3.connect(kola_path)
    conn.execute("UPDATE meta SET value = '1' WHERE key = 'schema_version'")
    conn.commit()
    conn.close()

    server = WorldModelAPIServer(
        world_model_dir=world_model_dir, host="127.0.0.1", port=0
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, body = _get(server, "/describe_position?x=0&z=0&theatre=Kola")
        assert status == 400
        assert isinstance(body, dict)
        assert "unusable" in body["error"]
        assert "rebuild the database" in body["error"]
    finally:
        server.close()
        thread.join(timeout=5)


def test_describe_position_answers_from_gathered_cells(
    running_server: WorldModelAPIServer, world_model_dir: Path
) -> None:
    # WM-M12 end to end on the world-model side: a cell stored by the
    # gatherer is what the API answers with, from the theatre's own probe
    # store, with no --probe-db flag.
    conn = open_probe_store(
        theatre_probe_path(world_model_dir, _SYRIA), _SYRIA, SCHEMA_VERSION
    )
    ingest_cell(conn, "37S BU 1-1-1-1", [(2, 3, 1)], [412.5], [1], None)
    conn.close()

    status, body = _get(
        running_server, f"/describe_position?x=200&z=300&theatre={_SYRIA}"
    )
    assert status == 200
    assert body["elevation"]["dcs_m"] == 412.5
    assert body["elevation"]["source"] == "probe"
    assert body["elevation"]["coverage"] == "queried_with_data"
    assert body["surface_type"]["value"] == "LAND"

    status, body = _get(
        running_server, f"/describe_position?x=900&z=300&theatre={_SYRIA}"
    )
    assert status == 200
    assert body["elevation"]["source"] != "probe"
