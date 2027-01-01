"""Resolved radio paths exposed by the telemetry API."""

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class RadioPath:
    radio: str
    frequency_hz: int


@dataclass(frozen=True)
class RadioReceivePath(RadioPath):
    gain: float


@dataclass(frozen=True)
class RadioState:
    transmit: RadioPath | None = None
    receive: RadioReceivePath | None = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _arg(data: dict[str, object], name: str) -> float | None:
    raw = data.get(name)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not 0 <= raw <= 1:
        return None
    return float(raw)


def resolve_radio(data: dict[str, object]) -> RadioState:
    """Resolve the active seat of an aircraft with mapped radio telemetry."""
    if data.get("radio_aircraft") != "Mi-24P":
        return RadioState()
    seat = data.get("seat")
    if seat not in ("pilot", "operator"):
        return RadioState()
    ics = _arg(data, f"{seat}_ics")
    if ics is None or ics > 0.02:
        return RadioState()
    selector = _arg(data, f"{seat}_source")
    if selector is None:
        return RadioState()
    if abs(selector) <= 0.02:
        name, prefix = "R-863", "r863"
    elif abs(selector - 0.4) <= 0.02:
        name, prefix = "R-828", "r828"
    else:
        return RadioState()
    power = _arg(data, f"{prefix}_power")
    frequency_hz = data.get(f"{prefix}_hz")
    if (
        power is None
        or power < 0.5
        or type(frequency_hz) is not int
        or frequency_hz <= 0
    ):
        return RadioState()
    radio_volume = _arg(data, f"{prefix}_volume")
    seat_volume = _arg(data, f"{seat}_volume")
    receive = None
    if radio_volume is not None and seat_volume is not None:
        receive = RadioReceivePath(name, frequency_hz, radio_volume * seat_volume)
    return RadioState(RadioPath(name, frequency_hz), receive)
