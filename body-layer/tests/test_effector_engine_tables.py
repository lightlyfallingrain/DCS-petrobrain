"""Lua-built effector tables in `belief.effector_engine`: the serial table
queue, the `fired` record, and `make_effector_table`. Pure functions
against a fake aircraft client, same posture as
`test_effector_engine.py`."""

from __future__ import annotations

from dataclasses import replace
from typing import cast

import pytest

from aircraft_client import AircraftLayerClient, AircraftLayerError
from belief.effector_engine import (
    EFFECTOR_SEQUENCE_STEP_DELAY_S,
    EffectorRunState,
    EffectorTrigger,
    advance,
    drain_fired,
    enqueue_table,
    fire_trigger,
    has_pending_trigger,
    request_write,
)
from belief.effector_registry import EffectorDef
from belief.effector_sequences import (
    EffectorTable,
    Row,
    SwitchRow,
    WaitRow,
    make_effector_table,
)


class _FakeClient:
    def __init__(self) -> None:
        self.writes: list[tuple[int, int, float]] = []
        self.read_values: dict[int, float] = {}
        self.fail_writes = False

    def write_cockpit_switch(self, device: int, cmd: int, value: float) -> None:
        if self.fail_writes:
            raise AircraftLayerError("simulated write failure")
        self.writes.append((device, cmd, value))

    def read_args(self, args: list[int]) -> dict[str, float]:
        return {str(a): self.read_values[a] for a in args if a in self.read_values}


_STOPS = EffectorDef(
    name="stops",
    source_element="STOPS-PTR",
    device=1,
    cmd=3001,
    arg=101,
    values={"on": 1.0, "off": 0.0},
    shape="default_2_position_tumb",
)
_DAMPER = EffectorDef(
    name="damper",
    source_element="DAMPER-PTR",
    device=1,
    cmd=3002,
    arg=102,
    values={"on": 1.0, "off": 0.0},
    shape="default_2_position_tumb",
)
_SAU_BUTTON = EffectorDef(
    name="sau_button",
    source_element="SAU-PTR",
    device=2,
    cmd=3003,
    arg=103,
    values={"on": 1.0, "off": 0.0},
    shape="default_square_button",
    blind_write=True,
)
_REGISTRY = {"stops": _STOPS, "damper": _DAMPER, "sau_button": _SAU_BUTTON}


def _row(effector: str, value: str, says: str = "") -> SwitchRow:
    return SwitchRow(effector, value, says)


def _table(rows: list[Row], step: float | None = None) -> EffectorTable:
    return make_effector_table(rows, step, "test.lua", _REGISTRY)


def _advance(
    state: EffectorRunState,
    now: float,
    client: _FakeClient,
) -> EffectorRunState:
    return advance(
        state,
        now,
        cast(AircraftLayerClient, client),
        _REGISTRY,
    )


def test_queued_table_writes_one_row_per_step_and_speaks_says() -> None:
    client = _FakeClient()
    state = enqueue_table(
        EffectorRunState(),
        _table([_row("stops", "on", "stops on"), _row("damper", "on")]),
        now_sim=10.0,
    )

    state = _advance(state, 10.0, client)
    assert client.writes == [(1, 3001, 1.0)]
    assert state.spoken == ("Stops on.",)

    state = _advance(state, 10.0 + EFFECTOR_SEQUENCE_STEP_DELAY_S / 2, client)
    assert len(client.writes) == 1

    state = _advance(state, 10.0 + EFFECTOR_SEQUENCE_STEP_DELAY_S, client)
    assert client.writes[-1] == (1, 3002, 1.0)
    assert state.table_queue == ()


def test_table_step_delay_zero_writes_back_to_back_in_one_poll() -> None:
    client = _FakeClient()
    state = enqueue_table(
        EffectorRunState(),
        _table([_row("stops", "on"), _row("damper", "on")], step=0.0),
        now_sim=0.0,
    )
    state = _advance(state, 0.0, client)
    assert len(client.writes) == 2
    assert state.table_queue == ()


def test_wait_row_holds_a_momentary_press_before_release() -> None:
    client = _FakeClient()
    state = enqueue_table(
        EffectorRunState(),
        _table(
            [_row("sau_button", "on"), WaitRow(wait_s=0.5), _row("sau_button", "off")],
            step=0.0,
        ),
        now_sim=0.0,
    )
    state = _advance(state, 0.0, client)
    assert client.writes == [(2, 3003, 1.0)]
    state = _advance(state, 0.4, client)
    assert client.writes == [(2, 3003, 1.0)]
    state = _advance(state, 0.5, client)
    assert client.writes == [(2, 3003, 1.0), (2, 3003, 0.0)]
    assert state.table_queue == ()


def test_row_already_at_value_is_skipped_but_still_speaks() -> None:
    client = _FakeClient()
    client.read_values[_STOPS.arg] = 1.0
    state = enqueue_table(
        EffectorRunState(), _table([_row("stops", "on", "stops on")]), now_sim=0.0
    )
    state = _advance(state, 0.0, client)
    assert client.writes == []
    assert state.spoken == ("Stops on.",)
    assert state.table_queue == ()


def test_two_tables_run_one_after_the_other() -> None:
    client = _FakeClient()
    state = enqueue_table(
        EffectorRunState(),
        _table([_row("stops", "on"), _row("damper", "on")]),
        now_sim=0.0,
    )
    state = enqueue_table(state, _table([_row("sau_button", "on")]), now_sim=0.0)

    state = _advance(state, 0.0, client)
    # First table's first row only; the second table has not started.
    assert client.writes == [(1, 3001, 1.0)]
    assert len(state.table_queue) == 2

    state = _advance(state, EFFECTOR_SEQUENCE_STEP_DELAY_S, client)
    # First table finishes; the second starts the same poll.
    assert client.writes[1:] == [(1, 3002, 1.0), (2, 3003, 1.0)]
    assert state.table_queue == ()


def test_empty_table_is_not_queued() -> None:
    state = enqueue_table(EffectorRunState(), _table([]), now_sim=0.0)
    assert state.table_queue == ()


def test_mission_reset_drops_the_queue() -> None:
    # The reset replaces `EffectorRunState` wholesale; a fresh one carries
    # no queue and no unhandled firing.
    queued = enqueue_table(EffectorRunState(), _table([_row("stops", "on")]), 0.0)
    assert queued.table_queue != ()
    fresh = EffectorRunState()
    assert fresh.table_queue == () and fresh.fired == ()


def test_fired_records_every_call_in_order_and_drains() -> None:
    state = fire_trigger(EffectorRunState(), EffectorTrigger.SEAT_PILOT)
    # Every firing is recorded even before the first one has been delivered.
    state = fire_trigger(state, EffectorTrigger.SEAT_PILOT)
    state = fire_trigger(state, EffectorTrigger.SEAT_PILOT)
    state = fire_trigger(state, EffectorTrigger.CONTROLS_TO_PLAYER)

    state, fired = drain_fired(state)
    assert fired == (
        EffectorTrigger.SEAT_PILOT,
        EffectorTrigger.SEAT_PILOT,
        EffectorTrigger.SEAT_PILOT,
        EffectorTrigger.CONTROLS_TO_PLAYER,
    )
    assert state.fired == ()
    assert drain_fired(state)[1] == ()


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([_row("nope", "on")], "unknown effector"),
        ([_row("stops", "maybe")], "has no value"),
    ],
)
def test_make_effector_table_rejects_invalid_switch_rows(
    rows: list[Row], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        make_effector_table(rows, None, "x.lua", _REGISTRY)


def test_queued_writes_skip_values_missing_from_the_active_registry() -> None:
    client = _FakeClient()
    state = enqueue_table(
        EffectorRunState(), _table([_row("stops", "on", "stops on")]), 0.0
    )
    state = request_write(state, "request", "stops", "on", "stops on", 0.0)
    registry = {"stops": replace(_STOPS, values={"off": 0.0})}

    result = advance(state, 0.0, cast(AircraftLayerClient, client), registry)

    assert client.writes == []
    assert result.spoken == ()
    assert result.table_queue == ()
    assert result.ad_hoc_runs == {}


def test_make_effector_table_computes_read_args() -> None:
    table = _table([_row("stops", "on"), WaitRow(wait_s=0.5), _row("damper", "off")])
    assert table.read_args == frozenset({_STOPS.arg, _DAMPER.arg})


def test_pending_work_tracks_its_own_trigger_through_the_queue() -> None:
    trigger = EffectorTrigger.ATGM_IMPACT
    state = fire_trigger(EffectorRunState(), trigger)
    assert has_pending_trigger(state, trigger)
    state, _ = drain_fired(state)
    assert not has_pending_trigger(state, trigger)

    state = enqueue_table(state, _table([WaitRow(2.0), _row("stops", "on")]), 0.0)
    impact = make_effector_table(
        [_row("sau_button", "on"), WaitRow(1.0), _row("sau_button", "off")],
        0.0,
        "test.lua",
        _REGISTRY,
        origin=trigger,
    )
    state = enqueue_table(state, impact, 0.0)
    state = enqueue_table(state, _table([WaitRow(5.0), _row("damper", "on")]), 0.0)
    client = _FakeClient()

    state = _advance(state, 0.0, client)
    assert has_pending_trigger(state, trigger)
    assert client.writes == []

    state = _advance(state, 2.0, client)
    assert has_pending_trigger(state, trigger)
    assert client.writes[-1] == (2, 3003, 1.0)

    client.fail_writes = True
    state = _advance(state, 3.0, client)
    assert has_pending_trigger(state, trigger)
    assert client.writes[-1] == (2, 3003, 1.0)

    client.fail_writes = False
    state = _advance(state, 4.0, client)
    assert not has_pending_trigger(state, trigger)
    assert state.table_queue
    assert client.writes[-1] == (2, 3003, 0.0)


def test_repeated_firings_allow_two_tables_with_the_same_origin() -> None:
    trigger = EffectorTrigger.SEAT_PILOT
    state = fire_trigger(fire_trigger(EffectorRunState(), trigger), trigger)
    state, fired = drain_fired(state)
    for origin in fired:
        table = make_effector_table(
            [_row("sau_button", "on")], 0.0, "test.lua", _REGISTRY, origin=origin
        )
        state = enqueue_table(state, table, 0.0)

    client = _FakeClient()
    state = _advance(state, 0.0, client)
    assert client.writes == [(2, 3003, 1.0), (2, 3003, 1.0)]
    assert not has_pending_trigger(state, trigger)
