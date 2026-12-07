"""`coordinates.mgrs.wgs84_to_mgrs` against independently known grid
references (not against itself), plus `describe_position`'s `mgrs` field."""

from pathlib import Path

import pytest

from coordinates import dcs_to_wgs84
from coordinates.mgrs import wgs84_to_mgrs
from query.describe import describe_position
from store.writer import open_for_build


def test_equator_prime_meridian_reference() -> None:
    # The textbook MGRS origin case: lat 0, lon 0.
    assert wgs84_to_mgrs(0.0, 0.0) == "31N AA 66021 00000"


def test_washington_reference() -> None:
    # White House, published as 18S UJ 23394 07395 (zone/band, the even-zone
    # row offset and the column set are what this pins).
    assert wgs84_to_mgrs(38.8977, -77.0365) == "18S UJ 23394 07395"


def test_southern_hemisphere_square_letters() -> None:
    # Sydney Opera House lies in 56H LH.
    assert wgs84_to_mgrs(-33.8568, 151.2153).startswith("56H LH ")


def test_syria_zone_37_and_precision() -> None:
    full = wgs84_to_mgrs(36.2021, 37.1343)
    assert full.startswith("37S ")
    assert wgs84_to_mgrs(36.2021, 37.1343, digits=3) == (
        full[:7] + full[7:10] + " " + full[13:16]
    )


def test_norway_zone_exception() -> None:
    assert wgs84_to_mgrs(60.0, 5.0).startswith("32V ")


@pytest.mark.parametrize(
    ("lat", "lon"), [(85.0, 0.0), (-81.0, 0.0), (float("nan"), 0.0)]
)
def test_out_of_range_raises(lat: float, lon: float) -> None:
    with pytest.raises(ValueError):
        wgs84_to_mgrs(lat, lon)


def test_describe_position_carries_mgrs(tmp_path: Path) -> None:
    conn = open_for_build(tmp_path / "mgrs_fixture.sqlite")
    try:
        result = describe_position(conn, "Syria", 76278.4, 112793.1)
        lat, lon = dcs_to_wgs84("Syria", 76278.4, 112793.1)
        assert result.mgrs == wgs84_to_mgrs(lat, lon)
    finally:
        conn.close()
