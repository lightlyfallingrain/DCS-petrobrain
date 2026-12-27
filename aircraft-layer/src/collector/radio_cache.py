"""Latest effective radio state, shared by the API and playback worker."""

from collector.cache import Spu8GateState
from schema.radio import RadioState


class RadioCache:
    def __init__(self) -> None:
        self.state = RadioState()

    def push(self, state: RadioState) -> None:
        self.state = state

    def clear(self) -> None:
        self.state = RadioState()

    def gate_state(self, frequency_hz: int) -> Spu8GateState:
        path = self.state.receive
        if path is None or abs(path.frequency_hz - frequency_hz) > 1_000:
            return Spu8GateState(False, 0)
        return Spu8GateState(path.gain > 0, path.gain)
