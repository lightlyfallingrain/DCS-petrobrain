"""Latest effective radio state, shared by the API and playback worker."""

from dataclasses import dataclass, field
from time import time

from collector.cache import Spu8GateState
from schema.ptt import PttSample
from schema.radio import RadioPath, RadioReceivePath, RadioState

# A software-only address below the cockpit radio bands. Identical routing
# and playback frequency matching apply to this path and to cockpit radios.
_MI8_FLIGHT_HZ = 1_000_000
_MI8_FLIGHT_RADIO = "Mi-8MT simulated flight"


@dataclass(frozen=True)
class RadioSnapshot:
    state: RadioState = field(default_factory=RadioState)
    # A preset from before the previous Export disconnect belongs to an old session.
    bootstrap_after: float | None = None


_MI8_FLIGHT_SNAPSHOT = RadioSnapshot(
    RadioState(
        RadioPath(_MI8_FLIGHT_RADIO, _MI8_FLIGHT_HZ),
        RadioReceivePath(_MI8_FLIGHT_RADIO, _MI8_FLIGHT_HZ, 1.0),
    )
)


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

    def effective_snapshot(self, trigger: PttSample | None) -> RadioSnapshot:
        if trigger is not None and trigger.aircraft == "Mi-8MT":
            return _MI8_FLIGHT_SNAPSHOT
        return self.snapshot

    def gate_state(
        self, frequency_hz: int, trigger: PttSample | None = None
    ) -> Spu8GateState:
        path = self.effective_snapshot(trigger).state.receive
        if path is None or abs(path.frequency_hz - frequency_hz) > 1_000:
            return Spu8GateState(False, 0)
        return Spu8GateState(path.gain > 0, path.gain)
