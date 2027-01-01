"""The wingman triggers (`[[WB-4]]`, `plans/wb-4-radio-commands/plan.md`):
events in one wingman's own state that `wingman`-role trigger rules bind.
Wingbrains and the manager record them; body-layer runs the rules after the
manager's poll."""

from __future__ import annotations

from typing import Final

#: Its wingbrain started: at mission start, or when the wingman appears later.
WINGMAN_START: Final = "wingman-start"
WINGMAN_NO_VISUAL: Final = "wingman-no-visual"
WINGMAN_RECOVERY_UPDATE: Final = "wingman-recovery-update"
#: It reached a fly-to point; its goal has switched to hold or rejoin.
WINGMAN_ARRIVED: Final = "wingman-arrived"
#: Its DCS `life` dropped since the last known reading.
WINGMAN_DAMAGED: Final = "wingman-damaged"
#: Flying formation, it is farther than `SEPARATED_M` from the player.
WINGMAN_SEPARATED: Final = "wingman-separated"
#: Its unit is gone (WB-2's absent check); Petrovich speaks the rule's lines.
WINGMAN_LOST: Final = "wingman-lost"
#: An engage is over: no live unit of the target contact is left (WB-7).
WINGMAN_TARGET_DESTROYED: Final = "wingman-target-destroyed"
#: An engagement cannot bind its selected contact to a known simulator unit.
WINGMAN_TARGET_LOST: Final = "wingman-target-lost"

WINGMAN_TRIGGER_NAMES: Final[frozenset[str]] = frozenset(
    {
        WINGMAN_START,
        WINGMAN_NO_VISUAL,
        WINGMAN_RECOVERY_UPDATE,
        WINGMAN_ARRIVED,
        WINGMAN_DAMAGED,
        WINGMAN_SEPARATED,
        WINGMAN_LOST,
        WINGMAN_TARGET_DESTROYED,
        WINGMAN_TARGET_LOST,
    }
)
