"""`belief.mode1_switch_hold` (BL-B183) against the shipped Mi-24P registry."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

import pytest

import body as body_module
from belief.effector_engine import EffectorRunState, enqueue_table
from belief.effector_registry import EffectorDef
from belief.effector_sequences import Row, SwitchRow, WaitRow, make_effector_table
from belief.mode1_switch_hold import (
    ENTRY_LABEL,
    MODE1_HOLD_RETRY_S,
    SAU_ON_LAMP_ARGS,
    correction_due,
    correction_rows,
    enabled,
    entry_rows,
    handover_rows,
    hold_table_queued,
    polled_args,
    required_effectors,
)


@pytest.fixture(scope="module")
def registry() -> Mapping[str, EffectorDef]:
    _sequences, registries, had_errors, _polled = body_module._load_effector_config()
    assert had_errors is False
    return registries["mi-24p"]


def _switches(rows: list[Row]) -> list[tuple[str, str]]:
    return [(r.effector, r.value) for r in rows if isinstance(r, SwitchRow)]


def _press(button: str) -> list[tuple[str, str]]:
    return [(button, "on"), (button, "off")]


_ALL_OFF_SWITCHES = [
    ("p_spuu_power", "off"),
    ("p_pedal_damper_cover", "open"),
    ("p_pedal_damper", "off"),
    ("p_pedal_damper_op_cover", "open"),
    ("p_pedal_damper_op", "off"),
]


def _all_off_readback(registry: Mapping[str, EffectorDef]) -> dict[str, float]:
    readback = {str(arg): 0.0 for arg in SAU_ON_LAMP_ARGS.values()}
    for name in ("p_spuu_power", "p_pedal_damper", "p_pedal_damper_op"):
        readback[str(registry[name].arg)] = registry[name].values["off"]
    return readback


def test_the_shipped_registry_has_every_switch(
    registry: Mapping[str, EffectorDef],
) -> None:
    assert enabled(registry)
    for name in required_effectors():
        assert name in registry


def test_without_a_switch_there_is_no_hold(registry: Mapping[str, EffectorDef]) -> None:
    partial = {k: v for k, v in registry.items() if k != "p_pedal_damper_op"}
    assert not enabled(partial)
    assert polled_args(partial) == {}
    assert correction_rows({"279": 1.0}, partial) == []


def test_entry_turns_everything_off() -> None:
    rows = entry_rows()
    assert _switches(rows) == [
        *_press("p_sau_h_channel_off"),
        *_press("p_sau_k_channel_off"),
        *_press("p_sau_t_channel_off"),
        *_press("p_sau_b_channel_off"),
        *_ALL_OFF_SWITCHES,
    ]
    assert [r.wait_s for r in rows if isinstance(r, WaitRow)] == [0.5] * 4


def test_handover_turns_everything_on_but_sau_b() -> None:
    rows = handover_rows()
    assert _switches(rows) == [
        *_press("p_sau_h_channel_on"),
        *_press("p_sau_k_channel_on"),
        *_press("p_sau_t_channel_on"),
        ("p_spuu_power", "on"),
        ("p_pedal_damper", "on"),
        ("p_pedal_damper_cover", "closed"),
        ("p_pedal_damper_op", "on"),
        ("p_pedal_damper_op_cover", "closed"),
    ]
    assert all("_b_" not in name for name, _ in _switches(rows))


def test_the_tables_build_against_the_registry(
    registry: Mapping[str, EffectorDef],
) -> None:
    for rows in (entry_rows(), handover_rows()):
        table = make_effector_table(rows, 0.0, ENTRY_LABEL, registry)
        assert len(table.rows) == len(rows)


def test_polled_args_are_the_lamps_and_the_switches(
    registry: Mapping[str, EffectorDef],
) -> None:
    assert set(polled_args(registry)) == {
        279,
        281,
        294,
        296,
        registry["p_spuu_power"].arg,
        registry["p_pedal_damper"].arg,
        registry["p_pedal_damper_op"].arg,
    }


def test_nothing_on_needs_no_correction(registry: Mapping[str, EffectorDef]) -> None:
    assert correction_rows(_all_off_readback(registry), registry) == []


def test_no_readback_needs_no_correction(registry: Mapping[str, EffectorDef]) -> None:
    assert correction_rows(None, registry) == []
    assert correction_rows({}, registry) == []
    assert correction_rows({"279": float("nan")}, registry) == []


@pytest.mark.parametrize(("channel", "arg"), sorted(SAU_ON_LAMP_ARGS.items()))
def test_a_lit_sau_lamp_is_pressed_off(
    registry: Mapping[str, EffectorDef], channel: str, arg: int
) -> None:
    readback = _all_off_readback(registry)
    readback[str(arg)] = 1.0
    assert _switches(correction_rows(readback, registry)) == _press(
        f"p_sau_{channel}_channel_off"
    )


def test_switches_read_on_are_switched_off(registry: Mapping[str, EffectorDef]) -> None:
    readback = _all_off_readback(registry)
    for name in ("p_spuu_power", "p_pedal_damper", "p_pedal_damper_op"):
        readback[str(registry[name].arg)] = registry[name].values["on"]
    assert _switches(correction_rows(readback, registry)) == _ALL_OFF_SWITCHES


def test_only_the_operator_damper_on(registry: Mapping[str, EffectorDef]) -> None:
    readback = _all_off_readback(registry)
    readback[str(registry["p_pedal_damper_op"].arg)] = 1.0
    assert _switches(correction_rows(readback, registry)) == [
        ("p_pedal_damper_op_cover", "open"),
        ("p_pedal_damper_op", "off"),
    ]


def test_a_queued_hold_table_is_found(registry: Mapping[str, EffectorDef]) -> None:
    state = EffectorRunState()
    assert not hold_table_queued(state)
    other = make_effector_table(
        [SwitchRow(None, "observ", "on", "", "")], None, "rule", registry
    )
    state = enqueue_table(state, other, 1.0)
    assert not hold_table_queued(state)
    state = enqueue_table(
        state, make_effector_table(entry_rows(), 0.0, ENTRY_LABEL, registry), 1.0
    )
    assert hold_table_queued(state)
    assert not hold_table_queued(replace(state, table_queue=()))


def test_correction_waits_the_retry_interval() -> None:
    assert correction_due(None, 10.0)
    assert not correction_due(10.0, 10.0 + MODE1_HOLD_RETRY_S - 0.01)
    assert correction_due(10.0, 10.0 + MODE1_HOLD_RETRY_S)
