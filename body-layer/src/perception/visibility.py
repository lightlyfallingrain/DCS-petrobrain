"""Detectability filter for the naked-eye perception channel.

**These constants are a clear-weather, daylight upper bound, not an
average case.** Every screenshot the ladder below was calibrated against
was captured in near-perfect visual conditions, which is the right way to
fix a ceiling and the wrong way to describe a typical sortie. Vegetation,
light level and weather all push real detection *below* these figures,
sometimes to zero -- see `body-layer/ROADMAP.md`, "Detection under real
world conditions", for the factors and why they are expected to compose
as a multiplier on top of this rather than as a replacement for it. A
conditions term belongs alongside the gates here; the three angular
thresholds themselves should survive it unchanged.

**Naked eye is the default** (user's rule): a permanently glassed-up
observer, seeing binocular magnification across the whole mask envelope,
is the single biggest source of over-detection. `check_visibility`'s
`optic` parameter defaults to `optics.UNAIDED_OPTIC`, not
`optics.BINOCULAR_OPTIC` -- see that function's own docstring for the
mechanism, and `optics.py`'s module docstring for the rationale. The
"naked_eye" name covers the whole channel, whichever optic is active.

**Per-tier multipliers, not one flat figure** (`body-layer/research/
2026-09-21-slice2-model-decisions.md` decision 1). Each `optics.Optic`
carries three independently-measured multipliers
(`presence_range_mult`/`class_range_mult`/`type_range_mult`), all derived
from the BTR-60 (see `optics.py`'s own docstring for the table and the
"why the BTR-60 alone" reasoning); `UNAIDED_OPTIC` is 1.0 on every tier.
The angular-radius constants below (`LOWRES`/`MEDRES`/`HIRES_ANGULAR_
RADIUS_RAD`) are the target's own apparent-size threshold per tier,
independent of which optic is looking through them; the optic's
multiplier scales each threshold into a range, per tier.

Composes six independent plausibility gates over one
`association.WorldObjectCandidate` (reused, not duplicated) against one
`OwnshipState`. All six must pass; failing any one returns `None`
(absence, not a fabricated weak-confidence guess -- deliberately stricter
than `association.py`'s ambiguous-match compromise, since there is no real
detection here to be ambiguous *about*):

0. **Gaze** (`perception.gaze`) -- evaluated **first**, ahead of every
   other gate. `perception.gaze.within_gaze` tests the same body-relative
   azimuth the cockpit mask below also consumes against `gaze`'s wedge;
   `gaze is None` means "no restriction," a true no-op (this parameter's
   default). The ordering is load-bearing, not incidental: a bearing
   comparison against a wedge is the cheapest, most selective test
   available, and skipping every downstream gate for a candidate outside
   the current gaze is what makes attention direction *the* optimisation
   rather than a pass added on top of a correct model. **This moves which
   gate a rear-hemisphere candidate is recorded against while a real gaze
   restriction is active** -- see `detection_trace.py`'s own docstring on
   `GateOutcome.GAZE`.
1. **Cockpit occlusion mask** -- `perception.geometry.body_relative_direction`
   rotates the candidate's direction out of world-horizontal and into the
   airframe's own frame (heading, pitch, bank all applied), then
   `perception.cockpit_mask.is_visible` tests it against Petrovich's
   station's maximum-depression-per-azimuth table plus a hard rear cutoff.
   Orthogonal to the angular-radius check below: look-direction
   plausibility, not detectability range.

   **Why a body-relative mask, not a heading cone.** A single azimuth cone
   off ownship *heading* with no elevation term passes a contact 90 m below
   and 60 deg off the nose as easily as one on the horizon -- reporting
   contacts through the fuselage and the floor. A body-relative depression
   mask bounds "how far down can he see" as a function of azimuth, which a
   heading-only cone structurally cannot express.
2. **Per-optic field of view** -- `optics.within_optic_fov` tests the same
   body-relative direction against `optic`'s own (circular) field-of-view
   half-angle. A narrower cone stacked on top of the cockpit mask, not a
   replacement for it -- see `check_visibility`'s own docstring.
3. **Angular-radius recognition-tier range threshold.** `HelperAI.lua`'s
   `min_angular_radius` table (`aircraft-layer/research/2026-09-08-pb1-5-
   worldobjects-filter-and-ambient-detection.md`, Session 5 Finding 3) is
   ED's own range-by-target-size curve, expressed as a threshold angular
   radius per recognition tier rather than a flat range. This module works
   it backwards into a range threshold: `range_threshold = size /
   NAKED_EYE_GATING_ANGULAR_RADIUS_RAD * optic.presence_range_mult`, capped
   at `NAKED_EYE_RANGE_CAP_M` as a sanity bound regardless of what the
   formula computes for a given object's looked-up size -- this project's
   own derivation from ED's published constants, not a verified
   reproduction of ED's actual formula (the native code also folds in
   `min_contrast_f`/`min_fog_transparency`, which this project has no input
   for). This gate uses `profile.size_m`, so it is the exact same threshold
   as the `lowres` tier below -- gate admission and achieving at least
   `lowres` can never disagree.

   **`object_model.apparent_extent_m` is aspect-aware, but only
   `medres`/`hires` use it -- the gate above and the `lowres` tier do
   not** (`body-layer/research/2026-09-21-aspect-magnification-and-
   distinctiveness.md` Finding 1). A four-instrument BTR-60 measurement
   found *presence* identical at every aspect tested (1.00x ratio, 90 deg
   vs. 0/20 deg AOB, across binoculars and both 9K113 FOV settings) while
   *class*/*type* moved by 1.33x-2.31x with aspect. Physically: detection
   is a contrast event against terrain, driven by presented area
   regardless of which silhouette the object turns; recognition is a shape
   event and needs the shape. So `apparent_extent_m` (real `length_m`/
   `width_m`/`height_m` projected onto the observer's line of sight, using
   the angle between the candidate's heading and the observer-to-candidate
   bearing -- `_aspect_deg` below) feeds only `_achieved_tier`'s
   `medres`/`hires` thresholds; the gate here and `_achieved_tier`'s
   `lowres` threshold use the plain, aspect-invariant `profile.size_m` --
   see that function's own docstring for why the two size measures must
   stay split, not unified. `apparent_extent_m` falls back to plain
   `profile.size_m` anyway whenever a profile carries no measured
   dimensions (every row except the two S-300 radars) or the candidate's
   heading is unknown this tick.
4. **Terrain LOS, fail-closed on the live verdict.**
   `candidate.live_los_clear` is the only signal this gate consults --
   `True` admits, and `False` *or* `None` (no live verdict this poll:
   feed absent, this unit outside the queried wedge, or too stale) both
   reject. World-model's offline `geometry.line_of_sight_clear` primitive
   is never called from this function; it remains importable for
   `replay.py` and offline fixtures only. An optional `live_los_coverage`
   parameter (`LiveLosCoverage`, defaulting to `None`, the same additive
   pattern as `trace`) counts how many candidates reached this gate and
   how many of those carried no live verdict, so a dead live-LOS feed is
   observable in the logs rather than indistinguishable from an empty sky
   (see `body.py`).
5. **Forest occlusion, binary and target-position-only** (specification
   `docs/acceptance/2026-10-13-tree-cover-direction.md`). `perception.
   forest.ForestOcclusion.occluded(candidate.x, candidate.z)` -- `True`
   means the candidate's own position (never ownship's) falls inside a
   mapped `landcover` polygon classed `"forest"`, and rejects.
   `None`-landcover (no mapped data) is never treated as forest -- see
   `forest.py`'s own docstring for the measured reason. Optic-independent:
   runs identically for every optic, since magnification does not see
   through canopy. The treeline case (a unit near the edge, where canopy
   blocks some bearings and not others) is not modelled. Last in the chain
   -- the only remaining DB-touching test, so it only runs against
   candidates that already cleared every cheaper gate. `forest` defaults
   to `None`, a true no-op.

**Emitter bypass.** An optional, per-candidate `emitter:
perception.emitters.Emitter | None` (resolved by the caller, exactly the
`gaze`/`group_salient`/`live_los_clear` pattern) bypasses gates 3
(range/size) and 5 (forest) **only when they would otherwise have rejected
the candidate** -- gaze, cockpit mask, optic FOV and gate 4 (terrain LOS)
are never affected (user's rule: terrain still blocks LOS). Whenever
either bypass actually fires, the achieved tier is clamped to
`NAKED_EYE_GATING_TIER_NAME` (`"lowres"`) at
`NAKED_EYE_PRESENCE_CONFIDENCE` -- `_achieved_tier` is not called -- so an
emitter can only ever grant detection, never classification or
identification: `_classification_for_tier("lowres", ...)` already yields
`object_model.DEFAULT_OP_CLASS` at level 1 (presence), no new
classification path needed. **An emitter must never lower what Petrovich
can see**: if the candidate would have cleared both gates unaided, the
ordinary (unclamped) tier stands -- the bypass is a floor, not a ceiling.
`VisibilityResult.emitter_kind` carries which kind actually bypassed a
gate (`None` when no bypass fired, including when `emitter` was given but
unneeded), for `naked_eye_source.py` to pick the right
`PROVENANCE_EMITTER_*` value and for `DetectionTrace.emitter_kind`/
`threshold_bound="emitter_bypass"` to make a live sortie's "why was that
seen" debrief legible. `emitter` defaults to `None`, a true no-op.

**Resolution vs. salience.** One presence threshold would conflate two
different questions: *can the eye register a mark at all* (resolution)
and *would a lone mark be noticed while scanning* (salience).
`LOWRES_ANGULAR_RADIUS_RAD` is the salience threshold every candidate is
held to by default; `RESOLUTION_ANGULAR_RADIUS_RAD` is the looser
resolution threshold, and this module's optional `group_salient`
parameter (`check_visibility`/`_achieved_tier`) lets a candidate the
caller has separately identified as a member of a cohesive, resolvable
group (`perception.group_salience.group_salient_ids`) be admitted at the
looser threshold instead -- the group supplies the salience a single dot
at that range does not have. Only the presence threshold moves; every
other gate above, and the `class`/`type` thresholds below, are
unaffected.

Pure aside from the LOS gate's `sqlite3.Connection` (the world-model seam,
mirroring `geometry.py`'s own posture) -- no network I/O.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Final

import tuning
from perception import object_model
from perception.association import WorldObjectCandidate
from perception.cockpit_mask import STATION_CO_PILOT, is_visible, mask_for
from perception.detection_trace import (
    DetectionTrace,
    DetectionTraceCollector,
    GateOutcome,
)
from perception.emitters import Emitter
from perception.forest import ForestOcclusion
from perception.gaze import Gaze, within_gaze

# `line_of_sight_clear` is deliberately re-exported into this module's
# namespace, unused by any code below (gate 4 is fail-closed on the live
# verdict). Kept importable here, so `test_visibility.py`'s
# negative-space tests can still `monkeypatch.setattr(visibility,
# "line_of_sight_clear", ...)` and assert it is never invoked -- the
# claim those tests exist to pin.
from perception.geometry import (
    GeoPosition,
    angular_delta_deg,
    bearing_deg,
    body_relative_direction,
    elevation_deg,
    line_of_sight_clear,  # noqa: F401
    range_m,
)
from perception.optics import UNAIDED_OPTIC, Optic, within_optic_fov
from perception.source import OwnshipState


@dataclass
class LiveLosCoverage:
    """Always-on regression guard, not a diagnostic -- deliberately a
    separate mechanism from `DetectionTraceCollector`
    rather than a mode of it, because that collector's whole design
    intent is "a proven no-op unless `--detection-trace` is passed," and
    this counter must be visible on an ordinary sortie with no debugging
    flags set at all. Mutable (not `frozen`): `check_visibility`
    increments it in place every time gate 4 is reached.

    `evaluated` counts every candidate that reached gate 4 (i.e. survived
    gates 0-3). `no_verdict` counts the subset of those where
    `candidate.live_los_clear is None` specifically -- a confirmed
    `False` (blocked) is not a coverage gap and does not increment it.
    `NakedEyePerceptionSource` owns one instance for the lifetime of the
    source; `body.py`'s poll loop reads it after every `poll()` call."""

    evaluated: int = 0
    no_verdict: int = 0


#: **Derived with a flat binocular multiplier of 4.0** -- the worked
#: examples below use `* 4` because that is the arithmetic that produced
#: these three angular-radius values; at query time each threshold is
#: scaled by `optics.Optic`'s per-tier multiplier instead (module
#: docstring, "Per-tier multipliers").
#: `tests/test_vision_calibration.py` checks the values directly.
#:
#: Apparent-angular-radius thresholds (radians) per recognition tier,
#: **calibrated 2026-09-17 against real in-game screenshots** -- see
#: `body-layer/research/2026-09-17-vision-range-calibration-pass2.md` and
#: `tests/fixtures/vision_calibration.json`'s `png-2026-09-17` records.
#: `lowres` is bare existence ("something is there," no class implied);
#: `medres`/`hires` are the classification tiers; `iff` is friend/foe
#: discrimination.
#:
#: **These are not `HelperAI.lua`'s `min_angular_radius` values** (0.0043 /
#: 0.008 / 0.02, Session 5 Finding 3 of `aircraft-layer/research/
#: 2026-09-08-pb1-5-worldobjects-filter-and-ambient-detection.md`). A
#: nine-range screenshot ladder (503 m to 8.89 km, flat desert, clear, four
#: optics per range) showed all three wrong, in *both* directions: ED's
#: classification tiers too generous, its presence tier too strict. Each
#: value below is derived from the observed tier boundary for a 7 m
#: armored vehicle, as `size / boundary * 4`:
#:
#: * `medres` -- class first resolved at 1990 m: `7 / 1990 * 4 = 0.0141`.
#: * `hires` -- type first resolved at 1000 m: `7 / 1000 * 4 = 0.028`.
#: * `lowres` -- presence was still unmistakable at 8.89 km, the farthest
#:   range photographed, so this is an *upper bound* on the threshold, not
#:   a measured boundary: `7 / 8890 * 4 = 0.00315`, rounded to 0.003
#:   (9333 m for a 7 m object). **The real presence limit is further out
#:   than anything tested** -- a longer ladder would push this down again.
#:
#: Presence tier ("something is there"): a *smaller* value here means a
#: *longer* naked-eye presence range (`range = size_m / threshold` under
#: `UNAIDED_OPTIC`), and the default puts the boundary at ~2.3 km for a
#: 7 m vehicle, so `lo` below (not `hi`) is the dangerous direction. See
#: the block above for the calibration this is the `lowres` row of.
#: `lo` is floored at `RESOLUTION_ANGULAR_RADIUS_RAD` (0.00128, defined
#: below in this module) rather than left open, so no override can see a
#: mark the eye cannot physically resolve -- written as the literal
#: `0.00128` rather than a reference to that name because `RESOLUTION_
#: ANGULAR_RADIUS_RAD` is defined later in this file (`tuning.real`'s
#: keyword arguments must be literals the AST-based generator can read;
#: see `generate_defaults.py`'s `_literal`) and because `tuning.real` is
#: itself called before that later assignment executes, so a forward
#: name reference would raise `NameError` at import.
LOWRES_ANGULAR_RADIUS_RAD: Final[float] = tuning.real(
    "perception.visibility.LOWRES_ANGULAR_RADIUS_RAD",
    0.003,
    lo=0.00128,
    hi=0.01,
    status="measured",
)
#: Classification tier ("something is a BMP"): a *smaller* value here means
#: a *longer* naked-eye classification range (`range = size_m / threshold`
#: under `UNAIDED_OPTIC`), and the default puts the boundary at ~0.5 km for
#: a 7 m vehicle, so `lo` below (not `hi`) is the dangerous direction, and
#: `lo` is floored at the same resolution limit as `LOWRES_ANGULAR_RADIUS_RAD`.
#: See the block above for the calibration this is the `medres` row of.
#: That floor is `RESOLUTION_ANGULAR_RADIUS_RAD` (0.00128), for the same
#: reason and under the same literal-not-reference constraint.
MEDRES_ANGULAR_RADIUS_RAD: Final[float] = tuning.real(
    "perception.visibility.MEDRES_ANGULAR_RADIUS_RAD",
    0.014,
    lo=0.00128,
    hi=0.05,
    status="measured",
)
#: Type tier ("that specific BMP variant"): a *smaller* value here means
#: a *longer* naked-eye type-ID range (`range = size_m / threshold`
#: under `UNAIDED_OPTIC`), and the default puts the boundary at ~0.25 km
#: for a 7 m vehicle, so `lo` below (not `hi`) is the dangerous
#: direction. See the block above for the calibration this is the
#: `hires` row of. Unlike the two tiers above, `0.002` already sits
#: above the optical-resolution floor (0.00128), so no change was
#: needed here for that reason; it still permits ~14x past the
#: measured default, which is a product decision about headroom, not a
#: correctness floor, and is left to the pilot.
HIRES_ANGULAR_RADIUS_RAD: Final[float] = tuning.real(
    "perception.visibility.HIRES_ANGULAR_RADIUS_RAD",
    0.028,
    lo=0.002,
    hi=0.08,
    status="measured",
)
#: Not used by this module -- friend/foe discrimination is not this
#: filter's job. Named anyway so the full
#: `min_angular_radius` table is visible in one place.
IFF_ANGULAR_RADIUS_RAD: Final[float] = 0.025

#: **Resolution, not salience** -- the loosest presence-tier threshold any admission path may use, an
#: *upper bound on whether the eye can register a mark at all*, distinct
#: from `LOWRES_ANGULAR_RADIUS_RAD` (whether a *lone* mark would be
#: noticed while scanning -- salience). The dots-off calibration ladder
#: (`body-layer/research/2026-09-22-four-column-calibration-ladder.md`)
#: shows a twelve-unit, 200 m-line group still "barely visible... if I
#: look intently" at the farthest naked-eye rung photographed, 5.44 km,
#: for 7 m vehicles: `7 / 5440 = 0.001287`, rounded to `0.0013` (5385 m
#: for a 7 m object) -- **an upper bound, not a measured boundary**,
#: exactly the same honesty `LOWRES_ANGULAR_RADIUS_RAD` already carries
#: for its own farthest-photographed rung (nothing in the naked-eye
#: column was observed beyond 5.44 km, and the 9.3 km "nothing" rung
#: cannot bound this from the other side -- it is a different target,
#: the S-300 complex, near the ~10.4 km atmospheric limit, so it may be
#: haze rather than acuity).
#:
#: A lone candidate must still clear the tighter `LOWRES_ANGULAR_RADIUS_
#: RAD` (salience) on its own -- this constant only ever relaxes the
#: presence threshold for a candidate `perception.group_salience.
#: group_salient_ids` has separately found to be a member of a cohesive,
#: resolvable group of at least `GROUP_MIN_MEMBERS`; see that module's
#: docstring. `check_visibility`'s `group_salient` parameter selects which
#: of the two thresholds is in effect, in both the admission gate and
#: `_achieved_tier`'s own `presence_threshold_m` -- these two computations
#: must stay arithmetically identical (see `_achieved_tier`'s own
#: docstring), so both read the same `_presence_angular_radius_rad`
#: selection below rather than duplicating the ternary.
#:
#: **Rounded DOWN from 7/5440 = 0.00128676, not up.** 0.0013 puts the
#: boundary at 5385 m -- 55 m SHORT of the 5.44 km rung observed as
#: "admitted (marginal)", so the calibration point it is derived from
#: would fall outside it. `LOWRES_ANGULAR_RADIUS_RAD` above follows the
#: same convention of rounding down for exactly this reason: a threshold
#: derived from an observation must admit that observation, or the derivation
#: is not reproducible from the data it cites. At 0.00128 the boundary is
#: 5469 m and the rung clears.
#:
#: **This value is also copied as a literal into `LOWRES_ANGULAR_RADIUS_
#: RAD`/`MEDRES_ANGULAR_RADIUS_RAD`'s `lo=` bound above** -- a
#: pilot-supplied override of either below this floor would violate
#: `perception.clustering`'s own docstring, which states and relies on
#: `RESOLUTION_ANGULAR_RADIUS_RAD <= LOWRES_ANGULAR_RADIUS_RAD`. Not a
#: name reference because `tuning.real` executes those two assignments
#: before this one, and the generator that renders `defaults.toml` reads
#: `lo=`/`hi=` as AST literals, not names -- if this value ever changes,
#: both copies above must change with it.
RESOLUTION_ANGULAR_RADIUS_RAD: Final[float] = 0.00128

#: The tier this filter gates on. `lowres` over `medres` (user's choice):
#: the channel's *output* need not support a class claim at the gate
#: itself, because classification is a computed function of the achieved
#: tier -- a `lowres`-only detection emits `object_model.DEFAULT_OP_CLASS`
#: at level 1 (presence, "something is there"), not a fabricated class
#: guess. Against gating on `medres` this widens the detection envelope
#: ~1.86x range (~3.5x area) and is the anti-omniscience calibration:
#: Petrovich notices more, further out, and says less about it until it
#: closes.
NAKED_EYE_GATING_ANGULAR_RADIUS_RAD: Final[float] = LOWRES_ANGULAR_RADIUS_RAD
NAKED_EYE_GATING_TIER_NAME: Final[str] = "lowres"

#: Outer range bound, applied regardless of what the angular-radius formula
#: computes for a given object's looked-up size, so a very large object
#: (e.g. a ship, ~28 km from the formula alone) can't produce an absurd
#: detection range.
#:
#: **Not** ED's `scan_rad_around_point` (2500 m): that value would make the
#: cap the dominant term rather than a sanity bound -- it would bind
#: *every* ground vehicle, so the angular-radius size curve would have no
#: effect below it. A live probe found Petrovich detecting units the F10
#: map placed beyond 2500 m, and the pilot seeing targets on screen well
#: before any contact report (`aircraft-layer/research/
#: 2026-09-09-pb15-ambient-callout-live-probe.md`, Finding 5).
#:
#: **10000 m from the screenshot calibration**: the ladder showed a row of
#: ground vehicles plainly visible at 8.89 km, so a tighter cap would
#: suppress detections the player can see -- the no-omniscience invariant
#: run in reverse ("if the player can see a unit, Petrovich should too").
#: 10000 keeps this a sanity bound on the formula's output for very large
#: objects (a ship computes ~133 km from the angular-radius curve alone)
#: without clipping anything the ladder measured. For an ordinary ground
#: vehicle the size curve discriminates at a much shorter range (a 7 m
#: vehicle's naked-eye `lowres` presence threshold is `7 / 0.003 =
#: 2333 m`), so the cap binds only ships and other outsized objects.
#:
#: Still not a measured limit: nothing was photographed beyond 8.89 km, so
#: whether real DCS visibility ends at 10 km, 15 km, or further is unknown.
#:
#: Deliberately decoupled from `association.RANGE_CAP_M` (5000): this one
#: has data behind it and that one does not.
NAKED_EYE_RANGE_CAP_M: Final[float] = 10000.0

#: A filter pass here is structurally weaker evidence than a real HelperAI
#: detection (`association.CONFIDENT_ASSOCIATION_CONFIDENCE = 0.6`) -- there
#: is no real detection-existence signal behind this channel at all, only an
#: ED-model-grounded plausibility filter. Deliberately
#: capped below that value, at every achieved tier (see the three constants
#: below) -- even a `hires`-tier naked-eye pass is still just a visibility
#: filter, never a real detection-existence signal.
#:
#: The confidence table: presence (low) / class (medium) / type (high).
#: This constant is the `medres`/class-tier value, named for the channel
#: rather than the tier; the other two tiers get their own constants
#: immediately below.
NAKED_EYE_VISIBILITY_CONFIDENCE: Final[float] = 0.4

#: Level-1 (presence) tier confidence -- "something is there," the weakest
#: claim in the lattice.
NAKED_EYE_PRESENCE_CONFIDENCE: Final[float] = 0.2

#: Level-3 (type) tier confidence -- the closest, most specific achieved
#: tier. Still below `association.CONFIDENT_ASSOCIATION_CONFIDENCE = 0.6`
#: (see above): a close, clear naked-eye look is still not a real HelperAI
#: detection-existence signal.
NAKED_EYE_TYPE_CONFIDENCE: Final[float] = 0.55


def _presence_angular_radius_rad(
    base_angular_radius_rad: float, group_salient: bool
) -> float:
    """The effective presence-tier angular-radius threshold for one
    candidate -- `RESOLUTION_ANGULAR_RADIUS_RAD` (looser, group-admitted)
    when `group_salient`, else `base_angular_radius_rad` unchanged.

    The one function both of `check_visibility`'s presence-threshold
    computations call, so they can never drift out of sync with each
    other (see `_achieved_tier`'s own docstring on why that arithmetic
    identity is load-bearing): `check_visibility`'s admission gate passes
    `NAKED_EYE_GATING_ANGULAR_RADIUS_RAD` as `base_angular_radius_rad`,
    `_achieved_tier`'s own `presence_threshold_m` passes
    `LOWRES_ANGULAR_RADIUS_RAD` -- the same value by definition
    (`NAKED_EYE_GATING_ANGULAR_RADIUS_RAD = LOWRES_ANGULAR_RADIUS_RAD`),
    so both resolve identically for any given `group_salient`."""
    return RESOLUTION_ANGULAR_RADIUS_RAD if group_salient else base_angular_radius_rad


@dataclass(frozen=True, slots=True)
class VisibilityResult:
    """The outcome of a successful `check_visibility()` call -- always
    carries the exact (un-quantised) geometry; `check_visibility()` returns
    `None` instead of this type when any gate fails (see module docstring).
    Output quantisation to ED's ambient-callout vocabulary is
    `naked_eye_source.py`'s job, not this module's -- see that module's
    docstring.

    `tier` and `confidence` are the *achieved* recognition tier, not the
    flat `NAKED_EYE_GATING_TIER_NAME`: a candidate that clears the gate can still resolve closer-in to `hires`
    (and its higher confidence) if it is near enough, independent of what
    tier the gate itself is set to. `naked_eye_source.py` maps `tier` onto a
    lattice level/value; this module only computes the geometry.

    `emitter_kind` is the `perception.emitters.EmitterKind` value whose bypass actually
    admitted this candidate past gate 3 or gate 5, or `None` when no bypass
    fired -- including the case where an `Emitter` was passed in but the
    candidate cleared both gates unaided (module docstring's "must never
    lower what Petrovich can see" rule), and the default case where no
    `Emitter` was passed in at all. `None` here is also what keeps `tier`
    at its ordinary, unclamped value."""

    bearing_deg: float
    range_m: float
    tier: str
    confidence: float
    emitter_kind: str | None = None


def _aspect_deg(
    candidate_heading_true_deg: float | None, candidate_bearing_deg: float
) -> float | None:
    """The angle between the candidate's heading and the observer-to-
    candidate bearing, wrapped to `[0, 180]` -- 0 deg means the candidate is
    viewed from directly ahead or astern (its heading is aligned with, or
    opposite to, the line of sight), 90 deg means broadside.
    `None` whenever the candidate's heading is unknown this tick
    (`WorldObjectCandidate.heading_true_deg`'s tri-state contract) -- never
    guessed, since a wrong guess here would fabricate a specific aspect
    `object_model.apparent_extent_m` would then silently trust."""
    if candidate_heading_true_deg is None:
        return None
    delta = (candidate_heading_true_deg - candidate_bearing_deg + 180.0) % 360.0 - 180.0
    return abs(delta)


def tier_ranges(
    *,
    presence_size_m: float,
    recognition_extent_m: float,
    optic: Optic = UNAIDED_OPTIC,
    distinctiveness: float = 1.0,
    group_salient: bool = False,
    light_factor: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> tuple[float, float, float]:
    """The three tier thresholds in metres -- `(presence, class, type)` --
    for one object seen through one instrument.

    Shared by `_achieved_tier` and a second caller that needs the
    *thresholds* rather than the achieved tier: deciding whether binoculars are worth
    raising is the question "would this contact identify at this range
    through that instrument, when it does not through this one", which is
    a comparison of two type thresholds.

    **Shared rather than reimplemented, deliberately.** The chained
    `min()`s are what make `type <= class <= presence` structural; a policy
    that recomputed them from the same constants would be one refactor away
    from disagreeing with what the eye actually does, and the disagreement
    would present as Petrovich raising binoculars for contacts he then
    cannot resolve -- a behaviour nobody would trace back to a duplicated
    formula.

    **The sanity bound is `optic.range_cap_m`, defaulting to
    `NAKED_EYE_RANGE_CAP_M`** -- `optic.range_cap_m`'s own docstring. Resolved here
    rather than read as a bare module constant so the two sight optics'
    20 km figure flows through this one formula rather than needing a
    second copy of the clamp.

    **`light_factor` is `(presence, class, type)`, multiplying each threshold the
    same way `optic.presence_range_mult`/`class_range_mult`/
    `type_range_mult` already do** -- the single choke point every
    "is it worth raising this instrument" decision in `belief.optic_policy`
    reads (this module's "Composes six independent plausibility gates"
    framing: a condition multiplier belongs here, never as a bespoke
    per-decision branch). The default `(1.0, 1.0, 1.0)` is a true no-op;
    real values come from `perception.light_level.light_factor`."""
    range_cap_m = (
        optic.range_cap_m if optic.range_cap_m is not None else NAKED_EYE_RANGE_CAP_M
    )
    presence_light, class_light, type_light = light_factor
    presence_threshold_m = min(
        range_cap_m,
        (
            presence_size_m
            / _presence_angular_radius_rad(LOWRES_ANGULAR_RADIUS_RAD, group_salient)
        )
        * optic.presence_range_mult
        * presence_light,
    )
    class_threshold_m = min(
        presence_threshold_m,
        (recognition_extent_m / MEDRES_ANGULAR_RADIUS_RAD)
        * optic.class_range_mult
        * distinctiveness
        * class_light,
    )
    type_threshold_m = min(
        class_threshold_m,
        (recognition_extent_m / HIRES_ANGULAR_RADIUS_RAD)
        * optic.type_range_mult
        * type_light,
    )
    return presence_threshold_m, class_threshold_m, type_threshold_m


def _achieved_tier(
    range_m: float,
    presence_size_m: float,
    recognition_extent_m: float,
    optic: Optic = UNAIDED_OPTIC,
    distinctiveness: float = 1.0,
    group_salient: bool = False,
    light_factor: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> tuple[str, float]:
    """The tightest recognition tier `range_m` still satisfies, and that
    tier's confidence (presence low / class medium / type high).

    **`group_salient` relaxes only
    the `presence` threshold**, from `LOWRES_ANGULAR_RADIUS_RAD`
    (salience -- would a lone mark be noticed) to the looser
    `RESOLUTION_ANGULAR_RADIUS_RAD` (resolution -- can the eye register a
    mark at all) via `_presence_angular_radius_rad`, when this candidate
    is a member of a cohesive, resolvable group
    (`perception.group_salience.group_salient_ids`). `class`/`type`
    thresholds are untouched -- a group supplies mass and cohesion, not
    resolved shape detail, so recognition still needs its own
    `recognition_extent_m`/`distinctiveness` regardless of group
    membership. Default `False`.

    **`optic`'s three per-tier multipliers, and `distinctiveness` -- the
    clamp that is this model's main evidence for infantry and radar
    dishes:**

        presence = presence_size_m / LOWRES_ANGULAR_RADIUS_RAD * optic.presence_range_mult
        class    = min(presence, recognition_extent_m / MEDRES_ANGULAR_RADIUS_RAD
                                  * optic.class_range_mult * distinctiveness)
        type     = min(class, recognition_extent_m / HIRES_ANGULAR_RADIUS_RAD
                               * optic.type_range_mult)

    Each threshold is chained through `min()` against the tier above it
    (and, for `presence`, against `NAKED_EYE_RANGE_CAP_M`) rather than
    capped independently -- this is what makes tier monotonicity
    (`type <= class <= presence`) a structural guarantee rather than
    something that has to be separately checked and clamped: a distinctive
    object's raw class/type figure can run past its own presence range
    (an infantryman classifies as easily as he is detected), and chaining
    the `min()`s is what stops that from inverting the ladder.
    `distinctiveness` deliberately does **not** appear in the `type`
    threshold -- measured 0.2 km infantry type range against 0.6 km
    presence is a third, not equal, so a specific-type identification
    still needs resolved detail that a distinctive silhouette alone does
    not buy (`body-layer/research/2026-09-21-slice2-model-decisions.md`'s
    "one row does not fit" note has the one measurement this still
    doesn't explain).

    **Two different size measures, deliberately, per `body-layer/research/
    2026-09-21-aspect-magnification-and-distinctiveness.md` Finding 1 --
    do not unify them.** A four-instrument BTR-60 measurement
    found presence identical at every aspect tested (1.00x ratio, 90 deg
    vs. 0/20 deg AOB, in all three instruments) while class/type moved
    1.33x-2.31x. Physically: detection is a contrast event against terrain,
    driven by presented area, not by which silhouette the object happens to
    turn; recognition is a shape event and needs the shape. So:

    - `presence_size_m` (aspect-invariant, `profile.size_m`) drives the
      `presence` threshold above -- and must be the exact same value
      `check_visibility`'s own range-admission gate uses, so a candidate
      can never be admitted by the gate and then fail to achieve even
      `lowres` here, or the reverse. This is why the `presence` threshold
      is computed explicitly below rather than left as an implicit
      "anything that reaches this point" fallback: an explicit,
      self-contained computation is the only way this function can't
      silently drift out of sync with the gate's own arithmetic if either
      is edited later.
    - `recognition_extent_m` (aspect-aware, `object_model.apparent_extent_m`)
      drives `class`/`type` -- where the measured aspect effect actually
      belongs.

    The final fallback return (range beyond even the `lowres` threshold) is
    unreachable from `check_visibility` -- its own gate already drops
    anything beyond that exact threshold before calling this function --
    but is kept as an explicit, best-effort `lowres` result rather than a
    crash, since `test_vision_calibration.py` calls this function directly
    against screenshot ground truth without going through that gate."""
    presence_threshold_m, class_threshold_m, type_threshold_m = tier_ranges(
        presence_size_m=presence_size_m,
        recognition_extent_m=recognition_extent_m,
        optic=optic,
        distinctiveness=distinctiveness,
        group_salient=group_salient,
        light_factor=light_factor,
    )
    if range_m <= type_threshold_m:
        return "hires", NAKED_EYE_TYPE_CONFIDENCE
    if range_m <= class_threshold_m:
        return "medres", NAKED_EYE_VISIBILITY_CONFIDENCE
    if range_m <= presence_threshold_m:
        return "lowres", NAKED_EYE_PRESENCE_CONFIDENCE
    # Beyond even the presence threshold -- unreachable from
    # check_visibility itself (its own gate already dropped this candidate
    # at the identical presence_size_m-derived threshold before calling
    # this function), but test_vision_calibration.py calls this function
    # directly against screenshot ground truth without going through that
    # gate. Explicit best-effort fallback rather than a crash, matching
    # this function's pre-existing contract of always returning a tier.
    return "lowres", NAKED_EYE_PRESENCE_CONFIDENCE


def check_visibility(
    ownship: OwnshipState,
    candidate: WorldObjectCandidate,
    conn: sqlite3.Connection,
    theatre: str,
    *,
    optic: Optic | None = None,
    gaze: Gaze | None = None,
    trace: DetectionTraceCollector | None = None,
    group_salient: bool = False,
    live_los_coverage: LiveLosCoverage | None = None,
    forest: ForestOcclusion | None = None,
    emitter: Emitter | None = None,
    light_factor: tuple[float, float, float] = (1.0, 1.0, 1.0),
    station: str = STATION_CO_PILOT,
) -> VisibilityResult | None:
    """Run `candidate` through all six gates: gaze, cockpit mask, per-optic
    field of view, angular-radius
    range, terrain LOS, forest occlusion (see module docstring for all but
    the first). Returns `None` on the first failing gate -- cheap geometric
    checks (gaze, cockpit mask, FOV, angular-radius range) before the two
    DB-touching checks (terrain LOS, forest), mirroring
    `association.associate()`'s own cheap-before-expensive ordering; gaze
    goes first among the cheap ones (module docstring, gate 0).

    `station` selects which crew station's occlusion mask the cockpit-mask
    gate applies -- `mask_for(station)`. Defaults to
    `STATION_CO_PILOT`.

    `forest` (`perception.forest.ForestOcclusion`) defaults to `None` -- a
    true no-op, same additive pattern as `trace`/`live_los_coverage`;
    `NakedEyePerceptionSource` passes its own. When set, it is consulted
    **last**, gate 5, after terrain LOS -- it is
    the only remaining DB-touching test in the chain, so only candidates
    that already cleared every cheaper gate (gaze, mask, FOV, range/size,
    terrain LOS) pay for it. `conn`/`theatre` are parameters of this
    function but unused by any gate (gate 4 is fail-closed on the live
    verdict -- see its own note below); the forest gate deliberately reads
    its connection from `forest.conn`, not from this function's own
    `conn`, rather than reviving those unused parameters.

    `group_salient` (default `False`) relaxes the
    angular-radius range gate's presence threshold from
    `LOWRES_ANGULAR_RADIUS_RAD` (salience) to the looser
    `RESOLUTION_ANGULAR_RADIUS_RAD` (resolution) when the caller has
    separately determined this candidate is a member of a cohesive,
    resolvable group (`perception.group_salience.group_salient_ids`) --
    the caller resolves group membership once per poll, over the whole
    candidate list, exactly as it already resolves a per-candidate `gaze`
    one line above the call to this function. Every other gate (cockpit
    mask, optic FOV, gaze, terrain LOS) is unaffected -- group salience
    supplies mass and cohesion, not a wider field of view or an X-ray
    through terrain.

    `gaze` defaults to `None` -- no restriction. A caller resolves the effective
    per-candidate gaze *before* calling this function (`perception.gaze.
    gaze_for`, which also implements the peripheral-stimulus bypass) --
    this function only ever applies whatever `Gaze | None` it is handed.
    `gaze.center_azimuth_deg` (or `0.0` if `gaze is None`) also becomes the
    boresight `within_optic_fov` is tested against below -- an optic is
    pointed by the head, not bolted to the airframe (`optics.py`'s own
    docstring), so the optic FOV cone follows wherever the gaze is
    currently centred.

    `optic` defaults to `optics.UNAIDED_OPTIC` (module docstring: naked eye
    is the default). Accepted as `None` and resolved inside this function
    rather than as a literal `Optic = UNAIDED_OPTIC` default expression;
    calling `check_visibility(...)` with no `optic` argument is the same as
    passing `UNAIDED_OPTIC` explicitly, which is what the regression test
    pins.

    The FOV gate is a cone on top of the cockpit mask, not a replacement
    for it -- an optic can only narrow what the mask already admits.
    `UNAIDED_OPTIC` carries a real 90-degree half-angle, so the gate is
    live for the default path too (see `optics.py`'s own docstring: it is
    a true 90-degree *separation* bound, not a restatement of the gaze
    gate's azimuth-only +/-90).

    `trace` (`perception.detection_trace`) is additive and defaults
    to `None` -- a true no-op, same pattern `speech_client`
    already uses elsewhere in this codebase. When set, records exactly one
    `DetectionTrace` entry per call, at whichever gate decided this
    candidate's fate (or `ADMITTED` if it cleared all four) -- see that
    module's docstring for why `range_threshold_m`/`threshold_bound` are
    always populated regardless of which gate fired. Tracing does not
    change this function's return value or gate order.

    `emitter` (`perception.emitters.Emitter`) defaults to `None` -- a true no-op, same
    additive pattern as `trace`/`forest` above. See module docstring's
    "Emitter bypass" section for exactly which two gates it can bypass
    (3 and 5, only when they would otherwise reject) and the tier clamp
    that keeps the bypass detection-only.

    `light_factor` defaults to `(1.0, 1.0, 1.0)` -- a true no-op, threaded
    straight through to `_achieved_tier`'s own `tier_ranges()` call below
    **and** applied to this function's own `size_curve_threshold_m`
    (gate 3's range-admission bound) by its `presence` component. Both
    must move together: `size_curve_threshold_m` and `tier_ranges()`'s
    own presence threshold are the same quantity computed twice
    (`_achieved_tier`'s own docstring explains why they must stay equal),
    so a light factor that shrank one without the other would admit a
    candidate past gate 3 at the unlit range and then let it fall through
    `_achieved_tier`'s "beyond even lowres" fallback to a detection it
    should not have gotten.

    **Gate 4 (terrain LOS), fail-closed:** `candidate.live_los_clear` (a
    DCS-driven, true-to-true verdict joined onto the candidate upstream,
    `naked_eye_source.py`) is the *only* signal this gate consults --
    `None` (no live verdict this poll) rejects exactly like a confirmed
    `False`, rather than falling back to world-model's offline
    `line_of_sight_clear` primitive, which is never called from this
    function. See
    `WorldObjectCandidate.live_los_clear`'s own docstring for the tri-state
    contract. `live_los_coverage`, if given, counts every candidate that
    reaches this gate and how many of those carried no live verdict -- see
    `LiveLosCoverage`'s own docstring just above this function.

    **The trace reports the threshold the gate applied.** The traced
    `range_threshold_m` uses `optic.presence_range_mult`, same as the
    admission gate, so it is by construction the one the gate used; and
    the FOV gate records `GateOutcome.OPTIC_FOV` like every other gate,
    keeping the one-entry-per-call invariant."""
    if optic is None:
        optic = UNAIDED_OPTIC

    observer = GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m)
    target = GeoPosition(x=candidate.x, z=candidate.z, alt_m=candidate.alt_m)

    candidate_bearing_deg = bearing_deg(observer, target)
    candidate_range_m = range_m(observer, target)
    profile = object_model.profile_for(candidate.object_type)
    aspect_deg = _aspect_deg(candidate.heading_true_deg, candidate_bearing_deg)
    recognition_extent_m = object_model.apparent_extent_m(profile, aspect_deg)
    # The range-admission gate (and, below, the lowres/presence tier) use
    # the aspect-INVARIANT profile.size_m, not the aspect-aware extent
    # above -- `body-layer/research/2026-09-21-aspect-magnification-and-
    # distinctiveness.md` Finding 1 measured presence identical at every
    # aspect (1.00x ratio across three instruments), while only class/type
    # moved with aspect. See `_achieved_tier`'s own docstring for the full
    # reasoning; the two size measures must not be unified.
    effective_gating_angular_radius_rad = _presence_angular_radius_rad(
        NAKED_EYE_GATING_ANGULAR_RADIUS_RAD, group_salient
    )
    size_curve_threshold_m = (
        (profile.size_m / effective_gating_angular_radius_rad)
        * optic.presence_range_mult
        * light_factor[0]
    )
    # `optic.range_cap_m`, defaulting to `NAKED_EYE_RANGE_CAP_M` -- the
    # same resolution `tier_ranges` performs, kept in sync by construction:
    # a 9K113-narrow candidate past 10 km
    # must not be admitted by the player-bubble cone (`association.
    # filter_player_bubble`'s `sight_cone`) only to be clamped back and
    # rejected here by a cap that never learned about the sight.
    optic_range_cap_m = (
        optic.range_cap_m if optic.range_cap_m is not None else NAKED_EYE_RANGE_CAP_M
    )
    range_threshold_m = min(optic_range_cap_m, size_curve_threshold_m)
    if optic_range_cap_m <= size_curve_threshold_m:
        threshold_bound = "range_cap"
    elif group_salient:
        # The relaxed (RESOLUTION, not LOWRES) threshold was the binding
        # term -- detection traces can show *why* a distant candidate was
        # admitted, distinct from
        # an ordinary size-curve admission at the tighter salience
        # threshold.
        threshold_bound = "group_resolution"
    else:
        threshold_bound = "size_curve"

    def _record(
        outcome: GateOutcome,
        achieved_tier: str | None = None,
        emitter_kind: str | None = None,
    ) -> None:
        if trace is None:
            return
        trace.record(
            DetectionTrace(
                object_id=candidate.object_id,
                object_type=candidate.object_type,
                t_sim=ownship.t_sim,
                true_bearing_deg=candidate_bearing_deg,
                true_range_m=candidate_range_m,
                true_elevation_deg=elevation_deg(observer, target),
                range_threshold_m=range_threshold_m,
                threshold_bound=threshold_bound,
                outcome=outcome,
                achieved_tier=achieved_tier,
                optic=optic.name,
                emitter_kind=emitter_kind,
            )
        )

    body_direction = body_relative_direction(
        observer,
        target,
        heading_true_deg=ownship.heading_true_deg,
        pitch_deg=ownship.pitch_deg,
        bank_deg=ownship.bank_deg,
    )

    if gaze is not None and (
        not within_gaze(gaze, body_direction.azimuth_deg)
        or gaze.azimuth_limit_deg is not None
        and angular_delta_deg(body_direction.azimuth_deg, gaze.azimuth_limit_deg[0])
        > gaze.azimuth_limit_deg[1]
        or gaze.world_azimuth_limit_deg is not None
        and angular_delta_deg(candidate_bearing_deg, gaze.world_azimuth_limit_deg[0])
        > gaze.world_azimuth_limit_deg[1]
        or gaze.elevation_limits_deg is not None
        and not gaze.elevation_limits_deg[0]
        <= body_direction.elevation_deg
        <= gaze.elevation_limits_deg[1]
    ):
        _record(GateOutcome.GAZE)
        return None

    station_mask = mask_for(station)
    if not is_visible(
        station_mask, body_direction.azimuth_deg, body_direction.elevation_deg
    ):
        _record(GateOutcome.COCKPIT_MASK)
        return None

    boresight_azimuth_deg = gaze.center_azimuth_deg if gaze is not None else 0.0
    boresight_elevation_deg = gaze.center_elevation_deg if gaze is not None else 0.0
    if not within_optic_fov(
        optic,
        boresight_azimuth_deg,
        body_direction.azimuth_deg,
        body_direction.elevation_deg,
        boresight_elevation_deg=boresight_elevation_deg,
    ):
        _record(GateOutcome.OPTIC_FOV)
        return None

    # The range/size gate is bypassed when an `emitter` was resolved for
    # this candidate AND it would otherwise have failed -- the player
    # bubble (`association.filter_player_bubble`, applied upstream) remains
    # the only range bound in that case. When no `emitter` is given, or the
    # candidate clears this threshold unaided, the bypass plays no part.
    range_bypassed = False
    if candidate_range_m > range_threshold_m:
        if emitter is None:
            _record(GateOutcome.RANGE_OR_SIZE)
            return None
        range_bypassed = True

    # Fail-closed: a live, DCS-driven verdict (true position to true position, computed
    # collector-side) is the only verdict this gate consults. `None` means
    # no live verdict this poll (feed absent, this unit outside the queried
    # wedge, or too stale) and is treated identically to a confirmed
    # `False` -- Python's falsiness already does this, so there is no
    # separate `is None` branch. World-model's offline `line_of_sight_clear`
    # primitive is not reachable from this live gate at all; it stays
    # importable for `replay.py` and offline fixtures only.
    if live_los_coverage is not None:
        live_los_coverage.evaluated += 1
        if candidate.live_los_clear is None:
            live_los_coverage.no_verdict += 1
    if not candidate.live_los_clear:
        _record(GateOutcome.TERRAIN_LOS)
        return None

    # Gate 5, last in the chain: a unit inside a mapped forest polygon is not detected, flat and
    # binary, no directionality, no altitude term -- see module docstring
    # and `forest.py`'s own docstring for why `None` is deliberately not
    # treated as forest. `forest is None` is a true no-op.
    #
    # Emitter bypass: on the same "only if it would otherwise have
    # rejected" rule as gate 3 above
    # -- *"bright flashes through trees and tracer fire raising from the
    # forest"*. A unit firing from inside a mapped forest is seen as
    # *something* emitting there, never resolved through the canopy (the
    # tier clamp below is what enforces that, not this gate).
    forest_bypassed = False
    if forest is not None and forest.occluded(candidate.x, candidate.z):
        if emitter is None:
            _record(GateOutcome.FOREST)
            return None
        forest_bypassed = True

    # The tier clamp -- the invariant that makes this detection-only
    # (module docstring's "Emitter bypass" section). Whenever either
    # bypass above actually fired, the achieved tier is forced to the
    # lowest ("presence") tier regardless of range or size, and
    # `_achieved_tier` is never called; otherwise this is byte-identical
    # to every caller that predates `emitter`.
    emitter_kind: str | None = None
    if range_bypassed or forest_bypassed:
        assert emitter is not None  # only set True when `emitter` is not None
        achieved_tier = NAKED_EYE_GATING_TIER_NAME
        achieved_confidence = NAKED_EYE_PRESENCE_CONFIDENCE
        emitter_kind = emitter.kind.value
        threshold_bound = "emitter_bypass"
    else:
        achieved_tier, achieved_confidence = _achieved_tier(
            candidate_range_m,
            profile.size_m,
            recognition_extent_m,
            optic,
            object_model.distinctiveness_of(profile),
            group_salient,
            light_factor,
        )
    _record(
        GateOutcome.ADMITTED, achieved_tier=achieved_tier, emitter_kind=emitter_kind
    )
    return VisibilityResult(
        bearing_deg=candidate_bearing_deg,
        range_m=candidate_range_m,
        tier=achieved_tier,
        confidence=achieved_confidence,
        emitter_kind=emitter_kind,
    )
