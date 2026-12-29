"""Format one wingman's own observed aircraft condition for the radio."""

from __future__ import annotations

import math
import re


def nonnegative_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if not 0 <= value < math.inf:
        return None
    return float(value)


# DCS exposes display names, including the ammunition designation for guns.
# Keep unfamiliar stores audible when their names provide no reliable category.
_ROCKET = re.compile(r"^S[- ]?(5|8|13|24|25)(?![0-9])", re.IGNORECASE)
_MISSILE = re.compile(
    r"^(?:9M\d+[A-Z]*|AIM[- ]?\d+[A-Z]*|AGM[- ]?\d+[A-Z]*|R[- ]?\d+[A-Z]*)\b",
    re.IGNORECASE,
)
_BOMB = re.compile(
    r"^(?:(?:[OFK]?FAB|RBK|SAB|ZAB|KAB|GBU)[- ]?\d+|MK[- ]?\d+)\b", re.IGNORECASE
)
_CATEGORIES = ("missiles", "rockets", "gun pods", "gun", "bombs", "")


def _spoken_store(name: str) -> tuple[str, str]:
    short = name.split(" (", 1)[0].strip()
    folded = short.casefold()
    if any(
        folded.startswith(prefix) for prefix in ("upk-", "guv-", "gun pod", "gsh-23")
    ):
        return "gun pods", ""
    if folded.startswith(("gsh-30", "2a42", "m61", "gau-", "shells")):
        return "gun", ""
    if rocket := _ROCKET.match(short):
        return "rockets", f"S {rocket[1]}"
    if folded.startswith(("rocket", "hydra", "zuni", "s-")):
        return "rockets", short
    for family in ("Ataka", "Shturm", "Vikhr", "Igla"):
        if family.casefold() in folded.split():
            return "missiles", family
    if missile := _MISSILE.match(short):
        return "missiles", missile[0]
    if bomb := _BOMB.match(short):
        return "bombs", bomb[0]
    if folded.startswith("bomb"):
        return "bombs", short
    return "", short


def _weapons_line(ammo: object) -> str:
    if not isinstance(ammo, dict) or not all(
        isinstance(name, str)
        and name.isprintable()
        and name.strip()
        and type(count) is int
        and count > 0
        for name, count in ammo.items()
    ):
        return "Weapons status unavailable."
    if not ammo:
        return "No weapons remaining."

    groups: dict[str, dict[str, int]] = {}
    for name, count in ammo.items():
        category, short = _spoken_store(name)
        totals = groups.setdefault(category, {})
        totals[short] = totals.get(short, 0) + count

    phrases = []
    for category in _CATEGORIES:
        if category not in groups:
            continue
        if category in ("gun", "gun pods"):
            phrases.append(f"{category} {groups[category]['']} rounds")
        else:
            stores = ", ".join(
                f"{count} {name}" for name, count in sorted(groups[category].items())
            )
            phrases.append(f"{category} {stores}" if category else stores)
    return "weapons: " + ", ".join(phrases) + "."


def status_report(status: object, life_sample: object) -> str:
    fields = status if isinstance(status, dict) else {}
    stores = _weapons_line(fields.get("ammo"))
    fuel = nonnegative_number(fields.get("fuel_kg"))
    fuel_line = (
        "Fuel unavailable."
        if fuel is None
        else f"Fuel {math.floor(fuel / 100 + 0.5) * 100}."
    )
    sample = life_sample if isinstance(life_sample, dict) else {}
    life, initial = (
        nonnegative_number(sample.get("life")),
        nonnegative_number(sample.get("life0")),
    )
    if life is None or initial is None or life >= initial:
        return f"{stores} {fuel_line}"

    percent = round(100 * (1 - life / initial))
    amount = f"{percent} percent" if percent else "less than one percent"
    return f"{stores} {fuel_line} Damage: overall {amount}."
