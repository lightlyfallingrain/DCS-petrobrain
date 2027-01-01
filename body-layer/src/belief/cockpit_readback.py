"""Last observed cockpit values from the current aircraft's watched feed."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from belief.aircraft_config import AircraftConfig
from belief.effector_engine import observed_switch_position
from belief.effector_registry import EffectorDef, IndicatorDef


def _finite_reading(raw: object) -> float | None:
    if not isinstance(raw, (int, float)) or isinstance(raw, bool):
        return None
    try:
        value = float(raw)
    except OverflowError:
        return None
    return value if math.isfinite(value) else None


def lamp_is_lit(raw: object) -> bool | None:
    """The cockpit lamp threshold, preserving unknown readback."""
    value = _finite_reading(raw)
    return value >= 0.5 if value is not None else None


@dataclass(frozen=True, slots=True)
class CockpitReadback:
    """One aircraft latch and its last known values, published together."""

    aircraft: AircraftConfig | None = None
    values: Mapping[int, float] = field(default_factory=dict)

    def update(
        self,
        aircraft: AircraftConfig,
        watched: Sequence[int],
        sample: object,
    ) -> CockpitReadback:
        if not isinstance(sample, Mapping):
            return self if self.aircraft is aircraft else CockpitReadback(aircraft)
        values = dict(self.values) if self.aircraft is aircraft else {}
        for arg in watched:
            value = _finite_reading(sample.get(str(arg)))
            if value is not None:
                values[arg] = value
        return CockpitReadback(aircraft, values)

    def read_switch(
        self,
        aircraft: AircraftConfig | None,
        registry: Mapping[str, EffectorDef],
        name: str,
    ) -> str | None:
        definition = registry.get(name)
        if definition is None:
            raise ValueError(f"unknown effector {name!r} for the current aircraft")
        raw = self._raw(aircraft, definition.arg)
        return observed_switch_position(definition, raw) if raw is not None else None

    def read_indicator(
        self,
        aircraft: AircraftConfig | None,
        indicators: Mapping[str, IndicatorDef],
        name: str,
    ) -> bool | float | None:
        definition = indicators.get(name)
        if definition is None:
            raise ValueError(f"unknown indicator {name!r} for the current aircraft")
        raw = self._raw(aircraft, definition.arg)
        return lamp_is_lit(raw) if definition.kind == "lamp" else raw

    def _raw(self, aircraft: AircraftConfig | None, arg: int) -> float | None:
        return self.values.get(arg) if self.aircraft is aircraft else None
