"""A `look <where>` queued behind "need observ, confirm" waits for the gyros
to align before sweeping, lapses with "unable, guidance unit not ready."
after `POINT_READY_TIMEOUT_S`, and is dropped silently by a superseding
command, the pilot's "observ off" or an attack run.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; the 9K113 is a simulated sight.
"""

from __future__ import annotations

from shipped_rules import install_rules

from belief.contacts import ContactStore
from belief.crew_console import CrewConsole, PendingPointRequest
from belief.optic_policy import POINT_READY_TIMEOUT_S, BoundedSightLook
from belief.tasks import TaskStore
from perception.gaze import ScanAzimuth
from perception.geometry import GeoPosition


def _console_waiting() -> CrewConsole:
    console = CrewConsole(store=ContactStore(), tasks=TaskStore())
    console.on_ground = False
    console.sight_ready = True
    console.sight_phase_is_sighting = True
    console.pending_point_request = PendingPointRequest(
        slots={"clock": 2}, requested_sim=0.0
    )
    return console


def test_waits_while_the_gyros_align() -> None:
    console = _console_waiting()
    assert console.drain_pending_point_request(now_sim=10.0) == []
    assert console.pending_point_request is not None
    assert console.point_request_transition is None


def test_starts_once_aligned() -> None:
    console = _console_waiting()
    console.drain_pending_point_request(now_sim=5.0)
    console.sight_aligned = True
    assert console.drain_pending_point_request(now_sim=12.0) == ["Two o'clock."]
    assert isinstance(console.point_request_transition, BoundedSightLook)
    assert console.pending_point_request is None


def test_measured_alignment_fits_inside_the_wait() -> None:
    # 10-13 s measured from "observ on" to lamp 898.
    assert POINT_READY_TIMEOUT_S > 13.0


def test_lapses_with_unable_after_the_wait() -> None:
    console = _console_waiting()
    lines = console.drain_pending_point_request(now_sim=POINT_READY_TIMEOUT_S + 1.0)
    assert lines == ["Unable, guidance unit not ready."]
    assert console.pending_point_request is None


def test_cancel_scan_drops_it_silently() -> None:
    console = _console_waiting()
    install_rules(console)
    console.handle_command("cancel_scan", now_sim=1.0)
    assert console.pending_point_request is None
    console.sight_aligned = True
    assert console.drain_pending_point_request(now_sim=12.0) == []


def test_a_newer_scan_command_drops_it() -> None:
    console = _console_waiting()
    console.scan_angles(ScanAzimuth(-60, 30, False), "left", now_sim=1.0)
    assert console.pending_point_request is None


def test_point_scan_rule_action_drops_it() -> None:
    console = _console_waiting()
    result = console.scan_point(GeoPosition(x=5000.0, z=0.0, alt_m=380.0), 1000.0, 1.0)
    assert result["ok"] is True
    assert console.pending_point_request is None


def test_observ_off_drops_it_silently() -> None:
    console = _console_waiting()
    install_rules(console, aircraft_type="Mi-24P")
    console.handle_command("observ_off", now_sim=1.0)
    assert console.pending_point_request is None


def test_attack_run_drops_it_silently() -> None:
    console = _console_waiting()
    console.attack_run_engaged = True
    assert console.drain_pending_point_request(now_sim=1.0) == []
    assert console.pending_point_request is None


def _console_aligning() -> CrewConsole:
    """OBSERV on, the gyros not yet aligned (`[[BL-B170]]`)."""
    console = CrewConsole(store=ContactStore(), tasks=TaskStore())
    console.on_ground = False
    console.sight_ready = True
    console.sight_phase_is_sighting = True
    install_rules(console)
    return console


def test_an_immediate_look_while_aligning_stands_by() -> None:
    console = _console_aligning()
    lines = console.handle_command("point", now_sim=3.0, slots={"clock": 2})
    assert lines == ["Stand by."]
    assert not isinstance(console.point_request_transition, BoundedSightLook)
    assert console.pending_point_request == PendingPointRequest(
        slots={"clock": 2}, requested_sim=3.0
    )


def test_an_immediate_look_starts_on_alignment() -> None:
    console = _console_aligning()
    console.handle_command("point", now_sim=3.0, slots={"clock": 2})
    assert console.drain_pending_point_request(now_sim=8.0) == []
    console.sight_aligned = True
    assert console.drain_pending_point_request(now_sim=13.0) == ["Two o'clock."]
    assert isinstance(console.point_request_transition, BoundedSightLook)
