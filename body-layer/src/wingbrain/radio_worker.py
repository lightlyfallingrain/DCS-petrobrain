"""Radio HTTP work runs independently of the crew tick."""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from threading import Condition, Thread

from aircraft_client import AircraftLayerError
from perception.radio_report import TargetReport
from wingbrain.radio_client import (
    RADIO_MATCH_HZ,
    RadioAddressee,
    RadioClient,
    RadioCommand,
    RadioReception,
    RadioRecoveryCall,
    member_id,
)
from wingbrain.radio_mark import MarkReport
from wingbrain.recovery_message import RecoveryMessage

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Roster:
    mission: int | None
    members: tuple[tuple[int, object, int], ...]
    startup_hz: int | None = None
    mission_receipt: float | None = None
    simulated_flight: bool = False


@dataclass(frozen=True)
class _PlayerTransmission:
    speech: str
    token: str
    slots: dict[str, int | str] | None
    addressee: RadioAddressee
    sender: str = "player"
    typed_order: dict[str, object] | None = None
    origin: tuple[int, object] | None = None
    epoch: str | None = None
    recovery: RecoveryMessage | None = None
    expected_hz: int | None = None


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

    def __init__(
        self,
        client: RadioClient,
        *,
        read_simulated_frequency: Callable[[], int | None] | None = None,
    ) -> None:
        self._client = client
        self._read_simulated_frequency = read_simulated_frequency
        self._condition = Condition()
        self._roster = _Roster(None, ())
        self._poll_due = False
        self._waiting_for_frequency = False
        self._simulated_frequency_hz: int | None = None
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
        mission_receipt: float | None = None,
        player_startup_hz: int | None = None,
        simulated_flight: bool = False,
    ) -> list[RadioReception]:
        """Publish the current roster and take completed commands without waiting."""
        with self._condition:
            if self._closed:
                return []
            if (mission, mission_receipt, simulated_flight) != (
                self._roster.mission,
                self._roster.mission_receipt,
                self._roster.simulated_flight,
            ):
                self._waiting_for_frequency = False
                self._simulated_frequency_hz = None
                self._outbound.clear()
                self._received.clear()
                previous = {}
            else:
                previous = {
                    number: (identity, hz)
                    for number, identity, hz in self._roster.members
                }
            seed_hz = (
                self._simulated_frequency_hz
                if simulated_flight
                else initial_frequency_hz
            )
            members = []
            retained = {}
            for number in numbers:
                identity = identities[number] if identities is not None else None
                old = previous.get(number)
                if old is not None and old[0] is identity:
                    members.append((number, identity, old[1]))
                    retained[number] = old[1]
                elif seed_hz is not None:
                    members.append((number, identity, seed_hz))
            waiting_for_frequency = len(members) < len(numbers)
            if waiting_for_frequency and not self._waiting_for_frequency:
                logger.warning(
                    "wingman radio waiting for %s",
                    "Mi-8 simulated flight channel"
                    if simulated_flight
                    else "mission R-863 channel 0 frequency",
                )
            self._waiting_for_frequency = waiting_for_frequency
            self._roster = _Roster(
                mission,
                tuple(members),
                player_startup_hz,
                mission_receipt,
                simulated_flight,
            )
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

        ready = []
        for command in results:
            if command.transmission is not None and command.transmission[0] != epoch:
                continue
            recipients = frozenset(
                number
                for number in command.recipients
                if eligible(number, command.frequency_hz)
            )
            if recipients or (
                isinstance(command, RadioRecoveryCall)
                and command.cockpit_heard
                and any(member_id(number) == command.sender for number in retained)
            ):
                ready.append(
                    _retain_recipients(
                        command, recipients, eligible(4, command.frequency_hz)
                    )
                )
        return ready

    @property
    def epoch(self) -> str | None:
        with self._condition:
            return self._epoch

    def scope_guard(
        self, recipients: frozenset[int] | None, actor: int | None
    ) -> Callable[[], bool]:
        with self._condition:
            session = (self._roster.mission, self._roster.mission_receipt, self._epoch)
            selected = {
                n: identity
                for n, identity, _ in self._roster.members
                if n == actor or recipients is not None and n in recipients
            }

        required = (recipients or frozenset()) | (
            {actor} if actor is not None else set()
        )

        def current() -> bool:
            with self._condition:
                members = {n: identity for n, identity, _ in self._roster.members}
                return (
                    not self._closed
                    and required <= selected.keys()
                    and session
                    == (self._roster.mission, self._roster.mission_receipt, self._epoch)
                    and all(
                        n in members and members[n] is identity
                        for n, identity in selected.items()
                    )
                )

        return current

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
        *,
        actor: int | None = None,
        petrovich: bool = False,
    ) -> bool:
        with self._condition:
            origin = next(
                (
                    (n, identity)
                    for n, identity, _ in self._roster.members
                    if n == actor
                ),
                None,
            )
            if actor is not None and origin is None:
                return False
            sender = (
                member_id(actor)
                if actor is not None
                else "petrovich"
                if petrovich
                else "player"
            )
            return self._enqueue(
                _PlayerTransmission(
                    speech,
                    token,
                    slots.copy() if slots else slots,
                    addressee,
                    sender=sender,
                    origin=origin,
                    epoch=self._epoch,
                )
            )

    def recovery_frequency(self, number: int) -> int | None:
        with self._condition:
            return next((hz for n, _, hz in self._roster.members if n == number), None)

    def transmit_recovery(
        self,
        speech: str,
        message: RecoveryMessage,
        *,
        actor: int | None = None,
        petrovich: bool = False,
        expected_hz: int | None = None,
    ) -> bool:
        with self._condition:
            origin = next(
                (
                    (n, identity)
                    for n, identity, _ in self._roster.members
                    if n == actor
                ),
                None,
            )
            if self._epoch is None or (actor is not None and origin is None):
                return False
            sender = (
                member_id(actor)
                if actor is not None
                else "petrovich"
                if petrovich
                else "player"
            )
            if RecoveryMessage.from_wire(dict(message.wire()), sender) is None:
                return False
            return self._enqueue(
                _PlayerTransmission(
                    speech,
                    "",
                    None,
                    None,
                    sender=sender,
                    origin=origin,
                    epoch=self._epoch,
                    recovery=message,
                    expected_hz=expected_hz,
                )
            )

    def transmit_order(self, order: dict[str, object]) -> bool:
        with self._condition:
            if self._epoch is None:
                return False
            return self._enqueue(
                _PlayerTransmission(
                    "Wingman command",
                    "",
                    None,
                    None,
                    typed_order=order.copy(),
                    epoch=self._epoch,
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

    def _enqueue(self, call: _PlayerTransmission | _PetrovichTransmission) -> bool:
        with self._condition:
            # A call made before any wingman joins must not reach a later roster.
            if self._closed or (
                isinstance(call, _PlayerTransmission) and not self._roster.members
            ):
                return False
            full = len(self._outbound) == self._outbound.maxlen
            self._outbound.append(call)
            self._condition.notify()
        if full:
            logger.warning("radio transmit queue full, dropped oldest outgoing call")
        return True

    def close(self) -> None:
        with self._condition:
            self._closed = True
            self._condition.notify()
        self._thread.join(timeout=6)
        if self._thread.is_alive():
            logger.warning("radio worker is still finishing its current request")

    def _still_current(self, roster: _Roster) -> bool:
        with self._condition:
            return (
                not self._closed
                and self._roster.mission == roster.mission
                and self._roster.mission_receipt == roster.mission_receipt
                and self._roster.simulated_flight == roster.simulated_flight
            )

    def _discover_simulated_frequency(self, roster: _Roster) -> None:
        read = self._read_simulated_frequency
        if read is None or roster.mission is None or not roster.simulated_flight:
            return
        with self._condition:
            if (
                not self._still_current(roster)
                or self._simulated_frequency_hz is not None
            ):
                return
        try:
            hz = read()
        except AircraftLayerError:
            logger.debug("could not read Mi-8 simulated flight channel", exc_info=True)
            return
        with self._condition:
            if self._still_current(roster):
                self._simulated_frequency_hz = hz

    def _poll(self, roster: _Roster) -> None:
        commands = self._client.poll(
            roster.mission,
            tuple((number, hz) for number, _, hz in roster.members),
            startup_hz=roster.startup_hz,
            mission_receipt=roster.mission_receipt,
        )
        with self._condition:
            if self._still_current(roster):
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
                    or (
                        isinstance(command, RadioRecoveryCall)
                        and command.cockpit_heard
                        and any(
                            member_id(number) == command.sender for number in active
                        )
                    )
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

                self._discover_simulated_frequency(roster)
                peer_send = (
                    isinstance(call, _PlayerTransmission) and call.origin is not None
                )
                if (
                    call is not None
                    and (roster != last_polled_roster or peer_send)
                    and self._still_current(roster)
                ):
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
                    with self._condition:
                        if call.epoch is not None and call.epoch != self._epoch:
                            continue
                        source_hz = None
                        if call.origin is not None:
                            if (
                                not self._client.registration_confirmed
                                or roster != self._roster
                            ):
                                continue
                            source_hz = next(
                                (
                                    hz
                                    for n, identity, hz in roster.members
                                    if n == call.origin[0]
                                    and identity is call.origin[1]
                                ),
                                None,
                            )
                            if source_hz is None:
                                continue
                    data: dict[str, object]
                    if call.recovery is not None:
                        data = call.recovery.wire()
                    elif call.typed_order is not None:
                        data = {"kind": "wingman_command", "order": call.typed_order}
                    else:
                        data = {"command": call.token, "slots": call.slots}
                        if call.addressee is not None:
                            data["addressee"] = call.addressee
                    if (
                        call.expected_hz is not None
                        and source_hz is not None
                        and (abs(call.expected_hz - source_hz) > RADIO_MATCH_HZ)
                    ):
                        continue
                    if (
                        call.recovery is not None
                        or call.typed_order is not None
                        or call.sender != "player"
                    ):
                        self._client.send(
                            call.sender,
                            call.speech,
                            data,
                            expected_frequency_hz=call.expected_hz
                            if call.expected_hz is not None
                            else source_hz,
                            record_command=True,
                        )
                    else:
                        self._client.transmit(call.sender, call.speech, data)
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
