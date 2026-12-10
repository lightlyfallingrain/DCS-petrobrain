"""`dcs_coords.mgrs.wgs84_to_mgrs` against independently known grid
references (not against itself), plus `mgrs_to_wgs84`/`wgs84_to_utm`/
`utm_to_wgs84` round-trips. `world-model/tests/test_mgrs.py` keeps the one
test that depends on world-model's `query.describe`/`store.writer`."""

import pytest

from dcs_coords.mgrs import mgrs_to_wgs84, utm_to_wgs84, wgs84_to_mgrs, wgs84_to_utm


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


# (name, lat, lon) -- every theatre's registered tmerc origin (`lat_0=0`,
# `central_meridian`), plus the 36/37 zone boundary and the Syria band S/T
# boundary (B135-adjacent: these are exactly the inputs a chart fit near a
# zone seam needs `mgrs_to_wgs84`/`wgs84_to_utm` to round-trip correctly),
# and Kola's Norway exception (zone 32 override, `_utm_zone`).
_ROUND_TRIP_POINTS = [
    ("syria_origin", 0.0, 39.0),
    ("afghanistan_origin", 0.0, 63.0),
    ("caucasus_origin", 0.0, 33.0),
    ("kola_origin", 0.0, 21.0),
    ("zone_36_37_boundary", 35.0, 36.0),
    ("syria_band_s_t_boundary", 40.0, 37.5),
    ("kola_norway_exception", 60.0, 5.0),
]


@pytest.mark.parametrize(
    ("name", "lat", "lon"), _ROUND_TRIP_POINTS, ids=[p[0] for p in _ROUND_TRIP_POINTS]
)
def test_mgrs_round_trip(name: str, lat: float, lon: float) -> None:
    ref = wgs84_to_mgrs(lat, lon, digits=5)
    got_lat, got_lon = mgrs_to_wgs84(ref)
    # digits=5 is 1m precision; allow a small margin for the truncation
    # wgs84_to_mgrs applies (floor to the grid cell, not round).
    assert got_lat == pytest.approx(lat, abs=2e-5)
    assert got_lon == pytest.approx(lon, abs=2e-5)


@pytest.mark.parametrize(
    "ref",
    [
        "",
        "bad",
        "99Z ZZ 00000 00000",
        "37S BV 123 4567",
        "37S BV 51234",  # missing northing
        "37S IJ 51234 33456",  # I is never a valid column/row letter
    ],
)
def test_mgrs_to_wgs84_malformed_raises(ref: str) -> None:
    with pytest.raises(ValueError):
        mgrs_to_wgs84(ref)


def test_utm_round_trip_forced_zone() -> None:
    """`syria-32m.json`'s chart prints both zone 36 and zone 37 grids near
    the boundary (`plans/hq-chart-layers/plan.md`), so the fit needs a UTM
    conversion that can be forced to a specific zone rather than the one
    `lon` alone would select."""
    lat, lon = 36.0, 36.4  # just west of the 36/37 boundary
    e36, n36 = wgs84_to_utm(lat, lon, zone=36)
    e37, n37 = wgs84_to_utm(lat, lon, zone=37)
    assert (e36, n36) != (e37, n37)

    got_lat36, got_lon36 = utm_to_wgs84(36, True, e36, n36)
    assert got_lat36 == pytest.approx(lat, abs=1e-6)
    assert got_lon36 == pytest.approx(lon, abs=1e-6)

    got_lat37, got_lon37 = utm_to_wgs84(37, True, e37, n37)
    assert got_lat37 == pytest.approx(lat, abs=1e-6)
    assert got_lon37 == pytest.approx(lon, abs=1e-6)


def test_utm_default_zone_matches_natural_zone() -> None:
    lat, lon = 36.2021, 37.1343  # Syria, naturally zone 37
    e, n = wgs84_to_utm(lat, lon)
    e_forced, n_forced = wgs84_to_utm(lat, lon, zone=37)
    assert e == pytest.approx(e_forced, abs=1e-6)
    assert n == pytest.approx(n_forced, abs=1e-6)
