"""Tests for `service.store.ReadingStore`: store
round-trip, bad key rejection, atomicity, and the "another SCHEMA_VERSION
is not current" rule."""

from __future__ import annotations

from pathlib import Path

import pytest

from runtime.compact import RuntimeMissionUnderstanding
from runtime.route_read import CompactRoutePoint, RouteRead
from schema.tags import Tagged
from schema.understanding import SCHEMA_VERSION, MissionUnderstanding, Ownship
from service.store import ReadingStore, is_valid_key

_VALID_KEY = "a" * 64
_OTHER_VALID_KEY = "b" * 64


def _route_read() -> RouteRead:
    return RouteRead(
        route=(CompactRoutePoint(index=0, x=1.0, y=2.0, place_name=None),),
        start_kind="cold",
    )


def _understanding() -> MissionUnderstanding:
    return MissionUnderstanding(
        schema_version=SCHEMA_VERSION,
        theatre=Tagged(
            value="Syria", epistemic_status="FACT", basis=("miz:mission.theatre",)
        ),
        ownship=Tagged(
            value=Ownship(aircraft="Mi-24P", flight="Hip-1", role=None),
            epistemic_status="FACT",
            basis=("miz:unit.skill",),
        ),
        route=Tagged(value=(), epistemic_status="FACT", basis=("miz:group.route",)),
    )


def _compact() -> RuntimeMissionUnderstanding:
    return RuntimeMissionUnderstanding(
        schema_version=SCHEMA_VERSION,
        theatre=Tagged(
            value="Syria", epistemic_status="FACT", basis=("miz:mission.theatre",)
        ),
        ownship=Tagged(value="Mi-24P (Hip-1)", epistemic_status="FACT", basis=()),
        narrative=Tagged(value=None, epistemic_status="UNKNOWN", basis=()),
    )


def test_is_valid_key() -> None:
    assert is_valid_key(_VALID_KEY)
    assert not is_valid_key("too-short")
    assert not is_valid_key("A" * 64)  # uppercase not accepted
    assert not is_valid_key("g" * 64)  # not hex
    assert not is_valid_key("")


def test_bad_key_rejected_before_naming_a_directory(tmp_path: Path) -> None:
    store = ReadingStore(tmp_path)

    with pytest.raises(ValueError, match="not a valid mission key"):
        store.has_route("../escape")
    with pytest.raises(ValueError):
        store.save_miz("not-hex", b"data")
    with pytest.raises(ValueError):
        store.save_route("short", _route_read())

    # Nothing was created under `tmp_path` for any rejected key.
    assert list(tmp_path.iterdir()) == []


def test_miz_round_trip(tmp_path: Path) -> None:
    store = ReadingStore(tmp_path)
    data = b"fake .miz bytes"

    assert store.load_miz(_VALID_KEY) is None
    store.save_miz(_VALID_KEY, data, source_path="C:/missions/foo.miz")
    assert store.load_miz(_VALID_KEY) == data
    meta = store.load_meta(_VALID_KEY)
    assert meta is not None
    assert meta["source_path"] == "C:/missions/foo.miz"
    assert meta["size_bytes"] == len(data)
    assert meta["schema_version"] == SCHEMA_VERSION


def test_route_round_trip(tmp_path: Path) -> None:
    store = ReadingStore(tmp_path)
    route = _route_read()

    assert not store.has_route(_VALID_KEY)
    assert store.load_route(_VALID_KEY) is None

    store.save_route(_VALID_KEY, route)

    assert store.has_route(_VALID_KEY)
    loaded = store.load_route(_VALID_KEY)
    assert loaded is not None
    assert loaded["start_kind"] == "cold"
    assert loaded["route"][0]["x"] == 1.0
    assert loaded["route"][0]["y"] == 2.0


def test_reading_requires_a_stored_route_first(tmp_path: Path) -> None:
    store = ReadingStore(tmp_path)

    with pytest.raises(ValueError, match="no stored route"):
        store.save_reading(
            _VALID_KEY,
            compact=_compact(),
            full=_understanding(),
            model="inkling-2-mini:latest",
            questions="none",
        )


def test_reading_round_trip(tmp_path: Path) -> None:
    store = ReadingStore(tmp_path)
    store.save_route(_VALID_KEY, _route_read())

    assert not store.has_reading(_VALID_KEY)
    assert store.load_reading(_VALID_KEY) is None

    store.save_reading(
        _VALID_KEY,
        compact=_compact(),
        full=_understanding(),
        model="inkling-2-mini:latest",
        questions="answered",
    )

    assert store.has_reading(_VALID_KEY)
    reading = store.load_reading(_VALID_KEY)
    assert reading is not None
    assert reading["schema_version"] == SCHEMA_VERSION
    assert reading["theatre"]["value"] == "Syria"

    understanding = store.load_understanding(_VALID_KEY)
    assert understanding is not None
    assert understanding["ownship"]["value"]["aircraft"] == "Mi-24P"

    meta = store.load_meta(_VALID_KEY)
    assert meta is not None
    assert meta["model"] == "inkling-2-mini:latest"
    assert meta["questions"] == "answered"


def test_stale_schema_version_reading_is_not_current(tmp_path: Path) -> None:
    store = ReadingStore(tmp_path)
    store.save_route(_VALID_KEY, _route_read())
    store.save_reading(
        _VALID_KEY,
        compact=_compact(),
        full=_understanding(),
        model="inkling-2-mini:latest",
        questions="none",
    )
    assert store.has_reading(_VALID_KEY)  # file exists...

    # ...but a different build's SCHEMA_VERSION makes it "not current",
    # the exact same signal a missing reading gives.
    reading_path = tmp_path / _VALID_KEY / "reading.json"
    reading_path.write_text(
        reading_path.read_text().replace(
            f'"schema_version": {SCHEMA_VERSION}', '"schema_version": -1'
        )
    )

    assert store.load_reading(_VALID_KEY) is None


def test_stale_schema_warning_logged_once_per_key(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Every status poll reads the reading twice, so a stale reading must
    not log on every read (seen live: it flooded the console and buried
    the run's output)."""
    key_dir = tmp_path / _VALID_KEY
    key_dir.mkdir()
    (key_dir / "reading.json").write_text('{"schema_version": -1}')
    store = ReadingStore(tmp_path)

    with caplog.at_level("WARNING"):
        for _ in range(5):
            assert store.load_reading(_VALID_KEY) is None
            assert not store.has_reading(_VALID_KEY)

    stale = [r for r in caplog.records if "treating as not current" in r.message]
    assert len(stale) == 1


def test_keys_do_not_collide(tmp_path: Path) -> None:
    store = ReadingStore(tmp_path)
    store.save_miz(_VALID_KEY, b"first")
    store.save_miz(_OTHER_VALID_KEY, b"second")

    assert store.load_miz(_VALID_KEY) == b"first"
    assert store.load_miz(_OTHER_VALID_KEY) == b"second"


def test_atomic_write_leaves_no_temp_file_behind(tmp_path: Path) -> None:
    store = ReadingStore(tmp_path)
    store.save_miz(_VALID_KEY, b"data")

    leftovers = [
        p for p in (tmp_path / _VALID_KEY).iterdir() if p.name.endswith(".tmp")
    ]
    assert leftovers == []
