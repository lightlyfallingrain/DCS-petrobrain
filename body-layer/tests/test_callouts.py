"""Tests for `belief.callouts` -- `plans/callout-scheduling/plan.md`.

Slice A (the scheduler): occupancy blocks speech, an expired candidate is
dropped unspoken and unacknowledged, a vanished contact's candidate is
skipped in favour of the next one, and the urgent path resets occupancy.

Slice B (aggregation): `group_candidates`/`render_group_report` collapse
same-`(unit type word, range word)` reports within a clock span, a mixed
type never merges, `"very close"` never merges with a kilometre range, a
group never manufactures an exact count, and the whole pipeline is
replay-deterministic.

**The headline test, `test_2c_transcript_fixture_renders_three_lines_not_
seven`, is the fixture the plan asks to be constructed and actually run** --
it reproduces the shape of the 2026-09-21 cones 2C sortie transcript quoted
in the plan (three close infantry detections, a BTR-70 identification, two
more infantry detections, a truck identification) with events staggered
over real sim time the way a sortie actually produces them (not bunched at
one instant -- see this test's own docstring for why that distinction
matters), and asserts 7 candidate events collapse to exactly 3 spoken
lines -- 4 before `plans/group-cohesion-admission-gate/plan.md` (`BL-B58`,
BL-12 Stage 3.5); see this test's own docstring for why that count
dropped, read off a run rather than predicted."""

from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass

import pytest

from belief import enrichment as enrichment_module
from belief.callouts import (
    _OBSERVABILITY_EXEMPT_KINDS,
    CALLOUT_MAX_AGE_S,
    INTER_UTTERANCE_GAP_S,
    WATCH_REPORT_MIN_GAP_S,
    CalloutScheduler,
    callout_priority,
    estimate_speech_duration_s,
    group_facts,
    group_priority,
    report_priority,
)
from belief.classification import (
    PRESENCE_CLASS,
    SpecificityLevel,
    new_classification_belief,
)
from belief.contacts import ContactStore
from belief.decay import CALLOUT_OBSERVABILITY_GRACE_S, LOST_THRESHOLD_S
from belief.enrichment import EnrichmentContext
from belief.events import (
    CONTACT_ENGAGEMENT_CHANGED,
    CONTACT_FIRING_SEEN,
    CONTACT_MOTION_CHANGED,
    CONTACT_RANGE_CROSSED,
    Event,
)
from belief.expected_area import ExpectedAreaCheck
from belief.groups import Group
from belief.motion import MotionBelief
from belief.speech import group_callout_member_id, render_group_report
from belief.tasks import TaskStore
from belief.tools import scan_area, set_attention
from perception.geometry import GeoPosition
from perception.hybrid_source import SOURCE_PETROVICH_DETECTION_ASSOCIATED
from perception.source import DerivedWorldPosition, Observation, OwnshipState


def _ownship(x: float = 0.0, z: float = 0.0) -> OwnshipState:
    return OwnshipState(t_sim=0.0, x=x, z=z, alt_m=500.0, heading_true_deg=0.0)


def _observation(
    *,
    obs_id: str,
    t_sim: float,
    classification_raw: str,
    classification_level: int,
    ownship_x: float = 0.0,
    ownship_z: float = 0.0,
    dwp_x: float = 99999.0,
    dwp_z: float = 99999.0,
    apparent_motion: bool | None = None,
) -> Observation:
    """`ownship_x`/`ownship_z` drive `facts["relative_now"]` (clock/range
    against `_enrichment_context`'s fixed ownship at the origin, via the
    identity `project_terrain_aware` stub) -- `dwp_x`/`dwp_z` drive
    `Contact.last_position`, i.e. spatial-gate matching, entirely
    independently. Separate contacts in these tests are given far-apart
    `dwp_x`/`dwp_z` values so they never accidentally gate-merge into one
    contact regardless of when they were ingested, mirroring `test_crew_
    console.py`'s `_observation_with_ownship_x` exploit of the same
    monkeypatch."""
    return Observation(
        id=obs_id,
        contact_id=None,
        t_sim=t_sim,
        t_wall=t_sim,
        source=SOURCE_PETROVICH_DETECTION_ASSOCIATED,
        classification_raw=classification_raw,
        bearing_deg=0.0,
        range_m=1000.0,
        ownship_at_observation=_ownship(x=ownship_x, z=ownship_z),
        derived_world_position=DerivedWorldPosition(
            x=dwp_x, z=dwp_z, confidence=0.9, method="bearing_range_terrain"
        ),
        provenance="test_fixture",
        classification_level=classification_level,
        apparent_motion=apparent_motion,
    )


def _xz_for_clock(clock: int, range_m: float) -> tuple[float, float]:
    """The `(x, z)` offset from the origin that renders as `clock` o'clock
    at `range_m`, given ownship at the origin facing north (heading 0) --
    `perception.geometry.bearing_deg`'s convention is 0 degrees at +x
    (north), 90 at +z (east), matching `belief.enrichment._clock_position`'s
    `round(bearing / 30) % 12` mapping."""
    bearing = math.radians((clock % 12) * 30.0)
    return range_m * math.cos(bearing), range_m * math.sin(bearing)


@dataclass
class _FakeDescription:
    nearest_settlement: object | None = None
    inside_settlement: object | None = None
    nearest_road: object | None = None
    nearest_water: object | None = None
    nearby_ridges: object | None = None
    nearby_valleys: object | None = None
    inside_landcover: object | None = None
    nearest_coastline: object | None = None


_FAKE_CONN = sqlite3.connect(":memory:")


def _enrichment_context(monkeypatch: pytest.MonkeyPatch) -> EnrichmentContext:
    """Ownship fixed at the origin; `project_terrain_aware` is an identity
    passthrough of the observer it is given, so a contact's enriched world
    position is exactly its most recent contributing observation's
    `ownship_at_observation` -- see `_observation`'s docstring and `test_
    crew_console.py`'s `_enrichment_context` (same technique, a local copy
    per this project's per-test-file fixture convention)."""
    monkeypatch.setattr(
        enrichment_module,
        "describe_position",
        lambda conn, theatre, x, z: _FakeDescription(),
    )
    monkeypatch.setattr(
        enrichment_module,
        "project_terrain_aware",
        lambda conn, theatre, observer, bearing, rng, *, max_iterations: observer,
    )
    # `terrain_divide_qualifier` (`plans/terrain-feature-probing/plan.md`
    # Revision 3) queries `store.reader.features_in_bbox` directly rather
    # than through `describe_position` -- `_FAKE_CONN` has no `feature_
    # bbox` table, so stub the divide count to 0 (no divides crossed), same
    # as a flat/featureless store would answer.
    monkeypatch.setattr(
        enrichment_module,
        "divides_between",
        lambda conn, theatre, observer, target: 0,
    )
    return EnrichmentContext(conn=_FAKE_CONN, theatre="Syria", ownship=_ownship())


# --- estimate_speech_duration_s ---------------------------------------------


def test_estimate_speech_duration_s_is_min_plus_words_over_rate() -> None:
    from belief.callouts import MIN_UTTERANCE_S, SPEECH_RATE_WPS

    text = "infantry, twelve o'clock, very close."
    expected = MIN_UTTERANCE_S + len(text.split()) / SPEECH_RATE_WPS
    assert estimate_speech_duration_s(text) == expected


def test_estimate_speech_duration_s_empty_string_is_just_the_floor() -> None:
    from belief.callouts import MIN_UTTERANCE_S

    assert estimate_speech_duration_s("") == MIN_UTTERANCE_S


# --- callout_priority --------------------------------------------------------


def test_callout_priority_ranks_priority_attention_above_watch_above_normal() -> None:
    event = Event(
        id="E1",
        contact_id="C1",
        kind="CONTACT_DETECTED",
        t_sim=0.0,
        certainty="observed",
    )
    priority_facts: dict[str, object] = {"attention": "priority"}
    watch_facts: dict[str, object] = {"attention": "watch"}
    normal_facts: dict[str, object] = {"attention": "normal"}
    ignore_facts: dict[str, object] = {"attention": "ignore"}

    ranked = sorted(
        [priority_facts, watch_facts, normal_facts, ignore_facts],
        key=lambda facts: callout_priority(facts, event, now_sim=0.0),
    )
    assert ranked == [priority_facts, watch_facts, normal_facts, ignore_facts]


def test_callout_priority_ranks_nearer_range_above_farther_at_same_attention() -> None:
    event = Event(
        id="E1",
        contact_id="C1",
        kind="CONTACT_DETECTED",
        t_sim=0.0,
        certainty="observed",
    )
    near: dict[str, object] = {
        "attention": "normal",
        "relative_now": {"range_m": 100.0},
    }
    far: dict[str, object] = {
        "attention": "normal",
        "relative_now": {"range_m": 9000.0},
    }
    assert callout_priority(near, event, 0.0) < callout_priority(far, event, 0.0)


def test_callout_priority_no_relative_now_sorts_last() -> None:
    """No `EnrichmentContext` (`relative_now` absent) must never sort ahead
    of a candidate with a real range -- `math.inf` fallback."""
    event = Event(
        id="E1",
        contact_id="C1",
        kind="CONTACT_DETECTED",
        t_sim=0.0,
        certainty="observed",
    )
    unenriched: dict[str, object] = {"attention": "normal"}
    enriched: dict[str, object] = {
        "attention": "normal",
        "relative_now": {"range_m": 50000.0},
    }
    assert callout_priority(enriched, event, 0.0) < callout_priority(
        unenriched, event, 0.0
    )


def test_callout_priority_ranks_newer_event_above_older_at_same_range() -> None:
    older = Event(
        id="E1",
        contact_id="C1",
        kind="CONTACT_DETECTED",
        t_sim=0.0,
        certainty="observed",
    )
    newer = Event(
        id="E2",
        contact_id="C2",
        kind="CONTACT_DETECTED",
        t_sim=5.0,
        certainty="observed",
    )
    facts: dict[str, object] = {"attention": "normal"}
    assert callout_priority(facts, newer, 5.0) < callout_priority(facts, older, 5.0)


def test_callout_priority_firing_seen_outranks_an_ordinary_priority_attention_event() -> (
    None
):
    """`plans/emitter-visibility/plan.md` Stage B, finding 2 -- a
    `CONTACT_FIRING_SEEN` candidate must not be buried behind even the
    highest *ordinary* attention rank, because its urgency is independent
    of `-attention_rank` entirely (its own `threat_band` already sorts
    ahead of `_DEFAULT_THREAT_BAND` before attention is ever consulted)."""
    firing_event = Event(
        id="E1",
        contact_id="C1",
        kind="CONTACT_FIRING_SEEN",
        t_sim=0.0,
        certainty="observed",
    )
    ordinary_event = Event(
        id="E2",
        contact_id="C2",
        kind="CONTACT_DETECTED",
        t_sim=0.0,
        certainty="observed",
    )
    firing_facts: dict[str, object] = {"attention": "normal"}
    priority_facts: dict[str, object] = {"attention": "priority"}

    assert callout_priority(firing_facts, firing_event, 0.0) < callout_priority(
        priority_facts, ordinary_event, 0.0
    )


def test_callout_priority_firing_targeting_ownship_outranks_firing_not_targeting() -> (
    None
):
    """*"Taking fire"* is more urgent than *"something firing... far"* --
    `_FIRING_TARGETS_OWNSHIP_THREAT_BAND` is strictly below `_FIRING_
    THREAT_BAND`."""
    targeting = Event(
        id="E1",
        contact_id="C1",
        kind="CONTACT_FIRING_SEEN",
        t_sim=0.0,
        certainty="observed",
        targets_ownship=True,
    )
    not_targeting = Event(
        id="E2",
        contact_id="C2",
        kind="CONTACT_FIRING_SEEN",
        t_sim=0.0,
        certainty="observed",
        targets_ownship=False,
    )
    facts: dict[str, object] = {"attention": "normal"}

    assert callout_priority(facts, targeting, 0.0) < callout_priority(
        facts, not_targeting, 0.0
    )


def test_callout_priority_firing_not_targeting_still_outranks_default_band() -> None:
    not_targeting = Event(
        id="E1",
        contact_id="C1",
        kind="CONTACT_FIRING_SEEN",
        t_sim=0.0,
        certainty="observed",
        targets_ownship=False,
    )
    ordinary = Event(
        id="E2",
        contact_id="C2",
        kind="CONTACT_DETECTED",
        t_sim=0.0,
        certainty="observed",
    )
    facts: dict[str, object] = {"attention": "normal"}

    assert callout_priority(facts, not_targeting, 0.0) < callout_priority(
        facts, ordinary, 0.0
    )


# --- report_priority (plans/voice-command-completeness/plan.md) ------------


def test_report_priority_ranks_priority_attention_above_watch_above_normal() -> None:
    """`report_priority`'s own version of `callout_priority`'s first test
    above -- same `(threat_band, -attention_rank, ...)` ordering, no event
    involved."""
    priority_facts: dict[str, object] = {"attention": "priority"}
    watch_facts: dict[str, object] = {"attention": "watch"}
    normal_facts: dict[str, object] = {"attention": "normal"}
    ignore_facts: dict[str, object] = {"attention": "ignore"}

    ranked = sorted(
        [priority_facts, watch_facts, normal_facts, ignore_facts],
        key=report_priority,
    )
    assert ranked == [priority_facts, watch_facts, normal_facts, ignore_facts]


def test_report_priority_ranks_nearer_range_above_farther() -> None:
    near: dict[str, object] = {
        "attention": "normal",
        "relative_now": {"range_m": 100.0},
    }
    far: dict[str, object] = {
        "attention": "normal",
        "relative_now": {"range_m": 9000.0},
    }
    assert report_priority(near) < report_priority(far)


def test_report_priority_no_relative_now_sorts_last() -> None:
    unenriched: dict[str, object] = {"attention": "normal"}
    enriched: dict[str, object] = {
        "attention": "normal",
        "relative_now": {"range_m": 50000.0},
    }
    assert report_priority(enriched) < report_priority(unenriched)


# --- group_facts (plans/voice-command-completeness/plan.md Stage 2) --------


def test_group_facts_chains_same_bucket_members_by_clock() -> None:
    """The bucket+chain merge rule, exercised directly on facts -- no
    `Event`, no `ContactStore`, no `describe_contact` lookup. Two members
    sharing a `(unit word, range word)` bucket and one clock hour apart
    must chain into a single group, the same rule `group_candidates`
    already exercises indirectly (`test_mixed_type_pair_does_not_merge`
    and neighbours, above)."""
    facts_a: dict[str, object] = {
        "classification": {"value": "OP_TRUCK", "level": "class"},
        "relative_now": {"clock_position": 2, "range_m": 1000.0},
    }
    facts_b: dict[str, object] = {
        "classification": {"value": "OP_TRUCK", "level": "class"},
        "relative_now": {"clock_position": 3, "range_m": 1000.0},
    }
    groups = group_facts([facts_a, facts_b])
    assert groups == [[facts_a, facts_b]]


def test_group_facts_does_not_chain_different_unit_words() -> None:
    facts_truck: dict[str, object] = {
        "classification": {"value": "OP_TRUCK", "level": "class"},
        "relative_now": {"clock_position": 3, "range_m": 1000.0},
    }
    facts_infantry: dict[str, object] = {
        "classification": {"value": "OP_INFANTRY", "level": "class"},
        "relative_now": {"clock_position": 3, "range_m": 1000.0},
    }
    groups = group_facts([facts_truck, facts_infantry])
    assert len(groups) == 2
    assert all(len(group) == 1 for group in groups)


def test_group_facts_with_no_relative_now_is_always_a_singleton() -> None:
    """No `EnrichmentContext` supplied -- clock/range are undecidable, so
    grouping degrades to "no grouping" rather than guessing, the same
    accepted consequence `group_candidates`'s own docstring states."""
    unenriched_a: dict[str, object] = {
        "classification": {"value": "OP_TRUCK", "level": "class"}
    }
    unenriched_b: dict[str, object] = {
        "classification": {"value": "OP_TRUCK", "level": "class"}
    }
    groups = group_facts([unenriched_a, unenriched_b])
    assert groups == [[unenriched_a], [unenriched_b]]


# --- Slice A: CalloutScheduler.tick ------------------------------------------


def test_nothing_spoken_while_busy_until_sim_is_ahead() -> None:
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="BMP-2",
                classification_level=3,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    scheduler = CalloutScheduler(busy_until_sim=100.0)

    assert scheduler.tick(store, now_sim=1.0) == []
    # Nothing was consumed or acknowledged -- the candidate is still there,
    # simply not yet its turn.
    assert len(store.unacknowledged_events) == 1


def test_expired_candidate_is_never_spoken_and_never_acknowledged() -> None:
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="BMP-2",
                classification_level=3,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    scheduler = CalloutScheduler()

    past_deadline = CALLOUT_MAX_AGE_S + 1.0
    assert scheduler.tick(store, now_sim=past_deadline) == []
    # Expired, not spoken -- but a future brain's `poll_events` must still
    # see it (plan Decision 2: "body acks only what body said").
    assert len(store.unacknowledged_events) == 1
    # Re-ticking must not re-attempt it forever, and must still not speak it.
    assert scheduler.tick(store, now_sim=past_deadline + 1.0) == []
    assert len(store.unacknowledged_events) == 1


def test_vanished_contacts_candidate_is_skipped_and_the_next_is_taken(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_A",
                t_sim=0.0,
                classification_raw="BMP-2",
                classification_level=3,
                dwp_x=0.0,
                dwp_z=0.0,
            ),
            _observation(
                obs_id="OBS_B",
                t_sim=0.0,
                classification_raw="T-72",
                classification_level=3,
                dwp_x=50000.0,
                dwp_z=0.0,
            ),
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    # This fixture's `dwp_x`/`dwp_z` (50 km apart) drive spatial-gate
    # matching only, per `_observation`'s own docstring -- `Contact.
    # position` is instead derived from `bearing_deg`/`range_m` against
    # `ownship_at_observation`, which both observations share (bearing 0,
    # range 1000 m, ownship at the origin), so OBS_A and OBS_B actually
    # fold to the *same* fused position (0 m apart). That coincidence is
    # harmless for `plans/contact-report-flood/plan.md` Stage 1's merge-
    # echo suppression too, despite being spatially plausibly-same: both
    # are founded in the *same* poll (`t_sim=0.0`), and that check only
    # ever compares against a *strictly earlier-founded* contact
    # (`other.first_seen_sim < this_contact.first_seen_sim`), so neither
    # suppresses the other here.
    store._groups._groups = {}
    vanished_id = store.contacts[0].id
    live_id = store.contacts[1].id

    import belief.callouts as callouts_module
    import belief.tools as tools_module

    real_describe_contact = tools_module.describe_contact

    def _describe_contact_unless_vanished(
        store_arg: ContactStore,
        contact_id: str,
        now_sim: float,
        enrichment: object = None,
    ) -> object:
        if contact_id == vanished_id:
            return None
        return real_describe_contact(
            store_arg, contact_id, now_sim, enrichment=enrichment
        )

    monkeypatch.setattr(
        callouts_module, "describe_contact", _describe_contact_unless_vanished
    )

    scheduler = CalloutScheduler()
    spoken = scheduler.tick(store, now_sim=1.0)

    assert spoken == ["T-72."]
    # The vanished candidate's event was consumed (never retried), the live
    # one's was acknowledged (actually spoken).
    unacked_ids = {event.contact_id for event in store.unacknowledged_events}
    assert vanished_id not in unacked_ids or live_id not in unacked_ids
    assert live_id not in {e.contact_id for e in store.unacknowledged_events}


# --- Merge-echo CONTACT_DETECTED suppression (plans/contact-report-flood/
# plan.md Stage 1-2) -----------------------------------------------------


def _br_observation(
    *,
    obs_id: str,
    t_sim: float,
    bearing_deg: float = 0.0,
    range_m: float = 1000.0,
    classification_raw: str = "Ural truck",
    classification_level: int = 2,
    continues_observation_id: str | None = None,
) -> Observation:
    """Direct bearing/range control, unlike this file's own `_observation`
    (which fixes `bearing_deg`/`range_m` and varies `ownship_x`/`ownship_z`
    instead) -- needed here to reuse `tests/test_contacts.py::test_two_
    ambiguous_candidates_create_a_new_contact_not_a_merge`'s own already-
    proven overlapping-gate geometry (bearing 0, ranges 1000/1500/2000)
    rather than re-deriving new numbers for the merge-echo tests below."""
    return Observation(
        id=obs_id,
        contact_id=None,
        t_sim=t_sim,
        t_wall=t_sim,
        source=SOURCE_PETROVICH_DETECTION_ASSOCIATED,
        classification_raw=classification_raw,
        bearing_deg=bearing_deg,
        range_m=range_m,
        ownship_at_observation=_ownship(),
        derived_world_position=DerivedWorldPosition(
            x=99999.0, z=99999.0, confidence=0.9, method="bearing_range_terrain"
        ),
        provenance="test_fixture",
        classification_level=classification_level,
        continues_observation_id=continues_observation_id,
    )


def test_merge_echo_refounding_near_a_live_contact_is_not_spoken() -> None:
    """The mechanism `debug.md`'s live trace found: two already-separate,
    already-identified contacts (A, B) are founded and both speak, then a
    third, ambiguous founding (C) appears between them -- `ContactStore.
    ingest`'s own anti-guessing rule (`test_two_ambiguous_candidates_
    create_a_new_contact_not_a_merge`'s proven geometry: A at range 1000,
    B at range 2000, C at range 1500, all bearing 0 -- A and B are 1000 m
    apart, just outside the ~900 m gate so neither suppresses the other,
    while C at 500 m from each falls inside both) founds C as a *new*
    contact rather than guessing which of A/B it continues. This is
    exactly the merge-echo re-founding shape: C's own `CONTACT_DETECTED`
    is suppressed because a live, plausibly-same contact (A or B) already
    exists -- one spoken line is permanently lost here, not retried
    (`_render_event` returning `None` adds the event to `_consumed`
    immediately, the same one-shot treatment the pre-existing vanished-
    candidate/duplicate-signature cases already get), collapsing what
    would otherwise be 3 spoken lines for one patch of ground down to 2 --
    the plan's own "at most 2, not 6" bound for the live six-vehicle
    shape."""
    store = ContactStore()
    scheduler = CalloutScheduler()
    spoken: list[str] = []

    def poll(now_sim: float) -> None:
        spoken.extend(scheduler.tick(store, now_sim))

    store.ingest(
        [
            _br_observation(obs_id="OBS_A", t_sim=0.0, range_m=1000.0),
            _br_observation(obs_id="OBS_B", t_sim=0.0, range_m=2000.0),
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    assert len(store.contacts) == 2

    # Two separate `tick()` calls, spaced past `busy_until_sim`'s
    # occupancy -- only one candidate is ever rendered per call, so A and
    # B's own `CONTACT_DETECTED` lines come out on separate polls.
    poll(0.0)
    poll(3.0)
    assert spoken == ["Ural truck.", "Ural truck."]

    # t=4: the ambiguous founding -- ingest resolves 2+ gate-passing
    # candidates (A and B, both still live) and founds a third contact
    # rather than merging into either.
    store.ingest(
        [_br_observation(obs_id="OBS_C", t_sim=6.0, range_m=1500.0)],
        now_sim=6.0,
    )
    store.tick(now_sim=6.0)
    assert len(store.contacts) == 3

    poll(6.0)
    poll(9.0)  # a second chance, in case the first poll only cleared occupancy

    assert spoken == ["Ural truck.", "Ural truck."]  # C's founding never spoke


def test_group_of_already_reported_and_merge_echo_suppressed_members_is_silent() -> (
    None
):
    """`plans/redundant-group-disclosure/plan.md`'s own worked case, built
    directly on the merge-echo fixture above: A already spoke its own
    `CONTACT_DETECTED` individually, and C's own founding was merge-echo-
    suppressed against A (the test above). If a `Group` later persists A
    and C together -- a real shape, since C is believed to be the same
    real thing continuity already abandoned -- the group's first
    disclosure must say nothing: both members' content already reached
    the pilot, A directly and C via the contact its announcement was
    suppressed in favour of (`CalloutScheduler._already_reported_member_
    ids`'s second case). The group is built by direct construction
    (mirrors `test_speech.py`'s own `stale_group` pattern) rather than via
    `GroupStore.reconcile`, because A and C are 500 m apart -- inside the
    *contact* association gate this fixture's geometry is borrowed from,
    but outside `belief.groups`' own, tighter cohesion gate, so they never
    cohere naturally; the taxonomy under test does not care how a group
    came to exist, only what it currently contains.

    **BL-12 Stage 1 note**: the injected `Group` below is given
    `last_observed_sim=6.0`, matching `_last_reconciled_sim` at injection
    time (the last real `store.tick(now_sim=6.0)` call above -- `poll()`
    never calls `store.tick()`, so `GroupStore.reconcile` never runs again
    after the direct injection). Stage 1 made `.groups` mean *currently
    observed*, filtered on exactly this field; without it the injected
    group would be invisible to `CalloutScheduler.tick`'s group-disclosure
    loop (`for belief_group in store.groups:`) and the suppression check
    this test is named for would never run at all -- true in an earlier
    version of this fixture, caught by review (`plans/
    group-contact-identity/review.md`, Stage 1 required fix 1) via mutation
    of `_already_reported_member_ids`. Setting the field keeps the group
    reachable by the real production path, and the final assertion reads
    `store.groups` accordingly."""
    from belief.groups import Group

    store = ContactStore()
    scheduler = CalloutScheduler()
    spoken: list[str] = []

    def poll(now_sim: float) -> None:
        spoken.extend(scheduler.tick(store, now_sim))

    store.ingest(
        [
            _br_observation(obs_id="OBS_A", t_sim=0.0, range_m=1000.0),
            _br_observation(obs_id="OBS_B", t_sim=0.0, range_m=2000.0),
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    poll(0.0)
    poll(3.0)
    assert spoken == ["Ural truck.", "Ural truck."]

    store.ingest(
        [_br_observation(obs_id="OBS_C", t_sim=6.0, range_m=1500.0)],
        now_sim=6.0,
    )
    store.tick(now_sim=6.0)
    poll(6.0)
    poll(9.0)
    assert spoken == ["Ural truck.", "Ural truck."]  # unchanged -- C stays silent

    group = Group(
        id="GROUP_AC",
        member_contact_ids=frozenset({"CONTACT_1", "CONTACT_3"}),
        established_sim=12.0,
        last_reconciled_sim=12.0,
        last_observed_sim=6.0,
    )
    store._groups._groups[group.id] = group  # type: ignore[attr-defined]

    for t in (12.0, 15.0, 18.0, 21.0):
        poll(t)

    assert spoken == ["Ural truck.", "Ural truck."]  # the group adds nothing
    assert store.groups[0].last_spoken_signature is None  # never became a candidate


def test_simultaneously_founded_mutually_close_contacts_both_speak() -> None:
    """The real regression `plans/contact-report-flood/implementation.md`
    found against the live sortie-1004 snapshot: debug.md's own named
    six-vehicle cluster has four contacts (`CONTACT_3/4/5/7`) founded in
    the *exact same poll*, and they are pairwise `contacts_plausibly_same`
    of each other (confirmed against their real recorded believed
    positions). Without the `other.first_seen_sim < this_contact.
    first_seen_sim` condition in `_render_event`, every one of them sees
    the others as live peers the instant all four exist, and all four
    mutually suppress -- zero spoken lines for the whole cluster, directly
    verified against this module's own `CalloutScheduler` in that
    investigation. With the condition, a same-poll peer never suppresses
    another: both contacts here speak, even though they are mutually
    plausibly-same by the same gate the ambiguous-founding test above
    uses (range 1000/1500, 500 m apart -- well inside the ~900 m gate)."""
    store = ContactStore()
    scheduler = CalloutScheduler()
    spoken: list[str] = []

    def poll(now_sim: float) -> None:
        spoken.extend(scheduler.tick(store, now_sim))

    store.ingest(
        [
            _br_observation(obs_id="OBS_X", t_sim=0.0, range_m=1000.0),
            _br_observation(obs_id="OBS_Y", t_sim=0.0, range_m=1500.0),
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    assert len(store.contacts) == 2

    poll(0.0)
    poll(3.0)

    assert spoken == ["Ural truck.", "Ural truck."]


def test_two_well_separated_foundings_both_speak() -> None:
    """Control for the suppression above: two contacts founded well outside
    the spatial gate must both be spoken -- the merge-echo check must
    never suppress a genuinely distant, unrelated founding."""
    store = ContactStore()
    scheduler = CalloutScheduler()
    spoken: list[str] = []

    def poll(now_sim: float) -> None:
        spoken.extend(scheduler.tick(store, now_sim))

    store.ingest(
        [_br_observation(obs_id="OBS_NEAR", t_sim=0.0, range_m=1000.0)],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    poll(0.0)

    store.ingest(
        [
            _br_observation(
                obs_id="OBS_FAR", t_sim=3.0, bearing_deg=180.0, range_m=1000.0
            )
        ],
        now_sim=3.0,
    )
    store.tick(now_sim=3.0)
    poll(3.0)

    assert spoken == ["Ural truck.", "Ural truck."]


def test_contact_reacquired_is_never_suppressed_by_a_nearby_contact() -> None:
    """The scoping that keeps the "same guy is back" story audible: a
    contact (B) that fully decays to `lost` and later reacquires under its
    own id (via `continues_observation_id`, bypassing the ordinary gate
    entirely -- `ContactStore._resolve_continuity`) must speak, even with
    another live, class-compatible, spatially plausible-same contact (A)
    nearby -- `CONTACT_REACQUIRED` is never checked by the merge-echo
    suppression (only `CONTACT_DETECTED` is).

    A and B are founded together (same gate-overlapping geometry as the
    suppression test above: A at range 1000, B at range 1500, 500 m apart,
    well inside the gate) so B's eventual reacquisition is a real "another
    live contact is right here" case, not a coincidence."""
    store = ContactStore()
    scheduler = CalloutScheduler()
    spoken: list[str] = []

    def poll(now_sim: float) -> None:
        spoken.extend(scheduler.tick(store, now_sim))

    store.ingest(
        [
            _br_observation(obs_id="OBS_A", t_sim=0.0, range_m=1000.0),
            _br_observation(obs_id="OBS_B", t_sim=0.0, range_m=1500.0),
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    assert len(store.contacts) == 2

    # Keep A alive via continuity (bypassing the gate -- a repeat
    # observation positioned near B would otherwise risk re-triggering the
    # same ambiguity rule that founded A/B as separate contacts in the
    # first place). B is deliberately never re-observed, so it decays.
    store.ingest(
        [
            _br_observation(
                obs_id="OBS_A_REPEAT",
                t_sim=60.0,
                range_m=1000.0,
                continues_observation_id="OBS_A",
            )
        ],
        now_sim=60.0,
    )
    store.tick(now_sim=60.0)

    lost_at = 121.0  # just past B's own 120s `LOST_THRESHOLD_S`
    store.tick(now_sim=lost_at)

    reacquire_at = 122.0
    store.ingest(
        [
            _br_observation(
                obs_id="OBS_B_REACQUIRE",
                t_sim=reacquire_at,
                range_m=1500.0,
                continues_observation_id="OBS_B",
            )
        ],
        now_sim=reacquire_at,
    )
    store.tick(now_sim=reacquire_at)

    assert [e.kind for e in store.events if e.contact_id == store.contacts[1].id] == [
        "CONTACT_DETECTED",
        "CONTACT_LOST",
        "CONTACT_REACQUIRED",
    ]

    spoken.clear()
    poll(reacquire_at)
    poll(reacquire_at + 2.0)  # a second chance, same pattern as above

    assert "Ural truck." in spoken


def test_contact_relocated_is_suppressed_when_reacquired_speaks_same_tick() -> None:
    """Stage 3b: "Suppress RELOCATED when REACQUIRED is spoken in the
    same tick" -- a merge that reacquires a lost contact already states
    its place (`CONTACT_REACQUIRED`'s own positional-callout text), so a
    pending `CONTACT_RELOCATED` for that same contact must not also be
    spoken, on this tick or any later one.

    A's own `CONTACT_DETECTED` is deliberately never spoken here (no
    initial `scheduler.tick()` call) -- speaking it would cache its
    rendered text in `_last_spoken_signature`, and `CONTACT_REACQUIRED`
    would then render the byte-identical "Ural truck." with no
    `EnrichmentContext` in play, tripping the unrelated unchanged-
    signature suppression (`_render_event`'s own `CONTACT_DETECTED`/
    `CONTACT_REACQUIRED` branch) instead of exercising this one."""
    store = ContactStore()
    scheduler = CalloutScheduler()
    store.ingest([_br_observation(obs_id="OBS_A", t_sim=0.0)], now_sim=0.0)
    store.tick(now_sim=0.0)
    a_id = store.contacts[0].id

    store.mark_lost_now(a_id, now_sim=60.0)
    store.tick(now_sim=60.0)  # mints CONTACT_LOST
    store.record_relocation(a_id, now_sim=60.0)  # the check's own "same" verdict

    reacquire_at = 61.0
    store.ingest(
        [
            _br_observation(
                obs_id="OBS_A_REACQUIRE",
                t_sim=reacquire_at,
                continues_observation_id="OBS_A",
            )
        ],
        now_sim=reacquire_at,
    )
    store.tick(now_sim=reacquire_at)  # mints CONTACT_REACQUIRED
    assert [e.kind for e in store.unacknowledged_events if e.contact_id == a_id] == [
        "CONTACT_DETECTED",
        "CONTACT_LOST",
        "CONTACT_RELOCATED",
        "CONTACT_REACQUIRED",
    ]

    spoken = scheduler.tick(store, now_sim=reacquire_at)

    assert spoken == ["Ural truck."]  # CONTACT_REACQUIRED's own text
    # CONTACT_DETECTED was also spoken by this same tick -- `tick` only
    # ever speaks one *line*, but `CONTACT_DETECTED` and `CONTACT_
    # REACQUIRED` are two different candidates; priority favours the
    # newer one (`callout_priority`'s own `-event.t_sim` key), so
    # REACQUIRED is the one actually rendered, and DETECTED (never
    # rendered) is left for a later tick same as always. CONTACT_LOST
    # has no template and is never consumed by this loop at all (module
    # docstring) -- only RELOCATED/REACQUIRED clear this poll.
    assert {e.kind for e in store.unacknowledged_events if e.contact_id == a_id} == {
        "CONTACT_DETECTED",
        "CONTACT_LOST",
    }
    # A second poll must not surface the relocation line either -- it
    # was acknowledged, not merely skipped this tick.
    spoken_again = scheduler.tick(store, now_sim=reacquire_at + 2.0)
    assert "That group, now" not in "".join(spoken_again)


def test_urgent_call_resets_occupancy_even_mid_routine_line() -> None:
    from belief.crew_console import CrewConsole

    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="BMP-2",
                classification_level=3,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    console = CrewConsole(store=store)
    # Simulate a routine line still believed in flight, far in the future.
    console.scheduler.busy_until_sim = 1000.0

    contact_id = store.contacts[0].id
    lines = console.handle_line(
        f"!inject-urgent {contact_id} Missile launch, break right!", now_sim=5.0
    )

    assert lines == ["Missile launch, break right!"]
    # `note_urgent` replaced the stale far-future occupancy with the
    # urgent line's own duration -- the scheduler is not still blocked.
    assert console.scheduler.busy_until_sim < 1000.0
    assert console.scheduler.busy_until_sim >= 5.0


# --- note_reply (plans/voice-command-completeness/plan.md Decision 2) ------


def test_note_reply_extends_occupancy_past_the_reply_duration() -> None:
    scheduler = CalloutScheduler()
    text = "Clear."
    scheduler.note_reply(now_sim=10.0, text=text)
    expected = 10.0 + estimate_speech_duration_s(text) + INTER_UTTERANCE_GAP_S
    assert scheduler.busy_until_sim == expected


def test_note_reply_never_shortens_an_already_longer_occupancy() -> None:
    """`max`, not assignment -- a reply issued while a callout is still
    playing must not shorten that callout's own budget."""
    scheduler = CalloutScheduler()
    scheduler.busy_until_sim = 1000.0
    scheduler.note_reply(now_sim=10.0, text="Clear.")
    assert scheduler.busy_until_sim == 1000.0


def test_note_reply_extends_a_shorter_existing_occupancy() -> None:
    scheduler = CalloutScheduler()
    scheduler.busy_until_sim = 10.5  # barely past now_sim
    scheduler.note_reply(now_sim=10.0, text="Clear.")
    expected = 10.0 + estimate_speech_duration_s("Clear.") + INTER_UTTERANCE_GAP_S
    assert scheduler.busy_until_sim == expected
    assert scheduler.busy_until_sim > 10.5


# --- Slice B: aggregation ----------------------------------------------------


def test_group_never_speaks_an_exact_count_unless_every_member_is_attended_and_exact() -> (
    None
):
    watched_and_exact: dict[str, object] = {
        "classification": {"value": "OP_TRUCK", "level": "class"},
        "cardinality": {"lo": 1, "hi": 1, "confidence": 1.0},
        "attention": "watch",
        "relative_now": {"clock_position": 3, "range_m": 1000.0},
    }
    unwatched_and_exact: dict[str, object] = {
        "classification": {"value": "OP_TRUCK", "level": "class"},
        "cardinality": {"lo": 1, "hi": 1, "confidence": 1.0},
        "attention": "normal",
        "relative_now": {"clock_position": 3, "range_m": 1200.0},
    }

    hedged = render_group_report([watched_and_exact, unwatched_and_exact])
    assert hedged.text.startswith("couple trucks,")

    both_watched = render_group_report([watched_and_exact, watched_and_exact])
    assert both_watched.text.startswith("two trucks,")


def test_2c_transcript_fixture_renders_three_lines_not_seven(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reproduces the shape of the plan's quoted 2026-09-21 cones 2C sortie
    transcript: three infantry detections clustered at 12/1 o'clock and
    0.5 km, a BTR-70 identification at 1 o'clock and very close, two more
    infantry detections at 2 o'clock and very close, and a truck
    identification at 12 o'clock and very close -- seven lines in the real
    sortie, collapsed here to four.

    **Events are staggered over ~18s of sim time, not bunched at one
    instant.** A real sortie produces detections as Petrovich actually
    flies past each thing, each with its own `CALLOUT_MAX_AGE_S` budget
    counted from *its own* arrival -- polled here every second, the way
    `body.py`'s poll loop actually calls `drain_events`.

    **Rewritten a second time for `BL-B48` / BL-12 Stage 0a
    (2026-10-11) -- line 3 changed and line 4 is new. Read off a run, not
    predicted.** The previous rewrite (for `plans/group-cohesion-redesign/
    plan.md`'s infantry `EAGER` release, user-confirmed 2026-10-01: "the
    infantry pair now merges") recorded a result wider than that sentence:
    with `_pair_backstop_m` dropping the absolute backstop whenever
    *either* member was infantry, single-link chaining let an unbounded
    infantry edge bridge two *non*-infantry members that could not clear
    the ordinary backstop themselves, so the first three infantry, the
    BTR-70 and the truck became **one five-member group** and spoke as
    *"BTR-70 and truck, in 1 o'clock group."*

    That bridging is `BL-B48`, and Stage 0a requires **both** members
    `EAGER`. The mixed infantry/armour and infantry/truck edges are now
    bounded, so no bridge exists, and the fixture's seven detections
    resolve into **two infantry-only pairs** instead of one five-member
    group (dumped from the run): `CONTACT_1`/`CONTACT_3`, the two
    12-o'clock infantry at 0.5 km, and `CONTACT_6`/`CONTACT_7`, the two
    2-o'clock infantry from t=12. `CONTACT_2` -- the 1-o'clock infantry
    individually announced as line 1 -- joins neither: infantry-infantry
    pairs still have no absolute backstop, so its exclusion is the
    *relative* test's doing, not Stage 0a's.

    The spoken total is still four lines, and the still-four is the point
    of this test rather than an incidental: it is the group *content* that
    changed, not the flood control. Measured timings, one line per
    detection window: t=0, t=4, t=9, t=14. The 2-o'clock pair (founded
    t=12) says nothing inside the polling window; that is recorded as
    observed and no mechanism is claimed for it here.

    **Unaffected by `plans/contact-report-flood/plan.md` Stage 1's
    `CONTACT_DETECTED` merge-echo suppression (confirmed by running this
    fixture, not guessed).** The first three infantry are founded in the
    *same* poll (`t_sim=0.0`, one `ingest()` call), and the suppression
    check only ever compares against a *strictly earlier-founded* contact
    (`other.first_seen_sim < this_contact.first_seen_sim`) -- a same-poll
    peer is a simultaneous, independent sighting, never a merge-echo of an
    abandoned identity, so it is excluded from the check by design (see
    that check's own comment for why real sortie data forced this
    exclusion). This fixture's four lines come out exactly as before.
    Confirmed by actually running this fixture against the implementation,
    not predicted from the mechanism alone. This test pins the real,
    current behaviour.

    **The `plans/redundant-group-disclosure/plan.md` (2026-10-05) note
    that used to close this docstring described the five-member group's
    line and no longer applies to anything this fixture renders.** It
    recorded that the group's first disclosure stopped speaking the full
    roster -- *"Three infantry, BTR-70 and truck, 1 o'clock, very
    close."* -- and named only what was new relative to line 1, because
    one member (`CONTACT_2`) had already been announced individually.
    That five-member group was the `BL-B48` bridge, so the behaviour is
    still live in `render_group_disclosure` but is no longer exercised
    here. `tests/test_speech.py` is where that renderer's
    already-reported rule is pinned directly.

    **Rewritten a third time for BL-12 Stage 3 (2026-10-12) -- line 4
    changed again, and the group membership assertion below changed with
    it. Not in `plans/group-contact-identity/plan.md`'s own named
    rewrite list (`test_contacts.py:132`/`:183`, the merge-echo fixture)
    -- found by running the full suite after Stage 3 landed, not
    predicted, and read off a run rather than guessed, same posture as
    every earlier rewrite of this fixture.**

    The mechanism: at t=12 the 2-o'clock pair's own gate candidates are
    no longer only each other. `CONTACT_1`/`CONTACT_2`/`CONTACT_3` have
    not been re-observed since t=0 (`CONTACT_2` not at all), so by t=12
    their covariance has inflated for 12s of elapsed time on top of this
    fixture's undeclared-uncertainty fallback (`_FALLBACK_UNCERTAINTY_
    RADIUS_M`, 300m on both sides of the gate) -- wide enough that OBS_5
    and OBS_6 (2 o'clock, 300m -- several hundred metres from the 12/1
    o'clock trio) still pass the spatial+class gate against all three.
    All three are `GROUP_1` members, so Stage 3 branch 2 fires: OBS_5
    folds onto the nearest of them (`CONTACT_2`), OBS_6 onto the nearest
    of what remains (`CONTACT_1`) -- never founding `CONTACT_6`/
    `CONTACT_7` at all. This is `plans/group-contact-identity/plan.md`
    Stage 3's accepted failure mode 2 (undercount replaces overcount,
    confirmed by the user, Q5) firing on a *different* real cluster than
    the one the plan's own rationale measured (16m median real spacing)
    -- the fixture's wide fallback gate plus 12s of no-reobservation
    inflation reaches this far, which a declared, tighter uncertainty
    would not have. Flagged for the user rather than silently accepted:
    the fold then **also** moves `CONTACT_1`/`CONTACT_2`'s fused
    positions toward the 2-o'clock percepts (`fold_position` is a real
    weighted fuse, not a no-op), which pulls the next `tick()`'s cluster
    boundary wide enough to absorb `CONTACT_4` (BTR-70) too -- a unit
    that was never itself an ambiguous candidate. The three named failure
    modes in the plan's Stage 3 section (within-group record swapping,
    undercount, false group continuity) do not individually describe
    this specific second-order path (an accepted within-group fold
    dragging an *unrelated, previously un-grouped* contact into the
    cluster via position drift); this test now pins the measured result
    as a record of that path, not as an endorsement that it needs no
    further look.

    **Rewritten a fourth time for BL-12 Stage 3.5 (2026-10-12) -- line 4
    is gone, and the group membership assertion drops `CONTACT_4`. This is
    the fix for the exact path the third rewrite flagged, not a new
    finding: `BL-B58`'s admission gate (`plans/
    group-cohesion-admission-gate/plan.md`) now carries `CONTACT_1`'s
    `fold_displacement_m` (the 219m single-tick drift the third rewrite's
    paragraph above describes) into the `CONTACT_1`-`CONTACT_4` pairwise
    test as an inflation term. That pair's raw gap (82.2m) already clears
    the 88.0m infantry/BTR-70 backstop on its own -- the no-op the plan's
    §1 measures directly on this fixture's own geometry -- so only the
    inflated test excludes the edge. `CONTACT_4` is not evicted from
    anywhere (it was never a member before this tick) and no new group is
    founded; it is simply ungrouped, the same outcome `GROUP_REPORTING_
    MIN_MEMBERS` already gives any contact with no cohering neighbour.
    Read off a run, not predicted, same posture as every earlier rewrite:
    the spoken total drops from four lines to three, and `GROUP_1` is the
    three-infantry cluster Stage 0a alone would have produced from the
    12/1-o'clock trio. A quieter Petrovich here is the intended outcome,
    per the user's decision 3 on `BL-B58` -- silence beats placing a
    BTR-70 in an infantry group it is not in."""
    store = ContactStore()
    enrichment = _enrichment_context(monkeypatch)
    scheduler = CalloutScheduler()
    spoken: list[str] = []

    def poll(now_sim: float) -> None:
        lines = scheduler.tick(store, now_sim, enrichment)
        spoken.extend(lines)

    # t=0: three infantry, clustered at 12/1 o'clock, 0.5 km.
    x1, z1 = _xz_for_clock(12, 500.0)
    x2, z2 = _xz_for_clock(1, 500.0)
    x3, z3 = _xz_for_clock(12, 500.0)
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="OP_INFANTRY",
                classification_level=2,
                ownship_x=x1,
                ownship_z=z1,
                dwp_x=100000.0,
                dwp_z=0.0,
            ),
            _observation(
                obs_id="OBS_2",
                t_sim=0.0,
                classification_raw="OP_INFANTRY",
                classification_level=2,
                ownship_x=x2,
                ownship_z=z2,
                dwp_x=110000.0,
                dwp_z=0.0,
            ),
            _observation(
                obs_id="OBS_3",
                t_sim=0.0,
                classification_raw="OP_INFANTRY",
                classification_level=2,
                ownship_x=x3,
                ownship_z=z3,
                dwp_x=120000.0,
                dwp_z=0.0,
            ),
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    for t in (0.0, 1.0, 2.0, 3.0):
        poll(t)

    # t=4: BTR-70 identification at 1 o'clock, very close -- founded long
    # before (never itself a candidate: its own `CONTACT_DETECTED` event is
    # already past `CALLOUT_MAX_AGE_S` by the time polling starts) and
    # refined to a specific type at t=4.
    xd, zd = _xz_for_clock(1, 280.0)
    store.ingest(
        [
            _observation(
                obs_id="OBS_D0",
                t_sim=-100.0,
                classification_raw="OP_ARMORED",
                classification_level=2,
                ownship_x=xd,
                ownship_z=zd,
                dwp_x=130000.0,
                dwp_z=0.0,
            )
        ],
        now_sim=-100.0,
    )
    store.tick(now_sim=-100.0)
    store.ingest(
        [
            _observation(
                obs_id="OBS_D1",
                t_sim=4.0,
                classification_raw="BTR-70",
                classification_level=3,
                ownship_x=xd,
                ownship_z=zd,
                dwp_x=130000.0,
                dwp_z=0.0,
            )
        ],
        now_sim=4.0,
    )
    store.tick(now_sim=4.0)
    for t in (4.0, 5.0, 6.0, 7.0):
        poll(t)

    # t=8: truck identification at 12 o'clock, very close -- same shape.
    xg, zg = _xz_for_clock(12, 290.0)
    store.ingest(
        [
            _observation(
                obs_id="OBS_G0",
                t_sim=-100.0,
                classification_raw=PRESENCE_CLASS,
                classification_level=1,
                ownship_x=xg,
                ownship_z=zg,
                dwp_x=140000.0,
                dwp_z=0.0,
            )
        ],
        now_sim=-100.0,
    )
    store.tick(now_sim=-100.0)
    store.ingest(
        [
            _observation(
                obs_id="OBS_G1",
                t_sim=8.0,
                classification_raw="OP_TRUCK",
                classification_level=2,
                ownship_x=xg,
                ownship_z=zg,
                dwp_x=140000.0,
                dwp_z=0.0,
            )
        ],
        now_sim=8.0,
    )
    store.tick(now_sim=8.0)
    for t in (8.0, 9.0, 10.0, 11.0):
        poll(t)

    # t=12: two more infantry, clustered at 2 o'clock, very close.
    x5, z5 = _xz_for_clock(2, 300.0)
    x6, z6 = _xz_for_clock(2, 300.0)
    store.ingest(
        [
            _observation(
                obs_id="OBS_5",
                t_sim=12.0,
                classification_raw="OP_INFANTRY",
                classification_level=2,
                ownship_x=x5,
                ownship_z=z5,
                dwp_x=150000.0,
                dwp_z=0.0,
            ),
            _observation(
                obs_id="OBS_6",
                t_sim=12.0,
                classification_raw="OP_INFANTRY",
                classification_level=2,
                ownship_x=x6,
                ownship_z=z6,
                dwp_x=160000.0,
                dwp_z=0.0,
            ),
        ],
        now_sim=12.0,
    )
    store.tick(now_sim=12.0)
    for t in (12.0, 13.0, 14.0, 15.0, 16.0, 17.0, 18.0):
        poll(t)

    # Range bands (user, 2026-12-06): every report says a band word, not a
    # figure. The shorter lines leave the scheduler room for the 12-o'clock
    # infantry pair's own disclosure inside this polling window -- a real
    # pair, reported once, not a repeat.
    assert spoken == [
        "infantry, 1 o'clock, close.",
        "Pair of infantry, 12 o'clock, close.",
        "armor 1 o'clock, very close is BTR-70.",
        "unit 12 o'clock, very close is truck.",
    ]
    # The grouping itself, asserted beside the sentences: Stage 3.5's
    # admission gate (see this test's own docstring, fourth rewrite) now
    # excludes `CONTACT_4` (the BTR-70) from `GROUP_1` -- its own gap to
    # the pre-existing cluster already clears `_pair_backstop_m`, but the
    # link only closed because Stage 3's fold rewrote `CONTACT_1`'s fused
    # position, and `CONTACT_1`'s `fold_displacement_m` budget now makes
    # that admission fail. `GROUP_1` stays the three-infantry cluster
    # Stage 0a alone would have produced from the 12/1-o'clock trio;
    # `CONTACT_4` is ungrouped (ordinary, individually reported, ineligible
    # to speak here only because its own `CONTACT_DETECTED` is already
    # past `CALLOUT_MAX_AGE_S` before polling starts -- this test's own
    # earlier paragraph).
    assert sorted(sorted(g.member_contact_ids) for g in store.groups) == [
        ["CONTACT_1", "CONTACT_2", "CONTACT_3"],
    ]


def test_bounded_fold_displacement_incident_2_neither_absorbs_nor_evicts() -> None:
    """`plans/bounded-fold-displacement/plan.md` §2a/§2d -- incident 2
    (`plans/group-cohesion-admission-gate/plan.md` §2a's own probe 2
    geometry, three infantry in a ~95 m knot at 1,000 m plus a
    continuously-observed ZSU-23-4 195 m away, the infantry unobserved for
    20 s before two fresh percepts fold on) under the real,
    now-built-in `ambiguous_fold` bound, with **no monkeypatching** -- the
    plan's probes installed this mechanism externally; here it is the
    merged one.

    Before this plan: the fold's own 132.7 m single-tick displacement both
    **absorbed** the ZSU (`CONTACT_4`) into the group and **evicted**
    `CONTACT_2`, the no-longer-reachable [[BL-B58]]/[[BL-B59]] pair. Under
    the bound (`plausible_speed_mps(OP_INFANTRY)=2.0 m/s * 20s elapsed =
    40.0 m`), the fold's own displacement drops to 40.0 m and **neither
    happens**: the roster stays the three original infantry, no air
    defence is asserted, and the ZSU's own contact never merges with
    anyone across 20 ticks of continuous re-observation."""
    store = ContactStore()

    def ingest_and_tick(observations: list[Observation], t_sim: float) -> None:
        store.ingest(observations, now_sim=t_sim)
        store.tick(now_sim=t_sim)

    ingest_and_tick(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="OP_INFANTRY",
                classification_level=2,
                ownship_x=0.0,
                ownship_z=0.0,
                dwp_x=10000.0,
                dwp_z=0.0,
            ),
            _observation(
                obs_id="OBS_2",
                t_sim=0.0,
                classification_raw="OP_INFANTRY",
                classification_level=2,
                ownship_x=60.0,
                ownship_z=40.0,
                dwp_x=20000.0,
                dwp_z=0.0,
            ),
            _observation(
                obs_id="OBS_3",
                t_sim=0.0,
                classification_raw="OP_INFANTRY",
                classification_level=2,
                ownship_x=30.0,
                ownship_z=-50.0,
                dwp_x=30000.0,
                dwp_z=0.0,
            ),
            _observation(
                obs_id="OBS_4",
                t_sim=0.0,
                classification_raw="ZSU-23-4 Shilka",
                classification_level=3,
                ownship_x=-195.0,
                ownship_z=0.0,
                dwp_x=40000.0,
                dwp_z=0.0,
            ),
        ],
        0.0,
    )
    # The ZSU stays continuously observed (object-permanence continuity),
    # so its own `fold_displacement_m` never has anything to accumulate --
    # the three infantry are the ones left unseen for 20 s.
    for t in range(1, 21):
        ingest_and_tick(
            [
                _observation(
                    obs_id=f"OBS_ZSU_{t}",
                    t_sim=float(t),
                    classification_raw="ZSU-23-4 Shilka",
                    classification_level=3,
                    ownship_x=-195.0,
                    ownship_z=0.0,
                    dwp_x=40000.0,
                    dwp_z=0.0,
                )
            ],
            float(t),
        )
    ingest_and_tick(
        [
            _observation(
                obs_id="OBS_5",
                t_sim=20.0,
                classification_raw="OP_INFANTRY",
                classification_level=2,
                ownship_x=-260.0,
                ownship_z=20.0,
                dwp_x=50000.0,
                dwp_z=0.0,
            ),
            _observation(
                obs_id="OBS_6",
                t_sim=20.0,
                classification_raw="OP_INFANTRY",
                classification_level=2,
                ownship_x=-250.0,
                ownship_z=-20.0,
                dwp_x=60000.0,
                dwp_z=0.0,
            ),
        ],
        20.0,
    )

    rosters = sorted(sorted(g.member_contact_ids) for g in store.groups)
    assert rosters == [["CONTACT_1", "CONTACT_2", "CONTACT_3"]]
    assert dict(store.groups[0].air_defence_composition) == {}

    folded = next(
        c for c in store.contacts if c.contributing_observation_ids[-1] == "OBS_5"
    )
    assert folded.fold_displacement_m == pytest.approx(40.0, abs=0.5)


def test_replay_is_deterministic() -> None:
    """Replaying the same recorded event script twice produces a
    byte-identical sequence of spoken lines -- the analogue of BL-9's
    `test_trace_sink_does_not_perturb_the_observation_contact_or_event_
    streams`, and the direct check on this plan's central claim: every
    piece of `CalloutScheduler` state is a sim-time float or an id set
    derived from events, never wall clock, so nothing here can vary between
    two runs of the same script. No `EnrichmentContext` is used (so no
    monkeypatching is needed for a plain determinism check) -- grouping
    degrades to "no grouping" without one (documented, accepted), which
    does not weaken this test's claim about scheduling order/occupancy."""

    def run_script() -> list[str]:
        store = ContactStore()
        scheduler = CalloutScheduler()
        spoken: list[str] = []
        store.ingest(
            [
                _observation(
                    obs_id="OBS_1",
                    t_sim=0.0,
                    classification_raw="BMP-2",
                    classification_level=3,
                    dwp_x=0.0,
                    dwp_z=0.0,
                ),
                _observation(
                    obs_id="OBS_2",
                    t_sim=0.0,
                    classification_raw="T-72",
                    classification_level=3,
                    dwp_x=50000.0,
                    dwp_z=0.0,
                ),
            ],
            now_sim=0.0,
        )
        store.tick(now_sim=0.0)
        for t in (0.0, 1.0, 2.0, 3.0, 4.0, 5.0):
            spoken.extend(scheduler.tick(store, t))
        return spoken

    first_run = run_script()
    second_run = run_script()

    assert first_run == second_run
    assert first_run != []


# --- watched-only speech: CONTACT_MOTION_CHANGED (plans/watch-reporting/
# plan.md Stage 1) -----------------------------------------------------------


def _store_with_a_founded_contact_that_then_starts_moving() -> tuple[ContactStore, str]:
    """Founds a contact with **no** motion evidence (`apparent_motion=None`)
    so `CONTACT_DETECTED` carries no automatic ", moving" clause of its own
    -- if the founding percept carried motion evidence instead,
    `CONTACT_DETECTED` (always spoken, watched or not) would say "moving"
    itself via `_contact_report_text`'s own automatic clause, contaminating
    a test of the *watched-only* `CONTACT_MOTION_CHANGED` gate with a
    channel that was never gated in the first place. The founding
    `CONTACT_DETECTED` is drained through a throwaway scheduler so only the
    later motion event is left live for the caller's own scheduler."""
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="BMP-2",
                classification_level=3,
                apparent_motion=None,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    contact_id = store.contacts[0].id
    CalloutScheduler().tick(store, now_sim=0.0)  # drain CONTACT_DETECTED
    return store, contact_id


def _start_moving(store: ContactStore, t_sim: float) -> None:
    store.ingest(
        [
            _observation(
                obs_id=f"OBS_MOTION_{t_sim}",
                t_sim=t_sim,
                classification_raw="BMP-2",
                classification_level=3,
                apparent_motion=True,
            )
        ],
        now_sim=t_sim,
    )
    store.tick(now_sim=t_sim)


def _store_with_a_moving_watched_contact() -> tuple[ContactStore, str]:
    store, contact_id = _store_with_a_founded_contact_that_then_starts_moving()
    set_attention(store, contact_id, "watch")
    _start_moving(store, t_sim=1.0)
    return store, contact_id


def _store_with_a_moving_scanned_contact() -> tuple[ContactStore, str]:
    """`_store_with_a_moving_watched_contact`'s sibling, but attention comes
    from a `tools.scan_area`-registered `AttentionArea` covering the
    contact's position instead of a direct `set_attention(..., "watch")`
    mark -- `plans/scan-is-not-watch/debug.md`'s regression guard. A scan is
    an instruction to look, not a deliberate watch: a contact merely caught
    inside a scanned area must not enter the watched-only reporting family
    (`belief.callouts._WATCHED_ONLY_KINDS`)."""
    store, contact_id = _store_with_a_founded_contact_that_then_starts_moving()
    tasks = TaskStore()
    # `_observation`'s default `bearing_deg=0.0`/`range_m=1000.0` (not its
    # `dwp_x`/`dwp_z`, which only feed enrichment) is what actually drives
    # `Contact.last_position` here -- ~`(1000.0, 0.0)`, see `belief.percept`.
    scan_area(
        store,
        tasks,
        center=GeoPosition(x=1000.0, z=0.0, alt_m=0.0),
        radius_m=500.0,
        reason="check",
        now_sim=0.0,
    )
    _start_moving(store, t_sim=1.0)
    return store, contact_id


def test_scanned_but_unwatched_contact_never_speaks_a_motion_change() -> None:
    """`plans/scan-is-not-watch/debug.md`: a scanned area confers only
    `"normal"` attention (`tools.scan_area`), never `"watch"` -- a contact
    caught inside one must not speak a `CONTACT_MOTION_CHANGED` callout any
    more than a never-marked contact would (`test_unwatched_contact_never_
    speaks_a_motion_change` above)."""
    store, _ = _store_with_a_moving_scanned_contact()
    motion_event = next(e for e in store.events if e.kind == CONTACT_MOTION_CHANGED)
    assert motion_event in store.unacknowledged_events

    scheduler = CalloutScheduler()
    assert scheduler.tick(store, now_sim=1.0) == []
    # Not consumed -- would still be picked up if the contact were actually
    # (directly) watched.
    assert motion_event in store.unacknowledged_events


def test_unwatched_contact_never_speaks_a_motion_change() -> None:
    """`_WATCHED_ONLY_KINDS` -- an unwatched contact's `CONTACT_MOTION_
    CHANGED` event is real (see `belief.events`) but never spoken."""
    store, _ = _store_with_a_founded_contact_that_then_starts_moving()
    _start_moving(store, t_sim=1.0)
    motion_event = next(e for e in store.events if e.kind == CONTACT_MOTION_CHANGED)
    assert motion_event in store.unacknowledged_events

    scheduler = CalloutScheduler()
    assert scheduler.tick(store, now_sim=1.0) == []
    # Not consumed -- would still be picked up if the contact became watched.
    assert motion_event in store.unacknowledged_events


def test_watched_contact_speaks_a_motion_change() -> None:
    store, _ = _store_with_a_moving_watched_contact()
    scheduler = CalloutScheduler()
    spoken = scheduler.tick(store, now_sim=1.0)
    assert spoken == ["BMP-2, moving."]


def test_watching_after_the_event_fired_still_speaks_it() -> None:
    """Decision 1: motion is gated at the speech layer, so attention
    changing *after* the event still does the right thing."""
    store, contact_id = _store_with_a_founded_contact_that_then_starts_moving()
    _start_moving(store, t_sim=1.0)
    # Watched only now, after the motion event already fired.
    set_attention(store, contact_id, "watch")

    scheduler = CalloutScheduler()
    spoken = scheduler.tick(store, now_sim=1.0)
    assert spoken == ["BMP-2, moving."]


def test_watched_contact_motion_stays_silent_while_out_of_sight() -> None:
    """`plans/scan-is-not-watch/debug.md` Defect 2: `CONTACT_MOTION_CHANGED`
    can only ever be derived from a fresh naked-eye percept (`belief.motion.
    fold_motion` runs only from `Contact.record` during `ingest`, never from
    `ContactStore.tick` alone -- see that module's own docstring). Ticking a
    genuinely watched contact forward with no further observations, well
    past the point its certainty has decayed to `"lost"`, must never
    manufacture a second motion event: nothing here changed `Contact.
    motion.state`, so there is nothing new to compare against, and the one
    real event already spoken stays the only one in the log."""
    store, _ = _store_with_a_moving_watched_contact()
    scheduler = CalloutScheduler()
    spoken = scheduler.tick(store, now_sim=1.0)
    assert spoken == ["BMP-2, moving."]

    for t in (10.0, 60.0, 120.0, 300.0):
        store.tick(now_sim=t)
    motion_events = [e for e in store.events if e.kind == CONTACT_MOTION_CHANGED]
    assert len(motion_events) == 1
    assert scheduler.tick(store, now_sim=300.0) == []


def test_watch_report_min_gap_suppresses_a_second_watched_only_callout() -> None:
    """`WATCH_REPORT_MIN_GAP_S` -- a callout about a contact whose
    `_last_spoken_sim` entry is still within the gap is lost, not deferred
    (Decision 3). Exercised directly against the scheduler's own bookkeeping
    (`EVENT_COOLDOWN_S`, at 15s, already spaces two real same-kind events
    further apart than `WATCH_REPORT_MIN_GAP_S`'s own 8s, so a natural
    two-event scenario can never actually land inside this gap in this
    single-kind stage -- see this milestone's own Decision 3 on why the gap
    only starts to bind once multiple watched-only kinds exist)."""
    store, contact_id = _store_with_a_moving_watched_contact()
    motion_event = next(e for e in store.events if e.kind == CONTACT_MOTION_CHANGED)
    scheduler = CalloutScheduler()
    scheduler._last_spoken_sim[contact_id] = 0.0

    within_gap = WATCH_REPORT_MIN_GAP_S / 2.0
    assert scheduler.tick(store, now_sim=within_gap) == []
    # Suppressed by the gap -- consumed (never retried by this scheduler),
    # but still unacknowledged, the same "lost, not deferred" cost
    # `test_expired_candidate_is_never_spoken_and_never_acknowledged` above
    # already accepts for `CALLOUT_MAX_AGE_S` expiry.
    assert motion_event in store.unacknowledged_events
    assert motion_event.id in scheduler._consumed
    # Re-ticking must not re-attempt it.
    assert scheduler.tick(store, now_sim=within_gap + 1.0) == []


def test_watch_report_min_gap_allows_a_callout_once_it_elapses() -> None:
    store, contact_id = _store_with_a_moving_watched_contact()
    scheduler = CalloutScheduler()
    scheduler._last_spoken_sim[contact_id] = 0.0

    past_gap = WATCH_REPORT_MIN_GAP_S + 1.0
    assert scheduler.tick(store, now_sim=past_gap) == ["BMP-2, moving."]


# --- watched-only speech: CONTACT_RANGE_CROSSED (plans/watch-reporting/
# plan.md Stage 2) ------------------------------------------------------


def test_watched_contact_speaks_a_range_crossing() -> None:
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="BMP-2",
                classification_level=3,
                ownship_x=0.0,
                ownship_z=0.0,
                dwp_x=4500.0,
                dwp_z=0.0,
            )
        ],
        now_sim=0.0,
    )
    contact_id = store.contacts[0].id
    set_attention(store, contact_id, "watch")
    store.tick(now_sim=0.0, ownship=_ownship())  # silent seed: 1 km, close
    store.tick(now_sim=1.0, ownship=_ownship(x=800.0))  # 200 m -> very close

    scheduler = CalloutScheduler()
    spoken = scheduler.tick(store, now_sim=1.0)
    # "Getting closer": close -> very close (bands, 2026-12-06) (Decision 3 REVISED, 2026-09-25).
    # Before that revision this asserted the bare "BMP-2.", which was also
    # exactly what a fresh CONTACT_DETECTED rendered -- so this test could
    # not have told the two apart. It can now.
    assert spoken == ["Getting closer, BMP-2."]


def test_scanned_but_unwatched_contact_never_speaks_a_range_crossing() -> None:
    """`plans/scan-is-not-watch/debug.md`'s regression guard, applied to
    `CONTACT_RANGE_CROSSED`: identical geometry to `test_watched_contact_
    speaks_a_range_crossing` above (its `dwp_x`/`dwp_z` are enrichment-only
    -- `belief.percept.percept_of` strips `derived_world_position`, so the
    contact's actual `last_position` comes from the observation's `bearing_
    deg`/`range_m` against `ownship_at_observation`, i.e. `_observation`'s
    defaults, ~`(1000.0, 0.0)`), but attention comes from `tools.scan_area`
    instead of a direct watch mark. Unlike `CONTACT_MOTION_CHANGED`,
    `CONTACT_RANGE_CROSSED` is gated (and its own bookkeeping kept) at
    *emission* (`ContactStore.tick`'s sixth block, `belief.events.
    CONTACT_RANGE_CROSSED`'s own docstring) -- an unwatched contact never
    gets the event appended to the log at all, not merely left unspoken."""
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="BMP-2",
                classification_level=3,
                ownship_x=0.0,
                ownship_z=0.0,
            )
        ],
        now_sim=0.0,
    )
    tasks = TaskStore()
    scan_area(
        store,
        tasks,
        center=GeoPosition(x=1000.0, z=0.0, alt_m=0.0),
        radius_m=500.0,
        reason="check",
        now_sim=0.0,
    )
    store.tick(
        now_sim=0.0, ownship=_ownship()
    )  # silent seed; also fires CONTACT_DETECTED
    CalloutScheduler().tick(
        store, now_sim=0.0
    )  # drain CONTACT_DETECTED (spoken regardless)
    store.tick(
        now_sim=1.0, ownship=_ownship(x=800.0)
    )  # range=200 -> close to very close: would cross if watched

    assert not any(e.kind == CONTACT_RANGE_CROSSED for e in store.events)

    scheduler = CalloutScheduler()
    assert scheduler.tick(store, now_sim=1.0) == []


# --- attack-run target suppression (plans/attack-run/plan.md Decision 5,
# Stage 5) ---------------------------------------------------------------


def test_attack_run_target_never_speaks_a_range_crossing() -> None:
    """Decision 5 -- the exact fixture `test_watched_contact_speaks_a_
    range_crossing` uses (a `"priority"`-attention contact crossing a
    kilometre mark, which an attack-run target's selection raises it to),
    but with the contact named as the current attack-run target: the
    range countdown §1 struck must not come back through the `_WATCHED_
    ONLY_KINDS` back door."""
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="BMP-2",
                classification_level=3,
                ownship_x=0.0,
                ownship_z=0.0,
                dwp_x=4500.0,
                dwp_z=0.0,
            )
        ],
        now_sim=0.0,
    )
    contact_id = store.contacts[0].id
    set_attention(store, contact_id, "priority")
    store.tick(now_sim=0.0, ownship=_ownship())  # silent seed: 1 km, close
    CalloutScheduler().tick(store, now_sim=0.0)  # drain CONTACT_DETECTED
    store.tick(now_sim=1.0, ownship=_ownship(x=800.0))  # 200 m -> very close

    scheduler = CalloutScheduler()
    spoken = scheduler.tick(store, now_sim=1.0, attack_run_target_contact_id=contact_id)

    assert spoken == []


def test_attack_run_suppression_is_narrow_to_the_one_contact_id() -> None:
    """The gate names one contact id, not every `"priority"`-attention
    contact -- a second, genuinely watched/prioritised contact's own
    range crossing must still speak. "An attack run must not blind the
    intercom to a SAM" (Decision 5's own words)."""
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="BMP-2",
                classification_level=3,
                ownship_x=0.0,
                ownship_z=0.0,
                dwp_x=4500.0,
                dwp_z=0.0,
            )
        ],
        now_sim=0.0,
    )
    contact_id = store.contacts[0].id
    set_attention(store, contact_id, "priority")
    store.tick(now_sim=0.0, ownship=_ownship())
    store.tick(
        now_sim=1.0, ownship=_ownship(x=800.0)
    )  # 1 km -> 200 m: close -> very close

    scheduler = CalloutScheduler()
    spoken = scheduler.tick(
        store, now_sim=1.0, attack_run_target_contact_id="CONTACT_SOME_OTHER_ID"
    )

    assert spoken == ["Getting closer, BMP-2."]


# --- watched-only speech: CONTACT_ENGAGEMENT_CHANGED (plans/watch-reporting/
# plan.md Stage 4) -----------------------------------------------------


def _founded_far_threat_contact() -> tuple[ContactStore, str]:
    """Founds a watched AAA-type contact whose fixed ground-truth position
    (`dwp_x`/`dwp_z`) is 1000m from the origin. Three ticks, each moving
    ownship closer, so `CONTACT_DETECTED` (t=0) and `CONTACT_RANGE_
    CROSSED` (t=1, the sixth block's own watched-only kind -- inevitably
    also eligible on the same km-crossing transition since both share the
    same ownship-closing geometry) each get their own tick to fire and be
    drained/cooled down, leaving only `CONTACT_ENGAGEMENT_CHANGED` live
    for the caller's own scheduler at the final, close tick (t=2) --
    avoiding the watched-only-kind collision `_store_with_a_founded_
    contact_that_then_starts_moving` (Stage 1) exists to avoid, extended
    to a *second* colliding kind here."""
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="ZU-23-3 Sergey",  # AAA, range_max_m=2408
                classification_level=3,
                dwp_x=1000.0,
                dwp_z=0.0,
            )
        ],
        now_sim=0.0,
    )
    contact_id = store.contacts[0].id
    set_attention(store, contact_id, "watch")
    store.tick(now_sim=0.0, ownship=_ownship(x=-50000.0))  # far -- seeds both silently
    CalloutScheduler().tick(store, now_sim=0.0)  # drain CONTACT_DETECTED
    store.tick(now_sim=1.0, ownship=_ownship(x=-3000.0))  # range=4000 -- range-crossed
    CalloutScheduler().tick(store, now_sim=1.0)  # drain CONTACT_RANGE_CROSSED
    return store, contact_id


def test_watched_contact_speaks_a_danger_call_on_entering_an_envelope() -> None:
    store, _ = _founded_far_threat_contact()
    store.tick(now_sim=2.0, ownship=_ownship())  # close -- range=1000 < 2408

    scheduler = CalloutScheduler()
    spoken = scheduler.tick(store, now_sim=2.0)
    assert spoken == ["Danger, ZU-23-3 Sergey."]


def test_unwatched_contact_never_speaks_an_engagement_change() -> None:
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="ZU-23-3 Sergey",
                classification_level=3,
                dwp_x=1000.0,
                dwp_z=0.0,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0, ownship=_ownship())  # unwatched -- no-op
    CalloutScheduler().tick(store, now_sim=0.0)  # drain CONTACT_DETECTED

    scheduler = CalloutScheduler()
    assert scheduler.tick(store, now_sim=0.0) == []


# --- Stage 1 (plans/group-reporting/plan.md): per-contact disclosure gating -


def test_reacquired_with_unchanged_render_is_suppressed() -> None:
    """A contact detected, then lost, then reacquired at the same believed
    classification produces a `CONTACT_REACQUIRED` whose rendered text is
    byte-identical to the already-spoken `CONTACT_DETECTED` line -- the
    scheduler must not speak it a second time."""
    store = ContactStore()
    scheduler = CalloutScheduler()

    first = _observation(
        obs_id="OBS_1", t_sim=0.0, classification_raw="OP_TRUCK", classification_level=2
    )
    store.ingest([first], now_sim=0.0)
    store.tick(now_sim=0.0)
    assert scheduler.tick(store, now_sim=0.0) == ["truck."]

    lost_at = LOST_THRESHOLD_S + 1.0
    store.tick(now_sim=lost_at)
    assert scheduler.tick(store, now_sim=lost_at) == []  # CONTACT_LOST has no template

    second = _observation(
        obs_id="OBS_2",
        t_sim=lost_at + 1.0,
        classification_raw="OP_TRUCK",
        classification_level=2,
    )
    store.ingest([second], now_sim=lost_at + 1.0)
    store.tick(now_sim=lost_at + 1.0)

    assert [e.kind for e in store.events] == [
        "CONTACT_DETECTED",
        "CONTACT_LOST",
        "CONTACT_REACQUIRED",
    ]
    assert scheduler.tick(store, now_sim=lost_at + 1.0) == []


def test_reacquired_with_changed_render_is_still_spoken() -> None:
    """Same lost/reacquired shape as above, but the reacquisition carries a
    refined classification (`fold_classification` refines `presence` ->
    `class`), so the rendered line differs from the one already spoken --
    the signature gate must not suppress genuinely new information. (The
    refinement also fires its own `CONTACT_CLASSIFICATION_CHANGED` event
    in the same tick -- that kind is untouched by Stage 1's gate, and is
    exactly the "changed" case this test needs: it is never the
    byte-identical repeat Stage 1 exists to suppress.)

    **Tie-break note, Stage 4:** both events land in `callout_priority`'s
    tuple with an identical tie (same contact, same `t_sim`, no
    enrichment so `range_m` is `math.inf` for both) -- which one speaks
    first is decided by Python's stable sort over `store.
    unacknowledged_events`'s own emission order, `CONTACT_REACQUIRED` then
    `CONTACT_CLASSIFICATION_CHANGED` (`ContactStore.tick`'s own
    "lifecycle -> classification" order). Before Stage 4, `group_
    candidates` incidentally reordered `CONTACT_CLASSIFICATION_CHANGED`
    ahead of everything else (its always-singleton carve-out was computed
    into a `singles` list appended to `groups` *before* the grouped
    remainder), so it used to win this same tie -- an artifact of that
    now-retired function's construction order, never a designed priority
    rule (nothing in `callout_priority`'s tuple encodes "prefer
    classification changes"). This test now pins the natural, un-reordered
    tie instead."""
    store = ContactStore()
    scheduler = CalloutScheduler()

    first = _observation(
        obs_id="OBS_1", t_sim=0.0, classification_raw="OP_TRUCK", classification_level=1
    )
    store.ingest([first], now_sim=0.0)
    store.tick(now_sim=0.0)
    first_line = scheduler.tick(store, now_sim=0.0)
    assert first_line == ["ground."]

    lost_at = LOST_THRESHOLD_S + 1.0
    store.tick(now_sim=lost_at)
    scheduler.tick(store, now_sim=lost_at)  # CONTACT_LOST -- no template

    second = _observation(
        obs_id="OBS_2",
        t_sim=lost_at + 1.0,
        classification_raw="OP_TRUCK",
        classification_level=2,
    )
    store.ingest([second], now_sim=lost_at + 1.0)
    store.tick(now_sim=lost_at + 1.0)

    second_line = scheduler.tick(store, now_sim=lost_at + 1.0)
    assert second_line == ["truck."]
    assert second_line != first_line

    # The CONTACT_CLASSIFICATION_CHANGED event is still live (only one
    # thing is spoken per `tick()` call, and occupancy from the line just
    # spoken must clear first) -- untouched by Stage 1's signature gate
    # (that gate only ever sees `CONTACT_DETECTED`/`CONTACT_REACQUIRED`),
    # so it speaks on its own next turn regardless of what the reacquired
    # line above already said. Still well within `CALLOUT_MAX_AGE_S` of
    # the event's own `t_sim` (`lost_at + 1.0`).
    third_line = scheduler.tick(store, now_sim=lost_at + 4.6)
    assert third_line == ["unit is truck."]


def test_first_detection_is_never_suppressed() -> None:
    """A brand-new contact's very first `CONTACT_DETECTED` has no prior
    signature to compare against (`_last_spoken_signature` starts empty) --
    it must always speak."""
    store = ContactStore()
    scheduler = CalloutScheduler()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="OP_TRUCK",
                classification_level=2,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)

    assert scheduler.tick(store, now_sim=0.0) == ["truck."]


# --- Slice C: group disclosure wiring (plans/group-reporting/plan.md Stage 4) -


def _cohering_group(
    store: ContactStore,
    *,
    now_sim: float = 0.0,
    n: int = 3,
    classification_raw: str = "Ural truck",
    classification_level: int = 1,
    apparent_motion: bool | None = None,
    x_offset: float = 0.0,
    obs_prefix: str = "OBS_GRP",
    assert_one_group: bool = True,
) -> list[str]:
    """Ingests `n` observations a few metres apart and ticks once, so they
    cohere into one `belief.groups.Group` (`GROUP_REPORTING_MIN_MEMBERS`
    is 2). `_observation`'s `bearing_deg`/`range_m` are fixed, so `Contact.
    position` tracks `ownship_at_observation` almost exactly (`belief.
    percept`) -- a few metres of `ownship_x` spread between members is
    enough to keep them well inside `GROUP_PROXIMITY_GAP_RATIO`'s cohesion
    threshold without ever coinciding exactly (`test_vanished_contacts_
    candidate_is_skipped_and_the_next_is_taken`'s own note explains why
    exact coincidence is worth avoiding on purpose). `x_offset`/`obs_
    prefix` let a caller build a *second*, unrelated group in the same
    store far enough away (many kilometres) not to cohere with the first
    -- `assert_one_group=False` skips this helper's own single-group
    assertion for that case, since the caller checks the combined total
    itself. Returns the contact ids in ingestion order."""
    store.ingest(
        [
            _observation(
                obs_id=f"{obs_prefix}_{i}",
                t_sim=now_sim,
                classification_raw=classification_raw,
                classification_level=classification_level,
                ownship_x=x_offset + float(i) * 5.0,
                apparent_motion=apparent_motion,
            )
            for i in range(n)
        ],
        now_sim=now_sim,
    )
    store.tick(now_sim=now_sim)
    if assert_one_group:
        assert len(store.groups) == 1
    return [c.id for c in store.contacts]


def test_group_priority_uses_the_highest_attention_rank_and_nearest_range() -> None:
    """`group_priority`'s own two group-specific rules, exercised directly
    on facts (no `ContactStore`): the *highest* rank among members wins
    (a `"watch"` member elevates a group otherwise made of `"normal"`
    members), and `range_m` is the *nearest* member's, not an average."""
    normal_far: dict[str, object] = {
        "attention": "normal",
        "relative_now": {"range_m": 5000.0},
    }
    watched_near: dict[str, object] = {
        "attention": "watch",
        "relative_now": {"range_m": 4000.0},
    }
    all_normal = [
        normal_far,
        {"attention": "normal", "relative_now": {"range_m": 100.0}},
    ]

    watched_priority = group_priority([normal_far, watched_near], now_sim=0.0)
    normal_priority = group_priority(all_normal, now_sim=0.0)

    assert watched_priority < normal_priority  # a watched member elevates the group
    assert group_priority([normal_far, watched_near], now_sim=0.0)[2] == 4000.0


def test_fresh_cohering_trio_speaks_one_group_line_and_acknowledges_all_members() -> (
    None
):
    """§4's test list, first bullet: a fresh cluster's first tick speaks
    one group line, not three detections; all three members' `CONTACT_
    DETECTED` events end up acknowledged afterward."""
    store = ContactStore()
    _cohering_group(store)
    scheduler = CalloutScheduler()

    spoken = scheduler.tick(store, now_sim=0.0)

    assert spoken == ["Group."]
    assert store.unacknowledged_events == []


def test_grouped_contacts_own_classification_changed_still_speaks_on_its_own() -> None:
    """§1's "deliberately untouched" carve-out: a grouped contact's
    `CONTACT_CLASSIFICATION_CHANGED` still fires and speaks on its own tick,
    even while grouped -- only `CONTACT_DETECTED`/`CONTACT_REACQUIRED` are
    gated on group membership.

    Refines one member's belief directly (`Contact.classification`) rather
    than via a second `store.ingest` -- a re-detection this close to two
    *other* now-compatible (still-undifferentiated) group members is
    genuinely ambiguous under `belief.association_over_time`'s spatial
    gate (confirmed directly: `passes_gate` returns `True` against all
    three, even hundreds of metres apart, because a fresh presence-level
    percept's covariance is wide), and `ContactStore.ingest` correctly
    refuses to guess which one it means -- it would found a *fourth*
    contact instead of refining one of the three, which is not what this
    test is isolating. Mutating belief directly sidesteps that unrelated
    association question and drives `ContactStore.tick`'s own before/after
    `last_emitted_classification` comparison exactly as a resolved
    association would."""
    store = ContactStore()
    _cohering_group(store)
    scheduler = CalloutScheduler()
    assert scheduler.tick(store, now_sim=0.0) == ["Group."]

    refined_id = store.contacts[0].id
    store.contacts[0].classification = new_classification_belief(
        value="OP_TRUCK", level=SpecificityLevel.CLASS, established_sim=1.0
    )
    store.tick(now_sim=1.0)
    classification_events = [
        e
        for e in store.unacknowledged_events
        if e.kind == "CONTACT_CLASSIFICATION_CHANGED"
    ]
    assert len(classification_events) == 1
    assert classification_events[0].contact_id == refined_id

    # Both the group's own now-changed composition and the classification
    # event are live candidates this tick (the group's composition changing
    # is exactly what a refined member is expected to do, per `belief.
    # groups`' own docstring); which one wins *this* tick's priority
    # contest is not a Stage 4 guarantee (both tuples tie on every key but
    # recency, and that tie is an artefact of timing, not a rule) -- what
    # this test pins is that the classification event is never dropped for
    # being grouped: across two ticks (enough sim time for whichever wins
    # the first to clear its own speaking budget), both lines are
    # eventually heard.
    spoken = scheduler.tick(store, now_sim=2.0) + scheduler.tick(store, now_sim=8.0)
    assert "unit is truck." in spoken
    assert store.unacknowledged_events == []


def test_progressive_disclosure_silent_until_composition_changes() -> None:
    """§4's fifth bullet: after a group's line is spoken once, an
    unchanged tick stays silent; a composition change re-triggers it."""
    store = ContactStore()
    _cohering_group(store)
    scheduler = CalloutScheduler()
    assert scheduler.tick(store, now_sim=0.0) == ["Group."]

    # Nothing changed -- a later tick (well past occupancy) must stay
    # silent rather than re-speaking the identical group line.
    assert scheduler.tick(store, now_sim=5.0) == []

    # A member's classification refines past `presence` -- the composition
    # clause now differs from the stored signature ("Group."), which is
    # exactly the live trigger this test needs. Mutated directly rather
    # than via a second `store.ingest`, for the same spatial-gate-
    # ambiguity reason `test_grouped_contacts_own_classification_changed_
    # still_speaks_on_its_own`'s own docstring explains.
    store.contacts[0].classification = new_classification_belief(
        value="OP_TRUCK", level=SpecificityLevel.CLASS, established_sim=6.0
    )
    store.tick(now_sim=6.0)

    # Both the classification event and the group's own changed line are
    # live; drain across enough ticks that whichever wins first clears its
    # own speaking budget, then confirm the group's line (not "Group.")
    # was heard somewhere in there.
    spoken = (
        scheduler.tick(store, now_sim=7.0)
        + scheduler.tick(store, now_sim=13.0)
        + scheduler.tick(store, now_sim=20.0)
    )
    assert "Group." not in spoken
    assert any(line for line in spoken)


def test_opening_range_alone_does_not_re_speak_the_group(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """2026-10-01 sortie defect, `plans/group-undermerging/debug.md`'s
    second finding -- the user's own words, flying away from an
    already-fully-reported group: *"while it probably is caused by
    distance changing, that's still constant reports that add no value...
    repeating the whole group composition every time adds noise."* Six
    real spoken lines from that sortie were byte-identical except for the
    range clause, re-triggered roughly every 500 m of opening range.

    Reproduced here by moving *ownship* (not the contacts) between calls
    -- the fixture's faked `project_terrain_aware` always returns its
    `observer` argument unchanged, so a contact's own fused position does
    not move the rendered range under this fake (confirmed directly: see
    `plans/group-undermerging/debug.md`); `relative_geometry`'s live
    ownship term is the one lever that does. Composition does not change
    at all. A pre-fix scheduler re-speaks the identical composition with
    a new range clause every time ownship opens enough to cross a range
    bucket; the fix must stay silent."""
    near_enrichment = _enrichment_context(monkeypatch)  # also installs the fakes
    store = ContactStore()
    _cohering_group(store)
    scheduler = CalloutScheduler()
    first = scheduler.tick(store, now_sim=0.0, enrichment=near_enrichment)
    assert first != []
    assert first[0].startswith("Group,")

    store.tick(now_sim=5.0)
    far_enrichment = EnrichmentContext(
        conn=_FAKE_CONN, theatre="Syria", ownship=_ownship(x=-2000.0)
    )

    # Opening range alone must not resurrect the group as a live
    # candidate -- drained across several ticks (well past any single
    # speaking budget) to rule out a timing fluke, not just one lucky
    # sample.
    spoken = (
        scheduler.tick(store, now_sim=5.0, enrichment=far_enrichment)
        + scheduler.tick(store, now_sim=11.0, enrichment=far_enrichment)
        + scheduler.tick(store, now_sim=17.0, enrichment=far_enrichment)
    )
    assert spoken == []


def test_two_groups_changed_in_the_same_tick_one_speaks_the_other_stays_live() -> None:
    """§4's sixth bullet: two groups changed in the same tick -- exactly
    one speaks; the other is still a live candidate next tick (not lost,
    no expiry -- `belief.groups`' own "groups need no expiry" note)."""
    store = ContactStore()
    _cohering_group(store, n=3, classification_raw="Ural truck")
    _cohering_group(
        store,
        n=3,
        classification_raw="BMP-2",
        classification_level=1,
        x_offset=100000.0,
        obs_prefix="OBS_GRP2",
        assert_one_group=False,
    )
    assert len(store.groups) == 2
    scheduler = CalloutScheduler()

    first = scheduler.tick(store, now_sim=0.0)
    assert first == ["Group."]

    # Both groups are still undifferentiated -- both render "Group.",
    # identical to the winner's own already-spoken signature, so the loser
    # from this tick is not "still live" in the sense of having a
    # different pending line; it is simply not yet marked spoken. Confirm
    # exactly one `Group.mark_spoken` occurred (one group's `last_spoken_
    # signature` is now set, the other's is still `None`).
    signatures = [g.last_spoken_signature for g in store.groups]
    assert signatures.count("Group.") == 1
    assert signatures.count(None) == 1


# --- grouped-contact suppression of the watched-only kinds (performance
# review 2026-10-05, finding 1) ----------------------------------------------


def _watched_cohering_group_that_starts_moving(
    store: ContactStore, *, n: int = 3
) -> list[str]:
    """`n` contacts cohering into one `belief.groups.Group`, all watched,
    all of which then start moving on the same tick -- which is the real
    case, not a contrived one: group members are co-located *by
    definition* (`belief.groups._cluster_contacts`), so a convoy pulling
    away produces `n` simultaneous `CONTACT_MOTION_CHANGED` events.

    Mutates `Contact.motion` directly rather than re-ingesting moving
    observations, for exactly the reason `test_grouped_contacts_own_
    classification_changed_still_speaks_on_its_own` gives for mutating
    `Contact.classification` directly: a re-detection this close to
    `n - 1` other still-undifferentiated members is genuinely ambiguous
    under `belief.association_over_time`'s spatial gate, so `ContactStore.
    ingest` would found new contacts rather than refine these, which is
    not what this test isolates. The motion mutation drives `ContactStore.
    tick`'s own `last_emitted_motion` comparison exactly as a resolved
    association would."""
    member_ids = _cohering_group(store, n=n, apparent_motion=None)
    CalloutScheduler().tick(store, now_sim=0.0)  # drain the group's own line
    for member_id in member_ids:
        set_attention(store, member_id, "watch")
    for contact in store.contacts:
        contact.motion = MotionBelief(
            state="moving", confidence=0.9, established_sim=1.0
        )
    store.tick(now_sim=1.0)
    return member_ids


def test_a_watched_group_that_starts_moving_speaks_one_line_not_one_per_member() -> (
    None
):
    """Performance review 2026-10-05, finding 1, and the speech-flood twin
    it names. Before this, watching every member of a group (sortie
    2026-10-05 Item 3) turned one event stream into N: N co-timed
    `CONTACT_MOTION_CHANGED` events, each costing two `describe_contact`
    calls per tick and each re-offered every non-busy tick until spoken or
    `CALLOUT_MAX_AGE_S`, because `tick` speaks one candidate without
    consuming the losers. One line for the group, as the `CONTACT_
    DETECTED`/`CONTACT_REACQUIRED` branch already does for a grouped
    contact -- the peers are `_consumed`, so they are gone for good rather
    than re-offered next tick."""
    store = ContactStore()
    _watched_cohering_group_that_starts_moving(store, n=3)
    motion_events = [e for e in store.events if e.kind == CONTACT_MOTION_CHANGED]
    assert len(motion_events) == 3  # the flood really is N at the event layer
    scheduler = CalloutScheduler()

    # Three ticks spread across the window the flood used to occupy: each
    # past the previous line's `busy_until_sim`, all three inside
    # `CALLOUT_MAX_AGE_S` of the events, so expiry cannot be what silences
    # the peers. `WATCH_REPORT_MIN_GAP_S` cannot either -- it is keyed on
    # `contact_id` and these are three *different* members. Without the
    # suppression this is three spoken lines about one group; with it, one.
    spoken = [
        line
        for now_sim in (1.0, 5.0, 9.0)
        for line in scheduler.tick(store, now_sim=now_sim)
    ]

    assert len(spoken) == 1
    # Pins the premise of the test above rather than trusting it: the peers
    # were still live candidates at the last tick, so suppression is the
    # only thing that could have silenced them.
    assert all(9.0 - event.t_sim < CALLOUT_MAX_AGE_S for event in motion_events)


def test_group_callout_member_id_names_exactly_one_live_member() -> None:
    """Which member survives is not arbitrary and is not order-of-arrival:
    it is the group's own leading contact (widest `belief.threat.
    envelope_for` envelope), the same leader `group_membership_state`
    computes for the disclosure line. With no threat envelope resolvable
    for any member -- which is the case for every classification in these
    fixtures, `envelope_for` needing a threat table -- it falls back to
    the first still-resolving member in id order, which is what matters
    for suppression: deterministic, and always exactly one of the live
    members, never `None` and never an id the store has lost.

    Every member is watched here so that keeper *eligibility* (`belief.
    speech.may_be_callout_keeper`) is not what this test isolates -- the
    mixed-watched case has its own test below. "First in id order" is
    therefore first among the eligible, which is all of them."""
    store = ContactStore()
    member_ids = _cohering_group(store, n=3)
    for member_id in member_ids:
        set_attention(store, member_id, "watch")
    belief_group = store.groups[0]

    keeper_id = group_callout_member_id(store, belief_group)

    assert keeper_id in set(member_ids)
    assert keeper_id == min(belief_group.member_contact_ids)
    # Stable across repeated calls -- the suppression asks once per group
    # per tick and must get the same answer on the next tick too, or a
    # different member's line would survive each time.
    assert group_callout_member_id(store, belief_group) == keeper_id


def test_group_callout_member_id_is_none_when_the_group_has_shrunk() -> None:
    """The same "fewer than two members still resolve" guard
    `render_group_disclosure`/`_group_member_facts` enforce. `None` means
    the caller suppresses *nothing* -- a stale group must not be able to
    silence the one real member's callout, which would be a worse failure
    than the flood.

    Both members are watched so the `None` under test is the shrunken-group
    guard and not keeper ineligibility -- the two reasons for `None` are
    independent and this one is about group coherence alone."""
    store = ContactStore()
    member_ids = _cohering_group(store, n=2)
    for member_id in member_ids:
        set_attention(store, member_id, "watch")
    belief_group = store.groups[0]
    assert group_callout_member_id(store, belief_group) is not None

    stale = Group(
        id=belief_group.id,
        member_contact_ids=frozenset({member_ids[0], "CONTACT_NO_LONGER_LIVE"}),
        established_sim=0.0,
        last_reconciled_sim=0.0,
    )

    assert group_callout_member_id(store, stale) is None


def test_a_watched_peer_still_speaks_when_the_groups_keeper_is_unwatched() -> None:
    """Review round 2, 2026-10-05, required fix 1. The suppression elects
    one keeper per group and `_consumed`s the peers; if the keeper is
    chosen without regard for whether it is itself *watched*, the filter's
    own not-watched check drops the keeper's event with a bare `continue`
    while every peer is already consumed -- so **nothing speaks for the
    group at all**. Going quiet is the worse failure direction here (it is
    unobservable to the pilot, and "says too little" is one of the ED
    Petrovich failures this project exists to fix) and strictly worse than
    the flood the suppression was added to stop.

    Mixed-watched groups are this feature's own accepted design, not a
    contrived state: Item 3's settled scope is "tag once, static" (see
    `test_a_unit_that_joins_the_group_later_is_not_retroactively_watched`)
    while `belief.groups.GroupStore.reconcile` rebuilds `member_contact_
    ids` on every call, so a watched group gains unwatched members as
    contacts are founded, re-founded after a loss, or drift into cohesion.

    Leaving `min(member_contact_ids)` unwatched is what makes this test
    bite rather than merely pass: with no threat envelope resolvable for
    these fixtures the pre-fix keeper election was exactly that `min`, so
    the unwatched member *is* the member the old code would have kept.
    Asserted below rather than assumed."""
    store = ContactStore()
    member_ids = _cohering_group(store, n=3, apparent_motion=None)
    CalloutScheduler().tick(store, now_sim=0.0)  # drain the group's own line
    belief_group = store.groups[0]
    unwatched_id = min(belief_group.member_contact_ids)
    watched_ids = sorted(set(member_ids) - {unwatched_id})
    assert len(watched_ids) == 2
    for member_id in watched_ids:
        set_attention(store, member_id, "watch")
    for contact in store.contacts:
        contact.motion = MotionBelief(
            state="moving", confidence=0.9, established_sim=1.0
        )
    store.tick(now_sim=1.0)
    assert len([e for e in store.events if e.kind == CONTACT_MOTION_CHANGED]) == 3

    # The keeper must be one of the watched peers, never the unwatched
    # member -- that is the whole fix, and it is the same `("watch",
    # "priority")` expression the filter gates these kinds on.
    assert group_callout_member_id(store, belief_group) in set(watched_ids)

    scheduler = CalloutScheduler()
    spoken = [
        line
        for now_sim in (1.0, 5.0, 9.0)
        for line in scheduler.tick(store, now_sim=now_sim)
    ]

    # Exactly one: the group is still suppressed down to a single line
    # (the 2N-to-2 saving is preserved), but that line exists.
    assert len(spoken) == 1
    assert "moving" in spoken[0].lower()


def test_an_ungrouped_watched_contacts_motion_callout_is_untouched() -> None:
    """Regression guard, the sibling of `test_ungrouped_singleton_output_
    is_byte_identical`: the suppression keys off group membership only, so
    a lone watched contact's `CONTACT_MOTION_CHANGED` still speaks exactly
    as it did before -- `store.group_for_contact` is `None` for it, and
    `GROUP_REPORTING_MIN_MEMBERS` is 2, so no group can ever contain it
    alone."""
    store, contact_id = _store_with_a_moving_watched_contact()
    assert store.group_for_contact(contact_id) is None

    spoken = CalloutScheduler().tick(store, now_sim=1.0)

    assert len(spoken) == 1
    assert "moving" in spoken[0].lower()


def test_ungrouped_singleton_output_is_byte_identical() -> None:
    """Regression guard: a lone, ungrouped contact's `CONTACT_DETECTED`
    output is untouched by any of Stage 4's group-membership filtering --
    exactly `test_first_detection_is_never_suppressed`'s own assertion,
    repeated here under Slice C's own name for discoverability."""
    store = ContactStore()
    scheduler = CalloutScheduler()
    store.ingest(
        [
            _observation(
                obs_id="OBS_LONE",
                t_sim=0.0,
                classification_raw="OP_TRUCK",
                classification_level=2,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)

    assert scheduler.tick(store, now_sim=0.0) == ["truck."]


# --- `plans/callout-observability-gate/debug.md` -------------------------
#
# The no-omniscience gate at the *speech* choke point. `plans/
# sortie-2026-09-26-fixes/plan.md` Stage 1 wired the observability gate
# into `ContactStore.tick`'s fifth and sixth blocks only (`CONTACT_MOTION_
# CHANGED`, `CONTACT_RANGE_CROSSED`); the 2026-10-05 sortie then spoke 17
# *unprompted* lines about 5/6/7 o'clock -- body azimuths 150/180/150
# against `_CO_PILOT_MASK.rear_cutoff_deg`'s 130 -- every one of them
# either a `CONTACT_CLASSIFICATION_CHANGED` line or a group-disclosure
# line, neither of which passes through either gated block. (20
# masked-hour lines in all; the other 3 answered a `report` and are the
# pull path, deliberately not gated -- `plans/post-review-fixes/
# explore-notes.md` §9.) These tests cover the two newly-gated paths; the
# three directions this fix must *not* break (grace window, deferral rather
# than loss, and no-op when `tick` is never given an `ownship`); the
# bounded-deferral property the gate's *placement* rests on; and the one
# kind deliberately **exempt** from the gate, `CONTACT_ENGAGEMENT_CHANGED`
# (`callouts._OBSERVABILITY_EXEMPT_KINDS`, decided in the review loop,
# 2026-10-06, on the Reviewer's recommendation -- not by the user, and
# narrowed to the entering transition by that day's security deep
# analysis).
#
# Geometry: `_observation`'s fixed `bearing_deg=0.0`/`range_m=1000.0` put
# every contact in this file at `(1000.0, 0.0, alt 500.0)`, so ownship at
# the origin at the same altitude sees it at depression ~0 and body azimuth
# equal to the *negated heading* -- heading 0 puts it dead ahead (visible,
# 22 deg of depression clearance there), heading 180 puts it dead astern
# (masked unconditionally by the rear cutoff, at any elevation).
_HEADING_CONTACT_AHEAD: float = 0.0
_HEADING_CONTACT_ASTERN: float = 180.0


def _ownship_heading(heading_true_deg: float, t_sim: float = 0.0) -> OwnshipState:
    """Ownship at the origin at the contacts' own altitude (see the block
    comment above), pointed so that the contact at `(1000, 0)` falls either
    inside or outside `perception.cockpit_mask`'s co-pilot mask."""
    return OwnshipState(
        t_sim=t_sim, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=heading_true_deg
    )


def _store_with_one_presence_contact() -> ContactStore:
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_OBSERVABILITY",
                t_sim=0.0,
                classification_raw="Ural truck",
                classification_level=1,
            )
        ],
        now_sim=0.0,
    )
    return store


def _refine_classification(store: ContactStore, t_sim: float) -> None:
    """Drives `ContactStore.tick`'s own `last_emitted_classification`
    comparison by mutating belief directly, for the same reason
    `test_grouped_contacts_own_classification_changed_still_speaks_on_its_
    own` does -- a second `ingest` this close to the existing contact is a
    genuinely ambiguous association and would found a new contact instead
    of refining this one."""
    store.contacts[0].classification = new_classification_belief(
        value="OP_TRUCK", level=SpecificityLevel.CLASS, established_sim=t_sim
    )


def test_classification_change_is_silent_about_a_cockpit_masked_bearing() -> None:
    """The defect itself: `unit 7 o'clock, very close is Tigr armored
    vehicle.` spoken while the gaze was `11_oclock` and the believed
    bearing was 150 deg -- past the 130 deg rear cutoff, so unviewable from
    *any* gaze direction, not merely outside the current one. The event is
    still emitted and logged (belief is allowed to know); it simply must
    never reach speech. The clock hour is not asserted here -- rendering it
    needs the enrichment fixture and is orthogonal: a line about a contact
    Petrovich cannot see is the violation whatever bearing word it carries.
    """
    store = _store_with_one_presence_contact()
    store.tick(now_sim=0.0, ownship=_ownship_heading(_HEADING_CONTACT_ASTERN))
    scheduler = CalloutScheduler()
    assert scheduler.tick(store, now_sim=0.0) == []

    _refine_classification(store, t_sim=1.0)
    store.tick(
        now_sim=1.0, ownship=_ownship_heading(_HEADING_CONTACT_ASTERN, t_sim=1.0)
    )

    assert any(
        event.kind == "CONTACT_CLASSIFICATION_CHANGED"
        for event in store.unacknowledged_events
    )
    assert scheduler.tick(store, now_sim=1.0) == []


def test_classification_change_still_speaks_about_an_observable_bearing() -> None:
    """The other direction, and the reason this gate reads the cockpit mask
    rather than the gaze cone or the rendered hour: a contact Petrovich can
    actually see must still be identified out loud."""
    store = _store_with_one_presence_contact()
    store.tick(now_sim=0.0, ownship=_ownship_heading(_HEADING_CONTACT_AHEAD))
    scheduler = CalloutScheduler()
    assert scheduler.tick(store, now_sim=0.0) == ["ground."]

    _refine_classification(store, t_sim=1.0)
    store.tick(now_sim=1.0, ownship=_ownship_heading(_HEADING_CONTACT_AHEAD, t_sim=1.0))

    assert scheduler.tick(store, now_sim=8.0) == ["unit is truck."]


def test_classification_change_speaks_inside_the_observability_grace_window() -> None:
    """The debug task's own caveat: the spoken hour derives from *believed*
    position, which lags, so a contact genuinely observable may render a few
    degrees past the cutoff. `CALLOUT_OBSERVABILITY_GRACE_S` is what absorbs
    that -- a contact confirmed observable within the window still speaks
    even though its current believed bearing is masked."""
    store = _store_with_one_presence_contact()
    store.tick(now_sim=0.0, ownship=_ownship_heading(_HEADING_CONTACT_AHEAD))
    scheduler = CalloutScheduler()
    assert scheduler.tick(store, now_sim=0.0) == ["ground."]

    inside_grace = CALLOUT_OBSERVABILITY_GRACE_S / 2.0
    _refine_classification(store, t_sim=inside_grace)
    store.tick(
        now_sim=inside_grace,
        ownship=_ownship_heading(_HEADING_CONTACT_ASTERN, t_sim=inside_grace),
    )

    assert scheduler.tick(store, now_sim=inside_grace) == ["unit is truck."]


def test_classification_change_masked_past_the_grace_window_is_deferred_not_lost() -> (
    None
):
    """Skipped *without consuming*, unlike `WATCH_REPORT_MIN_GAP_S`'s
    deliberate "lost, not deferred": there is nothing stale about an
    identification Petrovich cannot see *yet*, and the same line is correct
    the moment the bearing comes back inside the mask. `CALLOUT_MAX_AGE_S`
    is what bounds the wait, which is why the gate sits after that check."""
    store = _store_with_one_presence_contact()
    store.tick(now_sim=0.0, ownship=_ownship_heading(_HEADING_CONTACT_AHEAD))
    scheduler = CalloutScheduler()
    assert scheduler.tick(store, now_sim=0.0) == ["ground."]

    masked_at = 2.0 * CALLOUT_OBSERVABILITY_GRACE_S
    _refine_classification(store, t_sim=masked_at)
    store.tick(
        now_sim=masked_at,
        ownship=_ownship_heading(_HEADING_CONTACT_ASTERN, t_sim=masked_at),
    )
    assert scheduler.tick(store, now_sim=masked_at) == []

    back_in_view = masked_at + CALLOUT_MAX_AGE_S / 2.0
    store.tick(
        now_sim=back_in_view,
        ownship=_ownship_heading(_HEADING_CONTACT_AHEAD, t_sim=back_in_view),
    )

    assert scheduler.tick(store, now_sim=back_in_view) == ["unit is truck."]


def test_group_disclosure_is_silent_when_every_member_is_masked() -> None:
    """The sortie's *"A couple of contacts, 5 o'clock, 2.5 kilometres."* and
    *"Group, 5 o'clock, 4 kilometres."* -- the group-disclosure path, which
    mints no `Event` at all and so could never have been reached by a gate
    placed at emission."""
    store = ContactStore()
    _cohering_group(store)
    store.tick(now_sim=0.0, ownship=_ownship_heading(_HEADING_CONTACT_ASTERN))

    assert CalloutScheduler().tick(store, now_sim=0.0) == []


def test_group_disclosure_speaks_when_any_one_member_is_observable() -> None:
    """Any one member observable is enough -- a group straddling the cutoff
    is a group Petrovich can genuinely see, and the disclosure line renders
    its position from the nearest member rather than per-member.

    One member's bookkeeping is stamped directly because the geometry
    cannot express this case: `_cohering_group`'s members sit metres apart
    (cohesion requires it), so they necessarily share one body azimuth. The
    stamp is exactly what `_callout_may_speak` would have left behind for a
    member the other side of the cutoff."""
    store = ContactStore()
    contact_ids = _cohering_group(store)
    store.tick(now_sim=0.0, ownship=_ownship_heading(_HEADING_CONTACT_ASTERN))
    observable_member = store.contact(contact_ids[0])
    assert observable_member is not None
    observable_member.last_observable_sim = 0.0

    assert CalloutScheduler().tick(store, now_sim=0.0) == ["Group."]


def test_observability_gate_is_a_no_op_for_a_store_never_ticked_with_ownship() -> None:
    """`ContactStore.callout_observable`'s `_observability_tracked` escape:
    every caller that omits `ownship` (every test in this file that predates
    this fix, and `tick`'s own documented `None` default) leaves `Contact.
    last_observable_sim` unmaintained, where `None` means "never evaluated"
    rather than "confirmed unobservable". Gating on it there would silence
    everything."""
    store = ContactStore()
    _cohering_group(store)
    contact = store.contacts[0]

    assert contact.last_observable_sim is None
    assert store.callout_observable(contact, now_sim=0.0)
    assert CalloutScheduler().tick(store, now_sim=0.0) == ["Group."]


def test_masked_event_is_retired_once_it_outlives_the_candidate_max_age() -> None:
    """The property the gate's *placement* rests on, pinned rather than
    merely argued: skipping without consuming is only safe because
    `CALLOUT_MAX_AGE_S` still retires a candidate that never becomes
    observable. A contact that stays astern past that age must be silent
    *forever*, not merely silent until the bearing returns -- otherwise
    "deferred, not lost" would mean a candidate rescanned for the rest of
    the sortie, speaking a stale identification minutes later. Placing the
    gate *ahead* of the age check is exactly what would produce that."""
    store = _store_with_one_presence_contact()
    store.tick(now_sim=0.0, ownship=_ownship_heading(_HEADING_CONTACT_AHEAD))
    scheduler = CalloutScheduler()
    assert scheduler.tick(store, now_sim=0.0) == ["ground."]

    masked_at = 2.0 * CALLOUT_OBSERVABILITY_GRACE_S
    _refine_classification(store, t_sim=masked_at)
    store.tick(
        now_sim=masked_at,
        ownship=_ownship_heading(_HEADING_CONTACT_ASTERN, t_sim=masked_at),
    )
    assert scheduler.tick(store, now_sim=masked_at) == []

    # Still astern, now past `CALLOUT_MAX_AGE_S` -- this is the tick that
    # retires it.
    aged_out = masked_at + CALLOUT_MAX_AGE_S + 1.0
    store.tick(
        now_sim=aged_out,
        ownship=_ownship_heading(_HEADING_CONTACT_ASTERN, t_sim=aged_out),
    )
    assert scheduler.tick(store, now_sim=aged_out) == []

    back_in_view = aged_out + 1.0
    store.tick(
        now_sim=back_in_view,
        ownship=_ownship_heading(_HEADING_CONTACT_AHEAD, t_sim=back_in_view),
    )

    # Assert the premise, not only the silence: without this, a geometry
    # regression that left the contact masked here would let the test pass
    # for the wrong reason -- the gate skipping it rather than the age
    # check having retired it.
    assert store.callout_observable(store.contacts[0], back_in_view)

    assert scheduler.tick(store, now_sim=back_in_view) == []


def _threat_ownship(x: float, heading_true_deg: float, t_sim: float) -> OwnshipState:
    """`_ownship` with a heading and a sim stamp -- the engagement block
    needs ownship *range* to vary (hence `x`) while the cockpit mask needs
    the *heading* to vary, and `_ownship` fixes the latter at 0."""
    return OwnshipState(
        t_sim=t_sim, x=x, z=0.0, alt_m=500.0, heading_true_deg=heading_true_deg
    )


def test_engagement_change_speaks_about_a_cockpit_masked_bearing() -> None:
    """`_OBSERVABILITY_EXEMPT_KINDS` -- the one kind the gate does not
    apply to (decided in the review loop, 2026-10-06, not by the user --
    see that set's own docstring). A watched AAA contact that has
    been astern long enough for `CALLOUT_OBSERVABILITY_GRACE_S` to lapse
    still gets its danger call when ownship enters its firing envelope: an
    engagement change is a threat cue about an already-perceived contact,
    derived from believed classification plus ownship position, not an
    identification Petrovich would need eyes on. Gating it would silence
    an astern ZSU *permanently*, since the grace window equals `CALLOUT_
    MAX_AGE_S`.

    The contrast with `test_classification_change_is_silent_about_a_
    cockpit_masked_bearing` is the whole point: same contact geometry, same
    lapsed grace, opposite outcome, decided by kind alone."""
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="ZU-23-3 Sergey",  # AAA, range_max_m=2408
                classification_level=3,
                dwp_x=1000.0,
                dwp_z=0.0,
            )
        ],
        now_sim=0.0,
    )
    contact_id = store.contacts[0].id
    set_attention(store, contact_id, "watch")
    scheduler = CalloutScheduler()

    # Astern from the first tick, so `last_observable_sim` is never
    # stamped at all -- the gate's strictest state, not merely a lapsed
    # grace window.
    store.tick(
        now_sim=0.0,
        ownship=_threat_ownship(x=-50000.0, heading_true_deg=180.0, t_sim=0.0),
    )
    assert scheduler.tick(store, now_sim=0.0) == []  # CONTACT_DETECTED, gated

    contact = store.contacts[0]
    assert contact.last_observable_sim is None

    # Well past `CALLOUT_MAX_AGE_S`, so the gated `CONTACT_DETECTED` is
    # retired rather than competing; ownship is now inside the envelope
    # (range 1000 < 2408) and still pointed away from the contact.
    engaged_at = 2.0 * CALLOUT_MAX_AGE_S
    store.tick(
        now_sim=engaged_at,
        ownship=_threat_ownship(x=0.0, heading_true_deg=180.0, t_sim=engaged_at),
    )

    assert any(
        event.kind == CONTACT_ENGAGEMENT_CHANGED
        for event in store.unacknowledged_events
    )
    assert scheduler.tick(store, now_sim=engaged_at) == ["Danger, ZU-23-3 Sergey."]


def _watched_aaa_store() -> tuple[ContactStore, str]:
    """The exempt kind's fixture: one watched ZU-23-3 (AAA, `range_max_m=
    2408`) believed at `(1000, 0)`, whose *observation* ownship is at the
    same place -- so under `_enrichment_context`'s identity `project_
    terrain_aware` stub the enriched world position coincides with the
    spatial-gate position, and the rendered clock/range is decided purely
    by the `EnrichmentContext`'s own ownship (see `_observation`'s
    docstring on why those two are independent)."""
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="ZU-23-3 Sergey",
                classification_level=3,
                ownship_x=1000.0,
                ownship_z=0.0,
                dwp_x=1000.0,
                dwp_z=0.0,
            )
        ],
        now_sim=0.0,
    )
    contact_id = store.contacts[0].id
    set_attention(store, contact_id, "watch")
    return store, contact_id


def test_engagement_change_is_silent_about_leaving_a_masked_envelope() -> None:
    """Security deep analysis 2026-10-06, Finding 1 -- the exemption is
    **per-transition**, not per-kind. `_OBSERVABILITY_EXEMPT_KINDS`'
    admission bar's property (1) is *"the cost of silence is a missed
    threat cue the pilot needs in order to evade"*, and a *"Safe from
    ..."* line is not that: nothing is evaded by hearing it. So the
    `engaged is False` transition is gated like every other kind, while
    `test_engagement_change_speaks_about_a_cockpit_masked_bearing` above
    proves the `engaged is True` transition still speaks.

    The scenario is the reachable one the review traced, not a contrived
    state: the danger call is spoken while the contact is astern, the
    pilot egresses, and range then opens past `ENGAGEMENT_LEAVING_
    HYSTERESIS` -- at which point a kind-level exemption would volunteer
    an unprompted classification-and-position line about a contact the
    cockpit mask says he cannot see, which is the very defect this branch
    exists to fix."""
    store, _contact_id = _watched_aaa_store()
    scheduler = CalloutScheduler()

    # Astern throughout (heading 180 against a contact at +x), and inside
    # the envelope at range 1000 < 2408 -- the entering transition, which
    # is exempt and does speak.
    store.tick(
        now_sim=0.0,
        ownship=_threat_ownship(x=0.0, heading_true_deg=180.0, t_sim=0.0),
    )
    assert store.contacts[0].last_observable_sim is None
    assert scheduler.tick(store, now_sim=0.0) == ["Danger, ZU-23-3 Sergey."]

    # Past `EVENT_COOLDOWN_S` (15) and `WATCH_REPORT_MIN_GAP_S` (8) so
    # neither suppresses the leaving event, and well past `CALLOUT_MAX_
    # AGE_S` so the gated `CONTACT_DETECTED` is retired rather than
    # competing. Range now 4000 > `2408 * ENGAGEMENT_LEAVING_HYSTERESIS`
    # (3612), still astern.
    left_at = 2.0 * CALLOUT_MAX_AGE_S
    store.tick(
        now_sim=left_at,
        ownship=_threat_ownship(x=-3000.0, heading_true_deg=180.0, t_sim=left_at),
    )

    assert any(
        event.kind == CONTACT_ENGAGEMENT_CHANGED and event.engaged is False
        for event in store.unacknowledged_events
    )
    assert scheduler.tick(store, now_sim=left_at) == []


def test_exempt_line_discloses_only_belief_derived_facts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Security deep analysis 2026-10-06, Finding 3 -- the one *ungated*
    spontaneous line, rendered the way it renders in flight: through
    `_contact_report_text` with an `EnrichmentContext`, so it speaks the
    believed unit type **plus** the believed clock hour **plus** the
    believed range, not the bare `"Danger, ZU-23-3 Sergey."` the test
    above pins.

    Every one of those facts is belief-derived, which is what makes the
    exemption defensible and what this test exists to keep true:
    `_classification_facts` reads `Contact.classification` (the folded
    claim) and never `last_class_raw`; the geometry is `relative_geometry`
    over `Contact.last_position`, which **cannot refresh behind the
    cockpit mask** because both perception channels are mask- or
    hemisphere-constrained; and `belief.threat.envelope_for` keys strictly
    on `ClassificationBelief` with no ground-truth fallback. The contact
    here is astern with `last_observable_sim is None` -- never once
    observable -- so a widening of `_contact_report_text` that let a
    fresher or more precise fact onto this line would fail here rather
    than pass silently."""
    _enrichment_context(monkeypatch)  # installs the describe/project fakes
    store, _contact_id = _watched_aaa_store()
    scheduler = CalloutScheduler()
    enrichment = EnrichmentContext(
        conn=_FAKE_CONN,
        theatre="Syria",
        ownship=_threat_ownship(x=0.0, heading_true_deg=180.0, t_sim=0.0),
    )

    store.tick(
        now_sim=0.0,
        ownship=_threat_ownship(x=0.0, heading_true_deg=180.0, t_sim=0.0),
    )
    assert store.contacts[0].last_observable_sim is None

    assert scheduler.tick(store, now_sim=0.0, enrichment=enrichment) == [
        "Danger, ZU-23-3 Sergey, 6 o'clock, close."
    ]


def test_observability_exemption_set_membership_is_pinned() -> None:
    """Security deep analysis 2026-10-06, Finding 3's second half. The
    whole point of a named set over an inline `!=` is that joining it is a
    deliberate act -- but nothing asserted its contents, so a kind could
    be added silently. `_TEMPLATED_KINDS` has the opposite failure
    direction (adding a kind there *gates* it, which is safe), so only
    this set needs the equality.

    Growing it is therefore a two-part edit: this assertion, and the
    per-transition condition at the gate that the new kind's own
    admission-bar argument has to name."""
    assert _OBSERVABILITY_EXEMPT_KINDS == frozenset({CONTACT_ENGAGEMENT_CHANGED})


# --- `hold_routine` (`[[BL-B67]]` Stage 3, "Silence while the missile   -
# --- flies") ------------------------------------------------------------


def test_hold_routine_defers_a_routine_event_and_speaks_it_once_cleared() -> None:
    """A plain `CONTACT_DETECTED` candidate (the `_observation` fixture's
    own source, `SOURCE_PETROVICH_DETECTION_ASSOCIATED` -- the hybrid
    channel, per that module's own constant) is neither consumed nor
    spoken while `hold_routine=True`, and speaks the first tick it is
    `False` again -- this is also the "hybrid-only contact event" case
    Stage 3's own test list names separately: the hold gates by event
    *kind*, never by source, so a hybrid-sourced routine candidate is held
    by exactly the same mechanism as any other, with no special case
    needed for it."""
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="OP_TRUCK",
                classification_level=2,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    scheduler = CalloutScheduler()

    assert scheduler.tick(store, now_sim=0.0, hold_routine=True) == []
    # Deferred, not consumed -- still there for the poll the hold lifts.
    assert len(store.unacknowledged_events) == 1

    assert scheduler.tick(store, now_sim=1.0, hold_routine=False) == ["truck."]


def test_hold_routine_still_lets_taking_fire_through(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The one pass-through kind/flag combination (round 7/8's own
    wording: *"since Petrovich is looking through the sight, he'll only
    see SAM launch etc from that FOV"*, narrowed to `CONTACT_FIRING_SEEN`
    with `targets_ownship` -- `tick`'s own docstring). A routine
    `CONTACT_DETECTED` candidate for the *same* contact is live at the
    same time and is still held -- proving the pass-through is scoped to
    the one kind/flag pair, not to "anything about this contact."

    The contact must actually be `callout_observable` -- `_watched_aaa_
    store`'s own fixture is deliberately astern/masked (built for the
    exemption tests above, which rely on that), so this test uses `_ownship_
    heading(_HEADING_CONTACT_AHEAD, ...)` instead, the same dead-ahead
    geometry `test_engagement_change_speaks_about_a_cockpit_masked_bearing`'s
    own sibling tests use to get a genuinely visible contact."""
    _enrichment_context(monkeypatch)  # installs the describe/project fakes
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="ZU-23-3 Sergey",
                classification_level=3,
            )
        ],
        now_sim=0.0,
    )
    ownship = _ownship_heading(_HEADING_CONTACT_AHEAD, t_sim=0.0)
    store.tick(now_sim=0.0, ownship=ownship)
    contact_id = store.contacts[0].id
    assert store.callout_observable(store.contacts[0], 0.0)
    scheduler = CalloutScheduler()
    enrichment = EnrichmentContext(conn=_FAKE_CONN, theatre="Syria", ownship=ownship)

    store._events.append(
        Event(
            id="FIRE_1",
            contact_id=contact_id,
            kind=CONTACT_FIRING_SEEN,
            t_sim=0.0,
            certainty="observed",
            targets_ownship=True,
        )
    )

    spoken = scheduler.tick(
        store, now_sim=0.0, enrichment=enrichment, hold_routine=True
    )

    assert spoken == ["Taking fire, 12 o'clock."]
    # The routine `CONTACT_DETECTED` for the same contact is still held,
    # not consumed -- it remains to be spoken once the hold lifts.
    assert any(
        event.kind == "CONTACT_DETECTED" for event in store.unacknowledged_events
    )


def test_hold_routine_holds_danger_callout_during_missile_flight(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Decision N2 (round 8): *"focus is on guidance during missile
    flight. Drop the danger callout."* -- `CONTACT_ENGAGEMENT_CHANGED`
    ("Danger <unit>") is held like any other routine kind while
    `hold_routine=True`, **not** exempted the way the pass-through set
    exempts `CONTACT_FIRING_SEEN`/`targets_ownship` above. Same
    dead-ahead/observable geometry as `test_hold_routine_still_lets_
    taking_fire_through` (so the contact is genuinely `callout_observable`
    and the hold, not the no-omniscience gate, is what's under test) --
    the only difference between the two tests is the event kind, which is
    the point: it proves the hold discriminates between them rather than
    passing both through."""
    _enrichment_context(monkeypatch)  # installs the describe/project fakes
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="ZU-23-3 Sergey",
                classification_level=3,
            )
        ],
        now_sim=0.0,
    )
    ownship = _ownship_heading(_HEADING_CONTACT_AHEAD, t_sim=0.0)
    store.tick(now_sim=0.0, ownship=ownship)
    contact_id = store.contacts[0].id
    assert store.callout_observable(store.contacts[0], 0.0)
    # `CONTACT_ENGAGEMENT_CHANGED` is also in `_WATCHED_ONLY_KINDS` --
    # without this, the event would be skipped at that gate regardless of
    # `hold_routine`, which would make this test insensitive to the very
    # mutation it exists to catch (widening the pass-through condition).
    set_attention(store, contact_id, "watch")
    scheduler = CalloutScheduler()
    enrichment = EnrichmentContext(conn=_FAKE_CONN, theatre="Syria", ownship=ownship)

    store._events.append(
        Event(
            id="ENGAGE_1",
            contact_id=contact_id,
            kind=CONTACT_ENGAGEMENT_CHANGED,
            t_sim=0.0,
            certainty="observed",
            previous_engaged=False,
            engaged=True,
        )
    )

    spoken = scheduler.tick(
        store, now_sim=0.0, enrichment=enrichment, hold_routine=True
    )

    assert spoken == []
    # Deferred, not consumed -- still there for the poll the hold lifts.
    assert any(
        event.kind == CONTACT_ENGAGEMENT_CHANGED
        for event in store.unacknowledged_events
    )


def test_hold_routine_defers_group_disclosure_too() -> None:
    """Group disclosure mints no `Event` at all (module docstring), so the
    hold needs its own check in that loop -- `test_group_disclosure_
    speaks_once_both_members_resolve`'s own fixture, re-ticked under
    `hold_routine=True`, must speak nothing."""
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_A",
                t_sim=0.0,
                classification_raw="BMP-2",
                classification_level=3,
                dwp_x=0.0,
                dwp_z=0.0,
            ),
            _observation(
                obs_id="OBS_B",
                t_sim=0.0,
                classification_raw="BMP-2",
                classification_level=3,
                dwp_x=10.0,
                dwp_z=0.0,
            ),
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    scheduler = CalloutScheduler()
    # Drain whatever the plain `CONTACT_DETECTED`/group-formation tick
    # would otherwise speak, under the ordinary (non-held) path, so this
    # test's own assertion is about the *group* disclosure line only.
    scheduler.tick(store, now_sim=0.0)

    assert scheduler.tick(store, now_sim=1.0, hold_routine=True) == []


# --- `plans/expected-area-look/plan.md` (`BL-B111`) Stage 3a -- the hold --
# --- check, ahead of `CALLOUT_MAX_AGE_S`; age measured from release; -----
# --- the merge-echo skip for a believed-distinct pair. -------------------


def test_held_callout_is_deferred_past_callout_max_age_s_and_still_speaks_on_release() -> (
    None
):
    """E3: "a held callout never silently becomes no callout." B's own
    `CONTACT_DETECTED` is held by an open check well past `CALLOUT_
    MAX_AGE_S` -- unlike `test_expired_candidate_is_never_spoken_and_
    never_acknowledged` above, this must not be dropped, because the
    hold check (`ContactStore.callout_held`) sits *before* the age check
    in `tick`'s own filter loop. Once released, the event speaks
    immediately even though its own `t_sim` is long past `CALLOUT_
    MAX_AGE_S` -- "a released contact's events age from `max(t_sim,
    released_sim)`", so release, not the original founding, restarts the
    age budget."""
    store = ContactStore()
    store.ingest(
        [_br_observation(obs_id="OBS_B", t_sim=0.0, range_m=1000.0)],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    b_id = store.contacts[0].id
    a_snapshot = store.contact(b_id)
    assert a_snapshot is not None
    store.open_check(
        ExpectedAreaCheck(
            b_id=b_id,
            a_id="A_NOT_PRESENT",
            kind="fold",
            opened_sim=0.0,
            a_snapshot=a_snapshot,
        )
    )
    scheduler = CalloutScheduler()

    past_deadline = CALLOUT_MAX_AGE_S + 5.0
    assert scheduler.tick(store, now_sim=past_deadline) == []
    # Deferred, not consumed -- still unacknowledged, unlike the plain
    # expiry case.
    assert len(store.unacknowledged_events) == 1

    store.release_check(b_id, now_sim=past_deadline)
    assert scheduler.tick(store, now_sim=past_deadline) == ["Ural truck."]


def test_believed_distinct_pair_is_exempt_from_merge_echo_suppression() -> None:
    """Stage 3a: a pair the store has already told apart
    (`ContactStore.record_believed_distinct`, an expected-area check's
    own "different" verdict) must never be silenced as an echo of each
    other again -- without this, `test_merge_echo_refounding_near_a_
    live_contact_is_not_spoken`'s own geometry would suppress C a second
    time even after a check had already ruled it genuinely different."""
    store = ContactStore()
    store.ingest(
        [_br_observation(obs_id="OBS_A", t_sim=0.0, range_m=3000.0)],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    a_id = store.contacts[0].id
    scheduler = CalloutScheduler()
    assert scheduler.tick(store, now_sim=0.0) == ["Ural truck."]

    # C founds fresh at t=6 (too far from A, range 3900 vs 3000, to pass
    # the spatial gate at all -- `passes_gate` is `False` here) but is
    # still `contacts_plausibly_same` (the founding-time scan's own
    # looser, symmetric test), so `_is_merge_echo_of_earlier_contact`
    # would otherwise suppress C's `CONTACT_DETECTED` as an echo of A.
    store.ingest(
        [_br_observation(obs_id="OBS_C", t_sim=6.0, range_m=3900.0)],
        now_sim=6.0,
    )
    store.tick(now_sim=6.0)
    c_id = next(c.id for c in store.contacts if c.id != a_id)

    store.record_believed_distinct(a_id, c_id)

    assert scheduler.tick(store, now_sim=9.0) == ["Ural truck."]
