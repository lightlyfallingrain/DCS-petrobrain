"""Radio HTTP work runs independently of the crew tick."""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, replace
from threading import Condition, Thread

from wingbrain.radio_client import RadioAddressee, RadioClient, RadioCommand

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Roster:
    mission: int | None
    numbers: tuple[int, ...]


@dataclass(frozen=True)
class _PlayerTransmission:
    speech: str
    token: str
    slots: dict[str, int | str] | None
    addressee: RadioAddressee


class RadioWorker:
    """Coalesce roster polls, send commands in order, and return decoded commands
    to the crew thread. Only the worker touches RadioClient's polling state.
    """

    def __init__(self, client: RadioClient) -> None:
        self._client = client
        self._condition = Condition()
        self._roster = _Roster(None, ())
        self._poll_due = False
        self._outbound: deque[_PlayerTransmission] = deque(maxlen=16)
        self._received: deque[RadioCommand] = deque(maxlen=128)
        self._closed = False
        self._thread = Thread(target=self._run, name="wingman-radio", daemon=True)

    def open(self) -> None:
        self._thread.start()

    def poll(self, mission: int | None, numbers: tuple[int, ...]) -> list[RadioCommand]:
        """Publish the current roster and take completed commands without waiting."""
        with self._condition:
            if self._closed:
                return []
            if mission != self._roster.mission:
                self._outbound.clear()
                self._received.clear()
            self._roster = _Roster(mission, numbers)
            self._poll_due = True
            results = list(self._received)
            self._received.clear()
            self._condition.notify()
        active = frozenset(numbers)
        return [
            replace(command, recipients=recipients)
            for command in results
            if (recipients := command.recipients & active)
        ]

    def transmit(
        self,
        speech: str,
        token: str,
        slots: dict[str, int | str] | None,
        addressee: RadioAddressee = None,
    ) -> None:
        with self._condition:
            if self._closed:
                return
            full = len(self._outbound) == self._outbound.maxlen
            self._outbound.append(
                _PlayerTransmission(
                    speech, token, slots.copy() if slots else slots, addressee
                )
            )
            self._condition.notify()
        if full:
            logger.warning("radio transmit queue full, dropped oldest player call")

    def close(self) -> None:
        with self._condition:
            self._closed = True
            self._condition.notify()
        self._thread.join(timeout=6)
        if self._thread.is_alive():
            logger.warning("radio worker is still finishing its current request")

    def _still_current(self, roster: _Roster) -> bool:
        with self._condition:
            return not self._closed and self._roster.mission == roster.mission

    def _poll(self, roster: _Roster) -> None:
        commands = self._client.poll(roster.mission, roster.numbers)
        with self._condition:
            if not self._closed and roster.mission == self._roster.mission:
                self._received.extend(commands)

    def _run(self) -> None:
        last_polled_roster: _Roster | None = None
        try:
            while True:
                with self._condition:
                    self._condition.wait_for(
                        lambda: self._closed or self._poll_due or bool(self._outbound)
                    )
                    if self._closed:
                        return
                    roster = self._roster
                    self._poll_due = False
                    call = self._outbound.popleft() if self._outbound else None

                if call is not None and roster != last_polled_roster:
                    # Establish the current mission and members before sending.
                    self._poll(roster)
                    last_polled_roster = roster
                if call is not None and self._still_current(roster):
                    data: dict[str, object] = {
                        "command": call.token,
                        "slots": call.slots,
                    }
                    if call.addressee is not None:
                        data["addressee"] = call.addressee
                    self._client.transmit("player", call.speech, data)
                if self._still_current(roster):
                    self._poll(roster)
                    last_polled_roster = roster
        finally:
            self._client.close()
