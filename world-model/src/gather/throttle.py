"""Request size from measured frame cost (WM-M12 decision M4).

One gather request runs inside one DCS frame, so its `bridge_call_ms` is
the stutter it causes. Requests are whole leaf cells while that stays
within `budget_ms`; after `slow_answers` answers in a row over it, each
leaf is asked for as its nine parts one depth deeper (9x fewer points per
request). Back to whole leaves once `fast_answers` answers in a row
project a whole leaf at most `recover_ratio x budget_ms`: the cost per
point times the leaf's point count. The ratio keeps the size from
flipping on every answer near the budget.

Timeouts are not costs (DCS paused or the Hook not deployed) and leave
the state as it is. The interval between requests is a separate setting:
size bounds one stutter, interval bounds how many frames gathering uses.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ThrottleSettings:
    """Provisional tuning values, to be retuned from the P1 probe flight."""

    budget_ms: float = 2.0
    slow_answers: int = 2
    fast_answers: int = 3
    recover_ratio: float = 0.75


@dataclass(frozen=True)
class ThrottleChange:
    deep: bool
    bridge_call_ms: float
    leaf_projection_ms: float


class Throttle:
    def __init__(self, settings: ThrottleSettings) -> None:
        self._settings = settings
        self._deep = False
        self._run = 0

    @property
    def deep(self) -> bool:
        """Ask for leaf parts one depth deeper instead of whole leaves."""
        return self._deep

    def observe(
        self, bridge_call_ms: float, points: int, leaf_points: int
    ) -> ThrottleChange | None:
        """Record one answer to a request of `points` points from a leaf of
        `leaf_points` points. Returns the change when the size switches."""
        if points <= 0:
            return None
        projection = bridge_call_ms / points * leaf_points
        settings = self._settings
        if self._deep:
            counts = projection <= settings.recover_ratio * settings.budget_ms
            needed = settings.fast_answers
        else:
            counts = bridge_call_ms > settings.budget_ms
            needed = settings.slow_answers
        self._run = self._run + 1 if counts else 0
        if self._run < needed:
            return None
        self._deep = not self._deep
        self._run = 0
        return ThrottleChange(self._deep, bridge_call_ms, projection)
