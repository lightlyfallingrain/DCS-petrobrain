""" "launch" presses Fire Shturm (6/3036) then releases it, on a
background thread, and always releases even when the press write fails
-- required (only the copilot launches the ATGM; see
`test_launch_refused_from_the_pilot_seat` below), not a testing aid."""

from __future__ import annotations

import threading
from typing import cast

import pytest
from shipped_rules import install_rules

import belief.crew_console as crew_console_module
from aircraft_client import AircraftLayerClient, AircraftLayerError
from belief.ai_pilot_wheel import ParkedFlightState
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole


class _FakeClient:
    def __init__(self, fail_press: bool = False) -> None:
        self.writes: list[tuple[int, int, float]] = []
        self.released = threading.Event()
        self._fail_press = fail_press

    def write_cockpit_switch(self, device: int, cmd: int, value: float) -> None:
        self.writes.append((device, cmd, value))
        if value == 0.0:
            self.released.set()
        elif self._fail_press:
            raise AircraftLayerError("boom")


def _console(client: _FakeClient) -> CrewConsole:
    console = CrewConsole(
        store=ContactStore(), aircraft_client=cast(AircraftLayerClient, client)
    )
    install_rules(console)
    return console


def test_launch_presses_then_releases_fire_shturm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(crew_console_module, "_LAUNCH_PRESS_S", 0.0)
    client = _FakeClient()

    assert _console(client).handle_command("launch", now_sim=0.0) == ["Launching."]

    assert client.released.wait(2.0)
    assert client.writes == [(6, 3036, 1.0), (6, 3036, 0.0)]


def test_launch_releases_even_when_the_press_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(crew_console_module, "_LAUNCH_PRESS_S", 0.0)
    client = _FakeClient(fail_press=True)

    _console(client).handle_command("launch", now_sim=0.0)

    assert client.released.wait(2.0)
    assert client.writes == [(6, 3036, 1.0), (6, 3036, 0.0)]


def test_launch_without_aircraft_link_is_unable() -> None:
    console = CrewConsole(store=ContactStore())
    install_rules(console)

    assert console.handle_command("launch", now_sim=0.0) == [
        "Unable, no aircraft link."
    ]


def test_launch_refused_from_the_pilot_seat() -> None:
    """Seat-gated ahead of everything else this handler does, including
    the aircraft-link check above: bare "Unable.", no cockpit write at
    all."""
    client = _FakeClient()
    console = _console(client)
    console.parked_flight_state = ParkedFlightState(player_seat="operator")

    lines = console.handle_command("launch", now_sim=0.0)

    assert lines == ["Unable."]
    assert client.writes == []
