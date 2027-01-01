"""Tests for `perception.cockpit_mask` -- the pure mechanism (interpolation,
rear cutoff, symmetric mirroring) behind the naked-eye channel's body-frame
occlusion gate.

Deliberately built entirely against a small hand-authored synthetic mask,
never against `COCKPIT_MASKS`'s shipped values -- mechanism and
calibration are separate: this file must still pass unchanged once the
shipped mask's placeholder numbers are replaced with real derived angles.
"""

from __future__ import annotations

import pytest

from perception.cockpit_mask import (
    COCKPIT_MASKS,
    STATION_CO_PILOT,
    STATION_PILOT,
    OcclusionMask,
    is_visible,
)

# Round, easy-to-reason-about synthetic mask: 30 deg allowed straight ahead,
# tapering linearly to 10 deg at 90 deg (abeam), then a rear cutoff at 120.
_TEST_MASK = OcclusionMask(
    breakpoints=(
        (0.0, 30.0),
        (90.0, 10.0),
        (120.0, 0.0),
    ),
    rear_cutoff_deg=120.0,
)

_TOP_MASK = OcclusionMask(
    breakpoints=((0.0, 30.0), (90.0, 10.0)),
    rear_cutoff_deg=120.0,
    top_breakpoints=((0.0, 60.0), (90.0, -10.0)),
)


def test_max_depression_at_breakpoint_returns_exact_value() -> None:
    assert _TEST_MASK.max_depression_deg(0.0) == pytest.approx(30.0)
    assert _TEST_MASK.max_depression_deg(90.0) == pytest.approx(10.0)


def test_max_depression_interpolates_linearly_between_breakpoints() -> None:
    # Halfway between (0, 30) and (90, 10) -> 20.
    assert _TEST_MASK.max_depression_deg(45.0) == pytest.approx(20.0)


def test_max_depression_none_at_and_beyond_rear_cutoff() -> None:
    assert _TEST_MASK.max_depression_deg(120.0) is None
    assert _TEST_MASK.max_depression_deg(170.0) is None


def test_is_visible_nose_contact_within_allowed_depression() -> None:
    # Dead ahead (azimuth 0), 20 deg below boresight -- under the 30 deg
    # allowed straight ahead.
    assert is_visible(_TEST_MASK, azimuth_deg=0.0, elevation_deg=-20.0) is True


def test_is_visible_nose_contact_beyond_allowed_depression_is_rejected() -> None:
    assert is_visible(_TEST_MASK, azimuth_deg=0.0, elevation_deg=-35.0) is False


def test_is_visible_abeam_contact_rejected_at_a_depression_the_nose_allows() -> None:
    # Same 20 deg depression as the nose test above, but out at 90 deg
    # (abeam), where the mask only allows 10 -- exercises the whole point
    # of a depression-per-azimuth table over a flat azimuth cone.
    assert is_visible(_TEST_MASK, azimuth_deg=90.0, elevation_deg=-20.0) is False


def test_is_visible_rear_contact_blocked_even_above_boresight() -> None:
    # Rear cutoff blocks everything back there, including something above
    # the horizon -- there is no "upward exception" to the rear cutoff.
    assert is_visible(_TEST_MASK, azimuth_deg=150.0, elevation_deg=30.0) is False


def test_is_visible_above_boresight_always_passes_depression_check() -> None:
    # A mask with no top edge lets above-boresight contacts through: an
    # above-boresight contact (negative depression) trivially clears
    # any positive max_depression_deg, as long as azimuth is admissible.
    assert is_visible(_TEST_MASK, azimuth_deg=45.0, elevation_deg=60.0) is True


def test_max_elevation_none_without_top_edge() -> None:
    assert _TEST_MASK.max_elevation_deg(45.0) is None


def test_max_elevation_interpolates_and_holds_flat() -> None:
    assert _TOP_MASK.max_elevation_deg(0.0) == pytest.approx(60.0)
    assert _TOP_MASK.max_elevation_deg(45.0) == pytest.approx(25.0)
    assert _TOP_MASK.max_elevation_deg(90.0) == pytest.approx(-10.0)
    assert _TOP_MASK.max_elevation_deg(110.0) == pytest.approx(-10.0)


def test_is_visible_rejects_above_top_edge() -> None:
    assert is_visible(_TOP_MASK, azimuth_deg=45.0, elevation_deg=30.0) is False
    assert is_visible(_TOP_MASK, azimuth_deg=45.0, elevation_deg=20.0) is True


def test_is_visible_top_edge_below_horizon_blocks_ground_target() -> None:
    # Above the -10 top edge at 90 deg; and exactly on both edges.
    assert is_visible(_TOP_MASK, azimuth_deg=90.0, elevation_deg=-5.0) is False
    assert is_visible(_TOP_MASK, azimuth_deg=90.0, elevation_deg=-10.0) is True


def test_is_visible_top_edge_mirrors_across_centreline() -> None:
    assert is_visible(_TOP_MASK, azimuth_deg=-45.0, elevation_deg=30.0) is False
    assert is_visible(_TOP_MASK, azimuth_deg=45.0, elevation_deg=30.0) is False


def test_is_visible_mask_is_symmetric_across_centreline() -> None:
    left = is_visible(_TEST_MASK, azimuth_deg=-70.0, elevation_deg=-5.0)
    right = is_visible(_TEST_MASK, azimuth_deg=70.0, elevation_deg=-5.0)

    assert left is True
    assert right is True
    assert left == right


def test_max_depression_holds_flat_past_last_breakpoint_before_cutoff() -> None:
    mask = OcclusionMask(breakpoints=((0.0, 30.0),), rear_cutoff_deg=120.0)

    assert mask.max_depression_deg(45.0) == pytest.approx(30.0)
    assert mask.max_depression_deg(119.0) == pytest.approx(30.0)


def test_cockpit_masks_has_an_entry_for_both_stations() -> None:
    """A mechanism check only (both stations are keyed), never a pin on
    either station's actual shipped numbers, per this file's own module
    docstring."""
    assert STATION_CO_PILOT in COCKPIT_MASKS
    assert STATION_PILOT in COCKPIT_MASKS
    assert isinstance(COCKPIT_MASKS[STATION_PILOT], OcclusionMask)


_TWO_SIDED = OcclusionMask(
    breakpoints=((0.0, 30.0),),
    rear_cutoff_deg=100.0,
    top_breakpoints=((0.0, 50.0),),
    left=OcclusionMask(
        breakpoints=((0.0, 10.0),),
        rear_cutoff_deg=60.0,
        top_breakpoints=((0.0, 20.0),),
    ),
)


def test_two_sided_mask_uses_left_table_for_negative_azimuth() -> None:
    assert is_visible(_TWO_SIDED, 30.0, -25.0) is True
    assert is_visible(_TWO_SIDED, -30.0, -25.0) is False
    assert is_visible(_TWO_SIDED, 30.0, 40.0) is True
    assert is_visible(_TWO_SIDED, -30.0, 40.0) is False


def test_two_sided_mask_has_a_cutoff_per_side() -> None:
    assert is_visible(_TWO_SIDED, 80.0, 0.0) is True
    assert is_visible(_TWO_SIDED, -80.0, 0.0) is False
    assert _TWO_SIDED.widest_rear_cutoff_deg == pytest.approx(100.0)


def test_one_sided_mask_mirrors_and_reports_its_own_cutoff() -> None:
    assert is_visible(_TEST_MASK, -45.0, -15.0) is is_visible(_TEST_MASK, 45.0, -15.0)
    assert _TEST_MASK.widest_rear_cutoff_deg == pytest.approx(120.0)


def test_side_by_side_stations_are_registered() -> None:
    for station in (
        "Mi-8MT/pilot",
        "Mi-8MT/co_pilot",
        "SA342M/pilot",
        "SA342L/co_pilot",
    ):
        assert station in COCKPIT_MASKS


def test_wingbrain_mask_combines_the_outboard_seats() -> None:
    from perception.cockpit_mask import wingbrain_mask_for

    mi8 = wingbrain_mask_for("Mi-8MT")
    assert mi8.left is COCKPIT_MASKS["Mi-8MT/pilot"].left
    assert mi8.breakpoints == COCKPIT_MASKS["Mi-8MT/co_pilot"].breakpoints
    sa342 = wingbrain_mask_for("SA342L")
    assert sa342.breakpoints == COCKPIT_MASKS["SA342L/pilot"].breakpoints
    assert sa342.left is COCKPIT_MASKS["SA342L/co_pilot"].left


def test_wingbrain_mask_fallbacks_by_type_family() -> None:
    from perception.cockpit_mask import wingbrain_mask_for

    assert wingbrain_mask_for("Mi-24P") is COCKPIT_MASKS[STATION_CO_PILOT]
    assert wingbrain_mask_for("Mi-28N") is COCKPIT_MASKS[STATION_CO_PILOT]
    assert wingbrain_mask_for(None) is COCKPIT_MASKS[STATION_CO_PILOT]
    assert wingbrain_mask_for("Mi-8MTV2") is wingbrain_mask_for("Mi-8MT")
    assert wingbrain_mask_for("Mi-10K") is wingbrain_mask_for("Mi-8MT")
    assert wingbrain_mask_for("Ka-50_3") is wingbrain_mask_for("Ka-50")
    for nato in ("UH-1H", "AH-64D_BLK_II", "AH-1W"):
        assert wingbrain_mask_for(nato) is wingbrain_mask_for("SA342M")
