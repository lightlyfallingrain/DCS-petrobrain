"""`mission_memory.mark_geometry` -- `plans/set-mark/plan.md` Stage 4:
`offset_from_mark` (D4), `resolve_snail` (D7, REVISED), and
`point_in_built_region`.

Control-point numbers in this file are computed independently of the
functions under test, via `dcs_coords`'s own lower-level primitives
(`wgs84_to_utm`/`utm_to_wgs84`/`snail_to_dcs` directly) rather than by
re-running `offset_from_mark`/`resolve_snail`'s own output back through
themselves (`world-model/CLAUDE.md`'s own testing rule)."""

from __future__ import annotations

import math

from dcs_coords import dcs_to_wgs84, wgs84_to_dcs
from dcs_coords.mgrs import utm_to_wgs84, wgs84_to_mgrs, wgs84_to_utm
from mission_memory.mark_geometry import (
    offset_from_mark,
    point_in_built_region,
    resolve_snail,
)
from store.models import Region


def _huge_region(theatre: str, centre_x: float, centre_z: float) -> Region:
    return Region(
        name="test",
        theatre=theatre,
        centre_x=centre_x,
        centre_z=centre_z,
        half_extent_x_m=2_000_000.0,
        half_extent_z_m=2_000_000.0,
        built_at="2026-12-11",
    )


def test_point_in_built_region() -> None:
    region = Region(
        name="t",
        theatre="Syria",
        centre_x=0.0,
        centre_z=0.0,
        half_extent_x_m=1000.0,
        half_extent_z_m=1000.0,
        built_at="2026-12-11",
    )
    assert point_in_built_region(500.0, -500.0, region) is True
    assert point_in_built_region(1000.0, 0.0, region) is True
    assert point_in_built_region(1000.1, 0.0, region) is False


def test_offset_from_mark_control_point_due_east() -> None:
    """Independent recomputation: convert the origin to UTM, add the
    offset in UTM metres by hand, convert back -- never re-running
    `offset_from_mark`'s own code path."""
    origin_x, origin_z = 5000.0, 8000.0
    lat, lon = dcs_to_wgs84("Syria", origin_x, origin_z)
    zone = int(wgs84_to_mgrs(lat, lon).split()[0][:-1])
    easting, northing = wgs84_to_utm(lat, lon, zone=zone)
    expected_lat, expected_lon = utm_to_wgs84(
        zone, lat >= 0.0, easting + 10_000.0, northing
    )
    expected_x, expected_z = wgs84_to_dcs("Syria", expected_lat, expected_lon)

    region = _huge_region("Syria", origin_x, origin_z)
    result = offset_from_mark(origin_x, origin_z, 90, 10_000.0, "Syria", region)

    assert result is not None
    got_x, got_z = result
    assert math.isclose(got_x, expected_x, abs_tol=0.5)
    assert math.isclose(got_z, expected_z, abs_tol=0.5)


def test_offset_from_mark_control_point_due_north() -> None:
    origin_x, origin_z = 5000.0, 8000.0
    lat, lon = dcs_to_wgs84("Syria", origin_x, origin_z)
    zone = int(wgs84_to_mgrs(lat, lon).split()[0][:-1])
    easting, northing = wgs84_to_utm(lat, lon, zone=zone)
    expected_lat, expected_lon = utm_to_wgs84(
        zone, lat >= 0.0, easting, northing + 5_000.0
    )
    expected_x, expected_z = wgs84_to_dcs("Syria", expected_lat, expected_lon)

    region = _huge_region("Syria", origin_x, origin_z)
    result = offset_from_mark(origin_x, origin_z, 0, 5_000.0, "Syria", region)

    assert result is not None
    got_x, got_z = result
    assert math.isclose(got_x, expected_x, abs_tol=0.5)
    assert math.isclose(got_z, expected_z, abs_tol=0.5)


def test_offset_from_mark_off_map_returns_none() -> None:
    origin_x, origin_z = 5000.0, 8000.0
    # A tiny region that cannot possibly contain a point 10 km away.
    region = Region(
        name="tiny",
        theatre="Syria",
        centre_x=origin_x,
        centre_z=origin_z,
        half_extent_x_m=100.0,
        half_extent_z_m=100.0,
        built_at="2026-12-11",
    )
    result = offset_from_mark(origin_x, origin_z, 90, 10_000.0, "Syria", region)
    assert result is None


def test_offset_from_mark_unregistered_theatre_returns_none_not_raise() -> None:
    region = _huge_region("Nowhere", 0.0, 0.0)
    assert offset_from_mark(0.0, 0.0, 90, 1000.0, "Nowhere", region) is None


def test_resolve_snail_round_trips_its_own_cell_centre() -> None:
    """A known position's own snail reference, fed back in, must resolve
    to that same cell centre (`dcs_coords.snail`'s own control-point
    coverage already proves the conversion itself; this proves
    `resolve_snail`'s zone/band enumeration does not perturb it when
    ownship sits in the same zone the reference names)."""
    from dcs_coords.snail import dcs_to_snail, snail_to_dcs

    ownship_x, ownship_z = 5000.0, 8000.0
    ref = dcs_to_snail("Syria", ownship_x, ownship_z, depth=3)
    _zone_band, square, digits = ref.split()
    letter1, letter2 = square[0], square[1]
    expected_x, expected_z = snail_to_dcs("Syria", ref)

    region = _huge_region("Syria", ownship_x, ownship_z)
    result = resolve_snail(
        "Syria", letter1, letter2, digits, ownship_x, ownship_z, region
    )

    assert result == (expected_x, expected_z)


def test_resolve_snail_caucasus_cross_zone_case() -> None:
    """Amendment 1's own worked example: ownship sits in the Caucasus's
    zone 37 (near Kobuleti), the square it names is only a valid column
    letter in zone 38 (near Kutaisi) -- `resolve_snail` must still find
    it, even though it is not ownship's own zone."""
    ownship_lat, ownship_lon = 42.0, 40.5  # zone 37
    ownship_x, ownship_z = wgs84_to_dcs("Caucasus", ownship_lat, ownship_lon)

    target_lat, target_lon = 42.0, 44.0  # zone 38
    target_x, target_z = wgs84_to_dcs("Caucasus", target_lat, target_lon)

    from dcs_coords.snail import dcs_to_snail, snail_to_dcs

    ref = dcs_to_snail("Caucasus", target_x, target_z, depth=3)
    zone_band, square, digits = ref.split()
    assert zone_band.startswith("38"), "fixture must land in zone 38"
    letter1, letter2 = square[0], square[1]
    expected_x, expected_z = snail_to_dcs("Caucasus", ref)

    region = _huge_region("Caucasus", target_x, target_z)
    result = resolve_snail(
        "Caucasus", letter1, letter2, digits, ownship_x, ownship_z, region
    )

    assert result == (expected_x, expected_z)


def test_resolve_snail_afghanistan_cross_band_case_south_to_north() -> None:
    """Required Fix 1 (`plans/set-mark/review.md`): Afghanistan genuinely
    spans two MGRS bands (R, 24-32N; S, 32-40N), split around 32 degrees
    N. Ownship sits south of the boundary (band R) naming a square north
    of it (band S) -- `resolve_snail` must still find it, even though it
    is not ownship's own band."""
    ownship_lat, ownship_lon = 30.0, 65.0  # band R
    ownship_x, ownship_z = wgs84_to_dcs("Afghanistan", ownship_lat, ownship_lon)

    target_lat, target_lon = 34.0, 65.0  # band S
    target_x, target_z = wgs84_to_dcs("Afghanistan", target_lat, target_lon)

    from dcs_coords.snail import dcs_to_snail, snail_to_dcs

    ref = dcs_to_snail("Afghanistan", target_x, target_z, depth=3)
    zone_band, square, digits = ref.split()
    assert zone_band.endswith("S"), "fixture must land in band S"
    letter1, letter2 = square[0], square[1]
    expected_x, expected_z = snail_to_dcs("Afghanistan", ref)

    region = _huge_region(
        "Afghanistan", (ownship_x + target_x) / 2, (ownship_z + target_z) / 2
    )
    result = resolve_snail(
        "Afghanistan", letter1, letter2, digits, ownship_x, ownship_z, region
    )

    assert result == (expected_x, expected_z)


def test_resolve_snail_afghanistan_cross_band_case_north_to_south() -> None:
    """The reverse direction of the case above: ownship sits north of the
    32-degree-N boundary (band S) naming a square south of it (band R)."""
    ownship_lat, ownship_lon = 34.0, 65.0  # band S
    ownship_x, ownship_z = wgs84_to_dcs("Afghanistan", ownship_lat, ownship_lon)

    target_lat, target_lon = 30.0, 65.0  # band R
    target_x, target_z = wgs84_to_dcs("Afghanistan", target_lat, target_lon)

    from dcs_coords.snail import dcs_to_snail, snail_to_dcs

    ref = dcs_to_snail("Afghanistan", target_x, target_z, depth=3)
    zone_band, square, digits = ref.split()
    assert zone_band.endswith("R"), "fixture must land in band R"
    letter1, letter2 = square[0], square[1]
    expected_x, expected_z = snail_to_dcs("Afghanistan", ref)

    region = _huge_region(
        "Afghanistan", (ownship_x + target_x) / 2, (ownship_z + target_z) / 2
    )
    result = resolve_snail(
        "Afghanistan", letter1, letter2, digits, ownship_x, ownship_z, region
    )

    assert result == (expected_x, expected_z)


def test_resolve_snail_kola_duplicate_zone_case_nearest_ownship_wins() -> None:
    """D6's own finding: Kola's zones 32/38 share both the column-group
    and row-letter parity, so the same letters+digits can be a genuine
    in-bounds candidate in both. `resolve_snail` must pick the one
    nearest ownship, not an arbitrary one."""
    from dcs_coords.snail import snail_to_dcs

    zone32_x, zone32_z = snail_to_dcs("Kola", "32T MM 5-1-6")
    zone38_x, zone38_z = snail_to_dcs("Kola", "38T MM 5-1-6")

    # Ownship sits essentially on top of the zone-32 candidate.
    ownship_x, ownship_z = zone32_x + 10.0, zone32_z + 10.0

    region = Region(
        name="huge",
        theatre="Kola",
        centre_x=(zone32_x + zone38_x) / 2,
        centre_z=(zone32_z + zone38_z) / 2,
        half_extent_x_m=3_000_000.0,
        half_extent_z_m=3_000_000.0,
        built_at="2026-12-11",
    )

    result = resolve_snail("Kola", "M", "M", "5-1-6", ownship_x, ownship_z, region)
    assert result == (zone32_x, zone32_z)


def test_resolve_snail_not_on_map_returns_none() -> None:
    ownship_x, ownship_z = 5000.0, 8000.0
    tiny_region = Region(
        name="tiny",
        theatre="Syria",
        centre_x=ownship_x,
        centre_z=ownship_z,
        half_extent_x_m=10.0,
        half_extent_z_m=10.0,
        built_at="2026-12-11",
    )
    result = resolve_snail(
        "Syria", "C", "U", "5-1-6", ownship_x, ownship_z, tiny_region
    )
    assert result is None


def test_resolve_snail_unknown_theatre_returns_none() -> None:
    region = _huge_region("Nowhere", 0.0, 0.0)
    assert resolve_snail("Nowhere", "C", "U", "5-1-6", 0.0, 0.0, region) is None
