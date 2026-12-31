"""Latest effective radio state, shared by the API and playback worker."""

from dataclasses import dataclass, field
from time import time

from collector.cache import Spu8GateState
from schema.radio import RadioState


@dataclass(frozen=True)
class RadioSnapshot:
    state: RadioState = field(default_factory=RadioState)
    # A preset from before the previous Export disconnect belongs to an old session.
    bootstrap_after: float | None = None


class RadioCache:
    def __init__(self) -> None:
        self.snapshot = RadioSnapshot()
        self._disconnect_at = 0.0

    def begin_session(self) -> None:
        self.snapshot = RadioSnapshot(bootstrap_after=self._disconnect_at)

    def push(self, state: RadioState, *, has_seat: bool = True) -> None:
        # Export can publish a no-seat record before the player enters the cockpit.
        if not has_seat and self.snapshot.bootstrap_after is not None:
            return
        self.snapshot = RadioSnapshot(state)

    def clear(self) -> None:
        self._disconnect_at = time()
        self.snapshot = RadioSnapshot()

    def gate_state(self, frequency_hz: int) -> Spu8GateState:
        path = self.snapshot.state.receive
        if path is None or abs(path.frequency_hz - frequency_hz) > 1_000:
            return Spu8GateState(False, 0)
        return Spu8GateState(path.gain > 0, path.gain)
