"""Radio HTTP work runs independently of the crew tick."""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass, replace
from threading import Condition, Thread

from perception.radio_report import TargetReport
from wingbrain.radio_client import (
    RADIO_MATCH_HZ,
    RadioAddressee,
    RadioClient,
    RadioCommand,
    RadioReception,
)
from wingbrain.radio_mark import MarkReport

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Roster:
    mission: int | None
    members: tuple[tuple[int, object, int], ...]
    startup_hz: int | None = None


@dataclass(frozen=True)
class _PlayerTransmission:
    speech: str
    token: str
    slots: dict[str, int | str] | None
    addressee: RadioAddressee


@dataclass(frozen=True)
class _PetrovichTransmission:
    speech: str
    report: TargetReport | MarkReport
    correlation_id: str
    expected_session: tuple[int, str] | None = None


class RadioWorker:
    """Coalesce roster polls, send commands in order, and return decoded commands
    to the crew thread. Only the worker touches RadioClient's polling state.
    """

    def __init__(self, client: RadioClient) -> None:
        self._client = client
        self._condition = Condition()
        self._roster = _Roster(None, ())
        self._poll_due = False
        self._waiting_for_preset = False
        self._outbound: deque[_PlayerTransmission | _PetrovichTransmission] = deque(
            maxlen=16
        )
        self._received: deque[RadioReception] = deque(maxlen=128)
        self._epoch: str | None = None
        self._closed = False
        self._thread = Thread(target=self._run, name="wingman-radio", daemon=True)

    def open(self) -> None:
        self._thread.start()

    def poll(
        self,
        mission: int | None,
        numbers: tuple[int, ...],
        *,
        initial_frequency_hz: int | None,
        identities: Mapping[int, object] | None = None,
    ) -> list[RadioReception]:
        """Publish the current roster and take completed commands without waiting."""
        with self._condition:
            if self._closed:
                return []
            if mission != self._roster.mission:
                self._waiting_for_preset = False
                self._outbound.clear()
                self._received.clear()
                previous = {}
            else:
                previous = {
                    number: (identity, hz)
                    for number, identity, hz in self._roster.members
                }
            members = []
            retained = {}
            for number in numbers:
                identity = identities[number] if identities is not None else None
                old = previous.get(number)
                if old is not None and old[0] is identity:
                    members.append((number, identity, old[1]))
                    retained[number] = old[1]
                elif initial_frequency_hz is not None:
                    members.append((number, identity, initial_frequency_hz))
            waiting_for_preset = len(members) < len(numbers)
            if waiting_for_preset and not self._waiting_for_preset:
                logger.warning(
                    "wingman radio waiting for mission R-863 channel 0 frequency"
                )
            self._waiting_for_preset = waiting_for_preset
            self._roster = _Roster(mission, tuple(members), initial_frequency_hz)
            self._poll_due = True
            results = list(self._received)
            epoch = self._epoch
            self._received.clear()
            self._condition.notify()

        def eligible(number: int, frequency_hz: int | None) -> bool:
            return (
                number in retained
                and frequency_hz is not None
                and abs(retained[number] - frequency_hz) <= RADIO_MATCH_HZ
            )

        return [
            _retain_recipients(command, recipients, eligible(4, command.frequency_hz))
            for command in results
            if (command.transmission is None or command.transmission[0] == epoch)
            and (
                recipients := frozenset(
                    number
                    for number in command.recipients
                    if eligible(number, command.frequency_hz)
                )
            )
        ]

    @property
    def epoch(self) -> str | None:
        with self._condition:
            return self._epoch

    def tuned(self, number: int, expected_hz: int) -> bool:
        with self._condition:
            return self._tuned(number, expected_hz)

    def _tuned(self, number: int, expected_hz: int) -> bool:
        return not self._closed and any(
            n == number and abs(hz - expected_hz) <= RADIO_MATCH_HZ
            for n, _, hz in self._roster.members
        )

    def retune(self, number: int, expected_hz: int, destination_hz: int) -> None:
        """Publish a member's acknowledged tune on the radio worker."""
        with self._condition:
            if not self._tuned(number, expected_hz):
                return
            self._roster = replace(
                self._roster,
                members=tuple(
                    (n, identity, destination_hz if n == number else hz)
                    for n, identity, hz in self._roster.members
                ),
            )
            self._poll_due = True
            self._condition.notify()

    def transmit(
        self,
        speech: str,
        token: str,
        slots: dict[str, int | str] | None,
        addressee: RadioAddressee = None,
    ) -> None:
        self._enqueue(
            _PlayerTransmission(
                speech, token, slots.copy() if slots else slots, addressee
            )
        )

    def transmit_contact(
        self, speech: str, report: TargetReport, correlation_id: str
    ) -> None:
        self._enqueue(_PetrovichTransmission(speech, report, correlation_id))

    def transmit_mark(
        self,
        speech: str,
        report: MarkReport,
        correlation_id: str,
        mission: int,
        epoch: str,
    ) -> None:
        self._enqueue(
            _PetrovichTransmission(speech, report, correlation_id, (mission, epoch))
        )

    def _enqueue(self, call: _PlayerTransmission | _PetrovichTransmission) -> None:
        with self._condition:
            # A call made before any wingman joins must not reach a later roster.
            if self._closed or (
                isinstance(call, _PlayerTransmission) and not self._roster.members
            ):
                return
            full = len(self._outbound) == self._outbound.maxlen
            self._outbound.append(call)
            self._condition.notify()
        if full:
            logger.warning("radio transmit queue full, dropped oldest outgoing call")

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
        commands = self._client.poll(
            roster.mission,
            tuple((number, hz) for number, _, hz in roster.members),
            startup_hz=roster.startup_hz,
        )
        with self._condition:
            if not self._closed and roster.mission == self._roster.mission:
                self._epoch = self._client.epoch
                polled = {number: identity for number, identity, _ in roster.members}
                active = {
                    number
                    for number, identity, _ in self._roster.members
                    if number in polled and polled[number] is identity
                }
                self._received.extend(
                    _retain_recipients(command, recipients, 4 in active)
                    for command in commands
                    if (recipients := command.recipients & active)
                )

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
                if (
                    isinstance(call, _PetrovichTransmission)
                    and self._still_current(roster)
                    and (
                        call.expected_session is None
                        or call.expected_session == (roster.mission, self._client.epoch)
                    )
                ):
                    self._client.transmit(
                        "petrovich",
                        call.speech,
                        call.report.wire(),
                        correlation_id=call.correlation_id,
                    )
                elif isinstance(call, _PlayerTransmission) and self._still_current(
                    roster
                ):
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


def _retain_recipients(
    command: RadioReception, recipients: frozenset[int], four_eligible: bool
) -> RadioReception:
    if isinstance(command, RadioCommand):
        return replace(
            command,
            recipients=recipients,
            four_heard=command.four_heard and four_eligible,
        )
    return replace(command, recipients=recipients)
