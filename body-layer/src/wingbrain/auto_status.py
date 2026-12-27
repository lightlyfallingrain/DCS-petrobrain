"""Automatic reports from each wingman's observed aircraft state."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic
from typing import Final

import tuning
from wingbrain.radio_client import RADIO_MATCH_HZ, RadioCommand, RadioTransmission
from wingbrain.status import nonnegative_number

#: Default for a flight whose bingo setting has yet to be changed.
DEFAULT_BINGO_FUEL_KG: Final = 200
#: Time from a transmitted warning to the next unacknowledged warning.
BINGO_REPEAT_S: Final = tuning.real(
    "wingbrain.auto_status.BINGO_REPEAT_S", 20.0, lo=5.0, hi=120.0, status="judgement"
)
#: Wait before retrying an automatic line the radio did not accept.
RETRY_S: Final = tuning.real(
    "wingbrain.auto_status.RETRY_S", 2.0, lo=0.5, hi=10.0, status="judgement"
)

# Retain the same bounded history as the incoming radio command queue.
_RADIO_HISTORY = 128

Claim = Callable[[], bool]
Complete = Callable[[RadioTransmission | None], None]
Send = Callable[[int, str, Claim, Complete], None]


@dataclass
class _Member:
    identity: object
    carried: set[str] = field(default_factory=set)
    grouped: bool = False
    depleted: set[str] = field(default_factory=set)
    # A new object identifies each episode and invalidates queued reports on recovery.
    bingo: object | None = None
    low: bool = False
    acknowledged: bool = False
    sent: deque[RadioTransmission] = field(
        default_factory=lambda: deque(maxlen=_RADIO_HISTORY)
    )
    bingo_due: float = 0.0
    retry_at: float = 0.0


@dataclass(frozen=True)
class _Acknowledgement:
    epoch: str
    sequence: int
    frequency: int
    episodes: tuple[tuple[int, _Member, object], ...]


@dataclass
class _Report:
    number: int
    member: _Member
    weapon: str | None
    bingo: object | None
    claimed: bool = False
    acknowledgements: deque[_Acknowledgement] = field(
        default_factory=lambda: deque(maxlen=_RADIO_HISTORY)
    )


class AutomaticStatus:
    def __init__(
        self,
        send: Send,
        callsign: Callable[[int], str],
        *,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._send = send
        self._callsign = callsign
        self._clock = clock
        self._lock = Lock()
        self._mission: int | None = None
        self._members: dict[int, _Member] = {}
        self._queued: _Report | None = None

    def observe(
        self,
        mission: int | None,
        members: Mapping[int, object],
        fields: Mapping[int, Mapping[str, object] | None],
        *,
        bingo_fuel_kg: int | None = None,
    ) -> None:
        """Refresh roster and observations before accepting player radio calls."""
        threshold = DEFAULT_BINGO_FUEL_KG if bingo_fuel_kg is None else bingo_fuel_kg
        with self._lock:
            if mission != self._mission:
                self._mission = mission
                self._members.clear()
                self._queued = None
            self._members = (
                {
                    number: previous
                    if (
                        (previous := self._members.get(number)) is not None
                        and previous.identity is identity
                    )
                    else _Member(identity)
                    for number, identity in members.items()
                }
                if mission is not None
                else {}
            )
            for number, member in self._members.items():
                sample = fields.get(number) or {}
                groups = sample.get("ammo_groups")
                ammo = (
                    groups
                    if groups is not None
                    else (None if member.grouped else sample.get("ammo"))
                )
                if isinstance(ammo, dict) and all(
                    isinstance(label, str)
                    and label.isprintable()
                    and type(count) is int
                    and count > 0
                    for label, count in ammo.items()
                ):
                    carried = set(ammo)
                    if groups is not None and not member.grouped:
                        member.grouped = True
                    else:
                        member.depleted.update(member.carried - carried)
                    member.depleted.difference_update(carried)
                    member.carried = carried
                fuel = nonnegative_number(sample.get("fuel_kg"))
                member.low = fuel is not None and fuel < threshold
                if member.low and member.bingo is None:
                    member.bingo = object()
                    member.bingo_due = 0.0
                elif fuel is not None and not member.low:
                    member.bingo = None
                    member.sent.clear()
                    member.acknowledged = False

    def acknowledge(self, call: RadioCommand) -> None:
        if call.transmission is None or call.frequency_hz is None:
            return
        with self._lock:
            epoch, sequence = call.transmission
            episodes = tuple(
                (number, member, member.bingo)
                for number in call.recipients
                if (type(call.addressee) is not int or call.addressee == number)
                and (member := self._members.get(number)) is not None
                and member.bingo is not None
                and not member.acknowledged
            )
            ack = _Acknowledgement(epoch, sequence, call.frequency_hz, episodes)
            queued = self._queued
            if (
                queued is not None
                and queued.claimed
                and queued.bingo is not None
                and any(
                    number == queued.number
                    and member is queued.member
                    and episode is queued.bingo
                    for number, member, episode in episodes
                )
            ):
                # The radio allocates the report sequence before returning its receipt.
                # A pending receipt may identify a later eligible call than one we know.
                queued.acknowledgements.append(ack)
            else:
                self._apply_acknowledgement(ack)

    def _apply_acknowledgement(self, ack: _Acknowledgement) -> None:
        eligible = []
        for number, member, episode in ack.episodes:
            if (
                self._members.get(number) is not member
                or member.bingo is not episode
                or member.acknowledged
            ):
                continue
            sequence = next(
                (
                    sent.sequence
                    for sent in reversed(member.sent)
                    if sent.epoch == ack.epoch
                    and sent.sequence is not None
                    and sent.sequence < ack.sequence
                    and abs(sent.frequency_hz - ack.frequency) <= RADIO_MATCH_HZ
                ),
                None,
            )
            if sequence is not None:
                eligible.append((sequence, number, member))
        if eligible:
            max(eligible, key=lambda match: match[:2])[2].acknowledged = True

    def poll(self) -> None:
        with self._lock:
            if self._queued is not None:
                return
            now = self._clock()
            eligible = [
                (number, member)
                for number, member in sorted(self._members.items())
                if now >= member.retry_at
            ]
            report = next(
                (
                    _Report(number, member, None, member.bingo)
                    for number, member in eligible
                    if member.low
                    and not member.acknowledged
                    and now >= member.bingo_due
                ),
                None,
            )
            if report is None:
                report = next(
                    (
                        _Report(number, member, min(member.depleted), None)
                        for number, member in eligible
                        if member.depleted
                    ),
                    None,
                )
            if report is None:
                return
            self._queued = report
        self._enqueue(report)

    def _active(self, report: _Report) -> bool:
        member = report.member
        return self._members.get(report.number) is member and (
            report.weapon in member.depleted
            if report.weapon is not None
            else member.low and member.bingo is report.bingo and not member.acknowledged
        )

    def _enqueue(self, report: _Report) -> None:
        def claim() -> bool:
            with self._lock:
                report.claimed = self._queued is report and self._active(report)
                return report.claimed

        def done(sent: RadioTransmission | None) -> None:
            with self._lock:
                if self._queued is not report:
                    return
                self._queued = None
                member = report.member
                current = self._members.get(report.number) is member
                now = self._clock()
                if current and report.weapon is not None:
                    if sent is not None:
                        member.depleted.discard(report.weapon)
                    elif self._active(report):
                        member.retry_at = now + RETRY_S
                elif current and member.bingo is report.bingo:
                    if sent is not None:
                        member.sent.append(sent)
                        member.bingo_due = now + BINGO_REPEAT_S
                    elif self._active(report):
                        member.retry_at = now + RETRY_S
                for ack in report.acknowledgements:
                    self._apply_acknowledgement(ack)

        line = "bingo fuel" if report.weapon is None else f"out of {report.weapon}"
        self._send(
            report.number, f"{self._callsign(report.number)}, {line}.", claim, done
        )
