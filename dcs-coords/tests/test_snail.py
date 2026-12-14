"""Snail grid references (user, 2026-12-11), checked against the user's own
worked example and the spiral layout, not against the code itself."""

import pytest

from dcs_coords import dcs_to_wgs84
from dcs_coords.mgrs import wgs84_to_mgrs
from dcs_coords.snail import (
    mgrs_to_snail,
    snail_centre_offset,
    snail_digits,
    snail_to_dcs,
    snail_to_mgrs,
)


def test_users_worked_example() -> None:
    # User: '"37S CU 5-8-2" ... is approximately MGRS 37S CU 72728 21106'.
    assert mgrs_to_snail("37S CU 72728 21106", 3) == "37S CU 5-8-2"


def test_spiral_layout_at_level_one() -> None:
    # 1 2 3 / 8 9 4 / 7 6 5, 1 top left, 9 centre, origin south-west.
    third = 100_000 / 3
    expected = {
        (0, 2): 1, (1, 2): 2, (2, 2): 3,
        (0, 1): 8, (1, 1): 9, (2, 1): 4,
        (0, 0): 7, (1, 0): 6, (2, 0): 5,
    }  # fmt: skip
    for (col, row), digit in expected.items():
        east = (col + 0.5) * third
        north = (row + 0.5) * third
        assert snail_digits(east, north, 1) == [digit]


def test_centre_of_example_cell() -> None:
    # 5 -> east 66.7-100 km, north 0-33.3; 8 -> west-middle of that;
    # 2 -> top-middle of that: east 70.4-74.1 km, north 18.5-22.2 km.
    east, north = snail_centre_offset([5, 8, 2])
    assert east == pytest.approx(72_222.2, abs=0.1)
    assert north == pytest.approx(20_370.4, abs=0.1)


def test_snail_to_mgrs_is_cell_centre() -> None:
    assert snail_to_mgrs("37S CU 5-8-2") == "37S CU 72222 20370"
    assert snail_to_mgrs("37s cu 9") == "37S CU 50000 50000"


def test_round_trip_through_depth_six_within_cell() -> None:
    ref = mgrs_to_snail("37S CU 12345 67890", 6)
    back = snail_to_mgrs(ref)
    east, north = int(back.split()[2]), int(back.split()[3])
    # Depth 6 cell is 137 m; its centre is within half a cell diagonal.
    assert abs(east - 12345) <= 69 and abs(north - 67890) <= 69


def test_dcs_round_trip_on_a_real_theatre() -> None:
    x, z = 12_000.0, -34_000.0
    ref = mgrs_to_snail(wgs84_to_mgrs(*dcs_to_wgs84("Syria", x, z)), 6)
    x2, z2 = snail_to_dcs("Syria", ref)
    assert abs(x2 - x) < 100 and abs(z2 - z) < 100


@pytest.mark.parametrize(
    "bad", ["", "CU 5-8-2", "37S CU", "37S CU 0-1", "37S CU 5--8", "37S CU 5-8-x"]
)
def test_malformed_snail_refused(bad: str) -> None:
    with pytest.raises(ValueError):
        snail_to_mgrs(bad)


def test_depth_bounds() -> None:
    with pytest.raises(ValueError):
        snail_digits(1.0, 1.0, 0)
    with pytest.raises(ValueError):
        snail_digits(1.0, 1.0, 11)


def test_far_edge_numbers_into_edge_cell() -> None:
    assert snail_digits(100_000.0, 100_000.0, 1) == [3]
