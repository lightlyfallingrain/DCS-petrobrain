"""`PlaybackTracker` -- when Petrovich has actually stopped speaking, from the
audio path's own playback-ended events (`plans/ac-b6-playback-stopped/plan.md`).

The collector reports each spoken line's end, and audio-adapter relays it
(`audio_events_api.py`). This tracker turns those reports into the
sim-time occupancy `CalloutScheduler.busy_until_sim` answers with. It is pure
sim-time state: no clock, no thread, no I/O. The caller maps each event's
receipt time onto sim time before passing it in.

**Live, or the estimate.** Until the first event of a mission arrives, and
again after `PLAYBACK_EVENT_MISSES` lines in a row time out, the scheduler
keeps its word-count estimate. Without a connected audio path, including
replay, behaviour is exactly the estimate.

**One entry per line handed to the audio path, resolved exactly once.** Each
entry is resolved by an end event, by a local drop (the speech worker never
delivered it), or by its own timeout (`PLAYBACK_EVENT_TIMEOUT_S` past the
estimate). A `correlation_id` names a voice turn, so several open lines may
share one. Events resolve the oldest matching entry, the order the collector
plays them.

**Interrupt.** An urgent line or a stop destroys everything queued or
playing. `clear` moves every open entry into `_cleared`, which no longer
holds busy. Their late reports consume `_cleared` before any open entry. The
collector reports cleared lines before the urgent line ends, and the relay
keeps that order, so a turn's earlier line cannot release its own urgent
line early.

**One lock.** Lines are printed from the poll thread and from the typed
crew-text REPL thread; every method takes `_lock`.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Final, Literal

import tuning

PlaybackOutcome = Literal["finished", "interrupted", "dropped"]

#: How long past a line's own estimate to wait for its end before giving up
#: on the event and freeing Petrovich anyway. It covers synthesis and the
#: network hop on top of an estimate that may run short.
PLAYBACK_EVENT_TIMEOUT_S: Final[float] = tuning.real(
    "belief.playback_tracker.PLAYBACK_EVENT_TIMEOUT_S",
    8.0,
    lo=2.0,
    hi=30.0,
    status="judgement",
)

#: Consecutive timed-out lines after which the audio path counts as gone,
#: and the estimate takes over again until the next event. A robustness
#: literal, not a crew-behaviour tunable.
PLAYBACK_EVENT_MISSES: Final[int] = 3


@dataclass(slots=True)
class _Entry:
    correlation_id: str
    registered_sim: float
    deadline_sim: float


@dataclass
class PlaybackTracker:
    gap_s: float
    live: bool = False
    _open: list[_Entry] = field(default_factory=list)
    _cleared: list[_Entry] = field(default_factory=list)
    _release_sim: float = 0.0
    _silent_until_sim: float = 0.0
    _misses: int = 0
    _lock: threading.Lock = field(
        default_factory=threading.Lock, repr=False, compare=False
    )

    def register(self, correlation_id: str, now_sim: float, estimate_s: float) -> None:
        """A line was handed to the audio path."""
        with self._lock:
            self._open.append(
                _Entry(
                    correlation_id,
                    now_sim,
                    now_sim + estimate_s + self.gap_s + PLAYBACK_EVENT_TIMEOUT_S,
                )
            )

    def hold(self, until_sim: float) -> None:
        """A line that is paced but never played (silenced): busy until
        its own estimate ends."""
        with self._lock:
            self._silent_until_sim = max(self._silent_until_sim, until_sim)

    def clear(self) -> None:
        """Everything queued or playing was destroyed (urgent line, stop):
        free from now on, until the next line is registered."""
        with self._lock:
            self._cleared.extend(self._open)
            self._open = []
            self._silent_until_sim = 0.0
            self._release_sim = 0.0

    def ended(
        self,
        correlation_id: str,
        outcome: PlaybackOutcome,
        at_sim: float,
        *,
        remote: bool,
    ) -> bool:
        """One line's end: a relayed event (`remote=True`) or a local drop.
        Returns whether it matched a line this tracker was waiting on. A
        remote event makes the tracker live."""
        with self._lock:
            if remote:
                self.live = True
                self._misses = 0
            for i, entry in enumerate(self._cleared):
                if entry.correlation_id == correlation_id:
                    del self._cleared[i]
                    return True
            for i, entry in enumerate(self._open):
                if entry.correlation_id == correlation_id:
                    del self._open[i]
                    end_sim = max(at_sim, entry.registered_sim)
                    if outcome == "finished":
                        end_sim += self.gap_s
                    self._release_sim = max(self._release_sim, end_sim)
                    return True
            return False

    def advance(self, now_sim: float) -> list[str]:
        """Expire lines whose end never came; returns their ids. Counts
        misses toward falling back to the estimate."""
        with self._lock:
            expired = [e for e in self._open if e.deadline_sim <= now_sim]
            if expired:
                self._open = [e for e in self._open if e.deadline_sim > now_sim]
                if self.live:
                    self._misses += len(expired)
                    if self._misses >= PLAYBACK_EVENT_MISSES:
                        self.live = False
            self._cleared = [e for e in self._cleared if e.deadline_sim > now_sim]
            return [e.correlation_id for e in expired]

    @property
    def busy_until_sim(self) -> float:
        """While any line is open: its timeout deadline (the event will
        normally come first). Otherwise: when the last one ended, plus the
        gap after a finished line, or a silenced line's estimate."""
        with self._lock:
            if self._open:
                return max(e.deadline_sim for e in self._open)
            return max(self._release_sim, self._silent_until_sim)
