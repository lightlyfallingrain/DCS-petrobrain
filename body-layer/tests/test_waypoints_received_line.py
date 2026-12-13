"""`[[BL-B143]]` (`plans/waypoints/plan.md`, amendment 4) -- after the brief
page's "Send to Petrovich" replaces his waypoints, Petrovich says
"Commander, new waypoints received." once, held until the intercom (ICS) is
open. DCS World video game add-on."""

from __future__ import annotations

import io
from typing import cast

from aircraft_client import AircraftLayerClient
from belief.contacts import ContactStore
from belief.crew_console import WAYPOINTS_RECEIVED_LINE, CrewConsole
from belief.waypoints import Waypoint
from body import ConsolePerceptionRunner, _on_waypoints_changed


def _console() -> tuple[CrewConsole, io.StringIO]:
    output = io.StringIO()
    return CrewConsole(store=ContactStore(), output=output), output


def _runner() -> ConsolePerceptionRunner:
    return ConsolePerceptionRunner(aircraft_client=cast(AircraftLayerClient, object()))


def test_line_wording() -> None:
    assert WAYPOINTS_RECEIVED_LINE == "Commander, new waypoints received."


def test_held_while_intercom_closed_then_spoken_once() -> None:
    console, output = _console()
    console.waypoints_received_pending = True

    console.drain_waypoints_received(1.0, intercom_open=False)
    assert output.getvalue() == ""
    assert console.waypoints_received_pending is True

    console.drain_waypoints_received(2.0, intercom_open=True)
    assert output.getvalue() == WAYPOINTS_RECEIVED_LINE + "\n"
    assert console.waypoints_received_pending is False

    console.drain_waypoints_received(3.0, intercom_open=True)
    assert output.getvalue() == WAYPOINTS_RECEIVED_LINE + "\n"


def test_held_while_silenced() -> None:
    console, output = _console()
    console.waypoints_received_pending = True
    console.silenced = True
    console.drain_waypoints_received(1.0, intercom_open=True)
    assert output.getvalue() == ""
    assert console.waypoints_received_pending is True


def test_send_queues_the_line() -> None:
    runner = _runner()
    console, _ = _console()
    generation = runner.waypoints.set_all([Waypoint(index=0, x=1.0, z=2.0, label=None)])
    _on_waypoints_changed(runner, "set", generation, 1, console=console)
    assert console.waypoints_received_pending is True


def test_delete_alone_queues_nothing() -> None:
    runner = _runner()
    console, _ = _console()
    generation = runner.waypoints.clear()
    _on_waypoints_changed(runner, "delete", generation, 0, console=console)
    assert console.waypoints_received_pending is False


def test_send_overtaken_by_mission_start_queues_nothing() -> None:
    runner = _runner()
    console, _ = _console()
    generation = runner.waypoints.set_all([Waypoint(index=0, x=1.0, z=2.0, label=None)])
    runner.waypoints.clear()
    _on_waypoints_changed(runner, "set", generation, 1, console=console)
    assert console.waypoints_received_pending is False


def test_mission_restart_drops_a_pending_line() -> None:
    console, _ = _console()
    console.waypoints_received_pending = True
    console.reset_for_new_mission()
    assert console.waypoints_received_pending is False
