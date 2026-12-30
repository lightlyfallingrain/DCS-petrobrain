"""`mission_memory.mark_geometry` -- `offset_from_mark`, `resolve_snail`
and `point_in_built_region`.

Control-point numbers in this file are computed independently of the
functions under test, via `dcs_coords`'s own lower-level primitives
(`wgs84_to_utm`/`utm_to_wgs84`/`snail_to_dcs` directly) rather than by
re-running `offset_from_mark`/`resolve_snail`'s own output back through
themselves (`world-model/CLAUDE.md`'s own testing rule)."""

from __future__ import annotations

import math

import pytest
from build.region import REGIONS

from dcs_coords import dcs_to_wgs84, wgs84_to_dcs
from dcs_coords.mgrs import utm_to_wgs84, wgs84_to_mgrs, wgs84_to_utm
from mission_memory.mark_geometry import (
    offset_from_mark,
    point_in_built_region,
    region_zones_and_bands,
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


def test_point_in_built_region_rejects_nan_and_inf() -> None:
    """Pin that `nan`/`inf` are rejected by this comparison directly,
    independent of whether `offset_from_mark`'s own explicit
    `math.isfinite` guards also catch them first."""
    region = Region(
        name="t",
        theatre="Syria",
        centre_x=0.0,
        centre_z=0.0,
        half_extent_x_m=1000.0,
        half_extent_z_m=1000.0,
        built_at="2026-12-11",
    )
    assert point_in_built_region(math.nan, 0.0, region) is False
    assert point_in_built_region(0.0, math.nan, region) is False
    assert point_in_built_region(math.inf, 0.0, region) is False
    assert point_in_built_region(-math.inf, 0.0, region) is False


def test_offset_from_mark_nan_distance_returns_none_not_raise() -> None:
    region = _huge_region("Syria", 5000.0, 8000.0)
    assert offset_from_mark(5000.0, 8000.0, 45.0, math.nan, "Syria", region) is None


def test_offset_from_mark_inf_distance_returns_none_not_raise() -> None:
    region = _huge_region("Syria", 5000.0, 8000.0)
    assert offset_from_mark(5000.0, 8000.0, 45.0, math.inf, "Syria", region) is None


def test_offset_from_mark_at_voice_ceiling_stays_finite() -> None:
    """`distance_m` at the voice grammar's own real ceiling
    (`MARK_MAX_DISTANCE_M = 1_000_000`, `audio-adapter/src/
    rule_patterns.py`) -- confirms the ceiling itself produces a normal,
    finite result rather than a UTM/MGRS edge case."""
    region = _huge_region("Syria", 5000.0, 8000.0)
    result = offset_from_mark(5000.0, 8000.0, 45.0, 1_000_000.0, "Syria", region)
    assert result is not None
    x, z = result
    assert math.isfinite(x) and math.isfinite(z)


def test_offset_from_mark_far_over_the_ceiling_returns_none_not_raise() -> None:
    """Far past any value the voice grammar or `mark.from_mark`'s own
    `ActionParam` ceiling can ever hand this function -- confirms the
    `math.isfinite` guards are what reject it (`utm_to_wgs84` degrades to
    `(inf, inf)` here rather than raising)."""
    region = _huge_region("Syria", 5000.0, 8000.0)
    result = offset_from_mark(5000.0, 8000.0, 45.0, 1e300, "Syria", region)
    assert result is None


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
    """Worked example: ownship sits in the Caucasus's zone 37 (near
    Kobuleti), the square it names is only a valid column letter in zone
    38 (near Kutaisi) -- `resolve_snail` must still find it, even though
    it is not ownship's own zone."""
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
    """Afghanistan genuinely spans two MGRS bands (R, 24-32N; S, 32-40N),
    split around 32 degrees N. Ownship sits south of the boundary (band R)
    naming a square north of it (band S) -- `resolve_snail` must still
    find it, even though it is not ownship's own band.

    The 30.0/38.0 pairing is wide enough to catch the mutation (removing
    `"R"` from Afghanistan's region bands): at a closer pairing such
    as 30.0/34.0 (~445 km apart), `mgrs_to_wgs84`'s own northing-cycle
    heuristic (`dcs_coords/mgrs.py`) picks the right 2,000 km cycle anyway
    from ownship's own band alone. Confirmed directly: dropping the table
    entry resolves ~2,000 km off the real target, failing this test's own
    `assert result == (expected_x, expected_z)`."""
    ownship_lat, ownship_lon = 30.0, 65.0  # band R
    ownship_x, ownship_z = wgs84_to_dcs("Afghanistan", ownship_lat, ownship_lon)

    target_lat, target_lon = 38.0, 65.0  # band S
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
    32-degree-N boundary (band S) naming a square south of it (band R).

    **Review-fix round 3**: the original 34.0/30.0 pairing also left this
    test passing under the same mutation (dropping Afghanistan's
    region bands) -- trying only ownship's own band (S) for a
    target actually in band R still landed on the same cell by the same
    cycle-heuristic coincidence. This direction needed a target latitude
    far enough past Afghanistan's own real southern extent (29.7358) to
    open a wide enough gap from band S's own cycle-approximation latitude
    (36 degrees N, the band's midpoint) to force the wrong cycle --
    `theatre="Afghanistan"` only selects the projection fit used, which
    stays valid well outside the theatre's real built extent, same as
    Syria's own north-to-south fix above; a region sized tightly around
    the real target (not ownship's wide 2,000 km-radius region) excludes
    the resulting far-off wrong-cycle candidate by bounds. Confirmed
    directly: dropping the table entry now resolves to `None` (no
    in-bounds candidate at all) instead of the real target, restored and
    re-run clean afterward."""
    ownship_lat, ownship_lon = 38.4958, 65.0  # band S
    ownship_x, ownship_z = wgs84_to_dcs("Afghanistan", ownship_lat, ownship_lon)

    target_lat, target_lon = 24.5, 65.0  # band R
    target_x, target_z = wgs84_to_dcs("Afghanistan", target_lat, target_lon)

    from dcs_coords.snail import dcs_to_snail, snail_to_dcs

    ref = dcs_to_snail("Afghanistan", target_x, target_z, depth=3)
    zone_band, square, digits = ref.split()
    assert zone_band.endswith("R"), "fixture must land in band R"
    letter1, letter2 = square[0], square[1]
    expected_x, expected_z = snail_to_dcs("Afghanistan", ref)

    region = Region(
        name="tight",
        theatre="Afghanistan",
        centre_x=target_x,
        centre_z=target_z,
        half_extent_x_m=100_000.0,
        half_extent_z_m=100_000.0,
        built_at="2026-12-11",
    )
    result = resolve_snail(
        "Afghanistan", letter1, letter2, digits, ownship_x, ownship_z, region
    )

    assert result == (expected_x, expected_z)


def test_resolve_snail_syria_cross_band_case_south_to_north() -> None:
    """Syria genuinely spans the same two MGRS bands as Afghanistan (R,
    24-32N; S, 32-40N), split around 32 degrees N (lat 31.194762-
    37.999037). Ownship sits south of the boundary (band R) naming a
    square north of it (band S) -- `resolve_snail` must still find it.

    The two latitudes are deliberately near Syria's own registered
    extremes: a ~6.6-degree separation is what actually makes
    `mgrs_to_wgs84`'s own northing-cycle-selection heuristic
    (`dcs_coords/mgrs.py`, `mgrs_to_wgs84`) pick the wrong 2,000 km cycle
    once ownship's own real band is tried alone -- confirmed directly:
    dropping Syria's region bands makes this assertion fail
    (resolves ~2,000 km off, matching the wrong cycle). A pair only
    ~445 km apart is too close together to trigger that heuristic's
    failure mode at all."""
    ownship_lat, ownship_lon = 31.3, 36.5  # band R
    ownship_x, ownship_z = wgs84_to_dcs("Syria", ownship_lat, ownship_lon)

    target_lat, target_lon = 37.9, 36.5  # band S
    target_x, target_z = wgs84_to_dcs("Syria", target_lat, target_lon)

    from dcs_coords.snail import dcs_to_snail, snail_to_dcs

    ref = dcs_to_snail("Syria", target_x, target_z, depth=3)
    zone_band, square, digits = ref.split()
    assert zone_band.endswith("S"), "fixture must land in band S"
    letter1, letter2 = square[0], square[1]
    expected_x, expected_z = snail_to_dcs("Syria", ref)

    region = _huge_region(
        "Syria", (ownship_x + target_x) / 2, (ownship_z + target_z) / 2
    )
    result = resolve_snail(
        "Syria", letter1, letter2, digits, ownship_x, ownship_z, region
    )

    assert result == (expected_x, expected_z)


def test_resolve_snail_syria_cross_band_case_north_to_south() -> None:
    """The reverse direction of the case above: ownship sits north of the
    32-degree-N boundary (band S) naming a square south of it (band R).

    Band S's own cycle-approximation latitude (36 degrees N, the band's
    own midpoint) sits close enough to any point still inside Syria's
    real southern extent that pairing it with a close-by southern target
    would not actually break `mgrs_to_wgs84`'s northing-cycle heuristic
    in this direction -- confirmed by direct computation. The target here
    (24.5N) sits far enough past Syria's own real southern edge to put
    enough latitude between it and that 36-degree midpoint to make the
    heuristic resolve a whole wrong 2,000 km cycle once the table entry
    is removed (`theatre="Syria"` only selects the projection fit used,
    which is valid well outside the theatre's real built extent; the
    test's own region already stands in for any real bounds check).

    That same wide separation puts the wrong-cycle candidate exactly one
    2,000 km MGRS row-letter cycle away from the real one -- close enough
    to ownship, at this pairing, that the *other* disambiguation rule
    (nearest-candidate-to-ownship, the Kola case) would wrongly prefer it
    over the real target even with the table entry present, the same way
    two genuinely-reachable Kola candidates are told apart. So this
    fixture uses a region sized tightly around the real target instead
    of ownship's own huge 2,000 km-radius region above -- excluding the
    2,000 km-distant wrong-cycle candidate by bounds rather than relying
    on proximity to pick it out, confirmed directly: dropping Syria's
    region bands then makes this resolve to `None` (no
    in-bounds candidate at all) instead of the real target."""
    ownship_lat, ownship_lon = 37.9, 36.5  # band S
    ownship_x, ownship_z = wgs84_to_dcs("Syria", ownship_lat, ownship_lon)

    target_lat, target_lon = 24.5, 36.5  # band R
    target_x, target_z = wgs84_to_dcs("Syria", target_lat, target_lon)

    from dcs_coords.snail import dcs_to_snail, snail_to_dcs

    ref = dcs_to_snail("Syria", target_x, target_z, depth=3)
    zone_band, square, digits = ref.split()
    assert zone_band.endswith("R"), "fixture must land in band R"
    letter1, letter2 = square[0], square[1]
    expected_x, expected_z = snail_to_dcs("Syria", ref)

    region = Region(
        name="tight",
        theatre="Syria",
        centre_x=target_x,
        centre_z=target_z,
        half_extent_x_m=100_000.0,
        half_extent_z_m=100_000.0,
        built_at="2026-12-11",
    )
    result = resolve_snail(
        "Syria", letter1, letter2, digits, ownship_x, ownship_z, region
    )

    assert result == (expected_x, expected_z)


def test_resolve_snail_kola_duplicate_zone_case_nearest_ownship_wins() -> None:
    """Kola's zones 32/38 share both the column-group and row-letter
    parity, so the same letters+digits can be a genuine in-bounds
    candidate in both. `resolve_snail` must pick the one nearest ownship,
    not an arbitrary one."""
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


@pytest.mark.parametrize(
    ("theatre", "zones", "bands"),
    [
        ("Syria", (36, 37), ("R", "S")),
        ("Afghanistan", (41, 42, 43), ("R", "S")),
        ("Caucasus", (37, 38), ("T",)),
        ("Kola", (32, 33, 34, 35, 36, 37, 38), ("W",)),
    ],
)
def test_region_zones_and_bands_match_the_published_theatre_extents(
    theatre: str, zones: tuple[int, ...], bands: tuple[str, ...]
) -> None:
    """Derived from the region (WM-M17) where they were tabled from each
    theatre's published bounding box; the same for all four."""
    d = REGIONS[f"{theatre.lower()}-full"]
    region = Region(
        d.name,
        d.theatre,
        d.centre_x,
        d.centre_z,
        d.half_extent_x_m,
        d.half_extent_z_m,
        "2026-12-30",
    )
    assert region_zones_and_bands(theatre, region) == (zones, bands)
