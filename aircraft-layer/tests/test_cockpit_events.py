"""`collector.cockpit_events`: Export.lua's `launch_authorized` line routed
by `CollectorServer` and pushed on to body-layer
(`plans/launch-authorized-trigger/plan.md`)."""

from __future__ import annotations

import pytest

from collector.cache import (
    PetrovichIndicationCache,
    PetrovichWheelCache,
    TelemetryCache,
    WorldObjectsCache,
)
from collector.cockpit_events import launch_authorized_event
from collector.server import CollectorServer


def test_a_line_becomes_body_layers_event() -> None:
    assert launch_authorized_event(
        {"t": 51.25, "launch_authorized": True, "lit_since": 50.25}
    ) == {"type": "launch_authorized", "t": 51.25, "lit_since": 50.25}


@pytest.mark.parametrize(
    "data",
    [
        {"t": 51.0, "launch_authorized": True},
        {"t": 51.0, "launch_authorized": False, "lit_since": 50.0},
        {"t": "51", "launch_authorized": True, "lit_since": 50.0},
        {"t": True, "launch_authorized": True, "lit_since": 50.0},
        {"t": 51.0, "launch_authorized": True, "lit_since": float("inf")},
        {"t": 50.0, "launch_authorized": True, "lit_since": 51.0},
    ],
)
def test_a_malformed_line_is_none(data: dict[str, object]) -> None:
    assert launch_authorized_event(data) is None


def _collector(
    telemetry: TelemetryCache, events: list[dict[str, object]] | None
) -> CollectorServer:
    return CollectorServer(
        telemetry,
        WorldObjectsCache(),
        PetrovichIndicationCache(),
        PetrovichWheelCache(),
        on_cockpit_event=events.append if events is not None else None,
    )


def test_the_collector_pushes_the_event_and_never_parses_it_as_telemetry() -> None:
    telemetry = TelemetryCache()
    events: list[dict[str, object]] = []
    collector = _collector(telemetry, events)
    collector._handle_line('{"t":51.000,"launch_authorized":true,"lit_since":50.000}')
    collector._handle_line('{"t":52.000,"launch_authorized":true}')
    assert events == [{"type": "launch_authorized", "t": 51.0, "lit_since": 50.0}]
    assert telemetry.latest() is None


def test_without_a_body_events_url_the_line_is_dropped() -> None:
    telemetry = TelemetryCache()
    _collector(telemetry, None)._handle_line(
        '{"t":51.000,"launch_authorized":true,"lit_since":50.000}'
    )
    assert telemetry.latest() is None
