"""`NakedEyePerceptionSource` -- the second, independent concrete
`PerceptionSource` PB-1.5 adds (`plans/pb1.5-naked-eye-detection/plan.md`).

Deliberately not a `HybridPerceptionSource` subclass/extension: the two
sources have fundamentally different gating mechanisms (a real HelperAI
detection-existence signal vs. `visibility.py`'s ED-model-grounded but
still synthetic plausibility filter) and shouldn't share a class hierarchy
that implies a common detection-existence story. See `visibility.py`'s
module docstring for the binocular-observation premise this channel models
-- the "naked_eye" name is a known misnomer, kept because the milestone,
branch, and research file all carry it (plan Decision #6).

Each `poll()`:
1. Fetches `GET /world_objects/latest` only -- no dependency on
   `/petrovich_indication/latest` (unlike `HybridPerceptionSource`, this
   channel has no real detection-existence signal to gate on at all; see
   `visibility.py`'s module docstring and the plan's Invariant Check). Runs
   the raw candidate list through `association.filter_ownship()` before
   anything else -- `LoGetWorldObjects` is unfiltered ground truth and
   includes the player's own aircraft, identified by the aircraft-layer's
   `is_ownship` flag (see that function's docstring; the flag replaced an
   earlier proximity heuristic found necessary via a live sortie,
   `plans/pb1.5-naked-eye-detection/debug.md`). Then runs the survivors
   through `association.filter_player_bubble()` (`todo/todo.md`'s "Player
   bubble" item, `association.PLAYER_BUBBLE_RADIUS_M` -- 10 km) before
   anything else sees them: group salience (1a), the gaze/visibility loop
   (2), and clustering (3) all only ever operate on what's left inside the
   bubble. A candidate the bubble drops gets one trace row (`GateOutcome.
   PLAYER_BUBBLE`) when `trace_sink` is set, rather than the per-gate row
   `check_visibility` would otherwise have produced -- it is never handed
   to `check_visibility` at all. This filters the ground/air unit pool
   only; world-model geography (landmarks, roads, settlements) is reached
   by proximity to a contact (`belief.enrichment`), not through this pool,
   and is unaffected.
1a. **Group salience is resolved once per poll, over the whole candidate
    pool, before the per-candidate gate loop** (`plans/
    group-detectability/plan.md` Stage 2) -- `perception.group_salience.
    group_salient_ids` runs on the un-gazed, un-LOS-filtered candidates
    from point 1 (a group is a property of the scene, not of what's
    currently gazed; see that module's docstring), against `UNAIDED_
    OPTIC` (this channel's only optic today). The resulting `object_id`
    set is threaded into `check_visibility`'s `group_salient` keyword,
    exactly the way `gaze_for`'s per-candidate `Gaze` resolution already
    happens one step ahead of that same call -- the caller resolves a
    per-candidate input once, `check_visibility` only ever applies
    whatever it's handed.
1b. **Movement (`plans/movement-detection/plan.md`) is resolved per candidate,
    right where `check_visibility` already runs, once per gate-admitted
    candidate.** `_resolve_velocity_by_object_id` joins this poll's
    `GET /unit_velocity/latest` snapshot onto the raw world-objects dicts by
    `unit_name` (the join key -- `LoGetWorldObjects` and mission scripting
    share no other identifier, plan Decision 1), subject to
    `perception.motion.MOTION_VELOCITY_MAX_SKEW_S` and a same-poll
    uniqueness check (a `unit_name` shared by two or more of this poll's
    candidates drops to unresolved for all of them, rather than guessing
    which one it belongs to -- the plan's own Risks note). The resolved
    `Vec3 | None` lands on `WorldObjectCandidate.velocity` via `from_dict`'s
    `velocity=` keyword, then `perception.motion.evaluate_motion_gate` runs
    for every candidate `check_visibility` admits, recording each verdict in
    `motion_by_object_id` and annotating the detection trace (module
    docstring's own trace point, mirroring `confidence_by_object_id`'s
    shape). A cluster's own `apparent_motion` (`_build_observation`) is its
    members' shared verdict when all agree (including all-`None`), else
    `None` -- the same "identical keeps, disagreement degrades" rule
    `Cluster`'s aggregate classification already follows
    (`clustering.py`'s docstring), generalised to a tri-state boolean since
    there is no presence-root equivalent to degrade *to* here.
2. Runs every candidate through `visibility.check_visibility()`.
3. **Clusters *every* gate-surviving candidate -- not yet the emission
   cap's survivors -- then estimates per cluster** (`plans/
   group-contact-model/plan.md` Stage 2, reordered ahead of the cap by
   `plans/detection-cones-slice2/plan.md`'s 2A.5: see point 5 below for why
   the cap now has to run *after* clustering rather than before it).
   `_cluster_candidate` projects each gate-admitted `(candidate, result)`
   pair into `perception.clustering.ClusterCandidate` (ground-truth x/z/alt,
   slant range, characteristic size, and this candidate's own
   individually-resolved classification claim); `perception.clustering.
   cluster_candidates` groups them by true 3D angular separability at
   ownship's own position (Stage 3b-i rev.2 -- the merge test is the angle
   subtended at the observer against each candidate's own apparent angular
   size, not a world-space ellipse; see `clustering.py`'s docstring);
   single-link, no chaining cap yet -- Stage 3b-ii's job. `_build_observation`
   emits exactly one `Observation` per resulting cluster: bearing/range are
   an honest estimate of the cluster's *centroid* (`perception.estimation`,
   `plans/precise-position-belief/plan.md`), not any one member's own exact
   geometry and not a snap onto a reporting bucket -- the true centroid
   geometry perturbed by a per-look draw plus a never-redrawn per-cluster
   systematic bias, both deterministic (see that module's docstring), with
   the declared error ellipse riding along as `Observation.position_
   uncertainty`. `classification_raw`/`classification_level` and `count_
   bucket` come straight from the `Cluster` (identical class across every
   member keeps that class, otherwise degrades to the presence root -- see
   `clustering.py`'s docstring). ED's `OP_1UNIT`...`OP_MORETHAN15UNITS`
   count vocabulary (Session 5 Finding 2, `aircraft-layer/research/
   2026-09-08-pb1-5-worldobjects-filter-and-ambient-detection.md`),
   previously out of scope (plan Decision #5) for lack of a clustering
   mechanism, is exactly what `Cluster.count_bucket` now supplies.

   **`derived_world_position` is deliberately never perturbed** -- it
   carries the cluster's centroid, the mean of its members' exact
   ground-truth x/z (a documented meaning change from "one candidate's own
   position" to "a cluster's centroid," per the group-contact-model plan's
   Risks section), because that field is DCS ground truth (`code owns
   facts`, never fabricated or fuzzed) reserved for future geometry/fusion
   work, not the crew-facing report. The anti-omniscience perturbation
   applies to the fields that represent what a crew member could actually
   have perceived and said out loud (`bearing_deg`, `range_m`,
   `classification_raw`, `count_bucket`), not to this channel's internal
   bookkeeping of where the real objects actually are.
4. **Per-object acquisition state, resolved at cluster granularity**
   (`emit_mode="on_change"`, the default): tracks the `object_id`s that
   were admitted into an *emitted* cluster on a previous poll
   (`_previously_seen_at`) -- state stays keyed on `object_id`, never on
   a cluster identity, because a cluster has no stable identity across polls
   (its membership can grow, shrink, split, or merge poll to poll; see
   point 6). A missing `/world_objects/latest` snapshot resets this state,
   mirroring `HybridPerceptionSource.poll()`'s debounce-reset-on-gap for
   `middle_list_text` -- so the next real snapshot's candidates are treated
   as newly-appearing rather than silently already-seen.
4a. **Time-based, not poll-indexed** (`plans/detection-cones-slice2/
    plan.md`'s 2C -- hard part 6). Both acquisition sets are
    `dict[int, float]` of `object_id -> last-seen t_sim`, not a per-poll
    `frozenset`: with the gaze filter now an *active, moving* o'clock cone
    (point 7 below) rather than always-on, a per-poll frozenset would treat
    every object the cone has swept off of as "gone" the instant it leaves
    this poll's `currently_visible_ids`, and "newly visible" again the
    moment the cone sweeps back -- defeating `_acquire_on_change`'s
    debounce every single scan cycle. "Still known" instead means "seen
    within `_ACQUISITION_RETENTION_WINDOW_S`" (== `perception.gaze.
    WORST_REVISIT_S`, not an invented constant -- the eviction window has
    to span the true worst-case revisit under the per-sector scan and its
    rolling glass budget, `plans/expected-area-check/plan.md` Stage 1, or
    a flank object ages out before the eye returns to it in a busy
    window), evaluated fresh each poll via `_live_ids`/`_prune_stale`,
    never by dict membership alone.
5. **Simultaneous-detection cap counts groups, not objects**
   (`NAKED_EYE_MAX_NEW_GROUPS_PER_POLL`, `plans/detection-cones-slice2/
   plan.md`'s 2A.5 -- renamed from `NAKED_EYE_MAX_NEW_PER_POLL`; **value
   raised 3 -> 5 on 2026-09-25, user-affirmed, see that constant's own
   comment for the subitizing grounding**). The model this replaces treated
   a dense group as harder
   to take in than a sparse one, purely because it had more members to
   throttle one at a time -- backwards: a human looking straight at ten
   co-located trucks sees ten trucks at once, and it is a *spread-out* ten
   that trickles in gradually. Point 3's clustering now runs over every
   gate-surviving candidate *before* this cap is applied, so the cap can
   operate on clusters -- how many distinct things get registered in one
   fixation -- rather than on individual candidates ahead of the grouping
   that would have told it they were one thing.

   `_select_capped_clusters` (shared by both acquisition modes below) finds
   every cluster holding at least one `object_id` not yet in the acquisition
   set passed to it, sorts those *eligible* clusters nearest-first (by their
   nearest member's own exact, un-quantised range), and takes the first
   `NAKED_EYE_MAX_NEW_GROUPS_PER_POLL` of them. **Admitting a cluster admits
   all of its members at once** -- a ten-member cluster with even one
   never-before-seen member is one admitted group, not up to three
   individually-admitted members with the rest deferred; this is the
   mechanism that lets a dense group be reported whole in a single poll.

   Under `emit_mode="on_change"`: a cluster's members are stamped into
   `_previously_seen_at` only when that cluster is one of the polled
   admitted clusters. A currently-visible cluster that was *not* admitted
   this poll (steady-state, or capped-out) leaves its not-yet-seen members
   out of `_previously_seen_at` -- unlike the pre-2A.5
   behaviour, where every currently-visible object became "previously
   visible" regardless of whether the cap let it emit. **This is the
   `on_change` fix**: a capped-out group is retried on a later poll instead
   of being dropped forever, because its members never got marked seen in
   the first place (`test_a_capped_out_group_is_retried_and_the_backlog_
   drains_over_polls`, which replaces the old permanently-dropped pin --
   see that test's own docstring).

   `emit_mode="every_poll"` (`plans/pb2-contact-memory/plan.md` Stage 3, its
   Interface confirmation gap 2) re-reads the same cap as a group
   *acquisition-rate* limit instead: `_acquired_at` grows by the members of
   at most `NAKED_EYE_MAX_NEW_GROUPS_PER_POLL` newly-eligible clusters per
   poll (same `_select_capped_clusters` helper, same nearest-first order),
   but every object already in that set keeps emitting on *every* subsequent
   poll for as long as it stays visible, as part of whichever cluster it
   currently belongs to -- unaffected by whether that cluster is itself
   "new" this poll. This stays a second, independent piece of state from the
   `on_change` set above, not a re-read of the same field.

   **Not yet re-read for 2B/2C/2D**: this remains purely an intake-bandwidth
   limiter on cluster admission, with no gaze/scan/dwell awareness -- those
   are separate, later mechanisms (`plans/detection-cones-slice2/plan.md`)
   that this cap composes with rather than duplicates.
6. **Object-permanence correlation, generalised to clusters** (`plans/
   contact-duplication-ambiguity-runaway/plan.md`, extended by `plans/
   group-contact-model/plan.md` Stage 2): a third, independent,
   **persistent** `_object_id_to_last_observation_id: dict[int, str]` map,
   keyed by DCS `object_id`, holding the most recently emitted
   `Observation.id` that object contributed to -- never cleared, including
   across a `world_objects is None` gap. `_build_observation` resolves each
   cluster's `continues_observation_id` by **majority object overlap**: every
   member with a prior map entry casts that entry as a vote, the most common
   vote wins (ties broken deterministically, lowest observation id string),
   and every member's entry is then overwritten with this poll's new cluster
   `Observation.id` regardless of whether it was the winning vote -- a
   cluster that just absorbed a neighbour, or just split off from one, still
   correlates its majority onto the contact that cluster's history actually
   belongs to. `belief.contacts.ContactStore` is the consumer that decides
   whether to trust this reference (subject to its own expiry check, `belief.
   decay.object_id_continuity_valid`) -- this module only ever reports "most
   of this report's members were previously part of this other report."
7. **Gaze filters every candidate before it reaches `check_visibility`**
   (`plans/detection-cones-slice2/plan.md`'s 2B; generalised from a plain
   `Gaze` to a `ScanPlan` by 2C's scan loop). Each poll resolves
   `perception.gaze.gaze_at(now_sim, self.scan_plan)` once, then threads
   that `Gaze` through `perception.gaze.gaze_for` per candidate alongside
   `self.peripheral_stimulus_ids` -- see those fields' own docstrings.
   `self.scan_plan` defaults to `perception.gaze.FREE_SCAN_PLAN` (the
   o'clock scan loop, not "no restriction" -- 2C has no unrestricted
   `ScanPlan` any more), `peripheral_stimulus_ids` to a true no-op (empty).
8. **DCS-driven line of sight is resolved per candidate, before the gate
   loop, the same shape as movement** (`plans/dcs-driven-los/plan.md`,
   X-B29). `_resolve_los_by_unit_name` joins this poll's `GET
   /line_of_sight/latest` snapshot onto the raw world-objects dicts by
   `unit_name`, subject to `LOS_MAX_AGE_S` and the same same-poll
   uniqueness check `_resolve_velocity_by_object_id` already established.
   The joined `building_clear and terrain_clear` verdict lands on
   `WorldObjectCandidate.live_los_clear` via `from_dict`'s
   `live_los_clear=` keyword, then `visibility.check_visibility`'s gate 4
   reads it first, falling back to world-model's offline primitive only
   when it is `None`. Every candidate's trace row (whichever gate decided
   its fate) is annotated via `annotate_los`, inside the same per-
   candidate loop that calls `check_visibility` -- unlike `annotate_motion`
   (which only ever runs on already-admitted candidates), this one covers
   a `TERRAIN_LOS`-outcome row too, which is the row a "why wasn't that
   seen" debrief actually wants to read.
"""

from __future__ import annotations

import math
import sqlite3
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Final, Literal

import tuning
from aircraft_client import AircraftLayerClient, AircraftLayerError
from perception import object_model
from perception.association import (
    PLAYER_BUBBLE_RADIUS_M,
    SightCone,
    WorldObjectCandidate,
    filter_ownship,
    filter_player_bubble,
)
from perception.clustering import Cluster, ClusterCandidate, cluster_candidates
from perception.cockpit_mask import STATION_CO_PILOT
from perception.detection_trace import (
    DetectionTrace,
    DetectionTraceCollector,
    GateOutcome,
)
from perception.emitters import EmitterKind, resolve_emitters
from perception.estimation import (
    look_sigma_m,
    perturbed_bearing_range,
    perturbed_relative_direction,
    stable_down_sigma_m,
    surface_range_estimate,
)
from perception.forest import ForestOcclusion
from perception.gaze import (
    FREE_SCAN_PLAN,
    WORST_REVISIT_S,
    ScanPlan,
    gaze_at,
    gaze_for,
)
from perception.geometry import (
    GeoPosition,
    angular_delta_deg,
    bearing_deg,
    body_relative_direction,
    elevation_deg,
    range_m,
)
from perception.group_salience import group_salient_ids
from perception.motion import (
    MOTION_ANGULAR_THRESHOLD_RAD_S,
    MOTION_VELOCITY_MAX_SKEW_S,
    evaluate_motion_gate,
)
from perception.optics import SIGHT_NARROW_OPTIC, SIGHT_WIDE_OPTIC, UNAIDED_OPTIC, Optic
from perception.reporting_names import reporting_name_for
from perception.source import (
    OBSERVATION_ID_PREFIX_NAKED_EYE,
    SOURCE_NAKED_EYE_VISUAL_FILTERED,
    DerivedWorldPosition,
    Observation,
    OwnshipState,
    PositionUncertainty,
    RelativeDirection,
)
from perception.visibility import LiveLosCoverage, VisibilityResult, check_visibility

#: Caps newly-admitted *clusters* (groups) per poll tick, nearest-first --
#: how many distinct things register in one fixation, not how many
#: individual objects (`plans/detection-cones-slice2/plan.md`'s 2A.5;
#: renamed from `NAKED_EYE_MAX_NEW_PER_POLL`, which counted objects).
#:
#: **5, raised from 3 on 2026-09-25 -- and this is the first value the user
#: has actually affirmed.** The 3 came from plan Decision #2's stated
#: recommendation, which this constant's own comment recorded as "not
#: explicitly affirmed by the user" and "cheap to change". His grounding,
#: given while diagnosing an outpost that fragmented into 18 contacts:
#:
#:   *"Human eye could detect that there's many somethings or groups of
#:   somethings easily. distinction up to 5 is trivial. 6 - 10 take a
#:   couple of seconds, 10+ is more difficult and needs more sweeps."*
#:
#: That is the subitizing boundary, and 3 sat below it -- the cap was
#: modelling a narrower glance than a human actually takes in.
#:
#: **The rest of his tiering then falls out of this one number, with no
#: extra mechanism**, because the cap is per *poll* and the live poll
#: interval is 1 s (`body._DEFAULT_POLL_INTERVAL_S`):
#:
#: | groups present | polls to admit | elapsed | his description |
#: |---|---|---|---|
#: | up to 5 | 1 | ~1 s | "trivial" |
#: | 6-10 | 2 | ~2 s | "a couple of seconds" |
#: | 10+ | 3+ | 3 s+ | "needs more sweeps" |
#:
#: So no tiered or time-aware cap is needed: serial admission at 5 per
#: second *is* the tiering. Worth stating because the obvious reading of
#: his three tiers is three thresholds.
#:
#: **Second effect, and the reason it was raised now.** A group founded
#: across many polls is what breaks object-permanence continuity
#: (`plans/contact-fragmentation-at-range/debug.md`): continuity resolves
#: by majority object overlap between successive polls, and a dense scene
#: admitted three-at-a-time spreads one outpost's founding across ~10
#: polls, during which cluster membership churns and the vote fails --
#: dropping through to the association gate, where the ambiguity runaway
#: waits. Fewer polls to admit the same scene means fewer chances to lose
#: continuity. This attacks that trigger; it does not by itself change the
#: ambiguity rule, which remains an open question in that note.
NAKED_EYE_MAX_NEW_GROUPS_PER_POLL: Final[int] = 5

#: How long an object_id stays "known" (previously visible/acquired) after
#: it was last actually seen, before the acquisition dicts evict it (2C,
#: module docstring point 4a; `plans/detection-cones-slice2/plan.md` hard
#: part 6) -- reused directly from `perception.gaze.WORST_REVISIT_S`, not
#: an invented constant. **Moved from `SCAN_CYCLE_PERIOD_S` to `WORST_
#: REVISIT_S`** (`plans/expected-area-check/plan.md` Stage 1, "Derived
#: windows"): "still known" has to span the *true* worst-case revisit
#: under the per-sector scan and its rolling glass budget, not only the
#: bare quiet sweep -- otherwise a flank object ages out of this debounce
#: before the eye genuinely returns to it in a busy window, and is
#: re-acquired as "newly visible" every busy cycle, defeating `_acquire_
#: on_change`'s own debounce (point 4a above) exactly the way it was
#: built to prevent.
_ACQUISITION_RETENTION_WINDOW_S: Final[float] = WORST_REVISIT_S

#: `plans/dcs-driven-los/plan.md` (X-B29) -- the maximum age, in sim
#: seconds, a `GET /line_of_sight/latest` snapshot may be before its join
#: onto this poll's world-objects snapshot is discarded (same shape as
#: `MOTION_VELOCITY_MAX_SKEW_S` for the velocity feed). Proposed, unmeasured
#: (same debt class as `BRAIN_REPLY_MAX_AGE_S`/`STAND_BY_AFTER_S`), settled
#: by the user at 3.0 s -- three poll cycles at the LOS feed's own 1 Hz
#: rate: at 83 m/s the aircraft covers ~250 m in 3 s, the shape of error to
#: listen for if a stale verdict ever produces a visibly wrong call.
LOS_MAX_AGE_S: Final[float] = 3.0

#: `plans/attack-run-sortie-fixes/plan.md` (BL-B70 §9) -- how stale the
#: attack-run target's own live LOS verdict may be before `belief.
#: attack_run._no_look_cause` treats it as no verdict at all (`"unknown"`,
#: fail-open) rather than a real `"obstructed"` call; a *smaller* value
#: here is the dangerous direction, since it starts discarding genuinely
#: fresh verdicts and reporting `"unknown"` instead. Tighter than the
#: general `LOS_MAX_AGE_S` above, deliberately: at the 2026-10-15 sortie's
#: measured ~60 m/s closing rate a verdict this old already describes a
#: position 90 m behind the target, which is already most of a vehicle's
#: own length of error. Does not change the join itself (`LOS_MAX_AGE_S`
#: still gates whether a verdict is attached to `Contact.live_los_clear`
#: at all) -- this is a second, tighter freshness test applied only to
#: the one contact an active attack run is guiding on.
ATTACK_TARGET_LOS_MAX_AGE_S: Final[float] = tuning.real(
    "perception.naked_eye_source.ATTACK_TARGET_LOS_MAX_AGE_S",
    1.5,
    lo=0.5,
    hi=3.0,
    status="agreed-guess",
)

#: `plans/emitter-visibility/plan.md` Stage B (`BL-B73`) -- the maximum
#: age, in sim seconds, a `GET /firing/latest` snapshot's own
#: `dcs_model_time_s` may be before its join onto this poll's world-objects
#: snapshot is discarded (same shape/reasoning as `LOS_MAX_AGE_S` above).
#: **Behaviour-affecting**: too small and a momentary gap in the collector's
#: own 1 Hz poll (not this feature's fault) would make Petrovich blind to
#: an active firing contact he would otherwise still see; too large and a
#: genuinely stale (collector crashed, Hook unregistered) firing snapshot
#: keeps admitting candidates well after the information went dark. Same
#: default as `LOS_MAX_AGE_S` -- both feeds share the 1 Hz `dostring_in`
#: cadence this value is reasoned from, and there is no evidence yet that
#: they need to diverge.
FIRING_MAX_AGE_S: Final[float] = tuning.real(
    "perception.naked_eye_source.FIRING_MAX_AGE_S",
    3.0,
    lo=1.0,
    hi=15.0,
    status="judgement",
)

#: Reads differently from Hybrid's `"petrovich_indication+world_objects"` --
#: a filter pass here is structurally weaker evidence than a real HelperAI
#: detection (plan Invariant Check: "every naked-eye `Observation`'s
#: `provenance` string must read differently from Hybrid's").
PROVENANCE_VISIBILITY_FILTER_ONLY: Final[str] = "world_objects/visibility_filter_only"

#: `plans/emitter-visibility/plan.md`, `BL-B72` Stage A -- set instead of
#: `PROVENANCE_VISIBILITY_FILTER_ONLY` when every member of an emitted
#: cluster was admitted via the burning-unit bypass (`visibility.
#: check_visibility`'s `emitter` parameter). The plan's Affected Modules
#: section names `perception/source.py` as this constant's home, beside
#: `PROVENANCE_VISIBILITY_FILTER_ONLY` -- but that constant's own actual
#: home is this module, not `source.py` (confirmed by `grep`; `source.py`'s
#: docstring only explains why `SOURCE_NAKED_EYE_VISUAL_FILTERED` lives
#: there, a different constant), so this is declared beside its real
#: sibling instead. `PROVENANCE_EMITTER_FIRING`/`_LAUNCH_SMOKE` (`BL-B73`/
#: `BL-B74`) are not declared here yet -- their transport does not exist
#: this stage.
PROVENANCE_EMITTER_BURNING: Final[str] = "world_objects/emitter_burning"

#: `plans/emitter-visibility/plan.md` Stage B (`BL-B73`) -- two values, not
#: one, because the accepted wording (user decision 3) distinguishes a
#: unit firing at ownship from one firing at something else, and that
#: distinction has to survive the `belief/` boundary the same closed-
#: mapping way `PROVENANCE_EMITTER_BURNING` does (`belief.percept.Percept.
#: targets_ownship`'s own docstring). This value is reserved for the
#: bypass-needed case (`PROVENANCE_EMITTER_FIRING_VISIBLE` below is its
#: sibling for the ordinary-admission case, `plans/
#: taking-fire-visible-shooter/debug.md`). A mixed-`targets_ownship` cluster
#: where every member still needed the bypass (vanishingly unlikely --
#: `targets_ownship` is resolved per unit, not per cluster, so this only
#: happens if two different firing units with different targets land in
#: the same angular cluster) keeps this ordinary `PROVENANCE_EMITTER_FIRING`
#: value, same "identical keeps, disagreement degrades" rule `_build_
#: observation` already applies to emitter kind itself.
PROVENANCE_EMITTER_FIRING: Final[str] = "world_objects/emitter_firing"
PROVENANCE_EMITTER_FIRING_TARGETS_OWNSHIP: Final[str] = (
    "world_objects/emitter_firing_targets_ownship"
)

#: `plans/taking-fire-visible-shooter/debug.md` (second half, F6 follow-up
#: "visible unit firing at others" -- `docs/acceptance/
#: 2026-10-20-sortie-feedback.md`) -- a third `FIRING` provenance, for a
#: unit that is firing at something other than ownship *and* was admitted
#: without the emitter bypass (it would have been visible anyway). Unlike
#: `PROVENANCE_EMITTER_FIRING` (reserved for the bypass-needed case, where
#: the tier clamp forces presence-only and the accepted wording is
#: "something firing... far" with no type spoken), this value is produced
#: for an ordinary admission that happened to resolve a real tier, so the
#: classification it carries is whatever that admission already earned --
#: never raised by the emitter fact. `_build_observation`'s fold below
#: distinguishes the two by whether `emitter_kind_by_object_id` carries a
#: kind for that candidate (bypass fired) or not.
PROVENANCE_EMITTER_FIRING_VISIBLE: Final[str] = "world_objects/emitter_firing_visible"

#: `plans/bl-b124-light-level/plan.md` Stage 5 -- a missile/rocket
#: launch's own light source. Presence only, no class/type, no
#: `targets_ownship` distinction (same as `PROVENANCE_EMITTER_BURNING`) --
#: a launch is not "aimed at" anyone the way a gun burst's target field
#: is, so one value, not two, suffices.
PROVENANCE_EMITTER_LAUNCH_FLASH: Final[str] = "world_objects/emitter_launch_flash"

#: `visibility.VisibilityResult.emitter_kind` (an `EmitterKind.value`
#: string) -> the `PROVENANCE_EMITTER_*` constant it should produce, for
#: `_build_observation`'s cluster-level fold below. A `dict`, not a
#: branch chain, so `BL-B74` adds one entry rather than a new `if`.
#: `FIRING` is **not** listed here -- its provenance depends on
#: `targets_ownship` too, so `_build_observation` resolves it with its own
#: small branch rather than a single kind->provenance lookup (see that
#: method's own docstring).
_PROVENANCE_BY_EMITTER_KIND: Final[dict[str, str]] = {
    EmitterKind.BURNING.value: PROVENANCE_EMITTER_BURNING,
    EmitterKind.LAUNCH_FLASH.value: PROVENANCE_EMITTER_LAUNCH_FLASH,
}

#: `derived_world_position.method` for every emitted naked-eye `Observation`
#: -- distinct from Hybrid's `association.CONFIDENT_ASSOCIATION_METHOD`/
#: `AMBIGUOUS_ASSOCIATION_METHOD`, since there is no association step here.
_DERIVED_POSITION_METHOD: Final[str] = "visibility_filter"


@dataclass
class NakedEyePerceptionSource:
    """See module docstring. `world_model_conn` is a read-only world-model
    `.sqlite` connection (`perception.geometry.open_world_model`), needed
    for `visibility.py`'s terrain-LOS gate -- the first concrete consumer of
    `geometry.line_of_sight_clear`, which `HybridPerceptionSource` never
    exercised."""

    aircraft_client: AircraftLayerClient
    theatre: str
    world_model_conn: sqlite3.Connection
    #: `plans/forest-occlusion/plan.md` Stage 2 -- `None` (default) is a
    #: true no-op, same posture as `trace_sink`: `check_visibility`'s
    #: gate 5 never fires when this is `None`, so constructing this source
    #: without a `ForestOcclusion` is behaviour-identical to before this
    #: field existed. `body.py`'s `--forest-occlusion` flag (default
    #: off) is the only thing that ever supplies one.
    forest: ForestOcclusion | None = None
    #: `"on_change"` (default) is the per-object debounce, resolved at
    #: cluster granularity as of 2A.5 (module docstring point 5) --
    #: `plans/pb2-contact-memory/plan.md` Stage 3 established this as the
    #: default every existing test constructs without passing `emit_mode`.
    #: `"every_poll"` emits one `Observation` per currently-acquired,
    #: currently-visible cluster on every poll -- see module docstring
    #: point 5 for how `NAKED_EYE_MAX_NEW_GROUPS_PER_POLL` governs both
    #: modes.
    emit_mode: Literal["on_change", "every_poll"] = "on_change"
    #: BL-9's detection trace (`plans/bl9-debug-visualization/plan.md`) --
    #: additive, defaults to `None` (a true no-op, same pattern as every
    #: other optional-sink field in this codebase). When set, every
    #: `check_visibility` call this poll records into it, and this class
    #: annotates each admitted candidate's entry with its cluster's member
    #: object_ids and the emitted `Observation.id` once clustering and
    #: emission are done (see `poll()`).
    trace_sink: DetectionTraceCollector | None = None
    #: Fail-closed regression guard (`plans/bl11-stage4-fail-closed/plan.md`,
    #: `BL-11` Stage 4 step 4) -- deliberately always-constructed, not
    #: optional and not gated by any flag (unlike `trace_sink` above):
    #: gate 4 of `check_visibility` now rejects a candidate with no live
    #: LOS verdict rather than falling back to world-model's offline
    #: primitive, so a dead live-LOS feed would otherwise be silently
    #: indistinguishable from an empty sky. `body.py`'s poll loop reads
    #: this after every `poll()` call and logs when `no_verdict` is
    #: nonzero. Not settable at construction (`init=False`) -- there is
    #: exactly one correct value, a fresh counter, so no caller should be
    #: passing one in.
    live_los_coverage: LiveLosCoverage = field(
        default_factory=LiveLosCoverage, init=False, repr=False
    )
    #: The gaze/scan filter (`plans/detection-cones-slice2/plan.md`,
    #: `perception.gaze`) -- a frozen `ScanPlan`, not a `Gaze` (2C: gaze
    #: needs no state at all, module docstring point 1 of the plan's "hard
    #: parts"). `FREE_SCAN_PLAN` (the default) is the o'clock scan loop,
    #: not "no restriction" -- there is no unrestricted `ScanPlan` any more
    #: (2C's whole point). `body.py`'s poll loop is the only writer,
    #: assigning a new `ScanPlan` each tick from whatever ownship-relative
    #: scan sector is currently commanded (`FREE_SCAN_PLAN` again when
    #: nothing is commanded) -- the same single-assignment,
    #: write-thread/read-thread pattern `last_t_sim` already uses safely.
    #: `poll()` resolves the effective `Gaze` for this poll via
    #: `perception.gaze.gaze_at(now_sim, self.scan_plan)`.
    scan_plan: ScanPlan = field(default_factory=lambda: FREE_SCAN_PLAN)

    #: The instrument this poll looks through (`plans/binocular-optic/
    #: plan.md` Stage 1). Assigned per poll by `body._apply_active_gaze`
    #: alongside `scan_plan`, from the same resolution, for the same
    #: reason: the *decision* to raise binoculars reads beliefs, which
    #: `perception` may not import, so belief resolves and perception
    #: receives a frozen value -- exactly the seam `gaze.py` established.
    #:
    #: **Stage 1 always resolves to `UNAIDED_OPTIC`**, so nothing
    #: observable changes until Stage 2 supplies a policy. That is the
    #: regression gate 2B used and it is worth repeating here: the
    #: plumbing is proven before any behaviour rides on it.
    optic: Optic = UNAIDED_OPTIC
    #: Which crew station's cockpit mask `check_visibility` applies
    #: (`[[BL-B123]]`). Assigned per poll by `body._apply_active_gaze`
    #: alongside `optic`/`scan_plan`, from `current_crew_state().seat`
    #: ("copilot" -> `STATION_CO_PILOT`, "pilot" -> `STATION_PILOT`).
    #: Defaults to `STATION_CO_PILOT` -- today's only station, and the one
    #: every existing test constructs without an opinion on station.
    station: str = STATION_CO_PILOT
    #: `(presence, class, type)` multiplier for ambient light level
    #: (`BL-B124` Stage 4, `plans/bl-b124-light-level/plan.md`,
    #: `perception.light_level.light_factor`). Assigned per poll by
    #: `body._apply_active_gaze` alongside `optic`, from `light_factor(
    #: optic, sun_elevation_deg)` -- computed against *this poll's own
    #: decided optic*, since the curve is per-optic (binoculars/the
    #: 9K113 dim differently from the naked eye at the same sun
    #: elevation). Default `(1.0, 1.0, 1.0)` is a true no-op, still the
    #: value every test that does not care about light level gets.
    light_factor: tuple[float, float, float] = (1.0, 1.0, 1.0)
    #: The player-bubble directional exemption (`BL-B64` Stage 2, direction
    #: §7) -- assigned per poll by `body._apply_active_gaze` alongside
    #: `optic`, from the same resolution: the sight's own *actual* pointing
    #: direction, built from `OpticState.actual_aim_azimuth_deg` (never
    #: belief's desired aim -- an instantly-teleporting cone would be an
    #: omniscience leak, `plans/9k113-sight/plan.md` §15a/§15b). `None`
    #: whenever no sight optic is active this poll (every OBSERV-off poll,
    #: by construction) -- `association.filter_player_bubble`'s own
    #: docstring on why that guards the whole added branch at zero cost.
    sight_cone: SightCone | None = None
    #: `[[BL-B67]]` Stage 2 (`plans/bl-b67-atgm-run/plan.md`, "Single
    #: unit, never a cluster") -- the sight's own actual pointing
    #: elevation, `sight_cone.azimuth_deg`'s missing sibling (that class
    #: carries no elevation field, `perception.association.SightCone`'s
    #: own docstring). Assigned per poll by `body._apply_active_gaze`
    #: alongside `sight_cone`, from the same `OpticState.actual_aim_
    #: elevation_deg` read: `None` whenever `sight_cone` is also `None`
    #: (no sight optic active this poll). `_build_observation` reads the
    #: pair together as this poll's gaze centre, for picking the cluster
    #: member nearest it -- never on its own.
    gaze_centre_elevation_deg: float | None = None
    #: Set to `now_sim + HANDS_BUSY_DURATION_S` by `body._apply_active_
    #: gaze` whenever `OpticState.hands_busy_until_sim` is active this poll
    #: (`BL-B64` Stage 2, direction §6's "1 s hand movement") -- `poll()`
    #: below returns `[]` immediately while `now_sim` is still under this,
    #: without touching `_previously_seen_at`/`_acquired_at` (this is a
    #: deliberate pause, not a data gap -- the world has not become
    #: unknown, Petrovich's eyes are just on the switch). `None` (the
    #: default, and the value on every poll before this entry) is a true
    #: no-op.
    suppressed_until_sim: float | None = None
    #: The peripheral channel's output (hard parts 2a/4 of the plan) --
    #: always empty until the attention-capture channel exists (out of
    #: scope this slice); resolved per candidate through `perception.gaze.
    #: gaze_for` before each `check_visibility` call below, so a member of
    #: this set clears the gaze gate at any azimuth *only* when the active
    #: optic still has peripheral vision (`UNAIDED_OPTIC` -- this channel
    #: has no optic-selection mechanism yet, so `gaze_for` is always called
    #: with `UNAIDED_OPTIC`).
    peripheral_stimulus_ids: frozenset[int] = field(
        default_factory=frozenset, repr=False
    )
    #: `[[BL-B67]]` Stage 5 (`plans/bl-b67-atgm-run/plan.md`, "Own missiles
    #: must not become contacts") -- world-object `Name`s (`WorldObjectCandidate.
    #: object_type`) dropped before clustering ever sees them, exclusion
    #: only: nothing finds our own missile by name, this only keeps it
    #: from becoming a phantom contact. Default empty (a true no-op) --
    #: `body.py` wires this from `belief.atgm_config.AtgmConfig.
    #: own_weapon_object_names` (`config/sequences/<aircraft-dir>/atgm.toml`'s
    #: `[exclusion]` table) at startup, same per-aircraft-data posture as
    #: `optic`/`scan_plan`.
    own_weapon_object_names: frozenset[str] = field(default_factory=frozenset)

    #: `object_id -> last-seen t_sim`, not a per-poll frozenset (2C, module
    #: docstring point 4a) -- a moving cone makes poll-indexing wrong (a
    #: sector the cone has swept off of would otherwise look "not visible"
    #: every poll it isn't gazed, defeating the debounce this state exists
    #: to provide the instant it swept back). "Still known" means "seen
    #: within `_ACQUISITION_RETENTION_WINDOW_S`", evaluated at each poll's
    #: own `now_sim` via `_live_ids` below, not "present in this poll's
    #: `currently_visible_ids`".
    _previously_seen_at: dict[int, float] = field(
        default_factory=dict, init=False, repr=False
    )
    #: `emit_mode="every_poll"`'s own acquisition-set state -- deliberately
    #: separate from `_previously_seen_at` above (see module docstring
    #: point 5); unused under `emit_mode="on_change"`. Same `object_id ->
    #: last-seen t_sim` shape and eviction rule as `_previously_seen_at`.
    _acquired_at: dict[int, float] = field(default_factory=dict, init=False, repr=False)
    #: Object-permanence correlation state (module docstring point 6) --
    #: deliberately a third, independent piece of state from
    #: `_previously_seen_at`/`_acquired_at` above: never cleared,
    #: including on a `world_objects is None` gap.
    _object_id_to_last_observation_id: dict[int, str] = field(
        default_factory=dict, init=False, repr=False
    )
    _observation_count: int = field(default=0, init=False, repr=False)

    def reset_for_new_mission(self) -> None:
        """Clear this source's own dedup/acquisition/counter state on a
        genuine DCS mission (re)start (`BL-15` Stage 1, `BL-B68`'s
        diagnosed gap). Cannot re-invoke `__init__` wholesale like
        `belief.contacts.ContactStore.reset_for_new_mission` does -- too
        many required constructor args (`world_model_conn`, `theatre`,
        `aircraft_client`, ...) that must stay exactly as they are -- so
        this clears each dedup/counter attribute directly instead. Does
        **not** touch `scan_plan`/`optic`/`station`/`sight_cone`/
        `suppressed_until_sim` -- those are per-poll fields the poll loop
        overwrites every tick (`body._apply_active_gaze`), not
        mission-scoped state that would otherwise leak across a restart. `light_factor` (`BL-B124`) is the
        same shape -- a per-poll field the poll loop overwrites every
        tick, not mission-scoped state. `peripheral_stimulus_ids` is the
        same shape (the attention-capture channel that would ever write it
        does not exist yet -- it stays its construction-time default
        forever today), so it is likewise left untouched.

        **`live_los_coverage` now resets too** (`BL-15` Stage 1 Decision 5,
        revising the reviewer's own "process-lifetime regression guard"
        reading on `feature/bl15-mission-start`'s first batch): per-run log
        files now roll per *mission*, not just per process (`logger.
        _reroll_run_logs`), so a coverage counter that kept counting across
        a mission restart would silently mix two missions' worth of gate-4
        evaluations into one end-of-run summary line that no longer
        corresponds to any single log file. A fresh `LiveLosCoverage()` per
        mission is what makes the counter match what it is logged beside."""
        self._previously_seen_at.clear()
        self._acquired_at.clear()
        self._object_id_to_last_observation_id.clear()
        self._observation_count = 0
        self.live_los_coverage = LiveLosCoverage()

    def poll(self, now_sim: float, ownship_state: OwnshipState) -> list[Observation]:
        if (
            self.suppressed_until_sim is not None
            and now_sim < self.suppressed_until_sim
        ):
            # The 1 s hand movement (`BL-B64` Stage 2, direction §6) --
            # Petrovich's eyes are on the switch, not through any optic.
            # Deliberately does not touch `_previously_seen_at`/
            # `_acquired_at`: a brief, deliberate pause is not a data gap,
            # unlike the `world_objects is None` branch below.
            return []
        world_objects = self.aircraft_client.get_world_objects_latest()
        if world_objects is None:
            # No snapshot -- reset visible-set state so the next real
            # snapshot's candidates are treated as newly-appearing, mirroring
            # HybridPerceptionSource's debounce-reset-on-gap for
            # middle_list_text (see that module's poll() docstring).
            self._previously_seen_at = {}
            self._acquired_at = {}
            return []

        raw_objects = world_objects.get("objects", [])
        # `plans/movement-detection/plan.md` Decision 2: the velocity feed
        # must be independently degradable -- an aircraft-layer instance
        # with no `autoexec.cfg` opt-in (or a deployed collector predating
        # this endpoint) has no `/unit_velocity/latest` route at all, which
        # is a transport-level `AircraftLayerError` (e.g. 404), not the
        # `None`-on-empty-cache case `get_world_objects_latest` handles on
        # its own. Falling back to `None` here reproduces exactly that
        # "no velocity -> motion unknown everywhere" degradation rather than
        # taking this whole poll (and every other candidate's visibility
        # gate) down with it.
        try:
            unit_velocity = self.aircraft_client.get_unit_velocity_latest()
        except AircraftLayerError:
            unit_velocity = None
        velocity_by_object_id, motion_skew_s = _resolve_velocity_by_object_id(
            raw_objects, world_objects.get("dcs_model_time_s"), unit_velocity
        )
        # `plans/emitter-visibility/plan.md`, `BL-B72` Stage A -- resolved
        # off the same already-fetched `unit_velocity` snapshot and the
        # same `unit_name` join as the velocity resolution immediately
        # above (`AC-B7`'s `life`/`life0` fields ride the same
        # `/unit_velocity/latest` feed, user decision 1). A burning unit is
        # a polled state, not an event, so this needs no new transport and
        # no per-poll state of its own -- see `emitters.py`'s own module
        # docstring. `unit_velocity is None` (the feed degraded) resolves
        # to "nobody is burning this poll", the same shape every other
        # independently-degradable join in this method already takes.
        #
        # `plans/emitter-visibility/plan.md` Stage B (`BL-B73`) -- same
        # independently-degradable-feed posture for `/firing/latest`: an
        # aircraft-layer instance predating `AC-B8` (or whose firing-events
        # Hook hasn't registered) has no route at all, a transport-level
        # `AircraftLayerError`. `_resolve_firing_active` additionally
        # discards a stale snapshot (`FIRING_MAX_AGE_S`) the same way
        # `_resolve_los_by_unit_name` discards a stale LOS one. Both
        # degrade to "nobody is firing this poll", resolved once together
        # with the burning map by `resolve_emitters` -- the plan's single
        # merge point (`emitters.py`'s own module docstring).
        try:
            firing = self.aircraft_client.get_firing_latest()
        except AircraftLayerError:
            firing = None
        firing_active = _resolve_firing_active(
            world_objects.get("dcs_model_time_s"), firing
        )
        emitter_by_object_id = resolve_emitters(
            raw_objects,
            unit_velocity.get("samples") if unit_velocity is not None else None,
            firing_active,
        )
        # `plans/dcs-driven-los/plan.md` (X-B29) -- same independently-
        # degradable-feed posture as the velocity join immediately above:
        # an aircraft-layer instance predating this endpoint (or whose LOS
        # Hook script hasn't started) has no `/line_of_sight/latest` route
        # at all, a transport-level `AircraftLayerError`, not the `None`-
        # on-empty-cache case `get_world_objects_latest` handles on its
        # own. Falling back to `None` reproduces "no live LOS verdict
        # anywhere" rather than taking this whole poll down with it.
        try:
            line_of_sight = self.aircraft_client.get_line_of_sight_latest()
        except AircraftLayerError:
            line_of_sight = None
        los_by_object_id, los_skew_s, los_hour_used, los_fov_half_deg_used = (
            _resolve_los_by_unit_name(
                raw_objects, world_objects.get("dcs_model_time_s"), line_of_sight
            )
        )
        # `[[BL-B67]]` Stage 5 -- our own in-flight ATGM/rocket, dropped
        # before `filter_ownship`/clustering ever see it (module docstring,
        # "Own missiles must not become contacts"). Cheap and unconditional:
        # `own_weapon_object_names` is empty by default, so this is a
        # true no-op everywhere it is not explicitly wired.
        if self.own_weapon_object_names:
            raw_objects = [
                obj
                for obj in raw_objects
                if obj.get("object_type") not in self.own_weapon_object_names
            ]
        all_candidates = filter_ownship(
            [
                WorldObjectCandidate.from_dict(
                    obj,
                    theatre=self.theatre,
                    velocity=velocity_by_object_id.get(obj.get("object_id")),
                    live_los_clear=(
                        resolved.live_los_clear
                        if (resolved := los_by_object_id.get(obj.get("object_id")))
                        is not None
                        else None
                    ),
                    # `plans/bl-b104-ground-contacts-on-ground/plan.md`
                    # Stage 5 -- the LOS hook's own `agl_m`, joined by the
                    # same `unit_name` lookup `live_los_clear` above
                    # already does; consumed only by `is_surface`'s
                    # helicopter branch. `None` for any candidate outside
                    # the look wedge this poll (no live verdict at all),
                    # same unknown-stays-air posture as a missing verdict.
                    agl_m=(
                        resolved.agl_m
                        if (resolved := los_by_object_id.get(obj.get("object_id")))
                        is not None
                        else None
                    ),
                )
                for obj in raw_objects
            ]
        )

        observer = GeoPosition(
            x=ownship_state.x, z=ownship_state.z, alt_m=ownship_state.alt_m
        )
        # The player bubble (`todo/todo.md`'s "Player bubble" item,
        # `association.PLAYER_BUBBLE_RADIUS_M`) -- the earliest point a
        # candidate becomes work: dropped here, before group salience, the
        # gaze/visibility loop, and clustering ever see it. A dropped
        # candidate gets exactly one trace row (PLAYER_BUBBLE) when tracing
        # is on, instead of the per-gate row `check_visibility` would have
        # produced -- it was never handed to `check_visibility` at all.
        candidates = filter_player_bubble(
            all_candidates, ownship_state, sight_cone=self.sight_cone
        )
        if self.trace_sink is not None:
            in_bubble_ids = frozenset(c.object_id for c in candidates)
            for candidate in all_candidates:
                if candidate.object_id in in_bubble_ids:
                    continue
                target = GeoPosition(
                    x=candidate.x, z=candidate.z, alt_m=candidate.alt_m
                )
                self.trace_sink.record(
                    DetectionTrace(
                        object_id=candidate.object_id,
                        object_type=candidate.object_type,
                        t_sim=now_sim,
                        true_bearing_deg=bearing_deg(observer, target),
                        true_range_m=range_m(observer, target),
                        true_elevation_deg=elevation_deg(observer, target),
                        range_threshold_m=PLAYER_BUBBLE_RADIUS_M,
                        threshold_bound="player_bubble",
                        outcome=GateOutcome.PLAYER_BUBBLE,
                        optic=self.optic.name,
                    )
                )

        # 2C: the effective Gaze is a pure function of this poll's own
        # sim time and self.scan_plan (`perception.gaze.gaze_at`) -- never
        # stored, recomputed every poll.
        gaze = gaze_at(now_sim, self.scan_plan)

        # `plans/group-detectability/plan.md` Stage 2: group membership is
        # computed once per poll, over the whole un-gazed, un-LOS-filtered
        # candidate pool -- before check_visibility runs, not after (module
        # docstring's own "Where the set-ness lives" reasoning: a group is
        # a property of the scene, not of what's currently gazed).
        # UNAIDED_OPTIC -- this channel has no optic-selection mechanism yet
        # (2D's job), same reason gaze_for below is always called against it.
        salient_ids = group_salient_ids(candidates, observer, UNAIDED_OPTIC)

        visible: list[tuple[WorldObjectCandidate, VisibilityResult]] = []
        for candidate in candidates:
            # UNAIDED_OPTIC -- this channel has no optic-selection mechanism
            # yet (2D's job), so `gaze_for`'s peripheral-bypass rule is
            # always evaluated against the naked eye's own peripheral
            # vision (module docstring on `peripheral_stimulus_ids`).
            candidate_gaze = gaze_for(
                candidate.object_id,
                gaze,
                self.peripheral_stimulus_ids,
                UNAIDED_OPTIC,
            )
            result = check_visibility(
                ownship_state,
                candidate,
                self.world_model_conn,
                self.theatre,
                optic=self.optic,
                gaze=candidate_gaze,
                trace=self.trace_sink,
                group_salient=candidate.object_id in salient_ids,
                live_los_coverage=self.live_los_coverage,
                forest=self.forest,
                emitter=emitter_by_object_id.get(candidate.object_id),
                light_factor=self.light_factor,
                station=self.station,
            )
            if self.trace_sink is not None:
                resolved_los = los_by_object_id.get(candidate.object_id)
                self.trace_sink.annotate_los(
                    candidate.object_id,
                    building_clear=(
                        resolved_los.building_clear
                        if resolved_los is not None
                        else None
                    ),
                    terrain_clear=(
                        resolved_los.terrain_clear if resolved_los is not None else None
                    ),
                    live_los_clear=candidate.live_los_clear,
                    skew_s=los_skew_s,
                    hour_used=los_hour_used,
                    fov_half_deg_used=los_fov_half_deg_used,
                )
            if result is not None:
                visible.append((candidate, result))

        currently_visible_ids = frozenset(
            candidate.object_id for candidate, _result in visible
        )
        confidence_by_object_id = {
            candidate.object_id: result.confidence for candidate, result in visible
        }

        # `plans/movement-detection/plan.md`: the movement gate runs once
        # per gate-admitted candidate, mirroring confidence_by_object_id's
        # shape immediately above (module docstring point 1b).
        motion_by_object_id: dict[int, bool | None] = {}
        for candidate, _result in visible:
            target = GeoPosition(x=candidate.x, z=candidate.z, alt_m=candidate.alt_m)
            motion_result = evaluate_motion_gate(observer, target, candidate.velocity)
            motion_by_object_id[candidate.object_id] = motion_result.moving
            if self.trace_sink is not None:
                self.trace_sink.annotate_motion(
                    candidate.object_id,
                    speed_mps=motion_result.speed_mps,
                    perp_speed_mps=motion_result.perp_speed_mps,
                    angular_rate_rad_s=motion_result.angular_rate_rad_s,
                    threshold_rad_s=MOTION_ANGULAR_THRESHOLD_RAD_S,
                    skew_s=motion_skew_s,
                    apparent_motion=motion_result.moving,
                )

        # Cluster *every* gate-surviving candidate first -- the cap below
        # operates on the resulting groups, not on individual candidates
        # ahead of the grouping that would have told it they were one thing
        # (module docstring point 5, 2A.5).
        #
        # Clustered once per domain and concatenated (`plans/bl-b104-
        # ground-contacts-on-ground/plan.md` Stage 1): a cluster is never
        # mixed by construction -- a helicopter crossing a convoy cannot
        # drag the convoy into the air model, or vice versa. `is_surface
        # is not True` (rather than `is False`) puts unknown-domain
        # candidates (`None`) in the same group as air, matching every
        # other consumer's "unknown stays air" posture.
        surface_cluster_candidates = [
            self._cluster_candidate(candidate, result)
            for candidate, result in visible
            if candidate.is_surface is True
        ]
        air_cluster_candidates = [
            self._cluster_candidate(candidate, result)
            for candidate, result in visible
            if candidate.is_surface is not True
        ]
        clusters = cluster_candidates(
            surface_cluster_candidates,
            observer,
            # UNAIDED_OPTIC.presence_range_mult -- the only optic
            # `check_visibility` is called with today (no optic-selection
            # mechanism exists until slice 2B, `plans/detection-cones-
            # slice2/plan.md`). Threading the active optic's own presence
            # multiplier is what keeps `clustering._separable`'s floor (A)
            # slack for whichever optic actually admitted these
            # candidates -- see that module's docstring.
            UNAIDED_OPTIC.presence_range_mult,
        ) + cluster_candidates(
            air_cluster_candidates,
            observer,
            UNAIDED_OPTIC.presence_range_mult,
        )

        if self.emit_mode == "every_poll":
            to_emit = self._acquire_every_poll(now_sim, clusters, currently_visible_ids)
        else:
            to_emit = self._acquire_on_change(now_sim, clusters, currently_visible_ids)

        # `plans/dcs-driven-los/plan.md` (X-B29) -- one more per-candidate
        # verdict carried alongside motion into the cluster-level fold,
        # same shape/timing as `motion_by_object_id` above.
        live_los_clear_by_object_id: dict[int, bool | None] = {
            candidate.object_id: candidate.live_los_clear
            for candidate, _result in visible
        }

        # `plans/emitter-visibility/plan.md`, `BL-B72` Stage A -- the
        # `EmitterKind` value (or `None`) whose bypass actually admitted
        # each candidate (`VisibilityResult.emitter_kind`, `None` for an
        # ordinary admission), same shape/timing as `live_los_clear_by_
        # object_id` immediately above, for `_build_observation`'s
        # cluster-level fold.
        emitter_kind_by_object_id: dict[int, str | None] = {
            candidate.object_id: result.emitter_kind for candidate, result in visible
        }

        # `plans/emitter-visibility/plan.md` Stage B (`BL-B73`), revised
        # per `docs/acceptance/2026-10-20-sortie-feedback.md` F6: the
        # resolved `Emitter.targets_ownship` bit, same shape/timing as
        # `emitter_kind_by_object_id` immediately above, but **not** gated
        # on `result.emitter_kind is not None`. That gate meant "only when
        # the bypass was needed" -- correct for the bypass's own tier
        # clamp and for `emitter_kind_by_object_id` (which answers "which
        # kind made the bypass fire"), wrong here: a shooter who is
        # simply visible at ordinary range still reaches this point only
        # if it is in `visible` (it already cleared gaze, cockpit mask,
        # optic FOV, terrain LOS and forest -- see `check_visibility`), so
        # the collector's own `targets_ownship` fact must carry through
        # regardless of whether a bypass fired. `_build_observation`'s
        # cluster fold (below) consults this independently of `emitter_
        # kind_by_object_id`. The bypass-needed "firing at others" wording
        # ("something firing... far", `PROVENANCE_EMITTER_FIRING`) is
        # unaffected by this change -- it is `firing_by_object_id` below,
        # not this dict, that extends the *visible* ("not bypass-needed")
        # firing-at-others case (`plans/taking-fire-visible-shooter/
        # plan.md`, F6 follow-up).
        targets_ownship_by_object_id: dict[int, bool] = {}
        for candidate, _result in visible:
            emitter = emitter_by_object_id.get(candidate.object_id)
            targets_ownship_by_object_id[candidate.object_id] = (
                emitter is not None and emitter.targets_ownship
            )

        # `plans/taking-fire-visible-shooter/debug.md` (second half, F6
        # follow-up "visible unit firing at others") -- the collector's own
        # `Emitter.kind is FIRING` fact, read the same bypass-independent
        # way `targets_ownship_by_object_id` immediately above reads
        # `targets_ownship`. `_build_observation`'s fold combines this with
        # `emitter_kind_by_object_id` (is the bypass *not* needed for this
        # candidate?) and `targets_ownship_by_object_id` (is it *not*
        # targeting ownship -- that case is `PROVENANCE_EMITTER_FIRING_
        # TARGETS_OWNSHIP`'s, resolved first) to decide whether a given
        # member qualifies for `PROVENANCE_EMITTER_FIRING_VISIBLE`.
        firing_by_object_id: dict[int, bool] = {}
        for candidate, _result in visible:
            emitter = emitter_by_object_id.get(candidate.object_id)
            firing_by_object_id[candidate.object_id] = (
                emitter is not None and emitter.kind == EmitterKind.FIRING
            )

        observations = self._build_observations(
            now_sim,
            ownship_state,
            to_emit,
            confidence_by_object_id,
            motion_by_object_id,
            live_los_clear_by_object_id,
            emitter_kind_by_object_id,
            targets_ownship_by_object_id,
            firing_by_object_id,
        )
        if self.trace_sink is not None:
            for cluster, observation in zip(to_emit, observations):
                member_ids = tuple(member.object_id for member in cluster.members)
                for member in cluster.members:
                    self.trace_sink.annotate_admission(
                        member.object_id,
                        member_ids,
                        observation.id,
                        relative_direction_set=observation.relative_direction
                        is not None,
                    )
        return observations

    def _build_observations(
        self,
        now_sim: float,
        ownship_state: OwnshipState,
        clusters: list[Cluster],
        confidence_by_object_id: dict[int, float],
        motion_by_object_id: dict[int, bool | None],
        live_los_clear_by_object_id: dict[int, bool | None],
        emitter_kind_by_object_id: dict[int, str | None],
        targets_ownship_by_object_id: dict[int, bool],
        firing_by_object_id: dict[int, bool],
    ) -> list[Observation]:
        """One `Observation` per `clusters` entry, resolving majority-overlap
        continuity (module docstring point 6) across the *whole* batch before
        minting any of them -- a two-pass split, not per-cluster, so a
        cluster that splits into several children never lets more than one
        of them claim the parent's continuity (the plan's "the id follows
        the majority" rule, `plans/group-contact-model/plan.md`'s Splitting
        section)."""
        cluster_votes = [
            Counter(
                self._object_id_to_last_observation_id[member.object_id]
                for member in cluster.members
                if member.object_id in self._object_id_to_last_observation_id
            )
            for cluster in clusters
        ]

        # For every historical observation id any cluster's members trace
        # back to, find the single cluster index holding the most votes for
        # it -- ties broken by lowest cluster index, deterministic and
        # arbitrary (the plan's own documented caveat: the surviving
        # identity among equally-sized children is physically meaningless,
        # only deterministic).
        best_count_for_id: dict[str, int] = {}
        winner_index_for_id: dict[str, int] = {}
        for index, votes in enumerate(cluster_votes):
            for historical_id, count in votes.items():
                if (
                    historical_id not in best_count_for_id
                    or count > best_count_for_id[historical_id]
                ):
                    best_count_for_id[historical_id] = count
                    winner_index_for_id[historical_id] = index

        observations: list[Observation] = []
        for index, cluster in enumerate(clusters):
            votes = cluster_votes[index]
            continues_observation_id: str | None = None
            if votes:
                top_id = max(
                    sorted(votes), key=lambda historical_id: votes[historical_id]
                )
                # Only the majority owner of its own top vote inherits it --
                # a minority split (this cluster's top vote is someone
                # else's majority) founds fresh instead.
                if winner_index_for_id[top_id] == index:
                    continues_observation_id = top_id
            observations.append(
                self._build_observation(
                    now_sim,
                    ownship_state,
                    cluster,
                    confidence_by_object_id,
                    motion_by_object_id,
                    live_los_clear_by_object_id,
                    emitter_kind_by_object_id,
                    targets_ownship_by_object_id,
                    firing_by_object_id,
                    continues_observation_id,
                )
            )
        return observations

    @staticmethod
    def _cluster_candidate(
        candidate: WorldObjectCandidate, result: VisibilityResult
    ) -> ClusterCandidate:
        """Project one admitted `(candidate, result)` pair into `perception.
        clustering`'s own lightweight shape -- ground-truth x/z for the
        position-only clustering decision, plus this candidate's own
        individually-derived classification claim (module docstring point 3)
        for `Cluster`'s aggregate-label logic to consume."""
        profile = object_model.profile_for(candidate.object_type)
        classification_raw, classification_level = _classification_for_tier(
            result.tier, candidate.object_type, profile.op_class
        )
        return ClusterCandidate(
            object_id=candidate.object_id,
            x=candidate.x,
            z=candidate.z,
            alt_m=candidate.alt_m,
            range_m=result.range_m,
            size_m=profile.size_m,
            classification_raw=classification_raw,
            classification_level=classification_level,
            is_surface=candidate.is_surface,
        )

    @staticmethod
    def _select_capped_clusters(
        clusters: list[Cluster], known_ids: frozenset[int]
    ) -> list[Cluster]:
        """Shared by both acquisition modes (module docstring point 5, 2A.5):
        a cluster is *eligible* when at least one of its members is not yet
        in `known_ids`; eligible clusters are sorted nearest-first (by their
        nearest member's own exact, un-quantised range -- computed before
        clustering, in `_cluster_candidate`) and the first
        `NAKED_EYE_MAX_NEW_GROUPS_PER_POLL` are admitted whole. A cluster
        already fully covered by `known_ids` never competes for a cap slot
        at all, which is what lets a steady-state scene stay silent under
        `on_change` and what lets `every_poll` keep re-emitting an
        already-acquired cluster with no further cap cost."""
        eligible = [
            cluster
            for cluster in clusters
            if any(member.object_id not in known_ids for member in cluster.members)
        ]
        eligible.sort(key=lambda cluster: min(m.range_m for m in cluster.members))
        return eligible[:NAKED_EYE_MAX_NEW_GROUPS_PER_POLL]

    @staticmethod
    def _live_ids(seen_at: dict[int, float], now_sim: float) -> frozenset[int]:
        """The `object_id`s in `seen_at` still within
        `_ACQUISITION_RETENTION_WINDOW_S` of `now_sim` -- 2C's time-based
        replacement for a per-poll frozenset (module docstring point 4a):
        "still known" means "seen within the current scan cycle," not
        "present in this exact poll's visible set", so an object the cone
        has swept off of stays known for the rest of the cycle rather than
        immediately reading as gone."""
        return frozenset(
            object_id
            for object_id, last_seen_sim in seen_at.items()
            if now_sim - last_seen_sim <= _ACQUISITION_RETENTION_WINDOW_S
        )

    @staticmethod
    def _prune_stale(seen_at: dict[int, float], now_sim: float) -> dict[int, float]:
        """Drops entries past `_ACQUISITION_RETENTION_WINDOW_S` -- called
        once per poll after `seen_at` has been updated, so the dict itself
        never grows without bound."""
        return {
            object_id: last_seen_sim
            for object_id, last_seen_sim in seen_at.items()
            if now_sim - last_seen_sim <= _ACQUISITION_RETENTION_WINDOW_S
        }

    def _acquire_on_change(
        self,
        now_sim: float,
        clusters: list[Cluster],
        currently_visible_ids: frozenset[int],
    ) -> list[Cluster]:
        """Per-object debounce resolved at cluster granularity: a cluster is
        emitted only if it is among this poll's cap-admitted groups (module
        docstring point 5). `_previously_seen_at` only gains a fresh
        timestamp for the members of *emitted* clusters and for members
        that were already known and are still currently visible
        (`steady_ids`) -- a currently-visible-but-not-emitted member
        (capped-out) is deliberately left un-refreshed, so a capped-out
        group is retried on a later poll instead of being marked
        "already seen" forever (the `on_change` fix 2A.5 makes). Eviction
        is time-based, not poll-based (module docstring point 4a): an
        object the cone has swept off of stays "known" for
        `_ACQUISITION_RETENTION_WINDOW_S`, not just the one poll it was
        last actually visible on."""
        known_ids = self._live_ids(self._previously_seen_at, now_sim)
        admitted = self._select_capped_clusters(clusters, known_ids)
        admitted_ids = frozenset(
            member.object_id for cluster in admitted for member in cluster.members
        )

        steady_ids = currently_visible_ids & known_ids
        for object_id in steady_ids | admitted_ids:
            self._previously_seen_at[object_id] = now_sim
        self._previously_seen_at = self._prune_stale(self._previously_seen_at, now_sim)
        return admitted

    def _acquire_every_poll(
        self,
        now_sim: float,
        clusters: list[Cluster],
        currently_visible_ids: frozenset[int],
    ) -> list[Cluster]:
        """`emit_mode="every_poll"`'s acquisition-rate throttle, resolved at
        cluster granularity: at most `NAKED_EYE_MAX_NEW_GROUPS_PER_POLL`
        clusters holding a not-yet-known member join the acquired set this
        poll (whole cluster, all members); every cluster whose members are
        all currently visible *and* known is emitted this poll, regardless
        of when each member joined -- so a continuously-visible cluster
        emits every poll instead of aging out, and a known-but-not-
        currently-visible cluster (cone pointed elsewhere) emits nothing
        this poll without losing its acquired status (module docstring
        point 5; time-based eviction per point 4a, mirroring
        `_acquire_on_change` above)."""
        known_ids = self._live_ids(self._acquired_at, now_sim)
        newly_admitted = self._select_capped_clusters(clusters, known_ids)
        newly_acquired_ids = frozenset(
            member.object_id for cluster in newly_admitted for member in cluster.members
        )

        steady_ids = currently_visible_ids & known_ids
        for object_id in steady_ids | newly_acquired_ids:
            self._acquired_at[object_id] = now_sim
        self._acquired_at = self._prune_stale(self._acquired_at, now_sim)

        acquired_ids = frozenset(self._acquired_at)
        return [
            cluster
            for cluster in clusters
            if all(member.object_id in acquired_ids for member in cluster.members)
        ]

    def _build_observation(
        self,
        now_sim: float,
        ownship_state: OwnshipState,
        cluster: Cluster,
        confidence_by_object_id: dict[int, float],
        motion_by_object_id: dict[int, bool | None],
        live_los_clear_by_object_id: dict[int, bool | None],
        emitter_kind_by_object_id: dict[int, str | None],
        targets_ownship_by_object_id: dict[int, bool],
        firing_by_object_id: dict[int, bool],
        continues_observation_id: str | None,
    ) -> Observation:
        """One `Observation` for `cluster` -- `plans/group-contact-model/
        plan.md` Stage 2: this is the emission unit now, not one per
        candidate. Bearing/range are an honest *estimate* of the cluster's
        centroid (`perception.estimation`, `plans/precise-position-belief/
        plan.md`), not any one member's own geometry -- the honest report a
        crew member could give for a cluster is "that group, over there,"
        not any individual member's exact bearing. `continues_observation_
        id` is resolved by `_build_observations` across the whole batch,
        not here -- see that method's docstring.

        **The per-object systematic bias is anchored to the cluster's
        lowest member `object_id`.** A cluster is position-only resolution
        (`perception.clustering`'s own docstring) and its membership can
        drift poll to poll (grow, shrink, split, merge) -- there is no
        stable per-cluster identity to hash a bias off. The lowest member
        id is deterministic and stable for the common case this milestone
        targets (a stationary or slowly-moving group whose membership does
        not change); a cluster that gains or loses members between polls
        will see its bias shift with it, a documented limitation rather
        than an attempt to solve cluster-identity tracking here.

        `apparent_motion` (`plans/movement-detection/plan.md`, module
        docstring point 1b) is the cluster's members' shared movement
        verdict when they all agree (including all-`None`), else `None` --
        `Cluster.classification_raw`'s own "identical keeps, disagreement
        degrades" rule, generalised to a tri-state boolean.

        `live_los_clear` (`plans/dcs-driven-los/plan.md`, module docstring
        point 8) follows the exact same rule, for the exact same reason:
        a cluster is one crew-facing report, so its LOS verdict is "clear"
        only when every member's own DCS-driven verdict agrees it is.

        `provenance` (`plans/emitter-visibility/plan.md`, `BL-B72` Stage A,
        extended Stage B, revised twice per `docs/acceptance/
        2026-10-20-sortie-feedback.md` F6 and its follow-up) is resolved by
        three checks in priority order, each the same "identical keeps,
        disagreement degrades" rule `Cluster.classification_raw` already
        applies, generalised the way `apparent_motion`/`live_los_clear`
        above already are:

        1. `PROVENANCE_EMITTER_FIRING_TARGETS_OWNSHIP` whenever every
           member's `targets_ownship` agrees and is `True` -- checked
           first, independently of `VisibilityResult.emitter_kind`, because
           a shooter the perception gates admitted without ever needing the
           emitter bypass still carries a real `targets_ownship` fact and
           must still produce "taking fire".
        2. `PROVENANCE_EMITTER_FIRING_VISIBLE` whenever every member is (a)
           currently firing, (b) was **not** emitter-bypass-admitted (it
           would have been visible anyway), and (c) is not targeting
           ownship (case 1's own territory) -- the F6 follow-up ("visible
           unit firing at others" must still be reported as firing, at
           whatever classification tier the ordinary admission already
           earned, never raised by the emitter fact).
        3. Otherwise, the plain kind-agreement rule: a `PROVENANCE_
           EMITTER_*` value when every member's `VisibilityResult.
           emitter_kind` agrees on the same non-`None` kind, else the
           ordinary `PROVENANCE_VISIBILITY_FILTER_ONLY`. This is what
           reserves `PROVENANCE_EMITTER_FIRING` ("something firing... far")
           for a unit the bypass was actually needed for -- unreachable by
           a cluster check 2 already claimed, since check 2's condition (b)
           is exactly this branch's precondition negated.

        `aim_unit_direction` (`[[BL-B67]]` Stage 2, "Single unit, never a
        cluster") is `relative_direction`'s own sibling, but to the one
        cluster member nearest this poll's gaze centre rather than the
        centroid -- see that field's own docstring (`perception/
        source.py`) for when it is set and why."""
        observer = GeoPosition(
            x=ownship_state.x, z=ownship_state.z, alt_m=ownship_state.alt_m
        )
        centroid = GeoPosition(
            x=cluster.centroid_x, z=cluster.centroid_z, alt_m=ownship_state.alt_m
        )
        true_bearing_deg = bearing_deg(observer, centroid)
        true_range_m = range_m(observer, centroid)

        self._observation_count += 1
        observation_id = f"{OBSERVATION_ID_PREFIX_NAKED_EYE}_{self._observation_count}"
        bias_object_id = min(member.object_id for member in cluster.members)
        # `BL-B64` Stage 1b (`BL-B55`, folded in): `self.optic` is the
        # active optic for this whole poll (module docstring on that
        # attribute), so this one call is both "per-optic position sigma"
        # and "a group ranged once with a shared draw" -- `_build_
        # observation` already runs once per cluster, so there is no
        # per-member ranging to avoid.
        sigma_cross_m, sigma_down_m = look_sigma_m(true_range_m, self.optic)
        estimated_bearing_deg, estimated_range_m = perturbed_bearing_range(
            observation_id=observation_id,
            object_id=bias_object_id,
            true_bearing_deg=true_bearing_deg,
            true_range_m=true_range_m,
            sigma_cross_m=sigma_cross_m,
            sigma_down_m=sigma_down_m,
            optic_class=self.optic.name,
            poll_key=now_sim,
        )
        # `plans/bl-b104-ground-contacts-on-ground/plan.md` Stage 3: a
        # surface cluster's *range* comes from the two-cue fused estimator
        # instead of cue A alone -- bearing is untouched (same
        # `perturbed_bearing_range` call above, whose own range output is
        # simply discarded here). `true_range_m` is already the horizontal
        # ground distance (the centroid above is pinned to `ownship_state.
        # alt_m`), and `height_above_unit_m` is the observer's true,
        # signed height above the cluster's own real ground height.
        if cluster.is_surface is True:
            height_above_unit_m = ownship_state.alt_m - cluster.centroid_alt_m
            estimated_range_m, sigma_down_m = surface_range_estimate(
                true_distance_m=true_range_m,
                true_bearing_deg=true_bearing_deg,
                height_above_unit_m=height_above_unit_m,
                optic=self.optic,
                poll_key=now_sim,
            )
        for member in cluster.members:
            self._object_id_to_last_observation_id[member.object_id] = observation_id

        confidence = min(
            confidence_by_object_id[member.object_id] for member in cluster.members
        )
        member_motions = {
            motion_by_object_id.get(member.object_id) for member in cluster.members
        }
        apparent_motion = (
            next(iter(member_motions)) if len(member_motions) == 1 else None
        )
        member_los = {
            live_los_clear_by_object_id.get(member.object_id)
            for member in cluster.members
        }
        live_los_clear = next(iter(member_los)) if len(member_los) == 1 else None

        # `plans/emitter-visibility/plan.md`, `BL-B72` Stage A: a cluster
        # takes an emitter provenance only when **every** member was
        # emitter-admitted of the *same* kind -- the plan's own rule,
        # following `Cluster.classification_raw`'s "identical keeps,
        # disagreement degrades" convention rather than a second one. A
        # mixed cluster (some members emitter-admitted, some not, or two
        # different kinds) keeps the ordinary `PROVENANCE_VISIBILITY_
        # FILTER_ONLY` value.
        member_emitter_kinds = {
            emitter_kind_by_object_id.get(member.object_id)
            for member in cluster.members
        }
        # `docs/acceptance/2026-10-20-sortie-feedback.md` F6: `targets_
        # ownship` is checked **first, independently of `member_emitter_
        # kinds`** -- that set only ever carries a kind when the bypass
        # fired (`emitter_kind_by_object_id`'s own docstring above), so a
        # shooter who was simply visible at ordinary range would never
        # reach the `FIRING` branch below at all. `targets_ownship_by_
        # object_id` (also fixed by this change, see its own docstring)
        # is the one place the "taking fire" fact actually lives, so it
        # must be read on its own footing. The ordinary kind-agreement
        # rule (method docstring, "identical keeps, disagreement
        # degrades") still applies to it: unanimous `True` across every
        # member, nothing less.
        member_targets_ownship = {
            targets_ownship_by_object_id.get(member.object_id, False)
            for member in cluster.members
        }
        # `plans/taking-fire-visible-shooter/debug.md` (second half, F6
        # follow-up "visible unit firing at others") -- per-member "does
        # this one qualify for the *visible* firing-at-others provenance"
        # flag: currently firing (`firing_by_object_id`, bypass-
        # independent) AND not emitter-bypass-admitted (`emitter_kind_by_
        # object_id.get(...) is None` -- the bypass-needed case is check 3's
        # territory, `PROVENANCE_EMITTER_FIRING`) AND not targeting ownship
        # (case 1's own territory, resolved above). Unanimity across the
        # cluster, same unmodified "identical keeps, disagreement degrades"
        # rule as `member_targets_ownship` just above.
        member_firing_visible = {
            (
                firing_by_object_id.get(member.object_id, False)
                and emitter_kind_by_object_id.get(member.object_id) is None
                and not targets_ownship_by_object_id.get(member.object_id, False)
            )
            for member in cluster.members
        }
        provenance = PROVENANCE_VISIBILITY_FILTER_ONLY
        if member_targets_ownship == {True}:
            provenance = PROVENANCE_EMITTER_FIRING_TARGETS_OWNSHIP
        elif member_firing_visible == {True}:
            provenance = PROVENANCE_EMITTER_FIRING_VISIBLE
        elif len(member_emitter_kinds) == 1:
            (only_emitter_kind,) = member_emitter_kinds
            if only_emitter_kind == EmitterKind.FIRING.value:
                provenance = PROVENANCE_EMITTER_FIRING
            elif only_emitter_kind is not None:
                provenance = _PROVENANCE_BY_EMITTER_KIND.get(
                    only_emitter_kind, PROVENANCE_VISIBILITY_FILTER_ONLY
                )

        # `plans/attack-run/plan.md` Decision 16, Stage 2: the ownship-
        # relative observation, set only when the cluster was genuinely
        # looked at this poll (it was admitted) *and* the sightline is
        # clear for every member -- the same bound `live_los_clear`
        # itself already enforces, restated here because this field's own
        # "no omniscience" argument depends on it. Truth-to-truth geometry
        # (the cluster's real `centroid_alt_m`, not the flat-projection
        # `derived_world_position` below), yaw-only rotated into the
        # ownship frame at the observing poll's own heading -- pitch/bank
        # are deliberately NOT removed here, see `RelativeDirection`'s own
        # docstring for why a consumer re-derives those against *current*
        # attitude instead of freezing them now.
        relative_direction: RelativeDirection | None = None
        if live_los_clear is True:
            true_target = GeoPosition(
                x=cluster.centroid_x, z=cluster.centroid_z, alt_m=cluster.centroid_alt_m
            )
            north_m = true_target.x - observer.x
            east_m = true_target.z - observer.z
            up_m = true_target.alt_m - observer.alt_m
            heading_rad = math.radians(ownship_state.heading_true_deg)
            forward_m = north_m * math.cos(heading_rad) + east_m * math.sin(heading_rad)
            right_m = -north_m * math.sin(heading_rad) + east_m * math.cos(heading_rad)
            forward_m, right_m, up_m = perturbed_relative_direction(
                observation_id=observation_id,
                forward_m=forward_m,
                right_m=right_m,
                up_m=up_m,
            )
            relative_direction = RelativeDirection(
                forward_m=forward_m, right_m=right_m, up_m=up_m
            )

        # `[[BL-B67]]` Stage 2 (`plans/bl-b67-atgm-run/plan.md`, "Single
        # unit, never a cluster") -- the direction to the one member
        # nearest this poll's gaze centre, under the same `live_los_
        # clear is True` condition `relative_direction` itself needs
        # **and** only for a sight-tier optic (the gaze-centre reading
        # itself, `self.sight_cone`/`self.gaze_centre_elevation_deg`, is
        # also `None` outside one, the same guard restated so this
        # block's own intent reads without cross-referencing that
        # field's docstring). A single-member cluster trivially picks
        # its own one member -- no special case needed, the "nearest"
        # search just has one candidate.
        aim_unit_direction: RelativeDirection | None = None
        if (
            live_los_clear is True
            and self.optic in (SIGHT_WIDE_OPTIC, SIGHT_NARROW_OPTIC)
            and self.sight_cone is not None
            and self.gaze_centre_elevation_deg is not None
        ):
            gaze_az_deg = self.sight_cone.azimuth_deg
            gaze_el_deg = self.gaze_centre_elevation_deg
            member_directions = {
                member.object_id: body_relative_direction(
                    observer,
                    GeoPosition(x=member.x, z=member.z, alt_m=member.alt_m),
                    heading_true_deg=ownship_state.heading_true_deg,
                    pitch_deg=ownship_state.pitch_deg,
                    bank_deg=ownship_state.bank_deg,
                )
                for member in cluster.members
            }
            nearest_member = min(
                cluster.members,
                key=lambda member: math.hypot(
                    angular_delta_deg(
                        member_directions[member.object_id].azimuth_deg, gaze_az_deg
                    ),
                    member_directions[member.object_id].elevation_deg - gaze_el_deg,
                ),
            )
            aim_heading_rad = math.radians(ownship_state.heading_true_deg)
            aim_north_m = nearest_member.x - observer.x
            aim_east_m = nearest_member.z - observer.z
            aim_up_m = nearest_member.alt_m - observer.alt_m
            aim_forward_m = aim_north_m * math.cos(
                aim_heading_rad
            ) + aim_east_m * math.sin(aim_heading_rad)
            aim_right_m = -aim_north_m * math.sin(
                aim_heading_rad
            ) + aim_east_m * math.cos(aim_heading_rad)
            aim_forward_m, aim_right_m, aim_up_m = perturbed_relative_direction(
                observation_id=observation_id,
                forward_m=aim_forward_m,
                right_m=aim_right_m,
                up_m=aim_up_m,
            )
            aim_unit_direction = RelativeDirection(
                forward_m=aim_forward_m, right_m=aim_right_m, up_m=aim_up_m
            )

        return Observation(
            id=observation_id,
            contact_id=None,
            t_sim=now_sim,
            t_wall=time.time(),
            source=SOURCE_NAKED_EYE_VISUAL_FILTERED,
            classification_raw=cluster.classification_raw,
            bearing_deg=estimated_bearing_deg,
            range_m=estimated_range_m,
            ownship_at_observation=ownship_state,
            derived_world_position=DerivedWorldPosition(
                x=cluster.centroid_x,
                z=cluster.centroid_z,
                confidence=confidence,
                method=_DERIVED_POSITION_METHOD,
            ),
            provenance=provenance,
            classification_level=cluster.classification_level,
            continues_observation_id=continues_observation_id,
            count_bucket=cluster.count_bucket,
            position_uncertainty=PositionUncertainty(
                sigma_cross_m=sigma_cross_m,
                sigma_down_m=sigma_down_m,
                sigma_down_stable_m=stable_down_sigma_m(sigma_down_m),
                optic_class=self.optic.name,
            ),
            apparent_motion=apparent_motion,
            live_los_clear=live_los_clear,
            relative_direction=relative_direction,
            aim_unit_direction=aim_unit_direction,
            surface_alt_m=(
                cluster.centroid_alt_m if cluster.is_surface is True else None
            ),
        )


#: Bare `int` mirrors of `belief.classification.SpecificityLevel`'s `CLASS`
#: (2) and `TYPE` (3) values -- `perception/` must not import `belief/`
#: (`source.py`'s module docstring), so this module states the same two
#: integers directly rather than importing the enum. `PRESENCE` (1) is not
#: named here: it is unreachable until Stage 7 moves the gating tier to
#: `lowres`, at which point `visibility.VisibilityResult.tier` can actually
#: be `"lowres"`.
_CLASSIFICATION_LEVEL_CLASS: Final[int] = 2
_CLASSIFICATION_LEVEL_TYPE: Final[int] = 3


def _resolve_velocity_by_object_id(
    objects: list[dict[str, Any]],
    world_objects_t_sim: Any,
    unit_velocity: dict[str, Any] | None,
) -> tuple[dict[int, dict[str, float]], float | None]:
    """Join this poll's unit-velocity snapshot onto `objects` (raw
    `GET /world_objects/latest` object dicts, `unit_name` field included --
    `plans/movement-detection/plan.md` Decision 1) by `unit_name`. Returns
    `(velocity_by_object_id, skew_s)`: the first only ever contains entries
    that actually resolved, so `.get(object_id)` returning `None` covers
    every "unknown" case uniformly (no snapshot, stale skew, missing/
    non-unique `unit_name`) without the caller needing to distinguish them;
    `skew_s` is `None` on any of those same failure paths, or the actual
    `|world_objects_t - unit_velocity_t|` otherwise, for the detection trace
    (module docstring point 1b).

    **Non-unique `unit_name` collision handling** (the plan's own Risks
    note): a `unit_name` shared by two or more of *this poll's* `objects`
    drops to unresolved for every one of them, rather than guessing which
    one a matched velocity sample belongs to."""
    if unit_velocity is None:
        return {}, None
    try:
        skew_s = abs(
            float(world_objects_t_sim) - float(unit_velocity["dcs_model_time_s"])
        )
    except (KeyError, TypeError, ValueError):
        return {}, None
    if skew_s > MOTION_VELOCITY_MAX_SKEW_S:
        return {}, skew_s

    samples = unit_velocity.get("samples")
    if not isinstance(samples, dict):
        return {}, skew_s

    name_counts: Counter[str] = Counter(
        name for obj in objects if isinstance(name := obj.get("unit_name"), str)
    )

    resolved: dict[int, dict[str, float]] = {}
    for obj in objects:
        name = obj.get("unit_name")
        object_id = obj.get("object_id")
        if not isinstance(name, str) or not isinstance(object_id, int):
            continue
        if name_counts[name] > 1:
            continue
        sample = samples.get(name)
        if isinstance(sample, dict):
            resolved[object_id] = sample
    return resolved, skew_s


def _resolve_firing_active(
    world_objects_t_sim: Any,
    firing: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Discard this poll's `GET /firing/latest` snapshot if it is missing,
    has never been populated (`dcs_model_time_s` still `None` -- the
    tracker's own "nothing ingested yet" state, `collector.firing_receiver.
    EmitterTracker.snapshot`'s own docstring), or has gone stale
    (`FIRING_MAX_AGE_S`), mirroring `_resolve_los_by_unit_name`'s skew
    check. Returns the raw `"active"` dict (still keyed by `unit_name`,
    still needing `firing_emitters`'s own join onto `object_id`) or `None`
    on any of those three paths -- `perception.emitters.firing_emitters`
    treats `None` the same as an empty dict (its own `if not
    firing_active` guard), so the caller does not need to distinguish
    them."""
    if firing is None:
        return None
    firing_t_sim = firing.get("dcs_model_time_s")
    if firing_t_sim is None:
        return None
    try:
        skew_s = abs(float(world_objects_t_sim) - float(firing_t_sim))
    except (TypeError, ValueError):
        return None
    if skew_s > FIRING_MAX_AGE_S:
        return None
    active = firing.get("active")
    if not isinstance(active, dict):
        return None
    return active


@dataclass(frozen=True, slots=True)
class _ResolvedLos:
    """One object's joined LOS verdict for one poll -- both published
    fields plus the combined verdict `visibility.check_visibility`'s gate
    4 actually consumes (`plans/dcs-driven-los/plan.md`, X-B29)."""

    building_clear: bool
    terrain_clear: bool
    #: `plans/bl-b104-ground-contacts-on-ground/plan.md` Stage 5 -- the
    #: carrier this plan reuses rather than opening a new channel (recon's
    #: own finding 7). `None` when the verdict carries no `agl_m` at all
    #: (a pre-Stage-5 Hook script) or an explicit `None` (the Hook's own
    #: `land.getHeight` pcall failed that poll) -- never a guessed height.
    agl_m: float | None = None

    @property
    def live_los_clear(self) -> bool:
        return self.building_clear and self.terrain_clear


def _resolve_los_by_unit_name(
    objects: list[dict[str, Any]],
    world_objects_t_sim: Any,
    line_of_sight: dict[str, Any] | None,
) -> tuple[dict[int, _ResolvedLos], float | None, int | None, int | None]:
    """Join this poll's `GET /line_of_sight/latest` snapshot onto `objects`
    (raw `GET /world_objects/latest` object dicts, `unit_name` field
    included) by `unit_name` -- the same join key, same skew check, and
    the same non-unique-`unit_name`-drops-to-unresolved handling as
    `_resolve_velocity_by_object_id` above (`plans/dcs-driven-los/plan.md`,
    reusing `plans/movement-detection/plan.md` Decision 1's precedent
    rather than inventing a second one).

    Returns `(los_by_object_id, skew_s, hour_used, fov_half_deg_used)`:
    the first only ever contains entries that actually resolved (a unit
    outside the queried wedge, or a corrupted/malformed verdict for an
    otherwise-resolved unit, is simply absent -- `.get(object_id)`
    returning `None` covers every "no live verdict" case uniformly, same
    posture as the velocity join); `skew_s`/`hour_used`/`fov_half_deg_used`
    are `None` on every failure path (no snapshot, stale skew), or the
    actual values otherwise, for the detection trace (`annotate_los`)."""
    if line_of_sight is None:
        return {}, None, None, None
    try:
        skew_s = abs(
            float(world_objects_t_sim) - float(line_of_sight["dcs_model_time_s"])
        )
    except (KeyError, TypeError, ValueError):
        return {}, None, None, None

    hour_used_raw = line_of_sight.get("hour_used")
    fov_half_deg_used_raw = line_of_sight.get("fov_half_deg_used")
    hour_used = hour_used_raw if isinstance(hour_used_raw, int) else None
    fov_half_deg_used = (
        fov_half_deg_used_raw if isinstance(fov_half_deg_used_raw, int) else None
    )

    if skew_s > LOS_MAX_AGE_S:
        return {}, skew_s, hour_used, fov_half_deg_used

    verdicts = line_of_sight.get("verdicts")
    if not isinstance(verdicts, dict):
        return {}, skew_s, hour_used, fov_half_deg_used

    name_counts: Counter[str] = Counter(
        name for obj in objects if isinstance(name := obj.get("unit_name"), str)
    )

    resolved: dict[int, _ResolvedLos] = {}
    for obj in objects:
        name = obj.get("unit_name")
        object_id = obj.get("object_id")
        if not isinstance(name, str) or not isinstance(object_id, int):
            continue
        if name_counts[name] > 1:
            continue
        verdict = verdicts.get(name)
        if not isinstance(verdict, dict):
            continue
        building_clear = verdict.get("building_clear")
        terrain_clear = verdict.get("terrain_clear")
        if not isinstance(building_clear, bool) or not isinstance(terrain_clear, bool):
            continue
        agl_raw = verdict.get("agl_m")
        agl_m = float(agl_raw) if isinstance(agl_raw, int | float) else None
        resolved[object_id] = _ResolvedLos(
            building_clear=building_clear, terrain_clear=terrain_clear, agl_m=agl_m
        )
    return resolved, skew_s, hour_used, fov_half_deg_used


def _classification_for_tier(
    tier: str, object_type: str, op_class: str
) -> tuple[str, int]:
    """Map `visibility.check_visibility`'s achieved `tier` to
    `(classification_raw, classification_level)`, per
    `plans/classification-refinement/plan.md` Stage 6's worked table:

    - `hires` -> `reporting_names.reporting_name_for(object_type)` at level
      3 (type) -- ground truth, exactly as the scope channel already emits
      (`hybrid_source.py`). Falls back to `op_class` at level 2 when the
      lookup misses (an `object_type` this DCS version's reporting-name
      table doesn't cover, `reporting_name_for`'s own docstring): Petrovich
      cannot speak a name he does not have, even from a close, clear look,
      so the claim degrades to class rather than emitting `None`.
    - `medres` -> `op_class` at level 2 (class) -- today's behaviour,
      unchanged.
    - `lowres` -> `object_model.DEFAULT_OP_CLASS` at level 1 (presence) --
      "something is there," ED's only catch-all
      (`belief.classification.PRESENCE_CLASS`, same value, not imported per
      the `perception`/`belief` boundary above). Unreachable until Stage 7.
    """
    if tier == "hires":
        reporting_name = reporting_name_for(object_type)
        if reporting_name is not None:
            return reporting_name, _CLASSIFICATION_LEVEL_TYPE
        return op_class, _CLASSIFICATION_LEVEL_CLASS
    if tier == "medres":
        return op_class, _CLASSIFICATION_LEVEL_CLASS
    return object_model.DEFAULT_OP_CLASS, 1
