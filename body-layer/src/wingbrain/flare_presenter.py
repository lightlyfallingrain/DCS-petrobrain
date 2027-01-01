"""Best-effort DCS presentation for already accepted simulated flares."""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from threading import Condition, Thread
from time import monotonic
from typing import Final

from perception.wingman_source import FLARE_LIFETIME_S

logger = logging.getLogger(__name__)

PRESENTATION_TIMEOUT_S: Final = 0.25
_MAX_QUEUED_S: Final = 0.5
_MAX_PENDING: Final = 4


@dataclass(frozen=True)
class _Presentation:
    command: dict[str, object]
    queued_at: float
    released_at_sim: float


class FlarePresenter:
    """One bounded worker for a body session, with no transport retries."""

    def __init__(
        self,
        post: Callable[[dict[str, object]], None],
        now_sim: Callable[[], float | None],
        *,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._post = post
        self._now_sim = now_sim
        self._clock = clock
        self._pending: deque[_Presentation] = deque()
        self._condition = Condition()
        self._closed = False
        self._thread = Thread(target=self._run, name="flare-presenter", daemon=True)

    def open(self) -> None:
        self._thread.start()

    def submit(self, command: dict[str, object]) -> bool:
        """Queue presentation without waiting for the DCS route."""
        now_sim = self._now_sim()
        if now_sim is None:
            return False
        with self._condition:
            if self._closed or len(self._pending) >= _MAX_PENDING:
                return False
            self._pending.append(_Presentation(command.copy(), self._clock(), now_sim))
            self._condition.notify()
        return True

    def clear(self) -> None:
        """Drop pending presentations when the observed mission changes."""
        with self._condition:
            self._pending.clear()

    def close(self) -> None:
        """Discard pending work and let the one in-flight request finish."""
        with self._condition:
            self._closed = True
            self._pending.clear()
            self._condition.notify()

    def _run(self) -> None:
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._closed or bool(self._pending))
                if self._closed:
                    return
                item = self._pending.popleft()
                now_sim = self._now_sim()
                if (
                    self._clock() - item.queued_at >= _MAX_QUEUED_S
                    or now_sim is None
                    or not 0 <= now_sim - item.released_at_sim < FLARE_LIFETIME_S
                ):
                    continue
                # Taking a fresh item here commits its one send attempt.
                # Mission resets and shutdown can only cancel items still queued.
            try:
                self._post(item.command)
            except (OSError, RuntimeError, ValueError):
                logger.warning(
                    "Wingman signal flare presentation was not confirmed", exc_info=True
                )
