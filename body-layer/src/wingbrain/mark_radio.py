"""Transfer a mission mark through Petrovich's ordered ICS and radio readbacks."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from threading import Lock
from time import monotonic
from typing import TYPE_CHECKING
from uuid import uuid4

from wingbrain.radio import callsign
from wingbrain.radio_client import RadioMarkCall
from wingbrain.radio_exchange import Reply
from wingbrain.radio_mark import MarkAddressee, MarkReport, mark_grid_words
from wingbrain.radio_replies import PLAYBACK_TIMEOUT_S, WingmanReplies
from wingbrain.radio_worker import RadioWorker

if TYPE_CHECKING:
    from wingbrain.wingbrain import Wingbrain

_NAMED = re.compile(r"([a-z]+) *([0-9])(?: *([0-9]))?", re.IGNORECASE | re.ASCII)
_PENDING_LIMIT = 16


@dataclass(frozen=True)
class _Prepared:
    mission: int
    epoch: str
    player_number: int
    report: MarkReport
    speech: str
    members: dict[int, Wingbrain]
    name: str


@dataclass
class _OnRadio:
    prepared: _Prepared
    expires: float
    received: RadioMarkCall | None = None


def _address(
    spoken: str, own_name: str | None, player_number: int
) -> tuple[MarkAddressee, str, str] | None:
    if spoken == "flight":
        return "flight", "Flight", callsign(player_number)
    if re.fullmatch(r"[0-9]{1,3}", spoken):
        number = int(spoken)
        return (
            (number, callsign(number), callsign(player_number))
            if 1 <= number <= 16
            else None
        )
    addressed = _NAMED.fullmatch(spoken)
    if addressed is None or addressed[3] is None or addressed[3] == "0":
        return None
    own = _NAMED.fullmatch(own_name.strip()) if own_name is not None else None
    flight, flight_digit, member_digit = (
        (own[1], own[2], own[3] or str(player_number))
        if own is not None
        else ("Dragonfly", "1", str(player_number))
    )
    if (addressed[1].casefold(), addressed[2]) != (flight.casefold(), flight_digit):
        return None
    prefix = f"{flight.capitalize()} {callsign(int(flight_digit)).lower()}"
    return (
        int(addressed[3]),
        f"{prefix} {callsign(int(addressed[3])).lower()}",
        f"{prefix} {callsign(int(member_digit)).lower()}",
    )


def _mark_words(report: MarkReport) -> str:
    return f"mark {report.index}, snail {mark_grid_words(report.snail)}"


class MarkRadio:
    def __init__(
        self,
        worker: RadioWorker,
        replies: WingmanReplies,
        *,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._worker = worker
        self._replies = replies
        self._clock = clock
        self._lock = Lock()
        self._mission: int | None = None
        self._epoch: str | None = None
        self._player_number: int | None = None
        self._members: dict[int, Wingbrain] = {}
        self._ics: dict[str, tuple[_Prepared, float]] = {}
        self._radio: dict[str, _OnRadio] = {}

    def refresh(
        self,
        mission: int | None,
        members: Mapping[int, Wingbrain],
        player_number: int | None,
    ) -> None:
        with self._lock:
            epoch = self._worker.epoch
            if (
                mission != self._mission
                or epoch != self._epoch
                or player_number != self._player_number
            ):
                self._ics.clear()
                self._radio.clear()
            self._mission = mission
            self._epoch = epoch
            self._player_number = player_number
            self._members = dict(members)

    def _resolve(
        self, mission: int | None, recipient: str, own_name: str | None
    ) -> tuple[tuple[MarkAddressee, str, str] | None, str]:
        if mission is None or mission != self._mission or self._epoch is None:
            return None, "Unable, radio unavailable."
        if self._player_number is None:
            return None, "Unable, own callsign unavailable."
        address = _address(recipient, own_name, self._player_number)
        if address is None:
            return None, "Unable, unknown recipient."
        addressee = address[0]
        if (
            addressee == self._player_number
            or (addressee == "flight" and not self._members)
            or (isinstance(addressee, int) and addressee not in self._members)
        ):
            return None, "Unable, recipient unavailable."
        return address, ""

    def address(
        self, mission: int | None, recipient: str, own_name: str | None
    ) -> dict[str, object]:
        with self._lock:
            address, error = self._resolve(mission, recipient, own_name)
            if address is None:
                return {"ok": True, "text": error}
            _, name, sender = address
            return {"ok": True, "name": name, "sender": sender}

    def prepare(
        self,
        mission: int | None,
        index: int,
        snail: str,
        recipient: str,
        own_name: str | None,
        speech: str,
    ) -> tuple[Callable[[str | None], None] | None, str | None]:
        with self._lock:
            address, error = self._resolve(mission, recipient, own_name)
            if address is None:
                return None, error
            if len(self._ics) >= _PENDING_LIMIT or len(self._radio) >= _PENDING_LIMIT:
                return None, "Unable, radio busy."
            addressee, name, _ = address
            assert mission is not None
            assert self._epoch is not None
            assert self._player_number is not None
            members = (
                self._members.copy()
                if addressee == "flight"
                else {addressee: self._members[addressee]}
            )
            report = MarkReport(index, snail, addressee)
            if MarkReport.from_wire(report.wire()) is None:
                return None, "Unable, no grid reference."
            prepared = _Prepared(
                mission, self._epoch, self._player_number, report, speech, members, name
            )
        return lambda ics_id: self._acknowledge(prepared, ics_id), None

    def _active(self, prepared: _Prepared) -> frozenset[int]:
        if (
            prepared.mission != self._mission
            or prepared.epoch != self._epoch
            or prepared.epoch != self._worker.epoch
            or prepared.player_number != self._player_number
        ):
            return frozenset()
        return frozenset(
            n
            for n, member in prepared.members.items()
            if self._members.get(n) is member
        )

    def _acknowledge(self, prepared: _Prepared, ics_id: str | None) -> None:
        with self._lock:
            if not self._active(prepared):
                return
            if ics_id is None:
                self._send(prepared)
            elif len(self._ics) < _PENDING_LIMIT:
                self._ics[ics_id] = (prepared, self._clock() + PLAYBACK_TIMEOUT_S)

    def _send(self, prepared: _Prepared) -> None:
        if not self._active(prepared) or len(self._radio) >= _PENDING_LIMIT:
            return
        key = uuid4().hex
        self._radio[key] = _OnRadio(prepared, self._clock() + PLAYBACK_TIMEOUT_S)
        self._worker.transmit_mark(
            prepared.speech,
            prepared.report,
            key,
            prepared.mission,
            prepared.epoch,
        )

    def receive(self, call: RadioMarkCall) -> None:
        with self._lock:
            pending = self._radio.get(call.correlation_id)
            if (
                pending is not None
                and pending.received is None
                and call.report == pending.prepared.report
                and call.transmission[0] == pending.prepared.epoch
            ):
                pending.received = call

    def playback_ended(self, key: str, at: float, finished: bool) -> None:
        with self._lock:
            ics = self._ics.pop(key, None)
            if ics is not None:
                prepared, expires = ics
                if finished and at < expires:
                    self._send(prepared)

    def poll(self) -> None:
        with self._lock:
            now = self._clock()
            for key, (_, expires) in tuple(self._ics.items()):
                if now >= expires:
                    del self._ics[key]
            for key, pending in tuple(self._radio.items()):
                call = pending.received
                if now >= pending.expires:
                    del self._radio[key]
                elif call is not None:
                    del self._radio[key]
                    self._deliver(pending.prepared, call)

    def _deliver(self, prepared: _Prepared, call: RadioMarkCall) -> None:
        members = frozenset(
            n
            for n in self._active(prepared) & call.recipients
            if self._worker.tuned(n, call.frequency_hz)
        )
        if not members:
            return
        for n in members:
            self._members[n].marks[call.report.index] = call.report.snail

        def reply_line(reply: Reply) -> str:
            name = (
                callsign(reply.number)
                if call.report.addressee == "flight"
                else prepared.name
            )
            return f"{name}, {_mark_words(call.report)}" if reply.full else name

        self._replies.queue_report(
            members, call.frequency_hz, reply_line, on_played=lambda _: None
        )
