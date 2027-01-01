"""The `PerceptionSource` interface: the seam every concrete perception tier
(Tier 1 real Petrovich feed, Tier 3 ground-truth proxy) implements, so the
choice of tier is a config choice, not a rewrite trigger.

`poll()` deliberately takes only `(now_sim, ownship_state)` — a concrete
source is responsible for fetching whatever tier-specific data it needs on
its own (a Petrovich `list_indication` feed, or the aircraft layer's
`world_objects` endpoint via `aircraft_client.AircraftLayerClient`), usually
through an injected client a test can swap for a fixture-backed fake. This
keeps `replay.py`'s harness generic: it only has to drive the ownship half
of the loop, never any one tier's payload shape.

`Observation` here is the tier-independent observation schema — the
fields every tier can fill in without knowing about contact association.
`contact_id` is always `None` from a `PerceptionSource.poll()` call;
association happens downstream, in `belief/`.

`source` is a plain `str`, not a closed `Literal`/enum: two concrete tiers
exist (`hybrid_source.SOURCE_PETROVICH_DETECTION_ASSOCIATED`, defined in
that module, and `SOURCE_NAKED_EYE_VISUAL_FILTERED` below), which is not
enough of a settled set to justify closing the type -- revisit if a third
tier ships.

`SOURCE_NAKED_EYE_VISUAL_FILTERED` is documented here rather than in
`naked_eye_source.py` (unlike `hybrid_source.py`'s own
`SOURCE_PETROVICH_DETECTION_ASSOCIATED`) -- `naked_eye_source.py` imports
it from here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Final, Protocol, runtime_checkable

#: `perception.naked_eye_source.NakedEyePerceptionSource`'s `Observation.
#: source` value -- see module docstring for why this constant lives here
#: rather than in that module.
SOURCE_NAKED_EYE_VISUAL_FILTERED: Final[str] = "naked_eye_visual_filtered"
#: Independent statistical estimate from one simulated wingman.
SOURCE_WINGMAN_VISUAL: Final[str] = "wingman_visual"
SOURCE_PETROVICH_RADIO: Final[str] = "petrovich_radio"

#: Per-source `Observation.id` prefixes. `HybridPerceptionSource` and
#: `NakedEyePerceptionSource` each mint ids from their own per-instance
#: counter (`f"{prefix}_{count}"`) -- without a distinct prefix per source,
#: two independently-numbered `"OBS_1"`s from the two channels would collide
#: in an append-only observation log keyed by id (`belief.contacts.
#: ContactStore`), silently overwriting one another. Declared here rather
#: than in each source module, mirroring `SOURCE_NAKED_EYE_VISUAL_FILTERED`
#: above -- both sources import both their `source` value and their id
#: prefix from this one shared home.
OBSERVATION_ID_PREFIX_HYBRID: Final[str] = "HYBRID_OBS"
OBSERVATION_ID_PREFIX_NAKED_EYE: Final[str] = "NAKEDEYE_OBS"


@dataclass(frozen=True, slots=True)
class OwnshipState:
    """Ownship kinematic state at one instant, in the units `perception`
    works in throughout: DCS x/z metres, altitude metres, true heading in
    **degrees** (not the aircraft-layer wire format's radians -- see
    `from_telemetry_dict`).

    `pitch_deg`/`bank_deg` are also degrees, same unit-conversion rule as `heading_true_deg` -- the wire
    format (`aircraft-layer/src/schema/__init__.py`'s `TelemetrySample.
    pitch_rad`/`bank_rad`) is radians, this dataclass is not. Unlike
    heading, neither is wrapped to `[0, 360)`: both are small, signed,
    physically-bounded angles (nose up/down, roll left/right), and wrapping
    would corrupt that sign. Both default to `0.0` (level, unbanked) for
    constructors that do not set them (test fixtures included); only
    `from_telemetry_dict` (a live/replay telemetry read) ever supplies a
    real, non-zero value.

    Sign convention: standard aviation -- positive `pitch_deg` = nose up,
    positive `bank_deg` = right bank (right wing down).

    **Both signs confirmed against DCS by the user, 2026-09-17** -- right
    bank is positive, left bank negative; pitch down is negative, up
    positive. An inverted *bank* sign would fail *dangerous* rather than
    fail-safe, silently swapping which side Petrovich gains visibility on
    during a turn. (Consistent with independent evidence: a parked,
    zero-airspeed telemetry sample reads `pitch_rad=+0.0482` (+2.76 deg),
    an airframe sitting slightly nose-up on its gear.)

    No unit test can verify this wire contract -- every test necessarily
    exercises the code's own convention against itself -- so it comes from
    a real observation. What the tests *do* pin is that the code stays
    consistent with the confirmed convention: `test_geometry.py`'s
    `test_body_relative_direction_bank_rotates_elevation_into_azimuth` at
    the rotation level, and `test_visibility.py`'s
    `test_banking_right_lifts_a_right_side_contact_but_banking_left_does_not`
    at the gate level (the latter deliberately asymmetric, since a
    directly-below contact rotates the same way under either sign once
    `is_visible` folds azimuth through `abs()`).

    If a future DCS change ever inverts this, the fix is a single negation
    where the field is read from the wire, not a change to the geometry."""

    t_sim: float
    x: float
    z: float
    alt_m: float
    heading_true_deg: float
    pitch_deg: float = 0.0
    bank_deg: float = 0.0

    #: Height above the ground below, metres (`TelemetrySample.
    #: altitude_agl_m`). `alt_m` is MSL, which is the right frame for
    #: comparing ownship against a contact's own altitude.
    #:
    #: **The binocular search needs the other one.** How far below the
    #: horizon a patch of ground at range R sits is `atan(agl / R)`, and
    #: over high terrain MSL is not even close -- a sweep aimed with MSL
    #: over a 1500 m plateau would point at the sky. Defaults to `0.0` for
    #: constructors that do not set it (test fixtures included); only
    #: `from_telemetry_dict` supplies a real value.
    alt_agl_m: float = 0.0

    #: DCS's own type name of the player aircraft, as the ownship line
    #: carries it (`TelemetrySample.aircraft_type`); `None` when not sent.
    #: Raw, per sample: the runner latches it once per mission (BL-18).
    aircraft_type: str | None = None

    @staticmethod
    def from_telemetry_dict(data: dict[str, Any]) -> OwnshipState:
        """Convert one aircraft-layer `GET /telemetry/latest` JSON object
        (`aircraft-layer/src/schema/__init__.py`'s `TelemetrySample.to_dict`
        shape) into an `OwnshipState`. Mirrors `TelemetrySample.from_dict`'s
        own naming, on the consuming side of the seam.

        Raises `KeyError`/`TypeError` on a malformed dict -- callers that
        read straight from the network (`body.py`) are expected to treat
        those as a dropped/skipped poll, the same way
        `collector.server._handle_line` drops a malformed telemetry line
        rather than crashing the export loop.
        """
        return OwnshipState(
            t_sim=float(data["dcs_model_time_s"]),
            x=float(data["position_x_m"]),
            z=float(data["position_z_m"]),
            alt_m=float(data["altitude_msl_m"]),
            heading_true_deg=math.degrees(float(data["heading_true_rad"])) % 360.0,
            pitch_deg=math.degrees(float(data["pitch_rad"])),
            bank_deg=math.degrees(float(data["bank_rad"])),
            alt_agl_m=float(data["altitude_agl_m"]),
            aircraft_type=_aircraft_type(data.get("aircraft_type")),
        )


def _aircraft_type(raw: Any) -> str | None:
    return raw if isinstance(raw, str) and raw else None


@dataclass(frozen=True, slots=True)
class PositionUncertainty:
    """One look's own honest statement of its position error, in metres, as
    an elongated ellipse oriented along that look's own line of sight.
    Perceived
    metadata -- a channel's own declared estimate of how wrong its own
    report might be -- identical footing to `count_bucket`/`apparent_
    motion`/`classification_level` on `Observation`, never a truth field: a
    concrete source computes both fields from its own honest error model
    (`perception.estimation`), never from anything DCS-truth-derived beyond
    what the perceived bearing/range already carry.

    `sigma_cross_m` -- 1-sigma error perpendicular to the line of sight
    (bearing error turned into metres at the observation's own true range).
    `sigma_down_m` -- 1-sigma error along the line of sight (range error).
    Both are declared at the observation's own true range; `belief.
    position_belief` is what turns this pair into a 2x2 covariance oriented
    along `Observation.bearing_deg`/`Percept.bearing_deg`.

    `sigma_down_stable_m`/`optic_class`: `sigma_down_m` is the look's
    *total* down-range sigma; `sigma_down_stable_m` is the
    portion of it that is geometry-correlated rather than redrawn every
    look (`perception.estimation.stable_down_sigma_m`) -- what `belief.
    position_belief.correlated_innovation` needs to know how much of this
    look's error a *different* look, at a related geometry, plausibly
    shares. `optic_class` is the active optic's own `Optic.name` -- the
    field-seed key that makes two looks through different optics
    independent (module docstring of `perception.estimation`). Both
    perceived metadata, same footing as `sigma_cross_m`/`sigma_down_m`:
    a channel's own honest statement of its error model, never a truth
    field. Defaulted (`0.0`/`""`) for construction sites that do not set
    them (test fixtures included); `""` is read by `belief/` as
    "unknown optic," never matching any real optic class, so an
    uninstrumented look is treated as uncorrelated with anything (the
    conservative, wider gate -- `correlated_innovation`'s own docstring)."""

    sigma_cross_m: float
    sigma_down_m: float
    sigma_down_stable_m: float = 0.0
    optic_class: str = ""


@dataclass(frozen=True, slots=True)
class RelativeDirection:
    """One look's ownship-relative offset to a target, carried as an
    offset to be re-rotated against *current* attitude rather than as a
    finished azimuth/elevation. `forward_m`/`right_m`/`up_m` are an
    ownship-frame offset at the observing poll: **yaw removed** (rotated
    by the observing poll's own `Observation.ownship_at_observation.
    heading_true_deg`, the same step 1 `perception.geometry.
    body_relative_direction` performs), but **pitch and bank are NOT
    removed** -- a consumer re-derives the current alignment by undoing
    this yaw rotation with the *observation's own* heading, applying the
    ownship translation since the look, and re-rotating by the *current*
    heading/pitch (bank removed, per `geometry.alignment_direction`).

    Carrying a finished angle instead would go stale fast: a 45-degree
    bank turn at 220 km/h yaws at ~9.2 deg/s, so an azimuth frozen at the
    observing poll (the crew loop polls at 1.0 s) would be up to ~9
    degrees stale one poll later -- nearly twice the 5-degree lined-up
    band. Carrying the offset and re-rotating removes that term entirely;
    what remains is ownship *translation* and target motion, both an order
    of magnitude below the band.

    **The offset is relative on purpose, not a formality.** Nothing here
    is a map coordinate -- a consumer adds ownship's own displacement
    since the observation (a telemetry delta) and rotates, so the channel
    keeps working unchanged if ownship world position is made ambiguous
    (pre-GPS navigation)."""

    forward_m: float
    right_m: float
    up_m: float


@dataclass(frozen=True, slots=True)
class DerivedWorldPosition:
    """A target position derived from bearing/range rather than read
    directly off ground truth. `None` on an `Observation` until a
    concrete source's geometry step has actually computed one."""

    x: float
    z: float
    confidence: float
    method: str


#: `classification_raw`'s specificity, on `belief.classification.
#: SpecificityLevel`'s 0-3 scale -- stated here as a bare `int`, not that
#: enum, because `perception/` must not import `belief/` (production stays
#: upstream of consumption, per this project's module boundary). `2` is that
#: enum's `CLASS` value: a construction site that does not set the field
#: emits a class-level (`OP_*` bucket) claim.
_CLASSIFICATION_LEVEL_CLASS_DEFAULT = 2


@dataclass(frozen=True, slots=True)
class Observation:
    """One tier-independent perception observation -- the return type of
    `PerceptionSource.poll()`. See the module docstring for `contact_id` and
    `source`'s scope.

    `classification_level` is the producing channel's own statement of how
    specific `classification_raw` is (see `_CLASSIFICATION_LEVEL_CLASS_
    DEFAULT` above) -- belief code trusts this rather than re-deriving it by
    parsing `classification_raw`.

    `continues_observation_id` is the object-permanence mechanism: when a
    concrete source
    resolves a DCS `object_id` this poll that it has *ever* previously
    resolved (however long ago, subject to `belief.decay.
    object_id_continuity_valid`'s expiry check on the consuming side), it
    sets this to that prior emission's `Observation.id`. May reference an
    observation from an arbitrary number of polls ago, not necessarily the
    immediately preceding one -- each source's own persistent per-object-id
    map is never cleared mid-session (see `naked_eye_source.py`/
    `hybrid_source.py`). Not a DCS truth field crossing the
    `perception`/`belief` boundary in a new shape: it is exactly the kind of
    `observation_id`-shaped bookkeeping reference `belief.percept.Percept.
    observation_id` legitimately carries -- `object_id` itself never
    leaves `perception/`. `None` when the source resolved no `object_id`
    this poll, or resolved one it has never seen before."""

    id: str
    contact_id: str | None
    t_sim: float
    t_wall: float
    source: str
    classification_raw: str
    bearing_deg: float
    range_m: float
    ownship_at_observation: OwnshipState
    derived_world_position: DerivedWorldPosition | None
    provenance: str
    classification_level: int = _CLASSIFICATION_LEVEL_CLASS_DEFAULT
    continues_observation_id: str | None = None
    #: The ED count-vocabulary bucket name (`perception.clustering.count_bucket_for`) this
    #: observation's own cluster resolved to, or `None` for any source that
    #: does not cluster and so carries no count evidence at all (the
    #: scope/hybrid channel; `belief.contacts.Contact.record` leaves
    #: `cardinality` untouched -- a hold, not a claim of exactly one -- when
    #: this is `None`). Perceived metadata, same footing as `classification_
    #: level`: a channel's own honest statement of how many real objects one
    #: report stands for, not a truth field.
    count_bucket: str | None = None
    #: The movement gate's tri-state verdict (`perception.motion.is_apparently_moving`), the *only* thing
    #: allowed to cross the `perception`/`belief` boundary for movement; the
    #: velocity vector itself never does (that module's own docstring).
    #: `None` is the default and means "not evaluated" (a source that
    #: doesn't compute movement, or no velocity sample was available this
    #: poll) -- unknown, never "stopped", same tri-state discipline as
    #: `is_ownship`/`heading_true_deg` elsewhere in this package.
    apparent_motion: bool | None = None
    #: The channel's own declared error ellipse for this look's
    #: `bearing_deg`/`range_m`. Both concrete sources populate this
    #: unconditionally; `None` is the default only for construction sites
    #: that do not set it (test fixtures included). `belief.percept.percept_of`
    #: carries this straight through -- see that module's own field.
    position_uncertainty: PositionUncertainty | None = None
    #: The DCS-driven, true-to-true LOS verdict (`building_clear and terrain_clear`) joined onto this
    #: observation's own cluster, when every member agrees (including
    #: all-`None`), else `None` -- `apparent_motion`'s own "identical keeps,
    #: disagreement degrades" rule, generalised. `None` is the default and
    #: means "no live verdict" (unknown, never a guessed clear/masked) --
    #: set by `naked_eye_source.py` only for admitted candidates; the hybrid
    #: channel has no geometric gate to source it from and never sets this.
    live_los_clear: bool | None = None
    #: The ownship-relative observation (see `RelativeDirection`'s own
    #: docstring). `None` is the default (construction sites that do not
    #: set it, test fixtures included) and also the
    #: permanent value for a source with no geometric gate to bound it
    #: from, and for a naked-eye candidate that is not currently admitted
    #: with a clear sightline -- see `naked_eye_source.py`'s own
    #: population rule, which is the only place that ever sets this to
    #: something other than `None`.
    relative_direction: RelativeDirection | None = None
    #: `[[BL-B67]]` (single unit, never a cluster) -- the direction to the
    #: one cluster member
    #: nearest this poll's gaze centre, set under exactly the same
    #: conditions as `relative_direction` above (admitted, `live_los_
    #: clear is True`) **and** only while a sight-tier optic is active:
    #: `relative_direction` is the *cluster centroid*, which for a
    #: multi-member cluster lands between its members rather than on any
    #: one of them -- a miss at the ranges a 9K113 run fires at. `None`
    #: is the default and also the permanent value for every source with
    #: no gaze centre to compare against (the hybrid channel), and for a
    #: naked-eye candidate not currently admitted with a clear sightline
    #: through a sight optic -- see `naked_eye_source.py`'s own
    #: population rule, the only place that ever sets this to something
    #: other than `None`.
    aim_unit_direction: RelativeDirection | None = None
    #: A surface cluster's own ground height (`Cluster.centroid_alt_m`, the
    #: members' own mean height -- hybrid emits the matched candidate's
    #: `alt_m`), read at this look only. `None` for every air observation
    #: (flat model) and for construction sites that do not set it. The one fact that lets belief place a
    #: ground unit at its own height instead of the observer's.
    surface_alt_m: float | None = None
    #: A visual channel's noisy altitude estimate in metres MSL, when measured.
    estimated_altitude_m: float | None = None


@runtime_checkable
class PerceptionSource(Protocol):
    """A tier-independent producer of `Observation`s. See the module
    docstring for why `poll()`'s signature is this narrow."""

    def poll(self, now_sim: float, ownship_state: OwnshipState) -> list[Observation]:
        """Return zero or more new `Observation`s as of `now_sim`. Must not
        block indefinitely -- a live-tier implementation is responsible for
        its own network/IO timeouts."""
        ...

    def reset_for_new_mission(self) -> None:
        """Clear whatever dedup/counter state this source carries across
        polls, on a genuine DCS mission (re)start (both sources' dedup
        maps feed the object-permanence shortcut, and a stale entry would
        wrongly correlate a new mission's object id against a prior
        mission's observation). Required state, not an optional hook -- every
        concrete source carries state that would otherwise leak across a
        restart."""
        ...
