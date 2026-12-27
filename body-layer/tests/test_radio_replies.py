from collections.abc import Callable
from dataclasses import dataclass, field
from typing import cast

from wingbrain.radio import WingmanSpeech
from wingbrain.radio_client import RadioCommand
from wingbrain.radio_exchange import ReplyScheduler
from wingbrain.radio_replies import WingmanReplies


@dataclass
class _Queued:
    number: int
    text: str
    correlation_id: str
    claim: Callable[[], bool]
    done: Callable[[bool | None], None]


@dataclass
class _Speech:
    queued: list[_Queued] = field(default_factory=list)
    busy: set[int] = field(default_factory=set)

    def refresh(self) -> list[str]:
        return []

    def ready(self, number: int) -> bool:
        return number not in self.busy

    def playback_ended(self, correlation_id: str) -> None:
        pass

    def reset(self) -> None:
        self.busy.clear()

    def queue_reply(self, *args, expected_frequency_hz=None) -> None:
        self.queued.append(_Queued(*args))


@dataclass
class _Clock:
    now: float = 0.0

    def __call__(self) -> float:
        return self.now


def _session() -> tuple[WingmanReplies, _Speech, _Clock, dict[int, object]]:
    speech, clock = _Speech(), _Clock()
    members = {2: object(), 3: object(), 4: object()}
    replies = WingmanReplies(
        cast(WingmanSpeech, speech),
        clock=clock,
        scheduler=ReplyScheduler(
            gap_s=2, reply_timeout_s=3, playback_timeout_s=5, exchange_timeout_s=30
        ),
    )
    replies.refresh(1, members)
    return replies, speech, clock, members


def _start(
    replies: WingmanReplies,
    sequence: int,
    accepted: frozenset[int],
    *,
    addressee: int | None = None,
    on_sent: Callable[[int], None] | None = None,
) -> None:
    call = RadioCommand(
        "heading 320", "heading", None, accepted, addressee, ("e", sequence)
    )
    replies.start(
        call,
        accepted,
        lambda reply: (
            f"{reply.number}, heading 320" if reply.full else str(reply.number)
        ),
        on_sent=on_sent,
    )


def test_busy_wingman_replies_at_tail_after_correlated_playback() -> None:
    replies, speech, clock, _ = _session()
    confirmed: list[int] = []
    speech.busy.add(2)
    _start(replies, 1, frozenset({2, 3, 4}), on_sent=confirmed.append)
    replies.poll()
    assert not speech.queued
    clock.now = 3
    replies.poll()
    (third,) = speech.queued
    assert third.text == "3, heading 320"
    assert third.claim()
    # A fast collector can report completion before the HTTP request returns.
    clock.now = 4
    replies.playback_ended(third.correlation_id, clock.now)
    third.done(True)
    replies.poll()
    assert confirmed == [3]
    speech.busy.clear()
    clock.now = 6
    replies.poll()
    fourth = speech.queued[-1]
    assert fourth.text == "4"
    assert fourth.claim()
    fourth.done(True)
    replies.poll()
    assert confirmed == [3, 4]
    replies.playback_ended("unrelated", 7)
    clock.now = 8
    replies.poll()
    assert len(speech.queued) == 2
    replies.playback_ended(fourth.correlation_id, 8)
    clock.now = 10
    replies.poll()
    assert [line.text for line in speech.queued] == ["3, heading 320", "4", "2"]


def test_worker_claim_rejects_replaced_member_and_old_mission() -> None:
    replies, speech, _, members = _session()
    _start(replies, 1, frozenset({2}), addressee=2)
    replies.poll()
    (old_member,) = speech.queued
    members[2] = object()
    replies.refresh(1, members)
    assert not old_member.claim()
    old_member.done(None)
    _start(replies, 2, frozenset({2}), addressee=2)
    replies.poll()
    old_mission = speech.queued[-1]
    replies.refresh(2, members)
    assert not old_mission.claim()


def test_claimed_delivery_settles_before_new_reply_even_after_queue_timeout() -> None:
    replies, speech, clock, _ = _session()
    _start(replies, 1, frozenset({2}), addressee=2)
    replies.poll()
    (old,) = speech.queued
    assert old.claim()
    clock.now = 6
    _start(replies, 2, frozenset({3}), addressee=3)
    replies.poll()
    assert speech.queued == [old]
    old.done(True)
    replies.poll()
    assert speech.queued == [old]
    replies.playback_ended(old.correlation_id, 7)
    clock.now = 7
    replies.poll()
    assert speech.queued[-1].text == "3, heading 320"


def test_sent_without_playback_counts_but_failed_transmit_does_not() -> None:
    replies, speech, clock, _ = _session()
    confirmed: list[int] = []
    _start(replies, 1, frozenset({2, 3, 4}), on_sent=confirmed.append)
    replies.poll()
    (failed,) = speech.queued
    assert failed.claim()
    failed.done(None)
    replies.poll()
    full = speech.queued[-1]
    assert full.text == "3, heading 320"
    assert full.claim()
    full.done(False)
    replies.poll()
    assert confirmed == [3]
    clock.now = 2
    replies.poll()
    assert speech.queued[-1].text == "4"
