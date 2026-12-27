"""Automatic reports from each wingman's observed aircraft state."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic
from typing import Final

import tuning
from wingbrain.radio_client import RADIO_MATCH_HZ, RadioCommand, RadioTransmission
from wingbrain.status import nonnegative_number

#: Provisional threshold until the flight briefing supplies bingo fuel.
BINGO_FUEL_KG: Final = tuning.real(
    "wingbrain.auto_status.BINGO_FUEL_KG", 200.0, lo=1.0, hi=2000.0, status="judgement"
)
#: Time from a transmitted warning to the next unacknowledged warning.
BINGO_REPEAT_S: Final = tuning.real(
    "wingbrain.auto_status.BINGO_REPEAT_S", 20.0, lo=5.0, hi=120.0, status="judgement"
)
#: Wait before retrying an automatic line the radio did not accept.
RETRY_S: Final = tuning.real(
    "wingbrain.auto_status.RETRY_S", 2.0, lo=0.5, hi=10.0, status="judgement"
)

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
    sent: RadioTransmission | None = None
    bingo_due: float = 0.0
    retry_at: float = 0.0


@dataclass(frozen=True)
class _Report:
    number: int
    member: _Member
    weapon: str | None
    bingo: object | None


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
    ) -> None:
        """Refresh roster and observations before accepting player radio calls."""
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
                member.low = fuel is not None and fuel < BINGO_FUEL_KG
                if member.low and member.bingo is None:
                    member.bingo = object()
                    member.bingo_due = 0.0
                elif fuel is not None and not member.low:
                    member.bingo = None
                    member.sent = None
                    member.acknowledged = False

    def acknowledge(self, call: RadioCommand) -> None:
        with self._lock:
            if call.transmission is None or call.frequency_hz is None:
                return
            epoch, sequence = call.transmission
            eligible = []
            for number in call.recipients:
                if type(call.addressee) is int and call.addressee != number:
                    continue
                member = self._members.get(number)
                sent = member.sent if member is not None else None
                if (
                    member is not None
                    and not member.acknowledged
                    and sent is not None
                    and sent.epoch == epoch
                    and sent.sequence is not None
                    and sent.sequence < sequence
                    and abs(sent.frequency_hz - call.frequency_hz) <= RADIO_MATCH_HZ
                ):
                    eligible.append((sent.sequence, number, member))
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
                return self._queued is report and self._active(report)

        def done(sent: RadioTransmission | None) -> None:
            with self._lock:
                if self._queued is not report:
                    return
                self._queued = None
                if not self._active(report):
                    return
                member = report.member
                now = self._clock()
                if sent is None:
                    member.retry_at = now + RETRY_S
                elif report.weapon is not None:
                    member.depleted.discard(report.weapon)
                else:
                    member.sent = sent
                    member.bingo_due = now + BINGO_REPEAT_S

        line = "bingo fuel" if report.weapon is None else f"out of {report.weapon}"
        self._send(
            report.number, f"{self._callsign(report.number)}, {line}.", claim, done
        )
