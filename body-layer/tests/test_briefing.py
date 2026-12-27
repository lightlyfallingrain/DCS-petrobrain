"""Tests for `belief.briefing`. One test (or a parametrized group) per
co-moving field transition, named after the row where practical.

`tests/fixtures/mission_understanding_sample.json` (already used by
`test_mission_phase.py`) is reused here as a `"done"` status result's own
`reading` payload -- its `theatre` is `"Syria"`."""

from __future__ import annotations

import json
import re
from pathlib import Path

from belief.area_picture import AreaPicture, parse_area_picture
from belief.briefing import (
    AREAS_POLL_INTERVAL_S,
    AreasResultInput,
    BriefingEvents,
    BriefingState,
    RouteResultInput,
    StatusResultInput,
    advance_briefing_state,
    mission_reading_from_full_reading,
    mission_reading_from_route_result,
)

_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "mission_understanding_sample.json"
_FULL_READING = json.loads(_FIXTURE_PATH.read_text())
_KEY = "a" * 64
_OTHER_KEY = "b" * 64

_SRC = Path(__file__).parent.parent / "src" / "belief" / "briefing.py"


# --- construction-site discipline (module docstring, the ParkedFlightState
# precedent) --------------------------------------------------------------


def test_briefing_py_never_constructs_briefingstate_directly() -> None:
    """`BriefingState(` must never appear as a live call anywhere in this
    file -- every state `advance_briefing_state` produces must flow
    through `dataclasses.replace`, starting from `previous`."""
    text = _SRC.read_text()
    hits = re.findall(r"\bBriefingState\(", text)
    assert hits == [], (
        f"found {len(hits)} direct BriefingState(...) construction(s) in "
        "briefing.py -- every state must be built via replace(previous, ...)"
    )


def _advance(
    previous: BriefingState | None = None,
    mission_reading: object = None,
    *,
    reset: bool = False,
    adopted: bool = False,
    event_key: str | None = None,
    event_theatre: str | None = None,
    on_ground: bool = False,
    route_result: RouteResultInput | None = None,
    status_result: StatusResultInput | None = None,
    lifted_off: bool = False,
    now_wall: float = 1000.0,
    areas_result: AreasResultInput | None = None,
):
    return advance_briefing_state(
        previous if previous is not None else BriefingState(),
        mission_reading,
        reset=reset,
        adopted=adopted,
        event_key=event_key,
        event_theatre=event_theatre,
        on_ground=on_ground,
        route_result=route_result,
        status_result=status_result,
        lifted_off=lifted_off,
        now_wall=now_wall,
        areas_result=areas_result,
    )


# --- row 1: any mission start resets to a clean slate -----------------


def test_row1_reset_with_no_prior_state_goes_to_lookup() -> None:
    state, reading, events = _advance(
        BriefingState(), reset=True, event_key=_KEY, event_theatre="Syria"
    )
    assert state.phase == "lookup"
    assert state.key == _KEY
    assert reading is None
    assert events.start_route_key == _KEY


# --- row 2: mission start, key known -----------------------------------


def test_row2_reset_with_known_key_sets_key_and_lookup_phase() -> None:
    state, _, events = _advance(reset=True, event_key=_KEY, event_theatre="Afghanistan")
    assert state.key == _KEY
    assert state.theatre == "Afghanistan"
    assert state.phase == "lookup"
    assert events.start_route_key == _KEY
    assert events.say_unable is False


def test_row2_reset_adopted_still_starts_route_but_carries_the_flag() -> None:
    """`adopted=True` changes nothing about this transition itself -- the
    route is still loaded either way -- it only marks the resulting state
    so a later cold classification (row 4) can suppress the full-run
    request."""
    state, _, events = _advance(
        reset=True, adopted=True, event_key=_KEY, event_theatre="Syria"
    )
    assert state.adopted is True
    assert state.phase == "lookup"
    assert events.start_route_key == _KEY


def test_row2_reset_not_adopted_defaults_the_flag_false() -> None:
    state, _, _ = _advance(reset=True, event_key=_KEY, event_theatre="Syria")
    assert state.adopted is False


def test_row2_reset_never_inherits_adopted_from_the_previous_state() -> None:
    """A genuine mission (re)start (`adopted=False`) must not leak a
    previous key's `adopted=True` forward via `replace` -- each reset
    builds this field fresh from its own `adopted` argument."""
    previous = BriefingState(phase="running", key=_OTHER_KEY, adopted=True)
    state, _, _ = _advance(
        previous, reset=True, adopted=False, event_key=_KEY, event_theatre="Syria"
    )
    assert state.adopted is False


# --- row 3: mission start, key null ------------------------------------


def test_row3_reset_with_null_key_on_ground_says_unable() -> None:
    state, reading, events = _advance(reset=True, event_key=None, on_ground=True)
    assert state.phase == "failed"
    assert state.key is None
    assert reading is None
    assert events.say_unable is True
    assert events.start_route_key is None


def test_row3_reset_with_null_key_in_air_stays_silent() -> None:
    _, _, events = _advance(reset=True, event_key=None, on_ground=False)
    assert events.say_unable is False


# --- row 4: route result, key current -----------------------------------


def test_row4_cold_route_result_enters_running_and_requests_full() -> None:
    previous = BriefingState(phase="lookup", key=_KEY, theatre="Syria")
    route_result = RouteResultInput(
        key=_KEY, route=((0, 0.0, 0.0), (1, 100.0, 0.0)), start_kind="cold", error=None
    )
    state, reading, events = _advance(previous, route_result=route_result)
    assert state.phase == "running"
    assert state.ground_start is True
    assert reading is not None
    assert [p.index for p in reading.route] == [0, 1]
    assert reading.route[0].epistemic_status == "FACT"
    assert events.request_full_key == _KEY


def test_row4_hot_route_result_runs_full_like_a_cold_one() -> None:
    """User's rule: "hot ground start - do run MI properly" -- a hot start
    is a ground start."""
    previous = BriefingState(phase="lookup", key=_KEY, theatre="Syria")
    route_result = RouteResultInput(
        key=_KEY, route=((0, 0.0, 0.0),), start_kind="hot", error=None
    )
    state, reading, events = _advance(previous, route_result=route_result)
    assert state.phase == "running"
    assert state.ground_start is True
    assert reading is not None
    assert events.request_full_key == _KEY


def test_row4_air_route_result_enters_route_only() -> None:
    previous = BriefingState(phase="lookup", key=_KEY, theatre="Syria")
    route_result = RouteResultInput(key=_KEY, route=(), start_kind="air", error=None)
    state, _, events = _advance(previous, route_result=route_result)
    assert state.phase == "route_only"
    assert state.ground_start is False
    assert events.request_full_key is None


def test_row4_adopted_cold_route_result_never_requests_a_full_run() -> None:
    """A cold-classified *adopted* mission (`body.py` started mid-mission,
    no reset) must never call `request_full` -- an adopted mid-mission
    event never starts a model run, so `_apply_route_result`'s cold branch
    must not set `request_full_key` regardless of `adopted`."""
    previous = BriefingState(phase="lookup", key=_KEY, theatre="Syria", adopted=True)
    route_result = RouteResultInput(
        key=_KEY, route=((0, 0.0, 0.0), (1, 100.0, 0.0)), start_kind="cold", error=None
    )
    state, reading, events = _advance(previous, route_result=route_result)
    assert events.request_full_key is None
    assert state.phase == "route_only"
    assert state.ground_start is True  # still recorded, just never acted on
    assert state.resolving_since_wall is None  # no give-up timer either
    assert reading is not None  # the route itself is still loaded, silently


def test_row4_adopted_hot_route_result_unchanged() -> None:
    """`adopted=True` changes nothing for a non-cold classification --
    `request_full` was never going to be called either way."""
    previous = BriefingState(phase="lookup", key=_KEY, theatre="Syria", adopted=True)
    route_result = RouteResultInput(
        key=_KEY, route=((0, 0.0, 0.0),), start_kind="hot", error=None
    )
    state, _, events = _advance(previous, route_result=route_result)
    assert state.phase == "route_only"
    assert events.request_full_key is None


# --- row 5: route result, key not current -------------------------------


def test_row5_route_result_for_stale_key_is_dropped() -> None:
    previous = BriefingState(phase="lookup", key=_KEY, theatre="Syria")
    route_result = RouteResultInput(
        key=_OTHER_KEY, route=((0, 0.0, 0.0),), start_kind="cold", error=None
    )
    state, reading, events = _advance(previous, route_result=route_result)
    assert state == previous
    assert reading is None
    assert events == BriefingEvents()


def test_radio_presets_follow_the_current_mission_through_full_reading_and_reset() -> (
    None
):
    state, _, _ = _advance(reset=True, event_key=_KEY, event_theatre="Syria")
    route_result = RouteResultInput(
        key=_KEY,
        route=(),
        start_kind="cold",
        error=None,
        radio_presets_hz=(("R-863", 0, 119_700_000), ("R-828", 0, 31_500_000)),
    )
    state, reading, _ = _advance(state, route_result=route_result)
    assert state.radio_preset_hz("R-863", 0) == 119_700_000
    assert state.radio_preset_hz("R-828", 0) == 31_500_000
    assert state.radio_preset_hz("R-828", 1) is None
    assert state.radio_preset_hz("R-828", False) is None

    state, _, _ = _advance(
        state,
        mission_reading=reading,
        status_result=StatusResultInput(_KEY, "done", _FULL_READING, None),
    )
    assert state.phase == "ready"
    assert state.radio_preset_hz("R-863", 0) == 119_700_000

    state, _, _ = _advance(
        state, reset=True, event_key=_OTHER_KEY, event_theatre="Syria"
    )
    assert state.radio_preset_hz("R-863", 0) is None
    state, _, _ = _advance(state, route_result=route_result)
    assert state.radio_preset_hz("R-863", 0) is None


# --- route result, error ------------------------------------------------


def test_route_result_error_on_ground_says_unable() -> None:
    """User's choice: a route-fetch/`.miz`-fetch/parse failure before the
    start kind is known says "unable" when the aircraft is on the ground
    -- he cannot tell hot from cold either at that point, so a hot ramp
    start whose fetch fails also hears it (accepted)."""
    previous = BriefingState(phase="lookup", key=_KEY, theatre="Syria")
    route_result = RouteResultInput(
        key=_KEY, route=None, start_kind=None, error="MI unreachable"
    )
    state, reading, events = _advance(
        previous, route_result=route_result, on_ground=True
    )
    assert state.phase == "failed"
    assert state.resolving_since_wall is None
    assert reading is None
    assert events.say_unable is True


def test_route_result_error_in_air_stays_silent() -> None:
    """Same failure, in the air: logged only, nothing said -- the reason
    is still reachable via the log line this branch writes, never lost."""
    previous = BriefingState(phase="lookup", key=_KEY, theatre="Syria")
    route_result = RouteResultInput(
        key=_KEY, route=None, start_kind=None, error="MI unreachable"
    )
    state, reading, events = _advance(
        previous, route_result=route_result, on_ground=False
    )
    assert state.phase == "failed"
    assert reading is None
    assert events.say_unable is False


# --- row 6: full-reading result, theatre mismatch -----------------------


def test_row6_full_reading_theatre_mismatch_fails_and_says_unable_if_cold() -> None:
    previous = BriefingState(
        phase="running", key=_KEY, theatre="Afghanistan", ground_start=True
    )
    status_result = StatusResultInput(
        key=_KEY, state="done", reading=_FULL_READING, reason=None
    )
    state, reading, events = _advance(previous, status_result=status_result)
    assert state.phase == "failed"
    assert reading is None  # discarded, not the mismatched full reading
    assert events.say_unable is True


def test_row6_full_reading_theatre_mismatch_stays_silent_if_not_cold() -> None:
    previous = BriefingState(
        phase="route_only", key=_KEY, theatre="Afghanistan", ground_start=False
    )
    status_result = StatusResultInput(
        key=_KEY, state="done", reading=_FULL_READING, reason=None
    )
    _, _, events = _advance(previous, status_result=status_result)
    assert events.say_unable is False


# --- row 7: MI status is recorded, no questions edge ---------------------


def test_row7_status_is_recorded_and_says_nothing() -> None:
    """MI has no questions console: no status means "ask the pilot"; the
    state is recorded for the record only."""
    previous = BriefingState(
        phase="running", key=_KEY, theatre="Syria", ground_start=True
    )
    status_result = StatusResultInput(
        key=_KEY, state="running", reading=None, reason=None
    )
    state, _, events = _advance(previous, status_result=status_result)
    assert state.mi_status == "running"
    assert events == BriefingEvents()


# --- row 8: done, key current -------------------------------------------


def test_row8_done_full_reading_replaces_route_only_and_says_ready_if_cold() -> None:
    previous = BriefingState(
        phase="running", key=_KEY, theatre="Syria", ground_start=True
    )
    status_result = StatusResultInput(
        key=_KEY, state="done", reading=_FULL_READING, reason=None
    )
    state, reading, events = _advance(previous, status_result=status_result)
    assert state.phase == "ready"
    assert reading is not None
    assert reading.theatre == "Syria"
    assert [p.name for p in reading.phases] == ["ingress", "attack", "egress"]
    assert events.say_ready is True


def test_row8_done_on_hot_start_never_says_ready() -> None:
    previous = BriefingState(
        phase="route_only", key=_KEY, theatre="Syria", ground_start=False
    )
    status_result = StatusResultInput(
        key=_KEY, state="done", reading=_FULL_READING, reason=None
    )
    _, _, events = _advance(previous, status_result=status_result)
    assert events.say_ready is False


def test_row8_done_fires_say_ready_only_on_the_edge_into_ready() -> None:
    previous = BriefingState(
        phase="running", key=_KEY, theatre="Syria", ground_start=True
    )
    status_result = StatusResultInput(
        key=_KEY, state="done", reading=_FULL_READING, reason=None
    )
    state, _, events = _advance(previous, status_result=status_result)
    assert events.say_ready is True
    # Polling "done" again (e.g. a same-key restart re-attaching) while
    # already "ready" must not re-fire -- the restart path re-arms this
    # via a fresh BriefingState, not by this function re-firing on an
    # unchanged "done".
    _, _, events2 = _advance(state, status_result=status_result)
    assert events2.say_ready is False


# --- row 9: failed/cancelled, and the give-up timer ---------------------


def test_row9_mi_reports_failed_says_unable_if_cold() -> None:
    previous = BriefingState(
        phase="running", key=_KEY, theatre="Syria", ground_start=True
    )
    status_result = StatusResultInput(
        key=_KEY, state="failed", reading=None, reason="model_not_pulled"
    )
    state, _, events = _advance(previous, status_result=status_result)
    assert state.phase == "failed"
    assert events.say_unable is True


def test_row9_mi_reports_cancelled_does_not_say_unable_twice() -> None:
    previous = BriefingState(
        phase="running", key=_KEY, theatre="Syria", ground_start=True
    )
    status_result = StatusResultInput(
        key=_KEY, state="cancelled", reading=None, reason=None
    )
    state, _, events = _advance(previous, status_result=status_result)
    assert events.say_unable is True
    _, _, events2 = _advance(state, status_result=status_result)
    assert events2.say_unable is False


def test_row9_give_up_timer_fires_unable_from_lookup_on_ground() -> None:
    """The start kind is not known yet from `"lookup"`, so this follows the
    on-ground/in-air split rather than firing regardless (user's
    choice)."""
    previous = BriefingState(
        phase="lookup", key=_KEY, theatre="Syria", resolving_since_wall=0.0
    )
    state, _, events = _advance(previous, now_wall=1000.0, on_ground=True)
    assert state.phase == "failed"
    assert events.say_unable is True


def test_row9_give_up_timer_in_lookup_in_air_stays_silent() -> None:
    previous = BriefingState(
        phase="lookup", key=_KEY, theatre="Syria", resolving_since_wall=0.0
    )
    state, _, events = _advance(previous, now_wall=1000.0, on_ground=False)
    assert state.phase == "failed"
    assert events.say_unable is False


def test_row9_give_up_timer_fires_unable_from_running() -> None:
    previous = BriefingState(
        phase="running",
        key=_KEY,
        theatre="Syria",
        ground_start=True,
        resolving_since_wall=0.0,
    )
    state, _, events = _advance(previous, now_wall=1000.0)
    assert state.phase == "failed"
    assert events.say_unable is True


def test_row9_mi_answers_keep_a_long_run_alive() -> None:
    """Observed live: a real reading runs for minutes. MI answering every
    poll ("queued"/"running"/"awaiting_answers") restarts the clock, so
    the give-up only ever measures MI being silent."""
    state = BriefingState(
        phase="running",
        key=_KEY,
        theatre="Syria",
        ground_start=True,
        resolving_since_wall=0.0,
    )
    for t, mi_state in (
        (20.0, "queued"),
        (40.0, "running"),
        (60.0, "awaiting_answers"),
    ):
        state, _, events = _advance(
            state,
            status_result=StatusResultInput(
                key=_KEY, state=mi_state, reading=None, reason=None
            ),
            now_wall=t,
        )
        assert state.phase == "running"
        assert state.resolving_since_wall == t
        assert events.say_unable is False
    # ...and once MI goes silent, the bound applies from its last answer.
    state, _, events = _advance(state, now_wall=60.0 + 1000.0)
    assert state.phase == "failed"
    assert events.say_unable is True


def test_row9_status_for_other_key_does_not_restart_the_clock() -> None:
    previous = BriefingState(
        phase="running",
        key=_KEY,
        theatre="Syria",
        ground_start=True,
        resolving_since_wall=0.0,
    )
    state, _, events = _advance(
        previous,
        status_result=StatusResultInput(
            key=_OTHER_KEY, state="running", reading=None, reason=None
        ),
        now_wall=1000.0,
    )
    assert state.phase == "failed"
    assert events.say_unable is True


def test_row9_give_up_timer_does_not_fire_before_the_bound() -> None:
    previous = BriefingState(
        phase="lookup", key=_KEY, theatre="Syria", resolving_since_wall=990.0
    )
    state, _, events = _advance(previous, now_wall=1000.0)
    assert state.phase == "lookup"
    assert events.say_unable is False


def test_row9_give_up_timer_never_fires_from_route_only_or_ready() -> None:
    for phase in ("route_only", "ready"):
        previous = BriefingState(
            phase=phase, key=_KEY, theatre="Syria", resolving_since_wall=0.0
        )
        state, _, events = _advance(previous, now_wall=1_000_000.0)
        assert state.phase == phase
        assert events.say_unable is False


# --- row 10: lift-off tells MI "airborne" once, with a last areas fetch --


def test_row10_liftoff_on_a_ground_start_marks_airborne_once() -> None:
    for phase in ("running", "ready"):
        previous = BriefingState(
            phase=phase, key=_KEY, theatre="Syria", ground_start=True, areas_revision=4
        )
        state, _, events = _advance(previous, lifted_off=True)
        assert state.airborne_sent is True
        assert events.airborne_key == _KEY and events.areas_since == 4
        _, _, events2 = _advance(state, lifted_off=True)
        assert events2.airborne_key is None and events2.fetch_areas_key is None


def test_row10_liftoff_without_a_ground_start_reading_sends_nothing() -> None:
    for phase in ("lookup", "route_only", "failed"):
        previous = BriefingState(phase=phase, key=_KEY, theatre="Syria")
        _, _, events = _advance(previous, lifted_off=True)
        assert events.airborne_key is None
    air = BriefingState(
        phase="route_only", key=_KEY, theatre="Syria", ground_start=False
    )
    assert _advance(air, lifted_off=True)[2].airborne_key is None


# --- the pilot's areas --------------------------------------------------


def test_areas_polled_on_the_ground_once_ready_at_the_interval() -> None:
    ready = BriefingState(phase="ready", key=_KEY, theatre="Syria", ground_start=True)
    state, _, events = _advance(ready, on_ground=True, now_wall=100.0)
    assert events.fetch_areas_key == _KEY and events.areas_since == 0
    _, _, events2 = _advance(state, on_ground=True, now_wall=101.0)
    assert events2.fetch_areas_key is None
    _, _, events3 = _advance(
        state, on_ground=True, now_wall=100.0 + AREAS_POLL_INTERVAL_S
    )
    assert events3.fetch_areas_key == _KEY
    # Not in the air, not before the reading is in.
    assert _advance(ready, on_ground=False)[2].fetch_areas_key is None
    running = BriefingState(
        phase="running", key=_KEY, theatre="Syria", ground_start=True
    )
    assert _advance(running, on_ground=True)[2].fetch_areas_key is None


def test_newer_areas_applied_older_dropped_and_survive_the_full_reading() -> None:
    picture = parse_area_picture(
        {"areas": [{"kind": "enemy", "outline": [[0, 0], [0, 1], [1, 1]]}]}
    )
    reading = mission_reading_from_route_result(_KEY, "Syria", ((0, 0.0, 0.0),))
    previous = BriefingState(
        phase="running", key=_KEY, theatre="Syria", ground_start=True, areas_revision=2
    )
    stale = AreasResultInput(key=_KEY, revision=2, picture=picture)
    state, held, _ = _advance(previous, reading, areas_result=stale)
    assert held is not None and held.area_picture.empty
    fresh = AreasResultInput(key=_KEY, revision=3, picture=picture)
    state, held, _ = _advance(previous, reading, areas_result=fresh)
    assert state.areas_revision == 3 and held is not None
    assert held.area_picture == picture
    other_key = AreasResultInput(key=_OTHER_KEY, revision=9, picture=AreaPicture())
    _, held2, _ = _advance(state, held, areas_result=other_key)
    assert held2 is not None and held2.area_picture == picture


# --- row 11: mission start, different key, previous run running ---------


def test_row11_reset_with_different_key_while_running_cancels_old_run() -> None:
    previous = BriefingState(
        phase="running", key=_KEY, theatre="Syria", ground_start=True
    )
    state, reading, events = _advance(
        previous, reset=True, event_key=_OTHER_KEY, event_theatre="Syria"
    )
    assert events.cancel_key == _KEY
    assert state.key == _OTHER_KEY
    assert state.phase == "lookup"
    assert reading is None


def test_row11_reset_with_different_key_not_running_does_not_cancel() -> None:
    for phase in ("lookup", "route_only", "ready", "failed"):
        previous = BriefingState(phase=phase, key=_KEY, theatre="Syria")
        _, _, events = _advance(
            previous, reset=True, event_key=_OTHER_KEY, event_theatre="Syria"
        )
        assert events.cancel_key is None


# --- row 12: mission start, same key, previous run running --------------


def test_row12_reset_with_same_key_while_running_does_not_cancel() -> None:
    previous = BriefingState(
        phase="running", key=_KEY, theatre="Syria", ground_start=True
    )
    state, _, events = _advance(
        previous, reset=True, event_key=_KEY, event_theatre="Syria"
    )
    assert events.cancel_key is None
    # Re-issuing start_route_key for the same key is expected (idempotent
    # on the MI side) -- the questions line may legitimately fire again
    # once a fresh status poll reports "awaiting_answers" against the
    # freshly-reset `mi_status=None`.
    assert events.start_route_key == _KEY
    assert state.mi_status is None


def test_compact_briefing_supplies_callsign_flights_until_reset() -> None:
    reading = mission_reading_from_full_reading(
        _KEY,
        None,
        {
            **_FULL_READING,
            "briefing_facts": {
                "value": {
                    "own_callsign": "Colt41",
                    "friendly_flights": [
                        {"callsign": "Springfield 1 2, Uzi 32"},
                        {"callsign": "062"},
                        {"callsign": "Colt42"},
                        {"callsign": "malformed label"},
                        None,
                    ],
                },
            },
        },
    )
    assert reading is not None
    assert reading.callsign_flights == ("colt4", "springfield1", "uzi3")
    _, reset_reading, _ = _advance(
        BriefingState(key=_KEY),
        reading,
        reset=True,
        event_key=_OTHER_KEY,
        event_theatre="Syria",
    )
    assert reset_reading is None
