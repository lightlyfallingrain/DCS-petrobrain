"""The real shipped `config/rules/switches.lua` -- content checks against
the tables the Lua handlers build, plus `seat-pilot` switching nothing
while Petrovich flies."""

from __future__ import annotations

from dataclasses import replace

import pytest

import body as body_module
from belief.ai_pilot_wheel import ParkedFlightState
from belief.aircraft_config import known_aircraft_types
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.effector_sequences import (
    EffectorTable,
    Row,
    SwitchRow,
    WaitRow,
    make_effector_table,
)
from belief.flight_authority import FlightAuthorityState
from rules.actions import ACTION_NAMESPACES, ActionContext, TableRowSpec
from rules.engine import RuleSet, run_trigger_handlers
from rules.loader import DEFAULT_RULES_DIR
from rules.sandbox import RuleSandbox


def _run(
    trigger: str,
    role: str,
    fd_mode: str = "off",
    seat: str = "pilot",
    aircraft_type: str | None = "Mi-24P",
) -> list[EffectorTable]:
    _sequences, registries, had_errors, _polled = body_module._load_effector_config()
    assert had_errors is False
    registry = registries["mi-24p"]
    console = CrewConsole(store=ContactStore())
    console.flight_authority_state = replace(FlightAuthorityState(), fd_mode=fd_mode)
    console.parked_flight_state = ParkedFlightState(player_seat=seat)
    tables: list[EffectorTable] = []

    def validate(name: str, value: str) -> str | None:
        effector = registry.get(name)
        if effector is None or value not in effector.values:
            return f"bad row {name!r} {value!r}"
        return None

    def request(
        specs: list[TableRowSpec], step: float | None, label: str
    ) -> str | None:
        rows: list[Row] = [
            WaitRow(wait_s=spec)
            if isinstance(spec, float)
            else SwitchRow(None, spec[0], spec[1], spec[2], "")
            for spec in specs
        ]
        tables.append(make_effector_table(rows, step, label, registry))
        return None

    ctx = ActionContext(
        console=console, validate_effector_row=validate, request_effector_table=request
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(
        DEFAULT_RULES_DIR, sandbox, ACTION_NAMESPACES, ctx, known_aircraft_types()
    )
    assert rule_set.failures == ()
    outcome = run_trigger_handlers(rule_set, trigger, role, sandbox, aircraft_type)
    assert not outcome.error
    return tables


def _switches(table: EffectorTable) -> list[tuple[str, str]]:
    return [(r.effector, r.value) for r in table.rows if isinstance(r, SwitchRow)]


def _waits(table: EffectorTable) -> list[float]:
    return [r.wait_s for r in table.rows if isinstance(r, WaitRow)]


@pytest.mark.parametrize("role", ["pilot", "copilot"])
def test_controls_to_petrovich_turns_every_sau_channel_and_the_stops_off(
    role: str,
) -> None:
    # User's rule: H, K, T off and B "set off on take"; stops off.
    # Momentary buttons are press / wait 0.5 s / release. Either seat.
    (table,) = _run("controls-to-petrovich", role, fd_mode="m1")
    assert _switches(table) == [
        ("p_sau_h_channel_off", "on"),
        ("p_sau_h_channel_off", "off"),
        ("p_sau_k_channel_off", "on"),
        ("p_sau_k_channel_off", "off"),
        ("p_sau_t_channel_off", "on"),
        ("p_sau_t_channel_off", "off"),
        ("p_sau_b_channel_off", "on"),
        ("p_sau_b_channel_off", "off"),
        ("p_spuu_power", "off"),
    ]
    assert _waits(table) == [0.5] * 4
    assert table.step_delay_s == 0.0
    assert all(r.petrovich_says == "" for r in table.rows if isinstance(r, SwitchRow))


@pytest.mark.parametrize("role", ["pilot", "copilot"])
def test_controls_to_player_turns_hkt_and_the_stops_on(role: str) -> None:
    # Was `controls-to-player.md`: B (altitude) is left off at hand-back.
    (table,) = _run("controls-to-player", role)
    assert _switches(table) == [
        ("p_sau_h_channel_on", "on"),
        ("p_sau_h_channel_on", "off"),
        ("p_sau_k_channel_on", "on"),
        ("p_sau_k_channel_on", "off"),
        ("p_sau_t_channel_on", "on"),
        ("p_sau_t_channel_on", "off"),
        ("p_spuu_power", "on"),
    ]
    assert _waits(table) == [0.5] * 3
    assert table.step_delay_s == 0.0


_DAMPER = [("p_pedal_damper", "on"), ("p_pedal_damper_cover", "closed")]


@pytest.mark.parametrize("fd_mode", ["off", "taking"])
def test_seat_pilot_sets_the_stops_and_damper_when_you_fly(fd_mode: str) -> None:
    (table,) = _run("seat-pilot", "copilot", fd_mode=fd_mode)
    assert _switches(table) == [("p_spuu_power", "on"), *_DAMPER]
    assert table.step_delay_s is None


@pytest.mark.parametrize("fd_mode", ["m1", "m2"])
def test_seat_pilot_switches_nothing_while_petrovich_flies(fd_mode: str) -> None:
    # Neither the stops (U13) nor the pedal damper (user, 2026-12-22).
    assert _run("seat-pilot", "copilot", fd_mode=fd_mode) == []


def test_the_three_tables_are_no_longer_md_files() -> None:
    sequences, _registry, _errors, _polled = body_module._load_effector_config()
    for trigger in ("controls-to-petrovich", "controls-to-player", "seat-pilot"):
        assert not any(key[2] == trigger for key in sequences)


@pytest.mark.parametrize("aircraft_type", ["UH-1H", None])
@pytest.mark.parametrize(
    "trigger", ["controls-to-petrovich", "controls-to-player", "seat-pilot"]
)
def test_the_switch_rules_are_the_mi_24ps_own(
    trigger: str, aircraft_type: str | None
) -> None:
    """BL-18: another aircraft, or one not yet known, switches nothing."""
    assert _run(trigger, "copilot", aircraft_type=aircraft_type) == []
