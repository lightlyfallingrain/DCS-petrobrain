"""Named optics and per-optic field-of-view test.

**Per-tier, not one magnification.** ED's own
`recognition_distance_ratio_threshold` (0.25 naked-eye vs. 0.5 optics) and
the 2026-09-21 sortie both show presence scaling sub-linearly with
magnification while class/type scale supra-linearly, so a single number
applied uniformly to all three recognition tiers is wrong.
`presence_range_mult`/`class_range_mult`/`type_range_mult` are three
independently-measured multipliers, all derived from the BTR-60 alone
(`body-layer/research/2026-09-21-slice2-model-decisions.md` decision 1)
-- `UNAIDED_OPTIC` is 1.0/1.0/1.0 by construction (the baseline observer,
distinctiveness and per-tier multipliers all inert), `BINOCULAR_OPTIC` is
2.42/3.50/3.00.

**The 9K113 sight is two named `Optic` instances.** `SIGHT_WIDE_OPTIC`/
`SIGHT_NARROW_OPTIC` carry the measured multipliers (wide 3.55/7.00/6.50,
narrow 5.81/13.75/15.00) and the FOV figures sourced in
`body-layer/research/2026-09-20-9k113-sight-optics-from-manual.md` (wide
11.5 deg full angle, narrow 6.0 deg full angle -- half-angles below).

**Field of regard** (`regard_azimuth_half_deg`, `regard_elevation_up_deg`,
`regard_elevation_down_deg`) -- how far an optic can be *pointed*, as
opposed to what it shows once pointed (`fov_half_angle_deg`) or the
cockpit occlusion mask. `None` on `UNAIDED_OPTIC`/`BINOCULAR_OPTIC`
(pointed by the head, unrestricted); sourced on the two sight optics from
the English-language Mi-24P manual's §3.4 (±60 deg azimuth, +20/-15 deg
elevation -- the research note above, "The sight's real angular limits").
Three fields, not one, because the elevation envelope is asymmetric.
**Enforced by `within_field_of_regard` below, called from
`belief.optic_policy._decide_sighting`**: unenforced data would let the
sight pick a look target past its own ±60 deg limit, and the player-bubble
cone built from that aim would admit real candidates out to 20 km in a
direction the 9K113 cannot physically point. A target outside the
envelope is excluded from `choose_look`'s candidates before selection,
never clamped to the boundary -- see `within_field_of_regard`'s own
docstring for why.

**An optic is pointed by the head, not bolted to the airframe**:
`within_optic_fov` takes the boresight as a parameter (the head's own
direction, `perception.gaze.Gaze.center_azimuth_deg`);
`visibility.check_visibility` passes `0.0` (dead ahead) whenever no gaze is
active.

**`Optic.peripheral: bool`.** `UNAIDED_OPTIC` is `True`, `BINOCULAR_OPTIC`
is `False` -- the naked eye keeps its wide, change-detecting peripheral
channel; raised binoculars trade it away entirely, not just field of view.
A candidate in `perception.gaze.gaze_for`'s `stimulus_ids` bypasses the
gaze gate only when the active optic's `peripheral` is `True` -- see that
function's own docstring for the invariant this does *not* relax (a bypass
never grants vision the cockpit mask/range/LOS gates would otherwise deny).

**Naked eye is the default, not binoculars.** `visibility.
check_visibility`'s `optic` parameter resolves to `UNAIDED_OPTIC` -- see
that function's own docstring for the mechanism. The reason belongs here,
next to the two optics it distinguishes: modelling Petrovich as
permanently glassed-up is the biggest source of over-detection -- binocular
magnification across the *whole* cockpit-mask envelope, with no
field-of-view cost at all. Real observation is naked-eye by default;
binoculars are a deliberate, narrower, raised-to-the-eyes act, which is
what `BINOCULAR_OPTIC.fov_half_angle_deg` being a real number (not `None`)
encodes -- see that optic's own docstring below.

**`UNAIDED_OPTIC.fov_half_angle_deg` is `90.0`, not `None` (user
direction, `docs/acceptance/2026-10-15-9k113-sight-direction.md` §14).**
`perception.gaze.FULL_GAZE` is already `half_width_deg = 90.0` and the gaze
gate runs before this one, so this mostly restates an existing bound --
see that constant's own docstring just below for the one real difference
(`within_gaze` is azimuth-only, `within_optic_fov` is not). It keeps "LOS
is bounded by the optic's FOV" true of the default optic too. 180 deg is
explicitly peripheral vision (the user's own framing) -- a narrower
*focus* FOV, reconciled against `perception.gaze.FOCUS_CONE_HALF_WIDTH_DEG`,
would be a separate refinement.

**No single-number magnification constant.** `optics.py` imports nothing
from `visibility.py`, so `visibility.py` imports `Optic`/`UNAIDED_OPTIC`/
`within_optic_fov` as an ordinary top-level import with no circular
import.

Pure, no I/O, no DCS/world-model dependency -- mirrors `cockpit_mask.py`'s
own posture.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True, slots=True)
class Optic:
    """One named optic: how much farther it lets each recognition tier be
    achieved, and what it shows once pointed (field of view).

    `presence_range_mult`/`class_range_mult`/`type_range_mult` are the
    multipliers `visibility.
    py`'s range-threshold formula and `_achieved_tier` apply to the
    `lowres`/`medres`/`hires` threshold respectively, stated honestly per
    tier rather than as one number assumed to apply uniformly. All three
    are BTR-60-derived (module docstring); `UNAIDED_OPTIC` is 1.0 on all
    three by construction.

    `fov_half_angle_deg` is `None` for an optic with no FOV restriction;
    no shipped optic uses that (`UNAIDED_OPTIC` carries 90.0), so
    `within_optic_fov`'s `None` branch is unreachable from this table
    (kept for a future pseudo-optic, see that function's own docstring).

    `peripheral` is `True` iff this optic retains a wide,
    change-detecting peripheral channel alongside its focused view --
    module docstring.

    `regard_azimuth_half_deg`/`regard_elevation_up_deg`/
    `regard_elevation_down_deg` (enforced by `within_field_of_regard`)
    are the field of
    regard -- how far this optic can be *pointed* -- `None` for an optic
    pointed by the head (unrestricted). Three fields because the
    elevation envelope need not be symmetric (the 9K113's is: +20/-15).

    `range_cap_m` is the sanity bound `visibility.check_visibility`'s
    range-admission gate clamps against -- a per-optic figure: the cone
    that admits a narrow-sight candidate past 10 km (direction §7) buys
    nothing if the range gate immediately clamps it back and rejects it,
    so the two must change together. `None` means "use
    `visibility.NAKED_EYE_RANGE_CAP_M`" -- `check_visibility`/`tier_ranges`
    resolve that default themselves, so this module never has to import a
    literal from `visibility.py` (no circular import, module docstring).
    The two sight optics below set `20_000.0` explicitly (direction §7's
    cone depth) -- deliberately the same figure as the 20 km sight cone,
    but **not aliased to it**: this field answers "how far can this optic
    claim to have resolved something," the cone answers "is a candidate
    even worth computing at all" (`association.PLAYER_BUBBLE_RADIUS_M`'s
    own docstring draws the identical distinction for the un-capped
    case), and a future optic could reasonably need the two to differ."""

    name: str
    presence_range_mult: float
    class_range_mult: float
    type_range_mult: float
    fov_half_angle_deg: float | None
    #: Defaults `True` so every existing synthetic test `Optic(...)` still
    #: constructs unchanged -- only `BINOCULAR_OPTIC` sets this `False`.
    peripheral: bool = True
    #: `None` for every optic pointed by the head (`UNAIDED_OPTIC`,
    #: `BINOCULAR_OPTIC`); sourced from the Mi-24P manual's English edition
    #: for the two sight optics below.
    regard_azimuth_half_deg: float | None = None
    regard_elevation_up_deg: float | None = None
    regard_elevation_down_deg: float | None = None
    #: `None` defers to
    #: `visibility.NAKED_EYE_RANGE_CAP_M` -- see this field's own
    #: docstring above.
    range_cap_m: float | None = None


#: 1.0 on every tier -- the cockpit mask is the naked eye's only range
#: envelope. **The default `check_visibility` optic** (module docstring's
#: "Naked eye is the default"). The baseline observer every other optic's
#: multipliers are measured against.
#:
#: `fov_half_angle_deg=90.0`, not `None` (direction §14) -- see the module
#: docstring for why it is nearly a no-op (`perception.gaze.FULL_GAZE` already bounds the naked eye to
#: +/-90 deg) and what the one real difference is.
UNAIDED_OPTIC: Final[Optic] = Optic(
    name="unaided",
    presence_range_mult=1.0,
    class_range_mult=1.0,
    type_range_mult=1.0,
    fov_half_angle_deg=90.0,
    peripheral=True,
)

#: **Not the default -- a deliberate, narrower, raised-to-the-eyes act**
#: (see module docstring). A Б-6 6x30 -- Soviet
#: standard compact issue, true field of view ~8.5 deg.
#:
#: `presence_range_mult=2.42`/`class_range_mult=3.50`/`type_range_mult=
#: 3.00` (`body-layer/research/2026-09-21-slice2-model-decisions.md`
#: decision 1) -- BTR-60-derived, per-tier. Presence buys proportionally
#: less than a flat 4x would imply (2.42) while class buys almost as much
#: (3.50) and type a little less again (3.00) -- ED's own
#: `recognition_distance_ratio_threshold` (0.25 naked vs. 0.5 optics) and
#: the sortie both point the same direction: glass buys recognition more
#: than it buys detection.
#:
#: `fov_half_angle_deg=4.25` (half the ~8.5 deg true field) -- a real
#: value, not `None`: binoculars magnifying with no field-of-view cost is
#: the free-lunch half of over-detection -- magnification without a
#: narrower cone is exactly backwards.
BINOCULAR_OPTIC: Final[Optic] = Optic(
    name="binocular",
    presence_range_mult=2.42,
    class_range_mult=3.50,
    type_range_mult=3.00,
    fov_half_angle_deg=4.25,
    peripheral=False,
)

#: The 9K113 Raduga-Sh sight, wide (x3.3) setting.
#:
#: `presence_range_mult=3.55`/`class_range_mult=7.00`/`type_range_mult=
#: 6.50` -- measured (`body-layer/research/2026-09-21-slice2-model-
#: decisions.md`).
#:
#: `fov_half_angle_deg=5.75` -- half of the sourced 11.5 deg full field
#: (`body-layer/research/2026-09-20-9k113-sight-optics-from-manual.md`,
#: "Field of view per magnification"; that note flags both FOV figures as
#: user-supplied and explicitly unverified against either manual edition,
#: unlike the field-of-regard figures below).
#:
#: `regard_azimuth_half_deg=60.0`, `regard_elevation_up_deg=20.0`,
#: `regard_elevation_down_deg=-15.0` -- the sight head's own angular
#: limits, sourced from the English-language Mi-24P manual's §3.4
#: ("The sight's real angular limits -- SOURCED"), distinct from and far
#: wider than the FOV above: the sight *sees* a few degrees at a time and
#: can be *pointed* across a much wider arc.
SIGHT_WIDE_OPTIC: Final[Optic] = Optic(
    name="sight_wide",
    presence_range_mult=3.55,
    class_range_mult=7.00,
    type_range_mult=6.50,
    fov_half_angle_deg=5.75,
    peripheral=False,
    regard_azimuth_half_deg=60.0,
    regard_elevation_up_deg=20.0,
    regard_elevation_down_deg=-15.0,
    range_cap_m=20_000.0,
)

#: The 9K113 Raduga-Sh sight, narrow (x10) setting -- same source and
#: caveats as `SIGHT_WIDE_OPTIC` above.
#:
#: `presence_range_mult=5.81`/`class_range_mult=13.75`/`type_range_mult=
#: 15.00` -- measured (same decisions note); `perception.clustering`'s
#: floor derivation names the 5.81 figure (module docstring).
#:
#: `fov_half_angle_deg=3.00` -- half the sourced 6.0 deg full field. The
#: research note flags one internal inconsistency worth repeating here:
#: magnification rises 3.03x (x3.3 -> x10) while this field narrows only
#: 1.92x (11.5 -> 6.0 deg); a single optical train sharing one objective
#: would put the narrow field nearer 3.8 deg. Not proof of an error --
#: separate optical paths can legitimately break that relation -- but if
#: exactly one of the two sourced FOVs is wrong, the note says 6.0 deg is
#: the one to doubt.
#:
#: Field of regard is identical to `SIGHT_WIDE_OPTIC`'s -- both settings
#: share one sight head, so what angles it can be *pointed* to does not
#: depend on which magnification is selected.
SIGHT_NARROW_OPTIC: Final[Optic] = Optic(
    name="sight_narrow",
    presence_range_mult=5.81,
    class_range_mult=13.75,
    type_range_mult=15.00,
    fov_half_angle_deg=3.00,
    peripheral=False,
    regard_azimuth_half_deg=60.0,
    regard_elevation_up_deg=20.0,
    regard_elevation_down_deg=-15.0,
    range_cap_m=20_000.0,
)


def within_optic_fov(
    optic: Optic,
    boresight_azimuth_deg: float,
    azimuth_deg: float,
    elevation_deg: float,
    boresight_elevation_deg: float = 0.0,
) -> bool:
    """True if `(azimuth_deg, elevation_deg)` -- a body-relative direction,
    same convention as `perception.geometry.BodyRelativeDirection` -- falls
    inside `optic`'s field of view, centred on `boresight_azimuth_deg`
    (module docstring's "an optic is pointed by the head" note -- the
    caller supplies where the head/eyes currently point, typically
    `perception.gaze.Gaze.center_azimuth_deg`, or `0.0` when no gaze is
    active).

    `optic.fov_half_angle_deg is None` means "no restriction," always
    `True`. **No optic in this table sets it** (direction §14 gave
    `UNAIDED_OPTIC` a real 90-degree value) -- this branch is kept because it is the documented
    contract of a `None` half-angle, and a future pseudo-optic (e.g. a
    peripheral-awareness channel genuinely wider than 90 degrees) may still
    want it. Otherwise compares the true angular
    separation between `(azimuth_deg, elevation_deg)` and
    `(boresight_azimuth_deg, 0.0)` against the half-angle -- small-angle-
    safe great-circle-style separation via the standard spherical law of
    cosines, not a flat azimuth/elevation box (an optic's circular eyepiece
    does not admit a target only because it clears an azimuth check and an
    elevation check independently).

    **`boresight_elevation_deg` exists because a level boresight makes a
    narrow optic useless at close range**: a ground unit 1 km away from
    120 m AGL sits ~6.9 degrees below the horizon, outside
    `BINOCULAR_OPTIC`'s own 4.25-degree half-angle -- so binoculars would
    be unable to look at precisely the contacts worth looking at. You
    point binoculars *at* a thing, including downwards; the default is
    level."""
    if optic.fov_half_angle_deg is None:
        return True

    az_delta_rad = math.radians(azimuth_deg - boresight_azimuth_deg)
    el_rad = math.radians(elevation_deg)
    boresight_el_rad = math.radians(boresight_elevation_deg)

    cos_separation = math.sin(el_rad) * math.sin(boresight_el_rad) + math.cos(
        el_rad
    ) * math.cos(boresight_el_rad) * math.cos(az_delta_rad)
    # Guard against floating-point drift pushing a near-1.0 cosine just
    # outside acos's domain.
    cos_separation = max(-1.0, min(1.0, cos_separation))
    separation_deg = math.degrees(math.acos(cos_separation))

    # A tiny epsilon absorbs floating-point round-trip error through
    # sin/cos/acos -- without it, a separation constructed to sit exactly
    # on the half-angle boundary can land a few ULPs over and be rejected,
    # which would make "exactly at the boundary" an untestable case.
    return separation_deg <= optic.fov_half_angle_deg + 1e-9


def within_field_of_regard(
    optic: Optic, azimuth_deg: float, elevation_deg: float
) -> bool:
    """True if `(azimuth_deg, elevation_deg)` -- a body-relative direction,
    the same convention `within_optic_fov` tests in -- falls inside
    `optic`'s field of regard: how far this optic can be *pointed at all*,
    as distinct from what it shows once pointed (`within_optic_fov`'s
    `fov_half_angle_deg`) or the cockpit occlusion mask.

    **Why a bound, not just data**: without it `belief.optic_policy.
    _decide_sighting` could select a look target past the sight's own
    ±60 deg azimuth limit, and the player-bubble cone built from that aim
    would admit real candidates out to 20 km in a direction the 9K113
    cannot physically point. The caller
    (`_decide_sighting`) uses it to **reject** a candidate target outright
    rather than clamp it to the boundary -- clamping would point the sight
    at the envelope edge and observe whatever is actually there, which is
    not the contact that was chosen, so any resulting observation would be
    falsely attributed. Rejecting means that contact simply is not looked
    at through the sight this cycle (the player may still see it some
    other way); that is what the mechanical limit actually does to a real
    gunner.

    `optic.regard_azimuth_half_deg is None` means "no restriction" (an
    optic pointed by the head -- `UNAIDED_OPTIC`/`BINOCULAR_OPTIC`),
    always `True`, matching `within_optic_fov`'s own `None`-means-
    unrestricted convention -- so this is a true no-op for every optic
    that does not declare a field of regard.

    **Azimuth is tested symmetrically about zero** (body-relative dead
    ahead -- the sight head's own boresight, not the current gaze/look
    direction: the mount limit is fixed to the airframe, unlike
    `within_optic_fov`'s boresight parameter, which follows wherever the
    head currently points). **Elevation is not symmetric**: the 9K113's
    envelope is +20/-15 deg, so this checks `regard_elevation_down_deg <=
    elevation_deg <= regard_elevation_up_deg` against the two bounds
    independently rather than a single ± figure -- a ground contact close
    in sits well below the horizon, so the down limit is the one that
    actually bites in ordinary geometry, not the up limit. The three
    fields are each tested only if set (rather than assuming all three are
    `None` or all three are real together), so a future optic that
    restricts only azimuth, or only one elevation direction, degrades to
    "unrestricted on the field not supplied" instead of raising."""
    # The body-frame rotation can round a direction on a limit a few ULPs
    # outside it.
    epsilon_deg = 1e-9
    if (
        optic.regard_azimuth_half_deg is not None
        and abs(azimuth_deg) > optic.regard_azimuth_half_deg + epsilon_deg
    ):
        return False
    if (
        optic.regard_elevation_up_deg is not None
        and elevation_deg > optic.regard_elevation_up_deg + epsilon_deg
    ):
        return False
    return not (
        optic.regard_elevation_down_deg is not None
        and elevation_deg < optic.regard_elevation_down_deg - epsilon_deg
    )
