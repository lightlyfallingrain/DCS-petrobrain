"""Tests for `service.runs.RunManager` against a pre-`SCHEMA_VERSION`-bump
stored reading: `ReadingStore.has_reading` must be schema-version aware,
or `RunManager.state_of`/`request_full` would report a stale reading as
"done" forever and never queue a fresh run. Neither
`test_service_store.py` (which only exercises `ReadingStore` in
isolation) nor `test_service_server.py` (which never stores a reading
under anything but the current `SCHEMA_VERSION`) covers this path."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from runtime.route_read import RouteRead
from service.runs import RunManager
from service.store import ReadingStore

_VALID_KEY = "a" * 64


def _stale_reading_store(tmp_path: Path) -> ReadingStore:
    """A store holding a stored route plus a hand-built pre-bump reading
    -- `schema_version: 1`, none of the keys the fixed-template renderer
    needs. Written directly to disk, not via `ReadingStore.save_reading`,
    since that method always stamps the *current* `SCHEMA_VERSION` -- the
    whole point here is a reading from a build that predates it, which
    can only arise from an on-disk leftover."""
    store = ReadingStore(tmp_path)
    store.save_route(_VALID_KEY, RouteRead(route=(), start_kind="cold"))
    key_dir = tmp_path / _VALID_KEY
    (key_dir / "reading.json").write_text(json.dumps({"schema_version": 1}))
    (key_dir / "understanding.json").write_text(json.dumps({"schema_version": 1}))
    (key_dir / "meta.json").write_text(
        json.dumps({"key": _VALID_KEY, "model": "old-model", "questions": "none"})
    )
    return store


def _manager(store: ReadingStore) -> RunManager:
    return RunManager(
        store,
        # Unreachable on purpose -- a queued run may fail against these in
        # the background (daemon thread, never awaited by this test); this
        # test only checks the immediate decision `state_of`/`request_full`
        # make before any run starts, not that a run completes.
        world_model_url="http://127.0.0.1:1",
        ollama_model="unused",
        ollama_url="http://127.0.0.1:1",
        console_output=io.StringIO(),
    )


def test_state_of_does_not_report_a_stale_reading_as_done(tmp_path: Path) -> None:
    store = _stale_reading_store(tmp_path)
    assert not store.has_reading(_VALID_KEY)

    manager = _manager(store)

    assert manager.state_of(_VALID_KEY) != "done"
    assert manager.state_of(_VALID_KEY) == "route_ready"


def test_request_full_queues_a_fresh_run_for_a_stale_reading(
    tmp_path: Path,
) -> None:
    store = _stale_reading_store(tmp_path)
    manager = _manager(store)

    # A version-blind `has_reading` would see the leftover file,
    # `request_full` would return "done" immediately and never queue
    # anything -- the service would serve this near-empty stale reading
    # forever.
    state = manager.request_full(_VALID_KEY)
    assert state == "queued"


def test_run_never_asks_questions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """There is no console -- a run calls `interpret` with no console or
    question arguments at all."""
    from service import runs

    seen: list[dict[str, object]] = []

    def _fake_interpret(*_args: object, **kwargs: object) -> object:
        seen.append(dict(kwargs))
        raise RuntimeError("stop here")

    monkeypatch.setattr(runs, "interpret", _fake_interpret)
    manager = RunManager(
        ReadingStore(tmp_path),
        world_model_url="http://127.0.0.1:1",
        ollama_model="unused",
        ollama_url="http://127.0.0.1:1",
        console_output=io.StringIO(),
    )
    manager._records[_VALID_KEY] = runs._RunRecord(key=_VALID_KEY)
    manager._run_one(_VALID_KEY)
    assert manager._records[_VALID_KEY].state == "failed"
    assert set(seen[0]) == {"world_model_url", "ollama_model", "ollama_url"}


def _rebuild_manager(store: ReadingStore, *, rebuild: bool) -> RunManager:
    return RunManager(
        store,
        world_model_url="http://127.0.0.1:1",
        ollama_model="unused",
        ollama_url="http://127.0.0.1:1",
        console_output=io.StringIO(),
        rebuild=rebuild,
    )


def test_rebuild_clears_the_stored_reading_once_per_key(tmp_path: Path) -> None:
    """`--rebuild`: the first mission start of a key in this process
    deletes everything stored for it; a later start of the same key in
    the same process keeps what was rebuilt."""
    store = _stale_reading_store(tmp_path)
    manager = _rebuild_manager(store, rebuild=True)

    manager.clear_for_rebuild(_VALID_KEY)
    assert not (tmp_path / _VALID_KEY).exists()
    assert manager.state_of(_VALID_KEY) is None

    store.save_route(_VALID_KEY, RouteRead(route=(), start_kind="cold"))
    manager.clear_for_rebuild(_VALID_KEY)
    assert store.has_route(_VALID_KEY)


def test_no_rebuild_keeps_the_stored_reading(tmp_path: Path) -> None:
    store = _stale_reading_store(tmp_path)
    manager = _rebuild_manager(store, rebuild=False)

    manager.clear_for_rebuild(_VALID_KEY)
    assert (tmp_path / _VALID_KEY / "reading.json").exists()


def test_rebuild_on_unknown_key_is_harmless(tmp_path: Path) -> None:
    manager = _rebuild_manager(ReadingStore(tmp_path), rebuild=True)
    manager.clear_for_rebuild(_VALID_KEY)
    assert not (tmp_path / _VALID_KEY).exists()


def test_wp0_mgrs_resolves_once_then_reuses_the_cached_value(tmp_path: Path) -> None:
    """WP0 cannot change for the life of a run, so a second `wp0_mgrs`
    call for the same key must not call the resolver again."""
    store = ReadingStore(tmp_path)
    manager = _manager(store)
    calls: list[int] = []

    def _resolver() -> str | None:
        calls.append(1)
        return "37S BV 10000 10000"

    first = manager.wp0_mgrs(_VALID_KEY, _resolver)
    second = manager.wp0_mgrs(_VALID_KEY, _resolver)

    assert first == "37S BV 10000 10000"
    assert second == "37S BV 10000 10000"
    assert len(calls) == 1


def test_wp0_mgrs_re_resolves_after_a_new_run_of_the_same_key(tmp_path: Path) -> None:
    """A new `PUT` of the same mission key (`activate_mission`) is
    a new run -- the cached WP0 value from the previous run must not leak
    into it."""
    store = ReadingStore(tmp_path)
    manager = _manager(store)
    calls: list[str] = []

    def _resolver() -> str | None:
        calls.append(f"call-{len(calls)}")
        return calls[-1]

    first = manager.wp0_mgrs(_VALID_KEY, _resolver)
    manager.activate_mission(_VALID_KEY, manager.reserve_mission_start())
    second = manager.wp0_mgrs(_VALID_KEY, _resolver)

    assert first == "call-0"
    assert second == "call-1"
    assert len(calls) == 2


def test_wp0_mgrs_cache_is_per_key(tmp_path: Path) -> None:
    store = ReadingStore(tmp_path)
    manager = _manager(store)
    other_key = "b" * 64

    manager.wp0_mgrs(_VALID_KEY, lambda: "key-one")
    value = manager.wp0_mgrs(other_key, lambda: "key-two")

    assert value == "key-two"
