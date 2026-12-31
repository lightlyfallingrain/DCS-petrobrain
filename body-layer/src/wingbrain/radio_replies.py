"""Connect crew-poll radio exchanges to asynchronous wingman speech."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from threading import Lock
from time import monotonic
from typing import TYPE_CHECKING, Final
from uuid import uuid4

import tuning
from wingbrain.radio_client import RadioCommand
from wingbrain.radio_exchange import Reply, ReplyScheduler

if TYPE_CHECKING:
    from wingbrain.radio import WingmanSpeech

#: Silence on the frequency after a wingman reply finishes.
REPLY_GAP_S: Final[float] = tuning.real(
    "wingbrain.radio_replies.REPLY_GAP_S", 2.0, lo=0.0, hi=8.0, status="judgement"
)
#: Time to wait for a silent wingman before moving to the next number.
REPLY_TIMEOUT_S: Final[float] = tuning.real(
    "wingbrain.radio_replies.REPLY_TIMEOUT_S", 3.0, lo=0.5, hi=12.0, status="judgement"
)
#: Bound a reply waiting for delivery or a playback completion event.
PLAYBACK_TIMEOUT_S: Final[float] = tuning.real(
    "wingbrain.radio_replies.PLAYBACK_TIMEOUT_S",
    18.0,
    lo=12.0,
    hi=45.0,
    status="judgement",
)
#: Maximum age of an exchange before unsent replies expire.
EXCHANGE_TIMEOUT_S: Final[float] = tuning.real(
    "wingbrain.radio_replies.EXCHANGE_TIMEOUT_S",
    65.0,
    lo=15.0,
    hi=120.0,
    status="judgement",
)


@dataclass(frozen=True)
class ReadbackContinuation:
    run: Callable[[int], str | None]
    is_current: Callable[[], bool]


@dataclass(frozen=True)
class _Exchange:
    members: dict[int, object]
    expected: tuple[int, ...]
    accepted: frozenset[int]
    format_reply: Callable[[Reply], str]
    frequency_hz: int | None
    queued_until: float
    check_in: bool = False
    readbacks: Mapping[int, tuple[str, ...]] | None = None
    on_played: Callable[[int], None] | None = None
    after_readback: ReadbackContinuation | None = None
    player_revision: int = 0


@dataclass
class _Delivery:
    reply: Reply
    correlation_id: str
    mission: int | None
    member: object
    exchange: _Exchange
    finished: bool = False
    sending: bool = False
    # A tuple distinguishes a failed transmission from a send still pending.
    result: tuple[bool | None, float] | None = None
    playback_ended_at: float | None = None
    result_seen: bool = False


class WingmanReplies:
    """Keep radio scheduling on the crew poll, with an atomic worker claim."""

    def __init__(
        self,
        speech: WingmanSpeech,
        *,
        clock: Callable[[], float] = monotonic,
        scheduler: ReplyScheduler | None = None,
        tuned: Callable[[int, int], bool] | None = None,
    ) -> None:
        self._speech = speech
        self._clock = clock
        self._tuned = tuned
        self._scheduler = scheduler or ReplyScheduler(
            gap_s=REPLY_GAP_S,
            reply_timeout_s=REPLY_TIMEOUT_S,
            playback_timeout_s=PLAYBACK_TIMEOUT_S,
            exchange_timeout_s=EXCHANGE_TIMEOUT_S,
        )
        self._lock = Lock()
        self._mission: int | None = None
        self._members: dict[int, object] = {}
        self._transmission: tuple[str, int] | None = None
        self._player_revision = 0
        self._recipient_revisions: dict[int, int] = {}
        self._active: _Exchange | None = None
        self._deferred_player: deque[_Exchange] = deque(maxlen=16)
        self._reports: deque[_Exchange] = deque(maxlen=16)
        self._delivery: _Delivery | None = None

    def refresh(self, mission: int | None, members: Mapping[int, object]) -> None:
        with self._lock:
            if mission != self._mission:
                self._discard_unclaimed()
                self._scheduler.cancel()
                self._speech.reset()
                self._transmission = None
                self._player_revision += 1
                self._active = None
                self._deferred_player.clear()
                self._recipient_revisions.clear()
                self._reports.clear()
            self._mission = mission
            self._members = dict(members)

    def start(
        self,
        call: RadioCommand,
        accepted: frozenset[int],
        format_reply: Callable[[Reply], str],
        *,
        check_in: bool = False,
        readbacks: Mapping[int, tuple[str, ...]] | None = None,
        after_readback: ReadbackContinuation | None = None,
    ) -> None:
        with self._lock:
            current = self._transmission
            received = call.transmission
            if (
                current is not None
                and received is not None
                and current[0] == received[0]
                and received[1] <= current[1]
            ):
                return
            self._transmission = received
            self._player_revision += 1
            for number in call.recipients:
                self._recipient_revisions[number] = self._player_revision
            expected = (
                (call.addressee,)
                if type(call.addressee) is int
                else tuple(self._members)
            )
            exchange = _Exchange(
                self._members.copy(),
                expected,
                accepted,
                format_reply,
                call.frequency_hz,
                self._clock() + EXCHANGE_TIMEOUT_S,
                check_in,
                readbacks,
                after_readback=after_readback,
                player_revision=self._player_revision,
            )
            if self._active is not None and (
                self._active.on_played is not None
                or self._active.accepted - call.recipients
            ):
                self._deferred_player.append(exchange)
            else:
                self._begin(exchange, self._clock())

    def queue_report(
        self,
        accepted: frozenset[int],
        frequency_hz: int,
        format_reply: Callable[[Reply], str],
        on_played: Callable[[int], None],
    ) -> None:
        """A received report needs a readback even across unrelated player calls."""
        with self._lock:
            self._reports.append(
                _Exchange(
                    self._members.copy(),
                    tuple(accepted),
                    accepted,
                    format_reply,
                    frequency_hz,
                    self._clock() + EXCHANGE_TIMEOUT_S,
                    on_played=on_played,
                )
            )

    def _begin(self, exchange: _Exchange, now: float) -> None:
        self._discard_unclaimed()
        self._active = exchange
        self._scheduler.start(
            now,
            exchange.expected,
            exchange.accepted,
            check_in=exchange.check_in,
            readbacks=exchange.readbacks,
        )

    def _begin_queued(self, now: float) -> bool:
        if not self._scheduler.idle:
            return False
        self._active = None
        while self._reports:
            report = self._reports.popleft()
            if now < report.queued_until:
                self._begin(report, now)
                return True
        while self._deferred_player:
            exchange = self._deferred_player.popleft()
            if now < exchange.queued_until:
                self._begin(exchange, now)
                return True
        return False

    def playback_ended(
        self, correlation_id: str, received_at: float, finished: bool = True
    ) -> None:
        self._speech.playback_ended(correlation_id)
        with self._lock:
            delivery = self._delivery
            if delivery is not None and delivery.correlation_id == correlation_id:
                delivery.playback_ended_at = received_at
                delivery.finished = finished

    def poll(self) -> None:
        dropped = self._speech.refresh()
        with self._lock:
            now = self._clock()
            if self._delivery is not None and self._delivery.correlation_id in dropped:
                self._delivery.result = (None, now)
            played = self._process_result(now)
            waiting = self._delivery
            if waiting is not None and waiting.sending:
                return
            self._begin_queued(now)
            reply = self._scheduler.poll(now, self._ready)
            if reply is None and self._begin_queued(now):
                reply = self._scheduler.poll(now, self._ready)
            send = None
            active = self._active
            if reply is not None and active is not None:
                send = _Delivery(
                    reply,
                    uuid4().hex,
                    self._mission,
                    active.members[reply.number],
                    active,
                )
                self._delivery = send
                text = active.format_reply(reply)
        if played is not None:
            if played.exchange.on_played is not None:
                played.exchange.on_played(played.reply.number)
            self._after_readback(played)
        if send is not None:
            self._queue(send, text)

    def _after_readback(self, delivery: _Delivery) -> None:
        exchange = delivery.exchange
        continuation = exchange.after_readback
        origin = exchange.frequency_hz
        if continuation is None or origin is None:
            return

        def current() -> bool:
            with self._lock:
                return (
                    self._recipient_revisions.get(delivery.reply.number)
                    == exchange.player_revision
                    and self._clock() < exchange.queued_until
                    and self._same_member(delivery)
                    and (
                        self._tuned is None
                        or self._tuned(delivery.reply.number, origin)
                    )
                    and continuation.is_current()
                )

        if current():
            text = continuation.run(delivery.reply.number)
            if text:
                self._speech.queue_reply(
                    delivery.reply.number,
                    text,
                    uuid4().hex,
                    current,
                    lambda _: None,
                    expected_frequency_hz=origin,
                )

    def _ready(self, number: int) -> bool:
        member = self._members.get(number)
        return (
            member is not None
            and self._active is not None
            and member is self._active.members.get(number)
            and self._current_order(self._active, number)
            and self._speech.ready(number)
        )

    def _current_order(self, exchange: _Exchange, number: int) -> bool:
        return exchange.on_played is not None or (
            self._recipient_revisions.get(number) == exchange.player_revision
        )

    def _queue(self, delivery: _Delivery, text: str) -> None:
        def claim() -> bool:
            with self._lock:
                frequency_hz = delivery.exchange.frequency_hz
                if (
                    self._delivery is not delivery
                    or not self._same_member(delivery)
                    or not self._current_order(delivery.exchange, delivery.reply.number)
                    or not self._scheduler.is_current(delivery.reply, self._clock())
                    or (
                        frequency_hz is not None
                        and self._tuned is not None
                        and not self._tuned(delivery.reply.number, frequency_hz)
                    )
                ):
                    return False
                delivery.sending = True
                return True

        def done(result: bool | None) -> None:
            with self._lock:
                delivery.sending = False
                delivery.result = (result, self._clock())

        self._speech.queue_reply(
            delivery.reply.number,
            text,
            delivery.correlation_id,
            claim,
            done,
            expected_frequency_hz=delivery.exchange.frequency_hz,
        )

    def _same_member(self, delivery: _Delivery) -> bool:
        return (
            delivery.mission == self._mission
            and delivery.member is self._members.get(delivery.reply.number)
        )

    def _discard_unclaimed(self) -> None:
        delivery = self._delivery
        if delivery is not None and not delivery.sending and delivery.result is None:
            self._scheduler.complete(delivery.reply, self._clock())
            self._delivery = None

    def _process_result(self, now: float) -> _Delivery | None:
        delivery = self._delivery
        if delivery is None or delivery.result is None:
            return None
        playback_queued, completed_at = delivery.result
        played = None
        if not delivery.result_seen:
            delivery.result_seen = True
            if playback_queued is not None:
                self._scheduler.mark_transmitted(delivery.reply, at=completed_at)
        terminal = delivery.playback_ended_at
        if playback_queued is not True:
            terminal = completed_at
        elif terminal is None and not self._scheduler.playback_in_time(
            delivery.reply, now
        ):
            terminal = now
        if terminal is not None:
            if playback_queued is not None and self._same_member(delivery):
                played = delivery
            self._scheduler.complete(delivery.reply, terminal)
            self._delivery = None
        return played
