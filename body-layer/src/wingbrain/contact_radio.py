"""Petrovich's target reports and a wingman's one pending radio order."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from time import monotonic
from typing import TYPE_CHECKING
from uuid import uuid4

from belief.contacts import ContactStore
from belief.decay import POSITION_HALF_LIFE_S
from perception.radio_report import TargetReport
from perception.source import OwnshipState
from wingbrain.commands import SPOKEN_WEAPONS
from wingbrain.radio import readback
from wingbrain.radio_client import RadioCommand, RadioContactCall
from wingbrain.radio_replies import (
    EXCHANGE_TIMEOUT_S,
    PLAYBACK_TIMEOUT_S,
    WingmanReplies,
)
from wingbrain.target import ObjectIdIndex, RadioObjectIndex

if TYPE_CHECKING:
    from wingbrain.radio_worker import RadioWorker
    from wingbrain.wingbrain import Wingbrain

ContactMatcher = Callable[[ContactStore, str, float], bool]
_HISTORY_LIMIT = 128


@dataclass(frozen=True)
class _PendingOrder:
    member: Wingbrain
    transmission: tuple[str, int]
    expires: float
    matches: ContactMatcher
    engage: bool
    weapon: str | None


@dataclass(frozen=True)
class _ReceivedReport:
    call: RadioContactCall
    admitted: dict[int, tuple[Wingbrain, str]]
    expires: float


class ContactRadio:
    """Crew-thread state for a report's admission, playback, and follow-through."""

    def __init__(
        self,
        worker: RadioWorker,
        replies: WingmanReplies,
        player_belief: ContactStore,
        perception_sources: Callable[[], Iterable[object]],
        ownship: Callable[[], OwnshipState | None],
        now_sim: Callable[[], float | None],
        submit: Callable[[Mapping[str, object]], dict[str, object]],
        *,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._worker = worker
        self._replies = replies
        self._player_belief = player_belief
        self._perception_sources = perception_sources
        self._ownship = ownship
        self._now_sim = now_sim
        self._submit = submit
        self._clock = clock
        self._mission: int | None = None
        self._epoch: str | None = None
        self._members: dict[int, Wingbrain] = {}
        self._orders: dict[int, _PendingOrder] = {}
        self._authored: dict[str, TargetReport] = {}
        self._author_objects = RadioObjectIndex()
        self._sent: dict[str, str] = {}
        self._received: dict[str, _ReceivedReport] = {}
        self._playback: dict[str, tuple[float, bool]] = {}

    def refresh(self, mission: int | None, members: Mapping[int, Wingbrain]) -> None:
        epoch = self._worker.epoch
        if mission != self._mission or epoch != self._epoch:
            self._orders.clear()
            self._authored.clear()
            self._author_objects = RadioObjectIndex()
            self._sent.clear()
            self._received.clear()
            self._playback.clear()
        self._mission = mission
        self._epoch = epoch
        self._members = dict(members)
        now = self._clock()
        self._orders = {
            n: order
            for n, order in self._orders.items()
            if now < order.expires and self._members.get(n) is order.member
        }

    def supersede(self, numbers: Iterable[int]) -> None:
        for number in numbers:
            self._orders.pop(number, None)

    def request(self, number: int, call: RadioCommand, matches: ContactMatcher) -> bool:
        member = self._members.get(number)
        if (
            member is None
            or call.transmission is None
            or call.transmission[0] != self._epoch
        ):
            return False
        engage = call.token == "wingman_engage"
        spoken = (call.slots or {}).get("weapon") if engage else None
        weapon = SPOKEN_WEAPONS.get(spoken) if isinstance(spoken, str) else None
        if spoken is not None and weapon is None:
            return False
        self._orders[number] = _PendingOrder(
            member,
            call.transmission,
            self._clock() + EXCHANGE_TIMEOUT_S,
            matches,
            engage,
            weapon,
        )
        return True

    def share(self, contact_id: str, speech: str, now: float) -> bool:
        contact = self._player_belief.contact(contact_id)
        if (
            self._mission is None
            or self._epoch is None
            or contact is None
            or contact.last_percept is None
            or not 0 <= now - contact.last_seen_sim <= POSITION_HALF_LIFE_S
        ):
            return False
        observation_id = contact.last_percept.observation_id
        existing = self._authored.get(observation_id)
        if existing is None:
            position = contact.last_position
            report = TargetReport(
                uuid4().hex,
                position.x,
                position.z,
                position.alt_m,
                contact.last_position_uncertainty_m,
                contact.last_seen_sim,
                contact.classification.value or contact.last_class_raw,
                contact.classification.level.value,
                contact.on_surface,
                contact.cardinality is not None and contact.cardinality.lo > 1,
            )
            if TargetReport.from_wire(report.wire()) is None:
                return False
            if len(self._authored) >= _HISTORY_LIMIT:
                del self._authored[next(iter(self._authored))]
            self._authored[observation_id] = report
            self._author_objects.bind(
                report.key,
                frozenset(
                    object_id
                    for source in self._perception_sources()
                    if isinstance(source, ObjectIdIndex)
                    for object_id in source.object_ids_for((observation_id,))
                ),
            )
        else:
            report = existing
        correlation = uuid4().hex
        if len(self._sent) >= _HISTORY_LIMIT:
            del self._sent[next(iter(self._sent))]
        self._sent[correlation] = observation_id
        self._worker.transmit_contact(speech, report, correlation)
        return True

    def receive(self, call: RadioContactCall) -> None:
        observer = self._ownship()
        now = self._now_sim()
        if (
            observer is None
            or now is None
            or call.transmission[0] != self._epoch
            or not 0 <= now - call.report.observed_sim <= POSITION_HALF_LIFE_S
        ):
            return
        correlation = call.correlation_id
        observed = self._sent.pop(correlation, None) if correlation else None
        authored = self._authored.get(observed) if observed is not None else None
        object_ids: frozenset[int] = frozenset()
        if authored == call.report:
            object_ids = self._author_objects.object_ids_for((call.report.key,))
        admitted = {}
        observation_id = f"RADIO_{call.report.key}"
        for number in call.recipients:
            member = self._members.get(number)
            if member is None:
                continue
            contact = member.belief.ingest_radio_report(call.report, observer, now)
            if contact is None:
                continue
            if (
                observation_id in contact.contributing_observation_ids
                and object_ids
                and member.target_objects(contact.id, now) <= object_ids
            ):
                member.radio_objects.bind(observation_id, object_ids)
            admitted[number] = (member, contact.id)
        if correlation is not None and admitted:
            if len(self._received) >= _HISTORY_LIMIT:
                del self._received[next(iter(self._received))]
            self._received[correlation] = _ReceivedReport(
                call, admitted, self._clock() + PLAYBACK_TIMEOUT_S
            )

    def playback_ended(self, correlation: str, at: float, finished: bool) -> None:
        if len(self._playback) >= _HISTORY_LIMIT:
            del self._playback[next(iter(self._playback))]
        self._playback[correlation] = (at, finished)

    def poll(self) -> None:
        now = self._clock()
        for key, incoming in tuple(self._received.items()):
            playback = self._playback.get(key)
            if playback is None and now < incoming.expires:
                continue
            del self._received[key]
            if playback is not None and playback[1] and playback[0] < incoming.expires:
                self._readback(incoming)
        self._playback = {
            key: event
            for key, event in self._playback.items()
            if now - event[0] < PLAYBACK_TIMEOUT_S
        }

    def _readback(self, incoming: _ReceivedReport) -> None:
        call = incoming.call
        active = frozenset(
            n
            for n, (member, _) in incoming.admitted.items()
            if member is self._members.get(n)
            and self._worker.tuned(n, call.frequency_hz)
        )
        if not active:
            return
        self._replies.start(
            RadioCommand(
                "",
                "target_report",
                None,
                active,
                transmission=call.transmission,
                frequency_hz=call.frequency_hz,
            ),
            active,
            lambda reply: readback(
                [reply.number], ["Target data received."] if reply.full else []
            )[0],
            on_played=lambda number: self._resume(number, incoming),
        )

    def _resume(self, number: int, incoming: _ReceivedReport) -> None:
        member, contact_id = incoming.admitted[number]
        order = self._orders.get(number)
        now = self._now_sim()
        call = incoming.call
        observation_id = f"RADIO_{call.report.key}"
        bound = member.radio_objects.object_ids_for((observation_id,))
        if (
            order is None
            or order.member is not member
            or member is not self._members.get(number)
            or order.transmission[0] != self._worker.epoch
            or order.transmission[0] != call.transmission[0]
            or order.transmission[1] >= call.transmission[1]
            or self._clock() >= order.expires
            or now is None
            or not 0 <= now - call.report.observed_sim <= POSITION_HALF_LIFE_S
            or not self._worker.tuned(number, call.frequency_hz)
            or not bound
            or member.target_objects(contact_id, now) != bound
            or not order.matches(member.belief, contact_id, now)
        ):
            return
        del self._orders[number]
        command = {"number": number, "contact": contact_id}
        if self._submit({**command, "kind": "set_target"}).get("ok") and order.engage:
            self._submit({**command, "kind": "engage", "weapon": order.weapon})
