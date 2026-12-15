"""Lua-built effector tables in `belief.effector_engine` --
`plans/lua-trigger-rules/plan.md` Stage 1: the serial table queue (U4),
the `fired` record (alignment E1), and `make_effector_table`. Pure
functions against a fake aircraft client, same posture as
`test_effector_engine.py`."""

from __future__ import annotations

from pathlib import Path
from typing import cast

import pytest

from aircraft_client import AircraftLayerClient
from belief.effector_engine import (
    AIRCRAFT,
    EFFECTOR_SEQUENCE_STEP_DELAY_S,
    PETROVICH_ROLE,
    EffectorRunState,
    EffectorTrigger,
    advance,
    drain_fired,
    enqueue_table,
    fire_trigger,
)
from belief.effector_registry import EffectorDef
from belief.effector_sequences import (
    Condition,
    EffectorTable,
    Row,
    SequenceFile,
    SwitchRow,
    WaitRow,
    make_effector_table,
)


class _FakeClient:
    def __init__(self) -> None:
        self.writes: list[tuple[int, int, float]] = []
        self.read_values: dict[int, float] = {}

    def write_cockpit_switch(self, device: int, cmd: int, value: float) -> None:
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
    return SwitchRow(
        condition=None, effector=effector, value=value, petrovich_says=says, comment=""
    )


def _table(rows: list[Row], step: float | None = None) -> EffectorTable:
    return make_effector_table(rows, step, "test.lua", _REGISTRY)


def _advance(
    state: EffectorRunState,
    now: float,
    client: _FakeClient,
    sequences: dict[tuple[str, str, str], SequenceFile] | None = None,
) -> EffectorRunState:
    return advance(
        state,
        now,
        cast(AircraftLayerClient, client),
        sequences or {},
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


def test_table_and_md_run_both_progress() -> None:
    client = _FakeClient()
    sequence = SequenceFile(
        aircraft=AIRCRAFT,
        petrovich_role=PETROVICH_ROLE,
        trigger=EffectorTrigger.SEAT_PILOT.value,
        rows=(_row("damper", "on"),),
        source_path=Path("seat-pilot.md"),
        read_args=frozenset({_DAMPER.arg}),
    )
    state = fire_trigger(EffectorRunState(), EffectorTrigger.SEAT_PILOT, now_sim=0.0)
    state = enqueue_table(state, _table([_row("stops", "on")]), now_sim=0.0)
    state = _advance(
        state,
        0.0,
        client,
        {(AIRCRAFT, PETROVICH_ROLE, EffectorTrigger.SEAT_PILOT.value): sequence},
    )
    assert sorted(client.writes) == [(1, 3001, 1.0), (1, 3002, 1.0)]


def test_empty_table_is_not_queued() -> None:
    state = enqueue_table(EffectorRunState(), _table([]), now_sim=0.0)
    assert state.table_queue == ()


def test_mission_reset_drops_the_queue() -> None:
    # The reset replaces `EffectorRunState` wholesale (D11); a fresh one
    # carries no queue and no unhandled firing.
    queued = enqueue_table(EffectorRunState(), _table([_row("stops", "on")]), 0.0)
    assert queued.table_queue != ()
    fresh = EffectorRunState()
    assert fresh.table_queue == () and fresh.fired == ()


def test_fired_records_every_call_in_order_and_drains() -> None:
    state = fire_trigger(EffectorRunState(), EffectorTrigger.SEAT_PILOT, 0.0)
    # A second fire while the run is still live: run is pending, but the
    # rules still see a second firing (alignment E1).
    state = fire_trigger(state, EffectorTrigger.SEAT_PILOT, 0.1)
    state = fire_trigger(state, EffectorTrigger.SEAT_PILOT, 0.2)
    state = fire_trigger(state, EffectorTrigger.CONTROLS_TO_PLAYER, 0.2)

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
        (
            [
                SwitchRow(
                    condition=Condition(effector="stops", op="=", value="on"),
                    effector="damper",
                    value="on",
                    petrovich_says="",
                    comment="",
                )
            ],
            "no condition",
        ),
    ],
)
def test_make_effector_table_rejects_what_a_md_file_would(
    rows: list[Row], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        make_effector_table(rows, None, "x.lua", _REGISTRY)


def test_make_effector_table_computes_read_args() -> None:
    table = _table([_row("stops", "on"), WaitRow(wait_s=0.5), _row("damper", "off")])
    assert table.read_args == frozenset({_STOPS.arg, _DAMPER.arg})
