"""Closed wire representation of an estimate relayed over the simulated radio."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Self
from uuid import UUID


@dataclass(frozen=True)
class TargetReport:
    key: str
    x: float
    z: float
    alt_m: float
    uncertainty_m: float
    observed_sim: float
    classification: str
    level: int
    on_surface: bool
    is_group: bool = False

    def wire(self) -> dict[str, object]:
        return {"kind": "target_report", **asdict(self)}

    @classmethod
    def from_wire(cls, data: dict[str, object]) -> Self | None:
        if (
            data.keys() != {"kind", *cls.__dataclass_fields__}
            or data["kind"] != "target_report"
        ):
            return None
        key = data["key"]
        classification = data["classification"]
        level = data["level"]
        surface = data["on_surface"]
        group = data["is_group"]
        if not (
            isinstance(key, str)
            and len(key) == 32
            and isinstance(classification, str)
            and 0 < len(classification) <= 128
            and classification.isprintable()
            and type(level) is int
            and 0 <= level <= 3
            and type(surface) is bool
            and type(group) is bool
        ):
            return None
        try:
            if UUID(hex=key).hex != key:
                return None
        except ValueError:
            return None

        def bounded(field: str, lo: float, hi: float) -> float | None:
            value = data[field]
            if (
                isinstance(value, (int, float))
                and type(value) is not bool
                and lo <= value <= hi
            ):
                return float(value)
            return None

        x = bounded("x", -2e7, 2e7)
        z = bounded("z", -2e7, 2e7)
        alt = bounded("alt_m", -1e3, 5e4)
        uncertainty = bounded("uncertainty_m", 0.01, 2e6)
        observed = bounded("observed_sim", 0.0, 1e12)
        if (
            x is None
            or z is None
            or alt is None
            or uncertainty is None
            or observed is None
        ):
            return None
        return cls(
            key, x, z, alt, uncertainty, observed, classification, level, surface, group
        )
