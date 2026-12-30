"""Per-class completeness tests for `reset_for_new_mission()`.

Rather than hand-listing which fields a reset must clear and asserting each
one individually (a list that can silently fall out of sync with a class's
own field declarations the moment someone adds a new one), every test here
enumerates the class's *actual* fields at test time (`dataclasses.fields()`
for the two dataclasses, `vars()` for the three plain classes) and asserts
that every field not named in that class's documented preserve-set equals
the value a fresh constructor call would give it. A field added later and
not threaded through a preserve-set update fails this test immediately,
rather than surviving a mission restart unnoticed (e.g. clearing `store`
but not `attack_run_state`).

The orchestration tests at the bottom (`_reset_mission_state`/`_check_for_
new_mission`) are unit tests against `body`'s private functions directly
-- the wiring-level proof that the real poll loops actually reach them is
`test_body.py::test_crew_text_poll_loop_resets_belief_on_mission_restart`.
"""

from __future__ import annotations

import dataclasses
import logging
import sqlite3
import time
from pathlib import Path
from typing import Any, cast

import pytest

from aircraft_client import AircraftLayerClient, AircraftLayerError
from belief.briefing import BriefingState
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.ptt_hold import PttHoldGate
from belief.speech_worker import SpeechClient, SpeechWorker
from belief.tasks import TaskStore
from body import (
    ConsolePerceptionRunner,
    _advance_mission_briefing,
    _check_for_new_mission,
    _enter_refusal_mode,
    _maybe_switch_theatre,
    _reset_mission_state,
)
from mission_memory.admission import FiredOnTracker, LostContactTracker
from mission_memory.entries import FiredOnPayload
from mission_memory.store import MissionMemory
from mission_reading_client import (
    BingoResult,
    ClientResults,
    MissionInterpreterClient,
    RouteResultInput,
)
from store.models import Region
from store.writer import insert_region, open_for_build

#: A single, distinguishable sentinel used to poison every field under
#: test -- the field's own type is irrelevant here (nothing is read back
#: except by `==` against a fresh default), only "did `reset_for_new_
#: mission()` actually overwrite this field" is being asked.
_SENTINEL = object()


def _poison(instance: object, field_names: set[str], preserve: set[str]) -> None:
    for name in field_names:
        if name in preserve:
            continue
        setattr(instance, name, _SENTINEL)


def _assert_value_matches_fresh_default(
    name: str, actual: object, fresh: object
) -> None:
    """`==` for ordinary values; falls back to comparing `vars()` one level
    deep for a plain object with no `__eq__` of its own (`belief.groups.
    GroupStore`, the one such field in this module's scope) -- two freshly
    constructed instances of such a class are never `==` under Python's
    default identity equality, even though their own state is identical."""
    if (
        hasattr(actual, "__dict__")
        and hasattr(fresh, "__dict__")
        and type(actual).__eq__ is object.__eq__
    ):
        assert vars(actual) == vars(fresh), (
            f"field {name!r} did not reset to its constructor default: "
            f"{vars(actual)!r} != {vars(fresh)!r}"
        )
        return
    assert actual == fresh, (
        f"field {name!r} did not reset to its constructor default: "
        f"{actual!r} != {fresh!r}"
    )


# --- ContactStore / TaskStore -- plain classes, enumerated via vars() -------


#: `ContactStore.reset_for_new_mission`'s own documented preserve-set --
#: `_expected_area_checks` is `body.py`'s own standing choice of mechanism
#: (always `True` in production), not per-mission belief state, so a
#: mission restart must not silently turn the trigger back off. Compared
#: by value below (same posture `test_crew_console_reset_preserves_
#: declared_fields_and_resets_rest`'s own `silenced` field takes), not
#: identity -- a plain `bool`.
_CONTACT_STORE_PRESERVE = {"_expected_area_checks"}


def test_contact_store_reset_clears_every_field() -> None:
    store = ContactStore(expected_area_checks=True)
    field_names = set(vars(store))
    assert _CONTACT_STORE_PRESERVE <= field_names, (
        "the preserve-set names a field ContactStore no longer has"
    )
    preserved_value = store._expected_area_checks
    _poison(store, field_names, preserve=_CONTACT_STORE_PRESERVE)

    store.reset_for_new_mission()

    assert store._expected_area_checks == preserved_value, (
        "preserved field '_expected_area_checks' was replaced, not passed through"
    )

    fresh = ContactStore()
    for name in field_names - _CONTACT_STORE_PRESERVE:
        _assert_value_matches_fresh_default(
            name, getattr(store, name), getattr(fresh, name)
        )


def test_task_store_reset_clears_every_field() -> None:
    store = TaskStore()
    field_names = set(vars(store))
    _poison(store, field_names, preserve=set())

    store.reset_for_new_mission()

    fresh = TaskStore()
    for name in field_names:
        _assert_value_matches_fresh_default(
            name, getattr(store, name), getattr(fresh, name)
        )


def test_fired_on_tracker_reset_clears_every_field() -> None:
    """`FiredOnTracker` under the same completeness-test pattern -- see its
    own `reset_for_new_mission` docstring for what staleness here
    costs."""
    tracker = FiredOnTracker()
    field_names = set(vars(tracker))
    _poison(tracker, field_names, preserve=set())

    tracker.reset_for_new_mission()

    fresh = FiredOnTracker()
    for name in field_names:
        _assert_value_matches_fresh_default(
            name, getattr(tracker, name), getattr(fresh, name)
        )


# --- ConsolePerceptionRunner -- a dataclass, enumerated via dataclasses.fields --

#: `ConsolePerceptionRunner.reset_for_new_mission`'s own documented
#: preserve-set (its docstring is the other place this list is written
#: down -- kept in sync by hand, same as every preserve-set in this
#: codebase).
_RUNNER_PRESERVE = {
    "aircraft_client",
    "sources",
    "store",
    "tasks",
    "output",
    "group_trace_sink",
    "world_model_conn",
    "theatre",
    "world_model_store",
    # The body-layer process-start reset's own three fields. They name a
    # fact about this process, not this mission, so `reset_for_new_mission`
    # passes them through unchanged, same reasoning as
    # `theatre`/`world_model_store` above.
    "command_reset_epoch",
    "command_reset_confirmed",
    "command_reset_last_sent_wall",
    # The stale-deployment warning's own two fields, same
    # process-not-mission reasoning as the three above.
    "command_reset_unconfirmed_since_wall",
    "command_reset_warned",
    # The `flight` channel's own mission-wide counter: "one body-layer
    # counter, for the whole process", never reset across a mission
    # restart, same reasoning as `command_reset_epoch` above.
    "command_seq",
    # The waypoint listener holds this same object, so it is preserved and
    # cleared explicitly at mission start (`_clear_waypoints_for_mission_
    # start`), never replaced.
    "waypoints",
}


def test_console_perception_runner_reset_preserves_declared_fields_and_resets_rest() -> (
    None
):
    fake_client = cast(AircraftLayerClient, object())
    runner = ConsolePerceptionRunner(aircraft_client=fake_client)
    field_names = {f.name for f in dataclasses.fields(runner)}
    assert _RUNNER_PRESERVE <= field_names, (
        "the preserve-set names a field ConsolePerceptionRunner no longer has"
    )

    preserved_values = {name: getattr(runner, name) for name in _RUNNER_PRESERVE}
    _poison(runner, field_names, preserve=_RUNNER_PRESERVE)

    runner.reset_for_new_mission()

    # The preserved fields must be the exact objects they were before --
    # object identity, not merely equality (`store`/`tasks` in particular:
    # `_reset_mission_state`'s own docstring on why this must be the same
    # `ContactStore`/`TaskStore` instance, not an equal-but-different one).
    for name in _RUNNER_PRESERVE:
        assert getattr(runner, name) is preserved_values[name], (
            f"preserved field {name!r} was replaced, not passed through"
        )

    fresh = ConsolePerceptionRunner(**preserved_values)
    for name in field_names - _RUNNER_PRESERVE:
        _assert_value_matches_fresh_default(
            name, getattr(runner, name), getattr(fresh, name)
        )


# --- CrewConsole -- a dataclass, enumerated via dataclasses.fields ----------

#: `CrewConsole.reset_for_new_mission`'s own documented preserve-set.
_CREW_CONSOLE_PRESERVE = {
    "store",
    "tasks",
    "brain_client",
    "output",
    "aircraft_client",
    "transcript_log",
    "speech_client",
    "speech_log_sink",
    # The worker thread and the shared audio-adapter reporter both persist
    # across a mission restart, same as `speech_client`/`brain_client`
    # above. `speech_worker`'s own *queued content* does not survive
    # (`reset_for_new_mission` calls `speech_worker.interrupt()` before
    # passing it through) -- that is a side effect on the object this
    # preserve-set's identity check cannot see, not a reason to leave it
    # out of this set.
    "speech_worker",
    # The audio-event listener's inbox and its log sink (`AC-B6`) are process
    # wiring like `speech_worker`; the playback tracker itself is per-mission
    # state inside the fresh `scheduler`.
    "audio_events",
    "playback_log_sink",
    "audio_adapter_reporter",
    "silenced",
    # Describes this *process's* startup state, not per-mission state, same
    # as `silenced` above.
    "config_error_pending",
    # Same reasoning as `config_error_pending` above. `commands_ready` is
    # deliberately **not** here: it resets to its declared default (`True`)
    # and `body.py`'s poll loop refreshes it the very next poll (that
    # field's own docstring).
    "command_reset_slow_pending",
    # `[[BL-17]]`: the closure itself is built once by `body.py` at process
    # start and never rebuilt per mission; `_ever_enabled_rule_ids` is
    # process history (same reasoning as `config_error_pending`), not
    # per-mission state. `enabled_rule_ids`/`action_file_error_pending` are
    # deliberately **not** here -- both reset to their declared default and
    # are re-populated synchronously by `body.py`'s own mission-restart
    # handler (see those two fields' own docstrings).
    "rule_runner",
    "trigger_rule_runner",
    "radio_rule_runner",
    "wingman_trigger_runner",
    "wingman_share_contact",
    "wingman_playback_ended",
    "_ever_enabled_rule_ids",
}


def test_crew_console_reset_preserves_declared_fields_and_resets_rest() -> None:
    store = ContactStore()
    crew_console = CrewConsole(
        store=store,
        silenced=True,
        trigger_rule_runner=lambda *_: ([], False),
        radio_rule_runner=lambda *_: False,
        wingman_trigger_runner=lambda *_: ([], False),
        wingman_share_contact=lambda *_: False,
        wingman_playback_ended=lambda *_: None,
    )
    field_names = {f.name for f in dataclasses.fields(crew_console)}
    assert _CREW_CONSOLE_PRESERVE <= field_names, (
        "the preserve-set names a field CrewConsole no longer has"
    )

    preserved_values = {
        name: getattr(crew_console, name) for name in _CREW_CONSOLE_PRESERVE
    }
    _poison(crew_console, field_names, preserve=_CREW_CONSOLE_PRESERVE)

    crew_console.reset_for_new_mission()

    for name in _CREW_CONSOLE_PRESERVE:
        assert getattr(crew_console, name) is preserved_values[name] or (
            # `silenced` is a plain bool -- `is` would reject an equal-but-
            # reconstructed `True`/`False` on some interpreters' small-int/
            # bool caching quirks, so this one preserved field is compared
            # by value, every other preserved field by identity.
            name == "silenced" and getattr(crew_console, name) == preserved_values[name]
        ), f"preserved field {name!r} was replaced, not passed through"

    fresh = CrewConsole(**preserved_values)
    for name in field_names - _CREW_CONSOLE_PRESERVE:
        _assert_value_matches_fresh_default(
            name, getattr(crew_console, name), getattr(fresh, name)
        )


def test_crew_console_reset_preserves_silenced_true() -> None:
    """A pilot's deliberate mute survives a mission restart -- a
    conservative default."""
    crew_console = CrewConsole(store=ContactStore(), silenced=True)

    crew_console.reset_for_new_mission()

    assert crew_console.silenced is True


# --- _reset_mission_state / _check_for_new_mission (body.py) -------------


class _FakeMissionStartClient:
    def __init__(self) -> None:
        self.event: dict[str, Any] | None = None

    def get_mission_start_latest(self) -> dict[str, Any] | None:
        return self.event


class _FailingMissionStartClient:
    def __init__(self, exc: AircraftLayerError) -> None:
        self.exc = exc

    def get_mission_start_latest(self) -> dict[str, Any] | None:
        raise self.exc


def test_check_for_new_mission_is_silent_when_the_collector_is_unreachable(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Collector not started: no traceback per poll. The poll loop's own
    `_ConnectionReporter` reports the disconnect once, from `run_once()`'s
    telemetry read -- this call runs before it and must not spew."""
    exc = AircraftLayerError("request to http://host/x failed: no route to host")
    exc.__cause__ = OSError(65, "No route to host")
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )

    with caplog.at_level(logging.DEBUG, logger="logger"):
        reset_happened = _check_for_new_mission(
            runner,
            None,
            MissionMemory(),
            cast(AircraftLayerClient, _FailingMissionStartClient(exc)),
        )

    assert reset_happened is False
    assert caplog.records == []


def test_check_for_new_mission_keeps_the_traceback_for_a_non_connection_failure(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Invalid JSON is a defect, not a disconnect -- it still gets logged
    with its traceback (`_is_connection_loss`'s own distinction)."""
    exc = AircraftLayerError("invalid JSON from http://host/x: line 1")
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )

    with caplog.at_level(logging.WARNING, logger="logger"):
        reset_happened = _check_for_new_mission(
            runner,
            None,
            MissionMemory(),
            cast(AircraftLayerClient, _FailingMissionStartClient(exc)),
        )

    assert reset_happened is False
    assert [r.getMessage() for r in caplog.records] == [
        "mission-start poll failed (continuing)"
    ]
    assert caplog.records[0].exc_info is not None


def test_check_for_new_mission_does_nothing_on_first_poll_even_with_sequence_present() -> (
    None
):
    """An event already present at the very first check (body-layer started
    mid-mission) is taken as the baseline: no reset, no mission-start
    triggers, so restarting body-layer in flight never throws switches."""
    client = _FakeMissionStartClient()
    client.event = {"sequence": 5, "theatre": None, "received_wall_clock_s": 0.0}
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    assert runner.last_mission_start_sequence is None

    reset_happened = _check_for_new_mission(
        runner, None, MissionMemory(), cast(AircraftLayerClient, client)
    )

    assert reset_happened is False
    assert runner.last_mission_start_sequence == 5


def test_check_for_new_mission_fires_on_the_first_event_seen_arriving() -> None:
    """User's choice: body-layer up with no mission, then the mission
    starts -- the first event is a mission start this process watched
    arrive, so it arms both mission-start triggers rather than being taken
    silently as the baseline."""
    client = _FakeMissionStartClient()
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )

    client.event = None
    assert (
        _check_for_new_mission(
            runner, None, MissionMemory(), cast(AircraftLayerClient, client)
        )
        is False
    )

    client.event = {"sequence": 1, "theatre": None, "received_wall_clock_s": 0.0}
    reset_happened = _check_for_new_mission(
        runner, None, MissionMemory(), cast(AircraftLayerClient, client)
    )

    assert reset_happened is True
    assert runner.last_mission_start_sequence == 1
    assert runner.pending_mission_start_fire is True
    assert runner.pending_mission_start_in_air_check is True

    # The same event on the next poll is not a second start.
    assert (
        _check_for_new_mission(
            runner, None, MissionMemory(), cast(AircraftLayerClient, client)
        )
        is False
    )


def test_check_for_new_mission_does_not_arm_after_the_baseline_is_taken() -> None:
    """An empty collector seen only *after* the baseline (a collector
    restart mid-mission) must not turn the same sequence into a start."""
    client = _FakeMissionStartClient()
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    client.event = {"sequence": 5, "theatre": None, "received_wall_clock_s": 0.0}
    _check_for_new_mission(
        runner, None, MissionMemory(), cast(AircraftLayerClient, client)
    )
    client.event = None
    _check_for_new_mission(
        runner, None, MissionMemory(), cast(AircraftLayerClient, client)
    )
    client.event = {"sequence": 5, "theatre": None, "received_wall_clock_s": 0.0}

    reset_happened = _check_for_new_mission(
        runner, None, MissionMemory(), cast(AircraftLayerClient, client)
    )

    assert reset_happened is False
    assert runner.pending_mission_start_fire is False


def test_check_for_new_mission_resets_on_sequence_change() -> None:
    client = _FakeMissionStartClient()
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    runner.last_mission_start_sequence = 1  # already past the first poll
    runner.tasks.create(
        "scan_area",
        None,
        created_sim=0.0,
        deadline_sim=100.0,
        reason="test",
    )
    assert runner.tasks.tasks

    client.event = {"sequence": 2, "theatre": None, "received_wall_clock_s": 0.0}
    reset_happened = _check_for_new_mission(
        runner, None, MissionMemory(), cast(AircraftLayerClient, client)
    )

    assert reset_happened is True
    assert runner.last_mission_start_sequence == 2
    assert runner.tasks.tasks == []


def test_check_for_new_mission_is_a_no_op_when_sequence_unchanged() -> None:
    client = _FakeMissionStartClient()
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    runner.last_mission_start_sequence = 3
    runner.tasks.create(
        "scan_area",
        None,
        created_sim=0.0,
        deadline_sim=100.0,
        reason="test",
    )

    client.event = {"sequence": 3, "theatre": None, "received_wall_clock_s": 0.0}
    reset_happened = _check_for_new_mission(
        runner, None, MissionMemory(), cast(AircraftLayerClient, client)
    )

    assert reset_happened is False
    assert runner.tasks.tasks  # not cleared -- no restart was detected


def test_check_for_new_mission_is_a_no_op_when_cache_is_empty() -> None:
    client = _FakeMissionStartClient()
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    runner.last_mission_start_sequence = 1

    reset_happened = _check_for_new_mission(
        runner, None, MissionMemory(), cast(AircraftLayerClient, client)
    )

    assert reset_happened is False
    assert runner.last_mission_start_sequence == 1


# --- `_maybe_start_altimeter_qnh_sync`, via `_check_for_new_mission`'s two
# --- adoption sites ------------------------------------------------------------


def test_check_for_new_mission_arms_qnh_sync_on_first_event_adopted() -> None:
    """The first-event-adopted case (no reset, the process just started)
    still adopts QNH, same as it adopts theatre -- `--world-model-dir`
    alone has no other source for either."""
    client = _FakeMissionStartClient()
    client.event = {
        "sequence": 1,
        "theatre": None,
        "qnh": 750.0,
        "atmosphere_type": 0,
        "received_wall_clock_s": 0.0,
    }
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )

    reset_happened = _check_for_new_mission(
        runner, None, MissionMemory(), cast(AircraftLayerClient, client)
    )

    assert reset_happened is False
    assert runner.altimeter_qnh_sync is not None
    assert runner.altimeter_qnh_sync.target_mmhg == 750.0


@pytest.mark.parametrize("recovered", [False, True])
def test_check_for_new_mission_arms_qnh_sync_on_genuine_reset(
    recovered: bool,
) -> None:
    client = _FakeMissionStartClient()
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    runner.last_mission_start_sequence = 1  # already past the first poll

    client.event = {
        "sequence": 2,
        "theatre": None,
        "qnh": 723.0,
        "atmosphere_type": None,
        "received_wall_clock_s": 0.0,
    }
    if recovered:
        client.event["recovered"] = True
    reset_happened = _check_for_new_mission(
        runner, None, MissionMemory(), cast(AircraftLayerClient, client)
    )

    assert reset_happened is True
    assert runner.altimeter_qnh_sync is not None
    assert runner.altimeter_qnh_sync.target_mmhg == 723.0


def test_check_for_new_mission_clears_qnh_sync_when_qnh_missing() -> None:
    """A mission (re)start whose event carries no `qnh` must drop any
    previously-armed run back to `None` -- there is nothing to sync this
    mission, and advancing a stale run against the new mission's belief
    state would be wrong."""
    client = _FakeMissionStartClient()
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    runner.last_mission_start_sequence = 1

    client.event = {"sequence": 2, "theatre": None, "received_wall_clock_s": 0.0}
    reset_happened = _check_for_new_mission(
        runner, None, MissionMemory(), cast(AircraftLayerClient, client)
    )

    assert reset_happened is True
    assert runner.altimeter_qnh_sync is None


def test_check_for_new_mission_clears_qnh_sync_when_qnh_non_numeric() -> None:
    client = _FakeMissionStartClient()
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    runner.last_mission_start_sequence = 1

    client.event = {
        "sequence": 2,
        "theatre": None,
        "qnh": "not a number",
        "received_wall_clock_s": 0.0,
    }
    reset_happened = _check_for_new_mission(
        runner, None, MissionMemory(), cast(AircraftLayerClient, client)
    )

    assert reset_happened is True
    assert runner.altimeter_qnh_sync is None


class _FakeMissionReadingClient:
    """Minimal stand-in for `mission_reading_client.MissionInterpreterClient`
    -- records every `ensure_route`/`request_full` call (what `_dispatch_
    briefing_events` forwards) and lets a test deposit one `RouteResultInput`
    for `_advance_mission_briefing`'s next `drain_results()` to return."""

    def __init__(self) -> None:
        self.ensure_route_calls: list[str] = []
        self.request_full_calls: list[str] = []
        self._pending_route: RouteResultInput | None = None
        self.pending_bingo: BingoResult | None = None
        self.bingo_calls: list[tuple[str, str]] = []

    def ensure_route(self, key: str) -> None:
        self.ensure_route_calls.append(key)

    def request_full(self, key: str) -> None:
        self.request_full_calls.append(key)

    def finish_without_answers(self, key: str) -> None:
        pass

    def cancel(self, key: str) -> None:
        pass

    def deposit_route_result(self, result: RouteResultInput) -> None:
        self._pending_route = result

    def fetch_bingo(self, key: str, run_token: str, now: float) -> None:
        self.bingo_calls.append((key, run_token))

    def drain_results(self) -> ClientResults:
        bingo, self.pending_bingo = self.pending_bingo, None
        route, self._pending_route = self._pending_route, None
        return ClientResults(route=route, status=None, bingo=bingo)


@pytest.mark.parametrize("recovered", [False, True])
def test_adopted_first_event_cold_start_never_requests_a_full_run(
    recovered: bool,
) -> None:
    """Wiring-level proof: `_check_for_new_mission`'s first-event-adopted
    call site must pass `adopted=True` all the way through to
    `belief.briefing._apply_route_result`, so that once the deferred route
    result classifies this mission as a cold start (a later poll, via
    `_advance_mission_briefing`), `request_full` is never called -- an
    adopted mid-mission event never starts a model run. If both call sites
    behaved identically, this cold-classified adopted mission would
    silently kick off a full MI run."""
    key = "a" * 64
    start_client = _FakeMissionStartClient()
    reading_client = _FakeMissionReadingClient()
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    if recovered:
        assert not _check_for_new_mission(
            runner, None, MissionMemory(), cast(AircraftLayerClient, start_client)
        )
        assert runner.mission_start_absent_seen

    start_client.event = {
        "sequence": 1,
        "mission_key": key,
        "theatre": "Syria",
        "received_wall_clock_s": 0.0,
    }
    if recovered:
        start_client.event["recovered"] = True

    reset_happened = _check_for_new_mission(
        runner,
        None,
        MissionMemory(),
        cast(AircraftLayerClient, start_client),
        mission_reading_client=cast(MissionInterpreterClient, reading_client),
    )

    assert reset_happened is False  # first-event-adopted, not a reset
    assert runner.briefing_state.adopted is True
    assert reading_client.ensure_route_calls == [key]  # route is still loaded

    # The deferred route result arrives on a later poll, classified cold.
    reading_client.deposit_route_result(
        RouteResultInput(key=key, route=((0, 0.0, 0.0),), start_kind="cold", error=None)
    )
    _advance_mission_briefing(
        runner,
        None,
        cast(MissionInterpreterClient, reading_client),
        lifted_off=False,
    )

    assert reading_client.request_full_calls == []  # never requested
    assert runner.briefing_state.phase == "route_only"  # not "running"
    assert runner.briefing_state.ground_start is True


def test_reset_mission_state_resets_store_tasks_sources_and_mission_memory() -> None:
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    runner.tasks.create(
        "scan_area",
        None,
        created_sim=0.0,
        deadline_sim=100.0,
        reason="test",
    )
    mission_memory = MissionMemory()
    mission_memory.append(
        kind="fired_on",
        provenance="observed",
        t_sim=1.0,
        phase=None,
        pos=None,
        seen=None,
        belief_ref="CONTACT_1",
        strikes=None,
        payload=FiredOnPayload(
            shooter_seq=None, shooter_ref="CONTACT_1", targets_ownship=True
        ),
    )

    _reset_mission_state(runner, None, mission_memory)

    assert runner.tasks.tasks == []
    assert mission_memory.entries == []


def test_reset_mission_state_resets_fired_on_tracker_when_given() -> None:
    """Batch 2 review follow-up: `fired_on_tracker` is an optional
    parameter (defaulting to `None`, so every pre-existing three-argument
    call above is unaffected) -- this is the proof that when a caller does
    supply one, it is actually reset, not merely accepted and ignored."""
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    mission_memory = MissionMemory()
    tracker = FiredOnTracker()
    tracker._scanned_event_count = 500
    tracker._last_write_sim["CONTACT_1"] = 42.0

    _reset_mission_state(runner, None, mission_memory, tracker)

    assert tracker._scanned_event_count == 0
    assert tracker._last_write_sim == {}


def test_reset_mission_state_is_a_noop_for_fired_on_tracker_when_omitted() -> None:
    """The default (`fired_on_tracker=None`) must not raise -- the shape
    every other optional collaborator in this module follows."""
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )

    _reset_mission_state(runner, None, MissionMemory())


def test_reset_mission_state_resets_lost_contact_tracker_when_given() -> None:
    """`LostContactTracker`'s own twin of
    `test_reset_mission_state_resets_fired_on_tracker_when_given`."""
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    mission_memory = MissionMemory()
    tracker = LostContactTracker()
    tracker._scanned_event_count = 500

    _reset_mission_state(runner, None, mission_memory, None, tracker)

    assert tracker._scanned_event_count == 0


class _FakePttSource:
    """Minimal `belief.ptt_hold.PttSource` double -- a fixed `held`
    reading, no debounce/staleness timing concerns (those are `test_ptt_
    hold.py`'s own job; this test only needs `PttHoldGate` to have
    observed `held=True` once, so there is something for `reset_for_new_
    mission()` to actually clear)."""

    def __init__(self, held: bool) -> None:
        self._held = held

    def get_ptt_state_latest(self) -> dict[str, object] | None:
        return {
            "t": 0.0,
            "received_wall_clock_s": 0.0,
            "raw": 0.5 if self._held else 0.0,
            "intercom": self._held,
            "radio": False,
            "last_seat": "pilot",
        }


def test_reset_mission_state_resets_ptt_gate_via_speech_worker_when_given() -> None:
    """`CrewConsole.reset_for_new_mission` preserves `speech_worker` as the
    same object (it is not rebuilt), so this is the one call site that must
    clear a stuck `held=True` cached PTT sample from the mission that just
    ended. Goes through the real `SpeechWorker.reset_for_new_mission`/
    `PttHoldGate.reset_for_new_mission`, not a stand-in, since the point is
    that the delegation itself is wired."""
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    mission_memory = MissionMemory()
    gate = PttHoldGate(
        _FakePttSource(held=True),
        # A fresh (not stale) reading -- the point of this test is the
        # reset wiring, not staleness itself (`test_ptt_hold.py`'s job).
        telemetry_received_wall_clock_s=time.time,
    )
    gate.is_held()  # observe held=True, so there is something to clear
    assert gate._confirmed_held is True
    worker = SpeechWorker(cast(SpeechClient, object()), ptt_gate=gate)

    _reset_mission_state(runner, None, mission_memory, None, None, worker)

    assert gate._confirmed_held is False


def test_reset_mission_state_is_a_noop_for_speech_worker_when_omitted() -> None:
    """The default (`speech_worker=None`) must not raise -- the shape
    every other optional collaborator in this module follows."""
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )

    _reset_mission_state(runner, None, MissionMemory())


# --- theatre switching (`_maybe_switch_theatre`) and loud-refusal mode
# (`_enter_refusal_mode`) --------------------------------------------------------


def _build_region_store(path: Path, theatre: str) -> None:
    """A minimal on-disk world-model store whose embedded `Region.theatre`
    is `theatre` -- mirrors `test_body.py`'s own
    `test_main_rejects_world_model_db_theatre_mismatch` fixture pattern."""
    conn = open_for_build(path)
    insert_region(
        conn,
        Region(
            name=f"{theatre.lower()}-full",
            theatre=theatre,
            centre_x=0.0,
            centre_z=0.0,
            half_extent_x_m=1000.0,
            half_extent_z_m=1000.0,
            built_at="2026-10-19T00:00:00+00:00",
        ),
    )
    conn.commit()
    conn.close()


def _runner_on(path: Path, theatre: str) -> ConsolePerceptionRunner:
    from perception.geometry import open_world_model

    return ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object()),
        world_model_conn=open_world_model(path),
        theatre=theatre,
    )


def test_maybe_switch_theatre_is_a_noop_when_event_theatre_is_none() -> None:
    """A `None` theatre (Hook could not read `env.mission.theatre`) is not
    evidence of a mismatch -- keep the current store, per decision: "I used
    the initial silence mode as proxy ... did not touch this point"."""
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object()), theatre="Syria"
    )
    runner.sources = ["sentinel"]  # type: ignore[list-item]

    _maybe_switch_theatre(
        runner, None, None, None, trace_sink=None, forest_occlusion=False
    )

    assert runner.theatre == "Syria"
    assert runner.sources == ["sentinel"]


def test_maybe_switch_theatre_is_a_noop_when_theatre_unchanged(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "syria-full.sqlite"
    _build_region_store(db_path, "Syria")
    runner = _runner_on(db_path, "Syria")
    original_conn = runner.world_model_conn
    runner.sources = ["sentinel"]  # type: ignore[list-item]

    _maybe_switch_theatre(
        runner, None, "Syria", tmp_path, trace_sink=None, forest_occlusion=False
    )

    assert runner.world_model_conn is original_conn
    assert runner.sources == ["sentinel"]


def test_maybe_switch_theatre_enters_refusal_mode_when_world_model_dir_is_none(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "syria-full.sqlite"
    _build_region_store(db_path, "Syria")
    runner = _runner_on(db_path, "Syria")
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)

    _maybe_switch_theatre(
        runner,
        crew_console,
        "Afghanistan",
        None,
        trace_sink=None,
        forest_occlusion=False,
    )

    assert runner.world_model_conn is None
    assert runner.sources == []
    assert crew_console.refused is True
    # `theatre` itself is left as the old value -- there is no new one to
    # switch to, only a store to drop.
    assert runner.theatre == "Syria"


def test_maybe_switch_theatre_enters_refusal_mode_for_unknown_theatre(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "syria-full.sqlite"
    _build_region_store(db_path, "Syria")
    runner = _runner_on(db_path, "Syria")
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)

    _maybe_switch_theatre(
        runner,
        crew_console,
        "Narnia",
        tmp_path,
        trace_sink=None,
        forest_occlusion=False,
    )

    assert runner.world_model_conn is None
    assert runner.sources == []
    assert crew_console.refused is True


def test_maybe_switch_theatre_refuses_a_path_shaped_theatre(tmp_path: Path) -> None:
    """Checked to be a plain name before any store path is built."""
    db_path = tmp_path / "syria-full.sqlite"
    _build_region_store(db_path, "Syria")
    runner = _runner_on(db_path, "Syria")
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    before = set(tmp_path.iterdir())

    _maybe_switch_theatre(
        runner,
        crew_console,
        "../Syria",
        tmp_path,
        trace_sink=None,
        forest_occlusion=False,
    )

    assert crew_console.refused is True
    assert set(tmp_path.iterdir()) == before


def test_maybe_switch_theatre_takes_an_unregistered_terrain_with_its_projection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """WM-M17: a terrain absent from the registry works from the fitted
    projection its store carries; without one it is refused."""
    import dcs_coords
    from dcs_coords.projections import THEATRE_PROJECTIONS
    from store.theatre import write_projection

    monkeypatch.setattr(dcs_coords, "_REGISTERED", {})
    syria_path = tmp_path / "syria-full.sqlite"
    _build_region_store(syria_path, "Syria")
    _build_region_store(tmp_path / "bare-full.sqlite", "Bare")
    elsewhere_path = tmp_path / "elsewhere-full.sqlite"
    _build_region_store(elsewhere_path, "Elsewhere")
    conn = sqlite3.connect(elsewhere_path)
    write_projection(
        conn,
        dataclasses.replace(
            THEATRE_PROJECTIONS["Syria"], confidence="fitted", source="test"
        ),
    )
    conn.close()
    runner = _runner_on(syria_path, "Syria")
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)

    _maybe_switch_theatre(
        runner, crew_console, "Bare", tmp_path, trace_sink=None, forest_occlusion=False
    )
    assert crew_console.refused is True

    _maybe_switch_theatre(
        runner,
        crew_console,
        "Elsewhere",
        tmp_path,
        trace_sink=None,
        forest_occlusion=False,
    )
    assert crew_console.refused is False
    assert runner.theatre == "Elsewhere"
    assert dcs_coords.has_projection("Elsewhere")
    dcs_coords._dcs_to_wgs84_transformer.cache_clear()
    dcs_coords._wgs84_to_dcs_transformer.cache_clear()


def test_maybe_switch_theatre_takes_a_store_spelling_its_terrain_in_another_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """WM-M17: gather made the store from the folder name; the mission's
    spelling differs in case only. Accepted before gather has seen the
    mission, for a fitted and a registered terrain alike."""
    import dcs_coords
    from dcs_coords.projections import THEATRE_PROJECTIONS
    from store.theatre import write_projection

    monkeypatch.setattr(dcs_coords, "_REGISTERED", {})
    syria_path = tmp_path / "syria-full.sqlite"
    _build_region_store(syria_path, "Syria")
    elsewhere_path = tmp_path / "elsewhere-full.sqlite"
    _build_region_store(elsewhere_path, "ELSEWHERE")
    conn = sqlite3.connect(elsewhere_path)
    write_projection(
        conn,
        dataclasses.replace(
            THEATRE_PROJECTIONS["Syria"], confidence="fitted", source="test"
        ),
    )
    conn.close()
    runner = _runner_on(syria_path, "Syria")
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)

    for theatre in ("Elsewhere", "syria"):
        _maybe_switch_theatre(
            runner,
            crew_console,
            theatre,
            tmp_path,
            trace_sink=None,
            forest_occlusion=False,
        )
        assert crew_console.refused is False
        assert runner.theatre == theatre
    dcs_coords._dcs_to_wgs84_transformer.cache_clear()
    dcs_coords._wgs84_to_dcs_transformer.cache_clear()


def test_maybe_switch_theatre_enters_refusal_mode_when_store_not_built(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "syria-full.sqlite"
    _build_region_store(db_path, "Syria")
    runner = _runner_on(db_path, "Syria")
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    # `tmp_path` has no `afghanistan-full.sqlite` at all.

    _maybe_switch_theatre(
        runner,
        crew_console,
        "Afghanistan",
        tmp_path,
        trace_sink=None,
        forest_occlusion=False,
    )

    assert runner.world_model_conn is None
    assert runner.sources == []
    assert crew_console.refused is True


def test_maybe_switch_theatre_enters_refusal_mode_on_stale_schema_version(
    tmp_path: Path,
) -> None:
    """A world-model store built at another `SCHEMA_VERSION` is refused at
    open (`ValueError`), and the switch must take the same refusal path as
    an unbuilt store, not crash."""
    db_path = tmp_path / "syria-full.sqlite"
    _build_region_store(db_path, "Syria")
    runner = _runner_on(db_path, "Syria")
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    stale_path = tmp_path / "afghanistan-full.sqlite"
    _build_region_store(stale_path, "Afghanistan")
    conn = sqlite3.connect(stale_path)
    conn.execute("UPDATE meta SET value = '1' WHERE key = 'schema_version'")
    conn.commit()
    conn.close()

    _maybe_switch_theatre(
        runner,
        crew_console,
        "Afghanistan",
        tmp_path,
        trace_sink=None,
        forest_occlusion=False,
    )

    assert runner.world_model_conn is None
    assert runner.sources == []
    assert crew_console.refused is True


def test_maybe_switch_theatre_enters_refusal_mode_on_region_mismatch(
    tmp_path: Path,
) -> None:
    """A store at the name the mission's theatre resolves to, but whose
    own embedded `Region.theatre` disagrees -- the same guard `main()`'s
    own startup path already runs, exercised here at runtime instead."""
    db_path = tmp_path / "syria-full.sqlite"
    _build_region_store(db_path, "Syria")
    runner = _runner_on(db_path, "Syria")
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    # Named for Afghanistan, but built for Syria -- a mismatch the
    # filename alone cannot catch.
    mismatched_path = tmp_path / "afghanistan-full.sqlite"
    _build_region_store(mismatched_path, "Syria")

    _maybe_switch_theatre(
        runner,
        crew_console,
        "Afghanistan",
        tmp_path,
        trace_sink=None,
        forest_occlusion=False,
    )

    assert runner.world_model_conn is None
    assert runner.sources == []
    assert crew_console.refused is True


def test_maybe_switch_theatre_succeeds_rebuilds_sources_and_clears_refusal(
    tmp_path: Path,
) -> None:
    syria_path = tmp_path / "syria-full.sqlite"
    afghanistan_path = tmp_path / "afghanistan-full.sqlite"
    _build_region_store(syria_path, "Syria")
    _build_region_store(afghanistan_path, "Afghanistan")
    runner = _runner_on(syria_path, "Syria")
    old_conn = runner.world_model_conn
    runner.enrichment = object()  # type: ignore[assignment]  # sentinel -- must be cleared
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    crew_console.refused = True  # simulate recovering from an earlier failure

    _maybe_switch_theatre(
        runner,
        crew_console,
        "Afghanistan",
        tmp_path,
        trace_sink=None,
        forest_occlusion=False,
    )

    assert runner.theatre == "Afghanistan"
    assert runner.world_model_conn is not None
    assert runner.world_model_conn is not old_conn
    assert (
        len(runner.sources) == 2
    )  # Hybrid + NakedEye, same as _build_sources always builds
    assert runner.enrichment is None
    assert crew_console.refused is False
    # The old connection was closed, not merely abandoned.
    with pytest.raises(sqlite3.ProgrammingError):
        old_conn.execute("SELECT 1")


def test_enter_refusal_mode_closes_the_open_connection() -> None:
    """`_enter_refusal_mode` itself (not just `_maybe_switch_theatre`'s use
    of it) -- a store for the wrong theatre is dropped, not retained."""
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    runner.world_model_conn = cast(Any, _FakeClosableConnection())
    runner.sources = ["sentinel"]  # type: ignore[list-item]
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)

    _enter_refusal_mode(runner, crew_console)

    assert runner.world_model_conn is None
    assert runner.sources == []
    assert crew_console.refused is True


class _FakeClosableConnection:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


def test_enter_refusal_mode_is_a_true_no_op_for_console_mode() -> None:
    """`crew_console is None` (the `--console` debug path) -- no production
    command surface to refuse on; this call must not raise."""
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )

    _enter_refusal_mode(runner, None)  # must not raise

    assert runner.world_model_conn is None
    assert runner.sources == []


def test_check_for_new_mission_switches_theatre_end_to_end(tmp_path: Path) -> None:
    """Wiring-level proof that `_check_for_new_mission` itself (not just
    `_maybe_switch_theatre` called directly) performs the switch when a
    mission (re)start's event carries a new theatre and `world_model_dir`
    is supplied."""
    syria_path = tmp_path / "syria-full.sqlite"
    afghanistan_path = tmp_path / "afghanistan-full.sqlite"
    _build_region_store(syria_path, "Syria")
    _build_region_store(afghanistan_path, "Afghanistan")
    runner = _runner_on(syria_path, "Syria")
    runner.last_mission_start_sequence = 1
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    client = _FakeMissionStartClient()
    client.event = {
        "sequence": 2,
        "theatre": "Afghanistan",
        "received_wall_clock_s": 0.0,
    }

    reset_happened = _check_for_new_mission(
        runner,
        crew_console,
        MissionMemory(),
        cast(AircraftLayerClient, client),
        world_model_dir=tmp_path,
    )

    assert reset_happened is True
    assert runner.theatre == "Afghanistan"
    assert crew_console.refused is False


def test_check_for_new_mission_refuses_when_new_theatre_has_no_store(
    tmp_path: Path,
) -> None:
    syria_path = tmp_path / "syria-full.sqlite"
    _build_region_store(syria_path, "Syria")
    runner = _runner_on(syria_path, "Syria")
    runner.last_mission_start_sequence = 1
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    client = _FakeMissionStartClient()
    client.event = {
        "sequence": 2,
        "theatre": "Afghanistan",
        "received_wall_clock_s": 0.0,
    }

    reset_happened = _check_for_new_mission(
        runner,
        crew_console,
        MissionMemory(),
        cast(AircraftLayerClient, client),
        world_model_dir=tmp_path,  # no afghanistan-full.sqlite present
    )

    assert reset_happened is True  # the belief reset still happened
    assert crew_console.refused is True


# --- theatre read from DCS at startup (`--world-model-dir` alone) ----------


def test_check_for_new_mission_first_poll_loads_the_store_dcs_names(
    tmp_path: Path,
) -> None:
    """`--world-model-dir` alone starts with no theatre and no store; the
    first mission-start event seen is the live mission's, so its theatre is
    adopted on that first poll -- without a belief reset, which the first
    poll never does."""
    syria_path = tmp_path / "syria-full.sqlite"
    _build_region_store(syria_path, "Syria")
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    crew_console.refused = True  # what the poll loop starts in, theatre unknown
    client = _FakeMissionStartClient()
    client.event = {"sequence": 3, "theatre": "Syria", "received_wall_clock_s": 0.0}

    reset_happened = _check_for_new_mission(
        runner,
        crew_console,
        MissionMemory(),
        cast(AircraftLayerClient, client),
        world_model_dir=tmp_path,
    )

    assert reset_happened is False
    assert runner.last_mission_start_sequence == 3
    assert runner.theatre == "Syria"
    assert runner.world_model_store == ("Syria", syria_path)
    assert runner.world_model_conn is not None
    assert len(runner.sources) == 2
    assert crew_console.refused is False
    assert runner.pending_mission_start_fire is False  # not a mission (re)start


def test_check_for_new_mission_first_poll_stays_refused_without_a_theatre(
    tmp_path: Path,
) -> None:
    """An event whose Hook could not read the theatre gives nothing to
    resolve a store from -- still no store, still refusing."""
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    crew_console.refused = True
    client = _FakeMissionStartClient()
    client.event = {"sequence": 3, "theatre": None, "received_wall_clock_s": 0.0}

    _check_for_new_mission(
        runner,
        crew_console,
        MissionMemory(),
        cast(AircraftLayerClient, client),
        world_model_dir=tmp_path,
    )

    assert runner.world_model_conn is None
    assert runner.world_model_store is None
    assert crew_console.refused is True


def test_check_for_new_mission_first_poll_corrects_a_wrong_initial_theatre(
    tmp_path: Path,
) -> None:
    """An initial theatre given on the command line (`--theatre`) that DCS
    contradicts is replaced on the first poll, not carried until the next
    mission (re)start."""
    syria_path = tmp_path / "syria-full.sqlite"
    afghanistan_path = tmp_path / "afghanistan-full.sqlite"
    _build_region_store(syria_path, "Syria")
    _build_region_store(afghanistan_path, "Afghanistan")
    runner = _runner_on(syria_path, "Syria")
    crew_console = CrewConsole(store=runner.store, tasks=runner.tasks)
    client = _FakeMissionStartClient()
    client.event = {
        "sequence": 1,
        "theatre": "Afghanistan",
        "received_wall_clock_s": 0.0,
    }

    reset_happened = _check_for_new_mission(
        runner,
        crew_console,
        MissionMemory(),
        cast(AircraftLayerClient, client),
        world_model_dir=tmp_path,
    )

    assert reset_happened is False
    assert runner.theatre == "Afghanistan"
    assert runner.world_model_store == ("Afghanistan", afghanistan_path)


def test_enter_refusal_mode_clears_the_store_pair() -> None:
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    runner.world_model_store = ("Syria", Path("syria-full.sqlite"))

    _enter_refusal_mode(runner, None)

    assert runner.world_model_store is None


def test_briefing_accepts_bingo_only_for_the_current_run_in_flight() -> None:
    key = "a" * 64
    token = "b" * 32
    reading = _FakeMissionReadingClient()
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object())
    )
    runner.briefing_state = BriefingState(key=key, phase="lookup")
    reading.deposit_route_result(
        RouteResultInput(key, (), "air", None, run_token=token)
    )
    client = cast(MissionInterpreterClient, reading)
    _advance_mission_briefing(runner, None, client, lifted_off=False)
    assert reading.bingo_calls == [(key, token)]
    assert runner.briefing_state.bingo_fuel_kg is None
    reading.pending_bingo = BingoResult(key, "c" * 32, 500)
    _advance_mission_briefing(runner, None, client, lifted_off=False)
    assert runner.briefing_state.bingo_fuel_kg is None
    reading.pending_bingo = BingoResult(key, token, 0)
    _advance_mission_briefing(runner, None, client, lifted_off=False)
    assert runner.briefing_state.bingo_fuel_kg == 0
