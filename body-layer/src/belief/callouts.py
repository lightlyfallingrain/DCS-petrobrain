"""`CalloutScheduler` -- callouts must not be backlogged, and repetitive
callouts are aggregated.

**The decision is made at speech time.** `CalloutScheduler.tick` chooses
**at most one** thing to say per call, re-rendering it from *current*
belief the instant it is chosen -- nothing is rendered until the instant
it is spoken, so there is nothing to go stale. Rendering every event when
`tick()` produced it and handing the batch to a FIFO playback queue would
say "12 o'clock" about something the aircraft flew past seconds ago.

**The candidate set is not a queue this module builds or owns.** It is
`store.unacknowledged_events`, filtered and re-read every call -- the belief
store itself is the backlog. `CalloutScheduler` holds only `busy_until_sim`
(a sim-time float) and `_consumed` (a `set[str]` of event ids deliberately
dropped as stale or vanished). No pre-rendered text is ever stored.

**Occupancy is modelled in sim time, never wall clock.** When the audio
path reports each line's end (`AC-B6`, `belief.playback_tracker`), busy
follows those reports; the caller maps their arrival onto sim time before
they reach this module. Without them -- no audio adapter, an old collector,
or replay, where sim time is authoritative and no event ever arrives --
busy is `estimate_speech_duration_s`, a pure function of the rendered
string. Every piece of this module's state is a sim-time float or an id set
-- no `time.time()`, no thread, no I/O. Replaying the same recorded stream
therefore produces a byte-identical sequence of spoken lines
(`tests/test_callouts.py`'s replay-determinism test).

**Every spontaneous candidate passes an observability gate, and this is
the one place that is true.** `tick` asks `ContactStore.callout_observable`
of each event candidate's contact, and of each `Group`'s members, before it
will consider speaking: the no-omniscience invariant says Petrovich may not
volunteer a position and a classification for something his own cockpit
mask puts out of sight. Gating here rather than at emission is what makes
it total: group disclosure mints no `Event` at all, so no emission-site
gate could cover it, and a per-kind list at emission is a list the next
new kind silently fails to join.

**The breadth is every member of `_TEMPLATED_KINDS`, plus group
disclosure, with one deliberate exemption.** Because the gate
discriminates on the *contact* and not on the kind, it covers every
templated kind that reaches it. For `CONTACT_DETECTED`/`CONTACT_REACQUIRED`
it is close to a no-op, since both perception channels already constrain
founding. `CONTACT_ENGAGEMENT_CHANGED` is **exempt in its entering
transition only** -- `engaged is True`, the *"Danger, ..."* line: it is a
threat cue about an already-perceived, already-watched contact, derived
from believed classification plus ownship's own position rather than from
a fresh look, and gating it would silence an astern SAM or ZSU entering
its firing envelope *permanently* rather than late. Its *leaving*
transition (`engaged is False`, the *"Safe from ..."* line) is gated like
everything else -- nothing is evaded by hearing it, so it fails the
exemption bar's first property. The exemption lives in
`_OBSERVABILITY_EXEMPT_KINDS`, whose docstring carries the whole argument
and the bar anything else must clear to join it.

**This gate is for the *push* path only.** A pilot-initiated `report`
(`CrewConsole._handle_report`) must never be filtered by it -- belief
survives the aircraft turning away, and the pilot *asked*. That path
renders straight through `belief.speech` and never reaches `tick`, which
is what keeps the two answers separate; where no-omniscience bites on the
pull path it does so as an absence claim (`render_no_view`) or as
freshness phrasing, not as silence. **`_handle_report` legitimately
answers about a masked hour** -- do not "complete" this gate by wiring it
to the pull path.

**Priority is an explicitly disposable placeholder.** `callout_priority`'s
first tuple element, `threat_band`, is a constant (`_DEFAULT_THREAT_BAND`)
for every kind but `CONTACT_FIRING_SEEN` -- no threat model is built here.
The shape is chosen so a real threat band slots in as that first element
later without touching anything else; the surviving keys are attention,
then proximity, then recency.

**Group disclosure speaks for its members.** `tick` reads `store.groups`
directly, once per call, alongside `store.unacknowledged_events` -- two
candidate sources feeding one shared priority sort (`callout_priority`/
`group_priority`), no `Event` kind minted for a group's own trigger. A
`CONTACT_DETECTED`/`CONTACT_REACQUIRED` event whose contact currently
belongs to a group is filtered out of the event candidate pool before
scoring (never consumed -- it surfaces instead as the group's own line
changing, see `belief.groups`' module docstring on why a membership change
is always a live disclosure trigger). `_WATCHED_ONLY_KINDS` is filtered by
group membership too, but differently -- suppressed down to *at most one
member's* line rather than folded into the group's, see that constant's
own docstring -- and every remaining kind still competes and speaks
individually, grouped contact or not.

**`group_facts`/`render_group_report` are report-space bucketing, kept as
the residual path for contacts a real `belief.groups.Group` does not
cover** -- `CrewConsole._handle_report`'s own on-demand "report" command
(the `belief.crew_console` module), and any live candidate whose
`describe_contact` facts have no `relative_now` at all. `tick` itself
never calls either. `CONTACT_CLASSIFICATION_CHANGED` events are never
grouped by anything, upstream or here -- aggregating a specific
identification into a generic count is exactly what would make a BTR-70
disappear into "three infantry".

**Per-contact disclosure gating for ungrouped contacts.**
`CalloutScheduler` suppresses a scheduled `CONTACT_DETECTED`/
`CONTACT_REACQUIRED` candidate whose rendered text is byte-identical to
the last one actually spoken for that same contact
(`_last_spoken_signature`, checked in `_render_event`'s singleton branch
before `route_event` is ever called, so a suppressed duplicate is never
acknowledged) -- a repeated detection/reacquisition cycle at the same
rounded range/clock does not re-speak the identical line. A grouped
contact's own detection never reaches this check at all (filtered out
before scoring, above).

**Merge-echo `CONTACT_DETECTED` suppression.** When the naked-eye gaze
sweep folds several already-separate, already-identified contacts into one
supercluster, continuity's majority-overlap vote inherits one historical
identity and abandons the rest
(`perception.naked_eye_source._build_observations`'s own module docstring,
point 6); those abandoned contacts decay to `lost` and the same real
objects later re-found under fresh ids, each earning an ordinary
first-sighting `CONTACT_DETECTED`. `_render_event`'s `CONTACT_DETECTED`
branch (never `CONTACT_REACQUIRED` -- see that branch's own comment for
why) checks whether any other, **strictly earlier-founded**, not-yet-
`lost` contact is spatially and class-plausibly the same real thing
(`belief.association_over_time.contacts_plausibly_same`, the
percept-vs-contact gate generalised to contact-vs-contact) and, if so,
suppresses the candidate the same one-shot way an expired or
stale-signature candidate is (`tick`'s `for _, candidate in scored` loop
adds any `_render_event`-`None` result straight to `_consumed` --
permanent for this scheduler instance, never retried on a later call,
though the event stays unacknowledged for a future brain's
`poll_events`).

**The strictly-earlier-founded condition (`other.first_seen_sim <
this_contact.first_seen_sim`) is load-bearing.** Without it, several
genuinely distinct, genuinely simultaneous foundings that happen to be
mutually close (an ordinary real scene: several vehicles entering view in
the same scan poll) see *each other* as live, plausibly-same peers the
instant they are all founded, and every one of them suppresses every other
-- `tick()` tries every scored candidate in priority order until one
succeeds, but if all N already exist as of the first attempt, all N fail
identically, and the whole cluster speaks zero lines. The merge-echo
mechanism always has the abandoned identity surviving from an *earlier*
poll than the re-founding it echoes; a same-poll peer is never that, so
excluding it costs nothing against that mechanism.

**This necessarily also silences some genuine splits, and that is
accepted.** A merge-echo re-founding and an honest "actually that's two
things" split look structurally identical at this layer: once a merge
overwrites every absorbed member's own `_object_id_to_last_
observation_id` entry to point at the survivor, a later re-split off that
survivor produces the exact same shape whether or not a merge ever touched
it. Nothing in this module -- or in `contacts_plausibly_same` -- can tell
the two apart; it is a consequence of the project's decision not to track
per-member identity in clustering. What is lost is only the incremental
"actually that's two things" spoken line -- the new contact's own record,
classification and the survivor's cardinality belief are untouched and
still reachable via `report`/console. **This does not close `BL-B24`** --
`ContactStore.ingest`'s own "2+ candidates -> always a new contact" rule,
the root policy question, is unchanged by this suppression; only the
audible symptom of its merge-driven instance goes quiet.

**A group's own first disclosure can be redundant too** -- the same "the
content already reached the pilot" idea, one layer up. A never-spoken
group of contacts that were each already announced individually must not
re-announce them as "A couple of contacts, 1 o'clock, 2.5 kilometres".
`_already_reported_member_ids` (below) answers "has this member's own
content already reached the pilot" for each current member of a
never-spoken group, counting a member reported either because its own
`CONTACT_DETECTED`/`CONTACT_REACQUIRED` was actually spoken, or because it
was itself merge-echo-suppressed by the mechanism directly above -- and
`belief.speech.render_group_disclosure`'s own first-disclosure branch uses
that set to decide whole report or silence (`[[BL-B186]]`: never a line
naming only what is new). See `_already_reported_member_ids`'s own
docstring for why this is computed
here rather than stored on `Contact`/`Group`."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Final, TypeVar

import tuning
from belief.association_over_time import contacts_plausibly_same
from belief.contacts import Contact, ContactStore
from belief.decay import certainty_of
from belief.enrichment import EnrichmentContext
from belief.events import (
    CONTACT_ABSENT,
    CONTACT_BURNING_SEEN,
    CONTACT_CLASSIFICATION_CHANGED,
    CONTACT_DETECTED,
    CONTACT_ENGAGEMENT_CHANGED,
    CONTACT_FIRING_SEEN,
    CONTACT_MOTION_CHANGED,
    CONTACT_RANGE_CROSSED,
    CONTACT_REACQUIRED,
    CONTACT_RELOCATED,
    Event,
    EventKind,
)
from belief.groups import Group
from belief.mapping_look import MappingLook, covered_contact_ids, look_resolved
from belief.playback_tracker import PlaybackTracker
from belief.referent import Mention
from belief.speech import (
    _format_range_km,
    _group_member_facts,
    _unit_type_display,
    group_callout_member_id,
    group_membership_state,
    render_contact_report,
    render_group_disclosure,
    render_iff_contradiction,
    render_iff_update,
    render_looking,
    route_event,
)
from belief.tools import acknowledge_event, describe_contact

#: The event kinds `route_event`/`render_group_report` can actually turn
#: into speech -- every other kind (`CONTACT_LOST`, `CONTACT_ATTENTION_
#: CHANGED`, `CONTACT_CARDINALITY_CHANGED`) has no template and is skipped
#: outright here rather than re-rendered to `None` every poll, unlike the
#: pre-scheduler `drain_events`, which round-tripped every kind through
#: `route_event` regardless.
_TEMPLATED_KINDS: Final[frozenset[EventKind]] = frozenset(
    {
        CONTACT_DETECTED,
        CONTACT_REACQUIRED,
        CONTACT_CLASSIFICATION_CHANGED,
        CONTACT_MOTION_CHANGED,
        CONTACT_RANGE_CROSSED,
        CONTACT_ENGAGEMENT_CHANGED,
        #: Not in `_OBSERVABILITY_EXEMPT_KINDS` (it respects the gate like every
        #: kind but `CONTACT_ENGAGEMENT_CHANGED`'s entering transition) and
        #: not in `_WATCHED_ONLY_KINDS` (it fires for any burning contact,
        #: watched or not -- it is informational, not a threat cue tied to
        #: an engagement envelope).
        CONTACT_BURNING_SEEN,
        #: Also not in `_OBSERVABILITY_EXEMPT_KINDS` and not in `_WATCHED_ONLY_
        #: KINDS` -- it fires for any firing contact the gaze/LOS/cockpit-
        #: mask gates already admitted this look, watched or not, the same
        #: "informational, not tied to a watch" posture `CONTACT_BURNING_
        #: SEEN` has. Unlike burning, it IS a threat cue -- `callout_
        #: priority` gives it an elevated band for that reason, not this
        #: set.
        CONTACT_FIRING_SEEN,
        #: Not in `_OBSERVABILITY_EXEMPT_KINDS` (an ordinary no-omniscience
        #: candidate, same as `CONTACT_DETECTED`/`CONTACT_REACQUIRED`) and
        #: not in `_WATCHED_ONLY_KINDS` -- an expected-area check's
        #: verdict is spoken regardless of whether A happens to be
        #: watched. Neither carries a `targets_ownship` variant, so
        #: neither needs `callout_priority`'s own special-casing.
        CONTACT_RELOCATED,
        CONTACT_ABSENT,
    }
)

#: The one kind the observability gate in `CalloutScheduler.tick` does
#: **not** apply to -- **in its entering transition only**. The gate tests
#: `event.kind in` this set **and** `event.engaged is True`, so membership
#: here is necessary but not sufficient: see "The exemption is
#: per-transition" below for why the leaving transition is gated, and the
#: gate itself for the reachable scenario that narrowed it. Not a user
#: decision: recorded for the user to overrule in `todo/questions.md`.
#:
#: **Why an exemption exists at all.** The gate stops Petrovich
#: *identifying* something he cannot see. A `CONTACT_ENGAGEMENT_CHANGED` is
#: not an identification: it is a threat cue about a contact **already
#: perceived and already watched** (`_WATCHED_ONLY_KINDS` holds it too), and
#: it is derived from that contact's *believed* classification plus
#: ownship's own position (`belief.threat.envelope_for`, `ContactStore.
#: tick`'s seventh block) -- never from a fresh look. A real co-pilot who
#: saw a SAM twenty seconds ago would say "we're inside its range now"
#: without needing eyes on it, and saying so invents no knowledge.
#:
#: **What the exempt line actually says is broader than its trigger.** It
#: renders through `_contact_report_text(facts, lead="Danger, ")`, so with
#: an `EnrichmentContext` present it also speaks the believed clock hour,
#: the believed range and the believed unit type -- e.g. `"Danger, ZU-23-3
#: Sergey, 6 o'clock, 1 kilometre."`. Every one of those facts is still
#: belief-derived (`_classification_facts` reads `Contact.classification`,
#: never `last_class_raw`; the geometry is `relative_geometry` over
#: `Contact.last_position`, which cannot refresh behind the cockpit mask
#: because both perception channels are mask- or hemisphere-constrained)
#: and is word-for-word what the deliberately ungated *pull* path already
#: discloses on a `report`, so this is not a leak. It is recorded because a
#: future reader deciding a new kind's membership on "it only speaks the
#: cue" would be working from a narrower picture than the code's.
#: `test_exempt_line_discloses_only_belief_derived_facts` pins the rendered
#: string, so this paragraph cannot drift away from it.
#:
#: **Why gating it would be worse than asymmetric.** Because `CALLOUT_
#: OBSERVABILITY_GRACE_S == CALLOUT_MAX_AGE_S == 10.0`, a watched threat
#: masked for more than ten seconds loses the callout **permanently, not
#: late** -- a SAM or ZSU astern that starts being able to shoot simply goes
#: silent. That reads directly against *"Petrovich helps the pilot evade
#: dangerous units and align for attack runs"* (root `CLAUDE.md`) and
#: against the user's rule singling air defence out for special handling
#: for precisely this reason.
#:
#: **Why it is a named set rather than an inline `!=`.** A per-kind list
#: at emission is a list the next new kind silently fails to join. An exemption list has the same failure shape in
#: reverse, and in one direction only: adding a kind to `_TEMPLATED_KINDS`
#: *gates* it, which is the safe direction, but adding one **here** exempts
#: it quietly and nothing at the gate will say so.
#:
#: **The bar a new member must clear.** It is not "derivable from
#: already-held belief plus ownship state" -- that is equally true of
#: `CONTACT_RANGE_CROSSED` (`ContactStore.tick`'s sixth block compares
#: `contact.last_position` against ownship exactly as the seventh block
#: does) and of `CONTACT_MOTION_CHANGED`, and range-crossing lines are
#: precisely what must stay gated. Nor is it "never a claim about what
#: Petrovich can see right now", which the rendered text described above
#: would itself fail. Membership turns instead on the two properties that
#: actually separate this kind from the others, both argued above, and
#: **both must hold**:
#:
#: 1. **The cost of silence is a missed *threat cue the pilot needs in
#:    order to evade*, not a missed identification.** A kind whose silence
#:    costs an identification belongs in the gate however cheaply it is
#:    derived -- that is the defect this gate exists to fix.
#: 2. **Gating it would cost the callout permanently rather than late**,
#:    because `CALLOUT_OBSERVABILITY_GRACE_S == CALLOUT_MAX_AGE_S`. A kind
#:    that would merely be spoken late has no claim on an exemption: the
#:    gate's skip-without-consuming is already the right answer for it.
#:
#: Either property alone admits something that should stay gated --
#: `CONTACT_RANGE_CROSSED` satisfies (2) and fails (1).
#:
#: **The exemption is per-transition, not per-kind, and property (1) is
#: what makes it so.** A
#: kind is not one line; `CONTACT_ENGAGEMENT_CHANGED` renders two opposite
#: ones (`belief.speech`), and only one of them is a threat cue the pilot
#: needs in order to evade:
#:
#: - `engaged is True` -> *"Danger, ..."*. Passes (1) and (2). Exempt.
#: - `engaged is False` -> *"Safe from ..."*. Passes (2) and **fails (1)**
#:   -- nothing is evaded by hearing it, and its silence costs the pilot
#:   the chance to *stop* evading, which is a comfort rather than a cue.
#:   Admitted on (2) alone, which this bar explicitly forbids. **Gated.**
#:
#: So a candidate new member must name *which transition* it is claiming
#: the exemption for, and clear both properties for that transition --
#: adding a kind here without a matching condition at the gate exempts
#: every line it can render. The leaving call defers like everything else
#: and is retired by `CALLOUT_MAX_AGE_S` if the bearing never returns. A
#: pilot who heard "Danger" is owed the "Safe from" that closes it, but
#: only once mission memory can source it from a remembered threat
#: position rather than a live percept (`[[BL-B45]]`, gated on `[[BL-8]]`).
_OBSERVABILITY_EXEMPT_KINDS: Final[frozenset[EventKind]] = frozenset(
    {CONTACT_ENGAGEMENT_CHANGED}
)

#: Report kinds that only ever
#: speak for a *watched* contact (`belief.attention.effective_attention` in
#: `("watch", "priority")`), gated here at the speech layer rather than at
#: emission: the underlying event fires and is logged for every contact
#: regardless (see `belief.events`'s own docstring for `CONTACT_MOTION_
#: CHANGED`), and whether it is ever *spoken* depends on attention at the
#: moment `tick` considers it -- so a contact watched after its event fired
#: still gets the callout. Filtered by group membership (below), but
#: **never folded into the group's own line** (see module docstring's
#: "Group disclosure speaks for its members") --
#: these kinds render through `_contact_report_text`'s `event_clause`/`lead`
#: affixes (`belief.speech`), which `render_group_report`/`render_group_
#: disclosure` have no concept of, so folding one into a group's own line
#: would silently drop the very fact the event exists to report.
#:
#: **One line per group, still one member's wording.** `tick` suppresses
#: these kinds for every
#: member of a group but one, exactly as it already does for `CONTACT_
#: DETECTED`/`CONTACT_REACQUIRED` -- but the surviving line is the *leading
#: member's*, affix and all, not a group-level "the group is moving". That
#: is the no-folding half of the paragraph above, which the suppression
#: leaves intact: there is no group-level rendering of these kinds to fold
#: into, and inventing one would drop the affix, which is the fact the
#: event exists to report. The suppression fixes the cardinality (N lines
#: about one group becomes **at most one**); the wording still names one
#: member. Which member is decided by `belief.speech.may_be_callout_keeper`
#: -- always one whose own effective attention passes the gate above, or the
#: group's whole set of these kinds would be silenced by a keeper this
#: filter then refuses to speak for.
#:
#: **"At most one", not "one", and the gap is a known limitation**
#: (`[[BL-B41]]`). The keeper is elected **per contact**,
#: while the thing being suppressed is **per event** -- so when every member
#: is watched and eligible but the keeper happens to have no event of this
#: kind *this tick*, the peers are already `_consumed` and that kind's
#: information is lost for the group. Reproduced: three cohering watched
#: members, motion events on the two non-keepers, nothing about movement
#: spoken across three ticks. **Eligibility cannot close this** -- a
#: `(store, contact)` predicate cannot express a per-event question; the
#: real answer is a per-event election.
#:
#: Bounded, and narrower than either failure it replaced: `CONTACT_RANGE_
#: CROSSED` self-corrects when the keeper crosses the same kilometre mark a
#: poll later, and where envelopes exist the widest-envelope member -- the
#: most dangerous, and the one most likely to emit `CONTACT_ENGAGEMENT_
#: CHANGED` -- is always the keeper, so engagement is largely
#: self-protecting.
_WATCHED_ONLY_KINDS: Final[frozenset[EventKind]] = frozenset(
    {CONTACT_MOTION_CHANGED, CONTACT_RANGE_CROSSED, CONTACT_ENGAGEMENT_CHANGED}
)

#: Suppresses **all** watched-only speech about one contact, across kinds --
#: `belief.events.EVENT_COOLDOWN_S`'s sibling but a different mechanism
#: (`EVENT_COOLDOWN_S` and `CLASSIFICATION_CONTRADICTION_LOCKOUT_S` gate
#: emission; this gates speech). A watched-only event that loses to this gate is added to
#: `_consumed` and left unacknowledged -- **lost, not deferred**, the same
#: cost `CALLOUT_MAX_AGE_S` expiry already accepts for every other kind.
#: Uncalibrated placeholder, same debt class as `SPEECH_RATE_WPS` below.
WATCH_REPORT_MIN_GAP_S: Final[float] = 8.0

#: Shorter than both `EVENT_COOLDOWN_S` (15, `belief/events.py`) and
#: `SCAN_CYCLE_PERIOD_S` (16, `perception/gaze.py`) -- so an expired
#: candidate about something still present is regenerated by the next scan
#: cycle rather than lost for good. Expiring is not losing: an expired
#: candidate is added to `_consumed` and left unacknowledged (see
#: `CalloutScheduler.tick`), so a future brain's `poll_events` still sees
#: the original event.
CALLOUT_MAX_AGE_S: Final[float] = 10.0

#: A breath between lines, and slack absorbing a small under-estimate in
#: `estimate_speech_duration_s` -- see that function's own docstring.
INTER_UTTERANCE_GAP_S: Final[float] = tuning.real(
    "belief.callouts.INTER_UTTERANCE_GAP_S", 0.75, lo=0.1, hi=5.0, status="judgement"
)

#: **Uncalibrated -- needs a live sortie.** ~150 words per minute, the
#: scheduler's fallback guess when no playback-ended events arrive
#: (`belief.playback_tracker`), and the base of each line's event timeout.
#: Isolated here, same "mechanism and calibration never share a commit"
#: posture as `perception/optics.py`'s own provenance comments, so retuning
#: it later never touches `estimate_speech_duration_s`'s mechanism.
SPEECH_RATE_WPS: Final[float] = tuning.real(
    "belief.callouts.SPEECH_RATE_WPS", 2.5, lo=0.5, hi=8.0, status="uncalibrated"
)

#: **Uncalibrated -- needs a live sortie.** Per-line synthesis/transport
#: overhead, roughly the measured `say` latency -- see `SPEECH_RATE_WPS`'s own note
#: on why this is isolated as its own constant rather than folded into the
#: words-per-second term.
MIN_UTTERANCE_S: Final[float] = 0.6

#: The 30-degree clock bucket `belief.association_over_time` already treats
#: as one bucket -- two reports whose clock positions are this close read as
#: "the same direction" to a listener. See `group_facts`'s docstring.
CALLOUT_GROUP_CLOCK_SPAN_HOURS: Final[int] = 1

#: A chaining cap `perception/clustering.py` deliberately still lacks
#: (single-link clustering there has no bound on total chain span) -- cheap
#: to have here because a `(unit type word, range word)` bucket is tiny.
CALLOUT_GROUP_MAX_SPAN_HOURS: Final[int] = 2

#: The one line `docs/concept/threat-levels.md` will eventually replace.
#: Every candidate but `CONTACT_FIRING_SEEN` gets this band, so this key
#: does not discriminate between them -- it exists so `callout_priority`'s
#: tuple shape does not have to change when it does.
_DEFAULT_THREAT_BAND: Final[int] = 0

#: `callout_priority` cannot derive a `CONTACT_FIRING_SEEN`
#: candidate's urgency from `_DEFAULT_THREAT_BAND` the way it (eventually)
#: will for a classification-derived band, because a `PRESENCE`-only
#: contact (which a firing-bypass admission always is, detection-only,
#: `visibility.py`'s tier clamp) matches no `belief.threat.envelope_for`
#: envelope at all -- it would fall to whatever the *lowest*-urgency band
#: is, burying the single most urgent thing in the scene. So these two
#: bands are **independent of the classification-derived band entirely**,
#: not a reuse of it, assigned by `event.kind`/`event.targets_ownship`
#: rather than by anything `envelope_for` could ever answer about a
#: presence-only contact. Lower sorts first (`callout_priority`'s own
#: "ascending... lowest tuple is the best candidate"), so both are
#: negative -- strictly more urgent than `_DEFAULT_THREAT_BAND`'s `0`,
#: which every other kind uses. `_FIRING_TARGETS_OWNSHIP_
#: THREAT_BAND` is the more urgent of the two: *"taking fire"* is a
#: direct, personal threat; *"something firing... far"* is situational
#: awareness about a threat to someone or something else.
_FIRING_THREAT_BAND: Final[int] = -1
_FIRING_TARGETS_OWNSHIP_THREAT_BAND: Final[int] = -2

#: The *"Danger, ..."* line (`CONTACT_ENGAGEMENT_CHANGED` entering) preempts
#: a deliberate look and its report (`[[BL-B186]]`, user: danger first, no
#: "looking"), so it sorts ahead of `_DEFAULT_THREAT_BAND`, level with a
#: firing report about someone else.
_DANGER_THREAT_BAND: Final[int] = -1

#: A finished deliberate look's report sorts right after the threat bands
#: and ahead of every ordinary candidate: it is what the "looking" line
#: promised (`[[BL-B186]]`). `-4` outranks `"priority"` attention (`-3`).
_LOOK_REPORT_PRIORITY: Final[tuple[int, int, float, float]] = (
    _DEFAULT_THREAT_BAND,
    -4,
    0.0,
    0.0,
)

#: `belief.attention._ATTENTION_RANK`'s ordering, restated here rather than
#: imported -- that name is module-private to `attention.py` (its own
#: docstring: "the one place that ordering is encoded"), and no other
#: module imports it. `callout_priority` needs the same ordering as a
#: ranking key, not as the source of truth for what "higher" means, so a
#: small local restatement (checked against `attention.py`'s table at
#: authorship) is preferable to widening that module's public surface for
#: one caller.
_ATTENTION_PRIORITY_RANK: Final[dict[str, int]] = {
    "ignore": 0,
    "normal": 1,
    "watch": 2,
    "priority": 3,
}


def estimate_speech_duration_s(text: str) -> float:
    """A pure function of `text` alone -- the fallback when no
    playback-ended events arrive (module docstring). `SPEECH_RATE_WPS`/
    `MIN_UTTERANCE_S` are both uncalibrated placeholders (their own
    docstrings say so)."""
    word_count = len(text.split())
    return MIN_UTTERANCE_S + word_count / SPEECH_RATE_WPS


def callout_priority(
    facts: dict[str, object], event: Event, now_sim: float
) -> tuple[int, int, float, float]:
    """`(threat_band, -attention_rank, range_m, -event.t_sim)` -- ascending
    sort order, so the *lowest* tuple is the best candidate. See module
    docstring's "Priority" section for why each surviving key is here:
    `threat_band` is `_DEFAULT_THREAT_BAND` for every kind except
    `CONTACT_FIRING_SEEN` (a disposable placeholder for everything else,
    not a real assessment); `-attention_rank` ranks priority > watch >
    normal > ignore; `range_m` is nearer-first (what goes stale fastest);
    `-event.t_sim` is newer-first (what makes "backlogged" impossible by
    construction -- combined with `CALLOUT_MAX_AGE_S` expiry, an old
    candidate starving is the intended outcome, not a bug).

    **`CONTACT_FIRING_SEEN` gets its own `threat_band`, independently of
    classification** (`_FIRING_THREAT_BAND`/
    `_FIRING_TARGETS_OWNSHIP_THREAT_BAND`'s own docstring has the full
    reasoning for why this cannot be derived from
    `belief.threat.envelope_for`). This is the one kind-specific branch in
    this function; every other kind gets the flat
    `_DEFAULT_THREAT_BAND` placeholder.

    `range_m` falls back to `math.inf` (sorts last, never first) when no
    `EnrichmentContext` was supplied -- `facts["relative_now"]` is then
    absent entirely, the module's own absent-not-null convention, and
    there is no proximity signal to rank on."""
    attention = facts.get("attention")
    default_rank = _ATTENTION_PRIORITY_RANK["normal"]
    rank = (
        _ATTENTION_PRIORITY_RANK.get(attention, default_rank)
        if isinstance(attention, str)
        else default_rank
    )
    relative_now = facts.get("relative_now")
    if isinstance(relative_now, dict):
        range_m = relative_now["range_m"]
        assert isinstance(range_m, float)
    else:
        range_m = math.inf
    threat_band = _DEFAULT_THREAT_BAND
    if event.kind == CONTACT_FIRING_SEEN:
        threat_band = (
            _FIRING_TARGETS_OWNSHIP_THREAT_BAND
            if event.targets_ownship
            else _FIRING_THREAT_BAND
        )
    elif event.kind == CONTACT_ENGAGEMENT_CHANGED and event.engaged is True:
        threat_band = _DANGER_THREAT_BAND
    return (threat_band, -rank, range_m, -event.t_sim)


def group_priority(
    member_facts: Sequence[dict[str, object]], now_sim: float
) -> tuple[int, int, float, float]:
    """`callout_priority`'s group-level analogue -- same tuple shape, so a `Group`
    candidate and an `Event` candidate sort in one shared list. `-attention_
    rank` uses the *highest* rank among `member_facts` -- any one watched/
    prioritised member elevates the whole group's line (user's rule). `range_m`
    is the nearest member's, the same convention `render_group_disclosure`/
    `render_group_report` both already use. `-now_sim` stands in for
    `-event.t_sim`: a group candidate has no event and no age -- it is read
    fresh from `Group.last_spoken_signature` every tick (`belief.groups`'
    module docstring: groups need no expiry and no `_consumed` bookkeeping)
    -- so "now" is the only honest recency value, and every group candidate
    this tick ties on it, which is fine: ties only matter for stable
    ordering, not for staleness."""
    default_rank = _ATTENTION_PRIORITY_RANK["normal"]
    best_rank = default_rank
    nearest_range_m = math.inf
    for facts in member_facts:
        attention = facts.get("attention")
        rank = (
            _ATTENTION_PRIORITY_RANK.get(attention, default_rank)
            if isinstance(attention, str)
            else default_rank
        )
        best_rank = max(best_rank, rank)
        relative_now = facts.get("relative_now")
        if isinstance(relative_now, dict):
            range_m = relative_now["range_m"]
            assert isinstance(range_m, float)
            nearest_range_m = min(nearest_range_m, range_m)
    return (_DEFAULT_THREAT_BAND, -best_rank, nearest_range_m, -now_sim)


def report_priority(facts: dict[str, object]) -> tuple[int, int, float]:
    """`callout_priority`'s facts-only sibling, for ordering a report's
    groups: `(threat_band, -attention_rank,
    range_m)` -- the same first three keys, `-event.t_sim` dropped since a
    report has no event and "what is newest" has no meaning for a query of
    current belief. Ascending sort order, so the lowest tuple sorts first,
    same convention as `callout_priority`."""
    attention = facts.get("attention")
    default_rank = _ATTENTION_PRIORITY_RANK["normal"]
    rank = (
        _ATTENTION_PRIORITY_RANK.get(attention, default_rank)
        if isinstance(attention, str)
        else default_rank
    )
    relative_now = facts.get("relative_now")
    if isinstance(relative_now, dict):
        range_m = relative_now["range_m"]
        assert isinstance(range_m, float)
    else:
        range_m = math.inf
    return (_DEFAULT_THREAT_BAND, -rank, range_m)


def _clock_diff(a: int, b: int) -> int:
    """Circular distance between two 1-12 clock positions, e.g.
    `_clock_diff(12, 1) == 1`, `_clock_diff(3, 9) == 6`."""
    diff = abs(a - b) % 12
    return min(diff, 12 - diff)


_ChainItem = TypeVar("_ChainItem")

#: `CalloutScheduler.tick`'s one shared candidate type -- an `Event` (an
#: ungrouped contact's own lifecycle/classification candidate) or a
#: `belief.groups.Group` (a persisted associative belief's own disclosure
#: candidate). Scored into one list via `callout_priority`/
#: `group_priority`'s identically-shaped tuples; `isinstance(candidate,
#: Group)` at speak-time picks which render path applies.
_Candidate = Event | Group


def _is_danger(event: Event) -> bool:
    """The "Danger" cue: ownship entering a threat's (near) envelope."""
    return event.kind == CONTACT_ENGAGEMENT_CHANGED and event.engaged is True


class _LookReport:
    """The finished deliberate look's report, as a scored candidate."""


#: Kinds a deliberate look holds back for the contacts it covers -- every
#: kind but the two threat cues, which preempt it (`[[BL-B186]]`).
_LOOK_PASS_KINDS: Final[frozenset[EventKind]] = frozenset(
    {CONTACT_ENGAGEMENT_CHANGED, CONTACT_FIRING_SEEN}
)

#: The first-report kinds: an ungrouped contact's report goes through a
#: deliberate look rather than straight out (`[[BL-B186]]`).
_FIRST_REPORT_KINDS: Final[frozenset[EventKind]] = frozenset(
    {CONTACT_DETECTED, CONTACT_REACQUIRED}
)


def _chain_by_clock(
    members: list[tuple[_ChainItem, int]],
) -> list[list[_ChainItem]]:
    """Single-link chaining of same-`(unit type word, range word)` members
    by clock position, capped at `CALLOUT_GROUP_MAX_SPAN_HOURS` total span
    (see module docstring's `group_facts` note). `members` is
    `(item, clock_position)` pairs already known to share a bucket --
    generic over `_ChainItem`, since this function never reads anything
    item-specific. `group_facts` is its only caller.

    Clock positions are circular (12 and 1 are adjacent), so this first
    finds the widest gap in the *sorted-by-value* set of distinct clock
    positions present and treats that gap as the cut point -- the same
    trick as reading a circular arrangement as a line, cut at its longest
    empty stretch. Members are then walked in that order, starting a new
    group whenever the next member is either more than
    `CALLOUT_GROUP_CLOCK_SPAN_HOURS` from the previous member or would push
    the running group's total span past `CALLOUT_GROUP_MAX_SPAN_HOURS`."""
    if not members:
        return []
    distinct_clocks = sorted({clock for _, clock in members})
    if len(distinct_clocks) == 1:
        order = distinct_clocks
    else:
        widest_gap = -1
        cut_index = 0
        for i in range(len(distinct_clocks)):
            next_clock = distinct_clocks[(i + 1) % len(distinct_clocks)]
            gap = (next_clock - distinct_clocks[i]) % 12
            if gap > widest_gap:
                widest_gap = gap
                cut_index = i
        order = distinct_clocks[cut_index + 1 :] + distinct_clocks[: cut_index + 1]

    by_clock: dict[int, list[_ChainItem]] = {}
    for item, clock in members:
        by_clock.setdefault(clock, []).append(item)

    groups: list[list[_ChainItem]] = []
    current: list[_ChainItem] = []
    current_start_clock: int | None = None
    prev_clock: int | None = None
    for clock in order:
        for item in by_clock[clock]:
            if not current or prev_clock is None or current_start_clock is None:
                current = [item]
                current_start_clock = clock
                prev_clock = clock
                continue
            gap_from_prev = _clock_diff(prev_clock, clock)
            span_from_start = _clock_diff(current_start_clock, clock)
            if (
                gap_from_prev <= CALLOUT_GROUP_CLOCK_SPAN_HOURS
                and span_from_start <= CALLOUT_GROUP_MAX_SPAN_HOURS
            ):
                current.append(item)
                prev_clock = clock
            else:
                groups.append(current)
                current = [item]
                current_start_clock = clock
                prev_clock = clock
    if current:
        groups.append(current)
    return groups


def group_facts(
    facts_list: list[dict[str, object]],
) -> list[list[dict[str, object]]]:
    """The bucket+chain merge rule, over `belief.tools.describe_contact`
    facts only. `crew_console.CrewConsole._handle_report`'s own residual
    bucketing of contacts with no `Group` (a report already holds a facts
    list) is this function's sole caller.

    A facts dict with no `relative_now` (no `EnrichmentContext` supplied,
    or -- for a report's own pre-filtered list -- unreachable in practice
    since the caller has already dropped those) is always a singleton
    group; grouping degrades to "no grouping" rather than guessing.

    Bucketed on the same reporting-word key `_format_range_km`/
    `_unit_type_display` would render, so a report's own spoken words are
    exactly what decides whether two contacts sound the same -- see module
    docstring's "`group_facts`/`render_group_report` are report-space
    bucketing" note."""
    singles: list[list[dict[str, object]]] = []
    bucketed: dict[tuple[str, str], list[tuple[dict[str, object], int]]] = {}

    for facts in facts_list:
        relative_now = facts.get("relative_now")
        if not isinstance(relative_now, dict):
            singles.append([facts])
            continue
        classification = facts["classification"]
        assert isinstance(classification, dict)
        unit_word = _unit_type_display(
            classification.get("value"), classification.get("level")
        )
        range_word = _format_range_km(relative_now["range_m"])
        clock = relative_now["clock_position"]
        assert isinstance(clock, int)
        bucketed.setdefault((unit_word, range_word), []).append((facts, clock))

    groups: list[list[dict[str, object]]] = list(singles)
    for members in bucketed.values():
        groups.extend(_chain_by_clock(members))
    return groups


def _is_merge_echo_of_earlier_contact(
    contact: Contact, store: ContactStore, now_sim: float
) -> bool:
    """Whether `contact` is a merge echo of some strictly-earlier-founded,
    not-`lost`, plausibly-same contact already in `store` -- the one
    condition shared, character for character, by `_render_event`'s own
    `CONTACT_DETECTED` suppression branch and
    `CalloutScheduler._already_reported_member_ids`'s branch 2. Factored
    out here so the two call sites can never drift apart silently: `_render_event`
    asks this of its own candidate event's contact; `_already_reported_
    member_ids` asks it of a member reached by iterating a group's
    membership with no event in hand -- both questions are "does an
    earlier, live, plausibly-same contact already account for this one,"
    answered the same way regardless of which caller is asking.

    A pair the store has already told apart (`ContactStore.record_believed_distinct`, an
    expected-area check's own "different" verdict) is excluded here --
    `is_believed_distinct` is checked first, so that verdict is never
    silently reversed by this suppression on some later poll."""
    return any(
        other.id != contact.id
        and other.first_seen_sim < contact.first_seen_sim
        and certainty_of(other, now_sim) != "lost"
        and not store.is_believed_distinct(contact.id, other.id)
        and contacts_plausibly_same(contact, other, now_sim)
        for other in store.contacts
    )


@dataclass
class CalloutScheduler:
    """Owns speech-time occupancy for one `CrewConsole` -- see module
    docstring. Held as one more `CrewConsole` field; `drain_events`
    delegates to `tick`, `_print` calls `note_urgent` on the
    `bypass_gate=True` path.

    `busy_until_sim` reads `playback` while it is live, otherwise the
    estimate every method below writes (module docstring). Writing it sets
    the estimate."""

    _estimate_busy_until_sim: float = field(default=0.0, repr=False)
    #: Real playback-ended events -- `belief.playback_tracker`; `CrewConsole.
    #: _print` registers lines and `drain_speech_results` feeds it.
    playback: PlaybackTracker = field(
        default_factory=lambda: PlaybackTracker(gap_s=INTER_UTTERANCE_GAP_S),
        repr=False,
    )
    _consumed: set[str] = field(default_factory=set, repr=False)
    #: Per-contact sim time a watched-only kind (`_WATCHED_
    #: ONLY_KINDS`) was last actually spoken, keyed by `contact_id`, read
    #: against `WATCH_REPORT_MIN_GAP_S` in `tick` below. Absent-not-null:
    #: no entry means "never spoken yet."
    _last_spoken_sim: dict[str, float] = field(default_factory=dict, repr=False)
    #: The IFF verdict last told for each reported group (by group id) or
    #: lone contact (by contact id) -- `None` when it was reported with no
    #: verdict. A later different verdict is told once as an update; one
    #: that is lost is not announced.
    _told_iff: dict[str, tuple[str, str] | None] = field(
        default_factory=dict, repr=False
    )
    #: For each group (by group id) or lone contact the pilot set a side
    #: for, the `(pilot side, contrary cue)` last told as a "check
    #: identification" line -- told once per pair.
    _told_contradiction: dict[str, tuple[str, str]] = field(
        default_factory=dict, repr=False
    )
    #: Per-contact rendered-signature gating for `CONTACT_DETECTED`/`CONTACT_REACQUIRED`
    #: (see `_render_event`'s singleton branch): the exact text `render_
    #: contact_report` last actually produced for this contact, keyed by
    #: `contact_id`. A candidate whose freshly rendered text is
    #: byte-identical to this is suppressed -- a hold on a lockout-armed
    #: classification, or a re-detection at the same rounded range/clock,
    #: both read as "unchanged" under this check, since both produce the
    #: same rendered text. Absent-not-null: no entry means "never spoken
    #: yet," never `None`. A grouped contact's own `CONTACT_DETECTED`/
    #: `CONTACT_REACQUIRED` never reaches this check at all -- it only ever
    #: sees an ungrouped contact.
    _last_spoken_signature: dict[str, str] = field(default_factory=dict, repr=False)
    #: The subject of the last line `tick` actually
    #: returned non-empty, for `CrewConsole.drain_events` to pass to
    #: `_print` as `mentions`. Set at every `tick` return (`None` when
    #: nothing was spoken), not left stale from a previous call -- a
    #: caller that only reads this after a non-empty `tick()` result would
    #: still be correct, but setting it unconditionally means there is
    #: nothing to get wrong by reading it after an empty one too.
    last_spoken_mention: Mention | None = field(default=None, repr=False)
    #: The open deliberate look (`belief.mapping_look`, `[[BL-B186]]`), from
    #: its "looking" line to its report; `None` when none is open.
    _look: MappingLook | None = field(default=None, repr=False)
    #: When the last look closed. A first report that waited while it ran
    #: ages from here, so the look itself never expires it.
    _look_closed_sim: float | None = field(default=None, repr=False)

    def look_contact_ids(self, store: ContactStore, now_sim: float) -> frozenset[str]:
        """The contacts the open deliberate look covers -- what the optics
        stay on (`belief.optic_policy.decide`'s `deliberate_look_ids`).
        Empty when no look is open."""
        if self._look is None:
            return frozenset()
        return covered_contact_ids(store, self._look, now_sim)

    @property
    def busy_until_sim(self) -> float:
        if self.playback.live:
            return self.playback.busy_until_sim
        return self._estimate_busy_until_sim

    @busy_until_sim.setter
    def busy_until_sim(self, value: float) -> None:
        self._estimate_busy_until_sim = value

    def note_urgent(self, now_sim: float, text: str) -> None:
        """An urgent (`bypass_gate=True`) line just went out through a path
        this scheduler never chose -- `!inject-urgent`'s test harness, the
        only source of an `UrgentCall` today. `AudioPlaybackSender.
        interrupt` clears the routine queue and kills any in-flight
        playback on the real audio path, so this scheduler must reset its
        own occupancy to the urgent line's own duration rather than
        continuing to believe a routine line the audio layer has already
        destroyed is still playing."""
        self.busy_until_sim = now_sim + estimate_speech_duration_s(text)

    def note_reply(self, now_sim: float, text: str) -> None:
        """A reply (a command readback or a report, anything spoken from
        `CrewConsole._print`'s non-urgent path) just claimed the channel.
        Every reply is budgeted, so a routine callout never queues
        immediately behind one instead of waiting for it to finish. Reports
        are what makes this audible (a report can be several groups long),
        but it holds for every reply, not only reports.

        **Extends, never preempts** (`max`, not assignment) -- a reply is
        an answer, not an alarm; clobbering an in-flight callout's own
        budget to answer "report" would throw away a detection the pilot
        has not heard yet to save a couple of seconds, and `max()` also
        means a reply issued while a callout is still playing does not
        shorten that callout's own budget. Contrast `note_urgent` above,
        which *resets* rather than extends -- that path exists only because
        `AudioPlaybackSender.interrupt` has genuinely destroyed whatever was
        in flight, which a reply never does."""
        self.busy_until_sim = max(
            self._estimate_busy_until_sim,
            now_sim + estimate_speech_duration_s(text) + INTER_UTTERANCE_GAP_S,
        )

    def _already_reported_member_ids(
        self, store: ContactStore, member_contact_ids: frozenset[str], now_sim: float
    ) -> frozenset[str]:
        """Which of a group's current `member_contact_ids` already had
        their own content reach the pilot, for `render_group_disclosure`'s
        `already_reported_contact_ids` gate -- computed here, not stored
        on `Contact` or `Group`, because the fact being asked is "what has
        this scheduler actually said," which only this scheduler's own
        `_last_spoken_signature` plus the store's contact graph can answer.

        A member counts as already reported two ways:

        1. **Its own `CONTACT_DETECTED`/`CONTACT_REACQUIRED` was actually
           spoken** -- `contact_id in self._last_spoken_signature`, the
           same dict `_render_event`'s singleton gate already reads.
        2. **It was itself merge-echo-suppressed** (module docstring's
           "Merge-echo `CONTACT_DETECTED` suppression") -- via the shared
           `_is_merge_echo_of_earlier_contact`, the same predicate
           `_render_event`'s `CONTACT_DETECTED` branch evaluates to decide
           whether to suppress that announcement in the first place, so
           the two can never drift apart silently. Per that predicate's
           own condition, this does not additionally require the earlier,
           plausibly-same contact to itself appear in
           `_last_spoken_signature` -- a contact that is not `lost` and
           strictly earlier-founded is, by the same reasoning the
           suppression itself relies on, the contact whose continuity the
           newer one is an echo of, not a second unreported thing."""
        reported: set[str] = set()
        for contact_id in member_contact_ids:
            contact = store.contact(contact_id)
            if contact is None:
                continue
            if contact_id in self._last_spoken_signature:
                reported.add(contact_id)
                continue
            if _is_merge_echo_of_earlier_contact(contact, store, now_sim):
                reported.add(contact_id)
        return frozenset(reported)

    def _render_event(
        self,
        store: ContactStore,
        event: Event,
        now_sim: float,
        enrichment: EnrichmentContext | None,
    ) -> str | None:
        """Renders one event candidate and acknowledges it. Returns `None`
        without acknowledging anything if its contact has vanished since
        scoring -- the caller then consumes this candidate's id and tries
        the next one.

        Takes a single `Event`, never a list -- a group is a real
        `belief.groups.Group` candidate with its own render path (see
        `tick` below)."""
        if event.kind in _FIRST_REPORT_KINDS and self._first_report_suppressed(
            store, event, now_sim, enrichment
        ):
            return None
        speech = route_event(store, event, now_sim, enrichment)
        if speech is None:
            return None
        if event.kind in _FIRST_REPORT_KINDS:
            self._last_spoken_signature[event.contact_id] = speech.text
        return speech.text

    def _first_report_suppressed(
        self,
        store: ContactStore,
        event: Event,
        now_sim: float,
        enrichment: EnrichmentContext | None,
    ) -> bool:
        """Whether a `CONTACT_DETECTED`/`CONTACT_REACQUIRED` says nothing
        new: its contact vanished, its report would repeat the last one
        word for word, or it is a merge echo of an earlier contact."""
        if event.kind in (CONTACT_DETECTED, CONTACT_REACQUIRED):
            # Suppress a scheduled contact-report callout whose rendered text is
            # unchanged from the last one actually spoken for this
            # contact -- computed *before* calling `route_event` (which
            # auto-acknowledges on success), so a suppressed duplicate is
            # left unacknowledged, same "lost, not deferred" treatment
            # `tick` already gives an expired or vanished candidate. Only
            # ever reached for an ungrouped contact -- a grouped one is
            # filtered out of `live` before this is called.
            candidate = render_contact_report(
                store, event.contact_id, now_sim, enrichment
            )
            if candidate is None:
                return True
            if self._last_spoken_signature.get(event.contact_id) == candidate.text:
                return True
        if event.kind == CONTACT_DETECTED:
            # Merge-echo suppression. Scoped to `CONTACT_DETECTED` only, never
            # `CONTACT_REACQUIRED`: that kind only ever fires for a contact
            # id that already existed and had gone `lost`
            # (`belief.events.lifecycle_event_kind`), which is exactly "the
            # same guy is back" and must stay audible regardless of what
            # else is nearby. See module docstring's "Merge-echo
            # CONTACT_DETECTED suppression" section for the full rationale,
            # including why this also silences some genuine splits.
            this_contact = store.contact(event.contact_id)
            # Strictly earlier founding only (see
            # `_is_merge_echo_of_earlier_contact`'s docstring) -- a contact
            # founded in the very same poll is a simultaneous, independent
            # sighting, never a merge echo of an abandoned identity (the
            # mechanism this check exists for always has the abandoned
            # identity surviving from an *earlier* poll). Without this,
            # several genuinely distinct, genuinely simultaneous foundings
            # that are mutually close (a common real scene -- several
            # vehicles entering view in the same scan poll) see each other
            # as live peers and mutually suppress, producing *zero* spoken
            # lines for the whole cluster.
            if this_contact is not None and _is_merge_echo_of_earlier_contact(
                this_contact, store, now_sim
            ):
                return True
        return False

    def _open_look(
        self,
        store: ContactStore,
        candidate: Event | Group,
        now_sim: float,
        enrichment: EnrichmentContext | None,
    ) -> str | None:
        """Opens the deliberate look on a first report and returns its
        "looking" line (`[[BL-B186]]`), or `None` -- consuming the event
        -- when the report would say nothing new."""
        if isinstance(candidate, Group):
            member_ids = sorted(candidate.member_contact_ids)
            nearest = (
                _nearest_member_facts(store, member_ids, now_sim, enrichment)
                if enrichment is not None
                else None
            )
            anchor_id = str(nearest["id"]) if nearest is not None else member_ids[0]
            mention = Mention(kind="group", id=candidate.id, t_sim=now_sim)
        else:
            if self._first_report_suppressed(store, candidate, now_sim, enrichment):
                self._consumed.add(candidate.id)
                return None
            anchor_id = candidate.contact_id
            mention = Mention(kind="contact", id=anchor_id, t_sim=now_sim)
        look = MappingLook(anchor_contact_id=anchor_id, opened_sim=now_sim)
        covered = covered_contact_ids(store, look, now_sim)
        facts_list = [
            result["facts"]
            for contact_id in sorted(covered)
            if (
                result := describe_contact(
                    store, contact_id, now_sim, enrichment=enrichment
                )
            )
            is not None
        ]
        if not facts_list:
            return None
        self._look = look
        self.last_spoken_mention = mention
        return render_looking(facts_list).text

    def _speak_group(
        self,
        store: ContactStore,
        group: Group,
        now_sim: float,
        enrichment: EnrichmentContext | None,
    ) -> str | None:
        """Renders a group's push-path line fresh and records it as spoken,
        or returns `None` when it has nothing to say."""
        already_reported = self._already_reported_member_ids(
            store, group.member_contact_ids, now_sim
        )
        speech = render_group_disclosure(
            store,
            group,
            now_sim,
            enrichment,
            already_reported_contact_ids=already_reported,
        )
        if speech is None:
            return None
        content_signature = speech.content_signature
        assert content_signature is not None
        membership_state = group_membership_state(store, group, now_sim, enrichment)
        # `speech` being non-`None` means at least two members resolved a
        # moment ago, within this one call.
        assert membership_state is not None
        member_contact_ids, leading_contact_id, differentiated = membership_state
        store.mark_group_spoken(
            group.id,
            content_signature,
            now_sim,
            member_contact_ids=member_contact_ids,
            leading_contact_id=leading_contact_id,
            differentiated=differentiated,
        )
        self._told_iff[group.id] = _iff_key(
            enrichment, next(iter(group.member_contact_ids), None)
        )
        # The group itself is the subject, not any one member;
        # `resolve_referent`'s own group-reduction step is what turns this
        # into a single contact id later.
        self.last_spoken_mention = Mention(kind="group", id=group.id, t_sim=now_sim)
        return speech.text

    def _speak_look_report(
        self,
        store: ContactStore,
        covered: frozenset[str],
        now_sim: float,
        enrichment: EnrichmentContext | None,
    ) -> str | None:
        """The whole report a finished look promised: its group's, or the
        lone contact's (`[[BL-B186]]`). Acknowledges the covered contacts'
        first-report, identification and relocation events either way --
        the report (or the group's earlier one) has said them."""
        assert self._look is not None
        anchor_id = self._look.anchor_contact_id
        group = store.group_for_contact(anchor_id)
        text: str | None = None
        if (
            group is not None
            and _group_member_facts(store, group, now_sim, enrichment) is not None
        ):
            text = self._speak_group(store, group, now_sim, enrichment)
        elif anchor_id in covered:
            speech = render_contact_report(store, anchor_id, now_sim, enrichment)
            if speech is not None:
                text = speech.text
                self._last_spoken_signature[anchor_id] = text
                self._told_iff[anchor_id] = _iff_key(enrichment, anchor_id)
                self.last_spoken_mention = Mention(
                    kind="contact", id=anchor_id, t_sim=now_sim
                )
        said_kinds = _FIRST_REPORT_KINDS | {
            CONTACT_CLASSIFICATION_CHANGED,
            CONTACT_RELOCATED,
        }
        for event in store.unacknowledged_events:
            if event.contact_id in covered and event.kind in said_kinds:
                acknowledge_event(store, event.id)
        return text

    def _iff_update(
        self, store: ContactStore, now_sim: float, enrichment: EnrichmentContext | None
    ) -> str | None:
        """The first reported group or lone contact whose IFF verdict now
        differs from the one told, as *"Update, <what> <where> is
        <IFF>."*. Enemy and hostile are one verdict here (user's rule:
        nothing is said on enemy/hostile transitions), and a change to a
        hostile verdict is not said either: it came from firing, and the
        firing report was the announcement (user's rule: *"firing report
        only"*)."""
        if enrichment is None or not self._told_iff:
            return None
        groups = {group.id: group for group in store.groups}
        for key, told in list(self._told_iff.items()):
            group = groups.get(key)
            if group is not None:
                member_ids = sorted(group.member_contact_ids)
            elif store.contact(key) is not None:
                member_ids = [key]
            else:
                continue
            current = _iff_key(enrichment, member_ids[0])
            if current is None or current == told:
                continue
            member_iff = enrichment.iff_facts.get(member_ids[0], {})
            if member_iff.get("pilot_set") is True or member_iff.get("hostile") is True:
                # The pilot's own side: the readback was the announcement;
                # hostile: the firing report was.
                self._told_iff[key] = current
                continue
            nearest = _nearest_member_facts(store, member_ids, now_sim, enrichment)
            speech = render_iff_update(nearest) if nearest is not None else None
            if speech is None:
                continue
            self._told_iff[key] = current
            return self._spoke(speech.text, key, group is not None, now_sim)
        return None

    def _iff_contradiction(
        self, store: ContactStore, now_sim: float, enrichment: EnrichmentContext | None
    ) -> str | None:
        """A pilot-set verdict sticks; Petrovich only says when he sees
        something against it (user's rule): the first
        pilot-set group or contact whose own cues now say otherwise, told
        once as *"Check identification, <what> <where> looks <IFF>."*; the
        pilot's side is unchanged."""
        if enrichment is None:
            return None
        for contact_id, iff in enrichment.iff_facts.items():
            against = iff.get("contradicted_by")
            if iff.get("pilot_set") is not True or not isinstance(against, str):
                continue
            group = store.group_for_contact(contact_id)
            key = group.id if group is not None else contact_id
            told = (str(iff.get("verdict")), against)
            if self._told_contradiction.get(key) == told:
                continue
            member_ids = (
                sorted(group.member_contact_ids) if group is not None else [contact_id]
            )
            nearest = _nearest_member_facts(store, member_ids, now_sim, enrichment)
            speech = (
                render_iff_contradiction(nearest, against)
                if nearest is not None
                else None
            )
            if speech is None:
                continue
            self._told_contradiction[key] = told
            return self._spoke(speech.text, key, group is not None, now_sim)
        return None

    def _spoke(self, text: str, key: str, is_group: bool, now_sim: float) -> str:
        self.busy_until_sim = (
            now_sim + estimate_speech_duration_s(text) + INTER_UTTERANCE_GAP_S
        )
        self.last_spoken_mention = (
            Mention(kind="group", id=key, t_sim=now_sim)
            if is_group
            else Mention(kind="contact", id=key, t_sim=now_sim)
        )
        return text

    def tick(
        self,
        store: ContactStore,
        now_sim: float,
        enrichment: EnrichmentContext | None = None,
        *,
        attack_run_target_contact_id: str | None = None,
        hold_routine: bool = False,
        look_pending_ids: frozenset[str] | None = None,
    ) -> list[str]:
        """Speak at most one thing, chosen fresh from current belief. See
        module docstring for the full algorithm -- two candidate sources (`store.
        unacknowledged_events`, `store.groups`) feeding one shared priority
        sort, no `Event` ever minted for a group's own trigger.

        `attack_run_target_contact_id` narrowly suppresses `_WATCHED_ONLY_KINDS` for that one
        contact id -- see the check inside the main loop below for why.
        `None` (the default, every caller but `CrewConsole.drain_events`)
        is a true no-op: this push-path push method has no other reason
        to know an attack run exists.

        `hold_routine` (`[[BL-B67]]`, silence while the missile flies)
        defers every candidate -- both event-sourced and group disclosure
        -- except the one pass-through kind the run allows through:
        `CONTACT_FIRING_SEEN` with `targets_ownship` ("Taking fire"), the
        only threat that reaches the player while looking through the
        sight (user's rule). `CONTACT_ENGAGEMENT_CHANGED` ("Danger <unit>")
        is deliberately **not** in that set -- user's rule: *"focus is on
        guidance during missile flight. Drop the danger callout."* -- so it
        is held like every other routine kind, not
        exempted a second time the way `_OBSERVABILITY_EXEMPT_KINDS`
        exempts it from the no-omniscience gate above. Held candidates are
        **deferred, not consumed** (skipped without touching `self.
        _consumed`, the same "skip, don't consume" treatment the
        cockpit-mask gate above already gives a candidate that cannot
        speak *yet*), so they are re-evaluated and re-rendered against
        *current* belief the first tick `hold_routine` is `False` again --
        never a stale, pre-rendered line from before the missile launched.
        `False` (the default) is a true no-op -- this module has no other
        reason to know an ATGM run exists.

        **First reports go through a deliberate look** (`[[BL-B186]]`,
        `belief.mapping_look`): a new ungrouped contact's `CONTACT_DETECTED`/
        `CONTACT_REACQUIRED`, or a group with something to report, opens
        the look with *"Contact(s), <clock>, looking"* instead of its
        report. While the look is open its contacts' lines are held (all
        but the threat cues in `_LOOK_PASS_KINDS`), other first reports
        wait their turn, and when it resolves the whole report is spoken
        ahead of every ordinary candidate. `look_pending_ids` is the
        covered contacts the optics are not done with (`belief.
        optic_policy.deliberate_look_pending`); `None` means no optics, and
        a look then resolves on the next call."""
        self.last_spoken_mention = None
        if now_sim < self.busy_until_sim:
            return []
        if not hold_routine:
            update = self._iff_update(
                store, now_sim, enrichment
            ) or self._iff_contradiction(store, now_sim, enrichment)
            if update is not None:
                return [update]

        covered: frozenset[str] = frozenset()
        look_report_ready = False
        if self._look is not None:
            covered = covered_contact_ids(store, self._look, now_sim)
            look_report_ready = look_resolved(
                self._look, covered, look_pending_ids, now_sim
            )

        live: list[Event] = []
        #: Per-tick memo of `group_callout_member_id` -- one lookup per
        #: *group*, not per event, so the suppression below costs O(members)
        #: once rather than O(events x members).
        group_keeper: dict[str, str | None] = {}
        for event in store.unacknowledged_events:
            if event.kind not in _TEMPLATED_KINDS or event.id in self._consumed:
                continue
            if store.callout_held(event.contact_id):
                # The hold check sits before `CALLOUT_MAX_AGE_S` and defers
                # without consuming (`ContactStore.callout_held`'s own
                # docstring). Placed first, ahead of every other gate below: while B
                # is held, nothing about it should speak yet, including
                # the merge-echo suppression further down in `_render_
                # event` -- this is what keeps an echo-kind-held B from
                # being silently, permanently consumed as an echo before
                # the check has had a chance to say "different" (a held
                # echo-kind B is not consumed as an echo). Deferred, not
                # lost: re-evaluated
                # every tick until the check releases it.
                continue
            if event.contact_id in covered and event.kind not in _LOOK_PASS_KINDS:
                # Held by the open deliberate look: its report will say it.
                continue
            if (
                event.kind
                in (
                    CONTACT_DETECTED,
                    CONTACT_REACQUIRED,
                )
                and store.group_for_contact(event.contact_id) is not None
            ):
                # Spoken for by the group's own disclosure line instead --
                # skip without consuming, same "not yet" treatment
                # `_WATCHED_ONLY_KINDS`'s not-watched-yet case gets below.
                continue
            if event.kind in _FIRST_REPORT_KINDS and self._look is not None:
                # Waits for the open look to finish; ages from its end.
                continue
            if event.kind == CONTACT_CLASSIFICATION_CHANGED:
                if store.group_for_contact(event.contact_id) is not None:
                    # `[[BL-B186]]`: a group member identified after the
                    # group's report is not news, and before it the report
                    # will say it.
                    self._consumed.add(event.id)
                    continue
                if event.contact_id not in self._last_spoken_signature:
                    # Not reported yet: its report will say it.
                    continue
            if event.kind in _WATCHED_ONLY_KINDS:
                if event.contact_id == attack_run_target_contact_id:
                    # The gate that stops the struck range countdown (and every
                    # other watched-only kind) from returning about the
                    # contact the alignment channel is already narrating.
                    # Raising the attack-run target to `"priority"`
                    # attention enrols it in `_WATCHED_ONLY_KINDS` by the
                    # same mechanism every other watched contact uses --
                    # without this check it would speak *"getting
                    # closer"* mid-run, the range countdown the attack run
                    # deliberately does not speak (user's rule), back
                    # through the back door. Narrow to this one contact id: routine
                    # reporting about every other contact (including this
                    # one's own group-mates) continues unchanged -- an
                    # attack run must not blind the intercom to a SAM.
                    # `_consumed`, not a bare `continue`: lost, not
                    # deferred, the same treatment `WATCH_REPORT_MIN_
                    # GAP_S` below gives a suppressed watched-only event.
                    self._consumed.add(event.id)
                    continue
                belief_group = store.group_for_contact(event.contact_id)
                if belief_group is not None and not _is_danger(event):
                    # The "Danger" line is per threat (`[[BL-B186]]`): a
                    # group's watched keeper may be a truck beside the gun.
                    if belief_group.id not in group_keeper:
                        group_keeper[belief_group.id] = group_callout_member_id(
                            store, belief_group
                        )
                    keeper_id = group_keeper[belief_group.id]
                    if keeper_id is not None and keeper_id != event.contact_id:
                        # One line for the group, not one per member --
                        # the same rule the `CONTACT_DETECTED`/`CONTACT_
                        # REACQUIRED` branch above already applies to a
                        # grouped contact, extended to the watched-only
                        # kinds. Group members are co-located *by
                        # definition*, so they cross the same
                        # whole-kilometre mark and change motion state in
                        # the same poll; otherwise watching a group turns
                        # one event stream into N, each costing two
                        # `describe_contact` calls per tick (~51 ms of
                        # `describe_position` apiece, cache-missing by
                        # construction for a re-observed contact) and each
                        # re-described every non-busy tick for up to
                        # `CALLOUT_MAX_AGE_S`, because `tick` speaks one
                        # candidate without consuming the losers. Measured
                        # at 8 members: ~820 ms added to one tick against
                        # a 330 ms median poll.
                        #
                        # `_consumed`, not a bare `continue`: **lost, not
                        # deferred**, the same treatment `WATCH_REPORT_
                        # MIN_GAP_S` below gives a suppressed watched-only
                        # event. Deferring would re-offer the peer event
                        # every tick, which is the cost this removes.
                        self._consumed.add(event.id)
                        continue
                result = describe_contact(
                    store, event.contact_id, now_sim, enrichment=enrichment
                )
                if result is None or (
                    not _is_danger(event)
                    and result["facts"].get("attention") not in ("watch", "priority")
                ):
                    # Not watched (yet) -- skip without consuming, so a
                    # contact watched later still gets this callout (see
                    # `_WATCHED_ONLY_KINDS`'s own docstring). The "Danger"
                    # line needs no watch (`[[BL-B186]]`): a close threat is
                    # called whatever the attention.
                    continue
                last_spoken = self._last_spoken_sim.get(event.contact_id)
                if (
                    not _is_danger(event)
                    and last_spoken is not None
                    and now_sim - last_spoken < WATCH_REPORT_MIN_GAP_S
                ):
                    # The routine-line gap; "Danger" is never routine
                    # (`[[BL-B186]]`) and consuming it would lose it.
                    self._consumed.add(event.id)
                    continue
            # A released contact's events age from
            # `max(t_sim, released_sim)`: a
            # contact held, then released, must not have its own
            # original `event.t_sim` (from before the hold started)
            # counted as elapsed age against it the instant it is let go
            # -- the hold itself must never be what expires the
            # candidate. `check_for` reads the check that may have just
            # released this contact (or `None`, the ordinary case);
            # `released_sim` is `None` while a check is still open, which
            # `store.callout_held` above already excluded from reaching
            # this line, so the `is not None` guard here only ever sees
            # an already-released check.
            check = store.check_for(event.contact_id)
            age_anchor_sim = (
                max(event.t_sim, check.released_sim)
                if check is not None and check.released_sim is not None
                else event.t_sim
            )
            if event.kind in _FIRST_REPORT_KINDS and self._look_closed_sim is not None:
                age_anchor_sim = max(age_anchor_sim, self._look_closed_sim)
            if now_sim - age_anchor_sim > CALLOUT_MAX_AGE_S:
                self._consumed.add(event.id)
                continue
            # The no-omniscience invariant applied to every spoken kind:
            # no classification at 6 or 7 o'clock (body azimuths past
            # `_CO_PILOT_MASK.rear_cutoff_deg`'s 130 degrees).
            #
            # **Skipped without consuming -- deferred, not lost.** Unlike
            # `WATCH_REPORT_MIN_GAP_S` above, there is nothing stale about
            # a classification Petrovich simply cannot see *yet*: the
            # contact sliding back inside the mask makes the same line
            # correct, and the `CALLOUT_MAX_AGE_S` check immediately above
            # is what bounds the wait (it retires the candidate on a later
            # tick if the bearing never comes back). Placed *after* that
            # check for exactly that reason -- ahead of it, a permanently
            # astern contact's event would never be consumed at all.
            #
            # **Breadth: this gates every member of `_TEMPLATED_KINDS`**
            # except `CONTACT_ENGAGEMENT_CHANGED`'s *entering* transition
            # (`engaged is True`) -- see `_OBSERVABILITY_EXEMPT_KINDS` for
            # the full reasoning and the bar a further member would have to
            # clear.
            # The gate discriminates on the *contact*, not on the kind, so
            # every templated kind is in scope unless that set says
            # otherwise.
            #
            # For `CONTACT_DETECTED`/`CONTACT_REACQUIRED` this is close to
            # a no-op, because both perception channels already constrain
            # founding: `naked_eye_source` applies the mask itself via
            # `check_visibility`, and `hybrid_source` is confined to
            # `association.FORWARD_HEMISPHERE_HALF_WIDTH_DEG`'s 90 degrees.
            # **Those two 90/130 numbers are not in the same frame** --
            # `FORWARD_HEMISPHERE_HALF_WIDTH_DEG` is measured against
            # ownship's *true heading* (yaw only), while `_CO_PILOT_MASK.
            # rear_cutoff_deg`'s 130 is a *body-relative* azimuth that
            # includes pitch and bank. Dead astern is 180 in both, so a
            # hybrid-founded contact can never be founded dead astern; but
            # in a hard bank a contact inside +/-90 of heading can sit past
            # 130 of body azimuth, so "90 is narrower than 130" is not a
            # frame-matched comparison and this is not *quite* a no-op for
            # those two kinds. The behaviour is right either way -- he
            # genuinely cannot see it. One total gate at the one choke
            # point beats a per-kind list that the next new kind silently
            # fails to join.
            #
            # **The exemption is per-*transition*, not per-kind** (see
            # `_OBSERVABILITY_EXEMPT_KINDS`' bar, whose property (1) is
            # what narrows it).
            # `CONTACT_ENGAGEMENT_CHANGED` renders two opposite lines
            # (`belief.speech`): `engaged=True` is *"Danger, ..."*, the
            # threat cue the pilot needs in order to evade, and
            # `engaged=False` is *"Safe from ..."*, which evades nothing --
            # its silence costs the pilot the chance to *stop* evading,
            # which is a comfort, not a threat cue. So the leaving
            # transition fails property (1) and is gated like everything
            # else, deferred and retired by `CALLOUT_MAX_AGE_S` if the
            # bearing never comes back. Reachable: a watched ZU-23-3
            # identified while visible speaks its danger call, the pilot
            # egresses, the grace window lapses astern, and range then
            # opens past `ENGAGEMENT_LEAVING_HYSTERESIS` -- without the
            # gate, an unprompted classification-and-position line about
            # something the cockpit mask says he cannot see.
            contact = store.contact(event.contact_id)
            exempt = event.kind in _OBSERVABILITY_EXEMPT_KINDS and event.engaged is True
            if (
                not exempt
                and contact is not None
                and not store.callout_observable(contact, now_sim)
            ):
                continue
            if hold_routine and not (
                event.kind == CONTACT_FIRING_SEEN and event.targets_ownship
            ):
                # `[[BL-B67]]`'s in-flight hold -- see `tick`'s own
                # docstring for the pass-through set and why it is exactly
                # this one kind/flag combination. Skipped, not consumed:
                # the candidate is still live next tick, whether that
                # tick holds or not.
                continue
            live.append(event)

        scored: list[
            tuple[tuple[int, int, float, float], _Candidate | _LookReport]
        ] = []
        for event in live:
            result = describe_contact(
                store, event.contact_id, now_sim, enrichment=enrichment
            )
            if result is None:
                self._consumed.add(event.id)
                continue
            scored.append((callout_priority(result["facts"], event, now_sim), event))

        for belief_group in store.groups:
            if hold_routine:
                # `[[BL-B67]]` -- group disclosure has no
                # pass-through member (the one exempt kind, `CONTACT_
                # FIRING_SEEN`/`targets_ownship`, is never a group-level
                # candidate), so every group is held, unconditionally,
                # the same "skip, don't consume" deferral the event loop
                # above gives its own held candidates.
                continue
            # The same no-omniscience gate the event loop above applies,
            # for the one candidate source that mints no `Event` at all and
            # so could never be reached by a gate placed at emission (no
            # *"Group, 5 o'clock, 4 kilometres."* at a 150-degree body
            # azimuth).
            #
            # **Any one member observable is enough**, not all of them: a
            # group straddling the cutoff is a group Petrovich can
            # genuinely see, and the disclosure line renders its position
            # from the nearest member rather than per-member, so requiring
            # every member would silence a visibly-present group for the
            # sake of one straggler behind the doorframe.
            if not any(
                (member := store.contact(member_id)) is not None
                and store.callout_observable(member, now_sim)
                for member_id in belief_group.member_contact_ids
            ):
                continue
            member_facts = _group_member_facts(
                store, belief_group, now_sim, enrichment=enrichment
            )
            if member_facts is None:
                # Fewer than two members currently resolve -- self-corrects
                # on the next `GroupStore.reconcile`, nothing to do here.
                continue
            already_reported = self._already_reported_member_ids(
                store, belief_group.member_contact_ids, now_sim
            )
            speech = render_group_disclosure(
                store,
                belief_group,
                now_sim,
                enrichment,
                already_reported_contact_ids=already_reported,
            )
            if speech is None:
                continue
            # Compared by *content*, not the full rendered line -- a pure
            # range/clock drift must not count as "something changed" (or
            # flying away from an already-fully-reported group re-speaks
            # its entire composition every ~500 m of opening range).
            # `OutgoingSpeech.content_signature` is `None` only
            # for templates that never needed this distinction;
            # `render_group_disclosure` always sets it.
            content_signature = speech.content_signature
            assert content_signature is not None
            if content_signature == belief_group.last_spoken_signature:
                # Nothing changed since this group last spoke -- silent,
                # not a candidate this tick at all. A grown group that
                # words the same (a friendly group's summary carries no
                # count) stays silent too: user's rule, friendly groups
                # get less reporting (`[[BL-B186]]` U4).
                continue
            scored.append((group_priority(member_facts, now_sim), belief_group))

        if look_report_ready and not hold_routine:
            scored.append((_LOOK_REPORT_PRIORITY, _LookReport()))

        if not scored:
            return []

        scored.sort(key=lambda item: item[0])

        for _, candidate in scored:
            text: str | None
            if isinstance(candidate, _LookReport):
                observable = any(
                    (contact := store.contact(contact_id)) is not None
                    and store.callout_observable(contact, now_sim)
                    for contact_id in covered
                )
                # Unobservable at the end (e.g. all astern now): close the
                # look unspoken and leave its events and group unreported,
                # so they come back through the gates when he can see them.
                text = (
                    self._speak_look_report(store, covered, now_sim, enrichment)
                    if observable
                    else None
                )
                self._look = None
                self._look_closed_sim = now_sim
                if text is None:
                    continue
            elif isinstance(candidate, Group) or candidate.kind in _FIRST_REPORT_KINDS:
                if self._look is not None:
                    # Covered by the open look, or waiting for its turn.
                    continue
                text = self._open_look(store, candidate, now_sim, enrichment)
                if text is None:
                    continue
            else:
                text = self._render_event(store, candidate, now_sim, enrichment)
                if text is None:
                    self._consumed.add(candidate.id)
                    continue
                if candidate.kind in _WATCHED_ONLY_KINDS:
                    self._last_spoken_sim[candidate.contact_id] = now_sim
                if (
                    _is_danger(candidate)
                    and candidate.contact_id not in self._last_spoken_signature
                ):
                    # `[[BL-B186]]`: the "Danger" line is this contact's
                    # report -- no "looking" and no second line after it.
                    report = render_contact_report(
                        store, candidate.contact_id, now_sim, enrichment
                    )
                    if report is not None:
                        self._last_spoken_signature[candidate.contact_id] = report.text
                self.last_spoken_mention = Mention(
                    kind="contact", id=candidate.contact_id, t_sim=now_sim
                )
            self.busy_until_sim = (
                now_sim + estimate_speech_duration_s(text) + INTER_UTTERANCE_GAP_S
            )
            return [text]

        return []


def _nearest_member_facts(
    store: ContactStore,
    member_ids: Sequence[str],
    now_sim: float,
    enrichment: EnrichmentContext,
) -> dict[str, object] | None:
    """The facts of the member nearest ownship -- the one a group line's
    clock and range come from."""
    nearest: dict[str, object] | None = None
    nearest_range = math.inf
    for member_id in member_ids:
        result = describe_contact(store, member_id, now_sim, enrichment=enrichment)
        if result is None:
            continue
        relative_now = result["facts"].get("relative_now")
        range_m = (
            relative_now.get("range_m") if isinstance(relative_now, dict) else None
        )
        if isinstance(range_m, float) and range_m < nearest_range:
            nearest, nearest_range = result["facts"], range_m
    return nearest


def _iff_key(
    enrichment: EnrichmentContext | None, contact_id: str | None
) -> tuple[str, str] | None:
    """`(verdict, strength)` for `contact_id` from this poll's IFF facts."""
    if enrichment is None or contact_id is None:
        return None
    iff = enrichment.iff_facts.get(contact_id)
    if iff is None:
        return None
    return (str(iff.get("verdict")), str(iff.get("strength")))
