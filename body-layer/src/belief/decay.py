"""Per-attribute decay half-lives and the `certainty` lifecycle ladder --
implementing `docs/concept/PETROBRAIN_RUNTIME.md`'s "Uncertainty and
memory decay" section (identity
slow, exact position fast, general area medium/slow, motion medium) as one
table, per that section's own framing: "those differences should come from
structured confidence, not improvised wording."

The concept doc does not name concrete seconds or a closed `certainty` enum
-- both are placeholder judgment calls made here, once; what matters
structurally is that they live in one table (`association_over_time.py`'s
`SCOPE_UNCERTAINTY_M`/`GATE_GROWTH_RATE_MPS` are the same kind of
documented, revisitable constant).

Four of the five half-lives are consumed. `POSITION_HALF_LIFE_S` drives
`position_confidence`'s numeric decay below; `certainty_of`'s own
tracked/estimated boundary does not read it -- see that function's
docstring. `LOST_THRESHOLD_S` drives `certainty_of`'s lost boundary.
`IDENTITY_HALF_LIFE_S` drives `classification_confidence_at`, keyed off
`ClassificationBelief.established_sim` rather than `contact.last_seen_sim`
-- identity confidence decays from when the classification claim was last
confirmed, not from when the contact itself was last observed at all.
`MOTION_HALF_LIFE_S` drives `motion_confidence_at` below, the same shape.
`GENERAL_AREA_HALF_LIFE_S` is unconsumed -- `Contact` does not track a
general-area field to decay independently; it stays declared so the *one
table* this module promises remains complete, and a general-area field
extends this table rather than starting a second one elsewhere.
`OBJECT_ID_MEMORY_S` is not a sixth independent half-life but a reuse of
`IDENTITY_HALF_LIFE_S` under a second name, drawn straight from this same
table rather than an ad hoc timeout -- see its own docstring below.

`MOTION_STOP_CONFIRM_S` (`belief.motion.fold_motion`'s demotion gate) is
declared here, not in
`belief/motion.py` -- it is a decay-adjacent timing constant in the same
family as `LOST_THRESHOLD_S`/`OBJECT_ID_MEMORY_S` above, not part of the
fold *rule* itself, and this keeps every named-seconds constant this module
promises to hold in one table.

`GROUP_REIDENTIFY_WINDOW_S` is in this table for the same reason -- a named-seconds window, derived
from `POSITION_HALF_LIFE_S` rather than independently chosen -- even though
its consumer (`belief.groups.GroupStore.reconcile`) lives in a different
module; see its own docstring below.

All functions here are pure functions of `(contact, now_sim)` -- no ticker,
no mutation, no wall-clock. `ContactStore.tick` (`contacts.py`) is the only
caller that turns `certainty_of`'s result into a state change.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Final, Literal

import tuning
from belief.association_over_time import contact_growth_rate_mps
from perception.gaze import FOCUS_DWELL_S, SCAN_CYCLE_PERIOD_S, WORST_REVISIT_S
from perception.source import SOURCE_PETROVICH_RADIO

if TYPE_CHECKING:
    from belief.contacts import Contact

#: Slowest-decaying attribute: what a contact *is*. A crew member does not
#: forget "that was a BMP" on the timescale it takes the BMP to drive out of
#: sight -- identity should long outlive position confidence. Consumed by
#: `classification_confidence_at` below, which decays `Contact.
#: classification.confidence` (never `.level`, which stays sticky by
#: design -- see `belief.classification`'s module docstring) since this
#: claim's `established_sim`.
IDENTITY_HALF_LIFE_S: Final[float] = tuning.real(
    "belief.decay.IDENTITY_HALF_LIFE_S", 600.0, lo=60.0, hi=1800.0, status="judgement"
)

#: Fastest-decaying attribute: the exact perceived position -- "trust the
#: exact spot for about half a minute, then start hedging."
#:
#: **Not calibrated against the per-class growth rates.** The 30.0 s was
#: sized as the time a ground vehicle needs to move roughly its own
#: uncertainty radius at `belief.position_belief.GATE_GROWTH_RATE_MPS`
#: (20 m/s), but the growth rate actually applied to a contact's covariance
#: is `belief.position_belief.plausible_speed_mps`'s per-`op_class` rate
#: (2.0-15.0 m/s; 0.0 for an entrenched installation) --
#: `GATE_GROWTH_RATE_MPS` is only a mechanism default and `belief.groups`'
#: empty-composition fallback. Both assertions below still hold, and no
#: sortie evidence says the value is wrong.
#:
#: Consumed by `position_confidence`'s exponential decay curve below.
#: **Not read by `certainty_of`'s tracked/estimated split** -- that
#: boundary is growth-distance-based, see `distance_since_last_seen_m`
#: below.
POSITION_HALF_LIFE_S: Final[float] = tuning.real(
    "belief.decay.POSITION_HALF_LIFE_S", 30.0, lo=20.0, hi=120.0, status="judgement"
)

#: Medium decay: which way it was moving. Slower than exact position (a
#: heading estimate stays plausible longer than a point position does) but
#: faster than "roughly where it is" -- per the concept doc's own ordering.
#: Consumed by `motion_confidence_at` below, decaying
#: `Contact.motion.confidence` since `MotionBelief.established_sim` -- the
#: identical shape `classification_confidence_at` has for identity.
MOTION_HALF_LIFE_S: Final[float] = 60.0

#: How long a `"moving"` claim must see continuous sub-threshold
#: (`apparent_motion=False`) evidence before `belief.motion.fold_motion`
#: actually demotes it to `"stopped"` -- the asymmetric promote-fast/
#: demote-slow rule `belief.motion`'s own module docstring states in full.
#: Uncalibrated (same debt class as `optics.BINOCULAR_OPTIC`'s
#: stabilisation penalty and `perception.motion.MOTION_COCKPIT_PENALTY`):
#: named, isolated, and movable in one place. Chosen as a small multiple of
#: a naked-eye poll interval -- long enough that one noisy sub-threshold
#: reading near the gate's own boundary doesn't immediately flip a genuinely
#: still-moving contact to "stopped," short enough that a crew member does
#: not keep hearing "moving" long after a vehicle has visibly halted.
MOTION_STOP_CONFIRM_S: Final[float] = 5.0

#: How long a **masked**
#: LOS verdict must hold continuously before an engagement danger state is
#: allowed to clear, `MOTION_STOP_CONFIRM_S`'s direct twin (same
#: uncalibrated-placeholder status, same "named, isolated, movable in one
#: place" reasoning). **Deliberately asymmetric, in the fail-open
#: direction**: a **clear** verdict (the threat can see us) takes effect
#: immediately, no dwell -- only a masked-therefore-safer verdict has to
#: wait. A false danger call costs the pilot a glance; a missed one costs
#: the aircraft, so the dwell only ever delays the *optimistic* transition,
#: never the cautious one. Consumed by `belief.contacts.ContactStore.tick`'s
#: seventh block via `Contact.los_masked_since_sim`, `motion_pending_stop_
#: since_sim`'s direct twin in shape.
LOS_MASK_CONFIRM_S: Final[float] = 5.0

#: The grace window over which a spontaneous callout (`belief.contacts.ContactStore.
#: tick`'s sixth block, `CONTACT_RANGE_CROSSED`, and the fifth block,
#: `CONTACT_MOTION_CHANGED`) may still fire for a contact that is currently
#: unobservable (behind the cockpit mask from every gaze direction),
#: measured from `Contact.last_observable_sim` -- the sim time he was last
#: *confirmed* observable, `None` meaning never.
#:
#: **That direction is deliberate and the opposite of `LOS_MASK_CONFIRM_S`'s
#: shape above.** An `unobservable_since_sim` mirroring it -- elapsed time
#: since the mask check *started* failing -- is broken for this purpose: a
#: contact masked continuously since it was founded has an
#: elapsed-since-first-failure of 0, so it would be granted a full grace
#: window on its very first tick and spoken about despite never once having
#: been seen. Measuring from the last confirmed sighting instead denies
#: grace unconditionally to a contact that was never observed, while still
#: granting it to one seen and then briefly occluded.
#:
#: The value itself is **a starting value to tune against a
#: flown sortie, not a measurement** -- proposed as roughly `OBSERVED_
#: WINDOW_S / 1.6`: short enough that a sustained rear-hemisphere leg of an
#: orbit does go quiet, long enough to cover "slid behind the doorframe for
#: a few seconds" (the user's own wording) without treating a brief
#: occlusion as silence. A grace window on unobservability rather than a
#: bare gaze-cone gate: the no-omniscience invariant, applied to callouts.
CALLOUT_OBSERVABILITY_GRACE_S: Final[float] = 10.0

#: Medium/slow decay: the general area, independent of the exact point.
#: Slower than motion -- "somewhere near that village" stays true long after
#: "moving north at that exact spot" has gone stale. Not consumed (no
#: `general_area` field exists on `Contact`).
GENERAL_AREA_HALF_LIFE_S: Final[float] = 180.0

#: The window within which a contact counts as "currently being perceived"
#: rather than merely "recently tracked" -- **derived from the naked-eye
#: scan cycle.** Petrovich scans rather than seeing the whole envelope at
#: once, so a flank o'clock is genuinely un-gazed for up to
#: `perception.gaze.SCAN_CYCLE_PERIOD_S - perception.gaze.FOCUS_DWELL_S`
#: (14 s) of every 16 s cycle while still being tracked perfectly well --
#: a 5.0 s window would hedge "observed" language on nearly every tick for
#: a flank contact he is watching correctly. `SCAN_CYCLE_PERIOD_S` (16.0) is the smallest value
#: that clears the lower bound below with margin for a poll landing
#: awkwardly, and reads as exactly what it means: "seen within the current
#: scan cycle." Both assertions below test a real failure mode, not a
#: tautology -- see `perception.gaze`'s own module docstring for the
#: worked derivation.
OBSERVED_WINDOW_S: Final[float] = SCAN_CYCLE_PERIOD_S

# Lower bound: below `SCAN_CYCLE_PERIOD_S - FOCUS_DWELL_S` (the worst-case
# flank gap -- a cone visited for one dwell, not revisited for the rest of
# the cycle), a contact Petrovich is tracking correctly would read as
# "not observed" for most of every cycle. A later tuning pass that shrinks
# `OBSERVED_WINDOW_S` without noticing this relationship trips this
# assertion instead of silently reintroducing that hedge.
assert SCAN_CYCLE_PERIOD_S - FOCUS_DWELL_S < OBSERVED_WINDOW_S, (
    "OBSERVED_WINDOW_S must clear the worst-case flank gap "
    "(SCAN_CYCLE_PERIOD_S - FOCUS_DWELL_S) or a correctly-tracked flank "
    "contact reads as unobserved for most of every scan cycle"
)

# Upper bound: `POSITION_HALF_LIFE_S` is `position_confidence`'s own decay
# half-life, not anything `certainty_of`'s tracked/estimated split reads --
# that split is growth-distance-based (see
# `distance_since_last_seen_m`/`LAST_I_SAW_GROWTH_THRESHOLD_M` below). This
# assertion protects a narrower concern: at or above `POSITION_HALF_
# LIFE_S`, `position_confidence` would already read a *currently observed*
# contact (`elapsed_s <= OBSERVED_WINDOW_S`) as more than half-decayed
# numerically -- Petrovich doubting a contact he currently sees.
#
# **A pilot override cannot trip this**: `tuning.
# _check_scan_decay_coupling` enforces this exact relationship across
# `perception.gaze.FOCUS_DWELL_S`, `perception.gaze.SCAN_PLAN`, and
# `POSITION_HALF_LIFE_S` *before* any of the three is finally bound,
# rejecting whichever of them the override file set and falling back to
# their code defaults -- so by the time this line runs, the only way left
# to trip it is a change to the code defaults themselves, which is exactly
# what this assert still exists to catch loudly. See `tuning.py`'s module
# docstring for the full mechanism.
assert OBSERVED_WINDOW_S < POSITION_HALF_LIFE_S, (
    "OBSERVED_WINDOW_S must stay below POSITION_HALF_LIFE_S or "
    "position_confidence already reads a currently-observed contact as "
    "numerically doubted"
)

#: Past this much elapsed time since last observed, a contact is considered
#: lost outright rather than merely stale -- set to 4x `POSITION_HALF_LIFE_S`,
#: so the two must be retuned together.
#: Four times over is long enough that "estimated" (stale-but-plausible) has had room to mean
#: something distinct from "tracked", short enough that a contact does not
#: linger indefinitely as "estimated" once the crew has plainly lost it.
LOST_THRESHOLD_S: Final[float] = tuning.real(
    "belief.decay.LOST_THRESHOLD_S", 120.0, lo=30.0, hi=600.0, status="judgement"
)

#: The object-permanence expiry window: how long a resolved `Observation.continues_observation_id`
#: match is still trusted as "the same real object," keyed off `contact.
#: last_seen_sim` (see `object_id_continuity_valid` below). Reused directly
#: from `IDENTITY_HALF_LIFE_S`, not an independently-chosen number -- object
#: id continuity is itself an identity claim ("I still believe this is the
#: same vehicle"), and this module's own docstring already names identity as
#: the slowest-decaying attribute. Deliberately *not* `LOST_THRESHOLD_S`:
#: that threshold governs the position/tracking narrative
#: (`certainty_of` below), and tying object_id memory to it would nullify
#: the identity claim at exactly the moment ("I lost him") the crew should
#: still trust it most. Deliberately larger than `LOST_THRESHOLD_S` (600s
#: > 120s) so a contact can pass all the way through "observed -> tracked ->
#: estimated -> lost" and still be validly reacquired via continuity in the
#: 120-600s window -- the "I lost him... it's the same guy" case. Inherits
#: `IDENTITY_HALF_LIFE_S`'s own placeholder-judgment-call status (see that
#: constant's docstring) -- revisit this constant specifically, not that one
#: first, if live sessions show continuity trusted too long or not long
#: enough; the two are conceptually distinct claims that happen to share a
#: value, not permanently coupled.
OBJECT_ID_MEMORY_S: Final[float] = IDENTITY_HALF_LIFE_S

#: How long a persisted `belief.groups.Group` is *kept*, properties
#: frozen, after the reconcile at which a cluster last actually matched it
#: (`Group.last_observed_sim`), before `GroupStore.reconcile`'s expire
#: phase drops it. This is what makes the property-match phase possible:
#: without it, an unobserved group would be dropped on the very next
#: reconcile, so a cluster returning under fresh member-contact-ids would
#: always found a new group, never recover the old one.
#:
#: **Derived, not chosen independently**: 2x `POSITION_HALF_LIFE_S` (30.0),
#: bounded by scope (the belief layer keeps seconds-to-a-minute; `BL-8`
#: takes the rest) -- a group should not be re-identifiable for materially
#: longer than the position belief itself stays "tracked" rather than
#: "estimated". Past this window, re-identification is `BL-8`'s horizon by
#: decision, not by cost.
GROUP_REIDENTIFY_WINDOW_S: Final[float] = 2.0 * POSITION_HALF_LIFE_S

# I2 (cross-key coupling) -- the real cliffs a *busy* revisit (not just a quiet sweep, which I1 above
# already covers) can actually fall off: past `LOST_THRESHOLD_S` a flank
# contact not glassed inside one busy window would go lost -> reacquired
# every busy cycle (audible `CONTACT_REACQUIRED` churn), and past
# `GROUP_REIDENTIFY_WINDOW_S` its group would expire and re-form. Both are
# real failure modes a per-key `lo`/`hi` bound cannot see on its own --
# `LOST_THRESHOLD_S`'s own `lo` of 30 makes it reachable by a single
# in-bounds override today. `tuning._check_scan_decay_coupling` enforces
# this across the five coupled keys before any of them is finally bound,
# the same mechanism I1 above already relies on -- by the time this line
# runs, only a change to the code defaults themselves could trip it.
assert WORST_REVISIT_S < min(LOST_THRESHOLD_S, GROUP_REIDENTIFY_WINDOW_S), (
    "WORST_REVISIT_S must stay below both LOST_THRESHOLD_S and "
    "GROUP_REIDENTIFY_WINDOW_S or a busy scan cycle would lose/re-form a "
    "flank contact or group every cycle"
)

#: The certainty lifecycle ladder. Four levels, evaluated top-down in
#: `certainty_of` (first match wins) rather than as independent predicates:
#:
#:   observed  -- currently being perceived (within `OBSERVED_WINDOW_S`).
#:   tracked   -- recently seen; plausible displacement since then is still
#:                small (within `LAST_I_SAW_GROWTH_THRESHOLD_M`, see
#:                `distance_since_last_seen_m` below, not a bare
#:                elapsed-time band).
#:   estimated -- plausible displacement has grown past that distance, but
#:                the contact is not yet given up on (within
#:                `LOST_THRESHOLD_S`).
#:   lost      -- past `LOST_THRESHOLD_S` since last observed.
#:
#: `docs/concept/PETROBRAIN_RUNTIME.md`'s "Uncertainty and memory decay"
#: section names the four *wordings* this ladder must support ("I see him." /
#: "I think he was..." / "Last saw him..." / "I lost him.") without naming
#: the enum itself -- this is that enum, derived to match.
Certainty = Literal["observed", "tracked", "estimated", "lost"]

#: How far a contact could plausibly have moved since it was last seen
#: (`distance_since_last_seen_m` below) before `certainty_of` hedges it as
#: "estimated" ("last I saw") rather than stating it as "tracked" fact --
#: user's rule, 0.5 km for a mobile unit, not independently derived. An immobile contact (`distance_since_last_seen_m` always
#: `0.0`, `association_over_time.contact_growth_rate_mps`'s `profile.
#: immobile` branch) never crosses this threshold and so never reaches
#: "estimated" by this route -- it stays "tracked" fact until elapsed time
#: alone hands it to mission memory ("lost" stays purely elapsed-time,
#: unaffected by this threshold).
LAST_I_SAW_GROWTH_THRESHOLD_M: Final[float] = tuning.real(
    "belief.decay.LAST_I_SAW_GROWTH_THRESHOLD_M",
    500.0,
    lo=100.0,
    hi=2000.0,
    status="agreed-guess",
)


def distance_since_last_seen_m(contact: Contact, now_sim: float) -> float:
    """How far `contact` could plausibly have moved since it was last seen
    -- `association_over_time.contact_growth_rate_mps(contact) * elapsed_s`.
    The one quantity `certainty_of`'s tracked/estimated hedge keys on
    (growth, not total position uncertainty)."""
    elapsed_s = max(0.0, now_sim - contact.last_seen_sim)
    return contact_growth_rate_mps(contact) * elapsed_s


def certainty_of(contact: Contact, now_sim: float) -> Certainty:
    """The contact's current `Certainty`, evaluated top-down against elapsed
    time since `contact.last_seen_sim`, with the tracked/estimated boundary
    additionally keyed on plausible displacement (see the ladder's own
    docstring above). Pure -- does not read or write
    `contact.last_emitted_certainty`; that comparison is `events.
    lifecycle_event_kind`'s job, not this function's."""
    elapsed_s = max(0.0, now_sim - contact.last_seen_sim)
    if elapsed_s <= OBSERVED_WINDOW_S and (
        contact.last_percept is None
        or contact.last_percept.source != SOURCE_PETROVICH_RADIO
    ):
        return "observed"
    if elapsed_s <= LOST_THRESHOLD_S:
        if distance_since_last_seen_m(contact, now_sim) < LAST_I_SAW_GROWTH_THRESHOLD_M:
            return "tracked"
        return "estimated"
    return "lost"


def position_confidence(contact: Contact, now_sim: float) -> float:
    """Numeric position confidence, `(0, 1]`, exponentially decaying with a
    half-life of `POSITION_HALF_LIFE_S` since `contact.last_seen_sim` --
    the numeric counterpart to `certainty_of`'s discrete ladder above, and the one number `belief.
    enrichment`'s `position`/`semantic`/`motion_when_seen` fields all key
    off. Pure, like every other function in this module -- no ticker, no
    mutation, no wall-clock."""
    elapsed_s = max(0.0, now_sim - contact.last_seen_sim)
    return math.pow(0.5, elapsed_s / POSITION_HALF_LIFE_S)


def classification_confidence_at(contact: Contact, now_sim: float) -> float:
    """Numeric classification confidence, `(0, 1]`, exponentially decaying
    with a half-life of `IDENTITY_HALF_LIFE_S` since `contact.classification.
    established_sim` -- the identity-attribute counterpart to `certainty_of`'s
    position-keyed ladder above, per this module's docstring. Decays only the
    *number*; `contact.classification.level` never decays (stays sticky by
    design, `belief.classification`'s module docstring) and this function
    does not touch it -- callers that need the folded claim's value/level
    still read `contact.classification` directly, only its `confidence` is
    read through here. Pure, like every other function in this module -- no
    ticker, no mutation, no wall-clock."""
    elapsed_s = max(0.0, now_sim - contact.classification.established_sim)
    return contact.classification.confidence * math.pow(
        0.5, elapsed_s / IDENTITY_HALF_LIFE_S
    )


def cardinality_confidence_at(contact: Contact, now_sim: float) -> float:
    """Numeric cardinality confidence, `(0, 1]`, exponentially decaying with
    a half-life of `IDENTITY_HALF_LIFE_S` since `contact.cardinality.
    established_sim` -- `classification_confidence_at`'s direct twin,
    reusing the same
    half-life rather than declaring a new one: how many things are there is
    an identity claim, the same reasoning `belief.cardinality`'s module
    docstring gives for reusing `IDENTITY_HALF_LIFE_S` in `fold_cardinality`'s
    own lockout constant. Decays only the *number*; `contact.cardinality.lo`/
    `.hi` never decay (the interval stays sticky by design, mirroring
    `ClassificationBelief.level`). Pure, like every other function in this
    module -- no ticker, no mutation, no wall-clock."""
    elapsed_s = max(0.0, now_sim - contact.cardinality.established_sim)
    return contact.cardinality.confidence * math.pow(
        0.5, elapsed_s / IDENTITY_HALF_LIFE_S
    )


def motion_confidence_at(contact: Contact, now_sim: float) -> float:
    """Numeric motion confidence, `(0, 1]`, exponentially decaying with a
    half-life of `MOTION_HALF_LIFE_S` since `contact.motion.established_sim`
    -- `classification_confidence_at`'s direct twin, reusing the same "decay only the
    number" shape: `contact.motion.state` never decays, only `confidence`
    does. **Caller's responsibility to check `contact.motion is not None`
    first** -- unlike `classification`/`cardinality`, a contact's motion
    belief can genuinely stay `None` for its whole life (see `belief.motion`'s
    module docstring on why it is not seeded at founding), so this function
    has no honest answer to give for one and does not attempt to fabricate
    one. Pure, like every other function in this module -- no ticker, no
    mutation, no wall-clock."""
    assert contact.motion is not None, (
        "motion_confidence_at requires contact.motion to be set -- callers "
        "must check for None first (see this function's own docstring)"
    )
    elapsed_s = max(0.0, now_sim - contact.motion.established_sim)
    return contact.motion.confidence * math.pow(0.5, elapsed_s / MOTION_HALF_LIFE_S)


def object_id_continuity_valid(contact: Contact, now_sim: float) -> bool:
    """Whether a resolved `continues_observation_id` match onto `contact` is
    still trusted, per `OBJECT_ID_MEMORY_S`'s docstring above -- `True`
    (boundary inclusive, matching `certainty_of`'s own `<=` convention) at
    exactly `OBJECT_ID_MEMORY_S` elapsed since `contact.last_seen_sim`,
    `False` just past it. Anchored to `contact.last_seen_sim` (the most
    recent observation from *any* channel), not any one `PerceptionSource`'s
    own persistent map's last-touched time -- a contact kept fresh by one
    channel while another lost sight of the object should still honor that
    other channel's own stale-looking map entry, since the contact's
    identity was never actually in doubt. `belief.contacts.ContactStore.
    ingest` is the only caller: a resolved-but-expired match falls through
    to the ordinary gate/ambiguity path identically to an unresolved one --
    see that module's docstring. Pure, like every other function in this
    module -- no ticker, no mutation, no wall-clock."""
    elapsed_s = max(0.0, now_sim - contact.last_seen_sim)
    return elapsed_s <= OBJECT_ID_MEMORY_S
