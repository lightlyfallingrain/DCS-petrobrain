"""`[[BL-B172]]` Stage 2 -- the boresight box predicate and frame."""

from __future__ import annotations

import math

import pytest

from belief.boresight import (
    BORESIGHT_AZ_HALF_DEG,
    BORESIGHT_EL_DOWN_DEG,
    BORESIGHT_EL_UP_DEG,
    contact_in_boresight_box,
    direction_for_contact,
    within_boresight_box,
)
from perception.geometry import GeoPosition
from perception.source import OwnshipState


def _ownship(**overrides: float) -> OwnshipState:
    fields: dict[str, float] = {
        "t_sim": 0.0,
        "x": 0.0,
        "z": 0.0,
        "alt_m": 500.0,
        "heading_true_deg": 0.0,
        "pitch_deg": 0.0,
        "bank_deg": 0.0,
    }
    fields.update(overrides)
    return OwnshipState(**fields)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "azimuth_deg, elevation_deg, expected",
    [
        (0.0, 0.0, True),
        (BORESIGHT_AZ_HALF_DEG, 0.0, True),
        (-BORESIGHT_AZ_HALF_DEG, 0.0, True),
        (BORESIGHT_AZ_HALF_DEG + 0.01, 0.0, False),
        (-BORESIGHT_AZ_HALF_DEG - 0.01, 0.0, False),
        (0.0, BORESIGHT_EL_UP_DEG, True),
        (0.0, BORESIGHT_EL_UP_DEG + 0.01, False),
        (0.0, BORESIGHT_EL_DOWN_DEG, True),
        (0.0, BORESIGHT_EL_DOWN_DEG - 0.01, False),
        # The asymmetric tall-down shape: -10 deg is in, +10 deg is out.
        (0.0, -10.0, True),
        (0.0, 10.0, False),
        (4.0, -14.0, True),
        (4.0, -15.0, False),
    ],
)
def test_within_boresight_box_boundaries(
    azimuth_deg: float, elevation_deg: float, expected: bool
) -> None:
    assert within_boresight_box(azimuth_deg, elevation_deg) is expected


@pytest.mark.parametrize(
    "azimuth_deg, elevation_deg",
    [(math.nan, 0.0), (0.0, math.nan), (math.inf, 0.0), (0.0, -math.inf)],
)
def test_within_boresight_box_rejects_non_finite(
    azimuth_deg: float, elevation_deg: float
) -> None:
    assert within_boresight_box(azimuth_deg, elevation_deg) is False


def test_contact_dead_ahead_on_the_ground_is_in_the_box_level() -> None:
    ownship = _ownship()
    # 2 km ahead (heading 0 = +x in `perception.geometry`'s convention),
    # 160 m below ownship: depression about -4.6 deg below the horizon.
    target = GeoPosition(x=2000.0, z=0.0, alt_m=340.0)
    direction = direction_for_contact(ownship, target)
    assert direction.azimuth_deg == pytest.approx(0.0, abs=0.01)
    assert direction.elevation_deg == pytest.approx(-4.57, abs=0.05)
    assert contact_in_boresight_box(ownship, target) is True


def test_elevation_is_relative_to_the_nose_line_including_pitch() -> None:
    """The Stage 2 frame gate: pitched nose-down 8 deg, the same ground
    target sits *above* the nose line (+3.4 deg, inside the +4.6 bound);
    a horizon-relative elevation (-4.6 deg) would misreport the frame."""
    target = GeoPosition(x=2000.0, z=0.0, alt_m=340.0)
    pitched = _ownship(pitch_deg=-8.0)
    direction = direction_for_contact(pitched, target)
    assert direction.elevation_deg == pytest.approx(3.43, abs=0.05)
    assert contact_in_boresight_box(pitched, target) is True


def test_contact_outside_the_azimuth_bound_is_out() -> None:
    ownship = _ownship()
    # ~5.7 deg right of the nose at 2 km: outside the +/-4.3 box.
    target = GeoPosition(x=2000.0, z=200.0, alt_m=500.0)
    assert contact_in_boresight_box(ownship, target) is False


def test_contact_with_non_finite_position_is_out() -> None:
    ownship = _ownship()
    target = GeoPosition(x=math.nan, z=0.0, alt_m=340.0)
    assert contact_in_boresight_box(ownship, target) is False
