"""Tests for `service.runs.RunManager` against a pre-`SCHEMA_VERSION`-bump
stored reading (review fix, `plans/mi-briefing-reading/
review-stages5-7.md` Required Fix 1): before the fix, `ReadingStore.
has_reading` was a bare `Path.exists()` check with no schema-version
awareness, so `RunManager.state_of`/`request_full` reported a stale
reading as "done" forever and never queued a fresh run. Neither
`test_service_store.py` (which only exercises `ReadingStore` in
isolation) nor `test_service_server.py` (which never stores a reading
under anything but the current `SCHEMA_VERSION`) covered this path."""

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
    -- `schema_version: 1` (this plan's own Stage 1 bumped it to 2), none
    of the keys Stage 7's fixed-template renderer needs. Written directly
    to disk, not via `ReadingStore.save_reading`, since that method always
    stamps the *current* `SCHEMA_VERSION` -- the whole point here is a
    reading from a build that predates it, which can only arise from an
    on-disk leftover."""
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

    # Before the fix: `has_reading` saw the leftover file, `request_full`
    # returned "done" immediately and never queued anything -- the
    # service would serve this near-empty stale reading forever.
    state = manager.request_full(_VALID_KEY)
    assert state == "queued"


def test_run_forwards_no_questions_to_interpret(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """MI-B7: the service's `--no-questions` reaches `interpret` as
    `ask_questions=False`; the default stays `True`."""
    from service import runs

    seen: list[object] = []

    def _fake_interpret(*_args: object, **kwargs: object) -> object:
        seen.append(kwargs.get("ask_questions"))
        raise RuntimeError("stop here")

    monkeypatch.setattr(runs, "interpret", _fake_interpret)
    store = ReadingStore(tmp_path)
    for ask in (True, False):
        manager = RunManager(
            store,
            world_model_url="http://127.0.0.1:1",
            ollama_model="unused",
            ollama_url="http://127.0.0.1:1",
            console_output=io.StringIO(),
            ask_questions=ask,
        )
        manager._records[_VALID_KEY] = runs._RunRecord(key=_VALID_KEY)
        manager._run_one(_VALID_KEY)
        assert manager._records[_VALID_KEY].state == "failed"
    assert seen == [True, False]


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
    """`--rebuild` (user, 2026-12-09): the first mission start of a key in
    this process deletes everything stored for it; a later start of the
    same key in the same process keeps what was rebuilt."""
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
    """Performance review finding 1: WP0 cannot change for the life of a
    run, so a second `wp0_mgrs` call for the same key must not call the
    resolver again."""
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
    """A new `PUT` of the same mission key (`announce_mission_start`) is
    a new run per Decision U1 -- the cached WP0 value from the previous
    run must not leak into it."""
    store = ReadingStore(tmp_path)
    manager = _manager(store)
    calls: list[str] = []

    def _resolver() -> str | None:
        calls.append(f"call-{len(calls)}")
        return calls[-1]

    first = manager.wp0_mgrs(_VALID_KEY, _resolver)
    manager.announce_mission_start(_VALID_KEY)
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
