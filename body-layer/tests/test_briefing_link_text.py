"""BL-B182 (`plans/briefing-url-text/plan.md`), DCS World video game
add-on: "Briefing ready." also shows the brief page link as DCS on-screen
text, once, the poll the line is spoken."""

from __future__ import annotations

import io
from typing import cast

from aircraft_client import AircraftLayerClient, AircraftLayerError
from belief.contacts import ContactStore
from belief.crew_console import BRIEFING_READY_LINE, CrewConsole
from body import _drain_briefing_ready, briefing_link_text
from mission_reading_client import MissionInterpreterClient


class _FakeAircraftClient:
    def __init__(self, fail: bool = False) -> None:
        self.messages: list[str] = []
        self._fail = fail

    def post_screen_message(self, text: str) -> None:
        self.messages.append(text)
        if self._fail:
            raise AircraftLayerError("collector down")


class _FakeReadingClient:
    base_url = "http://mi-host:7802"


def _console() -> tuple[CrewConsole, io.StringIO]:
    output = io.StringIO()
    console = CrewConsole(store=ContactStore(), output=output)
    console.briefing_ready_pending = True
    return console, output


def _drain(
    console: CrewConsole,
    client: _FakeAircraftClient,
    reading: object | None,
    now: float,
    *,
    intercom_open: bool = True,
) -> None:
    _drain_briefing_ready(
        console,
        cast(AircraftLayerClient, client),
        cast(MissionInterpreterClient | None, reading),
        now,
        intercom_open=intercom_open,
    )


def test_link_text_names_the_brief_page() -> None:
    assert briefing_link_text("http://mi-host:7802") == (
        "Open briefing at http://mi-host:7802/"
    )


def test_text_shown_once_when_the_line_is_spoken() -> None:
    console, output = _console()
    client = _FakeAircraftClient()

    _drain(console, client, _FakeReadingClient(), 1.0, intercom_open=False)
    assert client.messages == []  # line held, so no text yet

    _drain(console, client, _FakeReadingClient(), 2.0)
    _drain(console, client, _FakeReadingClient(), 3.0)

    assert output.getvalue() == BRIEFING_READY_LINE + "\n"
    assert client.messages == ["Open briefing at http://mi-host:7802/"]


def test_failed_post_is_dropped_and_line_still_spoken() -> None:
    console, output = _console()
    client = _FakeAircraftClient(fail=True)

    _drain(console, client, _FakeReadingClient(), 1.0)
    _drain(console, client, _FakeReadingClient(), 2.0)

    assert output.getvalue() == BRIEFING_READY_LINE + "\n"
    assert len(client.messages) == 1  # not retried


def test_no_reading_client_shows_no_text() -> None:
    console, output = _console()
    client = _FakeAircraftClient()

    _drain(console, client, None, 1.0)

    assert output.getvalue() == BRIEFING_READY_LINE + "\n"
    assert client.messages == []
