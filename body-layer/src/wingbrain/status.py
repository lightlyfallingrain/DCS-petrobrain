"""Format one wingman's own observed aircraft condition for the radio."""

from __future__ import annotations

import math


def nonnegative_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if not 0 <= value < math.inf:
        return None
    return float(value)


def status_report(status: object, life_sample: object) -> str:
    fields = status if isinstance(status, dict) else {}
    ammo = fields.get("ammo")
    if isinstance(ammo, dict) and all(
        isinstance(name, str)
        and name.isprintable()
        and type(count) is int
        and count > 0
        for name, count in ammo.items()
    ):
        stores = (
            "Weapons remaining, "
            + ", ".join(f"{count} {name}" for name, count in sorted(ammo.items()))
            + "."
            if ammo
            else "No weapons remaining."
        )
    else:
        stores = "Weapons status unavailable."
    fuel = nonnegative_number(fields.get("fuel_kg"))
    if fuel is None:
        fuel_line = "Total fuel unavailable."
    elif 0 < fuel < 1:
        fuel_line = "Total fuel less than one kilogram."
    else:
        fuel_line = f"Total fuel {round(fuel)} kilograms."
    sample = life_sample if isinstance(life_sample, dict) else {}
    life, initial = (
        nonnegative_number(sample.get("life")),
        nonnegative_number(sample.get("life0")),
    )
    if life is None or initial is None or initial == 0:
        damage = "Damage status unavailable."
    elif life >= initial:
        damage = "No damage indicated."
    else:
        percent = round(100 * (1 - life / initial))
        damage = (
            f"Overall damage {percent} percent."
            if percent
            else "Overall damage less than one percent."
        )
    return f"{stores} {fuel_line} {damage}"
