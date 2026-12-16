"""`Contact`, `SightingSpan`, `ContactStore` -- `plans/pb2-contact-memory/
plan.md` Stage 1's persistent belief record and its append-only observation
log, extended by Stage 2 with decay-driven certainty and lifecycle events
(`CONTACT_DETECTED`/`CONTACT_LOST`/`CONTACT_REACQUIRED`). BL-4 (`plans/
bl4-attention-events/plan.md`) adds `ContactStore`'s `AttentionArea`
registry and unacknowledged-event queue, and extends `tick` with a third
event kind (`CONTACT_ATTENTION_CHANGED`) plus a per-contact-per-kind
emission cooldown applied to all three kinds -- see `tick`'s own docstring
and `belief.events`'s module docstring for the cooldown's full rationale.

Everything a `Contact` knows comes from a `belief.percept.Percept` --
`ContactStore.ingest` never reads `perception.source.Observation`'s DCS
ground-truth position field or its object id (see `percept.py`'s module
docstring for why that boundary is structural, not a convention to
remember).

`ingest`'s primary contact-identity mechanism, for any re-observation of a
previously-seen object on either perception channel, is now object-
permanence correlation via `Percept.continues_observation_id`
(`plans/contact-duplication-ambiguity-runaway/plan.md`) -- the
spatial/class gate in `belief.association_over_time` is the *exception*
path: founding observations, and reacquisitions where correlation didn't
resolve or has expired (`belief.decay.object_id_continuity_valid`), not the
common case. See `ingest`'s own docstring for the exact decision order.

`ContactStore.tick` is Stage 2's addition: it materialises lifecycle events
purely from `now_sim` (never wall clock, preserving BL-0's replay
determinism) by comparing each contact's freshly computed `belief.decay.
Certainty` against its `last_emitted_certainty`, via `belief.events.
lifecycle_event_kind`. `tick` owns event-id minting and the
`last_emitted_certainty` update; the comparison logic itself lives in
`events.py`, kept pure and store-agnostic -- the same split Stage 1 drew
between `association_over_time.passes_gate` (pure decision) and `ingest`
(bookkeeping).
"""

from __future__ import annotations

import copy
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Final

from belief.association_over_time import (
    contact_growth_rate_mps,
    implied_position,
    passes_gate,
    percept_position_uncertainty,
)
from belief.attention import (
    Attention,
    AttentionArea,
    RelativeSector,
    Sector,
    effective_attention,
    project_relative_area,
)
from belief.cardinality import (
    CARDINALITY_CONTRADICTION_LOCKOUT_S,
    OP_1UNIT,
    CardinalityBelief,
    cardinality_belief_from_bucket_name,
    fold_cardinality,
    new_cardinality_belief,
)
from belief.classification import (
    AIR_DEFENSE_OP_CLASSES,
    CLASSIFICATION_CONTRADICTION_LOCKOUT_S,
    ClassificationBelief,
    SpecificityLevel,
    class_compatibility,
    fold_classification,
    new_classification_belief,
    parent_class_of,
)
from belief.decay import (
    CALLOUT_OBSERVABILITY_GRACE_S,
    LOS_MASK_CONFIRM_S,
    LOST_THRESHOLD_S,
    OBSERVED_WINDOW_S,
    Certainty,
    certainty_of,
    object_id_continuity_valid,
)
from belief.events import (
    CONTACT_ABSENT,
    CONTACT_ATTENTION_CHANGED,
    CONTACT_BURNING_SEEN,
    CONTACT_CARDINALITY_CHANGED,
    CONTACT_CLASSIFICATION_CHANGED,
    CONTACT_ENGAGEMENT_CHANGED,
    CONTACT_FIRING_SEEN,
    CONTACT_MOTION_CHANGED,
    CONTACT_RANGE_CROSSED,
    CONTACT_RELOCATED,
    EVENT_COOLDOWN_S,
    Event,
    EventKind,
    attention_event_kind,
    burning_event_kind,
    cardinality_event,
    classification_event,
    firing_event_kind,
    lifecycle_event_kind,
    motion_event_kind,
)
from belief.expected_area import (
    MAX_OPEN_CHECKS,
    ExpectedAreaCheck,
    b_is_threat,
    eligible_trigger_target,
    merge_echo_or_beside_lost_target,
)
from belief.groups import Group, GroupStore
from belief.motion import MotionBelief, MotionState, fold_motion
from belief.percept import Percept, percept_of
from belief.position_belief import (
    PositionEstimate,
    clamp_fold_displacement,
    clamp_to_detection_envelope,
    fold_position,
)
from belief.range_bands import band_index, edge_between
from belief.threat import envelope_for
from perception.association import RANGE_CAP_M as _HYBRID_RANGE_CAP_M
from perception.cockpit_mask import COCKPIT_MASKS, STATION_CO_PILOT, is_visible
from perception.emitters import EmitterKind

if TYPE_CHECKING:
    # `belief.iff` imports this module; the held map only names the type.
    from belief.iff import IffBelief
from perception.geometry import (
    GeoPosition,
    body_relative_direction,
    range_m,
)
from perception.hybrid_source import SOURCE_PETROVICH_DETECTION_ASSOCIATED
from perception.source import (
    SOURCE_NAKED_EYE_VISUAL_FILTERED,
    Observation,
    OwnshipState,
)
from perception.visibility import NAKED_EYE_RANGE_CAP_M as _NAKED_EYE_RANGE_CAP_M

#: `plans/position-belief-runaway/debug.md` -- the physical detection-range
#: cap `clamp_to_detection_envelope` checks a fused position against,
#: keyed by `Percept.source`. Each concrete channel already enforces its
#: own cap when *admitting* a look (`perception.visibility.check_visibility`
#: for naked-eye, `perception.association.associate` for the scope/hybrid
#: channel) -- this is the same physical bound, reused rather than
#: reinvented, applied to the *fused belief* instead of a single look. An
#: unrecognised source (should not arise; both concrete sources are listed)
#: falls back to the larger of the two -- conservative in the direction of
#: never spuriously rejecting a fusion this module has no data to judge.
_MAX_DETECTION_RANGE_M: Final[dict[str, float]] = {
    SOURCE_NAKED_EYE_VISUAL_FILTERED: _NAKED_EYE_RANGE_CAP_M,
    SOURCE_PETROVICH_DETECTION_ASSOCIATED: _HYBRID_RANGE_CAP_M,
}
_FALLBACK_MAX_DETECTION_RANGE_M: Final[float] = max(_MAX_DETECTION_RANGE_M.values())


def _max_detection_range_m(source: str) -> float:
    """`_MAX_DETECTION_RANGE_M[source]`, or the conservative fallback for a
    source this table does not name -- see that table's own docstring."""
    return _MAX_DETECTION_RANGE_M.get(source, _FALLBACK_MAX_DETECTION_RANGE_M)


#: `plans/watch-reporting/plan.md` Decision 5's 5 km cap on whole-kilometre
#: crossings (`WATCH_RANGE_REPORT_MAX_KM`) went with the kilometres
#: (2026-12-06): with range bands the last crossing is into "far" at 5 km,
#: and nothing past it changes band.

#: Decision 5a-i's floor on the uncertainty-derived deadband -- a Schmitt
#: gap around the whole-kilometre boundary, sized so a very tight position
#: estimate still gets a minimal gap (a zero deadband would silently
#: reintroduce the jitter bug this amendment exists to fix).
RANGE_CROSS_MIN_DEADBAND_M: Final[float] = 50.0

#: Decision 5a-i's ceiling -- half a kilometre band. Past this down-range
#: sigma (`belief.position_belief.PositionEstimate.range_uncertainty_m`),
#: the estimate cannot resolve *which* kilometre it is in, so a crossing is
#: suppressed entirely rather than announced on a coin flip.
RANGE_CROSS_MAX_SIGMA_M: Final[float] = 500.0

#: Decision 4e's Schmitt trigger -- enter an envelope at `1.0 x` its max
#: range, leave at `1.5 x`. Without the gap, a contact sitting near the
#: boundary flaps between "danger" and "safe from" every few seconds and
#: burns the `EVENT_COOLDOWN_S` budget doing it.
ENGAGEMENT_LEAVING_HYSTERESIS: Final[float] = 1.5

#: `ContactStore`-minted contact id prefix. Distinct in shape from the
#: per-source `Observation.id` prefixes (`perception.source.
#: OBSERVATION_ID_PREFIX_*`) -- a contact id never collides with an
#: observation id because the two id spaces are never compared or merged.
_CONTACT_ID_PREFIX = "CONTACT"

#: `ContactStore`-minted `Event.id` prefix, distinct in shape from both id
#: spaces above for the same reason -- an event id never collides with a
#: contact id or an observation id.
_EVENT_ID_PREFIX = "EVENT"

#: `ContactStore`-minted `AttentionArea.id` prefix, distinct in shape from
#: every id space above for the same reason (BL-4).
_AREA_ID_PREFIX = "AREA"


def _callout_may_speak(
    contact: Contact,
    ownship: OwnshipState,
    now_sim: float,
    station: str = STATION_CO_PILOT,
) -> bool:
    """`plans/sortie-2026-09-26-fixes/plan.md` Stage 1 (Fix A). Updates
    `contact.last_observable_sim`'s bookkeeping against the contact's
    *current true* bearing (the same primitive `perception.visibility`
    already uses at detection time -- `perception.cockpit_mask.is_visible`
    against `perception.geometry.body_relative_direction`, not the
    narrower gaze cone: Decision 1 is explicit that a contact merely out of
    current gaze must still get its tracking update, only a *physically
    unseeable from any gaze direction* one may not) and returns whether a
    spontaneous callout (`ContactStore.tick`'s fifth and sixth blocks) may
    still speak about it right now.

    **Requires having been genuinely observable at least once, not merely
    "not yet unobservable for too long."** The grace window (`belief.decay.
    CALLOUT_OBSERVABILITY_GRACE_S`) is Decision 1's memory of a *recent*
    sighting -- "a contact sliding behind the doorframe for a few seconds
    is still tracked" -- which presupposes there was something to remember.
    A contact whose bearing has been behind the cockpit mask continuously
    since it was founded (e.g. a percept from a non-naked-eye channel that
    was never actually glimpsed) has no such memory to draw on: granting it
    a fresh `CALLOUT_OBSERVABILITY_GRACE_S` window on its very first
    evaluated tick would let a permanently astern contact speak for the
    whole grace period regardless, which is exactly the "outside FOV/
    cockpit-masked" defect this fix exists to close. So the gate is "is it
    observable now, or was it observable within the last `CALLOUT_
    OBSERVABILITY_GRACE_S` seconds" -- never "how long has it merely been
    failing," which trivially starts at zero on a contact's first failing
    check and would let *any* permanently-masked contact through for one
    full grace window.

    Only ever called with `ownship` non-`None` -- `tick`'s two calling
    blocks are both already gated on that.

    `station` (`[[BL-B123]]`) selects `COCKPIT_MASKS[station]` -- defaults
    to `STATION_CO_PILOT`, a true no-op for every pre-existing caller."""
    observer = GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m)
    body_direction = body_relative_direction(
        observer,
        contact.last_position,
        heading_true_deg=ownship.heading_true_deg,
        pitch_deg=ownship.pitch_deg,
        bank_deg=ownship.bank_deg,
    )
    station_mask = COCKPIT_MASKS[station]
    observable = is_visible(
        station_mask, body_direction.azimuth_deg, body_direction.elevation_deg
    )
    if observable:
        contact.last_observable_sim = now_sim
        return True

    if contact.last_observable_sim is None:
        return False
    return now_sim - contact.last_observable_sim < CALLOUT_OBSERVABILITY_GRACE_S


@dataclass
class SightingSpan:
    """A contiguous span of sim-time during which one source continuously
    contributed observations to a contact. Not merged across a source
    change or a gap -- Stage 1 does not define what counts as a "gap" (that
    is a decay/lifecycle question, Stage 2); this stage only extends the
    current span when the *same source* observes again, and opens a new span
    otherwise."""

    start_sim: float
    end_sim: float
    source: str


@dataclass
class Contact:
    """One persistent belief record. `last_class_raw` is always derived
    from the most recent percept merged into this contact, never from any
    earlier one -- there is no fusion or averaging of classification claims
    (that is `classification`'s job, a separate fold, see below).

    **`last_position` and `last_position_uncertainty_m` are no longer a raw
    percept's own numbers -- `plans/precise-position-belief/plan.md` Stage
    4.** The real state is `position: PositionEstimate`
    (`belief.position_belief`) -- a fused mean (x, z) plus its own 2x2
    covariance, refined by `belief.position_belief.fold_position` on every
    `record()` call (real covariance fusion/triangulation, not a running
    average or a last-writer-wins overwrite -- see that module's docstring).
    `last_position`/`last_position_uncertainty_m` are read-only properties
    derived from `position` (`GeoPosition(x=position.x, z=position.z,
    alt_m=last_alt_m)`, `position.radius_m()` respectively) kept for every
    pre-Stage-4 reader that wants those exact names/shapes -- assigning to
    either raises `AttributeError`, only `record()`/`from_percept()` ever
    change the underlying `position`/`last_alt_m` fields, via `fold_
    position`, never a direct field write. `last_alt_m` is *not* fused (no
    altitude uncertainty model exists) -- it is simply the most recent
    look's own flat-projection altitude (`perception.geometry.
    project_from_bearing_range`'s "target at observer's own altitude"
    convention), same placeholder status it always had.

    `association_over_time.passes_gate`'s 2D gate (Stage 3) budgets `position
    .covariance` (inflated for elapsed motion) against the *incoming*
    percept's own ellipse; gating on the incoming side alone silently
    treated `last_position` as exact, which it is not -- see that module's
    docstring for the live duplication bug this fixes (2026-09-09) and for
    the gate's own anisotropy, now drawn from this real fused covariance
    rather than an isotropic proxy.

    `classification` is `plans/classification-refinement/plan.md` Stage 2's
    addition: the contact's *folded* best classification claim (`belief.
    classification.ClassificationBelief`), monotone non-decreasing in
    specificity except on contradiction -- see that module's docstring for
    the fold rule. Unlike `last_position`/`last_class_raw`, `record` does
    not simply overwrite this with the incoming percept's claim.

    `last_class_raw` is kept anyway, with its exact original meaning (the
    most recent percept's raw classification string), because it -- not
    `classification` -- is `belief.association_over_time`'s gate input: the
    gate asks "is this new percept compatible with what I last *saw*,"
    and feeding it the folded best claim would make the gate progressively
    stricter over a contact's life, eventually rejecting genuine
    re-observations of a contact whose type was refined once. Everything
    user-facing (`tools.py`, `console.py`, events) reads `classification`
    instead. This dual field is a real readability cost, called out here and
    in `classification.py`'s own docstring.

    `classification_lockout_until_sim` is `fold_classification`'s one piece
    of per-contact state: set (or refreshed) only when a fold reports a
    fresh contradiction (`belief.classification.FoldOutcome.contradicted`),
    read back on every subsequent fold to enforce `belief.classification.
    CLASSIFICATION_CONTRADICTION_LOCKOUT_S`.

    `cardinality` is `plans/group-contact-model/plan.md` Stage 1's addition:
    the contact's folded best cardinality claim (`belief.cardinality.
    CardinalityBelief`, via `fold_cardinality`) -- `classification`'s direct
    sibling, same fold-instead-of-overwrite posture. Seeded from the founding
    percept's own `count_bucket` when it carries one (Stage 2: naked-eye's
    cluster-derived count), or `OP_1UNIT` when it does not (the scope/hybrid
    channel, which supplies no count evidence at all -- `record` leaves
    `cardinality` untouched, a hold, whenever a later percept's `count_
    bucket` is also `None`, rather than treating "no evidence" as "exactly
    one"). `cardinality_lockout_until_sim` is `fold_cardinality`'s one piece
    of per-contact state, mirroring `classification_lockout_until_sim`
    exactly.

    `last_emitted_certainty` is Stage 2 (of `plans/pb2-contact-memory/
    plan.md`)'s addition: the `belief.decay.Certainty` this contact held the
    last time `ContactStore.tick` computed one for it, `None` until the
    first `tick()` call after creation. It is written only by `ContactStore.
    tick` (never by `record`/`ingest`) -- `record` updates *what* is known
    about the contact; `tick` is solely responsible for noticing *when that
    knowledge's freshness* has crossed a lifecycle boundary. Kept on
    `Contact` rather than in a side table because it is exactly the
    "last-emitted state" `events.lifecycle_event_kind` needs compared
    against, per contact.

    `last_emitted_attention` is BL-4's twin of `last_emitted_certainty`/
    `last_emitted_classification` (`plans/bl4-attention-events/plan.md`):
    the *effective* attention (`belief.attention.effective_attention`'s
    result -- direct mark folded with area membership) this contact held
    the last time `tick` computed one, `None` until the first `tick()`
    call. Storing the effective value (not just the direct mark) means a
    contact walking into or out of a watched area, with no change to its
    own direct mark, is exactly the kind of transition this comparison
    catches.

    `motion` is `plans/movement-detection/plan.md` Stage 3's addition:
    the contact's folded motion belief (`belief.motion.MotionBelief`, via
    `fold_motion`) -- unlike `classification`/`cardinality`, this is
    `None`-able for the contact's whole life, not just before founding: only
    the naked-eye channel supplies motion evidence at all, so a contact seen
    solely through the scope/hybrid channel never gets a motion percept and
    stays honestly `None` (see `belief.motion`'s module docstring).
    `motion_pending_stop_since_sim` is `fold_motion`'s own demotion-countdown
    state, the asymmetric-fold twin of `classification_lockout_until_sim`/
    `cardinality_lockout_until_sim` above.

    `last_emitted_motion` is `last_emitted_cardinality`'s twin, for `belief.
    events.motion_event_kind`'s comparison -- written only by `ContactStore.
    tick`, never by `record`.

    `is_burning` is `plans/emitter-visibility/plan.md`'s addition (`BL-B72`
    Stage A): whether the most recent percept folded into this contact
    carried `EmitterKind.BURNING` -- written directly by `record` from
    `percept.emitter_kind` (the closed signal the plan's review narrowed
    this to -- `belief.percept.Percept.emitter_kind`'s own docstring), the
    same "most recent look's own claim, overwritten, not fused" posture
    `last_class_raw` already has (not a
    fold: there is no partial-evidence combination to perform for a flat
    boolean). Stays at its last-written value between percepts, same as
    `last_class_raw`/`motion` -- a burning contact not currently re-
    observed is still believed to be burning until a fresh percept says
    otherwise, decaying only by `belief.decay`'s ordinary rules.
    `last_emitted_burning` is `last_emitted_motion`'s twin, for `belief.
    events.burning_event_kind`'s comparison -- written only by
    `ContactStore.tick`, never by `record`.

    `is_firing`/`firing_targets_ownship`/`firing_visible`/
    `last_emitted_firing` (`plans/emitter-visibility/plan.md` Stage B,
    `BL-B73`, `firing_visible` added by `plans/taking-fire-visible-shooter/
    plan.md`'s second half) are `is_burning`/`last_emitted_burning`'s direct
    siblings: `is_firing` is written directly by `record`/`from_percept`
    from `percept.emitter_kind == EmitterKind.FIRING.value`, the same
    overwritten-not-folded posture; `firing_targets_ownship`/`firing_
    visible` both ride alongside it from `percept.targets_ownship`/
    `percept.firing_visible`, written only when `is_firing` is also being
    set this look (so a stale `True` from an earlier firing look cannot
    survive into a later, non-firing percept's read -- see `record`'s own
    comment); `last_emitted_firing` is `last_emitted_burning`'s twin, for
    `belief.events.firing_event_kind`'s comparison.

    `last_event_emitted_sim` is BL-4's per-contact-per-kind emission
    cooldown state (`belief.events.EVENT_COOLDOWN_S`): the `t_sim` at which
    an event of each `EventKind` was last actually appended to the log for
    this contact. Deliberately separate from the three `last_emitted_*`
    snapshots above -- those are compared every tick to decide *whether*
    something changed and are always kept current; this dict only gates
    whether a detected change is *allowed to emit* right now. See `belief.
    events`'s module docstring for why this is not the same mechanism as
    `classification.py`'s `CLASSIFICATION_CONTRADICTION_LOCKOUT_S`."""

    id: str
    #: The fused believed position -- `belief.position_belief.
    #: PositionEstimate` (mean x/z + 2x2 covariance + `as_of_sim`). Read via
    #: `last_position`/`last_position_uncertainty_m` below, not directly, by
    #: every caller that predates Stage 4.
    position: PositionEstimate
    #: The most recent look's own altitude -- not fused (no altitude
    #: uncertainty model exists). For a surface contact (`on_surface`),
    #: this is the unit's own real ground height (`Percept.surface_alt_m`,
    #: `plans/bl-b104-ground-contacts-on-ground/plan.md` Stage 2); for an
    #: air contact it stays the old flat-projection convention (the
    #: observer's own altitude at the look, `perception.geometry.
    #: project_from_bearing_range`). See `last_position`'s own docstring
    #: paragraph above.
    last_alt_m: float
    last_class_raw: str
    classification: ClassificationBelief
    #: Defaults to a freshly-seeded `OP_1UNIT` claim (rather than being a
    #: required constructor argument) so every existing direct `Contact(...)`
    #: call site -- test helpers included -- keeps compiling and behaving
    #: exactly as before (`plans/group-contact-model/plan.md` Stage 1's
    #: merge criterion: the existing suite passes untouched).
    #: `established_sim=0.0` here is a construction-time placeholder only;
    #: `from_percept` immediately re-seeds it at the founding percept's own
    #: `t_sim` for every contact actually created through `ContactStore`.
    cardinality: CardinalityBelief = field(
        default_factory=lambda: new_cardinality_belief(OP_1UNIT, 0.0)
    )
    contributing_observation_ids: list[str] = field(default_factory=list)
    first_seen_sim: float = 0.0
    last_seen_sim: float = 0.0
    sighting_spans: list[SightingSpan] = field(default_factory=list)
    classification_lockout_until_sim: float | None = None
    cardinality_lockout_until_sim: float | None = None
    last_emitted_certainty: Certainty | None = None
    #: Stage 3's twin of `last_emitted_certainty`, for `belief.events.
    #: classification_event`'s comparison -- written only by `ContactStore.
    #: tick`, never by `record`.
    last_emitted_classification: ClassificationBelief | None = None
    attention: Attention = "normal"
    attention_source: str | None = None
    last_emitted_attention: Attention | None = None
    #: `plans/group-contact-model/plan.md` Stage 4b's twin of
    #: `last_emitted_classification`, for `belief.events.cardinality_event`'s
    #: comparison -- written only by `ContactStore.tick`, never by `record`.
    last_emitted_cardinality: tuple[int, float] | None = None
    motion: MotionBelief | None = None
    motion_pending_stop_since_sim: float | None = None
    last_emitted_motion: MotionState | None = None
    #: `plans/emitter-visibility/plan.md`, `BL-B72` Stage A -- see the
    #: class docstring's paragraph on `is_burning`/`last_emitted_burning`.
    is_burning: bool = False
    last_emitted_burning: bool | None = None
    #: `plans/emitter-visibility/plan.md`, `BL-B73` Stage B -- see the
    #: class docstring's paragraph on `is_firing`/`firing_targets_ownship`/
    #: `last_emitted_firing`.
    is_firing: bool = False
    firing_targets_ownship: bool = False
    #: `plans/taking-fire-visible-shooter/debug.md` (second half) -- see the
    #: class docstring's paragraph on `is_firing`/`firing_targets_ownship`/
    #: `firing_visible`/`last_emitted_firing`.
    firing_visible: bool = False
    last_emitted_firing: bool | None = None
    last_event_emitted_sim: dict[EventKind, float] = field(default_factory=dict)
    #: `plans/watch-reporting/plan.md` Decision 5's kilometre-crossing
    #: bookkeeping -- the whole-kilometre band this contact was last
    #: *announced* at, `None` whenever it is not currently watched or has
    #: never been announced since it started being watched (both the
    #: "never watched yet" and "just re-watched" cases -- see `ContactStore.
    #: tick`'s sixth block for the silent-seed/clear-on-unwatch rules this
    #: field's `None` state drives). Written only by `tick`, never by
    #: `record` -- this is a speech-adjacent bookkeeping field, not a belief
    #: fold.
    last_announced_range_band: int | None = None
    #: `plans/watch-reporting/plan.md` Stage 4's engagement bookkeeping --
    #: the believed engaged/not-engaged state this contact was last
    #: *evaluated* at, `None` whenever it is not currently watched or has
    #: no resolvable envelope (`ContactStore.tick`'s seventh block clears
    #: it, the same "clear on unwatch" rule `last_announced_range_band`
    #: follows). Unlike that field, there is no silent seed -- the first
    #: evaluation after `None` compares against an implicit `False`
    #: ("outside"), so a contact already inside its envelope the moment it
    #: is recognised *does* fire (Decision 1's "seed as outside" rule).
    #: Written only by `tick`, never by `record`.
    last_emitted_engagement: bool | None = None
    #: `fold_motion`'s `motion_pending_stop_since_sim` twin for the LOS
    #: term's asymmetric dwell (`belief.decay.LOS_MASK_CONFIRM_S`,
    #: Decision 5a-ii): the sim-time a **masked** LOS sample first started
    #: holding continuously, reset to `None` the instant any sample comes
    #: back clear. `None` means "not currently in a masked run."
    los_masked_since_sim: float | None = None
    #: `plans/sortie-2026-09-26-fixes/plan.md` Stage 1 (Fix A) -- the sim
    #: time this contact's current true bearing was last confirmed to clear
    #: `perception.cockpit_mask.is_visible`, updated every tick it does.
    #: `None` means "never confirmed observable" -- a contact founded from a
    #: non-naked-eye percept that has been behind the mask since it came
    #: into existence, with no sighting memory to draw on. This tracks
    #: whether Petrovich could physically see this bearing *at all* right
    #: now (any gaze direction), not whether a threat's terrain LOS to us is
    #: masked (`los_masked_since_sim`'s own concern). Drives the grace
    #: window (`belief.decay.CALLOUT_OBSERVABILITY_GRACE_S`) on `ContactStore.
    #: tick`'s fifth and sixth blocks' spontaneous callouts, via `_callout_
    #: may_speak` -- see that function's own docstring for why this is "last
    #: confirmed observable" rather than "how long has it been failing."
    last_observable_sim: float | None = None
    #: `plans/dcs-driven-los/plan.md` (X-B29) -- the most recent look's own
    #: DCS-driven LOS fact (`building_clear and terrain_clear`), set
    #: unconditionally from `Percept.live_los_clear` in `record()`/
    #: `from_percept()`. An overwrite, not a fold -- the same semantics as
    #: `last_class_raw` (a raw most-recent-look value), since there is no
    #: ordering/specificity relation between "clear" and "masked" to fold
    #: over. `None` means "no live verdict as of the most recent look" --
    #: never a guessed clear/masked. `ContactStore.tick`'s engagement term
    #: treats this as meaningful only while the contact is within
    #: `belief.decay.OBSERVED_WINDOW_S` of its own `last_seen_sim`, and as
    #: unknown (fail-open) otherwise -- see that block's own comments.
    live_los_clear: bool | None = None
    #: The most recent `Percept` folded into this contact, kept whole
    #: (`plans/attack-run/plan.md` Decision 16's "`ContactStore` already
    #: keeps the latest percept per contact, so no new store") rather than
    #: pulling one more field out of it the way `last_class_raw`/
    #: `live_los_clear` above do. An overwrite, not a fold, same posture
    #: as those two -- there is no ordering/specificity relation between
    #: two percepts to fold over. Exists so `belief.attack_run` (its one
    #: sanctioned reader, per the grep fence that module's own test file
    #: carries) has a single place to read a field on `Percept` that
    #: module alone may touch, without a second per-contact store. Every
    #: other `belief/` module must keep reading the specific fields
    #: already pulled out above (`last_class_raw`, `live_los_clear`, ...),
    #: never this whole object -- it exists for that one consumer, not as
    #: a general escape hatch around the fields this class already
    #: exposes.
    last_percept: Percept | None = None
    #: `plans/group-cohesion-admission-gate/plan.md` (`BL-B58`) -- metres of
    #: this contact's fused-position displacement attributable to a Stage 3
    #: within-group ambiguity fold (`ContactStore._fold_target_for_ambiguous_
    #: candidates` resolving `ingest`'s `len(passing) >= 2` branch) since this
    #: contact was last recorded from an *unambiguous* percept. Written only
    #: by `ContactStore.ingest`, at the one call site that folds, and reset
    #: to `0.0` on either unambiguous branch (an object-permanence
    #: continuity resolution, or a `len(passing) == 1` gate match) -- an
    #: independent look confirming where the contact actually is is exactly
    #: the evidence that retires the doubt. `0.0` for a founding contact and
    #: for every contact that has never been an ambiguous fold target. Read
    #: by `groups._cluster_contacts`'s admission gate as the cost of letting
    #: this contact's own (possibly fold-corrupted) position admit a new
    #: group member; never read as a position correction itself.
    #:
    #: **`plans/bounded-fold-displacement/plan.md` (`BL-B58` option 2,
    #: closing `BL-B59` too): this now measures the *clamped* displacement,
    #: never the raw fuse's, and tracks the worst single unretired fold
    #: (`max()`), never an accumulated sum (`+=`, this field's own
    #: pre-this-plan behaviour).** `ContactStore.ingest`'s fold branch calls
    #: `Contact.record(percept, ambiguous_fold=True)`, which bounds the
    #: fuse's own mean-displacement at `position_belief.
    #: clamp_fold_displacement` before `record` returns, so the value
    #: compared here is `contact.position` *after* that bound: a fold that
    #: would have moved the mean farther than the contact's own believed
    #: class could plausibly have travelled is recorded at the bound, not
    #: at the uncapped distance. The `+=` → `max()` change is Stage 3, its
    #: own commit: accumulate-not-replace was a stated assumption
    #: (previously here, unmeasured), and under repeat folds with no
    #: intervening clean look it never retired at all -- every
    #: re-observation in a dense scene is itself ambiguous, so the
    #: unambiguous branches above that reset this field to `0.0` never
    #: arrive. `max()` -- "the worst single unretired fold" -- bounds the
    #: budget without a new constant, where accumulation grew it without
    #: limit (measured: 40.0 → 160.0 m over 60 ticks under `+=`, zero
    #: resets, same incident).
    fold_displacement_m: float = 0.0
    #: `plans/bl-b104-ground-contacts-on-ground/plan.md` Stage 2 -- whether
    #: the most recent percept folded into this contact was a surface one
    #: (`Percept.surface_alt_m is not None`). Written beside `last_alt_m`
    #: at the same two sites (`record`, `from_percept`): an overwrite, not
    #: a fold, same most-recent-look posture as `last_class_raw`/
    #: `live_los_clear`. `False` is the default -- every pre-existing
    #: construction site (test fixtures included, and `speech.py`'s
    #: placeholder `Contact`) keeps the old air-model behaviour unchanged.
    #: Consumed by `attack_run.remembered_target_alt_m` (a surface
    #: contact's height is `last_alt_m`, not the ownship-at-look stopgap)
    #: and by the cockpit-mask checks, which now see the contact's real
    #: depression instead of the old flat-altitude convention.
    on_surface: bool = False

    @property
    def last_position(self) -> GeoPosition:
        """`position`'s (x, z) plus `last_alt_m` -- see `position`'s own
        field docstring above. Read-only: `record`/`from_percept` are the
        only writers, both via `fold_position`, never a direct assignment
        to this property."""
        return GeoPosition(x=self.position.x, z=self.position.z, alt_m=self.last_alt_m)

    @property
    def last_position_uncertainty_m(self) -> float:
        """`position.radius_m()` -- the fused covariance's own scalar
        reduction, kept under this exact pre-Stage-4 name for every reader
        that wants a single number rather than the full `PositionEstimate`.
        Read-only, same posture as `last_position` above."""
        return self.position.radius_m()

    def record(self, percept: Percept, *, ambiguous_fold: bool = False) -> None:
        """Fold `percept` into this contact's last-known state. Called only
        by `ContactStore.ingest`, which has already decided this percept
        belongs to this contact (via the gate in `belief.
        association_over_time`, or as this contact's founding observation).

        `position` is *fused* here (`belief.position_belief.fold_position`),
        not overwritten -- unlike `last_class_raw`/`classification`'s split,
        there is no separate "most recent raw position" field any more: the
        percept-gate (`association_over_time.passes_gate`) reads `position.
        covariance` directly (see that module's docstring), so there is
        nothing left that needs the pre-fusion number.

        `growth_rate_mps` (`plans/group-contact-identity/plan.md` Stage 2a)
        is resolved from *this contact's own current* `last_class_raw` --
        i.e. before the assignment below overwrites it with the incoming
        percept's claim -- via `association_over_time.
        contact_growth_rate_mps`, the one place that resolution happens
        (see that function's docstring on why `Contact.record`, not
        `position_belief`, is the caller: `PositionEstimate` must not know
        its own classification).

        `ambiguous_fold` (`plans/bounded-fold-displacement/plan.md`,
        `BL-B58`/`BL-B59`) is keyword-only and set `True` by exactly one
        caller -- `ContactStore.ingest`'s within-group fold branch
        (`_fold_target_for_ambiguous_candidates` resolving `len(passing) >=
        2`). When `True`, the bound passed to `position_belief.
        clamp_fold_displacement` is this same `growth_rate_mps` times the
        elapsed sim-time since `prior_position`'s own last genuine fuse
        (`percept.t_sim - prior_position.fused_at_sim`, floored at `0.0` --
        a same-tick fold therefore has a bound of `0.0`, moving the mean
        not at all, the plan's §2c decision: no elapsed time, no plausible
        travel). `False` (every pre-`BL-B58` call site, and `ingest`'s two
        unambiguous branches) makes the bound `None`, `clamp_fold_
        displacement`'s own identity case -- so this contact's believed
        position is never second-guessed outside the one call site that
        actually folds an ambiguous percept onto it."""
        look_position = implied_position(percept)
        prior_position = self.position
        growth_rate_mps = contact_growth_rate_mps(self)
        observer = GeoPosition(
            x=percept.ownship_at_observation.x,
            z=percept.ownship_at_observation.z,
            alt_m=percept.ownship_at_observation.alt_m,
        )
        fused_position = fold_position(
            prior_position,
            x=look_position.x,
            z=look_position.z,
            uncertainty=percept_position_uncertainty(percept),
            look_bearing_deg=percept.bearing_deg,
            look_range_m=percept.range_m,
            t_sim=percept.t_sim,
            observer_x=observer.x,
            observer_z=observer.z,
            growth_rate_mps=growth_rate_mps,
        )
        envelope_clamped = clamp_to_detection_envelope(
            fused_position,
            prior_position,
            observer,
            _max_detection_range_m(percept.source),
            growth_rate_mps=growth_rate_mps,
        )
        max_displacement_m = (
            growth_rate_mps * max(0.0, percept.t_sim - prior_position.fused_at_sim)
            if ambiguous_fold
            else None
        )
        self.position = clamp_fold_displacement(
            envelope_clamped, prior_position, max_displacement_m
        )
        self.last_alt_m = look_position.alt_m
        self.on_surface = percept.surface_alt_m is not None
        self.last_class_raw = percept.classification_raw
        incoming = new_classification_belief(
            value=percept.classification_raw,
            level=SpecificityLevel(percept.classification_level),
            established_sim=percept.t_sim,
        )
        outcome = fold_classification(
            self.classification,
            incoming,
            percept.t_sim,
            self.classification_lockout_until_sim,
        )
        self.classification = outcome.classification
        if outcome.contradicted:
            self.classification_lockout_until_sim = (
                percept.t_sim + CLASSIFICATION_CONTRADICTION_LOCKOUT_S
            )
        if percept.count_bucket is not None:
            incoming_cardinality = cardinality_belief_from_bucket_name(
                percept.count_bucket, established_sim=percept.t_sim
            )
            cardinality_outcome = fold_cardinality(
                self.cardinality,
                incoming_cardinality,
                percept.t_sim,
                self.cardinality_lockout_until_sim,
            )
            self.cardinality = cardinality_outcome.cardinality
            if cardinality_outcome.contradicted:
                self.cardinality_lockout_until_sim = (
                    percept.t_sim + CARDINALITY_CONTRADICTION_LOCKOUT_S
                )
        motion_outcome = fold_motion(
            self.motion,
            percept.apparent_motion,
            percept.t_sim,
            self.motion_pending_stop_since_sim,
        )
        self.motion = motion_outcome.motion
        self.motion_pending_stop_since_sim = motion_outcome.pending_stop_since_sim
        self.contributing_observation_ids.append(percept.observation_id)
        self.last_seen_sim = percept.t_sim
        self.live_los_clear = percept.live_los_clear
        # `plans/emitter-visibility/plan.md`, `BL-B72` Stage A -- the most
        # recent look's own claim, overwritten like `last_class_raw`, not
        # folded (class docstring's own paragraph on why there is nothing
        # to fold for a flat boolean).
        self.is_burning = percept.emitter_kind == EmitterKind.BURNING.value
        # `BL-B73` Stage B -- same overwrite posture. `firing_targets_
        # ownship` is written in the same statement as `is_firing`, both
        # from this percept alone: if this look is not a firing look at
        # all, `percept.targets_ownship` is always `False` anyway
        # (`Percept`'s own docstring), so there is no risk of a stale
        # `True` surviving -- but writing them together, rather than
        # `firing_targets_ownship` unconditionally, keeps the two fields
        # readable as one fact ("is it firing, and if so at us") rather
        # than two independently-overwritten ones that could in principle
        # be read mid-update.
        self.is_firing = percept.emitter_kind == EmitterKind.FIRING.value
        self.firing_targets_ownship = self.is_firing and percept.targets_ownship
        self.firing_visible = self.is_firing and percept.firing_visible
        self.last_percept = percept
        self._extend_or_open_span(percept)

    def _extend_or_open_span(self, percept: Percept) -> None:
        if self.sighting_spans and self.sighting_spans[-1].source == percept.source:
            self.sighting_spans[-1].end_sim = percept.t_sim
        else:
            self.sighting_spans.append(
                SightingSpan(
                    start_sim=percept.t_sim,
                    end_sim=percept.t_sim,
                    source=percept.source,
                )
            )

    @staticmethod
    def from_percept(contact_id: str, percept: Percept) -> Contact:
        """Found a new contact from its first percept. `position` is
        founded via `fold_position(None, ...)` -- the same call `record`
        makes on every subsequent percept, just with no prior to fuse
        against -- so a founding contact and a re-observed one build their
        first covariance identically (`belief.position_belief.
        fold_position`'s own docstring)."""
        look_position = implied_position(percept)
        observer = GeoPosition(
            x=percept.ownship_at_observation.x,
            z=percept.ownship_at_observation.z,
            alt_m=percept.ownship_at_observation.alt_m,
        )
        # `[[BL-B112]]`: called once here (not inline at the `motion=`
        # field below) so its `pending_stop_since_sim` can also be
        # persisted -- a founding `False` reading no longer adopts
        # "stopped" outright, it starts (or continues) the same
        # `MOTION_STOP_CONFIRM_S` watch `record` already threads through
        # `self.motion_pending_stop_since_sim`. Discarding this outcome's
        # countdown, as the old single-field read below used to, would
        # silently drop that watch for every founding contact.
        founding_motion_outcome = fold_motion(
            None, percept.apparent_motion, percept.t_sim, None
        )
        founding_position = fold_position(
            None,
            x=look_position.x,
            z=look_position.z,
            uncertainty=percept_position_uncertainty(percept),
            look_bearing_deg=percept.bearing_deg,
            look_range_m=percept.range_m,
            t_sim=percept.t_sim,
            observer_x=observer.x,
            observer_z=observer.z,
        )
        contact = Contact(
            id=contact_id,
            position=clamp_to_detection_envelope(
                founding_position,
                None,
                observer,
                _max_detection_range_m(percept.source),
            ),
            last_alt_m=look_position.alt_m,
            on_surface=percept.surface_alt_m is not None,
            last_class_raw=percept.classification_raw,
            classification=new_classification_belief(
                value=percept.classification_raw,
                level=SpecificityLevel(percept.classification_level),
                established_sim=percept.t_sim,
            ),
            cardinality=(
                cardinality_belief_from_bucket_name(
                    percept.count_bucket, established_sim=percept.t_sim
                )
                if percept.count_bucket is not None
                else new_cardinality_belief(OP_1UNIT, percept.t_sim)
            ),
            # `held=None` -- stays `None` when the founding percept carries
            # no motion evidence at all, or (`[[BL-B112]]`) while a
            # founding `False` reading's own watch has not yet completed
            # (`belief.motion`'s module docstring).
            motion=founding_motion_outcome.motion,
            motion_pending_stop_since_sim=founding_motion_outcome.pending_stop_since_sim,
            first_seen_sim=percept.t_sim,
            last_seen_sim=percept.t_sim,
            live_los_clear=percept.live_los_clear,
            # `plans/emitter-visibility/plan.md`, `BL-B72` Stage A -- a
            # contact founded already burning is real information (see
            # `burning_event_kind`'s own docstring, mirroring `motion_
            # event_kind`'s "contact, and it's moving" reasoning), not
            # suppressed as a same-tick redundant pair.
            is_burning=percept.emitter_kind == EmitterKind.BURNING.value,
            # `BL-B73` Stage B -- a contact founded already firing is real
            # information, the same "contact, and it's moving" reasoning
            # `motion_event_kind`'s own docstring already gives for
            # founding-tick evidence, mirrored by `burning_event_kind`'s
            # comment just above for the burning case.
            is_firing=percept.emitter_kind == EmitterKind.FIRING.value,
            firing_targets_ownship=(
                percept.emitter_kind == EmitterKind.FIRING.value
                and percept.targets_ownship
            ),
            # `plans/taking-fire-visible-shooter/debug.md` (second half) --
            # `firing_targets_ownship`'s direct sibling, same founding-tick
            # reasoning.
            firing_visible=(
                percept.emitter_kind == EmitterKind.FIRING.value
                and percept.firing_visible
            ),
            last_percept=percept,
        )
        contact.contributing_observation_ids.append(percept.observation_id)
        contact.sighting_spans.append(
            SightingSpan(
                start_sim=percept.t_sim, end_sim=percept.t_sim, source=percept.source
            )
        )
        return contact


class ContactStore:
    """Holds all known contacts plus an append-only observation log keyed by
    `Observation.id`. `ingest` is the only way a `Contact` is created or
    updated; `tick` is Stage 1's placeholder for Stage 2's decay/lifecycle
    ticker."""

    def __init__(self, expected_area_checks: bool = False) -> None:
        #: `plans/expected-area-look/plan.md` -- the trigger below is OFF by
        #: default. `eligible_trigger_target`'s "out of view" precondition
        #: (`a_out_of_view`, `now_sim - last_seen_sim > FOCUS_DWELL_S`) is
        #: tautologically true for a gate-path match whenever object-
        #: permanence continuity does not carry across an optic change --
        #: which is never, in production (`perception.naked_eye_source`'s
        #: `_object_id_to_last_observation_id` map is keyed by DCS
        #: `object_id`, persists across an optic swap on the same source
        #: instance, and is trusted for `OBJECT_ID_MEMORY_S`, 600s default
        #: -- see that module's docstring and `body._apply_active_gaze`'s
        #: `source.optic = optic` line), but *is* always true for a test
        #: fixture that hand-builds an `Observation` via the test suite's
        #: own `_observation()`-style helpers, which default
        #: `continues_observation_id=None` and never go through that map.
        #: Ten pre-existing tests across `test_expected_area_trigger.py`/
        #: `test_relative_distance_scenarios.py`/
        #: `test_relative_distance_sweep.py` characterise the spatial gate
        #: itself using exactly that kind of fixture (same-group, cross-
        #: optic, 4-6s apart, continuity deliberately absent) -- wiring the
        #: trigger unconditionally breaks all ten for a reason that cannot
        #: occur in flight. Gating it behind this constructor flag (default
        #: `False`, matching every pre-existing `ContactStore()` call site
        #: including those ten tests) keeps the trigger's own tests, which
        #: pass it explicitly, isolated from the gate-characterisation
        #: tests, which do not. `body.py` passes `True` (Pass 2) -- the one
        #: call site where continuity is real.
        self._expected_area_checks = expected_area_checks
        self._contacts: dict[str, Contact] = {}
        self._observations: dict[str, Observation] = {}
        self._events: list[Event] = []
        self._areas: dict[str, AttentionArea] = {}
        self._acknowledged_event_ids: set[str] = set()
        #: `plans/contact-duplication-ambiguity-runaway/plan.md`'s
        #: object-permanence index: every `Observation.id` ever ingested,
        #: mapped to the contact it was folded into. Populated for *every*
        #: observation regardless of which path (continuity, gate merge, or
        #: founding) produced that contact -- a later percept's
        #: `continues_observation_id` may name an observation from a
        #: gate-merge poll, not only a prior continuity hit, so this index
        #: must cover all three. Never pruned or re-keyed -- an id minted 50
        #: polls ago still resolves, which is what makes gap-length
        #: irrelevant to whether continuity *can* resolve (see `ingest`'s
        #: docstring for the separate question of whether it is *trusted*).
        self._observation_id_to_contact_id: dict[str, str] = {}
        self._next_contact_number = 0
        self._next_event_number = 0
        self._next_area_number = 0
        #: `plans/group-reporting/plan.md` Stage 2 -- the associative
        #: group-membership belief, reconciled once per `tick()` call from
        #: the current `Contact` set (a cross-contact pass, so it cannot
        #: live inside the per-contact loop above). See `belief.groups`'
        #: module docstring for the cohesion rule and the split/merge
        #: reconciliation it performs against its own prior state.
        self._groups = GroupStore()
        #: `plans/callout-observability-gate/debug.md` -- has `tick` ever
        #: run with an `ownship`, i.e. is `Contact.last_observable_sim`'s
        #: bookkeeping actually being maintained? `callout_observable`
        #: below reads that bookkeeping rather than recomputing the mask,
        #: so it needs to distinguish "confirmed unobservable" from "never
        #: evaluated". Every caller that omits `ownship` (every unit test
        #: that only wants lifecycle events, and `tick`'s own documented
        #: `None` default) leaves this `False`, which makes the gate a
        #: true no-op for them -- the same shape `tick`'s own `ownship is
        #: None` branch already uses at emission.
        self._observability_tracked = False
        #: `plans/expected-area-look/plan.md` (`BL-B111`) -- open expected-
        #: area checks, keyed by the held contact's own `b_id`. At most
        #: `belief.expected_area.MAX_OPEN_CHECKS` entries at once; see
        #: `open_check`/`has_open_check`/`callout_held`.
        self._checks: dict[str, ExpectedAreaCheck] = {}
        #: `plans/expected-area-look/plan.md` Stage 3a -- contact-id pairs
        #: a check has resolved "different" for (`resolve_checks`'s own
        #: `record_believed_distinct` action). Unordered: `frozenset({a,
        #: b})`. Read by `belief.callouts`' merge-echo skip -- a pair this
        #: store has already told apart must never be silenced as an echo
        #: of each other again.
        self._believed_distinct: set[frozenset[str]] = set()
        #: BL-B12 Stage 8 (`plans/bl-b12-iff/plan.md`) -- the side the pilot
        #: set by voice ("set identification ..."), by contact id. It
        #: sticks until the pilot changes it (Q3); `belief.iff.
        #: evaluate_iff` reads it. Mission-scoped like everything here.
        self.pilot_iff: dict[str, str] = {}
        #: BL-B12 Amendment 3 -- what Petrovich judged on his last look at
        #: each contact (`None`: looked, no verdict), and that look's
        #: `last_seen_sim`. Written only by `belief.iff.judge_seen`.
        self.held_iff: dict[str, IffBelief | None] = {}
        self.iff_judged_at: dict[str, float] = {}

    def reset_for_new_mission(self) -> None:
        """Give a clean slate on a genuine DCS mission (re)start (`BL-15`
        Stage 1, `BL-B68`'s diagnosed gap). Re-invokes `__init__` on this
        same object -- every field above is mission-scoped, nothing to
        preserve -- so any field added later resets to the constructor's
        own default automatically rather than needing a second,
        hand-maintained reset list (see `plans/bl15-mission-start/plan.md`'s
        "reset mechanism" section). Object identity is unchanged, so
        `logger.ConsolePerceptionRunner.store`/`belief.crew_console.
        CrewConsole.store` (the same instance, by design) see the reset
        with no further wiring.

        **`expected_area_checks` is the one constructor argument, not a
        mission-scoped field** -- it is `body.py`'s own standing choice of
        mechanism (Pass 2: always `True` in production), not belief state
        to clear, so it must be threaded back through here rather than
        silently reverting to the constructor's `False` default on every
        mission restart (found while wiring `body.py`'s own `ContactStore`
        construction -- a bare `self.__init__()` would have turned the
        trigger off again at the second mission of every sortie)."""
        self.__init__(expected_area_checks=self._expected_area_checks)  # type: ignore[misc]

    def callout_observable(self, contact: Contact, now_sim: float) -> bool:
        """Whether a spontaneous callout about `contact` may be *spoken*
        right now, per the no-omniscience invariant: is it observable from
        Petrovich's own seat, or was it within the last `belief.decay.
        CALLOUT_OBSERVABILITY_GRACE_S` seconds?

        **A read of bookkeeping, not a second mask computation.**
        `_callout_may_speak` (above) already evaluates
        `perception.cockpit_mask.is_visible` against every contact's
        current true bearing once per `tick(ownship=...)` call and stamps
        `Contact.last_observable_sim`, and the poll loop runs
        `ContactStore.tick` immediately before `CrewConsole.drain_events`
        (`logger.Runner.run_once`), so by the time `belief.callouts.
        CalloutScheduler.tick` asks this question the answer is already
        computed for this `now_sim`. Recomputing it here would duplicate
        the mask geometry in a second place and let the two drift.

        **Why the speech layer needs this at all, when emission is already
        gated.** `plans/sortie-2026-09-26-fixes/plan.md` Stage 1 wired the
        observability gate into `tick`'s fifth and sixth blocks
        (`CONTACT_MOTION_CHANGED`, `CONTACT_RANGE_CROSSED`) only. The
        2026-10-05 sortie then spoke 17 *unprompted* lines about clock
        hours this very mask declares unviewable -- 5, 6 and 7 o'clock, at
        body azimuths 150/180/150 degrees against a 130-degree
        `rear_cutoff_deg` -- all of them `CONTACT_CLASSIFICATION_CHANGED`
        lines or group-disclosure lines, neither of which passes through
        either gated block. (20 masked-hour lines in all; the other 3 were
        `CrewConsole._handle_report` answering a `report` command, which is
        a documented decision and deliberately not gated -- see
        `belief.callouts`' module docstring and `plans/post-review-fixes/
        explore-notes.md` §9.) See
        `plans/callout-observability-gate/debug.md`.

        Returns `True` when the bookkeeping has never run (see
        `_observability_tracked`), and `False` for a contact that has never
        once been confirmed observable -- `CALLOUT_OBSERVABILITY_GRACE_S`'s
        own docstring explains at length why the grace window must be
        measured from the last confirmed sighting rather than from the
        first failed check."""
        if not self._observability_tracked:
            return True
        if contact.last_observable_sim is None:
            return False
        return now_sim - contact.last_observable_sim < CALLOUT_OBSERVABILITY_GRACE_S

    # --- Expected-area checks (`plans/expected-area-look/plan.md`, -----
    # --- `BL-B111`) -----------------------------------------------------

    @property
    def checks(self) -> list[ExpectedAreaCheck]:
        """Every currently-open expected-area check. A read-only view."""
        return list(self._checks.values())

    def check_for(self, b_id: str) -> ExpectedAreaCheck | None:
        """The open check holding `b_id`, or `None`."""
        return self._checks.get(b_id)

    def has_open_check(self, contact_id: str) -> bool:
        """Whether `contact_id` is the *held* side of an open check --
        read by `belief.groups.GroupStore.reconcile` and `mission_memory.
        admission.step` to skip a held contact entirely (plan: "it is
        still glassed for classification" but excluded from both). True
        regardless of `ExpectedAreaCheck.released` -- release only ever
        changes whether B's *callout* is held (`callout_held` below), not
        whether group/mission-memory admission should wait for the
        verdict."""
        return contact_id in self._checks

    def callout_held(self, contact_id: str) -> bool:
        """Whether `contact_id`'s own callout is currently held -- an open,
        not-yet-`released` check. `belief.callouts.CalloutScheduler.tick`
        reads this before its `CALLOUT_MAX_AGE_S` check (plan 3a: "the
        hold check sits before `CALLOUT_MAX_AGE_S` and defers without
        consuming")."""
        check = self._checks.get(contact_id)
        return check is not None and not check.released

    def open_check(self, check: ExpectedAreaCheck) -> None:
        """Register a freshly-opened check -- "hold" is nothing more than
        this call (module docstring's own "'Hold' is not a separate
        action" note). The caller (`ingest`) is responsible for the
        `belief.expected_area.MAX_OPEN_CHECKS` cap; this method does not
        enforce it, so a caller that checks capacity itself and still
        calls this twice for the same `b_id` simply overwrites the first
        check (not expected to happen -- each `b_id` is only ever the
        held side of one check at a time, by construction)."""
        self._checks[check.b_id] = check

    def release_check(self, b_id: str, now_sim: float) -> None:
        """Mark the check holding `b_id` released -- idempotent (a
        second call after a threat release at open time is a no-op, same
        `released_sim` kept)."""
        check = self._checks.get(b_id)
        if check is None or check.released:
            return
        self._checks[b_id] = replace(check, released=True, released_sim=now_sim)

    def close_check(self, b_id: str) -> None:
        """Drop the check holding `b_id` -- the verdict has been reached
        and acted on; nothing further to hold open."""
        self._checks.pop(b_id, None)

    def record_believed_distinct(self, a_id: str, b_id: str) -> None:
        """A "different" verdict's own bookkeeping -- `belief.callouts`'
        merge-echo skip reads this via `is_believed_distinct` so a pair
        this store has already told apart is never silenced as an echo of
        each other again."""
        self._believed_distinct.add(frozenset((a_id, b_id)))

    def is_believed_distinct(self, a_id: str, b_id: str) -> bool:
        return frozenset((a_id, b_id)) in self._believed_distinct

    def merge_contact(self, *, into: str, source: str) -> None:
        """The "same" verdict's own action: fold every percept `source`
        (B) has ever contributed into `into` (A), through the existing
        `Contact.record` -- in the order `source` received them -- then
        remove `source` entirely. **No fresh `Contact(...)` for A** (the
        plan's own Co-moving Fields requirement): `into`'s own identity,
        `id`, and every belief field not touched by this fold (e.g. its
        `classification_lockout_until_sim`) survive unchanged.

        Lifecycle events (a `CONTACT_REACQUIRED` for a lost A) are **not**
        emitted here -- they fall out of the very next `tick()` call
        comparing A's own `last_emitted_certainty` against its
        now-refreshed `last_seen_sim`, the same unmodified mechanism every
        other re-observation already uses. This method only moves belief
        state; `tick()` is still the one place a lifecycle event is ever
        materialised.

        Stale `_observation_id_to_contact_id` entries naming `source` are
        remapped to `into`, so a later `continues_observation_id` lookup
        against one of B's old observations resolves to the contact that
        now actually holds that history. Open checks and believed-distinct
        pairs naming `source` are dropped -- there is no longer a `source`
        contact for either to refer to."""
        a = self._contacts.get(into)
        b = self._contacts.get(source)
        if a is None or b is None:
            return
        for observation_id in b.contributing_observation_ids:
            observation = self._observations.get(observation_id)
            if observation is None:
                continue
            a.record(percept_of(observation))
            self._observation_id_to_contact_id[observation_id] = into
        del self._contacts[source]
        # The plan's Co-moving Fields: a pilot-set side survives a merge
        # only if both sides agree; set on one side only, it carries over;
        # two different sides -> neither (nothing spoken).
        source_side = self.pilot_iff.pop(source, None)
        into_side = self.pilot_iff.get(into)
        if source_side is not None:
            if into_side is None:
                self.pilot_iff[into] = source_side
            elif into_side != source_side:
                del self.pilot_iff[into]
        # Amendment 3's Co-moving Fields: the held judgement merges the same
        # way, except that hostile, once seen on either side, is kept.
        source_held = self.held_iff.pop(source, None)
        into_held = self.held_iff.get(into)
        self.iff_judged_at.pop(source, None)
        if source_held is not None:
            if into_held is None or (source_held.hostile and not into_held.hostile):
                self.held_iff[into] = source_held
            elif into_held.verdict != source_held.verdict and not into_held.hostile:
                self.held_iff[into] = None
        self._checks.pop(source, None)
        self._believed_distinct = {
            pair for pair in self._believed_distinct if source not in pair
        }

    def mark_lost_now(self, contact_id: str, now_sim: float) -> None:
        """The "absent" verdict's own action on A: make `belief.decay.
        certainty_of` read `"lost"` for `contact_id` as of `now_sim`.

        **A stated simplification, not a new belief-state concept.**
        `certainty_of` has no stored state of its own -- it is a pure
        function of `now_sim - contact.last_seen_sim` against `belief.
        decay.LOST_THRESHOLD_S`. Rather than add a second, parallel
        "declared absent" flag that `certainty_of` would also have to
        consult, this rewinds `last_seen_sim` far enough into the past
        that the existing threshold comparison already answers `"lost"`.
        The cost, named rather than hidden: a later query of "how long ago
        was A actually last seen" would read this rewound value, not the
        true last sighting -- acceptable for what `mark_absent` exists to
        do (make the *lifecycle* read lost immediately so `tick()`'s own
        unmodified comparison fires `CONTACT_LOST` next poll), but a
        narrower, dedicated field would be the more honest fix if a future
        consumer ever needs the true last-seen time of a contact that was
        separately declared absent."""
        contact = self._contacts.get(contact_id)
        if contact is None:
            return
        contact.last_seen_sim = now_sim - LOST_THRESHOLD_S - 1.0

    def record_relocation(self, contact_id: str, now_sim: float) -> None:
        """Mints a `CONTACT_RELOCATED` event for `contact_id` -- the
        "same" verdict's own action when Decision 3's relocation rule
        fires (`belief.expected_area.resolve_checks`'s own caller is the
        only one that knows whether it fired; this method only appends
        the event). Deliberately separate from `tick`'s own lifecycle
        derivation: `CONTACT_RELOCATED` is not a before/after comparison
        over stored state, it is a fact `resolve_checks` has already
        established. A no-op if `contact_id` is unknown (defensive only --
        `resolve_checks` only ever calls this for a contact it just
        fetched)."""
        contact = self._contacts.get(contact_id)
        if contact is None:
            return
        self._events.append(
            Event(
                id=self._new_event_id(),
                contact_id=contact_id,
                kind=CONTACT_RELOCATED,
                t_sim=now_sim,
                certainty=certainty_of(contact, now_sim),
            )
        )

    def record_absence(self, contact_id: str, now_sim: float) -> None:
        """Mints a `CONTACT_ABSENT` event for `contact_id` -- the
        "absent" verdict's own action, called by `resolve_checks` only
        when A had previously been announced (plan: *"spoken only if A
        was announced before"*). Separate from `mark_lost_now`, which
        does the state rewind that makes the *lifecycle* read lost; this
        method only appends the event, same posture as `record_relocation`
        above. A no-op if `contact_id` is unknown."""
        contact = self._contacts.get(contact_id)
        if contact is None:
            return
        self._events.append(
            Event(
                id=self._new_event_id(),
                contact_id=contact_id,
                kind=CONTACT_ABSENT,
                t_sim=now_sim,
                certainty=certainty_of(contact, now_sim),
            )
        )

    @property
    def contacts(self) -> list[Contact]:
        """All known contacts, insertion order."""
        return list(self._contacts.values())

    @property
    def observations(self) -> dict[str, Observation]:
        """The append-only observation log, keyed by `Observation.id`. A
        read-only view -- callers must not mutate the returned dict."""
        return dict(self._observations)

    @property
    def events(self) -> list[Event]:
        """Every lifecycle event materialised so far by `tick`, in the order
        it was emitted. A read-only view -- callers must not mutate the
        returned list."""
        return list(self._events)

    @property
    def areas(self) -> list[AttentionArea]:
        """Every registered `AttentionArea`, insertion order (BL-4). A
        read-only view -- callers must not mutate the returned list."""
        return list(self._areas.values())

    @property
    def groups(self) -> list[Group]:
        """Every *currently observed* associative group (`plans/
        group-reporting/plan.md` Stage 2), insertion order. A read-only
        view -- callers must not mutate the returned list.

        **Unchanged meaning since before BL-12 Stage 1** (`plans/
        group-contact-identity/plan.md`): a group this store merely
        *remembers*, not matched by a cluster on the most recent `tick`,
        is deliberately excluded -- see `remembered_groups` and `belief.
        groups.GroupStore`'s own class docstring on why the two must not
        be confused."""
        return self._groups.groups

    @property
    def remembered_groups(self) -> list[Group]:
        """Every group this store still remembers, observed on the most
        recent `tick` or not (BL-12 Stage 1) -- delegates to `belief.
        groups.GroupStore.remembered_groups`. Not for pilot-facing use;
        see `groups`."""
        return self._groups.remembered_groups

    def group_for_contact(self, contact_id: str) -> Group | None:
        """The `Group` `contact_id` currently belongs to, or `None` --
        delegates to `belief.groups.GroupStore.group_for_contact`."""
        return self._groups.group_for_contact(contact_id)

    def contact(self, contact_id: str) -> Contact | None:
        """Named lookup of one `Contact` by id, or `None` if it does not
        exist -- `plans/contact-report-flood/plan.md` Stage 1. Nothing
        outside `ingest`/`_resolve_continuity` could resolve an id back to
        a `Contact` from outside this module before this; added for
        `belief.callouts.CalloutScheduler`'s merge-echo suppression check,
        which needs to look up *other* contacts than the one an event
        already names."""
        return self._contacts.get(contact_id)

    def mark_group_spoken(
        self,
        group_id: str,
        signature: str,
        now_sim: float,
        *,
        member_contact_ids: frozenset[str] = frozenset(),
        leading_contact_id: str | None = None,
        differentiated: bool = False,
    ) -> bool:
        """Delegates to `belief.groups.GroupStore.mark_spoken` -- see that
        method's docstring."""
        return self._groups.mark_spoken(
            group_id,
            signature,
            now_sim,
            member_contact_ids=member_contact_ids,
            leading_contact_id=leading_contact_id,
            differentiated=differentiated,
        )

    @property
    def unacknowledged_events(self) -> list[Event]:
        """Every materialised event whose `id` has not been passed to
        `acknowledge_event` yet, in emission order (BL-4's event queue).
        Acknowledged ids are tracked in a plain `set[str]`, not a mutable
        field on the frozen `Event` dataclass -- keeps every existing
        `Event` construction site and test untouched (`plans/
        bl4-attention-events/plan.md`'s explicit design choice)."""
        return [
            event
            for event in self._events
            if event.id not in self._acknowledged_event_ids
        ]

    def acknowledge_event(self, event_id: str) -> bool:
        """Mark `event_id` acknowledged. Returns whether an event with that
        id actually exists in the log -- acknowledging an unknown id is not
        silently accepted, mirroring `ingest`/`tick`'s own "unknown id
        returns `False`" convention elsewhere in this module's siblings
        (`tools.py`'s `watch`/`unwatch`)."""
        if not any(event.id == event_id for event in self._events):
            return False
        self._acknowledged_event_ids.add(event_id)
        return True

    def add_area(
        self,
        center: GeoPosition,
        radius_m: float | None,
        level: Attention,
        source: str,
        sector: Sector | None = None,
        relative_sector: RelativeSector | None = None,
        relative_clock_hour: int | None = None,
    ) -> AttentionArea:
        """Register a new `AttentionArea`, minting its `id` the same way
        `_new_contact_id`/`_new_event_id` mint theirs. Returns the stored
        `AttentionArea` (with its minted `id`) so a caller (`tools.
        watch_area`) can report it back.

        Passing `relative_sector` or `relative_clock_hour` (Stage 5,
        `plans/voice-command-completeness/plan.md` Decision 5) makes this
        an ownship-anchored area (`belief.attention`'s module docstring,
        second kind): `center` is then only its initial projection,
        replaced on every `reproject_relative_areas` call. `sector`,
        `relative_sector`, and `relative_clock_hour` are pairwise mutually
        exclusive -- they are three different frames for the same angular
        filter, and silently letting one win would make the resulting
        area's behaviour depend on `area_wedge_deg`'s precedence rule
        rather than on what the caller asked for."""
        directional = [
            name
            for name, value in (
                ("sector", sector),
                ("relative_sector", relative_sector),
                ("relative_clock_hour", relative_clock_hour),
            )
            if value is not None
        ]
        if len(directional) > 1:
            raise ValueError(
                "add_area takes at most one of sector (compass-absolute), "
                "relative_sector (ownship-relative), or relative_clock_hour "
                "(ownship-relative, single o'clock hour) -- they are "
                f"different frames for the same angular filter, got {directional!r}"
            )
        area = AttentionArea(
            id=self._new_area_id(),
            center=center,
            radius_m=radius_m,
            level=level,
            source=source,
            sector=sector,
            relative_sector=relative_sector,
            relative_clock_hour=relative_clock_hour,
        )
        self._areas[area.id] = area
        return area

    def reproject_relative_areas(
        self, ownship_position: GeoPosition, heading_true_deg: float
    ) -> int:
        """Re-anchor every ownship-anchored area onto ownship's current
        pose, returning how many were updated (0 when none are registered,
        the overwhelmingly common case).

        Called once per telemetry tick from `body.py`'s `Runner.run_once`,
        *before* `ingest`/`tick`, so the same tick's contacts are judged
        against a fresh projection rather than the previous tick's
        (`plans/f10-command-vocabulary/plan.md` D2). Fixed ground areas are
        returned unchanged by `project_relative_area`, so this is safe to
        call with any mix of the two kinds."""
        updated = 0
        for area_id, area in self._areas.items():
            projected = project_relative_area(area, ownship_position, heading_true_deg)
            if projected is not area:
                self._areas[area_id] = projected
                updated += 1
        return updated

    def get_area(self, area_id: str) -> AttentionArea | None:
        """Look up a currently-registered `AttentionArea` by id, or `None`
        if it is not (or no longer) registered. `belief.tasks.TaskStore.
        tick` uses this to resolve a task's area against its live
        projection each tick rather than trusting `PendingIntent.area`'s
        captured reference, which `reproject_relative_areas` above can
        silently leave stale (it replaces the stored entry via
        `dataclasses.replace`, a new object, rather than mutating in
        place) -- see that method's docstring and `belief.tasks`'s module
        docstring for the full rationale."""
        return self._areas.get(area_id)

    def remove_area(self, area_id: str) -> bool:
        """Unregister an `AttentionArea`. Returns whether `area_id` was
        found."""
        if area_id not in self._areas:
            return False
        del self._areas[area_id]
        return True

    def ingest(self, observations: list[Observation], now_sim: float) -> list[Contact]:
        """Run each of `observations` through the percept->contact gate
        against every existing contact and create/update accordingly.

        **Object-permanence shortcut, checked first**
        (`plans/contact-duplication-ambiguity-runaway/plan.md`): if the
        percept's `continues_observation_id` resolves (via
        `_observation_id_to_contact_id`) to a contact, and `belief.decay.
        object_id_continuity_valid` still trusts that contact's identity as
        of `now_sim`, the percept is folded directly onto it -- the
        spatial/class gate is skipped entirely. The class-compatibility
        check (`belief.classification.class_compatibility`) is still applied
        as defense-in-depth against the one residual risk this shortcut
        cannot rule out (DCS reusing an `object_id` across a real
        kill/respawn boundary, see the plan's Risks section): an
        incompatible class falls through to the gate identically to an
        unresolved or expired match, never a forced merge. There is no third
        code path -- only "continuity trusted" vs. "continuity not
        available, use the gate."

        **Gate/ambiguity decision rule** (`plans/pb2-contact-memory/plan.md`
        Stage 1, narrowed within a group by `plans/
        group-contact-identity/plan.md` Stage 3), reached whenever
        continuity does not apply -- a founding observation, a
        non-correlating reacquisition, or an expired/incompatible
        continuity match: exactly one existing contact passes both gates ->
        merge into it; zero -> create a new contact. Two-or-more is no
        longer an unconditional new contact -- see
        `_fold_target_for_ambiguous_candidates`'s own docstring for the
        narrowed rule (air-defence carve-out, then within-group fold, else
        the original new-contact rule) and `association_over_time`'s module
        docstring for why the gate itself still never ranks candidates by a
        best-match score -- that stays the gate's own posture; only what
        `ingest` does with *two or more* passing candidates changed.

        **Same-source, same-poll exclusion** (`plans/group-contact-model/
        plan.md` Stage 3a): two observations sharing both `source` and
        `t_sim` may never resolve to the same contact via the gate branch
        above. This rests on a precondition about both current sources that
        must hold for this rule to be sound, and is not re-checked here --
        post-Stage-2 naked-eye emits one `Observation` per resolution
        cluster (two clusters are separable by construction) and the
        scope/hybrid channel emits one `Observation` per DCS `object_id`
        (two object ids are two real objects), so **neither source can ever
        emit two reports of the same thing in one poll**. A future source
        that could would violate this rule's premise and must be excluded
        from it explicitly.

        Enforced with a read-only pre-scan over `observations`, before the
        main loop below: `_resolve_continuity` is evaluated once per
        observation and memoized (so the main loop never calls it a second
        time -- calling it twice could let a contact refreshed mid-batch
        change its own continuity verdict mid-batch), and every observation
        that resolves by continuity records its contact id under
        `claimed[(source, t_sim)]`. The pre-scan mutates nothing else. Its
        purpose is order-independence: the majority child of a split (see
        `naked_eye_source._build_observations`) claims the parent contact by
        continuity before any minority child reaches the gate, regardless of
        the order `cluster_candidates`/`_build_observations` happened to
        emit them in -- neither defines an order. The main loop then filters
        gate candidates by `candidate.id not in claimed[(source, t_sim)]`
        *before* counting how many pass, so a percept whose only candidates
        are all claimed this poll sees zero and founds a new contact -- the
        same outcome the ambiguity rule already produces, through the same
        code path. Whichever contact an observation ends up on -- merged
        (by continuity or the gate) or founded -- is added to
        `claimed[(source, t_sim)]` before the next observation in the batch
        is processed, so three same-poll, same-source observations against
        one old contact correctly produce three separate contacts rather
        than the third silently merging into the second's brand-new one.

        The gate's own formula (`association_over_time.passes_gate`) is
        untouched by this rule -- it is association bookkeeping, the same
        category as `_resolve_continuity`, not a change to the gate's
        geometry.

        Returns the list of `Contact`s touched by this call, one per
        observation processed, in the same order -- a contact may appear
        more than once if multiple observations in this batch merged into
        it.
        """
        continuity_by_observation_id: dict[str, Contact | None] = {}
        claimed: dict[tuple[str, float], set[str]] = {}
        for observation in observations:
            percept = percept_of(observation)
            resolved = self._resolve_continuity(percept, now_sim)
            continuity_by_observation_id[observation.id] = resolved
            if resolved is not None:
                claimed.setdefault((percept.source, percept.t_sim), set()).add(
                    resolved.id
                )

        touched: list[Contact] = []
        for observation in observations:
            self._observations[observation.id] = observation
            percept = percept_of(observation)
            claim_key = (percept.source, percept.t_sim)

            contact = continuity_by_observation_id[observation.id]
            if contact is not None:
                # Object-permanence continuity is an unambiguous resolution
                # (`plans/group-cohesion-admission-gate/plan.md` §4) -- an
                # independent look confirming identity retires any
                # outstanding fold-displacement budget.
                contact.record(percept)
                contact.fold_displacement_m = 0.0
            else:
                already_claimed = claimed.get(claim_key, set())
                passing = [
                    candidate
                    for candidate in self._contacts.values()
                    if candidate.id not in already_claimed
                    and passes_gate(percept, candidate, now_sim)
                ]

                if len(passing) == 1:
                    fold_target: Contact | None = passing[0]
                    ambiguous_fold = False
                else:
                    fold_target = (
                        self._fold_target_for_ambiguous_candidates(passing, percept)
                        if len(passing) >= 2
                        else None
                    )
                    ambiguous_fold = True

                observer = GeoPosition(
                    x=percept.ownship_at_observation.x,
                    z=percept.ownship_at_observation.z,
                    alt_m=percept.ownship_at_observation.alt_m,
                )

                # `plans/expected-area-look/plan.md` Stage 3a's trigger,
                # "amended 2026-11-11" (`belief.expected_area.
                # eligible_trigger_target`/`a_out_of_view` -- see that
                # module for why the literal "A was not seen this poll"
                # reading was wrong and what replaces it,
                # `.claude/agent-memory/implementer/
                # feedback_tautological_trigger_precondition.md`): a
                # gate-path fold against an eligible, out-of-view A never
                # folds -- B is founded fresh and held instead, so a
                # check can decide whether B really is a second group.
                # The "Third concurrent check" cap (plan, main loop's
                # call 2026-11-11): at `MAX_OPEN_CHECKS` already open,
                # this path falls through to today's fold unchanged --
                # "B called new" is not possible here (fold_target, if
                # any, is a real candidate), so the cap is honoured by
                # simply not opening a third check.
                # `self._expected_area_checks` (main loop's call,
                # 2026-11-11, `__init__`'s own docstring): off by default,
                # so every pre-existing `ContactStore()` call site -- in
                # particular the gate-characterisation tests that hand-
                # build an `Observation` with no continuity -- is
                # unaffected until a caller opts in.
                if (
                    self._expected_area_checks
                    and fold_target is not None
                    and len(self._checks) < MAX_OPEN_CHECKS
                    and eligible_trigger_target(fold_target, percept.t_sim, observer)
                ):
                    contact = Contact.from_percept(self._new_contact_id(), percept)
                    self._contacts[contact.id] = contact
                    threat = b_is_threat(contact)
                    self.open_check(
                        ExpectedAreaCheck(
                            b_id=contact.id,
                            a_id=fold_target.id,
                            kind="fold",
                            opened_sim=now_sim,
                            a_snapshot=copy.deepcopy(fold_target),
                            released=threat,
                            released_sim=now_sim if threat else None,
                        )
                    )
                elif fold_target is not None:
                    if ambiguous_fold:
                        # The one call site that folds ambiguously:
                        # `ambiguous_fold=True` is what tells
                        # `Contact.record` to bound this fuse's own
                        # displacement (`plans/
                        # bounded-fold-displacement/plan.md`, `BL-B58`/
                        # `BL-B59`) -- the budget tracks the *worst
                        # single unretired fold* (`max()`, never
                        # accumulated), never reset here
                        # (`Contact.fold_displacement_m`'s own
                        # docstring; `plans/
                        # group-cohesion-admission-gate/plan.md` §4).
                        contact = fold_target
                        position_before = contact.position
                        contact.record(percept, ambiguous_fold=True)
                        contact.fold_displacement_m = max(
                            contact.fold_displacement_m,
                            math.hypot(
                                contact.position.x - position_before.x,
                                contact.position.z - position_before.z,
                            ),
                        )
                    else:
                        # A single passing candidate is also
                        # unambiguous -- same reset as the continuity
                        # branch above.
                        contact = fold_target
                        contact.record(percept)
                        contact.fold_displacement_m = 0.0
                else:
                    contact = Contact.from_percept(self._new_contact_id(), percept)
                    self._contacts[contact.id] = contact

                    # Stage 3a's trigger, third case: B founded fresh
                    # (no gate match at all) -- is there an earlier,
                    # eligible A it could plausibly be an echo of, or
                    # sit beside? At the cap, both outcomes
                    # (`merge_echo_or_beside_lost_target` returning
                    # "echo" or "beside_lost") already equal "leave B
                    # as founded" -- Decision 2's "silent" for echo
                    # and "B called new" for beside-lost are both
                    # exactly what not opening a check already does
                    # here -- so the cap is honoured by skipping the
                    # scan entirely.
                    if (
                        self._expected_area_checks
                        and len(self._checks) < MAX_OPEN_CHECKS
                    ):
                        certainty_of_a_is_lost = {
                            candidate.id: certainty_of(candidate, now_sim) == "lost"
                            for candidate in self._contacts.values()
                            if candidate.id != contact.id
                        }
                        match = merge_echo_or_beside_lost_target(
                            contact,
                            list(self._contacts.values()),
                            now_sim,
                            observer,
                            certainty_of_a_is_lost=certainty_of_a_is_lost,
                        )
                        if match is not None:
                            nearest, kind = match
                            threat = b_is_threat(contact)
                            self.open_check(
                                ExpectedAreaCheck(
                                    b_id=contact.id,
                                    a_id=nearest.id,
                                    kind=kind,
                                    opened_sim=now_sim,
                                    a_snapshot=copy.deepcopy(nearest),
                                    released=threat,
                                    released_sim=now_sim if threat else None,
                                )
                            )

            claimed.setdefault(claim_key, set()).add(contact.id)
            self._observation_id_to_contact_id[observation.id] = contact.id
            touched.append(contact)
        return touched

    def _fold_target_for_ambiguous_candidates(
        self, passing: list[Contact], percept: Percept
    ) -> Contact | None:
        """`ingest`'s resolution for `len(passing) >= 2` (`plans/
        group-contact-identity/plan.md` Stage 3, "Within-group ambiguity
        resolution") -- the contact to fold `percept` onto, or `None` to
        found a new contact (the pre-Stage-3 rule, kept as the fallback in
        every case this method does not narrow).

        1. **Air-defence carve-out, D6.** If *any* passing candidate's
           believed classification resolves to an `op_class` in
           `AIR_DEFENSE_OP_CLASSES`, returns `None` unconditionally -- a
           visible duplicate is the safe direction for a possible threat;
           a wrong fold is not. Resolved via `belief.classification.
           parent_class_of`, **never** `perception.object_model.
           profile_for` (amendment A3 to the plan, correcting its own body
           text): `profile_for` keyword-matches DCS type designations, so a
           *class*-level belief -- which carries the bare `OP_*` string
           itself, and is what a contact holds before it is identified to
           type, i.e. most of the time at range -- matches no keyword and
           falls into the default bucket. `parent_class_of` is the
           resolver this project settled on for exactly this gap
           (`BL-B47`), and it is the one this method must use or the
           carve-out silently fails to fire for most real SAM contacts.
        2. **Within-group fold, D5 at contact grain.** Otherwise, if every
           passing candidate is currently a member of one and the same
           `Group` (`GroupStore.group_for_contact` -- the pilot-facing
           *currently observed* view; a candidate this returns `None` for
           fails the "one and the same" test exactly like a candidate in a
           different group would), fold onto whichever candidate is
           nearest `percept`'s implied position, ties broken by lowest
           contact id -- the same "nearest, then lowest id" shape Stage 1
           test 6 already applies one level up (clusters choosing among
           ambiguous *groups*; this is candidates choosing among ambiguous
           *contacts* inside one already-believed group).
        3. **Otherwise `None`** -- found a new contact. This is the
           original Stage 1 rule, preserved exactly where it still earns
           its place: candidates in different groups, or not grouped at
           all, where the choice carries real information. See `ingest`'s
           own docstring and this module's own docstring for why narrowing
           it only here (not the gate itself) is sound.

        **No-omniscience check**: reads only `Contact.last_class_raw`
        (believed classification, resolved through the lattice) and
        `GroupStore.group_for_contact`/`Contact.position` (believed group
        membership and fused position) -- never a DCS `object_type` or
        `object_id`. Unchanged boundary."""
        for candidate in passing:
            op_class = parent_class_of(candidate.last_class_raw)
            if op_class is not None and op_class in AIR_DEFENSE_OP_CLASSES:
                return None

        group_ids: set[str] = set()
        for candidate in passing:
            group = self._groups.group_for_contact(candidate.id)
            if group is None:
                return None
            group_ids.add(group.id)
        if len(group_ids) != 1:
            return None

        look_position = implied_position(percept)
        return min(
            passing,
            key=lambda candidate: (
                math.hypot(
                    candidate.position.x - look_position.x,
                    candidate.position.z - look_position.z,
                ),
                candidate.id,
            ),
        )

    def _resolve_continuity(self, percept: Percept, now_sim: float) -> Contact | None:
        """The object-permanence shortcut lookup for one percept -- `None`
        whenever continuity does not apply, in which case `ingest` falls
        through to the ordinary gate. See `ingest`'s docstring for the full
        decision (unresolved index lookup, expired `object_id_continuity_
        valid`, and incompatible class are all treated identically here)."""
        if percept.continues_observation_id is None:
            return None
        contact_id = self._observation_id_to_contact_id.get(
            percept.continues_observation_id
        )
        if contact_id is None:
            return None
        contact = self._contacts.get(contact_id)
        if contact is None:
            return None
        if not object_id_continuity_valid(contact, now_sim):
            return None
        if (
            class_compatibility(percept.classification_raw, contact.last_class_raw)
            == "incompatible"
        ):
            return None
        return contact

    def tick(
        self,
        now_sim: float,
        ownship: OwnshipState | None = None,
        *,
        station: str = STATION_CO_PILOT,
        group_trace_sink: Callable[[Mapping[str, object]], None] | None = None,
    ) -> None:
        """Materialise lifecycle, classification, *and* attention events
        for every known contact as of `now_sim`. For each contact, per event
        kind: compute its current state, compare against the contact's own
        last-emitted snapshot of that state, append the resulting `Event`
        (if any, and if `belief.events.EVENT_COOLDOWN_S` has elapsed since
        this contact last actually emitted that kind -- BL-4's chatter
        suppression) to the log, then update the snapshot regardless of
        whether an event fired or was suppressed by cooldown -- the
        comparison on the *next* `tick()` call must be against this call's
        result, not the last emitted event (see `Contact.last_event_emitted_
        sim`'s docstring for why the cooldown check and the snapshot update
        are deliberately independent).

        **Ordering, per contact: lifecycle event first, then classification,
        then cardinality, then motion, then attention, then range-crossing**
        (`plans/classification-refinement/plan.md` Stage 3, extended by
        `plans/bl4-attention-events/plan.md`, then `plans/
        group-contact-model/plan.md` Stage 4b, then `plans/
        movement-detection/plan.md` Stage 3, then `plans/watch-reporting/
        plan.md` Stage 2) -- a `CONTACT_DETECTED` must precede that same
        contact's first classification refinement, cardinality/motion
        change, or attention change, never follow it. Cardinality and
        motion both sit ahead of attention since all three are
        identity/state-shaped beliefs about what/how-many/whether-moving,
        and attention's own event should still see the contact's fully
        up-to-date facts first. Range-crossing sits last and reuses
        `current_attention` from the attention block directly, rather than
        recomputing `belief.attention.effective_attention` a second time --
        it needs to already know whether this contact is watched.

        **`ownship` (`plans/watch-reporting/plan.md` Stage 2) drives the
        sixth block alone** -- every existing caller passes only `now_sim`,
        which leaves `ownship` at its `None` default and makes the
        range-crossing block a no-op (see that block's own docstring). Not
        threaded into any of the five pre-existing blocks above, which have
        no use for ownship position.

        `station` (`[[BL-B123]]`) is passed straight through to
        `_callout_may_speak`'s own `COCKPIT_MASKS[station]` lookup --
        defaults to `STATION_CO_PILOT`, a true no-op for every
        pre-existing caller.

        **`group_trace_sink` (BL-12 Stage 1, amendment A4) drives the
        eighth block alone** -- passed straight to `belief.groups.
        GroupStore.reconcile`'s own `trace_sink` parameter, keyword-only
        and `None` by default, a true no-op when absent. See that method's
        docstring for what gets passed to it and when.

        **An eighth, cross-contact block runs once per `tick()` call, after
        every contact's per-contact blocks above** (`plans/
        group-reporting/plan.md` Stage 2): associative group-membership
        reconciliation (`belief.groups.GroupStore.reconcile`), placed after
        attention/engagement rather than inside the per-contact loop, since
        it is not a per-contact computation and a group's own disclosure
        (Stage 3) needs each member's already-current attention/threat
        state to render from.

        **`reconcile`'s input is filtered to not-`lost` contacts** (`BL-B23`,
        `body-layer/BACKLOG.md`, found by the Performance Reviewer during
        `plans/group-cohesion-redesign/performance.md`): `_cluster_contacts`
        is O(n^2) in whatever it is handed, and `self._contacts` has no
        delete path at all, so passing it the full historical set makes
        clustering cost scale with **total objects ever folded over the
        sortie**, not with how many are actually out there right now --
        measured there at 70-180 ms/tick for the 500-800-contact band a
        long mission plausibly accumulates. The fix is **not** to prune
        `_contacts` (a `lost` contact is still memory Petrovich should
        have -- `describe_contact`/`get_contact_history` must keep
        answering for it); it is to keep a `lost` contact out of
        *clustering* specifically, the one O(n^2) consumer, via the exact
        same `belief.decay.certainty_of` ladder the first block above
        already computes `current_certainty` from -- no new timestamp, no
        new per-contact field. Re-admission is automatic, not a special
        case: `certainty_of` is a pure function of `now_sim - contact.
        last_seen_sim`, so a contact `ingest` reobserves this same poll
        (which runs before `tick`, see `logger.Runner.run_once`) already
        reads `elapsed_s == 0` here and is included again, with no memory
        of ever having been excluded. Group *coherence* across a member's
        exclusion needs no extra code either: `GroupStore.reconcile`
        already recomputes every cluster from scratch each call and
        reconciles by majority-member-overlap (its own docstring) -- a
        `Group` missing a now-excluded member simply reconciles to a
        smaller cluster (same id, if still >= `GROUP_REPORTING_MIN_
        MEMBERS`) or is dropped (if not), exactly as it already handles any
        other membership change.

        Driven purely by `now_sim`, never wall clock -- calling `tick`
        repeatedly with the same `now_sim` is idempotent after the first
        call (no repeated events), since both snapshots are already up to
        date by then. This is what preserves BL-0's replay determinism: the
        same recorded stream, ticked at the same sim-times, always produces
        the same event log."""
        if ownship is not None:
            # `callout_observable`'s precondition: from here on `Contact.
            # last_observable_sim` is maintained for every contact, so a
            # `None` there means "confirmed never observable", not "never
            # asked". Set before the loop, not inside it -- a store whose
            # only contact is added later must still read as tracked.
            self._observability_tracked = True
        for contact in self._contacts.values():
            current_certainty = certainty_of(contact, now_sim)
            kind = lifecycle_event_kind(
                contact.last_emitted_certainty, current_certainty
            )
            if kind is not None and self._cooldown_elapsed(contact, kind, now_sim):
                self._events.append(
                    Event(
                        id=self._new_event_id(),
                        contact_id=contact.id,
                        kind=kind,
                        t_sim=now_sim,
                        certainty=current_certainty,
                    )
                )
                contact.last_event_emitted_sim[kind] = now_sim
            contact.last_emitted_certainty = current_certainty

            direction = classification_event(
                contact.last_emitted_classification, contact.classification
            )
            if direction is not None and self._cooldown_elapsed(
                contact, CONTACT_CLASSIFICATION_CHANGED, now_sim
            ):
                self._events.append(
                    Event(
                        id=self._new_event_id(),
                        contact_id=contact.id,
                        kind=CONTACT_CLASSIFICATION_CHANGED,
                        t_sim=now_sim,
                        certainty=current_certainty,
                        previous_classification=(
                            contact.last_emitted_classification.value
                            if contact.last_emitted_classification is not None
                            else None
                        ),
                        classification=contact.classification.value,
                        direction=direction,
                    )
                )
                contact.last_event_emitted_sim[CONTACT_CLASSIFICATION_CHANGED] = now_sim
            contact.last_emitted_classification = contact.classification

            current_cardinality = (contact.cardinality.lo, contact.cardinality.hi)
            cardinality_kind = cardinality_event(
                contact.last_emitted_cardinality, current_cardinality
            )
            if cardinality_kind is not None and self._cooldown_elapsed(
                contact, CONTACT_CARDINALITY_CHANGED, now_sim
            ):
                self._events.append(
                    Event(
                        id=self._new_event_id(),
                        contact_id=contact.id,
                        kind=CONTACT_CARDINALITY_CHANGED,
                        t_sim=now_sim,
                        certainty=current_certainty,
                        previous_cardinality=contact.last_emitted_cardinality,
                        cardinality=current_cardinality,
                    )
                )
                contact.last_event_emitted_sim[CONTACT_CARDINALITY_CHANGED] = now_sim
            contact.last_emitted_cardinality = current_cardinality

            # `plans/sortie-2026-09-26-fixes/plan.md` Stage 1 (Fix A):
            # computed once per contact per tick (when `ownship` is given)
            # and reused by both this block and the sixth block below --
            # both are spontaneous-callout paths with the identical
            # structural gap (no visibility check of any kind), per
            # Decision 4.2's choice to fix `CONTACT_MOTION_CHANGED`
            # alongside `CONTACT_RANGE_CROSSED`. `ownship is None` (every
            # pre-existing caller that omits it) leaves this `True` -- a
            # true no-op, matching this block's pre-fix behaviour exactly,
            # since there is no bearing to check without ownship.
            observable_or_grace = (
                _callout_may_speak(contact, ownship, now_sim, station)
                if ownship is not None
                else True
            )

            current_motion: MotionState | None = (
                contact.motion.state if contact.motion is not None else None
            )
            motion_kind = motion_event_kind(contact.last_emitted_motion, current_motion)
            if (
                motion_kind is not None
                and observable_or_grace
                and self._cooldown_elapsed(contact, CONTACT_MOTION_CHANGED, now_sim)
            ):
                self._events.append(
                    Event(
                        id=self._new_event_id(),
                        contact_id=contact.id,
                        kind=CONTACT_MOTION_CHANGED,
                        t_sim=now_sim,
                        certainty=current_certainty,
                        previous_motion=contact.last_emitted_motion,
                        motion=current_motion,
                    )
                )
                contact.last_event_emitted_sim[CONTACT_MOTION_CHANGED] = now_sim
            contact.last_emitted_motion = current_motion

            # `plans/emitter-visibility/plan.md`, `BL-B72` Stage A.
            # Deliberately no `observable_or_grace` check here, unlike the
            # `CONTACT_MOTION_CHANGED` block immediately above -- that
            # check is a historical, pre-`plans/callout-observability-
            # gate/debug.md` emission-time gate, kept there only because it
            # predates the comprehensive fix; the comprehensive fix
            # (`belief.callouts.CalloutScheduler.tick`'s own gate) already
            # covers every member of `_TEMPLATED_KINDS` uniformly at
            # speak-time, `CONTACT_BURNING_SEEN` included once it joins
            # that set, so a second gate here would be the redundancy that
            # module's docstring warns against inventing per-kind.
            burning_kind = burning_event_kind(
                contact.last_emitted_burning, contact.is_burning
            )
            if burning_kind is not None and self._cooldown_elapsed(
                contact, CONTACT_BURNING_SEEN, now_sim
            ):
                self._events.append(
                    Event(
                        id=self._new_event_id(),
                        contact_id=contact.id,
                        kind=CONTACT_BURNING_SEEN,
                        t_sim=now_sim,
                        certainty=current_certainty,
                    )
                )
                contact.last_event_emitted_sim[CONTACT_BURNING_SEEN] = now_sim
            contact.last_emitted_burning = contact.is_burning

            # `plans/emitter-visibility/plan.md`, `BL-B73` Stage B --
            # `is_firing`'s direct sibling block, same no-`observable_or_
            # grace`-check reasoning as `CONTACT_BURNING_SEEN` just above
            # (`CalloutScheduler.tick`'s own gate already covers every
            # `_TEMPLATED_KINDS` member uniformly at speak-time). Unlike
            # burning, this kind *is* exempt from that gate at the speech
            # layer for its own reason -- see `belief.callouts.
            # _OBSERVABILITY_EXEMPT_KINDS`'s docstring for why it is not
            # listed there either: the exemption bar is about *silencing*
            # an already-watched threat cue, which does not apply to a
            # kind this gate does not suppress in the first place.
            firing_kind = firing_event_kind(
                contact.last_emitted_firing, contact.is_firing
            )
            if firing_kind is not None and self._cooldown_elapsed(
                contact, CONTACT_FIRING_SEEN, now_sim
            ):
                self._events.append(
                    Event(
                        id=self._new_event_id(),
                        contact_id=contact.id,
                        kind=CONTACT_FIRING_SEEN,
                        t_sim=now_sim,
                        certainty=current_certainty,
                        targets_ownship=contact.firing_targets_ownship,
                        firing_visible=contact.firing_visible,
                    )
                )
                contact.last_event_emitted_sim[CONTACT_FIRING_SEEN] = now_sim
            contact.last_emitted_firing = contact.is_firing

            current_attention, _area_id = effective_attention(
                contact.attention, contact.last_position, self.areas
            )
            attention_kind = attention_event_kind(
                contact.last_emitted_attention, current_attention
            )
            if attention_kind is not None and self._cooldown_elapsed(
                contact, CONTACT_ATTENTION_CHANGED, now_sim
            ):
                self._events.append(
                    Event(
                        id=self._new_event_id(),
                        contact_id=contact.id,
                        kind=CONTACT_ATTENTION_CHANGED,
                        t_sim=now_sim,
                        certainty=current_certainty,
                        previous_attention=contact.last_emitted_attention,
                        attention=current_attention,
                    )
                )
                contact.last_event_emitted_sim[CONTACT_ATTENTION_CHANGED] = now_sim
            contact.last_emitted_attention = current_attention

            # Sixth block: whole-kilometre range crossings for a watched
            # contact (`plans/watch-reporting/plan.md` Decisions 1/5/5a).
            # **Gated (and its own bookkeeping kept) at emission, not via a
            # pure comparison function in `events.py`** -- unlike every
            # block above, `last_announced_range_band` is only meaningful for
            # a watched contact, and computing/emitting it for every
            # contact in the theatre would flood the event log (see
            # `CONTACT_RANGE_CROSSED`'s own docstring).
            if ownship is not None:
                is_watched = current_attention in ("watch", "priority")
                if not is_watched:
                    # Decision 1: clear on un-watch so a re-watched contact
                    # re-seeds rather than comparing against a stale mark.
                    contact.last_announced_range_band = None
                elif contact.last_announced_range_band is None:
                    # Decision 1: silent seed -- the first tick this
                    # contact is watched (or the first tick after being
                    # re-watched), emit nothing.
                    observer = GeoPosition(
                        x=ownship.x, z=ownship.z, alt_m=ownship.alt_m
                    )
                    contact.last_announced_range_band = band_index(
                        range_m(observer, contact.last_position)
                    )
                else:
                    observer = GeoPosition(
                        x=ownship.x, z=ownship.z, alt_m=ownship.alt_m
                    )
                    range_m_value = range_m(observer, contact.last_position)
                    # Range bands, not whole kilometres (user, 2026-12-06:
                    # "yes, do it" to firing only when the spoken band
                    # changes). The band edges (`belief.range_bands`) are
                    # the same ones the report says, so the line is news
                    # exactly when its words change.
                    current_band = band_index(range_m_value)
                    if current_band != contact.last_announced_range_band:
                        # Decision 5a-i: the deadband is the belief's own
                        # down-range uncertainty, floored/ceilinged rather
                        # than a bare tuned constant.
                        sigma_m = contact.position.range_uncertainty_m(observer)
                        if sigma_m <= RANGE_CROSS_MAX_SIGMA_M:
                            # The single km-mark boundary between the old
                            # and new bands -- for an adjacent (+-1 km)
                            # crossing, the one shared edge; for a rarer
                            # multi-km jump in one tick (e.g. a
                            # reacquisition after a gap), the first edge
                            # outside the narrower of the two bands.
                            boundary_m = edge_between(
                                current_band, contact.last_announced_range_band
                            )
                            deadband_m = max(RANGE_CROSS_MIN_DEADBAND_M, sigma_m)
                            past_deadband = (
                                abs(range_m_value - boundary_m) >= deadband_m
                            )
                            # Decision 5: gate on freshness, not just the
                            # arithmetic -- a decayed position must never
                            # manufacture a crossing nobody observed. An
                            # `"estimated"` contact keeps its own last-
                            # announced mark untouched (resumes announcing
                            # on reacquisition), which is why this check
                            # guards the field update below too, not only
                            # the event.
                            fresh = certainty_of(contact, now_sim) in (
                                "observed",
                                "tracked",
                            )
                            # Fix A (Stage 1): the observability gate
                            # governs both the event and the `last_
                            # announced_range_band` update, matching `fresh`'s
                            # own shape immediately above -- a contact that
                            # has been unobservable past the grace window
                            # must not silently adopt a new baseline either,
                            # the same "nobody observed it" reasoning as the
                            # freshness gate.
                            if past_deadband and fresh and observable_or_grace:
                                if self._cooldown_elapsed(
                                    contact, CONTACT_RANGE_CROSSED, now_sim
                                ):
                                    self._events.append(
                                        Event(
                                            id=self._new_event_id(),
                                            contact_id=contact.id,
                                            kind=CONTACT_RANGE_CROSSED,
                                            t_sim=now_sim,
                                            certainty=current_certainty,
                                            previous_range_band=contact.last_announced_range_band,
                                            range_band=current_band,
                                        )
                                    )
                                    contact.last_event_emitted_sim[
                                        CONTACT_RANGE_CROSSED
                                    ] = now_sim
                                contact.last_announced_range_band = current_band

            # Seventh block: believed engagement state for a watched
            # contact (`plans/watch-reporting/plan.md` Decision 4).
            # Reuses `is_watched` from the sixth block above -- both are
            # only meaningful for a watched contact, and both are gated
            # (and their own bookkeeping kept) at emission, not via a pure
            # comparison function in `events.py` (see `CONTACT_ENGAGEMENT_
            # CHANGED`'s own docstring).
            if ownship is not None:
                envelope = envelope_for(contact.classification) if is_watched else None
                if envelope is None:
                    # Not watched, or `belief.threat.envelope_for` has
                    # nothing for this belief (unresolved, or a class/type
                    # with no threat row) -- clear both pieces of state so
                    # a later re-watch/re-classification re-seeds rather
                    # than comparing against a stale mark.
                    contact.last_emitted_engagement = None
                    contact.los_masked_since_sim = None
                else:
                    observer = GeoPosition(
                        x=ownship.x, z=ownship.z, alt_m=ownship.alt_m
                    )
                    range_m_value = range_m(observer, contact.last_position)
                    prior_engaged = (
                        contact.last_emitted_engagement
                        if contact.last_emitted_engagement is not None
                        else False  # Decision 1: seed as outside
                    )
                    max_range_m = envelope.range_max_m * (
                        ENGAGEMENT_LEAVING_HYSTERESIS if prior_engaged else 1.0
                    )
                    range_ok = envelope.range_min_m <= range_m_value <= max_range_m
                    alt_ok = ownship.alt_agl_m >= envelope.alt_min_m

                    if not (range_ok and alt_ok):
                        # Short-circuit: `current_engaged` is `False`
                        # whatever LOS says, so asking is pure cost. Watch
                        # count is not capped in code either: one
                        # `AttentionArea` ("watch left") can pull an
                        # arbitrary number of contacts into
                        # watch-equivalent attention.
                        #
                        # **The reset is load-bearing, not tidying.**
                        # Skipping the term also skips the masking
                        # bookkeeping below, so without it a contact that
                        # drifts out of range keeps a stale
                        # `los_masked_since_sim`; on re-entry `masked_for_s`
                        # is instantly far past `LOS_MASK_CONFIRM_S` and it
                        # reads as masked on its first tick back. Clearing
                        # it also states the honest thing: a masking dwell
                        # accumulated while the threat could not reach us
                        # measures nothing worth carrying.
                        los_ok = True
                        contact.los_masked_since_sim = None
                    elif (
                        contact.live_los_clear is None
                        or (now_sim - contact.last_seen_sim) > OBSERVED_WINDOW_S
                    ):
                        # `plans/dcs-driven-los/plan.md` (X-B29): no fresh
                        # live verdict -- either the naked-eye channel has
                        # never carried one for this contact this poll, or
                        # it is stale relative to the last time Petrovich
                        # actually looked at it. Correct degradation is
                        # fail-open, the same posture as "no world-model
                        # connection" under the pre-X-B29 design: a watch is
                        # a standing instruction to keep looking, not a
                        # subscription to continuous truth (plan SS11a) --
                        # with no fresh look, there is nothing to clear a
                        # danger state on.
                        los_ok = True
                        contact.los_masked_since_sim = None
                    elif contact.live_los_clear:
                        contact.los_masked_since_sim = None
                        los_ok = True
                    else:
                        if contact.los_masked_since_sim is None:
                            contact.los_masked_since_sim = now_sim
                        masked_for_s = now_sim - contact.los_masked_since_sim
                        # Decision 5a-ii: a masked verdict may only
                        # clear a danger state after holding
                        # continuously for LOS_MASK_CONFIRM_S -- until
                        # then, still treated as having LOS (fail-open,
                        # in the direction of not clearing a warning
                        # too eagerly).
                        los_ok = masked_for_s < LOS_MASK_CONFIRM_S

                    current_engaged = range_ok and alt_ok and los_ok
                    if current_engaged != prior_engaged and self._cooldown_elapsed(
                        contact, CONTACT_ENGAGEMENT_CHANGED, now_sim
                    ):
                        self._events.append(
                            Event(
                                id=self._new_event_id(),
                                contact_id=contact.id,
                                kind=CONTACT_ENGAGEMENT_CHANGED,
                                t_sim=now_sim,
                                certainty=current_certainty,
                                previous_engaged=prior_engaged,
                                engaged=current_engaged,
                            )
                        )
                        contact.last_event_emitted_sim[CONTACT_ENGAGEMENT_CHANGED] = (
                            now_sim
                        )
                    contact.last_emitted_engagement = current_engaged

        # Eighth block, cross-contact: associative group reconciliation
        # (`plans/group-reporting/plan.md` Stage 2). Unlike the seven
        # blocks above, this is not a per-contact computation and cannot
        # live inside the loop -- it runs once per `tick()` call, after
        # every contact's attention (and this call's engagement) state is
        # already current, since a group's own rendering (Stage 3) needs
        # each member's up-to-date attention/threat to lead the line with.
        #
        # `BL-B23`: filtered to not-`lost` contacts -- see this method's
        # own docstring above for why this is the right exclusion
        # (clustering input only) rather than pruning `_contacts` itself.
        # `plans/expected-area-look/plan.md` Stage 3a's own "while held"
        # bullet ("excluded from `GroupStore.reconcile` ... still glassed
        # for classification") -- a held B's own identity is not yet
        # settled, so it must not be clustered as a group member (or
        # counted toward one) until the check resolves. `has_open_check`,
        # not `callout_held`: this exclusion applies for the whole hold,
        # regardless of whether the check has already released B's own
        # callout (release only ever changes whether B's *callout* is
        # held, per that method's own docstring).
        self._groups.reconcile(
            [
                contact
                for contact in self._contacts.values()
                if certainty_of(contact, now_sim) != "lost"
                and not self.has_open_check(contact.id)
            ],
            now_sim,
            trace_sink=group_trace_sink,
        )

    @staticmethod
    def _cooldown_elapsed(contact: Contact, kind: EventKind, now_sim: float) -> bool:
        """Whether `EVENT_COOLDOWN_S` has elapsed since `contact` last
        actually emitted an event of `kind` -- `True` (no suppression) if it
        never has. Gates emission only; never gates the state-snapshot
        comparison that decided a change occurred (see `tick`'s docstring)."""
        last_emitted = contact.last_event_emitted_sim.get(kind)
        return last_emitted is None or (now_sim - last_emitted) >= EVENT_COOLDOWN_S

    def _new_contact_id(self) -> str:
        self._next_contact_number += 1
        return f"{_CONTACT_ID_PREFIX}_{self._next_contact_number}"

    def _new_event_id(self) -> str:
        self._next_event_number += 1
        return f"{_EVENT_ID_PREFIX}_{self._next_event_number}"

    def _new_area_id(self) -> str:
        self._next_area_number += 1
        return f"{_AREA_ID_PREFIX}_{self._next_area_number}"
