"""Body-relative occlusion mask for the naked-eye perception channel --
`plans/cockpit-visibility/plan.md`, replacing `visibility.py`'s old flat
`NAKED_EYE_FOV_HALF_WIDTH_DEG` azimuth cone (see that module's docstring
for why: no elevation term at all meant Petrovich saw through the fuselage
and the floor, and the cone's one number was borrowed from the 9K113's
sight limits, not derived from the cockpit).

**Mechanism/calibration split (plan D3, `body-layer/CLAUDE.md`'s
"mechanism and calibration never share a commit" rule, from BL-2.6):** this
module is committed twice. The first commit lands this file's structure --
`OcclusionMask`, its interpolation, `is_visible`, and the per-station
`COCKPIT_MASKS` table wired into `visibility.py` -- with clearly provisional
numbers. The second commit only replaces those numbers with angles derived
from real cockpit screenshots, plus a derivation note; no other line in
this module changes between the two. `test_cockpit_mask.py` tests the
mechanism entirely against its own small synthetic masks, never against
`COCKPIT_MASKS`'s shipped values -- a mask table replacement in commit 2
must not be able to break that test file at all.

**Mask shape (D2):** a maximum-depression-per-azimuth-band table, small and
coarse by intent ("no need to take to canopy beam, that's too much
detail" -- user, plan D2), linearly interpolated between breakpoints, plus
a hard rear cutoff matching `docs/concept/state-transitions.jpg`'s "no
visibility to rear hemisphere": beyond `rear_cutoff_deg` nothing is visible
at all, regardless of elevation.

**Symmetric, not left/right-asymmetric (D5):** one table, mirrored across
the centreline via `abs(azimuth_deg)` in `is_visible` below. The real
cockpit is not actually symmetric (the left seat structure is more
obstructed than the right in the reference screenshots), but modelling that
would make `scan_left`/`scan_right` differ in detection performance for a
questionable amount of realism at this coarseness -- see the plan's D5 for
the full argument. The mechanism itself does not assume symmetry (nothing
below stops a future per-side table); only the populated values do.

**Per-station, not global (D6):** `COCKPIT_MASKS` is keyed by crew station --
retrofitting a station dimension later, through a gate that assumed one
global mask, would cost far more than keying it now. `STATION_PILOT`'s own
entry is measured (2026-12-12) -- see `_PILOT_MASK`'s own comment.

**Upward visibility is optional per station.** A mask may carry a
`top_breakpoints` table: a maximum elevation above boresight per absolute
azimuth, interpolated the same way as the bottom edge. `top_breakpoints=None`
means no top limit (the front seat, which has no measured top edge). The
rear seat's roof needs one because it drops below the horizon near
90--100 degrees and hides ground targets there (measured 2026-12-12,
`plans/pilot-seat-mask/plan.md`). Both edge tables are signed, so a negative
value is valid -- each comparison is signed, with no assumption that either
table stays non-negative.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from typing import Final

#: Petrovich's own seat when he is copilot -- the first station this
#: project modelled (D6). A future wingman perspective (`todo/todo.md`'s
#: parked "wingman brain") would add a further key here, not restructure
#: this type.
STATION_CO_PILOT: Final[str] = "co_pilot"

#: Petrovich's seat when the player occupies the front (operator) seat
#: and he is pilot (`[[BL-B123]]`). See `_PILOT_MASK`'s own comment --
#: measured (2026-12-12).
STATION_PILOT: Final[str] = "pilot"


def _interpolate(
    points: tuple[tuple[float, float], ...], abs_azimuth_deg: float
) -> float:
    """Linearly interpolate `points` at `abs_azimuth_deg`: hold the first
    value before the first point, interpolate between consecutive points,
    and hold the last value after the last point."""
    if abs_azimuth_deg <= points[0][0]:
        return points[0][1]
    for (az_a, val_a), (az_b, val_b) in pairwise(points):
        if az_a <= abs_azimuth_deg <= az_b:
            if az_b == az_a:
                return val_b
            fraction = (abs_azimuth_deg - az_a) / (az_b - az_a)
            return val_a + fraction * (val_b - val_a)
    # abs_azimuth_deg is past the last point -- hold the last value flat.
    return points[-1][1]


@dataclass(frozen=True, slots=True)
class OcclusionMask:
    """One crew station's visibility envelope: the maximum depression
    angle (degrees, positive = below the airframe boresight,
    `perception.geometry.BodyRelativeDirection.elevation_deg` negated) the
    crew member can see down to, as a function of `abs(relative azimuth
    deg)` -- `0` is straight down the nose, `180` is dead astern.

    `breakpoints` is a non-empty tuple of `(abs_azimuth_deg,
    max_depression_deg)` pairs, sorted ascending by azimuth and covering
    `[0, rear_cutoff_deg)`; `max_depression_deg` is linearly interpolated
    between consecutive breakpoints. Beyond `rear_cutoff_deg` there is no
    visibility at all (see module docstring) -- not "very shallow", blocked
    entirely, matching `docs/concept/state-transitions.jpg`.

    `top_breakpoints` is an optional tuple of `(abs_azimuth_deg,
    max_elevation_deg)` pairs, sorted ascending by azimuth; positive =
    above boresight. `None` (the default) means no top limit."""

    breakpoints: tuple[tuple[float, float], ...]
    rear_cutoff_deg: float
    top_breakpoints: tuple[tuple[float, float], ...] | None = None

    def max_depression_deg(self, abs_azimuth_deg: float) -> float | None:
        """Max depression Petrovich can see down to at `abs_azimuth_deg`
        (already folded to `[0, 180]` -- symmetric mirroring is
        `is_visible`'s job, not this method's). `None` means blocked
        entirely (past the rear cutoff)."""
        if abs_azimuth_deg >= self.rear_cutoff_deg:
            return None
        return _interpolate(self.breakpoints, abs_azimuth_deg)

    def max_elevation_deg(self, abs_azimuth_deg: float) -> float | None:
        """Max elevation Petrovich can see up to at `abs_azimuth_deg`
        (already folded to `[0, 180]`, as for `max_depression_deg`).
        `None` means no top limit (`top_breakpoints is None`). Does not
        look at the rear cutoff -- `is_visible` already rejects past it."""
        if self.top_breakpoints is None:
            return None
        return _interpolate(self.top_breakpoints, abs_azimuth_deg)


#: **Measured from the co-pilot seat in DCS (user, 2026-09-17).** Replaces
#: the screenshot-derived first pass, which this measurement shows was wrong
#: in both directions: the nose was far too permissive (45 deg estimated vs
#: 22 measured) and the rear cutoff far too tight (100 vs 130). All angles
#: are **relative to the airframe boresight**, which is the frame the mask
#: works in (D1), so no attitude correction applies -- unlike the derivation
#: this supersedes, which had to back out an assumed 5 deg nose-down cruise
#: attitude from every reading.
#:
#: - **az 0-60 deg: 22 deg down, flat.** The forward allowance does not
#:   taper across the nose arc; it is constant out to 60 deg.
#: - **az 90 deg: 10 deg down**, linear from 60.
#: - **az 130 deg: 0 deg** -- the boresight plane itself -- linear from 90.
#:   Measured as 3 deg *up* (i.e. a limit of -3, only contacts above
#:   boresight visible that far aft); simplified to 0 by the user, "good
#:   enough", which keeps every table value non-negative and avoids modelling
#:   a 3-degree sliver at the extreme rear.
#: - **az 130 deg is the rear cutoff.** Nothing at all beyond it.
#:
#: The real cockpit is not quite symmetric -- the left side is more
#: obstructed than the right, visible in the reference screenshots -- but
#: the user judged the difference insignificant, and D5 keeps one mirrored
#: table.
#:
#: Still approximate: read off a live cockpit view, not derived from the
#: airframe model. But *measured* rather than inferred, which the screenshot
#: pass was not. Retune from a fresh measurement, never from a screenshot.
_CO_PILOT_MASK: Final[OcclusionMask] = OcclusionMask(
    breakpoints=(
        (0.0, 22.0),
        (60.0, 22.0),
        (90.0, 10.0),
        (130.0, 0.0),
    ),
    rear_cutoff_deg=130.0,
)

#: **Measured from the pilot (rear) seat in DCS (user, 2026-12-12).**
#: Reference: `plans/pilot-seat-mask/plan.md`. The user gave the LEFT side
#: points of a horizontally symmetrical polygon (inside the polygon is
#: window the pilot can see outside), mirrored here across the centreline
#: -- the same symmetry as the front seat. Points verbatim (degrees
#: azimuth left from boresight, degrees up (+) or down (-) from
#: boresight): `0,-7 / 22,-12 / 31,-24 / 100,-11 / 90,+7 / 68,+24 /
#: 0,+65`.
#:
#: The first four points are the window's bottom edge (`breakpoints`,
#: with depression = -elevation); the last three plus `100,-11` are its
#: top edge (`top_breakpoints`). The edges meet at 100 deg, which is the
#: rear cutoff. The roof drops below the horizon past ~93 deg, so ground
#: targets there are hidden from above. Straight ahead he sees only 7 deg
#: down (front seat: 22 deg) because he sits behind and above the front
#: cockpit. Retune from a fresh measurement, never from a screenshot.
_PILOT_MASK: Final[OcclusionMask] = OcclusionMask(
    breakpoints=(
        (0.0, 7.0),
        (22.0, 12.0),
        (31.0, 24.0),
        (100.0, 11.0),
    ),
    rear_cutoff_deg=100.0,
    top_breakpoints=(
        (0.0, 65.0),
        (68.0, 24.0),
        (90.0, 7.0),
        (100.0, -11.0),
    ),
)

#: Per-station occlusion masks (D6). `STATION_PILOT`'s entry is measured
#: (2026-12-12) -- see `_PILOT_MASK`'s own comment.
COCKPIT_MASKS: Final[dict[str, OcclusionMask]] = {
    STATION_CO_PILOT: _CO_PILOT_MASK,
    STATION_PILOT: _PILOT_MASK,
}


def is_visible(mask: OcclusionMask, azimuth_deg: float, elevation_deg: float) -> bool:
    """Whether a target at `azimuth_deg` (signed, `perception.geometry.
    BodyRelativeDirection.azimuth_deg` convention) / `elevation_deg`
    (signed, same convention) clears `mask`. Symmetric mirroring (D5)
    happens here, via `abs(azimuth_deg)` -- `OcclusionMask` itself only
    ever sees an already-folded `[0, 180]` azimuth."""
    abs_azimuth_deg = abs(azimuth_deg)
    max_depression_deg = mask.max_depression_deg(abs_azimuth_deg)
    if max_depression_deg is None:
        return False
    depression_deg = -elevation_deg
    if depression_deg > max_depression_deg:
        return False
    max_elevation = mask.max_elevation_deg(abs_azimuth_deg)
    return max_elevation is None or elevation_deg <= max_elevation
