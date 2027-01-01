"""Body-layer's connection to the independent simulated radio service."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from http.client import HTTPException
from time import monotonic
from typing import Literal, TypeGuard
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

from perception.radio_report import TargetReport
from wingbrain.commands import WingmanCommandError, parse_command
from wingbrain.radio_mark import MarkReport
from wingbrain.recovery_message import RECOVERY_KIND, RecoveryMessage

logger = logging.getLogger(__name__)

_REGISTER_INTERVAL_S = 5
_COMMAND_RECEIPT_LIMIT = 128
RADIO_CHECK_IN = "radio_check_in"
RADIO_SAY_AGAIN = "radio_say_again"
RADIO_MATCH_HZ = 1_000  # The radio service's same-frequency tolerance.
RadioAddressee = int | Literal["flight"] | None


def valid_radio_addressee(value: object) -> TypeGuard[RadioAddressee]:
    return (
        value is None
        or (type(value) is str and value == "flight")
        or (type(value) is int and 1 <= value <= 16)
    )


def member_id(number: int) -> str:
    return f"wingman-{number}"


@dataclass(frozen=True)
class RadioCommand:
    speech: str
    token: str
    slots: dict[str, int | str] | None
    recipients: frozenset[int]
    addressee: RadioAddressee = None
    transmission: tuple[str, int] | None = None
    frequency_hz: int | None = None
    # Four may receive element steering through an order addressed to Three.
    four_heard: bool = False
    typed_order: dict[str, object] | None = None
    sender: str = "player"


@dataclass(frozen=True)
class RadioContactCall:
    report: TargetReport
    recipients: frozenset[int]
    transmission: tuple[str, int]
    frequency_hz: int
    correlation_id: str | None


@dataclass(frozen=True)
class RadioMarkCall:
    report: MarkReport
    recipients: frozenset[int]
    transmission: tuple[str, int]
    frequency_hz: int
    correlation_id: str


@dataclass(frozen=True)
class RadioRecoveryCall:
    message: RecoveryMessage
    sender: str
    recipients: frozenset[int]
    transmission: tuple[str, int]
    frequency_hz: int
    cockpit_heard: bool = False


RadioReception = RadioCommand | RadioContactCall | RadioMarkCall | RadioRecoveryCall


@dataclass(frozen=True)
class RadioTransmission:
    epoch: str | None
    sequence: int | None
    frequency_hz: int
    playback_queued: bool


@dataclass(frozen=True)
class _CommandReceipt:
    mission: tuple[int | None, float | None]
    sender: str
    frequency_hz: int
    speech: str
    payload: str


def _command_payload(data: dict[str, object]) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)


class RadioClient:
    def __init__(self, base_url: str) -> None:
        self._url = base_url.rstrip("/")
        self._host = uuid4().hex
        self._registered: tuple[tuple[tuple[int, int], ...], int | None] | None = None
        self._register_at = 0.0
        self._epoch: str | None = None
        self._after = 0
        # Repeats may use only transmissions after the mission join cursor.
        self._recall_floor: int | None = None
        self._mission: tuple[int | None, float | None] = (None, None)
        self._skip_pending = False
        self._command_receipts: dict[tuple[str, int], _CommandReceipt] = {}

    @property
    def epoch(self) -> str | None:
        return self._epoch

    @property
    def registration_confirmed(self) -> bool:
        return self._registered is not None and self._epoch is not None

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, object] | None = None,
        *,
        timeout: float = 1.0,
    ) -> dict[str, object] | None:
        try:
            request = Request(
                self._url + path,
                data=json.dumps(payload).encode() if payload is not None else None,
                headers={"Content-Type": "application/json"},
                method=method,
            )
            with urlopen(request, timeout=timeout) as response:
                result = json.loads(response.read(5_000_000))
        except (OSError, HTTPException, ValueError):
            logger.debug("radio request failed: %s %s", method, path, exc_info=True)
            return None
        return result if isinstance(result, dict) else None

    def transmit(
        self,
        sender: str,
        speech: str,
        data: dict[str, object],
        *,
        correlation_id: str | None = None,
        expected_frequency_hz: int | None = None,
    ) -> bool | None:
        """Return whether playback was queued, or None without a transmission."""
        result = self.send(
            sender,
            speech,
            data,
            correlation_id=correlation_id,
            expected_frequency_hz=expected_frequency_hz,
        )
        return result.playback_queued if result is not None else None

    def send(
        self,
        sender: str,
        speech: str,
        data: dict[str, object],
        *,
        correlation_id: str | None = None,
        expected_frequency_hz: int | None = None,
        require_epoch: bool = False,
        record_command: bool = False,
    ) -> RadioTransmission | None:
        """Return accepted transmission details for a later acknowledgement."""
        epoch = self._epoch
        mission = self._mission
        if (require_epoch or record_command) and epoch is None:
            return None
        command_payload = None
        if record_command:
            if mission[0] is None or self._skip_pending:
                return None
            try:
                command_payload = _command_payload(data)
            except (TypeError, ValueError):
                return None
            data = json.loads(command_payload)
        payload: dict[str, object] = {
            "host": self._host,
            "from": sender,
            "speech": speech,
            "data": data,
        }
        if correlation_id is not None:
            payload["correlation_id"] = correlation_id
        if expected_frequency_hz is not None:
            payload["expected_frequency_hz"] = expected_frequency_hz
        recall = sender == "player" and data.get("command") == RADIO_SAY_AGAIN
        if recall:
            if epoch is None or self._recall_floor is None:
                return None
            payload["data"] = {**data, "epoch": epoch, "after": self._recall_floor}
        result = self._request(
            "POST",
            "/transmit",
            payload,
            timeout=12 if recall or sender != "player" else 2,
        )
        if result is None:
            logger.warning("radio transmission failed for %s", sender)
            return None
        frequency = result.get("frequency_hz")
        if type(frequency) is not int:
            return None
        sequence = result.get("seq")
        if command_payload is not None:
            if (
                epoch is None
                or result.get("epoch") != epoch
                or self._epoch != epoch
                or self._mission != mission
                or type(sequence) is not int
                or sequence <= self._after
                or frequency <= 0
                or (
                    expected_frequency_hz is not None
                    and abs(frequency - expected_frequency_hz) > RADIO_MATCH_HZ
                )
            ):
                return None
            if len(self._command_receipts) >= _COMMAND_RECEIPT_LIMIT:
                self._command_receipts.pop(next(iter(self._command_receipts)))
            self._command_receipts[epoch, sequence] = _CommandReceipt(
                mission, sender, frequency, speech, command_payload
            )
        return RadioTransmission(
            epoch if epoch == self._epoch else None,
            sequence if type(sequence) is int else None,
            frequency,
            result.get("playback_queued") is True,
        )

    def poll(
        self,
        mission: int | None,
        members: tuple[tuple[int, int], ...],
        *,
        startup_hz: int | None = None,
        mission_receipt: float | None = None,
    ) -> list[RadioReception]:
        mission_changed = (mission, mission_receipt) != self._mission
        self._mission = (mission, mission_receipt)
        self._skip_pending |= mission_changed
        if mission_changed:
            self._recall_floor = None
            self._command_receipts.clear()
        now = monotonic()
        registration = (members, startup_hz)
        if (
            registration != self._registered
            or now >= self._register_at
            or mission_changed
        ):
            payload: dict[str, object] = {
                "host": self._host,
                "members": [
                    {"id": member_id(number), "frequency_hz": hz}
                    for number, hz in members
                ],
            }
            if (
                mission is not None
                and mission_receipt is not None
                and startup_hz is not None
            ):
                payload["startup"] = {
                    "mission": [mission, mission_receipt],
                    "frequency_hz": startup_hz,
                }
            response = self._request("PUT", "/members", payload)
            if response is None or response.get("ok") is not True:
                self._registered = None
                return []
            self._registered = registration
            self._register_at = now + _REGISTER_INTERVAL_S
        if not members:
            return []
        query = {"host": self._host, "after": str(self._after)}
        if self._epoch is not None:
            query["epoch"] = self._epoch
        result = self._request("GET", "/receive?" + urlencode(query))
        if result is None:
            return []
        epoch, seq, rows = (
            result.get(key) for key in ("epoch", "seq", "transmissions")
        )
        if (
            not isinstance(epoch, str)
            or type(seq) is not int
            or not isinstance(rows, list)
        ):
            return []
        if self._epoch is not None and epoch != self._epoch:
            # The next poll re-registers even if the regular refresh is not due.
            self._registered = None
            self._recall_floor = 0
            self._command_receipts.clear()
        self._epoch, self._after = epoch, seq
        if self._skip_pending:
            self._recall_floor = seq
            self._skip_pending = False
            return []

        commands: list[RadioReception] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            sender = row.get("from")
            peer = next((n for n, _ in members if member_id(n) == sender), None)
            if sender != "player" and (
                row.get("sender_host") != self._host
                or (sender != "petrovich" and peer is None)
            ):
                continue
            assert isinstance(sender, str)
            speech, data, recipients, row_seq, frequency_hz = (
                row.get(key)
                for key in ("speech", "data", "recipients", "seq", "frequency_hz")
            )
            if (
                not isinstance(speech, str)
                or not isinstance(data, dict)
                or not isinstance(recipients, list)
                or type(row_seq) is not int
                or type(frequency_hz) is not int
                or frequency_hz <= 0
            ):
                continue
            if data.get("kind") == RECOVERY_KIND:
                message = RecoveryMessage.from_wire(data, sender)
                if (
                    message is None
                    or row_seq > seq
                    or not self._consume_command(
                        epoch, row_seq, sender, frequency_hz, speech, data
                    )
                ):
                    continue
                cockpit_heard = (
                    message.cockpit
                    and peer is not None
                    and row.get("wingman_recovery_cockpit_heard") is True
                )
                addressed = frozenset(
                    n
                    for n, _ in members
                    if n != peer
                    and member_id(n) in recipients
                    and message.recipient in (n, "flight")
                    and not message.cockpit
                )
                if addressed or cockpit_heard:
                    commands.append(
                        RadioRecoveryCall(
                            message,
                            sender,
                            addressed,
                            (epoch, row_seq),
                            frequency_hz,
                            cockpit_heard,
                        )
                    )
                continue
            if sender != "player" and "command" not in data:
                if sender != "petrovich":
                    continue
                correlation = row.get("correlation_id")
                addressed = frozenset(
                    n for n, _ in members if n != peer and member_id(n) in recipients
                )
                if data.get("kind") == "mark":
                    mark = MarkReport.from_wire(data)
                    if (
                        mark is not None
                        and isinstance(correlation, str)
                        and len(correlation) == 32
                    ):
                        if isinstance(mark.addressee, int):
                            addressed &= {mark.addressee}
                        if addressed:
                            commands.append(
                                RadioMarkCall(
                                    mark,
                                    addressed,
                                    (epoch, row_seq),
                                    frequency_hz,
                                    correlation,
                                )
                            )
                    continue
                report = TargetReport.from_wire(data)
                if report is not None and addressed:
                    commands.append(
                        RadioContactCall(
                            report,
                            addressed,
                            (epoch, row_seq),
                            frequency_hz,
                            correlation
                            if isinstance(correlation, str) and len(correlation) == 32
                            else None,
                        )
                    )
                continue
            typed_order = sender == "player" and data.get("kind") == "wingman_command"
            if (typed_order or sender != "player") and (
                row_seq > seq
                or not self._consume_command(
                    epoch, row_seq, sender, frequency_hz, speech, data
                )
            ):
                continue
            heard = frozenset(
                number
                for number, _ in members
                if number != peer and member_id(number) in recipients
            )
            if typed_order and data.keys() == {"kind", "order"}:
                order = data["order"]
                if not isinstance(order, dict):
                    continue
                try:
                    parsed = parse_command(order)
                except WingmanCommandError:
                    continue
                addressed = heard if parsed.number is None else heard & {parsed.number}
                if addressed:
                    commands.append(
                        RadioCommand(
                            speech,
                            "",
                            None,
                            addressed,
                            parsed.number,
                            (epoch, row_seq),
                            frequency_hz,
                            four_heard=parsed.number == 3 and 4 in heard,
                            typed_order=order,
                        )
                    )
                continue
            if not data.keys() <= {"command", "slots", "addressee"}:
                continue
            token, slots = data.get("command"), data.get("slots")
            addressee = data.get("addressee")
            if not isinstance(token, str) or not valid_radio_addressee(addressee):
                continue
            if token == RADIO_SAY_AGAIN:
                continue
            if token == RADIO_CHECK_IN and (addressee != "flight" or slots is not None):
                continue
            if slots is not None and (
                not isinstance(slots, dict)
                or not all(
                    isinstance(k, str) and type(v) in (str, int)
                    for k, v in slots.items()
                )
            ):
                continue
            addressed = heard & {addressee} if isinstance(addressee, int) else heard
            if addressed:
                commands.append(
                    RadioCommand(
                        speech,
                        token,
                        slots,
                        addressed,
                        addressee,
                        (epoch, row_seq),
                        frequency_hz,
                        four_heard=addressee == 3 and 4 in heard,
                        sender=sender,
                    )
                )
        self._command_receipts = {
            key: receipt
            for key, receipt in self._command_receipts.items()
            if key[0] == epoch and key[1] > seq
        }
        return commands

    def _consume_command(
        self,
        epoch: str,
        sequence: int,
        sender: str,
        frequency_hz: int,
        speech: str,
        data: dict[str, object],
    ) -> bool:
        key = (epoch, sequence)
        receipt = self._command_receipts.get(key)
        if (
            receipt is None
            or receipt.mission != self._mission
            or receipt.sender != sender
            or receipt.frequency_hz != frequency_hz
            or receipt.speech != speech
        ):
            return False
        try:
            if _command_payload(data) != receipt.payload:
                return False
        except (TypeError, ValueError, RecursionError):
            return False
        del self._command_receipts[key]
        return True

    def close(self) -> None:
        self._command_receipts.clear()
        self._request("PUT", "/members", {"host": self._host, "members": []})
