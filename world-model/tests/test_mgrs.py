"""`coordinates.mgrs.wgs84_to_mgrs` against independently known grid
references (not against itself), plus `describe_position`'s `mgrs` field."""

import math
from pathlib import Path

import pytest

from coordinates import dcs_to_wgs84
from coordinates.mgrs import mgrs_to_wgs84, wgs84_to_mgrs
from query.describe import describe_position
from store.writer import open_for_build


def _meters_apart(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Flat-earth approximation, good enough at the sub-metre scale these
    round-trip tests check -- not a replacement for a geodesic library,
    just a test assertion."""
    dlat_m = (lat2 - lat1) * 111_320.0
    dlon_m = (lon2 - lon1) * 111_320.0 * math.cos(math.radians((lat1 + lat2) / 2.0))
    return math.hypot(dlat_m, dlon_m)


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


@pytest.mark.parametrize(
    ("lat", "lon"),
    [
        (0.0, 0.0),
        (38.8977, -77.0365),
        (-33.8568, 151.2153),
        (36.2021, 37.1343),
        (60.0, 5.0),
    ],
)
def test_mgrs_round_trip_within_a_metre(lat: float, lon: float) -> None:
    # `mgrs_to_wgs84` is the inverse of `wgs84_to_mgrs` -- round-trip
    # against this module's existing control points (the same ones
    # `wgs84_to_mgrs` is itself tested against above), not against
    # itself.
    full = wgs84_to_mgrs(lat, lon)
    round_tripped_lat, round_tripped_lon = mgrs_to_wgs84(full)
    assert _meters_apart(lat, lon, round_tripped_lat, round_tripped_lon) < 1.0


def test_mgrs_to_wgs84_accepts_shorter_digit_counts() -> None:
    full = wgs84_to_mgrs(36.2021, 37.1343, digits=5)
    short = wgs84_to_mgrs(36.2021, 37.1343, digits=3)
    lat_full, lon_full = mgrs_to_wgs84(full)
    lat_short, lon_short = mgrs_to_wgs84(short)
    # 3-digit precision is 100 m; the two should agree to within that.
    assert _meters_apart(lat_full, lon_full, lat_short, lon_short) < 150.0


@pytest.mark.parametrize(
    "bad",
    [
        "not an mgrs string",
        "37S BV 51234",  # missing northing
        "99Z BV 51234 33456",  # zone/band out of range
        "37S IJ 51234 33456",  # 'I' is never a valid column/row letter
        "37S BV 5123 334567",  # mismatched digit counts
    ],
)
def test_mgrs_to_wgs84_rejects_malformed_input(bad: str) -> None:
    with pytest.raises(ValueError):
        mgrs_to_wgs84(bad)


def test_describe_position_carries_mgrs(tmp_path: Path) -> None:
    conn = open_for_build(tmp_path / "mgrs_fixture.sqlite")
    try:
        result = describe_position(conn, "Syria", 76278.4, 112793.1)
        lat, lon = dcs_to_wgs84("Syria", 76278.4, 112793.1)
        assert result.mgrs == wgs84_to_mgrs(lat, lon)
    finally:
        conn.close()
