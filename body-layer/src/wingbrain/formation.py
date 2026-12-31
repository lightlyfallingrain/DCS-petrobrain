"""Formation geometry in metres relative to the designated lead's heading."""

from __future__ import annotations

from typing import Final

import tuning
from wingbrain.commands import Goal

#: Controller selection where 0 keeps paired WB-B9 steering, 1 uses leased
#: Wingbrain formation, and 2 uses native DCS formation.
CONTROLLER: Final = tuning.whole(
    "wingbrain.formation.CONTROLLER", 0, lo=0, hi=2, status="judgement"
)

#: Normal nominal separation, before applying the formation geometry.
SEPARATION_M: Final = tuning.whole(
    "wingbrain.formation.SEPARATION_M", 300, lo=150, hi=500, status="judgement"
)

# Approximate forward/right slot coefficients for Two, Three and Four.
# Helicopter geometry follows the Black Shark 3 manual illustrations:
# https://www.digitalcombatsimulator.com/upload/iblock/ece/ak5ecs04jakt38ubluxzfjqpv5k3zp5p/DCS_BS3_Flight_Manual_EN.pdf#page=531
# Category availability follows the formation enum; exact slots are estimates:
# https://github.com/dharmab/dcs-docs/blob/main/docs/scripting/reference/ai/options.md#formation
_SLOTS: Final = {
    "line abreast": ((0, 1), (0, -1), (0, -2)),
    "trail": ((-1, 0), (-2, 0), (-3, 0)),
    "wedge": ((-1, 1), (-1, -1), (-2, 0)),
    "echelon right": ((-1, 1), (-2, 2), (-3, 3)),
    "echelon left": ((-1, -1), (-2, -2), (-3, -3)),
    "finger four": ((-1, -1), (-1, 1), (-2, 2)),
    "spread four": ((0, 2), (0, -2), (0, -4)),
    "front right": ((0, 1), (0, 2), (0, 3)),
    "front left": ((0, -1), (0, -2), (0, -3)),
    "column": ((-1, 0), (-2, 0), (-3, 0)),
}
_SHARED: Final = frozenset({"wedge", "echelon right", "echelon left"})
_BY_CATEGORY: Final = {
    "helicopter": _SHARED | {"front right", "front left", "column"},
    "airplane": _SHARED | {"line abreast", "trail", "finger four", "spread four"},
}
SPACING_FACTORS: Final = {"tight": 0.5, "normal": 1.0, "spread": 2.0}


def valid_formation(shape: str, spacing: str) -> bool:
    return shape in _SLOTS and spacing in SPACING_FACTORS


def supports_shape(category: str, shape: str) -> bool:
    return shape in _BY_CATEGORY.get(category, _SHARED)


def formation_lead(number: int) -> int:
    """Four follows Three in both the assembled flight and the second element."""
    return 3 if number == 4 else 1


def formation_slot(number: int, shape: str) -> tuple[int, int, int]:
    """Return the lead and the normal-spacing forward/right distances in metres."""
    slots = _SLOTS[shape]
    forward, right = slots[number - 2]
    if number == 4:
        lead_forward, lead_right = slots[1]
        forward -= lead_forward
        right -= lead_right
    return formation_lead(number), forward * SEPARATION_M, right * SEPARATION_M


def follow_goal(number: int, shape: str, spacing: str) -> Goal:
    leader, forward, right = formation_slot(number, shape)
    factor = SPACING_FACTORS[spacing]
    return Goal(
        kind="follow",
        leader=leader,
        forward_m=round(forward * factor),
        right_m=round(right * factor),
        formation=shape,
    )
