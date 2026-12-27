"""Poll-driven reply order for one player radio exchange."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Reply:
    exchange: int
    number: int
    full: bool


@dataclass
class _Exchange:
    turns: deque[int]
    accepted: frozenset[int]
    check_in: bool
    expires: float
    next_at: float
    late: deque[int] = field(default_factory=deque)
    readbacks: dict[int, tuple[str, ...]] = field(default_factory=dict)
    transmitted_readbacks: set[tuple[str, ...]] = field(default_factory=set)
    turn_blocked: bool = False


@dataclass
class _Pending:
    reply: Reply
    expires: float
    transmitted: bool = False


class ReplyScheduler:
    """Crew-poll scheduler. All times use the caller's monotonic clock.

    The caller snapshots eligible recipients when it runs the command, and
    supplies current readiness for those recipients on each poll.
    """

    def __init__(
        self,
        *,
        gap_s: float,
        reply_timeout_s: float,
        playback_timeout_s: float,
        exchange_timeout_s: float,
    ) -> None:
        self._gap = gap_s
        self._reply_timeout = reply_timeout_s
        self._playback_timeout = playback_timeout_s
        self._exchange_timeout = exchange_timeout_s
        self._generation = 0
        self._current: _Exchange | None = None
        self._pending: _Pending | None = None

    @property
    def idle(self) -> bool:
        return self._current is None and self._pending is None

    def start(
        self,
        now: float,
        expected: Iterable[int],
        accepted: frozenset[int],
        *,
        check_in: bool = False,
        readbacks: Mapping[int, tuple[str, ...]] | None = None,
    ) -> None:
        """Replace older unsent replies, allowing a pending line to settle."""
        self._generation += 1
        turns = deque(sorted(set(expected)))
        self._current = (
            _Exchange(
                turns,
                accepted,
                check_in,
                now + self._exchange_timeout,
                now,
                readbacks=dict(readbacks or {}),
            )
            if accepted.intersection(turns)
            else None
        )

    def cancel(self) -> None:
        """Invalidate the current exchange, retaining the pending line's bound."""
        self._current = None

    def is_current(self, reply: Reply, now: float) -> bool:
        """Whether the offered reply still belongs to the live exchange."""
        return (
            self._current is not None
            and now < self._current.expires
            and self._pending is not None
            and now < self._pending.expires
            and self._pending.reply == reply
            and reply.exchange == self._generation
        )

    def playback_in_time(self, reply: Reply, at: float) -> bool:
        """Check the pending playback deadline even if later traffic superseded it."""
        return (
            self._pending is not None
            and self._pending.reply == reply
            and at < self._pending.expires
        )

    def mark_transmitted(self, reply: Reply, *, at: float | None = None) -> None:
        """Record a sent line even if the player could not hear its playback."""
        if self._pending is None or self._pending.reply != reply:
            return
        self._pending.transmitted = True
        if at is not None:
            self._pending.expires = at + self._playback_timeout
        if self._current is not None and reply.exchange == self._generation:
            lines = self._current.readbacks.get(reply.number, ())
            self._current.transmitted_readbacks.add(lines)

    def complete(self, reply: Reply, now: float, *, transmitted: bool = False) -> None:
        """Release one matching line on playback completion or delivery failure."""
        pending = self._pending
        if pending is None or pending.reply != reply:
            return
        if transmitted:
            self.mark_transmitted(reply)
        self._pending = None
        if self._current is not None:
            gap = self._gap if pending.transmitted else 0
            self._current.next_at = now + (
                gap if reply.exchange == self._generation else 0
            )

    def poll(self, now: float, ready: Callable[[int], bool]) -> Reply | None:
        if self._current is not None and now >= self._current.expires:
            self.cancel()
        if self._pending is not None:
            if now < self._pending.expires:
                return None
            self.complete(self._pending.reply, now)

        current = self._current
        if current is None or now < current.next_at:
            return None
        while current.turns:
            number = current.turns[0]
            accepted = number in current.accepted
            deadline = current.next_at + self._reply_timeout
            expired = current.turn_blocked and now >= deadline
            if accepted and not expired and ready(number):
                current.turns.popleft()
                current.turn_blocked = False
                return self._offer(current, number, now)
            if now < deadline:
                current.turn_blocked = True
                return None
            if accepted:
                current.late.append(number)
            current.turns.popleft()
            current.next_at = now
            current.turn_blocked = False
        while current.late:
            number = current.late.popleft()
            if ready(number):
                return self._offer(current, number, now)
        self.cancel()
        return None

    def _offer(self, current: _Exchange, number: int, now: float) -> Reply:
        lines = current.readbacks.get(number, ())
        reply = Reply(
            self._generation,
            number,
            full=not current.check_in and lines not in current.transmitted_readbacks,
        )
        self._pending = _Pending(reply, now + self._playback_timeout)
        return reply
