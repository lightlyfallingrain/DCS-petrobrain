"""`coords.snail_cell_outline` against the shared library's own centre
(BL-B12; DCS World video game add-on)."""

from __future__ import annotations

import math

import pytest

from coords import snail_cell_outline, snail_to_position


@pytest.mark.parametrize(
    "ref", ["37S CU 5", "37S CU 5-8", "37S CU 5-8-2", "37S CU 5-8-2-9"]
)
def test_outline_is_a_square_around_the_cell_centre(ref: str) -> None:
    outline = snail_cell_outline("Syria", ref)
    assert len(outline) == 4
    cx = sum(p[0] for p in outline) / 4
    cz = sum(p[1] for p in outline) / 4
    centre = snail_to_position("Syria", ref)
    depth = len(ref.split()[2].split("-"))
    side = 100_000 / 3**depth
    assert math.hypot(cx - centre[0], cz - centre[1]) < max(2.0, side * 0.01)
    for a, b in zip(outline, outline[1:] + outline[:1], strict=True):
        assert math.isclose(math.hypot(a[0] - b[0], a[1] - b[1]), side, rel_tol=0.02)


def test_malformed_reference_raises() -> None:
    with pytest.raises(ValueError):
        snail_cell_outline("Syria", "CU 5")
    with pytest.raises(ValueError):
        snail_cell_outline("Syria", "37S CU 5-x")
