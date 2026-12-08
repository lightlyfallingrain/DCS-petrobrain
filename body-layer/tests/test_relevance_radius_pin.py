"""Cross-subproject drift check for mission-interpreter's `filter.
relevance.PLAYER_BUBBLE_RADIUS_M` copy (`plans/mi-brief-prose/plan.md`
Stage 3, U2).

`filter.relevance.PLAYER_BUBBLE_RADIUS_M` is a hand-copied literal of
this module's own `perception.association.PLAYER_BUBBLE_RADIUS_M`
(module independence -- mission-interpreter does not import body-layer).
Mirrors `test_object_model_type_prior_pin.py`'s own precedent for the
`op_class` table: **one anchor value**, asserted independently on both
sides against the same externally-fixed literal below, so a future
change to either side's own constant that isn't mirrored in the other
fails *that side's own* test, not silently. Keep the literal identical
to mission-interpreter's `tests/test_filter_relevance.py::
test_player_bubble_radius_m_pinned_against_body_layer`.
"""

from __future__ import annotations

from perception.association import PLAYER_BUBBLE_RADIUS_M

#: Must stay identical to mission-interpreter's own copied literal.
_PINNED_PLAYER_BUBBLE_RADIUS_M = 10_000.0


def test_player_bubble_radius_m_matches_the_pinned_literal() -> None:
    assert PLAYER_BUBBLE_RADIUS_M == _PINNED_PLAYER_BUBBLE_RADIUS_M
