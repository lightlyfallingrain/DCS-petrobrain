"""`[[BL-B172]]` -- the pilot's boresight box: pure geometry over
believed contacts, no console state, no speech.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; targets are simulated mission units.

**The box is the measured ASP-17 field, used as an area only**
(plans/bl-b172-boresight/plan.md D1). The ASP-17V is the pilot's own
sight and Petrovich never writes to it; what boresight borrows is its
field of view as the definition of "in front of the pilot": azimuth
+/-4.3 deg, elevation +4.6/-14.9 deg about the nose line (aircraft-layer
`sight.lua`: `ASP17_FIELD_AZ_HALF_DEG = 4.3` measured 2026-10-22, the
elevation bounds derived from the measured mark calibration shipped
2026-10-28). Outside the box a contact is not a boresight candidate at
all, whatever its other merits -- BL-B168 ranking still decides among
the contacts inside it (D5).

**Frame: the true airframe frame, bank included.** `perception.
geometry.body_relative_direction` with the aircraft's real pitch *and
bank* -- the glass field rolls and pitches with the aircraft, so a
target's position in it must too. This deliberately differs from
`alignment_direction` (bank removed), which exists for attack-run
guidance wording ("come left" = turn), not for an instrument field."""

from __future__ import annotations

import math
from dataclasses import dataclass

import tuning
from perception.geometry import (
    BodyRelativeDirection,
    GeoPosition,
    body_relative_direction,
)
from perception.source import OwnshipState

#: Half-width of the boresight box in azimuth, degrees. Measured ASP-17
#: field (`ASP17_FIELD_AZ_HALF_DEG`, aircraft-layer `sight.lua`).
BORESIGHT_AZ_HALF_DEG: float = tuning.real(
    "belief.boresight.BORESIGHT_AZ_HALF_DEG",
    4.3,
    lo=0.5,
    hi=15.0,
    status="agreed-guess",
)

#: Elevation bound above the nose line, degrees. Measured ASP-17 field
#: elevation up bound (see module docstring).
BORESIGHT_EL_UP_DEG: float = tuning.real(
    "belief.boresight.BORESIGHT_EL_UP_DEG",
    4.6,
    lo=0.5,
    hi=15.0,
    status="agreed-guess",
)

#: Elevation bound below the nose line, degrees (negative). Measured
#: ASP-17 field elevation down bound (see module docstring); the down
#: side is much taller than the up side.
BORESIGHT_EL_DOWN_DEG: float = tuning.real(
    "belief.boresight.BORESIGHT_EL_DOWN_DEG",
    -14.9,
    lo=-40.0,
    hi=-0.5,
    status="agreed-guess",
)

#: How long "target boresight" keeps scanning for a contact to appear
#: in the box before answering "Unable, nothing on the nose." (D3/F2).
BORESIGHT_TARGET_SCAN_TIMEOUT_S: float = tuning.real(
    "belief.boresight.BORESIGHT_TARGET_SCAN_TIMEOUT_S",
    15.0,
    lo=2.0,
    hi=60.0,
    status="agreed-guess",
)


@dataclass(frozen=True)
class PendingBoresightTarget:
    """`[[BL-B172]]` D3 -- a "target boresight" with nothing yet known
    in the box: the boresight scan is running and this intent waits
    for a contact to appear in it, until `expires_sim`. Replaced
    wholesale, never mutated (the `PendingRepair` posture)."""

    asked_sim: float
    expires_sim: float
    #: The `<what>` descriptor heard, if any -- carried so the eventual
    #: selection filters by class exactly as an immediate one would.
    descriptor: str | None = None


def within_boresight_box(azimuth_deg: float, elevation_deg: float) -> bool:
    """True if a body-relative direction falls inside the boresight box.
    Boundaries inclusive; a non-finite angle is outside (sane-values
    invariant: bad geometry must never widen the box)."""
    if not (math.isfinite(azimuth_deg) and math.isfinite(elevation_deg)):
        return False
    return (
        abs(azimuth_deg) <= BORESIGHT_AZ_HALF_DEG
        and BORESIGHT_EL_DOWN_DEG <= elevation_deg <= BORESIGHT_EL_UP_DEG
    )


def direction_for_contact(
    ownship: OwnshipState, contact_position: GeoPosition
) -> BodyRelativeDirection:
    """A believed contact's direction in the airframe (nose-line) frame
    -- pitch and bank both removed from the world direction, which is
    what "where is it in the pilot's glass" means."""
    return body_relative_direction(
        GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m),
        contact_position,
        heading_true_deg=ownship.heading_true_deg,
        pitch_deg=ownship.pitch_deg,
        bank_deg=ownship.bank_deg,
    )


def contact_in_boresight_box(
    ownship: OwnshipState, contact_position: GeoPosition
) -> bool:
    """True if `contact_position` (a *believed* position, never DCS
    truth) sits inside the boresight box from `ownship` right now."""
    if not all(
        math.isfinite(value)
        for value in (
            ownship.x,
            ownship.z,
            ownship.alt_m,
            ownship.heading_true_deg,
            ownship.pitch_deg,
            ownship.bank_deg,
            contact_position.x,
            contact_position.z,
            contact_position.alt_m,
        )
    ):
        return False
    direction = direction_for_contact(ownship, contact_position)
    return within_boresight_box(direction.azimuth_deg, direction.elevation_deg)
