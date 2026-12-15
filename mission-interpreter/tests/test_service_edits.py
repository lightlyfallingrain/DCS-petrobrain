"""MI-10 (`plans/kneeboard-sync/plan.md` Stage 5 and its amendments U1, U3,
A1, A2, A5, A7): the pilot's brief and Navigation-plan edits held by the MI
service on disk, per mission key, shared by every device showing the brief.

DCS World video game add-on (Mi-24P), single-player; nothing here touches
real hardware.

Store half first (`ReadingStore.load_edits`/`save_edits`/
`save_brief_section`/`clear`), then the HTTP routes end to end."""

from __future__ import annotations

import http.client
import io
import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from runtime.route_read import CompactRoutePoint, RouteRead
from service.runs import RunManager
from service.server import (
    _MAX_BRIEF_SECTION_BODY_BYTES,
    _MAX_NAV_EDIT_WAYPOINTS,
    MissionInterpreterServer,
)
from service.store import (
    MAX_BRIEF_SECTIONS,
    EditsFileError,
    ReadingStore,
    is_valid_section_id,
)

_KEY = "a" * 64
_OTHER_KEY = "b" * 64


def _nav(rows: int = 1) -> dict[str, Any]:
    return {
        "rows": [
            {"place_name": f"P{i}", "mgrs": None, "edited": True} for i in range(rows)
        ],
        "recomputed": [{"index": i} for i in range(rows + 1)],
    }


# -- store ---------------------------------------------------------------


def test_unseen_key_reads_revision_zero_and_writes_nothing(tmp_path: Path) -> None:
    store = ReadingStore(tmp_path)

    assert store.load_edits(_KEY, "brief") == (0, None)
    assert store.load_edits(_KEY, "nav") == (0, None)
    assert not (tmp_path / _KEY).exists()


def test_nav_document_round_trips_and_every_write_bumps_the_revision(
    tmp_path: Path,
) -> None:
    store = ReadingStore(tmp_path)

    assert store.save_edits(_KEY, "nav", _nav(2)) == 1
    assert store.load_edits(_KEY, "nav") == (1, _nav(2))
    assert store.save_edits(_KEY, "nav", _nav(3)) == 2
    # A1: Reset is a write too, so another device's poll sees it.
    assert store.save_edits(_KEY, "nav", None) == 3
    assert store.load_edits(_KEY, "nav") == (3, None)


def test_edits_survive_a_new_store_instance(tmp_path: Path) -> None:
    ReadingStore(tmp_path).save_edits(_KEY, "nav", _nav())
    ReadingStore(tmp_path).save_brief_section(_KEY, "threat", {"text": "SA-8 east"})

    restarted = ReadingStore(tmp_path)
    assert restarted.load_edits(_KEY, "nav") == (1, _nav())
    assert restarted.load_edits(_KEY, "brief") == (1, {"threat": {"text": "SA-8 east"}})


def test_edits_are_per_mission_key(tmp_path: Path) -> None:
    store = ReadingStore(tmp_path)
    store.save_brief_section(_KEY, "comms", {"text": "A"})

    assert store.load_edits(_OTHER_KEY, "brief") == (0, None)


def test_a_brief_section_write_leaves_every_other_section_as_stored(
    tmp_path: Path,
) -> None:
    """U3: the desktop edits Threats, the tablet (which never saw that)
    then writes Comms -- Threats must still be the desktop's."""
    store = ReadingStore(tmp_path)
    store.save_brief_section(_KEY, "threat", {"text": "desktop"})
    store.save_brief_section(_KEY, "comms", {"text": "tablet"})

    _, edits = store.load_edits(_KEY, "brief")
    assert edits == {"threat": {"text": "desktop"}, "comms": {"text": "tablet"}}


def test_removing_a_brief_section_keeps_the_others(tmp_path: Path) -> None:
    store = ReadingStore(tmp_path)
    store.save_brief_section(_KEY, "threat", {"text": "x"})
    store.save_brief_section(_KEY, "comms", {"text": "y"})

    assert store.save_brief_section(_KEY, "threat", None) == 3
    assert store.load_edits(_KEY, "brief") == (3, {"comms": {"text": "y"}})


@pytest.mark.parametrize(
    "section_id", ["", "Threat", "1abc", "a/b", "../x", "mission\n", "a" * 33]
)
def test_malformed_section_id_is_refused(tmp_path: Path, section_id: str) -> None:
    store = ReadingStore(tmp_path)

    assert not is_valid_section_id(section_id)
    with pytest.raises(ValueError, match="section id"):
        store.save_brief_section(_KEY, section_id, {"text": "x"})
    assert not (tmp_path / _KEY).exists()


def test_brief_sections_are_capped_but_an_existing_one_can_still_change(
    tmp_path: Path,
) -> None:
    store = ReadingStore(tmp_path)
    for i in range(MAX_BRIEF_SECTIONS):
        store.save_brief_section(_KEY, f"s{i}", {"text": str(i)})

    with pytest.raises(ValueError, match="sections"):
        store.save_brief_section(_KEY, "onemore", {"text": "x"})
    store.save_brief_section(_KEY, "s0", {"text": "changed"})
    _, edits = store.load_edits(_KEY, "brief")
    assert edits["s0"] == {"text": "changed"}


def test_concurrent_section_writes_lose_nothing(tmp_path: Path) -> None:
    store = ReadingStore(tmp_path)
    count = 24

    def write(i: int) -> None:
        store.save_brief_section(_KEY, f"s{i}", {"text": str(i)})

    threads = [threading.Thread(target=write, args=(i,)) for i in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    revision, edits = store.load_edits(_KEY, "brief")
    assert revision == count
    assert len(edits) == count


@pytest.mark.parametrize(
    "content",
    [b"not json", b"[]", b'{"revision": "1", "edits": {}}', b'{"revision": -1}'],
)
def test_an_unreadable_stored_file_is_an_edits_file_error(
    tmp_path: Path, content: bytes
) -> None:
    (tmp_path / _KEY).mkdir()
    (tmp_path / _KEY / "nav-edits.json").write_bytes(content)
    store = ReadingStore(tmp_path)

    with pytest.raises(EditsFileError):
        store.load_edits(_KEY, "nav")
    with pytest.raises(EditsFileError):
        store.save_edits(_KEY, "nav", _nav())


def test_clear_keeps_the_pilots_edits(tmp_path: Path) -> None:
    """A7: `--rebuild` re-reads the mission; the plan belongs to the
    mission, not to that reading."""
    store = ReadingStore(tmp_path)
    store.save_miz(_KEY, b"miz bytes")
    store.save_edits(_KEY, "nav", _nav())
    store.save_brief_section(_KEY, "threat", {"text": "x"})

    assert store.clear(_KEY) is True

    assert store.load_miz(_KEY) is None
    assert store.load_meta(_KEY) is None
    assert store.load_edits(_KEY, "nav") == (1, _nav())
    assert store.load_edits(_KEY, "brief") == (1, {"threat": {"text": "x"}})


def test_clear_with_no_edits_removes_the_key_directory(tmp_path: Path) -> None:
    store = ReadingStore(tmp_path)
    store.save_miz(_KEY, b"miz bytes")

    assert store.clear(_KEY) is True
    assert not (tmp_path / _KEY).exists()


# -- HTTP ----------------------------------------------------------------


@pytest.fixture
def server(tmp_path: Path) -> Iterator[tuple[str, Path]]:
    readings = tmp_path / "readings"
    store = ReadingStore(readings)
    # `_KEY` is a mission the service knows (writes need one); `_OTHER_KEY`
    # is not.
    store.save_route(
        _KEY,
        RouteRead(
            route=(CompactRoutePoint(index=0, x=1.0, y=2.0, place_name=None),),
            start_kind="cold",
        ),
    )
    # No route here reaches world-model or Ollama; unroutable URLs make
    # any accidental call fail loudly rather than hang.
    manager = RunManager(
        store,
        world_model_url="http://127.0.0.1:9",
        ollama_model="unused",
        ollama_url="http://127.0.0.1:9",
        console_output=io.StringIO(),
    )
    with MissionInterpreterServer(store, manager, host="127.0.0.1", port=0) as srv:
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        yield f"http://127.0.0.1:{srv.port}", readings


def _call(
    base_url: str, method: str, path: str, body: bytes | None = None
) -> tuple[int, Any]:
    request = urllib.request.Request(f"{base_url}{path}", data=body, method=method)
    if body is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _json(value: Any) -> bytes:
    return json.dumps(value).encode("utf-8")


def _no_edit_files(readings: Path, key: str = _KEY) -> bool:
    return not any(
        (readings / key / name).exists()
        for name in ("brief-edits.json", "nav-edits.json")
    )


def test_get_for_an_unseen_key_is_revision_zero_and_creates_nothing(
    server: tuple[str, Path],
) -> None:
    base, readings = server

    assert _call(base, "GET", f"/missions/{_OTHER_KEY}/edits/brief") == (
        200,
        {"revision": 0, "edits": None},
    )
    assert _call(base, "GET", f"/missions/{_OTHER_KEY}/edits/nav") == (
        200,
        {"revision": 0, "edits": None},
    )
    assert not (readings / _OTHER_KEY).exists()
    # A known mission with nothing edited yet reads the same, and writes nothing.
    assert _call(base, "GET", f"/missions/{_KEY}/edits/brief") == (
        200,
        {"revision": 0, "edits": None},
    )
    assert _no_edit_files(readings)


def test_brief_section_put_get_and_since(server: tuple[str, Path]) -> None:
    base, _ = server
    path = f"/missions/{_KEY}/edits/brief"

    assert _call(base, "PUT", f"{path}/threat", _json({"text": "SA-8"})) == (
        200,
        {"revision": 1},
    )
    assert _call(base, "GET", path) == (
        200,
        {"revision": 1, "edits": {"threat": {"text": "SA-8"}}},
    )
    # A2: unchanged since the caller's revision -> the revision alone.
    assert _call(base, "GET", f"{path}?since=1") == (200, {"revision": 1})
    assert _call(base, "GET", f"{path}?since=0") == (
        200,
        {"revision": 1, "edits": {"threat": {"text": "SA-8"}}},
    )


def test_two_devices_writing_different_sections_keep_both(
    server: tuple[str, Path],
) -> None:
    base, _ = server
    path = f"/missions/{_KEY}/edits/brief"
    _call(base, "PUT", f"{path}/threat", _json({"text": "desktop"}))
    _call(base, "PUT", f"{path}/comms", _json({"text": "tablet"}))

    _, body = _call(base, "GET", path)
    assert body["edits"] == {"threat": {"text": "desktop"}, "comms": {"text": "tablet"}}


def test_brief_section_delete_is_the_reset(server: tuple[str, Path]) -> None:
    base, _ = server
    path = f"/missions/{_KEY}/edits/brief"
    _call(base, "PUT", f"{path}/threat", _json({"text": "x"}))

    assert _call(base, "DELETE", f"{path}/threat") == (200, {"revision": 2})
    assert _call(base, "GET", path) == (200, {"revision": 2, "edits": {}})


def test_nav_put_get_delete(server: tuple[str, Path]) -> None:
    base, _ = server
    path = f"/missions/{_KEY}/edits/nav"

    assert _call(base, "PUT", path, _json(_nav(2))) == (200, {"revision": 1})
    assert _call(base, "GET", path) == (200, {"revision": 1, "edits": _nav(2)})
    assert _call(base, "DELETE", path) == (200, {"revision": 2})
    # The reset shows as a change to a device polling at revision 1.
    assert _call(base, "GET", f"{path}?since=1") == (
        200,
        {"revision": 2, "edits": None},
    )


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PUT", "/missions/{key}/edits/brief"),  # brief is written per section
        ("DELETE", "/missions/{key}/edits/brief"),
        ("PUT", "/missions/{key}/edits/nav/threat"),  # nav has no sections
        ("GET", "/missions/{key}/edits/brief/threat"),  # reads are whole
    ],
)
def test_wrong_shaped_edit_paths_are_404(
    server: tuple[str, Path], method: str, path: str
) -> None:
    base, readings = server
    body = _json({"text": "x"}) if method == "PUT" else None

    status, _ = _call(base, method, path.format(key=_KEY), body)
    assert status == 404
    assert _no_edit_files(readings)


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/missions/nothex/edits/brief", None),
        ("PUT", "/missions/nothex/edits/brief/threat", b'{"text": "x"}'),
        ("PUT", "/missions/{key}/edits/brief/Threat", b'{"text": "x"}'),
        ("GET", "/missions/{key}/edits/brief?since=-1", None),
        ("GET", "/missions/{key}/edits/nav?since=abc", None),
        ("PUT", "/missions/{key}/edits/brief/threat", b'"just a string"'),
        ("PUT", "/missions/{key}/edits/brief/threat", b"null"),
        ("PUT", "/missions/{key}/edits/brief/threat", b"{not json"),
        ("PUT", "/missions/{key}/edits/brief/threat", b'{"text": NaN}'),
        ("PUT", "/missions/{key}/edits/brief/threat", b'{"n": -Infinity}'),
        (
            "PUT",
            "/missions/{key}/edits/nav",
            b'{"rows": [{"x": 1e999}], "recomputed": []}',
        ),
        ("PUT", "/missions/{key}/edits/nav", b'{"rows": []}'),
        ("PUT", "/missions/{key}/edits/nav", b"[]"),
        ("PUT", "/missions/{key}/edits/nav", b"null"),
    ],
)
def test_bad_requests_are_400_and_store_nothing(
    server: tuple[str, Path], method: str, path: str, body: bytes | None
) -> None:
    base, readings = server

    status, response = _call(base, method, path.format(key=_KEY), body)
    assert status == 400, response
    assert _no_edit_files(readings)


def test_nav_rows_past_the_waypoint_cap_are_400(server: tuple[str, Path]) -> None:
    base, readings = server

    status, _ = _call(
        base,
        "PUT",
        f"/missions/{_KEY}/edits/nav",
        _json(_nav(_MAX_NAV_EDIT_WAYPOINTS + 1)),
    )
    assert status == 400
    assert _no_edit_files(readings)
    # The cap itself is accepted.
    status, _ = _call(
        base, "PUT", f"/missions/{_KEY}/edits/nav", _json(_nav(_MAX_NAV_EDIT_WAYPOINTS))
    )
    assert status == 200


def test_an_over_cap_brief_body_is_400_not_a_connection_reset(
    server: tuple[str, Path],
) -> None:
    base, readings = server
    host, port = base.removeprefix("http://").split(":")
    body = _json({"text": "x" * _MAX_BRIEF_SECTION_BODY_BYTES})

    connection = http.client.HTTPConnection(host, int(port))
    connection.request(
        "PUT",
        f"/missions/{_KEY}/edits/brief/threat",
        body=body,
        headers={"Content-Type": "application/json"},
    )
    response = connection.getresponse()
    assert response.status == 400
    assert b"Content-Length" in response.read()
    connection.close()
    assert _no_edit_files(readings)


def test_an_unreadable_stored_file_is_500_not_a_crash(server: tuple[str, Path]) -> None:
    base, readings = server
    (readings / _KEY).mkdir(parents=True, exist_ok=True)
    (readings / _KEY / "brief-edits.json").write_bytes(b"not json")

    assert _call(base, "GET", f"/missions/{_KEY}/edits/brief")[0] == 500
    assert (
        _call(
            base, "PUT", f"/missions/{_KEY}/edits/brief/threat", _json({"text": "x"})
        )[0]
        == 500
    )
    # The bad file is left for a human to look at, not overwritten.
    assert (readings / _KEY / "brief-edits.json").read_bytes() == b"not json"


def test_the_page_loads_the_sync_core_and_it_is_served(
    server: tuple[str, Path],
) -> None:
    base, _ = server
    with urllib.request.urlopen(f"{base}/") as response:
        assert b'<script src="edit-sync.js"></script>' in response.read()
    with urllib.request.urlopen(f"{base}/edit-sync.js") as response:
        assert response.status == 200
        assert response.headers["Content-Type"] == "application/javascript"
        assert b"window.PetrobrainEditSync = core" in response.read()


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("PUT", "/missions/{key}/edits/brief/threat", b'{"text": "x"}'),
        ("DELETE", "/missions/{key}/edits/brief/threat", None),
        ("PUT", "/missions/{key}/edits/nav", None),
        ("DELETE", "/missions/{key}/edits/nav", None),
    ],
)
def test_writes_for_a_key_with_no_stored_mission_are_404_and_store_nothing(
    server: tuple[str, Path], method: str, path: str, body: bytes | None
) -> None:
    """Security pass, user choice "C" (2026-12-15): no edit files under an
    invented key."""
    base, readings = server
    if method == "PUT" and body is None:
        body = _json(_nav())

    status, _ = _call(base, method, path.format(key=_OTHER_KEY), body)
    assert status == 404
    assert not (readings / _OTHER_KEY).exists()
